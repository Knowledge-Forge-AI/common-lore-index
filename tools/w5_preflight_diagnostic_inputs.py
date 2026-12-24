"""Closed inputs the W5 preflight diagnostic controller writes for P and V_x (ADR 0244; spec 5.1, G.10 reading R1).

Every value in these records is the controller's own: the plan digest, the two attempt ids, pins from the envelope,
P's login authority digest, the publication control digests, the private markers the envelope pins, the run's
privacy scope id the controller mints once per run (W5REC-R13), the request digests the controller hashed, and the
admission digest of the packet it built. Nothing here is relayed from P.
Also the closed removal report V_x writes, and the member names of every exchange. Standard library only, so the
controller imports neither the measurement stack nor the worker output parser.
"""

from collections.abc import Mapping, Sequence
import hashlib
import json
import re
from typing import Any

MODES = ("document", "query")
# P's PostgreSQL login (``w5_preflight_diagnostic_grants``); here so that P's capsule does not import the grants.
MEASUREMENT_LOGIN = "w5_diagnostic_measure"
STAGES = ("requests", "measure")
INPUT_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-measurement-input-v2"
EXPECTATIONS_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-verifier-expectations-v1"
REMOVAL_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-removal-v1"
INPUT_MEMBER = "measurement-input.json"
REQUEST_MEMBERS = {"document": "document-request.json", "query": "query-request.json"}
VERIFIER_MEMBERS = {"document": "verifier-document.json", "query": "verifier-query.json"}
MEASUREMENT_MEMBER = "measurement.json"
REQUEST_MEMBER = "request.json"
EXPECTATIONS_MEMBER = "expectations.json"
OUTPUT_MEMBER = "output.json"
REMOVAL_MEMBER = "removal.json"
# ``retrieval_semantic_raw_component_io.MODEL_MEMBERS`` and ``WORKER_SOURCE_FILES``; a unit test pins both literals.
RESPONSE_MEMBERS = ("declaration.json", "report.json", "source-manifest.json", "sources.zip", "terminal.json")
INPUT_LIMIT = 64 * 1024
_INPUT_FIELDS = ("schema", "stage", "plan_sha256", "attempt_ids", "artifact_profile_sha256", "input_commitment",
                 "authority_sha256", "publication", "private_markers", "privacy_scope_id", "request_sha256")
PUBLICATION_FIELDS = ("recipe_sha256", "sqlite_config_sha256", "policy_sha256", "sqlite_route_sha256")
COMMITMENT_FIELDS = ("cohort", "evaluation_sha256", "frame_sha256", "cases_sha256", "grading_sha256")
_EXPECTATION_FIELDS = ("schema", "mode", "attempt_id", "request_sha256", "controller_admission_sha256",
                       "artifact_profile_identity", "source_closure")
