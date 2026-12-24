"""The verifier-child output of the W5 preflight diagnostic (ADR 0244; recovery spec section 5.1).

A verifier child V_D or V_Q parses one single-mode worker response and returns only this record: the ordered
``(record_id, mode, token_count_before_limit, truncated)`` tuples, ``cost.model_input_bytes``, ``partial``, and the
response's identity digests and counts. No vector, text or timing crosses. The host relays the bytes opaquely to the
measurement guest P, which reads them here. This module is standard library only and imports no output parser.

``read_verifier_output`` requires every token count to be at least 1, because ``check_embedding`` (which every
verifier output has passed) requires ``before > 0``; a zero-token record therefore never reaches P from a child, and
``T4`` stays an invariant (spec section 4.2).
"""

from collections.abc import Sequence
from dataclasses import dataclass
import json
import re
from typing import Any

VERIFIER_OUTPUT_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-verifier-output-v1"
MODES = ("document", "query")
MAX_RECORDS = 500               # the worker's record cap (``parse_worker_request``)
MAX_RECORD_ID = 512             # the worker's record-id cap
MODEL_MAX_TOKENS = 512          # ``retrieval_semantic_generator_kernel_contracts.MODEL_MAX_TOKENS``
MAX_TOKENS = 2**31 - 1
MAX_MODEL_INPUT_BYTES = 2**31 - 1
MAX_OUTPUT_BYTES = 1024 * 1024
IDENTITY_FIELDS = ("request_sha256", "controller_admission_sha256", "input_identity",
                   "representation_report_identity", "publication_identity", "artifact_profile_identity")
_FIELDS = ("schema", "mode", *IDENTITY_FIELDS, "record_count", "document_count", "query_count", "partial",
           "model_input_bytes", "records")
_DIGEST = re.compile(r"\Asha256:[0-9a-f]{64}\Z")


@dataclass(frozen=True, slots=True)
class VerifiedRecord:
    record_id: str
    mode: str
    token_count_before_limit: int
    truncated: bool


@dataclass(frozen=True, slots=True)
class VerifierOutput:
    mode: str
    request_sha256: str
    controller_admission_sha256: str
    input_identity: str
    representation_report_identity: str
    publication_identity: str
    artifact_profile_identity: str
    partial: bool
    model_input_bytes: int
    records: tuple[VerifiedRecord, ...]


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError("matched_input:" + code)


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def _record(value: object, mode: str) -> VerifiedRecord:
    _require(type(value) is list and len(value) == 4, "w5_diagnostic_verifier_record")
    assert isinstance(value, list)
    record_id, record_mode, before, truncated = value
    _require(type(record_id) is str and 0 < len(record_id) <= MAX_RECORD_ID and record_mode == mode
             and type(before) is int and 0 < before <= MAX_TOKENS and type(truncated) is bool
             and truncated == (before > MODEL_MAX_TOKENS), "w5_diagnostic_verifier_record")
    return VerifiedRecord(record_id, mode, before, truncated)


def _validated(value: object, mode: str) -> VerifierOutput:
    _require(mode in MODES, "w5_diagnostic_verifier_mode")
    _require(isinstance(value, dict) and set(value) == set(_FIELDS), "w5_diagnostic_verifier_output")
    assert isinstance(value, dict)
    _require(value["schema"] == VERIFIER_OUTPUT_SCHEMA and value["mode"] == mode, "w5_diagnostic_verifier_output")
    _require(all(type(value[name]) is str and _DIGEST.fullmatch(value[name]) is not None
                 for name in IDENTITY_FIELDS), "w5_diagnostic_verifier_identity")
    rows = value["records"]
    _require(type(rows) is list and 0 < len(rows) <= MAX_RECORDS, "w5_diagnostic_verifier_records")
    records = tuple(_record(row, mode) for row in rows)
    _require(len({record.record_id for record in records}) == len(records), "w5_diagnostic_verifier_records")
    expected_counts = (len(records), len(records) if mode == "document" else 0, len(records) if mode == "query" else 0)
    _require(all(type(value[name]) is int for name in ("record_count", "document_count", "query_count"))
             and (value["record_count"], value["document_count"], value["query_count"]) == expected_counts,
             "w5_diagnostic_verifier_counts")
    _require(type(value["partial"]) is bool and value["partial"] == any(record.truncated for record in records),
             "w5_diagnostic_verifier_partial")
    _require(type(value["model_input_bytes"]) is int and 0 < value["model_input_bytes"] <= MAX_MODEL_INPUT_BYTES,
             "w5_diagnostic_verifier_bytes")
    return VerifierOutput(mode, value["request_sha256"], value["controller_admission_sha256"],
                          value["input_identity"], value["representation_report_identity"],
                          value["publication_identity"], value["artifact_profile_identity"], value["partial"],
                          value["model_input_bytes"], records)


def encode_verifier_output(
    *, mode: str, identities: dict[str, str], records: Sequence[tuple[str, str, int, bool]], partial: bool,
    model_input_bytes: int,
) -> bytes:
    """Canonical bytes of one child's output; validated before they leave the child."""
    _require(type(identities) is dict and set(identities) == set(IDENTITY_FIELDS), "w5_diagnostic_verifier_identity")
    rows = [list(record) for record in records]
    value: dict[str, Any] = {
        "schema": VERIFIER_OUTPUT_SCHEMA, "mode": mode, **identities, "record_count": len(rows),
        "document_count": len(rows) if mode == "document" else 0, "query_count": len(rows) if mode == "query" else 0,
        "partial": partial, "model_input_bytes": model_input_bytes, "records": rows,
    }
    _validated(value, mode)
    raw = _canonical(value)
    _require(len(raw) <= MAX_OUTPUT_BYTES, "w5_diagnostic_verifier_bytes")
    return raw


def read_verifier_output(raw: object, *, mode: str) -> VerifierOutput:
    """P's strict reader of a relayed child output: canonical JSON, exact keys, closed values."""
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_OUTPUT_BYTES, "w5_diagnostic_verifier_bytes")
    assert isinstance(raw, bytes)
    try:
        value = json.loads(raw.decode("ascii"), parse_constant=_no_constant)
    except (UnicodeDecodeError, ValueError):
        raise ValueError("matched_input:w5_diagnostic_verifier_bytes") from None
    _require(_canonical(value) == raw, "w5_diagnostic_verifier_canonical")
    return _validated(value, mode)


def _no_constant(_value: str) -> object:
    raise ValueError("non-finite JSON constant")
