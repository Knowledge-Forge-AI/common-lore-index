"""W5 recovery R5b2: P's digest-only ``admission-identities.json`` and the controller's packet (R5b ruling 2).

Generated requests only. The controller never parses R_D or R_Q: it validates the closed identities file, checks each
``request_sha256`` against the opaque request bytes, and builds the admission packet, which the frozen worker protocol
then checks (``retrieval_semantic_generator_worker_protocol.py:240-253``).
"""

import ast
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

import w5_preflight_diagnostic_identities as identities
from retrieval_semantic_experiment_contracts import canonical_json_bytes
from retrieval_semantic_generator_worker_contracts import (
    CONTROLLER_ADMISSION_SCHEMA, REQUEST_SCHEMA, WORKER_SOURCE_FILES, WorkerRequestError,
)
from retrieval_semantic_generator_worker_protocol import parse_controller_admission, parse_worker_request

PROFILE = "7" * 64
_PATHS = ("pkg/generated_module.py", "core/hidden_path.py")
_TEXTS = ("def generated_symbol(): pass  # pkg/generated_module.py", "generated clue about core/hidden_path.py")


def _request(mode: str, attempt: str, *, profile: str = PROFILE) -> bytes:
    text = _TEXTS[0] if mode == "document" else _TEXTS[1]
    records = [{"record_id": f"{mode}:generated-{index}", "text": f"{text} {index}", "mode": mode}
               for index in range(3)]
    return canonical_json_bytes({
        "schema": REQUEST_SCHEMA, "attempt_id": attempt,
        "input_identity": "sha256:" + hashlib.sha256(json.dumps(records).encode()).hexdigest(),
        "representation_report_identity": "sha256:" + "1" * 64, "publication_identity": "sha256:" + "2" * 64,
        "artifact_profile_identity": "sha256:" + profile, "records": records,
    })


DOCUMENT, QUERY = _request("document", "w5-diagnostic-document-1"), _request("query", "w5-diagnostic-query-1")


def _read(raw: bytes, **changes: Any):
    options = {"document": DOCUMENT, "query": QUERY, "artifact_profile_sha256": PROFILE} | changes
    return identities.read_admission_identities(raw, **options)


def _encoded() -> bytes:
    return identities.encode_admission_identities(document=DOCUMENT, query=QUERY, artifact_profile_sha256=PROFILE)


