"""Launch the approved model worker and read only its closed output backing."""

from dataclasses import dataclass
from hashlib import sha256

from retrieval_body_study_files import read_member
from retrieval_semantic_bridge_transport import ReadyEvent
from retrieval_semantic_generator_worker_protocol import MAX_ADMISSION_BYTES, MAX_REQUEST_BYTES, parse_worker_request
from retrieval_semantic_raw_component_io import read_model_members
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_host_evidence_backing import host_evidence_identity
from w5_model_failure import failure_code
from w5_model_worker_preimport import launch_argv, verify_capsule
from w5_native_rank_driver import ClosedModelRun
from w5_native_role_lifecycle import RoleExit
from w5_role_command_envelope import role_command_template_sha256


@dataclass(frozen=True, slots=True)
class ModelInputPins:
    bootstrap: str
    source_manifest: str
    requirements: str
    artifact_profile: str


def bind_native_model_runner(launch, *, runtime, mounts, bootstrap, pins):
    """Use the same fresh output mount for ownership, launch and response readback."""
    require_match(type(pins) is ModelInputPins and type(bootstrap) is bytes
                  and sha256(bootstrap).hexdigest() == digest_value(pins.bootstrap), "w5_model_runner_bootstrap")
    roots = dict(mounts)
    watched = {name: host_evidence_identity(roots[name], runtime.uid) for name in ("/request", "/admission", "/response")}
    require_match(len(set(watched.values())) == len(watched), "w5_model_runner_root_alias")
    entered = False
    publish_request = bind_guest_member_publisher(roots["/request"], guest_uid=runtime.uid, guest_gid=runtime.gid,
                                                  maximum=MAX_REQUEST_BYTES)
    publish_admission = bind_guest_member_publisher(roots["/admission"], guest_uid=runtime.uid, guest_gid=runtime.gid,
                                                    maximum=MAX_ADMISSION_BYTES)

    def verify_backings():
        require_match({name: host_evidence_identity(roots[name], runtime.uid) for name in watched} == watched,
                      "w5_model_runner_mount_drift")

    def run(ready, request, admission):
        nonlocal entered
        require_match(not entered, "w5_model_runner_replay")
        entered = True
        require_match(type(ready) is ReadyEvent and type(request) is bytes
                      and 0 < len(request) == ready.request_bytes <= MAX_REQUEST_BYTES
                      and "sha256:" + sha256(request).hexdigest() == ready.request_sha256
                      and type(admission) is bytes and 0 < len(admission) <= MAX_ADMISSION_BYTES,
                      "w5_model_runner_request")
        document, _ = parse_worker_request(request)
        require_match(document["attempt_id"] == ready.attempt_id
                      and document["artifact_profile_identity"] == "sha256:" + digest_value(pins.artifact_profile),
                      "w5_model_runner_request_profile")
        verify_backings()
        require_match(not any(any(roots[name].iterdir()) for name in watched), "w5_model_runner_stale_mount")
        manifest_hash = "sha256:" + digest_value(pins.source_manifest)
        manifest = read_member(roots["/control"], "worker-source-manifest.json", max_bytes=65536,
                               expected_sha256=manifest_hash)
        verify_capsule(roots["/source"], manifest, manifest_hash)
        publish_request("request.json", request)
        publish_admission("admission.json", admission)
        command = launch_argv(bootstrap, manifest_hash, "sha256:" + sha256(admission).hexdigest(),
                              "sha256:" + digest_value(pins.requirements))
        started = None

        def observe_start(identifier):
            nonlocal started
            require_match(started is None, "w5_model_runner_start_replay")
            started = identifier
            return False

        exit_ = launch("model", command, approved_command_sha256=role_command_template_sha256(command),
                       interrupt=observe_start)
        require_match(started is not None and type(exit_) is RoleExit
                      and (exit_.identifier, exit_.image, exit_.phase) == (started, runtime.image, runtime.phase)
                      and type(exit_.exit_code) is int, "w5_model_runner_exit_identity")
        verify_backings()
        require_match(exit_.oom_killed is False, "w5_model_runner_out_of_memory")
        require_match(exit_.interrupted is False, "w5_model_runner_interrupted")
        if exit_.exit_code != 0:
            try:
                reason = failure_code(roots["/response"], attempt=ready.attempt_id, request=request, admission=admission)
            except (OSError, ValueError):
                reason = "w5_model_runner_exit"
            verify_backings()
            raise ValueError("matched_input:" + reason)
        response = roots["/response"] / ready.attempt_id
        require_match(set(roots["/response"].iterdir()) == {response}, "w5_model_runner_output_scope")
        members = dict(read_model_members(response))
        verify_backings()
        require_match(set(roots["/response"].iterdir()) == {response}, "w5_model_runner_output_scope")
        assert started is not None
        return ClosedModelRun(started, exit_, members | {"request.json": request, "admission.json": admission})

    return run
