"""Closed refusal codes for host-observed diagnostic stage failures (ADR 0244; recovery spec 5.3; W5REC-R11).

NATIVE10-C failed at H2 with only ``incomplete_cause: publication``: the publisher child's stderr is discarded, so the
refusal code that explained it (``matched_input:w5_heldout_pg_publication_scope``) was lost. This module names that
code in a closed form, never as free text:

- ``refusal_code`` maps an exception to a ``matched_input:<code>`` refusal string, else to its class name, else to
  ``Exception``. It never returns a message, a path or a traceback.
- The publisher child stores its own code in ``CHILD_REFUSAL_MEMBER`` (``child_refusal_bytes``); the parent reads it
  back with ``read_child_refusal`` and re-raises it unchanged as a ``RelayedRefusal``, which ``refusal_code`` reads
  first, so a relayed code is never wrapped a second time.
- The controller writes ``REFUSAL_MEMBER`` beside ``record.json`` for the host-observed causes in ``CODED_CAUSES``
  only (spec Appendix K, reading K.R2). The record itself, the ledger member, is unchanged (reading K.R1).

Standard library plus ``w5_preflight_diagnostic_output.canonical`` (itself standard library only).
"""

from collections.abc import Sequence
import json
import re
from typing import Any

from w5_preflight_diagnostic_output import canonical

REFUSAL_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-refusal-v1"
REFUSAL_MEMBER = "refusal.json"
CHILD_REFUSAL_SCHEMA = "cloe-w5-preflight-diagnostic-publisher-refusal-v1"
CHILD_REFUSAL_MEMBER = "diagnostic-publisher-refusal.json"
# The controller-observed causes whose failing stage P cannot influence; their order is the order they can occur in.
CODED_CAUSES = ("publication", "cleanup_unverified")
REFUSAL_FIELDS = ("schema", "record_sha256", "incomplete_cause", "refusals")
STAGE_FIELDS = ("stage", "code")
MEMBER_LIMIT = 1024
_MATCHED = re.compile(r"\Amatched_input:[a-z0-9_]{1,128}\Z")
_CLASS = re.compile(r"\A[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
_HEX = re.compile(r"\A[0-9a-f]{64}\Z")


def _refuse(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError("matched_input:" + code)


def valid_code(code: object) -> bool:
    """A closed refusal code: a ``matched_input:`` refusal or a bare exception class name."""
    return type(code) is str and (_MATCHED.fullmatch(code) is not None or _CLASS.fullmatch(code) is not None)


class RelayedRefusal(Exception):
    """A refusal code relayed from the publisher child; it carries the child's validated code and nothing else."""

    def __init__(self, code: str) -> None:
        _refuse(valid_code(code), "w5_diagnostic_refusal_code")
        super().__init__(code)
        self.code = code


def refusal_code(error: BaseException) -> str:
    """The closed code that names ``error``: never its message beyond a ``matched_input:`` code, never a traceback."""
    if type(error) is RelayedRefusal and valid_code(error.code):
        return error.code
    text = str(error) if type(error) is ValueError else ""
    if _MATCHED.fullmatch(text):
        return text
    name = type(error).__name__
    return name if _CLASS.fullmatch(name) else "Exception"


def _parse(raw: object, code: str) -> dict[str, Any]:
    _refuse(type(raw) is bytes and 0 < len(raw) <= MEMBER_LIMIT, code)
    assert isinstance(raw, bytes)
    try:
        value = json.loads(raw.decode("ascii"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("matched_input:" + code) from None
    _refuse(type(value) is dict and canonical(value) == raw, code)
    return value


def child_refusal_bytes(code: str) -> bytes:
    """The publisher child's closed refusal member: its schema and one code."""
    _refuse(valid_code(code), "w5_diagnostic_publisher_refusal")
    return canonical({"schema": CHILD_REFUSAL_SCHEMA, "code": code})


def read_child_refusal(raw: object) -> str:
    """The code in a publisher child's refusal member; any other shape refuses."""
    value = _parse(raw, "w5_diagnostic_publisher_refusal")
    _refuse(set(value) == {"schema", "code"} and value["schema"] == CHILD_REFUSAL_SCHEMA
            and valid_code(value["code"]), "w5_diagnostic_publisher_refusal")
    return str(value["code"])


def validate_refusal_record(value: object) -> dict[str, Any]:
    """The closed sibling of ``record.json``: the coded stages in order, the last one the record's own cause."""
    _refuse(type(value) is dict and set(value) == set(REFUSAL_FIELDS), "w5_diagnostic_refusal")
    assert isinstance(value, dict)
    _refuse(value["schema"] == REFUSAL_SCHEMA and type(value["record_sha256"]) is str
            and _HEX.fullmatch(value["record_sha256"]) is not None, "w5_diagnostic_refusal")
    refusals = value["refusals"]
    _refuse(type(refusals) is list and 0 < len(refusals) <= len(CODED_CAUSES), "w5_diagnostic_refusal_stages")
    stages = []
    for item in refusals:
        _refuse(type(item) is dict and set(item) == set(STAGE_FIELDS) and item["stage"] in CODED_CAUSES
                and valid_code(item["code"]), "w5_diagnostic_refusal_stages")
        stages.append(item["stage"])
    # Strictly in CODED_CAUSES order, so each stage at most once; the final stage is the recorded cause.
    _refuse(stages == [cause for cause in CODED_CAUSES if cause in stages] and stages[-1] == value["incomplete_cause"],
            "w5_diagnostic_refusal_stages")
    return value


def refusal_record(record_sha256: str, cause: str, refusals: Sequence[tuple[str, str]]) -> bytes:
    """The canonical ``refusal.json`` bytes for a record whose cause is coded."""
    value = {"schema": REFUSAL_SCHEMA, "record_sha256": record_sha256, "incomplete_cause": cause,
             "refusals": [{"stage": stage, "code": code} for stage, code in refusals]}
    validate_refusal_record(value)
    raw = canonical(value)
    _refuse(len(raw) <= MEMBER_LIMIT, "w5_diagnostic_refusal")
    return raw


def read_refusal_record(raw: object) -> dict[str, Any]:
    return validate_refusal_record(_parse(raw, "w5_diagnostic_refusal"))


__all__ = [
    "CHILD_REFUSAL_MEMBER", "CHILD_REFUSAL_SCHEMA", "CODED_CAUSES", "REFUSAL_MEMBER", "REFUSAL_SCHEMA",
    "RelayedRefusal", "child_refusal_bytes", "read_child_refusal", "read_refusal_record", "refusal_code",
    "refusal_record", "valid_code", "validate_refusal_record",
]