_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
_PIN = re.compile(r"\Asha256:[0-9a-f]{64}\Z")
_ATTEMPT = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_SOURCE = re.compile(r"\A[A-Za-z0-9_][A-Za-z0-9._-]{0,127}\Z")
# ``retrieval_public_text_contracts._SCOPE_ID``: both P stages build their scope under this one per-run id.
_SCOPE_ID = re.compile(r"\Aptscope1:[0-9a-f]{64}\Z")


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError("matched_input:" + code)


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def _read(raw: object, limit: int, code: str) -> Any:
    _require(type(raw) is bytes and 0 < len(raw) <= limit, code)
    assert isinstance(raw, bytes)
    try:
        value = json.loads(raw.decode("ascii"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("matched_input:" + code) from None
    _require(canonical(value) == raw, code)
    return value


def _digests(value: object, names: Sequence[str], pattern: re.Pattern[str], code: str) -> None:
    _require(isinstance(value, dict) and set(value) == set(names)
             and all(type(value[name]) is str and pattern.fullmatch(value[name]) is not None for name in names), code)


def validate_measurement_input(value: object) -> dict[str, Any]:
    code = "w5_diagnostic_measurement_input"
    _require(isinstance(value, dict) and set(value) == set(_INPUT_FIELDS) and value["schema"] == INPUT_SCHEMA
             and value["stage"] in STAGES, code)
    assert isinstance(value, dict)
    _require(all(type(value[name]) is str and _HEX.fullmatch(value[name]) is not None
                 for name in ("plan_sha256", "artifact_profile_sha256", "authority_sha256")), code)
    attempts = value["attempt_ids"]
    _require(isinstance(attempts, dict) and set(attempts) == set(MODES)
             and all(type(item) is str and _ATTEMPT.fullmatch(item) is not None for item in attempts.values())
             and attempts["document"] != attempts["query"], code)
    _digests(value["publication"], PUBLICATION_FIELDS, _HEX, code)
    commitment = value["input_commitment"]
    _require(isinstance(commitment, dict) and set(commitment) == set(COMMITMENT_FIELDS)
             and all(type(item) is str for item in commitment.values()), code)
    markers = value["private_markers"]
    _require(type(markers) is list and 0 < len(markers) <= 128
             and all(type(item) is str and item.strip() for item in markers), code)
    scope_id = value["privacy_scope_id"]
    _require(type(scope_id) is str and _SCOPE_ID.fullmatch(scope_id) is not None, code)
    if value["stage"] == "requests":
        _require(value["request_sha256"] is None, code)
    else:
        _digests(value["request_sha256"], MODES, _HEX, code)
    return value


def encode_measurement_input(
    *, stage: str, plan_sha256: str, attempt_ids: Mapping[str, str], artifact_profile_sha256: str,
    input_commitment: Mapping[str, str], authority_sha256: str, publication: Mapping[str, str],
    private_markers: Sequence[str], privacy_scope_id: str, request_sha256: Mapping[str, str] | None,
) -> bytes:
    value = {
        "schema": INPUT_SCHEMA, "stage": stage, "plan_sha256": plan_sha256, "attempt_ids": dict(attempt_ids),
        "artifact_profile_sha256": artifact_profile_sha256, "input_commitment": dict(input_commitment),
        "authority_sha256": authority_sha256, "publication": dict(publication),
        "private_markers": list(private_markers), "privacy_scope_id": privacy_scope_id,
        "request_sha256": None if request_sha256 is None else dict(request_sha256),
    }
    validate_measurement_input(value)
    raw = canonical(value)
    _require(len(raw) <= INPUT_LIMIT, "w5_diagnostic_measurement_input")
    return raw


def read_measurement_input(raw: object) -> dict[str, Any]:
    return validate_measurement_input(_read(raw, INPUT_LIMIT, "w5_diagnostic_measurement_input"))


def validate_verifier_expectations(value: object) -> dict[str, Any]:
    code = "w5_diagnostic_verifier_expectations"
    _require(isinstance(value, dict) and set(value) == set(_EXPECTATION_FIELDS)
             and value["schema"] == EXPECTATIONS_SCHEMA and value["mode"] in MODES
             and type(value["attempt_id"]) is str and _ATTEMPT.fullmatch(value["attempt_id"]) is not None, code)
    assert isinstance(value, dict)
    _require(all(type(value[name]) is str and _PIN.fullmatch(value[name]) is not None
                 for name in ("request_sha256", "controller_admission_sha256", "artifact_profile_identity")), code)
    closure = value["source_closure"]
    _require(isinstance(closure, dict) and 0 < len(closure) <= 64
             and all(type(name) is str and _SOURCE.fullmatch(name) is not None and type(item) is str
                     and _PIN.fullmatch(item) is not None for name, item in closure.items()), code)
    return value


def encode_verifier_expectations(
    *, mode: str, attempt_id: str, request_sha256: str, controller_admission_sha256: str,
    artifact_profile_identity: str, source_closure: Mapping[str, str],
) -> bytes:
    value = {"schema": EXPECTATIONS_SCHEMA, "mode": mode, "attempt_id": attempt_id, "request_sha256": request_sha256,
             "controller_admission_sha256": controller_admission_sha256,
             "artifact_profile_identity": artifact_profile_identity, "source_closure": dict(source_closure)}
    validate_verifier_expectations(value)
    return canonical(value)


def read_verifier_expectations(raw: object) -> dict[str, Any]:
    return validate_verifier_expectations(_read(raw, INPUT_LIMIT, "w5_diagnostic_verifier_expectations"))


def removal_record(*, mode: str, attempt_id: str) -> bytes:
    """The closed removal report V_x writes and the controller compares byte for byte."""
    _require(mode in MODES and type(attempt_id) is str and _ATTEMPT.fullmatch(attempt_id) is not None,
             "w5_diagnostic_verifier_removal")
    return canonical({"schema": REMOVAL_SCHEMA, "mode": mode,
                      "attempt_sha256": hashlib.sha256(attempt_id.encode("ascii")).hexdigest(),
                      "removed": list(RESPONSE_MEMBERS), "empty": True})