def _changed(change) -> bytes:
    value = json.loads(_encoded())
    change(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def test_the_requests_are_valid_worker_requests() -> None:
    for raw in (DOCUMENT, QUERY):
        parse_worker_request(raw)


def test_p_encodes_and_the_controller_reads_a_closed_digest_only_file() -> None:
    raw = _encoded()
    value = _read(raw)
    assert set(value) == {"document", "query"}
    for mode, request in (("document", DOCUMENT), ("query", QUERY)):
        assert set(value[mode]) == set(identities.IDENTITY_FIELDS)
        assert value[mode]["request_sha256"] == hashlib.sha256(request).hexdigest()
        assert "sha256:" + value[mode]["input_identity"] == json.loads(request)["input_identity"]


def test_no_path_term_or_vector_bytes_appear_in_the_file() -> None:
    raw = _encoded()
    text = raw.decode("ascii")
    for forbidden in (*_PATHS, *_TEXTS, "generated", "clue", "record", "mode", "sha256:", "[", "."):
        assert forbidden not in text, forbidden
    strings = [item for mode in json.loads(raw).values() for item in mode.values()]
    assert all(len(item) == 64 and set(item) <= set("0123456789abcdef") for item in strings)


@pytest.mark.parametrize("change,code", (
    (lambda v: v["document"].update({"path": "a" * 64}), "w5_diagnostic_identities_shape"),
    (lambda v: v.update({"vectors": {}}), "w5_diagnostic_identities_shape"),
    (lambda v: v["query"].pop("publication_identity"), "w5_diagnostic_identities_shape"),
    (lambda v: v["document"].update({"input_identity": "A" * 64}), "w5_diagnostic_identities_hex"),
    (lambda v: v["document"].update({"input_identity": "sha256:" + "a" * 64}), "w5_diagnostic_identities_hex"),
    (lambda v: v["query"].update({"input_identity": "a" * 63}), "w5_diagnostic_identities_hex"),
    (lambda v: v["query"].update({"input_identity": 7}), "w5_diagnostic_identities_hex"),
    (lambda v: v["document"].update({"request_sha256": "0" * 64}), "w5_diagnostic_identities_request"),
    (lambda v: v.update({"document": v["query"], "query": v["document"]}), "w5_diagnostic_identities_request"),
    (lambda v: v["query"].update({"publication_identity": "3" * 64}), "w5_diagnostic_identities_shared"),
))
def test_an_extra_field_a_non_hex_value_or_a_mismatched_request_digest_is_refused(change, code: str) -> None:
    with pytest.raises(ValueError, match=f"matched_input:{code}$"):
        _read(_changed(change))


def test_the_profile_pin_canonical_bytes_and_size_are_enforced() -> None:
    raw = _encoded()
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_identities_profile$"):
        _read(raw, artifact_profile_sha256="8" * 64)
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_identities_canonical$"):
        _read(json.dumps(json.loads(raw), indent=1).encode())
    for bad in (b"", raw.decode(), b"x" * (identities.MAX_BYTES + 1), b"\xff"):
        with pytest.raises(ValueError, match="matched_input:w5_diagnostic_identities_bytes$"):
            _read(bad)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_identities_request$"):
        _read(raw, query=QUERY + b" ")
    other = _request("document", "w5-diagnostic-document-1", profile="8" * 64)
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_identities_shared$"):
        identities.encode_admission_identities(document=other, query=QUERY, artifact_profile_sha256=PROFILE)


def _packet(mode_identities: dict, **changes: Any) -> bytes:
    options: dict[str, Any] = {
        "phase": "w5-preflight-diagnostic", "scope": "held_out",
        "operator_authority_sha256": "sha256:" + "4" * 64,
        "gate_references": {"diagnostic_plan": "sha256:" + "5" * 64},
        "candidate_closure_digests": {name: "sha256:" + "6" * 64 for name in WORKER_SOURCE_FILES},
    } | changes
    return identities.admission_packet(mode_identities, **options)


@pytest.mark.parametrize("mode,request_raw", (("document", DOCUMENT), ("query", QUERY)))
def test_the_packet_built_from_the_file_passes_the_frozen_worker_check(mode: str, request_raw: bytes) -> None:
    value = _read(_encoded())
    closure = {name: "sha256:" + "6" * 64 for name in WORKER_SOURCE_FILES}
    request, _ = parse_worker_request(request_raw)
    raw = _packet(dict(value[mode]))
    admitted = parse_controller_admission(
        raw, expected_admission_sha256="sha256:" + hashlib.sha256(raw).hexdigest(), request=request,
        request_sha256="sha256:" + hashlib.sha256(request_raw).hexdigest(), source_closure=closure,
    )
    assert admitted.input_identity == request["input_identity"]
    # A wrong input identity fails closed at the worker's own equality check.
    wrong = _packet(dict(value[mode]) | {"input_identity": "9" * 64})
    with pytest.raises(WorkerRequestError, match="admission_request_mismatch"):
        parse_controller_admission(
            wrong, expected_admission_sha256="sha256:" + hashlib.sha256(wrong).hexdigest(), request=request,
            request_sha256="sha256:" + hashlib.sha256(request_raw).hexdigest(), source_closure=closure,
        )
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_identities_shape$"):
        _packet(dict(value[mode]) | {"request_sha256": "sha256:" + "0" * 64})


def test_the_schema_literal_and_the_standard_library_only_imports() -> None:
    assert identities.CONTROLLER_ADMISSION_SCHEMA == CONTROLLER_ADMISSION_SCHEMA
    assert identities.IDENTITY_FIELDS[1:] == ("input_identity", "representation_report_identity",
                                              "publication_identity", "artifact_profile_identity")
    assert identities.__file__ is not None
    tree = ast.parse(Path(identities.__file__).read_text())
    names = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    names |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert names <= {"collections", "hashlib", "json", "re", "typing"}
