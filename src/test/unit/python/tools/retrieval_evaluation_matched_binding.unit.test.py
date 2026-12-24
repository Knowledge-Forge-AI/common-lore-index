"""Verify W2 successor custody and scope refusals with generated inputs."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from common_lore_index_test_support.retrieval_matched_fixture import (
    ATTEMPT, GeneratedMatched, generated_matched, generated_matched_v3,
)
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, LEGACY_ALLOCATION_PATH
import retrieval_evaluation_matched_binding as binding_module
from retrieval_evaluation_matched_binding import _DOCUMENTS, BINDING_SCHEMA, SOURCE_MEMBER, authenticate_matched_study
import retrieval_evaluation_matched_custody as custody_module
from retrieval_evaluation_mixed_request_projection import project_matched_admission
import retrieval_evaluation_w2_council_intake as council_intake
import retrieval_evaluation_w2_source_attestation as source_attestation
import retrieval_evaluation_w2_source_screen as source_screen
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


def test_successor_projects_only_the_bound_scoring_free_requests() -> None:
    fixture = generated_matched()
    verified = fixture.verify()
    projection, bundle = project_matched_admission(
        verified, attempt_id=ATTEMPT, candidate_source_digests=fixture.source_digests,
        command_digests={index: digest_bytes(str(index).encode()) for index in range(36)},
    )
    # Binding v2 is attempt 1's, over allocation v1 and its census of 45 (ADR 0243).
    assert len(projection.members) == 216 and len(verified.memberships) == 45
    assert all(b"GENERATED_ANSWER_KEPT_IN_CUSTODY" not in raw and b"gold_targets" not in raw for _, raw in projection.members)
    assert strict_json(bundle.declaration)["candidate_closure_digests"][SOURCE_MEMBER] == digest_bytes(fixture.binding)
    with pytest.raises(ValueError, match="mixed_schedule:digest"):
        project_matched_admission(
            verified, attempt_id="changed-attempt", candidate_source_digests=fixture.source_digests,
            command_digests={},
        )


@pytest.mark.parametrize(("document", "field", "replacement", "error"), [
    ("calibration", "freeze_sha256", "wrong", "matched_calibration:provenance"),
    ("freeze", "allocation_sha256", "wrong", "matched_study:freeze_chain"),
    ("freeze", "cases_sha256", "wrong", "matched_study:ordered_cases"),
    ("freeze", "mapping_sha256", "wrong", "matched_study:exposure_mapping"),
    ("freeze", "candidate_closure_digests", {}, "matched_study:candidate"),
    ("freshness", "checked_prior_heldout", False, "matched_study:freshness"),
    ("freshness", "paraphrased_intents", 1, "matched_study:freshness"),
])
def test_successor_refuses_rebound_but_semantically_invalid_inputs(
    document: str, field: str, replacement: object, error: str,
) -> None:
    fixture = generated_matched()
    payload = strict_json(fixture.documents[document])
    altered = replace(fixture, documents=fixture.documents | {document: canonical_bytes(payload | {field: replacement})})
    with pytest.raises(ValueError, match=error):
        altered.verify()


def test_independent_binding_and_frozen_calibration_bytes_are_required() -> None:
    fixture = generated_matched()
    allocation = strict_json(fixture.documents["allocation"])
    allocation["targets"][0]["floor"] = 0
    altered = replace(fixture, documents=fixture.documents | {"allocation": canonical_bytes(allocation)})
    with pytest.raises(ValueError, match="matched_study:binding_digest"):
        altered.verify(expected_binding_sha256=digest_bytes(fixture.binding))
    freeze = strict_json(altered.documents["freeze"]) | {"allocation_sha256": digest_bytes(altered.documents["allocation"])}
    with pytest.raises(ValueError, match="matched_study:calibration_anchors"):
        replace(altered, documents=altered.documents | {"freeze": canonical_bytes(freeze)}).verify()
    criteria = strict_json(fixture.documents["criteria"])
    criteria["quality_requirements"][0]["proposed_floor"] = 0
    with pytest.raises(ValueError, match="matched_study:calibration_anchors"):
        replace(fixture, documents=fixture.documents | {"criteria": canonical_bytes(criteria)}).verify()


def test_successor_refuses_legacy_freeze_and_short_cohort() -> None:
    fixture = generated_matched()
    legacy_schema = strict_json(fixture.documents["freeze"]) | {"schema": "cloe-retrieval-freeze-v1"}
    with pytest.raises(ValueError, match="cloe-w2-matched-heldout-freeze-v1:encoding"):
        replace(fixture, documents=fixture.documents | {"freeze": canonical_bytes(legacy_schema)}).verify()
    catalog = strict_json(fixture.documents["catalog"])
    catalog["tasks"].pop()
    short = canonical_bytes(catalog)
    freeze = strict_json(fixture.documents["freeze"]) | {"catalog_sha256": digest_bytes(short)}
    with pytest.raises(ValueError, match="matched_catalog:census"):
        replace(fixture, documents=fixture.documents | {"catalog": short, "freeze": canonical_bytes(freeze)}).verify()


@pytest.mark.parametrize(("field", "value", "error"), [
    ("view_sha256", "wrong", "matched_exposure:view"),
    ("comparator_exposure", "unknown", "matched_exposure:view"),
    ("requested_mode", "graph_investigation", "matched_exposure:route"),
    ("safety_applicable", True, "matched_exposure:safety"),
    ("visible_field_families", ["private_body"], "matched_exposure:visible_view"),
    ("selected_bindings", ["unselected"], "matched_exposure:visible_view"),
    ("eligible_source_sha256s", [], "matched_exposure:eligible_sources"),
    ("denied_reads_verified", False, "matched_exposure:denial_evidence"),
    ("canary_leaks", 1, "matched_exposure:denial_evidence"),
])
def test_successor_refuses_unwitnessed_route_changes(field: str, value: object, error: str) -> None:
    fixture = generated_matched()
    exposure = strict_json(fixture.documents["exposure"])
    exposure["routes"][0][field] = value
    with pytest.raises(ValueError, match=error):
        replace(fixture, documents=fixture.documents | {"exposure": canonical_bytes(exposure)}).verify()


def _custody(fixture: GeneratedMatched, mutate: Callable[[dict[str, Any]], object]) -> GeneratedMatched:
    custody = strict_json(fixture.documents["custody"])
    mutate(custody)
    return replace(fixture, documents=fixture.documents | {"custody": canonical_bytes(custody, ascii_only=True)})


def _set(path: str, value: object) -> Callable[[dict[str, Any]], None]:
    *parents, leaf = path.split(".")

    def mutate(custody: dict[str, Any]) -> None:
        node = custody
        for name in parents:
            node = node[name]
        node[leaf] = value
    return mutate


def test_allocation_pins_are_the_in_tree_v2_and_legacy_v1_digests() -> None:
    assert binding_module.APPROVED_ALLOCATION_SHA256 == digest_bytes(ALLOCATION_PATH.read_bytes()) == (
        "sha256:1047e6a5c7968909e0ffa668da8bedc0a217acea5d5cb71a6f3fb000958743ff")
    assert binding_module.LEGACY_ALLOCATION_SHA256 == digest_bytes(LEGACY_ALLOCATION_PATH.read_bytes()) == (
        "sha256:6e0213b780b232069c763aa06ce6ed24da14af412e3078585f653fabb5e48a93")


def test_binding_v3_takes_its_census_from_allocation_v2() -> None:
    verified = generated_matched_v3().verify()
    planned = sum(target["planned_distinct_positives"] for target in strict_json(ALLOCATION_PATH.read_bytes())["targets"])
    assert len(verified.memberships) == planned == 46


def test_each_binding_version_accepts_only_its_own_allocation() -> None:
    with pytest.raises(ValueError, match="matched_study:calibration_anchors"):
        generated_matched(ALLOCATION_PATH).verify()
    v3 = generated_matched_v3()
    legacy = replace(v3, documents=v3.documents | {"allocation": LEGACY_ALLOCATION_PATH.read_bytes()})
    with pytest.raises(ValueError, match="matched_study:calibration_anchors"):
        legacy.verify()


def _binding(schema: str, pins: dict[str, str]) -> bytes:
    return canonical_bytes({"schema": schema, "documents": pins}, ascii_only=True)


def test_binding_v2_pins_eight_documents_and_custody_carries_no_case_material() -> None:
    fixture = generated_matched()
    assert strict_json(fixture.binding)["schema"] == BINDING_SCHEMA == "cloe-w2-matched-study-binding-v2"
    assert set(strict_json(fixture.binding)["documents"]) == set(_DOCUMENTS) and len(_DOCUMENTS) == 8
    fixture.verify()
    custody = fixture.documents["custody"]
    assert b"generated-0" not in custody and b"GENERATED_ANSWER" not in custody
    assert b"private/" not in custody and b"generated/path" not in custody


def test_custody_pins_equal_the_w2_construction_constants() -> None:
    assert (custody_module.APPROVED_PROTOCOL_SHA256, custody_module.APPROVED_PENDING_LEDGER_SHA256) == (
        source_attestation.APPROVED_PROTOCOL_SHA256, source_attestation.APPROVED_PENDING_LEDGER_SHA256)
    assert custody_module.APPROVED_SCREEN_INPUTS_SHA256 == source_attestation.APPROVED_SCREEN_INPUTS_SHA256
    assert (custody_module.APPROVED_DISPOSITION_SHA256, custody_module.APPROVED_COUNCIL_CASES_SHA256) == (
        council_intake.APPROVED_DISPOSITION_SHA256, council_intake.APPROVED_COUNCIL_CASES_SHA256)
    assert (custody_module.CANDIDATES, custody_module.HISTORICAL, custody_module.BODY_SCREEN_PAIRS) == (
        source_attestation.CANDIDATES, source_attestation.HISTORICAL, source_attestation.BODY_SCREEN_PAIRS)
    assert custody_module.COUNCIL_MEMBERS == council_intake.COUNCIL_MEMBERS
    assert canonical_bytes(custody_module.SCREEN_PARAMETERS) == canonical_bytes(source_screen.SCREEN_PARAMETERS)
    # P2 moves ``APPROVED_COUNCIL_PAIRS_SHA256`` to the pairs index; the base pairs file stays bound here.
    assert custody_module.BASE_COUNCIL_PAIRS_SHA256 == (
        "sha256:c41690cc1efc780a55f67594f2b7ddce76ba22e46972193d315d1dd59ddb7600")


def test_binding_v1_and_a_changed_document_set_are_refused() -> None:
    fixture = generated_matched()
    pins = strict_json(fixture.binding)["documents"]
    legacy = _binding("cloe-w2-matched-study-binding-v1", {k: v for k, v in pins.items() if k != "custody"})
    with pytest.raises(ValueError, match="matched_study:legacy_binding"):
        authenticate_matched_study(legacy, fixture.documents, expected_binding_sha256=digest_bytes(legacy),
                                   destination_digests=fixture.destinations,
                                   live_candidate_digests=fixture.source_digests)
    for documents, error in (
        ({k: v for k, v in pins.items() if k != "custody"}, "matched_documents:missing_fields"),
        (pins | {"witness": digest_bytes(b"extra")}, "matched_documents:unknown_fields"),
    ):
        raw = _binding(BINDING_SCHEMA, documents)
        with pytest.raises(ValueError, match=error):
            authenticate_matched_study(raw, fixture.documents, expected_binding_sha256=digest_bytes(raw),
                                       destination_digests=fixture.destinations,
                                       live_candidate_digests=fixture.source_digests)
    supplied = {k: v for k, v in fixture.documents.items() if k != "custody"}
    with pytest.raises(ValueError, match="matched_study:document_digest"):
        authenticate_matched_study(fixture.binding, supplied, expected_binding_sha256=digest_bytes(fixture.binding),
                                   destination_digests=fixture.destinations,
                                   live_candidate_digests=fixture.source_digests)


@pytest.mark.parametrize(("path", "value"), [
    ("construction.census.candidates", 23), ("construction.census.historical", 35),
    ("construction.census.historical_pairs", 863), ("construction.census.internal_pairs", 275),
    ("construction.census.pairs", 1139), ("construction.census.eligible", 11),
    ("construction.census.eligible", 25), ("construction.census.selected", 11),
    ("construction.census.selected", True), ("construction.census.eligible", 23.0),
])
def test_custody_refuses_census_arithmetic_errors(path: str, value: object) -> None:
    with pytest.raises(ValueError, match="matched_custody:census"):
        _custody(generated_matched(), _set(path, value)).verify()


@pytest.mark.parametrize(("path", "value", "error"), [
    ("screen.body_measured", 824, "matched_custody:screen_census"),
    ("screen.identity_screened", 89, "matched_custody:screen_census"),
    ("screen.identity_screened", -1, "matched_custody:identity_screened"),
    ("screen.no_source_records", -1, "matched_custody:no_source_records"),
    ("screen.no_source_records", True, "matched_custody:no_source_records"),
])
def test_custody_refuses_screen_census_errors(path: str, value: object, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        _custody(generated_matched(), _set(path, value)).verify()


def test_custody_refuses_negative_screen_counts_that_sum_correctly() -> None:
    def mutate(custody: dict[str, Any]) -> None:
        custody["screen"] |= {"identity_screened": -1, "no_source_records": 316}
    with pytest.raises(ValueError, match="matched_custody:identity_screened"):
        _custody(generated_matched(), mutate).verify()


@pytest.mark.parametrize("field", ["catalog_sha256", "cases_sha256", "freshness_sha256"])
def test_custody_refuses_cohort_cross_bind_mismatch(field: str) -> None:
    with pytest.raises(ValueError, match="matched_custody:cohort"):
        _custody(generated_matched(), _set(f"cohort.{field}", digest_bytes(b"other"))).verify()


def test_custody_refuses_council_cases_swapped_with_freeze_cases() -> None:
    fixture = generated_matched()
    freeze_cases = strict_json(fixture.documents["freeze"])["cases_sha256"]
    council_cases = custody_module.APPROVED_COUNCIL_CASES_SHA256

    def swap(custody: dict[str, Any]) -> None:
        custody["council"]["council_cases_sha256"] = freeze_cases
        custody["cohort"]["cases_sha256"] = council_cases
    with pytest.raises(ValueError, match="matched_custody:council_pins"):
        _custody(fixture, swap).verify()
    with pytest.raises(ValueError, match="matched_custody:cohort"):
        _custody(fixture, _set("cohort.cases_sha256", council_cases)).verify()
    with pytest.raises(ValueError, match="matched_custody:council_pins"):
        _custody(fixture, _set("council.council_cases_sha256", freeze_cases)).verify()


@pytest.mark.parametrize("value", [True, "false", None, 0])
def test_custody_refuses_implementation_dispatch_access_other_than_false(value: object) -> None:
    with pytest.raises(ValueError, match="matched_custody:implementation_access"):
        _custody(generated_matched(), _set("case_exposure.implementation_dispatch_access", value)).verify()


def _parties(change: Callable[[list[dict[str, Any]]], list[dict[str, Any]]]) -> Callable[[dict[str, Any]], None]:
    def mutate(custody: dict[str, Any]) -> None:
        parties = change(custody["case_exposure"]["parties"])
        custody["case_exposure"]["parties"] = sorted(parties, key=lambda row: canonical_bytes(row, ascii_only=True))
    return mutate


def _prompter(identifier: str) -> dict[str, Any]:
    return {"role": "prompter", "kind": "custodian", "identifier": identifier, "tunes_retrieval": False}


@pytest.mark.parametrize(("mutate", "error"), [
    (_parties(lambda rows: [row | {"tunes_retrieval": True} for row in rows]), "matched_custody:tunes_retrieval"),
    (_parties(lambda rows: [row for row in rows if row["role"] != "prompter"]
              + [_prompter("generated-a"), _prompter("generated-b")]), "matched_custody:prompter"),
    (_parties(lambda rows: [row for row in rows if row["role"] != "prompter"] + [
        {"role": "direct-author", "kind": "dispatch_run", "identifier": digest_bytes(b"x"), "tunes_retrieval": False},
    ]), "matched_custody:prompter"),
    (_parties(lambda rows: [row for row in rows if row["role"] != "direct-author"] + [
        {"role": "direct-author-review", "kind": "dispatch_run", "identifier": digest_bytes(b"y"),
         "tunes_retrieval": False},
    ]), "matched_custody:author_parties"),
    (_parties(lambda rows: [row | {"identifier": "generated-member-9"} if row["identifier"] == "generated-member-1"
                            else row for row in rows]), "matched_custody:council_parties"),
    (_parties(lambda rows: [row | {"role": "reviewer"} if row["role"] == "cohort-author-review" else row
                            for row in rows]), "matched_custody:party_role"),
    (_parties(lambda rows: [row | {"kind": "custodian"} if row["role"] == "cohort-author" else row for row in rows]),
     "matched_custody:party_role"),
    (_parties(lambda rows: [row | {"identifier": "run-1"} if row["role"] == "cohort-author" else row
                            for row in rows]), "matched_custody:dispatch_run"),
    (_parties(lambda rows: rows + [{"role": "direct-author", "kind": "dispatch_run",
                                    "identifier": digest_bytes(b"z"), "tunes_retrieval": False}] * 2),
     "matched_custody:party_order"),
    (_parties(lambda rows: [row | {"identifier": next(other["identifier"] for other in rows
                                                       if other["role"] == "cohort-author")}
                            if row["role"] == "direct-author" else row for row in rows]),
     "matched_custody:party_reused"),
    (_parties(lambda rows: [row | {"identifier": next(other["identifier"] for other in rows
                                                       if other["role"] == "direct-author")}
                            if row["role"] == "cohort-author-review" else row for row in rows]),
     "matched_custody:party_reused"),
    (lambda custody: custody["case_exposure"]["parties"].reverse(), "matched_custody:party_order"),
    (_set("case_exposure.closed_at", "rank"), "matched_custody:closed_at"),
    (lambda custody: custody["council"]["members"].pop("generated-member-3"), "matched_custody:members"),
    (_set("council.members.generated-member-1.model_effort", ""), "matched_custody:name"),
    (_set("council.members.generated-member-2.journal_sha256", digest_bytes(b"generated journal 1")),
     "matched_custody:journal_reused"),
    (_set("council.settle_confidence", 0.9), "matched_custody:council_thresholds"),
    (_set("council.settle_confidence", "0.95"), "matched_custody:council_thresholds"),
    (_set("council.referral_threshold", 0), "matched_custody:council_thresholds"),
    (_set("council.referred", 1), "matched_custody:council_counts"),
    (_set("council.round1_settled", 1095), "matched_custody:council_counts"),
    (_set("council.council_pairs_sha256", digest_bytes(b"pairs")), "matched_custody:council_pins"),
    (_set("construction.council_disposition_sha256", digest_bytes(b"disposition")),
     "matched_custody:construction_pins"),
    (_set("construction.allocation_sha256", digest_bytes(b"allocation")), "matched_custody:construction_pins"),
    (_set("construction.label_map_sha256", "sha256:short"), "matched_custody:label_map_sha256"),
    (_set("screen.audit", {}), "matched_custody:screen_procedure"),
    (_set("screen.procedure", "audit_sample"), "matched_custody:screen_procedure"),
    (_set("screen.parameters.generated_component", "build"), "matched_custody:screen_parameters"),
    (_set("screen.tool_sha256s.selection", "missing"), "matched_custody:tool_sha256"),
    (_set("screen.exact_intent", {}), "matched_custody:screen:unknown_fields"),
    (_set("labels", []), "matched_custody:unknown_fields"),
    (_set("schema", "cloe-w2-matched-custody-record-v0"), "matched_custody:encoding"),
])
def test_custody_refuses_shape_and_pin_violations(mutate: Callable[[dict[str, Any]], object], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        _custody(generated_matched(), mutate).verify()


def test_custody_refuses_non_canonical_bytes() -> None:
    fixture = generated_matched()
    spaced = fixture.documents["custody"].replace(b",", b", ", 1)
    with pytest.raises(ValueError, match="matched_custody:encoding"):
        replace(fixture, documents=fixture.documents | {"custody": spaced}).verify()
