"""Stage the held-out evaluator and grader after the primary slot is spent, verifying bodies only.

The held-out body identity is the source/body digest set the sealed cohort commitment carries: the evaluator
archive must hash to ``commitment.evaluation_sha256`` and the grader archive to ``commitment.grading_sha256``;
``cohort.json`` must name the commitment's cohort, frame, cases and grading digests; ``cases.json`` is hashed
against ``commitment.cases_sha256`` and never decoded; every captured body must match its ``source-frame.json``
sha256 and git blob. The other evaluator members (``native-plans.json``, ``lexical-plans.json``,
``schedule.json``) are counted in the archive inventory only, never decoded, and the grader archive is copied as
opaque bytes. ``load_matched_input`` is deliberately not used, because it decodes the clue-derived members.

The projection recipe is the generated path's, applied to the held-out aliases: ``HELDOUT_BODY_IDENTITY`` and
``heldout_projection_policy`` reproduce ``make_body_identity()`` and ``synthetic_policy()`` exactly (a unit test
asserts parity), including their ``unit-body-`` strings; ``BodyIdentity`` admits no other non-registered
namespace. The reviewed envelope's commit and tree pin these values as source.

Ordering: both archives are verified against the commitment's digests and then staged into the guest roots
before ``cohort.json`` is checked. A later mismatch refusal therefore leaves committed bytes staged in the
role roots. Nothing is published from them: the slot is already spent, and the provisioner admits only an empty
roles root, so those roots are never reused and are left for the maintainer to remove.
Cohort-neutral: no test support and no qualification module is imported.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Any

from common_lore_index.graph.multi_source_records import graph_source_binding_id
from common_lore_index.retrieval.lexical_policy import PRODUCTION_MAX_AGGREGATE_INPUT_BYTES, PRODUCTION_MAX_PROJECTED_FILES
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy, ResolvedBindingPolicy
from retrieval_body_study_files import publish_member, read_pinned_root
from retrieval_body_values import BodyIdentity
from retrieval_supplement_primitives import check_keys
from retrieval_w5_matched_archive import read_matched_archive
from retrieval_w5_matched_design import DRY_COHORT
from retrieval_w5_matched_grade_process import GRADE_MEMBER
from retrieval_w5_matched_inputs import (
    _ALIAS, _SCOPE, CapturedFile, InputCommitment, _source_files, read_json, require_match,
)
from retrieval_w5_matched_launch import EVALUATOR_MEMBER
from w5_guest_member_publisher import bind_guest_member_publisher

EVALUATOR_SOURCE = "evaluator.tar"
GRADE_SOURCE = "grade.tar"
HELDOUT_GRAPH = "unit-body-canopy"
HELDOUT_BODY_IDENTITY = BodyIdentity("unit-body-catalog", "unit-body-corpus", "CLOE-W5-BODY1-UNIT", HELDOUT_GRAPH,
                                     "unit-body-")
_ARCHIVE_LIMIT = 1024 * 1024
_COHORT_FIELDS = ("cohort", "phase", "generation", "case_frame_sha256", "cases_sha256", "grading_commitment_sha256",
                  "runtime_authorized", "binding_policy")


def heldout_projection_policy(public: tuple[str, ...], denied: tuple[str, ...]) -> tuple[BodyProjectionPolicy,
                                                                                         dict[str, str]]:
    """The generated recipe's full policy and alias bindings, for the given public and denied aliases."""
    require_match(len(public) == len(denied) == 2 and not set(public) & set(denied)
                  and all(type(alias) is str and _ALIAS.fullmatch(alias) for alias in (*public, *denied)),
                  "w5_heldout_study_policy_aliases")
    bindings = {alias: graph_source_binding_id(HELDOUT_GRAPH, alias) for alias in public + denied}
    values = {}
    for alias, binding in bindings.items():
        privacy = "private-memory" if alias in denied else "public-dev"
        values[binding] = ResolvedBindingPolicy(binding, alias, "source", "folder", "public-dev", "public-dev",
                                                privacy, privacy, "full-authorized", "full-authorized")
    return BodyProjectionPolicy(
        graph_id=HELDOUT_GRAPH, selected_binding_ids=frozenset(bindings[alias] for alias in public), bindings=values,
        max_projected_files=PRODUCTION_MAX_PROJECTED_FILES,
        max_aggregate_input_bytes=PRODUCTION_MAX_AGGREGATE_INPUT_BYTES,
    ).validate(), bindings


