"""Stage generated evaluator, grader and captured sources on distinct roots."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from retrieval_body_study_files import publish_member, read_member
from retrieval_body_unit_identity import make_body_identity
from retrieval_w5_matched_design import DRY_COHORT
from retrieval_w5_matched_grade_process import GRADE_MEMBER
from retrieval_w5_matched_inputs import load_matched_input, require_match
from retrieval_w5_matched_launch import EVALUATOR_MEMBER
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_native_qualification_authority import require_native_qualification_commitment
from w5_synthetic_matched_archives import EVALUATOR, GRADE, make_native_qualification_archives, make_synthetic_archives, synthetic_policy


def stage_generated_study_inputs(*, mounts, captured: Path, guest_uid: int, guest_gid: int):
    """Keep ground truth off rank mounts and materialize only generated public sources."""
    return _stage_inputs(
        mounts=mounts, captured=captured, guest_uid=guest_uid, guest_gid=guest_gid,
        make_archives=make_synthetic_archives, verify_commitment=_verify_dry_commitment,
    )


def stage_native_qualification_study_inputs(*, mounts, captured: Path, guest_uid: int, guest_gid: int,
                                            make_archives=make_native_qualification_archives):
    """Stage only a built-in generated qualification evaluator and grader pair.

    ``make_archives`` selects one of the two generated qualification cohorts (W5REC-R7); the commitment check
    refuses any other cohort.
    """
    return _stage_inputs(
        mounts=mounts, captured=captured, guest_uid=guest_uid, guest_gid=guest_gid,
        make_archives=make_archives,
        verify_commitment=require_native_qualification_commitment,
    )


def _verify_dry_commitment(commitment):
    require_match(commitment.cohort == DRY_COHORT, "w5_generated_study_input_cohort")


def _stage_inputs(*, mounts, captured, guest_uid, guest_gid, make_archives, verify_commitment):
    evaluator = mounts["rank"]["/evaluator"]
    grader = mounts["grade"]["/grader"]
    require_match(mounts["grade"]["/evaluator"].samefile(evaluator)
                  and not any(path.samefile(grader) for path in mounts["rank"].values())
                  and all(not any(path.iterdir()) for path in (evaluator, grader, captured))
                  and captured.resolve(strict=True) == captured
                  and all(not (captured.is_relative_to(path) or path.is_relative_to(captured))
                          for roles in mounts.values() for path in roles.values()), "w5_generated_study_input_roots")
    maximum = 1024 * 1024
    publisher = dict(guest_uid=guest_uid, guest_gid=guest_gid, maximum=maximum)
    publish_evaluation = bind_guest_member_publisher(evaluator, **publisher)
    publish_grading = bind_guest_member_publisher(grader, **publisher)
    with TemporaryDirectory(dir=captured.parent, prefix=".w5-generated-archive-") as temporary:
        generated = Path(temporary) / "source"
        commitment = make_archives().write(generated)
        verify_commitment(commitment)
        evaluation = read_member(generated, EVALUATOR, max_bytes=maximum,
                                 expected_sha256="sha256:" + commitment.evaluation_sha256)
        grading = read_member(generated, GRADE, max_bytes=maximum, expected_sha256="sha256:" + commitment.grading_sha256)
    publish_evaluation(EVALUATOR_MEMBER, evaluation)
    publish_grading(GRADE_MEMBER, grading)
    inputs = load_matched_input(evaluator, EVALUATOR_MEMBER, commitment)
    policy, known = synthetic_policy()
    bindings = {alias: known[alias] for alias in inputs.public_bindings}
    require_match(set(bindings.values()) == policy.selected_binding_ids
                  and set(bindings).isdisjoint(inputs.denied_bindings), "w5_generated_study_input_bindings")
    for item in inputs.files:
        publish_member(captured, f"{item.binding}/{item.path}", item.content)
    publication_policy = replace(policy, bindings={key: policy.bindings[key] for key in bindings.values()})
    return inputs, make_body_identity(), bindings, policy, publication_policy
