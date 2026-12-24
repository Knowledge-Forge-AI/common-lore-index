"""``admission-identities.json``: P's digest-only second output (ADR 0244; recovery spec section 5.1, R5b ruling 2).

The host controller must build each worker's admission packet, which repeats the request digest and four worker
identities (``retrieval_semantic_generator_worker_protocol.py:240-253``), yet it never parses R_D or R_Q. P therefore
emits, beside the section 5.3 record, this closed file: for each mode, ``request_sha256`` and the four identities, each
64 lowercase hex and nothing else. The controller validates the shape, checks that each ``request_sha256`` equals the
SHA-256 of the opaque request bytes it relays (hashing is not parsing), and builds the packet from those values. A
wrong identity fails closed at the frozen worker's equality check.

Reading recorded in spec Appendix G: one file holds both requests, under exactly the keys ``document`` and ``query``;
the worker protocol's ``sha256:`` prefix is dropped in the file and added back in the packet. The three identities that
R_D and R_Q share by construction (section 5.1) must be equal across the two modes, and ``artifact_profile_identity``
must equal the envelope's pin. Standard library only: the controller decodes no case row.
"""

from collections.abc import Mapping
import hashlib
import json
import re
from typing import Any

MEMBER = "admission-identities.json"
SCHEMA_MODES = ("document", "query")
IDENTITY_FIELDS = ("request_sha256", "input_identity", "representation_report_identity", "publication_identity",
                   "artifact_profile_identity")
SHARED_FIELDS = ("representation_report_identity", "publication_identity", "artifact_profile_identity")
# ``retrieval_semantic_generator_worker_contracts.CONTROLLER_ADMISSION_SCHEMA``; a unit test pins the literal.
CONTROLLER_ADMISSION_SCHEMA = "cloe-w5-native-generation-admission-v1"
MAX_BYTES = 4096
_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
_PREFIXED = re.compile(r"\Asha256:([0-9a-f]{64})\Z")


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError("matched_input:" + code)


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def _validated(value: object, *, document: bytes, query: bytes, artifact_profile_sha256: str) -> dict[str, Any]:
    _require(isinstance(value, dict) and set(value) == set(SCHEMA_MODES), "w5_diagnostic_identities_shape")
    assert isinstance(value, dict)
    for mode, request in zip(SCHEMA_MODES, (document, query), strict=True):
        entry = value[mode]
        _require(isinstance(entry, dict) and set(entry) == set(IDENTITY_FIELDS), "w5_diagnostic_identities_shape")
        _require(all(type(entry[name]) is str and _HEX.fullmatch(entry[name]) is not None
                     for name in IDENTITY_FIELDS), "w5_diagnostic_identities_hex")
        _require(type(request) is bytes and entry["request_sha256"] == hashlib.sha256(request).hexdigest(),
                 "w5_diagnostic_identities_request")
    _require(all(value["document"][name] == value["query"][name] for name in SHARED_FIELDS)
             and value["document"]["request_sha256"] != value["query"]["request_sha256"],
             "w5_diagnostic_identities_shared")
    _require(type(artifact_profile_sha256) is str and _HEX.fullmatch(artifact_profile_sha256) is not None
             and value["document"]["artifact_profile_identity"] == artifact_profile_sha256,
             "w5_diagnostic_identities_profile")
    return value


def encode_admission_identities(*, document: bytes, query: bytes, artifact_profile_sha256: str) -> bytes:
    """P's side: the identities of the two requests P built, taken from their own headers; validated before output."""
    value: dict[str, dict[str, str]] = {}
    for mode, request in zip(SCHEMA_MODES, (document, query), strict=True):
        _require(type(request) is bytes, "w5_diagnostic_identities_request")
        header = json.loads(request)
        entry = {"request_sha256": hashlib.sha256(request).hexdigest()}
        for name in IDENTITY_FIELDS[1:]:
            match = _PREFIXED.fullmatch(header[name]) if type(header.get(name)) is str else None
            _require(match is not None, "w5_diagnostic_identities_hex")
            assert match is not None
            entry[name] = match[1]
        value[mode] = entry
    _validated(value, document=document, query=query, artifact_profile_sha256=artifact_profile_sha256)
    raw = _canonical(value)
    _require(len(raw) <= MAX_BYTES, "w5_diagnostic_identities_bytes")
    return raw


def read_admission_identities(
    raw: object, *, document: bytes, query: bytes, artifact_profile_sha256: str,
) -> Mapping[str, Mapping[str, str]]:
    """The controller's side: canonical JSON, the closed shape, and each request digest over the opaque bytes."""
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "w5_diagnostic_identities_bytes")
    assert isinstance(raw, bytes)
    try:
        value = json.loads(raw.decode("ascii"), parse_constant=_no_constant)
    except (UnicodeDecodeError, ValueError):
        raise ValueError("matched_input:w5_diagnostic_identities_bytes") from None
    _require(_canonical(value) == raw, "w5_diagnostic_identities_canonical")
    return _validated(value, document=document, query=query, artifact_profile_sha256=artifact_profile_sha256)


def _no_constant(_value: str) -> object:
    raise ValueError("non-finite JSON constant")


def admission_packet(
    identities: Mapping[str, str], *, phase: str, scope: str, operator_authority_sha256: str,
    gate_references: Mapping[str, str], candidate_closure_digests: Mapping[str, str],
) -> bytes:
    """One worker's controller-admission bytes, built from one mode's validated identities.

    The packet's other fields (phase, scope, operator authority, gate references and the worker source closure) are
    inputs the diagnostic plan and envelope must pin; their source is the orchestration's, which spec Appendix G
    leaves open.
    """
    _require(isinstance(identities, Mapping) and set(identities) == set(IDENTITY_FIELDS)
             and all(type(identities[name]) is str and _HEX.fullmatch(identities[name]) is not None
                     for name in IDENTITY_FIELDS), "w5_diagnostic_identities_shape")
    return _canonical({
        "schema": CONTROLLER_ADMISSION_SCHEMA, "phase": phase, "scope": scope,
        "operator_authority_sha256": operator_authority_sha256, "gate_references": dict(gate_references),
        "bounded_component_execution_admitted": True,
        "candidate_closure_digests": dict(candidate_closure_digests),
        **{name: "sha256:" + identities[name] for name in IDENTITY_FIELDS},
    })