@dataclass(frozen=True, slots=True)
class HeldOutBodies:
    commitment: InputCommitment
    public: tuple[str, ...]
    denied: tuple[str, ...]
    files: tuple[CapturedFile, ...]


def read_heldout_bodies(members: Mapping[str, bytes], commitment: InputCommitment) -> HeldOutBodies:
    """Verify the commitment's body digests; decode only ``cohort.json`` and ``source-frame.json``."""
    require_match(type(commitment) is InputCommitment and commitment.cohort != DRY_COHORT,
                  "w5_heldout_study_commitment")
    cohort: dict[str, Any] = check_keys(read_json(members, "cohort.json"), _COHORT_FIELDS, "w5_heldout_study_cohort")
    require_match(
        cohort["cohort"] == commitment.cohort and cohort["phase"] == "CLOE-W5-HELDOUT-COHORT1"
        and type(cohort["generation"]) is int and cohort["generation"] == 1 and cohort["runtime_authorized"] is False
        and cohort["case_frame_sha256"] == commitment.frame_sha256
        and cohort["grading_commitment_sha256"] == commitment.grading_sha256
        and cohort["cases_sha256"] == commitment.cases_sha256, "w5_heldout_study_cohort")
    # Hashed only: the case rows carry the clues and are never decoded on the owner side.
    require_match("cases.json" in members and sha256(members["cases.json"]).hexdigest() == commitment.cases_sha256,
                  "w5_heldout_study_cases")
    policy = cohort["binding_policy"]
    require_match(type(policy) is dict and len(policy) == 4 and all(
        type(key) is str and _ALIAS.fullmatch(key) is not None and value in _SCOPE for key, value in policy.items()
    ), "w5_heldout_study_binding_policy")
    public = tuple(sorted(key for key, value in policy.items() if value == "public-dev"))
    denied = tuple(sorted(key for key, value in policy.items() if value == "denied"))
    require_match(len(public) == len(denied) == 2, "w5_heldout_study_binding_policy")
    return HeldOutBodies(commitment, public, denied, _source_files(members, public))


@dataclass(frozen=True, slots=True)
class HeldOutStudyInputs:
    bodies: HeldOutBodies
    bindings: Mapping[str, str]
    policy: BodyProjectionPolicy
    publication_policy: BodyProjectionPolicy


def stage_heldout_study_inputs(
    *, source: Path, source_identity: tuple[int, int], mounts, captured: Path, commitment: InputCommitment,
    guest_uid: int, guest_gid: int,
) -> HeldOutStudyInputs:
    """Copy the two committed archives to /evaluator and /grader, then write the public working copy."""
    evaluator, grader = mounts["rank"]["/evaluator"], mounts["grade"]["/grader"]
    require_match(mounts["grade"]["/evaluator"].samefile(evaluator)
                  and not any(path.samefile(grader) for path in mounts["rank"].values())
                  and all(not any(path.iterdir()) for path in (evaluator, grader, captured))
                  and captured.resolve(strict=True) == captured
                  and all(not (captured.is_relative_to(path) or path.is_relative_to(captured))
                          for roles in mounts.values() for path in roles.values()), "w5_heldout_study_input_roots")
    with read_pinned_root(source, expected_identity=source_identity) as read:
        evaluation = read(EVALUATOR_SOURCE, max_bytes=_ARCHIVE_LIMIT, expected_sha256="sha256:"
                          + commitment.evaluation_sha256)
        grading = read(GRADE_SOURCE, max_bytes=_ARCHIVE_LIMIT, expected_sha256="sha256:" + commitment.grading_sha256)
    publisher = dict(guest_uid=guest_uid, guest_gid=guest_gid, maximum=_ARCHIVE_LIMIT)
    bind_guest_member_publisher(evaluator, **publisher)(EVALUATOR_MEMBER, evaluation)
    bind_guest_member_publisher(grader, **publisher)(GRADE_MEMBER, grading)
    # The archive verified here is the one the guests receive.
    bodies = read_heldout_bodies(read_matched_archive(evaluator, EVALUATOR_MEMBER,
                                                      expected_sha256=commitment.evaluation_sha256), commitment)
    policy, known = heldout_projection_policy(bodies.public, bodies.denied)
    bindings = {alias: known[alias] for alias in bodies.public}
    for item in bodies.files:
        publish_member(captured, f"{item.binding}/{item.path}", item.content)
    publication_policy = replace(policy, bindings={key: policy.bindings[key] for key in bindings.values()})
    return HeldOutStudyInputs(bodies, bindings, policy, publication_policy)
