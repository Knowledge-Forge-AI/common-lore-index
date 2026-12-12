"""Unrelated synthetic input, policy and operand builders for the matched adapter.

The generated archives and policy live in the tools-owned
``w5_synthetic_matched_archives`` module and are re-exported here.
"""

from collections.abc import Mapping
from dataclasses import replace
import json
from pathlib import Path

from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.query_contracts import QueryMode
from common_lore_index_test_support.retrieval_body_admission_fixtures import make_body_publication
from retrieval_semantic_fusion import FileIdentityTuple
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_attempt import FitObservation, RankCoverage, RankedObservation, SlotPlan, publication_pair_sha256
from retrieval_w5_matched_design import Arm, Slot
from retrieval_w5_matched_inputs import MatchedInput, load_matched_input
from retrieval_w5_matched_publications import (
    CaptureReadback, MatchedPublications, ObservedPublication, ProjectedFileWitness, bind_matched_publications, full_policy_digest, refusal_for,
)
from w5_synthetic_matched_archives import ABSENT as ABSENT
from w5_synthetic_matched_archives import DENIED as DENIED
from w5_synthetic_matched_archives import EVALUATOR as EVALUATOR
from w5_synthetic_matched_archives import GRADE as GRADE
from w5_synthetic_matched_archives import MATCH as MATCH
from w5_synthetic_matched_archives import NATIVE_QUALIFICATION_COHORT as NATIVE_QUALIFICATION_COHORT
from w5_synthetic_matched_archives import PUBLIC as PUBLIC
from w5_synthetic_matched_archives import REFUSAL as REFUSAL
from w5_synthetic_matched_archives import SyntheticArchives as SyntheticArchives
from w5_synthetic_matched_archives import make_native_qualification_archives as make_native_qualification_archives
from w5_synthetic_matched_archives import make_synthetic_archives as make_synthetic_archives
from w5_synthetic_matched_archives import synthetic_policy as synthetic_policy
from w5_synthetic_matched_archives import synthetic_tar as synthetic_tar


def captured_fixture(
    inputs: MatchedInput, policy: BodyProjectionPolicy, pin: VerifiedPublicationPin, bindings: Mapping[str, str],
) -> CaptureReadback:
    """Explicit unit double. The integration owner obtains witnesses from both stores."""
    snapshots = pin.snapshot_by_binding()
    pg = pin.backend == "postgresql"
    return CaptureReadback(
        digest_json(pin.to_dict()).removeprefix("sha256:"), full_policy_digest(policy),
        tuple(ProjectedFileWitness(FileIdentityTuple(bindings[row.binding], snapshots[bindings[row.binding]][1], row.path),
                                  row.sha256, int(pg)) for row in inputs.files),
        "synthetic-lexical" if pg else None, "unused-in-functional-proof" if pg else None,
    )


def ready_fit(pair: MatchedPublications) -> FitObservation:
    return FitObservation(
        pair.inputs.commitment.evaluation_sha256, publication_pair_sha256(pair),
        {(row.binding, row.path): (8,) for row in pair.inputs.files},
        {task.case.ordinal: 5 for task in pair.inputs.tasks if refusal_for(task, Arm.FUSION) is None}, 4096,
        {slot: True for slot in pair.inputs.slots if slot.arm is not Arm.FUSION
         and refusal_for(pair.inputs.tasks[slot.ordinal - 1], slot.arm) is None},
    )


def synthetic_result(pair: MatchedPublications, slot: Slot) -> RankedObservation:
    pin = pair.pin_for(slot.arm)
    capture = pair.postgres_capture
    ordinal = slot.ordinal
    hits: tuple[FileIdentityTuple, ...] = ()
    if ordinal <= 16 or ordinal in (19, 20, 23):
        key = pair.binding_ids["elm"]
        path = f"specimen_{0 if ordinal == 23 else ordinal % 12}.py"
        hits = (FileIdentityTuple(key, pin.snapshot_by_binding()[key][1], path),)
    mode = QueryMode.LITERAL_CAPTURED_TEXT if slot.arm is Arm.NATIVE or ordinal >= 23 else QueryMode.RANKED_DISCOVERY
    return RankedObservation(
        ObservedPublication(pin.publication_bundle_id, pin.snapshot_manifest_id, pin.run_id,
                            capture.lexical_generation_id if slot.arm is not Arm.NATIVE else None,
                            capture.vector_generation_id if slot.arm is Arm.FUSION else None),
        hits, RankCoverage.COMPLETE, mode, slot.arm is Arm.NATIVE and ordinal < 23,
    )


def bind_synthetic_w5(tmp_path: Path, *, cohort: str = "synthetic-matched"):
    root = tmp_path / "custody"
    archives = make_synthetic_archives()
    renamed = cohort != "synthetic-matched"
    if renamed:
        content = json.loads(archives.evaluator["cohort.json"])
        archives.evaluator["cohort.json"] = canonical_bytes(content | {"cohort": cohort})
    commitment = replace(archives.write(root, include_grade=not renamed), cohort=cohort)
    inputs = load_matched_input(root, EVALUATOR, commitment)
    policy, ids = synthetic_policy()
    sqlite, sqlite_live = make_body_publication(policy=policy)
    postgres, postgres_live = make_body_publication(policy=policy, backend="postgresql")
    captures = [captured_fixture(inputs, policy, pin, ids) for pin in (sqlite, postgres)]
    pair = bind_matched_publications(
        inputs, sqlite=sqlite, postgres=postgres, sqlite_policy=policy, postgres_policy=policy,
        expected_policy_sha256=full_policy_digest(policy),
        read_sqlite_capture=lambda: captures[0], read_postgres_capture=lambda: captures[1],
    )
    ledger = tmp_path / "ledger"
    ledger.mkdir(mode=0o700)
    return pair, root, ledger, captures, sqlite_live, postgres_live


def synthetic_w5_vector_slot(pair: MatchedPublications, ordinal: int = 1, arm: Arm = Arm.FUSION) -> SlotPlan:
    task = pair.inputs.tasks[ordinal - 1]
    return SlotPlan(Slot(ordinal, arm), task, None, tuple(pair.binding_ids[alias] for alias in task.bindings))
