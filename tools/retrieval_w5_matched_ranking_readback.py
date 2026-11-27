"""Reopen an exact sealed ranking for a separately authorized grader."""

from collections.abc import Mapping
from dataclasses import fields
from pathlib import Path

from common_lore_index.retrieval.query_contracts import QueryMode
from retrieval_body_study_files import read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_semantic_fusion import FileIdentityTuple
from retrieval_supplement_primitives import check_keys, strict_json
from retrieval_w5_matched_attempt import (
    _JOURNAL_BYTES, _JOURNAL_MEMBER, ClosedRanking, RankCoverage, RankingEvent, _closed_event, _prepared_event,
)
from retrieval_w5_matched_design import Arm, ObservationState, Postflight, Preflight, Slot
from retrieval_w5_matched_inputs import digest_value, exact_rows, require_match
from retrieval_w5_matched_journal import revalidate_event_seal
from retrieval_w5_matched_publications import (
    GradeConfigurationBinding, MatchedPublications, ObservedPublication, grade_publication_pair_sha256, refusal_for,
)

_RANK_FIELDS = ("ordinal", "arm", "state", "hits", "coverage", "refusal_correct", "effective_mode", "fallback",
                "observed_publication")


def _retained_event(publications: MatchedPublications, slot: Slot, value: object) -> tuple[RankingEvent, str]:
    row = check_keys(value, _RANK_FIELDS, "ranking_slot")
    task = publications.inputs.tasks[slot.ordinal - 1]
    refusal = refusal_for(task, slot.arm)
    require_match(type(row["ordinal"]) is int and row["ordinal"] == slot.ordinal and row["arm"] == slot.arm.value,
                  "ranking_slot_order")
    if refusal is not None:
        return RankingEvent(slot, ObservationState.CONTROL_CHECKED, refusal_correct=True), refusal
    require_match(
        row["state"] == ObservationState.RANKED.value and row["refusal_correct"] is None
        and type(row["hits"]) is list and len(row["hits"]) <= 10,
        "ranking_slot_incomplete",
    )
    requested = QueryMode(task.mode)
    effective = QueryMode.LITERAL_CAPTURED_TEXT if slot.arm is Arm.NATIVE else requested
    require_match(
        row["effective_mode"] == effective.value and row["fallback"] is (requested != effective),
        "rank_treatment",
    )
    observed = ObservedPublication(**check_keys(
        row["observed_publication"], (item.name for item in fields(ObservedPublication)), "observed_publication",
    ))
    publications.check_observed(slot, observed)
    binding_ids = publications.selected_ids(task)
    snapshots = publications.pin_for(slot.arm).snapshot_by_binding()
    hits = []
    for item in row["hits"]:
        hit = FileIdentityTuple(**check_keys(item, ("binding_id", "snapshot_id", "source_relative_path"), "rank_hit")).validate()
        snapshot = snapshots.get(hit.binding_id)
        require_match(hit.binding_id in binding_ids and hit.file_key() in publications.inventory
                      and snapshot is not None and snapshot[1] == hit.snapshot_id, "hit_scope")
        hits.append(hit)
    return RankingEvent(
        slot, ObservationState.RANKED, tuple(hits), RankCoverage(row["coverage"]),
        effective_mode=effective, fallback=row["fallback"], observed=observed,
    ), "ranked"


def reopen_closed_ranking(
    root: Path, publications: MatchedPublications, *, journal_sha256: str, expected_owner: tuple[int, int],
    launch_plan_sha256: str | None = None, grade_binding: GradeConfigurationBinding | None = None,
) -> ClosedRanking:
    """Verify custody, rank evidence and event correspondence before admitting grade."""
    expected = digest_value(journal_sha256)
    require_match(root_identity(root) == expected_owner, "journal_parent_replaced")
    publications.require_ranking_ready()
    publications.revalidate()
    exact_pair = grade_publication_pair_sha256(publications, grade_binding)
    raw = read_member(root, _JOURNAL_MEMBER, max_bytes=_JOURNAL_BYTES, expected_sha256="sha256:" + expected)
    value = check_keys(strict_json(raw, maximum_bytes=_JOURNAL_BYTES), (
        "schema", "evaluation_sha256", "cases_sha256", "grading_sha256", "publication_pair_sha256",
        "event_seal", "preflight", "postflight", "slots",
    ), "ranking_journal")
    require_match(value["schema"] == "cloe-w5-matched-ranking-v1"
                  and value["preflight"] == Preflight.READY.value and value["postflight"] == Postflight.VERIFIED.value,
                  "ranking_not_gradeable")
    inputs = publications.inputs
    require_match(
        (value["evaluation_sha256"], value["cases_sha256"], value["grading_sha256"], value["publication_pair_sha256"])
        == (inputs.commitment.evaluation_sha256, inputs.commitment.cases_sha256,
            inputs.commitment.grading_sha256, exact_pair),
        "journal_binding",
    )
    rows = exact_rows(value["slots"], len(inputs.slots))
    prepared = _prepared_event(publications, Preflight.READY, launch_plan_sha256=launch_plan_sha256,
                               grade_binding=grade_binding)
    expected_events: list[tuple[str, Mapping[str, object]]] = [("prepared", prepared)]
    events = []
    for slot, row in zip(inputs.slots, rows, strict=True):
        event, disposition = _retained_event(publications, slot, row)
        expected_events.extend((
            ("admitted", {"ordinal": slot.ordinal, "arm": slot.arm.value, "disposition": disposition}),
            ("observed", event.to_dict()),
        ))
        events.append(event)
    expected_events.append(("closed", _closed_event(publications, Postflight.VERIFIED, len(events), False)))
    seal = value["event_seal"]
    require_match(type(seal) is str and seal.startswith("sha256:"), "journal_event_seal")
    digest_value(seal.removeprefix("sha256:"))
    ranking = ClosedRanking(
        root, expected_owner, value["evaluation_sha256"], value["cases_sha256"], value["grading_sha256"],
        value["publication_pair_sha256"], expected, seal, Preflight.READY, Postflight.VERIFIED, tuple(events),
    )
    require_match(ranking.document() == raw, "journal_readback")
    revalidate_event_seal(root, seal, expected_events=expected_events)
    require_match(root_identity(root) == expected_owner, "journal_parent_replaced")
    publications.revalidate()
    object.__setattr__(ranking, "_issued_identity", id(ranking))
    return ranking
