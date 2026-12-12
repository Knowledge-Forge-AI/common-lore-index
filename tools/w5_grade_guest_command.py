"""Connect the grade capsule's pinned controls to the maintained grade entry."""

from retrieval_w5_matched_grade_process import GraderRuntimeWitness
from w5_grade_command_adapter import execute_grade_command
from w5_native_entry_base import CONTROLS
from w5_role_runtime_view import bind_runtime_view, read_native_command


def run_grade_guest(argv, *, bootstrap_sha256, runtime_receipt_sha256):
    command = read_native_command()
    source, template, read_receipt = bind_runtime_view(
        CONTROLS, "grade", argv, command, bootstrap_sha256=bootstrap_sha256, runtime_receipt_sha256=runtime_receipt_sha256,
    )

    def observe_runtime():
        return GraderRuntimeWitness(source, template, read_receipt().runtime_archive_sha256)

    return execute_grade_command(
        argv=argv, native_command=command, bootstrap_sha256=bootstrap_sha256, observe_runtime=observe_runtime,
        observe_release_artifact=lambda: read_receipt().release_wheel_sha256,
    )
