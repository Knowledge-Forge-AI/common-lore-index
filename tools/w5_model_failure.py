"""Reduce a completed model refusal to a bounded, public-safe reason."""

from hashlib import sha256

from retrieval_body_study_files import read_member
from retrieval_semantic_generator_worker_protocol import RESPONSE_SCHEMA
from retrieval_supplement_primitives import strict_json

MARKER = "worker-preimport-failure"
MAX_CONTROL = 8192
EARLY = {
    b"source\n": "w5_model_preimport_source", b"admission\n": "w5_model_preimport_admission",
    b"dependencies\n": "w5_model_preimport_dependencies",
    b"runtime-import\n": "w5_model_preimport_runtime_import",
}
WORKER_REASONS = {
    "artifact_profile_identity_mismatch": "w5_model_artifact_profile_mismatch",
    "artifact_unreadable": "w5_model_artifact_unreadable",
    "missing_or_extra_artifact": "w5_model_artifact_census",
    "attempt_terminal_write_failed": "w5_model_terminal_write_failed",
    "attempt_admission_failed": "w5_model_attempt_admission_failed",
    "invalid_admission_schema": "w5_model_worker_admission_invalid",
    "admission_source_closure_mismatch": "w5_model_worker_source_mismatch",
    "runtime_unavailable": "w5_model_worker_runtime_unavailable",
    "runtime_mismatch": "w5_model_worker_runtime_mismatch",
    "runtime_load_failed": "w5_model_worker_runtime_load_failed",
    "runtime_provider": "w5_model_worker_runtime_provider",
    "runtime_graph": "w5_model_worker_runtime_graph",
    "runtime_inference_failed": "w5_model_worker_runtime_inference_failed",
    "runtime_numeric": "w5_model_worker_runtime_numeric",
    "runtime_drop": "w5_model_worker_runtime_drop",
    "runtime_failure": "w5_model_worker_runtime_failure",
    "tokenizer_refused": "w5_model_worker_tokenizer_refused",
    "tokenization_failed": "w5_model_worker_tokenization_failed",
    "runtime_shape": "w5_model_worker_runtime_shape",
    "runtime_accounting": "w5_model_worker_runtime_accounting",
    "component_execution_failed": "w5_model_worker_execution_failed",
}


def payload_digest(raw):
    return "sha256:" + sha256(raw).hexdigest()


def failure_code(root, *, attempt, request, admission):
    """Accept only a bound worker receipt or an exact fixed bootstrap marker."""
    if (root / MARKER).exists():
        return EARLY.get(read_member(root, MARKER, max_bytes=32), "w5_model_preimport_unknown")
    terminal_raw = read_member(root, f"{attempt}/terminal.json", max_bytes=MAX_CONTROL)
    terminal = strict_json(terminal_raw, maximum_bytes=MAX_CONTROL)
    if type(terminal) is not dict or terminal.get("status") != "failed":
        return "w5_model_runner_exit"
    report_raw = read_member(root, f"{attempt}/report.json", max_bytes=MAX_CONTROL)
    if terminal.get("report_sha256") != payload_digest(report_raw):
        return "w5_model_runner_exit"
    report = strict_json(report_raw, maximum_bytes=MAX_CONTROL)
    if type(report) is not dict or (report.get("schema"), report.get("status"), report.get("request_sha256"),
                                    report.get("controller_admission_sha256")) != (
        RESPONSE_SCHEMA, "failed", payload_digest(request), payload_digest(admission),
    ) or terminal_raw != read_member(root, f"{attempt}/terminal.json", max_bytes=MAX_CONTROL):
        return "w5_model_runner_exit"
    reason = report.get("reason")
    return WORKER_REASONS.get(reason, "w5_model_worker_other_failure") if type(reason) is str else "w5_model_runner_exit"
