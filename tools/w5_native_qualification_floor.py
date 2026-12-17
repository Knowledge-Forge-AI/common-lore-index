"""Accept G's returned rank-terminal witness after teardown and write the FLOOR-QUALIFIED record (phase W5REC-R7).

W5 recovery spec sections 8.3 and 9 item 11; Appendix F, readings R1 and R6. A G run on the generated below-floor
cohort (``qualification_expected_floor``) ends with the rank-terminal frame: the owner's witness of a non-complete
v2 terminal, carried whole. After the outer container is gone, the runner binds that witness to the persisted
copies in its ``rank-evidence`` root through ``accept_rank_terminal`` with the approved rank plan (the rank frame's
``launch_sha256``) and the projection's commitment digest. The host parses only a floor journal, and only there.

``evidence/<PHASE>-FLOOR-QUALIFIED.json`` is written only when every one of these holds: the bundle declares an
expected floor; the accepted status is ``inconclusive_floor`` with exactly ``FLOOR_CONDITIONS``, no technical
condition, no refusal and exposure ``none``; and exactly ``FLOOR_STAGES`` were approved. Anything else prints the
digest-only observation and refuses with ``w5_qualification_host_rank_terminal``; no record is written. A TERMINAL
still requires all five stages (``run_w5_generated_qualification.write_result``).

The record is closed and canonical (``enc``). A later G run may name it as a ``floor_qualified`` predecessor; the
successor boundary re-verifies it with ``verify_floor_qualified_record``. Every check raises ``ValueError`` through
``require_host``.
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("generated qualification requires non-optimized Python")

import json
import re

from retrieval_supplement_primitives import canonical_bytes, strict_json
from w5_native_qualification_attempt import FLOOR_STAGES, enc, put, require_host, sha
from w5_native_qualification_stage_frames import SUPERVISOR_RANK_TERMINAL
from w5_native_rank_exit_witness import parse_rank_terminal_witness
from w5_rank_evidence_custody import JOURNAL, MANIFEST_SCHEMA, parse_manifest, read_rank_evidence
from w5_rank_floor_journal import accept_rank_terminal, parse_rank_terminal_observation, rank_terminal_observation_record

FLOOR_QUALIFIED_SCHEMA = "cloe-w5-native-qualification-floor-qualified-v1"
FLOOR_QUALIFIED_FIELDS = frozenset({
    "schema", "bundle_sha256", "stages_approved", "expected_floor", "witness", "witness_sha256", "witness_bytes",
    "observation", "evidence_manifest_sha256", "evidence_members", "cleanup_verified", "generated_only",
})
# A copy of ``w5_generated_floor_cohort.FLOOR_CONDITIONS`` (a unit test pins equality): that module builds archives
# and would pull the product projection code into the host import census.
FLOOR_CONDITIONS = ("F5_multi_entry_file",)
_HEX = re.compile(r"[0-9a-f]{64}")
_MAX_RECORD = 16384


def _bare(value):
    """A plan or frame digest in bare hex; the rank frame carries ``sha256:``-prefixed digests."""
    text = value.removeprefix("sha256:") if type(value) is str else None
    require_host(type(text) is str and _HEX.fullmatch(text) is not None, "rank_terminal_digest")
    return text


def accept_floor_terminal(terminal, *, bundle_sha256, approved, expected_floor, rank_plan_sha256,
                          rank_observation_sha256, evidence_root, evidence_identity, commitment_sha256):
    """The FLOOR-QUALIFIED record bytes for an accepted expected floor; otherwise print and refuse."""
    require_host(type(terminal) is dict and terminal.get("schema") == SUPERVISOR_RANK_TERMINAL
                 and terminal.get("bundle_sha256") == bundle_sha256 and type(terminal.get("witness")) is bytes,
                 "rank_terminal")
    plan, frame = _bare(rank_plan_sha256), _bare(rank_observation_sha256)
    observation = accept_rank_terminal(terminal["witness"], evidence_root, expected_identity=evidence_identity,
                                       approved_plan_sha256=plan, expected_commitment_sha256=commitment_sha256)
    record = rank_terminal_observation_record(observation, rank_observation_sha256=frame)
    # Digests, status, counts, condition names and exposure only (spec section 3.4); never a row value.
    print(json.dumps({"rank_terminal": record, "refusal": observation.refusal}, sort_keys=True), flush=True)
    require_host(expected_floor is True and observation.observed_status == "inconclusive_floor"
                 and observation.refusal is None and observation.floor_conditions == FLOOR_CONDITIONS
                 and observation.technical_conditions == () and observation.exposure == "none"
                 and approved == list(FLOOR_STAGES), "rank_terminal")
    evidence = read_rank_evidence(evidence_root, expected_identity=evidence_identity)
    require_host(evidence is not None and evidence.manifest_sha256 == observation.evidence_manifest_sha256,
                 "rank_terminal")
    assert evidence is not None
    witness = terminal["witness"]
    raw = enc({
        "schema": FLOOR_QUALIFIED_SCHEMA, "bundle_sha256": bundle_sha256, "stages_approved": list(approved),
        "expected_floor": True, "witness": strict_json(witness, maximum_bytes=_MAX_RECORD),
        "witness_sha256": sha(witness), "witness_bytes": len(witness), "observation": record,
        "evidence_manifest_sha256": evidence.manifest_sha256,
        "evidence_members": [[path, digest] for path, digest in evidence.members],
        "cleanup_verified": True, "generated_only": True,
    })
    verify_floor_qualified_record(raw, {"bundle_sha256": bundle_sha256, "evidence_manifest_sha256":
                                        evidence.manifest_sha256})
    return raw


def verify_floor_qualified_record(raw, result):
    """A FLOOR-QUALIFIED record in the runner's encoding for the result's bundle and evidence manifest.

    The embedded witness must re-encode to its recorded digest and length and parse as an ``inconclusive_floor``
    witness with exactly ``FLOOR_CONDITIONS``; the embedded observation must be the closed outbox shape with the
    same status, conditions, plan, terminal and manifest digests, and exposure ``none``. The listed evidence members,
    with the witness's plan and terminal digests, must re-derive the recorded evidence manifest digest.
    """
    try:
        value = strict_json(raw, maximum_bytes=_MAX_RECORD) if type(raw) is bytes else None
    except ValueError:
        value = None
    require_host(type(value) is dict and set(value) == FLOOR_QUALIFIED_FIELDS and raw == enc(value)
                 and value["schema"] == FLOOR_QUALIFIED_SCHEMA and value["cleanup_verified"] is True
                 and value["generated_only"] is True and value["expected_floor"] is True
                 and value["stages_approved"] == list(FLOOR_STAGES)
                 and value["bundle_sha256"] == result.get("bundle_sha256")
                 and value["evidence_manifest_sha256"] == result.get("evidence_manifest_sha256")
                 and type(value["witness"]) is dict and type(value["observation"]) is dict,
                 "predecessor_floor_receipt")
    checked = dict(value) if type(value) is dict else {}  # always a dict here; the check above refused otherwise
    try:
        witness_raw = canonical_bytes(checked["witness"])
        witness = parse_rank_terminal_witness(witness_raw)
        observation = parse_rank_terminal_observation(canonical_bytes(checked["observation"]))
    except ValueError:
        raise ValueError("matched_input:w5_qualification_host_predecessor_floor_receipt") from None
    require_host(sha(witness_raw) == checked["witness_sha256"] and checked["witness_bytes"] == len(witness_raw)
                 and witness.status == observation["observed_status"] == "inconclusive_floor"
                 and witness.floor_precheck is None and witness.floor_conditions == FLOOR_CONDITIONS
                 and observation["floor_conditions"] == list(FLOOR_CONDITIONS) and observation["exposure"] == "none"
                 and (witness.plan_sha256, witness.terminal_sha256, witness.evidence_manifest_sha256)
                 == (observation["plan_sha256"], observation["terminal_sha256"], observation["evidence_manifest_sha256"])
                 == (observation["plan_sha256"], observation["terminal_sha256"], checked["evidence_manifest_sha256"])
                 and type(checked["evidence_members"]) is list
                 and all(type(row) is list and len(row) == 2 and all(type(item) is str for item in row)
                         for row in checked["evidence_members"]), "predecessor_floor_receipt")
    # The listed members re-derive the recorded manifest: its plan and terminal come from the witness, its journal
    # digest from the journal member, and ``parse_manifest`` refuses any member set that is not a floor journal's.
    rows = [(path, digest) for path, digest in checked["evidence_members"]]
    manifest = canonical_bytes({
        "schema": MANIFEST_SCHEMA, "plan_sha256": witness.plan_sha256, "terminal_sha256": witness.terminal_sha256,
        "journal_sha256": dict(rows).get(JOURNAL), "members": [{"path": path, "sha256": digest} for path, digest in rows],
    })
    try:
        evidence = parse_manifest(manifest)
    except ValueError:
        raise ValueError("matched_input:w5_qualification_host_predecessor_floor_receipt") from None
    require_host(evidence.manifest_sha256 == checked["evidence_manifest_sha256"] and evidence.journal_sha256 is not None,
                 "predecessor_floor_receipt")


def write_floor_qualified(run_root, phase, terminal, **acceptance):
    """Write ``evidence/<phase>-FLOOR-QUALIFIED.json`` for an accepted expected floor (exclusive create)."""
    raw = accept_floor_terminal(terminal, **acceptance)
    put(run_root, f"evidence/{phase}-FLOOR-QUALIFIED.json", raw)
    print(json.dumps({"floor_qualified": sha(raw), "stages_approved": acceptance["approved"]}), flush=True)
