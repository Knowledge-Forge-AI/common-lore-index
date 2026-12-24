"""Connect the rank capsule's pinned controls to the maintained rank entry."""

from hashlib import sha256

from retrieval_body_study_files import read_member
from retrieval_w5_matched_launch import MatchedRuntimeWitness
from retrieval_w5_matched_rank_plan import PLAN_LIMIT
from w5_native_entry_base import CONTROLS
from w5_publication_route_loader import RECIPE_MEMBER
from w5_rank_auxiliary import read_rank_auxiliary
from w5_rank_command_adapter import execute_rank_command
from w5_role_runtime_view import bind_runtime_view, read_native_command


def run_rank_guest(argv, *, bootstrap_sha256, runtime_receipt_sha256, rank_auxiliary_sha256):
    command = read_native_command()
    source, template, read_receipt = bind_runtime_view(
        CONTROLS, "rank", argv, command, bootstrap_sha256=bootstrap_sha256, runtime_receipt_sha256=runtime_receipt_sha256,
    )

    def controls(plan):
        return read_rank_auxiliary(CONTROLS, rank_auxiliary_sha256).bind_plan(plan)

    def observe_runtime():
        receipt = read_receipt()
        auxiliary = read_rank_auxiliary(CONTROLS, rank_auxiliary_sha256)
        recipe = read_member(CONTROLS, RECIPE_MEMBER, max_bytes=PLAN_LIMIT)
        return MatchedRuntimeWitness(
            source, template, auxiliary.worker_source_sha256(), receipt.artifact_profile_sha256,
            receipt.requirements_sha256, receipt.runtime_archive_sha256, sha256(recipe).hexdigest(),
        )

    return execute_rank_command(
        argv=argv, native_command=command, bootstrap_sha256=bootstrap_sha256, read_rank_controls=controls,
        observe_runtime=observe_runtime, observe_release_artifact=lambda: read_receipt().release_wheel_sha256,
    )
