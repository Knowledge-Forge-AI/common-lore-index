"""Verifier child V_x of the W5 preflight diagnostic: its container entry (ADR 0244; recovery spec 5.1).

V_x reads, from ``/request``, the exact request bytes the controller relayed and the controller's closed
expectations (``w5_preflight_diagnostic_inputs``): the request digest, the controller-admission digest of the packet
the controller built, the artifact-profile pin and the worker source closure the envelope pins. It reads the five
members of the one response under ``/response/<attempt id>``, verifies them with ``verify_split_response`` (the
unchanged parser, then ``check_embedding`` and ``check_generation_cost``), removes the response whether or not it
verified, verifies the removal, and writes only ``output.json`` and ``removal.json``. It runs as the worker's uid:gid
with no network. It never receives the other mode's request or response, the preparation, a file map or a slot plan.
"""

from collections.abc import Mapping, Sequence
import os
from pathlib import Path
import sys

from retrieval_body_study_files import publish_member, read_member
from retrieval_public_text_sources import closure_identity
from retrieval_semantic_generator_worker_protocol import MAX_REQUEST_BYTES
from retrieval_semantic_raw_component_io import MODEL_MEMBERS, read_model_members
from retrieval_w5_matched_inputs import require_match
from w5_preflight_diagnostic_inputs import (
    EXPECTATIONS_MEMBER, INPUT_LIMIT, MODES, OUTPUT_MEMBER, REMOVAL_MEMBER, REQUEST_MEMBER, read_verifier_expectations,
    removal_record,
)
from w5_preflight_diagnostic_verifier import verify_split_response

ROOTS = {"request": Path("/request"), "response": Path("/response"), "output": Path("/output")}


def run_child(mode: str, roots: Mapping[str, Path]) -> dict[str, bytes]:
    expectations = read_verifier_expectations(read_member(roots["request"], EXPECTATIONS_MEMBER,
                                                          max_bytes=INPUT_LIMIT))
    require_match(expectations["mode"] == mode, "w5_diagnostic_verifier_mode")
    closure_identity("worker", expectations["source_closure"])
    request_raw = read_member(roots["request"], REQUEST_MEMBER, max_bytes=MAX_REQUEST_BYTES,
                              expected_sha256=expectations["request_sha256"])
    response = roots["response"]
    attempt = response / expectations["attempt_id"]
    require_match(sorted(os.listdir(response)) == [expectations["attempt_id"]] and not attempt.is_symlink(),
                  "w5_diagnostic_verifier_response_set")
    try:
        members = dict(read_model_members(attempt))
        output = verify_split_response(
            mode=mode, request_raw=request_raw, members=members,
            expected_request_sha256=expectations["request_sha256"],
            expected_controller_admission_sha256=expectations["controller_admission_sha256"],
            expected_artifact_profile_identity=expectations["artifact_profile_identity"],
            expected_source_closure=expectations["source_closure"],
        )
    finally:
        # The response is removed whether or not it verified; no vector outlives the child.
        for name in MODEL_MEMBERS:
            (attempt / name).unlink(missing_ok=True)
        attempt.rmdir()
    require_match(not os.listdir(response), "w5_diagnostic_verifier_removal")
    return {OUTPUT_MEMBER: output, REMOVAL_MEMBER: removal_record(mode=mode, attempt_id=expectations["attempt_id"])}


def main(argv: Sequence[str] | None = None) -> int:
    """Container entry: ``<mode>``; reads ``/request`` and ``/response`` and writes only ``/output``."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    require_match(len(arguments) == 1 and arguments[0] in MODES, "w5_diagnostic_verifier_mode")
    for name, raw in run_child(arguments[0], ROOTS).items():
        publish_member(ROOTS["output"], name, raw)
    return 0


if __name__ == "__main__":  # pragma: no cover - container entry
    raise SystemExit(main())
