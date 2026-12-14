"""W2 seal checks for step 4b's documents and custody record v3's cell and exposure sections (W2-RERUN-4, ADR 0241;
W2-SUPP-4, ADR 0242).

**Final record** (``final_record``). It is read with ``cell_record.read_cell_feasibility`` against the catalog's
tasks and the allocation's planned floors and floor cells, every census count recomputed from its rows, and the planned
census taken from the sealed allocation bytes, which must be allocation v2 (ADR 0243). It must bind
the sealed selection, catalog, destinations and exposure and the consumed exclusions, and follow that document's
iteration (``w2_seal:cell_feasibility``). Unreachable planned gold on a baseline arm then refuses
``w2_seal:gold_reachability`` (checked before the verdict); a verdict other than ``feasible`` refuses
``w2_seal:cell_feasibility``. Unreachable gold on a non-baseline arm alone does not refuse.

**Prior chain and ``excluded_by_arm``** (``prior_chain``). The custodian supplies the records of iterations 1 to
``k - 1``. Because the exclusions writer is cumulative and deterministic, every earlier document ``E_j`` is rebuilt
from the consumed ``E_{k-1}``: its rows with iteration at most ``j``, chained by digest from the canonical empty
document. Each record ``j`` must be ``infeasible`` at iteration ``j`` and consume ``E_{j-1}``, and the rows its routes'
``attribution`` derives, minus ``E_{j-1}``'s, must be exactly the rows of iteration ``j``. The rebuilt ``E_{k-1}`` must
be the consumed bytes. ``excluded_by_arm[arm][reason]`` counts the rows of reason ``reason`` that a route on ``arm``
derived in the iteration that added them: a row derived on two arms counts once on each, and a row re-derived later
is not counted again. Any defect refuses ``w2_seal:cell_feasibility``.

**Outcome exposure** (``outcome_parties``). The prompter (kind ``custodian``, the same identifier as
``case_exposure``'s), the design dispatch's planner, plan reviewer, producer, work reviewer and closeout, and the
supplement design dispatch's five roles (custody record v3), each a ``dispatch_run`` identified by the digest of its
run record, read here, and every role present (``w2_seal:outcome_parties``). No outcome-exposed run may also be an
author run of ``case_exposure`` (``w2_seal:outcome_authors``); the record adds ``repository_public: true``.

**Prior attempts** (``prior_attempts``). Attempt 1's binding and scorecard files are hashed, not parsed: ADR 0241
decision 5 keeps attempt 1's artifacts out of attempt 2 except for digests (``w2_seal:prior_attempt``). Attempt 2's
row is built by ``retrieval_evaluation_w2_seal_supplement.attempt_2``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_matched_custody_supplement import AUTHOR_ROLES, OUTCOME_PARTY_KINDS_V3
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS, EXCLUSIONS_SCHEMA, CellExclusions, parse_exclusions
from retrieval_evaluation_w2_seal_inputs import read_custody_file, run_record_identifier
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, require

FEASIBILITY = "w2_seal:cell_feasibility"
GOLD = "w2_seal:gold_reachability"
OUTCOME = "w2_seal:outcome_parties"
PRIOR = "w2_seal:prior_attempt"
OUTCOME_ROLES: tuple[str, ...] = tuple(role for role, kind in OUTCOME_PARTY_KINDS_V3.items() if kind == "dispatch_run")
Key = tuple[object, str]


def final_record(raw: bytes, *, allocation_raw: bytes, tasks: Sequence[EvaluationTask],
                 memberships: Mapping[tuple[str, str], str], floor_keys: Mapping[bytes, str],
                 digests: Mapping[str, str], consumed_raw: bytes) -> cell_record.CellRecord:
    """The final record, bound to the sealed documents, with no baseline gold unreachable and verdict ``feasible``."""
    record = cell_record.read_cell_feasibility(
        raw, allocation_raw=allocation_raw, planned=cell_record.planned_by_index(tasks, memberships),
        floor_keys=floor_keys, tasks=tasks, code=FEASIBILITY)
    consumed = parse_exclusions(consumed_raw, FEASIBILITY)
    bound = {name: value for name, value in record.digests.items() if name != "nonce_sha256"}
    require(bound == dict(digests) and record.iteration == consumed.iterations + 1, FEASIBILITY)
    require(record.census["baseline_unreachable_gold"] == 0, GOLD)
    require(record.verdict == "feasible", FEASIBILITY)
    return record


def _rebuilt(consumed: CellExclusions, iteration: int, previous: bytes) -> bytes:
    """The cumulative document after ``iteration``: the consumed rows up to it, chained to ``previous``."""
    if iteration == 0:
        return EMPTY_EXCLUSIONS
    return canonical_bytes({
        "schema": EXCLUSIONS_SCHEMA, "previous_sha256": digest_bytes(previous), "iterations": iteration,
        "excluded": [{"commitment": name, "reason": reason, "iteration": number}
                     for name, reason, number in consumed.excluded if number <= iteration],
        "incompatible": [{"members": list(members), "reason": reason, "iteration": number}
                         for members, reason, number in consumed.incompatible if number <= iteration],
    }, ascii_only=True)


def _rows(consumed: CellExclusions) -> dict[Key, int]:
    return {**{(name, reason): number for name, reason, number in consumed.excluded},
            **{(members, reason): number for members, reason, number in consumed.incompatible}}


def _derived(record: cell_record.CellRecord) -> dict[Key, set[str]]:
    """Each row the record's routes derived, with the arms that derived it."""
    arms: dict[Key, set[str]] = {}
    for route in record.routes:
        reasons, sets = cell_record.read_attribution(route["attribution"], FEASIBILITY)
        for key in [*((route["own"], reason) for reason in reasons), *sets]:
            arms.setdefault(key, set()).add(route["arm"])
    return arms


