"""Bind one successor W5 native qualification attempt to its single reviewed predecessor record.

Extracted unchanged from ``run_w5_generated_qualification`` (CLOE-RC010-CI175-FIXES1) to keep the runner within the
file-length profile; the runner imports ``verify_successor_boundary`` and the exact review pins this file as a host
source. A refused predecessor keeps the NATIVE7 checks. A passed predecessor must be a closed passed result whose
runner-written terminal receipt is hash-bound by name and digest, with its runner-written start intent. A
failure-qualified predecessor has its own field set and its runner-written FAILURE-QUALIFIED record, so it can never
pass as a passed or refused record. Every check raises ValueError through ``require_host``.

A floor-qualified predecessor (W5REC-R7) has its own closed field set too (``FLOOR_RESULT_FIELDS``) and its
runner-written FLOOR-QUALIFIED record, re-verified by ``verify_floor_qualified_record``. It is the one kind whose
successor may run on the same candidate and tree: the NATIVE10 legs all run on the frozen H (W5 recovery spec
sections 8.3 and 9, O3), so a floor-qualified NATIVE10-A is followed on that same H. Its successor's candidate and
tree are therefore either both equal to the predecessor's or both different; ancestry is still checked by the
runner, and the fresh bundle and grant rules are unchanged.
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("generated qualification requires non-optimized Python")

import re

from retrieval_supplement_primitives import strict_json
from w5_generated_supervisor_lifecycle import TERMINAL
from w5_native_qualification_attempt import (
    FAILURE_STAGES, FLOOR_STAGES, PREDECESSOR_KINDS, STAGES, require_host, sha, verify_failure_qualified_record,
    verify_intent_record,
)
from w5_native_qualification_floor import verify_floor_qualified_record

RESIDUE = ("residual_cloe_w5_containers", "residual_cloe_networks", "residual_cloe_volumes")
REFUSED_RESULT_FIELDS = frozenset({
    "launcher_exit", "phase", "candidate", "tree", "bundle_sha256", "grant_sha256", "sealed_study_executed", *RESIDUE,
    "stages_approved", "refusal", "preflight_passed", "successor_starts_consumed", "terminal_receipt_sha256",
})
PASSED_MARKERS = frozenset({"outcome", "cleanup_verified", "terminal_evidence", "terminal_evidence_sha256",
                            "terminal_sha256"})
PASSED_RESULT_FIELDS = frozenset({
    "launcher_exit", "phase", "candidate", "tree", "bundle_sha256", "grant_sha256", "sealed_study_executed", *RESIDUE,
    "stages_approved", "successor_starts_consumed", "exact_review_sha256", "preparation_identity_sha256",
    *PASSED_MARKERS,
})
_HEX64 = re.compile(r"[0-9a-f]{64}")
_PASSED_HEX = ("bundle_sha256", "grant_sha256", "terminal_evidence_sha256", "terminal_sha256")
_TEXT_LIST = lambda value: type(value) is list and all(type(item) is str and item for item in value)
PASSED_RESULT_TYPED = {
    "exact_review_sha256": lambda value: type(value) is str and _HEX64.fullmatch(value) is not None,
    "preparation_identity_sha256": lambda value: (type(value) is str and value.startswith("sha256:")
                                                  and _HEX64.fullmatch(value[7:]) is not None),
}
PASSED_RESULT_OPTIONAL = {"generated_only_exceptions": _TEXT_LIST, "sealed_study_preconditions": _TEXT_LIST}
# A qualified failure's RESULT names its own markers, so it fails the passed and refused field checks.
FAILURE_MARKERS = frozenset({"outcome", "cleanup_verified", "failure_point", "failure_evidence",
                             "failure_evidence_sha256", "failure_record_sha256"})
FAILURE_RESULT_FIELDS = frozenset({
    "launcher_exit", "phase", "candidate", "tree", "bundle_sha256", "grant_sha256", "sealed_study_executed", *RESIDUE,
    "stages_approved", "successor_starts_consumed", "exact_review_sha256", "preparation_identity_sha256",
    *FAILURE_MARKERS,
})
_FAILURE_HEX = ("bundle_sha256", "grant_sha256", "failure_evidence_sha256", "failure_record_sha256")
# A qualified floor's RESULT names its own markers too, so it fails every other kind's field check.
FLOOR_MARKERS = frozenset({"outcome", "cleanup_verified", "floor_evidence", "floor_evidence_sha256",
                           "evidence_manifest_sha256"})
FLOOR_RESULT_FIELDS = frozenset({
    "launcher_exit", "phase", "candidate", "tree", "bundle_sha256", "grant_sha256", "sealed_study_executed", *RESIDUE,
    "stages_approved", "successor_starts_consumed", "exact_review_sha256", "preparation_identity_sha256",
    *FLOOR_MARKERS,
})
_FLOOR_HEX = ("bundle_sha256", "grant_sha256", "floor_evidence_sha256", "evidence_manifest_sha256")
TERMINAL_RECEIPT_FIELDS = frozenset({"schema", "bundle_sha256", "terminal_sha256", "terminal_bytes",
                                     "cleanup_verified", "generated_only"})


def verify_passed_record(predecessor, terminal_receipt, intent=None):
    """A closed passed result, its runner-written terminal receipt (by run-root path and digest) and start intent."""
    keys = set(predecessor)
    require_host(PASSED_RESULT_FIELDS <= keys <= PASSED_RESULT_FIELDS | set(PASSED_RESULT_OPTIONAL)
                 and all(type(predecessor[name]) is str and _HEX64.fullmatch(predecessor[name]) for name in _PASSED_HEX)
                 and all(type(predecessor[name]) is int for name in (*RESIDUE, "successor_starts_consumed"))
                 and type(predecessor["terminal_evidence"]) is str
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_TYPED.items())
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_OPTIONAL.items() if name in keys),
                 "predecessor_passed_fields")
    require_host(predecessor["outcome"] == "passed" and type(predecessor["launcher_exit"]) is int
                 and predecessor["launcher_exit"] == 0, "predecessor_outcome")
    require_host(predecessor["cleanup_verified"] is True, "predecessor_cleanup")
    require_host(type(terminal_receipt) is tuple and len(terminal_receipt) == 2 and type(terminal_receipt[1]) is bytes
                 and terminal_receipt[0] == predecessor["terminal_evidence"]
                 and sha(terminal_receipt[1]) == predecessor["terminal_evidence_sha256"],
                 "predecessor_terminal_evidence")
    try:
        receipt = strict_json(terminal_receipt[1], maximum_bytes=4096)
    except ValueError:
        receipt = None
    require_host(type(receipt) is dict and set(receipt) == TERMINAL_RECEIPT_FIELDS and receipt["schema"] == TERMINAL
                 and receipt["cleanup_verified"] is True and receipt["generated_only"] is True
                 and receipt["bundle_sha256"] == predecessor["bundle_sha256"]
                 and receipt["terminal_sha256"] == predecessor["terminal_sha256"]
                 and type(receipt["terminal_bytes"]) is int and receipt["terminal_bytes"] > 0,
                 "predecessor_terminal_receipt")
    require_host(type(intent) is tuple and len(intent) == 2
                 and intent[0] == f"private/{predecessor['phase']}-INTENT.json", "predecessor_intent")
    verify_intent_record(intent[1], predecessor)


def verify_failure_qualified_predecessor(predecessor, receipt, intent=None):
    """A closed failure-point result, its runner-written FAILURE-QUALIFIED record and its start intent."""
    keys = set(predecessor)
    require_host(FAILURE_RESULT_FIELDS <= keys <= FAILURE_RESULT_FIELDS | set(PASSED_RESULT_OPTIONAL)
                 and all(type(predecessor[name]) is str and _HEX64.fullmatch(predecessor[name]) for name in _FAILURE_HEX)
                 and all(type(predecessor[name]) is int for name in (*RESIDUE, "successor_starts_consumed"))
                 and type(predecessor["failure_evidence"]) is str and type(predecessor["failure_point"]) is str
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_TYPED.items())
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_OPTIONAL.items() if name in keys),
                 "predecessor_failure_fields")
    require_host(predecessor["outcome"] == "failure_qualified" and type(predecessor["launcher_exit"]) is int
                 and predecessor["launcher_exit"] == 0, "predecessor_outcome")
    require_host(predecessor["cleanup_verified"] is True, "predecessor_cleanup")
    require_host(type(receipt) is tuple and len(receipt) == 2 and type(receipt[1]) is bytes
                 and receipt[0] == predecessor["failure_evidence"]
                 and sha(receipt[1]) == predecessor["failure_evidence_sha256"], "predecessor_failure_evidence")
    verify_failure_qualified_record(receipt[1], predecessor)
    require_host(type(intent) is tuple and len(intent) == 2
                 and intent[0] == f"private/{predecessor['phase']}-INTENT.json", "predecessor_intent")
    verify_intent_record(intent[1], predecessor)


def verify_floor_qualified_predecessor(predecessor, receipt, intent=None):
    """A closed floor-qualified result, its runner-written FLOOR-QUALIFIED record and its start intent."""
    keys = set(predecessor)
    require_host(FLOOR_RESULT_FIELDS <= keys <= FLOOR_RESULT_FIELDS | set(PASSED_RESULT_OPTIONAL)
                 and all(type(predecessor[name]) is str and _HEX64.fullmatch(predecessor[name]) for name in _FLOOR_HEX)
                 and all(type(predecessor[name]) is int for name in (*RESIDUE, "successor_starts_consumed"))
                 and type(predecessor["floor_evidence"]) is str
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_TYPED.items())
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_OPTIONAL.items() if name in keys),
                 "predecessor_floor_fields")
    require_host(predecessor["outcome"] == "floor_qualified" and type(predecessor["launcher_exit"]) is int
                 and predecessor["launcher_exit"] == 0, "predecessor_outcome")
    require_host(predecessor["cleanup_verified"] is True, "predecessor_cleanup")
    require_host(type(receipt) is tuple and len(receipt) == 2 and type(receipt[1]) is bytes
                 and receipt[0] == predecessor["floor_evidence"]
                 and sha(receipt[1]) == predecessor["floor_evidence_sha256"], "predecessor_floor_evidence")
    verify_floor_qualified_record(receipt[1], predecessor)
    require_host(type(intent) is tuple and len(intent) == 2
                 and intent[0] == f"private/{predecessor['phase']}-INTENT.json", "predecessor_intent")
    verify_intent_record(intent[1], predecessor)


def verify_successor_boundary(reviewed, projection, predecessor, predecessor_bundle_sha256, predecessor_grant_sha256,
                              *, expected, terminal_receipt=None, intent=None):
    """Bind a single fresh preparation to an exact, unused successor grant after a refused, passed, failure-qualified
    or floor-qualified predecessor."""
    source = tuple(expected.source)
    require_host(type(reviewed["successor_starts"]) is int and reviewed["successor_starts"] == 1, "successor_starts")
    require_host(expected.kind in PREDECESSOR_KINDS and type(predecessor) is dict, "predecessor_kind")
    refused = expected.kind == "refused"
    if refused:
        require_host(REFUSED_RESULT_FIELDS <= set(predecessor) and terminal_receipt is None and intent is None,
                     "predecessor_fields")
        require_host(type(predecessor["launcher_exit"]) is int and predecessor["launcher_exit"] != 0,
                     "predecessor_passed")
    elif expected.kind == "passed":
        verify_passed_record(predecessor, terminal_receipt, intent)
    elif expected.kind == "floor_qualified":
        verify_floor_qualified_predecessor(predecessor, terminal_receipt, intent)
    else:
        verify_failure_qualified_predecessor(predecessor, terminal_receipt, intent)
    require_host(predecessor["phase"] == expected.phase, "predecessor_phase")
    require_host(all(type(predecessor[name]) is int and predecessor[name] == 0 for name in RESIDUE)
                 and predecessor["sealed_study_executed"] is False, "predecessor_residue")
    require_host((predecessor["candidate"], predecessor["tree"]) == source, "predecessor_source")
    if refused:
        require_host((projection["candidate"], projection["tree"]) != source, "successor_source")
    elif expected.kind == "floor_qualified":
        require_host((projection["candidate"] == source[0]) == (projection["tree"] == source[1]), "successor_source")
    else:
        require_host(projection["candidate"] != source[0] and projection["tree"] != source[1], "successor_source")
    required = (None if refused else STAGES if expected.kind == "passed"
                else FLOOR_STAGES if expected.kind == "floor_qualified"
                else FAILURE_STAGES[predecessor["failure_point"]])
    require_host(predecessor["stages_approved"] == expected.stages_approved
                 and (required is None or expected.stages_approved == list(required)), "predecessor_stages")
    if refused:
        require_host(predecessor["refusal"] == expected.refusal, "predecessor_refusal")
        require_host(predecessor["preflight_passed"] is True and predecessor["successor_starts_consumed"] == 1,
                     "predecessor_start")
        require_host(predecessor["terminal_receipt_sha256"] is None, "predecessor_terminal_receipt")
        require_host(not PASSED_MARKERS & set(predecessor), "predecessor_ambiguous")
    else:
        require_host(predecessor["successor_starts_consumed"] == 1, "predecessor_start")
    require_host((predecessor["bundle_sha256"], predecessor["grant_sha256"])
                 == (predecessor_bundle_sha256, predecessor_grant_sha256), "predecessor_preparation")
    require_host(projection["bundle_sha256"] != predecessor_bundle_sha256, "successor_bundle")
    require_host(projection["draft_grant_sha256"] != predecessor_grant_sha256, "successor_grant")
