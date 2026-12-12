"""Bind model cleanup to the exact worker response consumed by rank."""

from dataclasses import asdict, dataclass

from retrieval_body_study_files import read_member
from retrieval_semantic_generator_output_receipt import VerifiedWorkerResponse
from retrieval_semantic_generator_worker_contracts import ATTEMPT_ID_PATTERN
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match


MODEL_CLEANUP_LIMIT = 4096


def _wire_digest(value):
    require_match(type(value) is str and value.startswith("sha256:"), "w5_model_cleanup_digest")
    return digest_value(value[7:])


@dataclass(frozen=True, slots=True)
class ModelCleanupBinding:
    plan_sha256: str
    attempt_id: str
    request_sha256: str
    controller_admission_sha256: str
    worker_terminal_sha256: str

    def __post_init__(self):
        require_match(type(self.attempt_id) is str and ATTEMPT_ID_PATTERN.fullmatch(self.attempt_id) is not None,
                      "w5_model_cleanup_attempt")
        for pin in (self.plan_sha256, self.request_sha256, self.controller_admission_sha256, self.worker_terminal_sha256):
            require_match(digest_value(pin) == pin, "w5_model_cleanup_digest")

    @classmethod
    def for_response(cls, plan_sha256, response):
        require_match(type(response) is VerifiedWorkerResponse and response.generation is not None
                      and type(response.attempt_id) is str and ATTEMPT_ID_PATTERN.fullmatch(response.attempt_id) is not None,
                      "w5_model_cleanup_response")
        return cls(digest_value(plan_sha256), response.attempt_id, _wire_digest(response.request_sha256),
                   _wire_digest(response.controller_admission_sha256), _wire_digest(response.terminal_sha256))

    @property
    def member(self):
        return "model-cleanup-" + digest_value(self.plan_sha256) + ".json"

    def encoded(self):
        return canonical_bytes({"schema": "cloe-w5-model-cleanup-v1", **asdict(self)})


def verify_model_cleanup(root, expected):
    """Refuse missing, replaced, or replayed receipts from the host-only mount."""
    raw = read_member(root, expected.member, max_bytes=MODEL_CLEANUP_LIMIT)
    require_match(raw == expected.encoded(), "w5_model_cleanup_binding")


class WorkerCleanupCheck:
    """Require a verified receipt for the worker actually observed by rank."""

    def __init__(self, root):
        self._root = root
        self._expected = None

    def observe(self, plan_sha256, response):
        expected = ModelCleanupBinding.for_response(plan_sha256, response)
        require_match(self._expected in (None, expected), "w5_model_cleanup_response_drift")
        verify_model_cleanup(self._root, expected)
        self._expected = expected

    def proven(self):
        if self._expected is None:
            return False
        verify_model_cleanup(self._root, self._expected)
        return True