def prior_chain(prior_raws: Sequence[bytes], consumed_raw: bytes, *, allocation_raw: bytes,
                planned: Sequence[Mapping[str, str]], floor_keys: Mapping[bytes, str]) -> dict[str, dict[str, int]]:
    """``excluded_by_arm`` from every earlier iteration's record, after checking the chain to the consumed document."""
    consumed = parse_exclusions(consumed_raw, FEASIBILITY)
    require(len(prior_raws) == consumed.iterations, FEASIBILITY)
    rows = _rows(consumed)
    counts = {arm: dict.fromkeys(cell_record.REASONS, 0) for arm in W3_DEFAULT_ARMS}
    previous = EMPTY_EXCLUSIONS
    for iteration, raw in enumerate(prior_raws, start=1):
        record = cell_record.read_cell_feasibility(raw, allocation_raw=allocation_raw, planned=planned,
                                                   floor_keys=floor_keys, code=FEASIBILITY)
        require(record.iteration == iteration and record.verdict == "infeasible"
                and record.digests["prior_exclusions_sha256"] == digest_bytes(previous), FEASIBILITY)
        derived = _derived(record)
        before = {key for key, number in rows.items() if number < iteration}
        added = {key for key, number in rows.items() if number == iteration}
        require(set(derived) - before == added, FEASIBILITY)
        for key in added:
            for arm in derived[key]:
                counts[arm][key[1]] += 1
        previous = _rebuilt(consumed, iteration, previous)
    require(previous == consumed_raw, FEASIBILITY)
    return counts


def eligible_after_exclusions(overlap: Mapping[str, Any], consumed_raw: bytes) -> int:
    """Selection v2's eligible census: the overlap receipt's ``eligible`` set minus the excluded candidates."""
    return len(set(overlap["eligible"]) - parse_exclusions(consumed_raw, FEASIBILITY).excluded_commitments())


def outcome_parties(runs: Sequence[tuple[str, object]], prompter: str) -> list[dict[str, Any]]:
    """``outcome_exposure.parties``: the prompter and every design-dispatch role, sorted by canonical bytes."""
    parties = [{"role": "prompter", "kind": "custodian", "identifier": prompter, "tunes_retrieval": False}]
    seen: set[tuple[str, str]] = set()
    for role, path in runs:
        require(role in OUTCOME_ROLES, OUTCOME)
        identifier = run_record_identifier(path, input_code=OUTCOME, precomputed_code=OUTCOME)
        require((role, identifier) not in seen, OUTCOME)
        seen.add((role, identifier))
        parties.append({"role": role, "kind": "dispatch_run", "identifier": identifier, "tunes_retrieval": False})
    require({role for role, _ in seen} == set(OUTCOME_ROLES), OUTCOME)
    return sorted(parties, key=lambda party: canonical_bytes(party, ascii_only=True))


def outcome_exposure(runs: Sequence[tuple[str, object]], prompter: str,
                     case_parties: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Custody record v3's ``outcome_exposure``: no outcome-exposed run is an author run."""
    parties = outcome_parties(runs, prompter)
    authors = {party["identifier"] for party in case_parties if party["role"] in AUTHOR_ROLES}
    require(authors.isdisjoint(party["identifier"] for party in parties), "w2_seal:outcome_authors")
    return {"parties": parties, "attested_by": "custodian", "repository_public": True}


def prior_attempts(binding: object, scorecard: object) -> list[dict[str, str]]:
    """The one ``prior_attempts`` row: attempt 1's binding and scorecard file digests, neither file parsed."""
    require(isinstance(binding, Path) and isinstance(scorecard, Path), PRIOR)
    digests = [digest_bytes(read_custody_file(path, MAX_JSON_BYTES)) for path in (binding, scorecard)]
    require(digests[0] != digests[1], PRIOR)
    return [{"attempt_id": custody.PRIOR_ATTEMPT_ID, "binding_sha256": digests[0], "scorecard_sha256": digests[1],
             "disposition": custody.PRIOR_DISPOSITION}]


def read_prior_records(paths: Sequence[object]) -> list[bytes]:
    """The custodian's earlier-iteration records, read as custody files."""
    require(all(isinstance(path, Path) for path in paths), FEASIBILITY)
    return [read_custody_file(path, MAX_JSON_BYTES) for path in paths]
