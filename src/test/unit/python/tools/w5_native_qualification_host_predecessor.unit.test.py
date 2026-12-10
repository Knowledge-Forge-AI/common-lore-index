"""Prove the successor boundary accepts exactly one reviewed predecessor kind and refuses every ambiguous record.

The refused kind keeps the NATIVE7 checks (owned by w5_native_qualification_host_runner.unit.test.py) and now also
refuses a record missing a refused field or carrying any passed marker. The passed kind mirrors the NATIVE7 RESULT and
TERMINAL key shapes; its digests are synthetic. Its INTENT is the runner's own encoding (``intent_record``) of the
result's candidate, tree, bundle, grant, exact review and preparation identity.
"""

import dataclasses
import json
from pathlib import Path

import pytest

import run_w5_generated_qualification as runner
from w5_generated_supervisor_lifecycle import TERMINAL
from w5_native_qualification_attempt import INTENT_FIELDS, STAGES, Predecessor, enc, intent_record, sha

PRIOR = "RC010-W5-GENERATED-QUALIFICATION-NATIVE6"
REFUSAL = "matched_input:w5_grade_predecessor_plan"
OLD = ("1" * 40, "2" * 40)
NEW = ("3" * 40, "4" * 40)
FOUR = ["publication", "activation", "rank", "model"]
PREDECESSOR = {
    "launcher_exit": 2, "phase": PRIOR, "residual_cloe_w5_containers": 0, "sealed_study_executed": False,
    "residual_cloe_networks": 0, "residual_cloe_volumes": 0, "candidate": OLD[0], "tree": OLD[1],
    "stages_approved": FOUR, "refusal": REFUSAL, "preflight_passed": True, "successor_starts_consumed": 1,
    "terminal_receipt_sha256": None, "bundle_sha256": "a" * 64, "grant_sha256": "b" * 64,
}
PROJECTION = {"candidate": NEW[0], "tree": NEW[1], "bundle_sha256": "c" * 64, "draft_grant_sha256": "d" * 64}
EXPECTED = Predecessor(kind="refused", phase=PRIOR, terminal=Path("/unused"), terminal_receipt=None,
                       projection=Path("/unused"), source=OLD, stages_approved=FOUR, refusal=REFUSAL)


def boundary(predecessor=None):
    runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, PREDECESSOR | (predecessor or {}),
                                     "a" * 64, "b" * 64, expected=EXPECTED)


@pytest.mark.parametrize("marker", sorted(runner.PASSED_MARKERS))
def test_a_refused_record_carrying_any_passed_marker_is_ambiguous(marker: str) -> None:
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_ambiguous$"):
        boundary(predecessor={marker: True})


def test_a_refused_record_must_carry_every_refused_field_and_no_receipt() -> None:
    for name in sorted(runner.REFUSED_RESULT_FIELDS):
        record = {key: value for key, value in PREDECESSOR.items() if key != name}
        with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
            runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, record, "a" * 64, "b" * 64,
                                             expected=EXPECTED)
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, PREDECESSOR, "a" * 64, "b" * 64,
                                         expected=EXPECTED, terminal_receipt=("evidence/x.json", b"{}"))
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, PREDECESSOR, "a" * 64, "b" * 64,
                                         expected=EXPECTED, intent=(f"private/{PRIOR}-INTENT.json", b"{}"))
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_residue$"):
        boundary(predecessor={"residual_cloe_networks": False})


# The passed predecessor mirrors the NATIVE7 RESULT and TERMINAL shapes (key names only; digests are synthetic).
SEVEN = "RC010-W5-GENERATED-QUALIFICATION-NATIVE7"
FIVE = list(STAGES)
RECEIPT_NAME = f"evidence/{SEVEN}-TERMINAL.json"
RECEIPT = {"bundle_sha256": "a" * 64, "cleanup_verified": True, "generated_only": True, "schema": TERMINAL,
           "terminal_bytes": 1913, "terminal_sha256": "f" * 64}
NATIVE7_RESULT_KEYS = {
    "bundle_sha256", "candidate", "cleanup_verified", "exact_review_sha256", "generated_only_exceptions",
    "grant_sha256", "launcher_exit", "outcome", "phase", "preparation_identity_sha256", "residual_cloe_networks",
    "residual_cloe_volumes", "residual_cloe_w5_containers", "sealed_study_executed", "sealed_study_preconditions",
    "stages_approved", "successor_starts_consumed", "terminal_evidence", "terminal_evidence_sha256",
    "terminal_sha256", "tree",
}
PASSED = {
    "bundle_sha256": "a" * 64, "candidate": OLD[0], "cleanup_verified": True, "exact_review_sha256": "e" * 64,
    "generated_only_exceptions": ["generated exception"], "grant_sha256": "b" * 64, "launcher_exit": 0,
    "outcome": "passed", "phase": SEVEN, "preparation_identity_sha256": "sha256:" + "9" * 64,
    "residual_cloe_networks": 0, "residual_cloe_volumes": 0, "residual_cloe_w5_containers": 0,
    "sealed_study_executed": False, "sealed_study_preconditions": ["generated precondition"], "stages_approved": FIVE,
    "successor_starts_consumed": 1, "terminal_evidence": RECEIPT_NAME, "terminal_sha256": "f" * 64, "tree": OLD[1],
}
PASSED_EXPECTED = Predecessor(kind="passed", phase=SEVEN, terminal=Path("/unused"), terminal_receipt=Path("/unused"),
                              projection=Path("/unused"), source=OLD, stages_approved=FIVE, refusal=None,
                              intent=Path("/unused"))
INTENT_NAME = f"private/{SEVEN}-INTENT.json"
INTENT = dict(candidate=OLD[0], tree=OLD[1], bundle_sha256="a" * 64, grant_sha256="b" * 64,
              review_sha256="e" * 64, command_sha256="7" * 64, preparation_identity_sha256="sha256:" + "9" * 64)


def passed_boundary(reviewed=None, projection=None, predecessor=None, drop=(), receipt=None, raw=None,
                    name=RECEIPT_NAME, expected=PASSED_EXPECTED, missing=False, intent=None, intent_raw=None,
                    intent_name=""):
    raw = enc(RECEIPT | (receipt or {})) if raw is None else raw
    record = {key: value for key, value in (PASSED | {"terminal_evidence_sha256": sha(raw)} | (predecessor or {})).items()
              if key not in drop}
    # By default the intent attests whatever record is under test, so each later check is reached on its own.
    attested = {name: record.get(name, INTENT[name]) for name in ("candidate", "tree", "bundle_sha256",
                                                                   "grant_sha256", "preparation_identity_sha256")}
    attested["review_sha256"] = record.get("exact_review_sha256", INTENT["review_sha256"])
    intent_raw = intent_record(**(INTENT | attested | (intent or {}))) if intent_raw is None else intent_raw
    intent_name = f"private/{record.get('phase', SEVEN)}-INTENT.json" if intent_name == "" else intent_name
    runner.verify_successor_boundary(reviewed or {"successor_starts": 1}, PROJECTION | (projection or {}), record,
                                     "a" * 64, "b" * 64, expected=expected,
                                     terminal_receipt=None if missing else (name, raw),
                                     intent=None if intent_name is None else (intent_name, intent_raw))


def test_the_passed_predecessor_boundary_accepts_one_fresh_successor_after_a_source_change() -> None:
    assert set(PASSED) | {"terminal_evidence_sha256"} == NATIVE7_RESULT_KEYS
    assert NATIVE7_RESULT_KEYS == runner.PASSED_RESULT_FIELDS | set(runner.PASSED_RESULT_OPTIONAL)
    passed_boundary()
    passed_boundary(drop=tuple(runner.PASSED_RESULT_OPTIONAL))


PASSED_REJECTIONS: dict[str, tuple[dict, str]] = {
    "successor_starts=2": (dict(reviewed={"successor_starts": 2}), "successor_starts"),
    "unknown key": (dict(predecessor={"host_failure": "x"}), "predecessor_passed_fields"),
    "carried refusal": (dict(predecessor={"refusal": REFUSAL}), "predecessor_passed_fields"),
    "carried preflight": (dict(predecessor={"preflight_passed": True}), "predecessor_passed_fields"),
    "carried receipt digest": (dict(predecessor={"terminal_receipt_sha256": None}), "predecessor_passed_fields"),
    "missing exact review": (dict(drop=("exact_review_sha256",)), "predecessor_passed_fields"),
    "missing preparation identity": (dict(drop=("preparation_identity_sha256",)), "predecessor_passed_fields"),
    "no intent": (dict(intent_name=None), "predecessor_intent"),
    "intent of another phase": (dict(intent_name=f"private/{PRIOR}-INTENT.json"), "predecessor_intent"),
    "substituted intent review": (dict(intent={"review_sha256": "0" * 64}), "predecessor_intent"),
    "substituted intent candidate": (dict(intent={"candidate": NEW[0]}), "predecessor_intent"),
    "substituted intent tree": (dict(intent={"tree": NEW[1]}), "predecessor_intent"),
    "substituted intent bundle": (dict(intent={"bundle_sha256": "c" * 64}), "predecessor_intent"),
    "substituted intent grant": (dict(intent={"grant_sha256": "d" * 64}), "predecessor_intent"),
    "substituted intent identity": (dict(intent={"preparation_identity_sha256": "sha256:" + "8" * 64}),
                                    "predecessor_intent"),
    "intent command not hex": (dict(intent={"command_sha256": "sha256:" + "7" * 64}), "predecessor_intent"),
    "intent not generated": (dict(intent_raw=enc({**INTENT, "generated_only": False})), "predecessor_intent"),
    "intent extra key": (dict(intent_raw=enc({**INTENT, "generated_only": True, "outcome": "passed"})),
                         "predecessor_intent"),
    "intent missing key": (dict(intent_raw=enc({**INTENT})), "predecessor_intent"),
    "intent non-canonical": (dict(intent_raw=json.dumps({**INTENT, "generated_only": True}).encode()),
                             "predecessor_intent"),
    "intent malformed": (dict(intent_raw=b"{"), "predecessor_intent"),
    "missing cleanup": (dict(drop=("cleanup_verified",)), "predecessor_passed_fields"),
    "missing outcome": (dict(drop=("outcome",)), "predecessor_passed_fields"),
    "missing terminal evidence": (dict(drop=("terminal_evidence",)), "predecessor_passed_fields"),
    "upper-case grant": (dict(predecessor={"grant_sha256": "B" * 64}), "predecessor_passed_fields"),
    "boolean residue": (dict(predecessor={"residual_cloe_volumes": False}), "predecessor_passed_fields"),
    "boolean starts": (dict(predecessor={"successor_starts_consumed": True}), "predecessor_passed_fields"),
    "bare preparation identity": (dict(predecessor={"preparation_identity_sha256": "9" * 64}),
                                  "predecessor_passed_fields"),
    "free-text exceptions": (dict(predecessor={"generated_only_exceptions": "x"}), "predecessor_passed_fields"),
    "outcome refused": (dict(predecessor={"outcome": "refused"}), "predecessor_outcome"),
    "launcher exit 2": (dict(predecessor={"launcher_exit": 2}), "predecessor_outcome"),
    "launcher exit False": (dict(predecessor={"launcher_exit": False}), "predecessor_outcome"),
    "cleanup unverified": (dict(predecessor={"cleanup_verified": False}), "predecessor_cleanup"),
    "no receipt": (dict(missing=True), "predecessor_terminal_evidence"),
    "other receipt name": (dict(name="evidence/other.json"), "predecessor_terminal_evidence"),
    "receipt digest": (dict(predecessor={"terminal_evidence_sha256": "0" * 64}), "predecessor_terminal_evidence"),
    "receipt schema": (dict(receipt={"schema": "cloe-w5-generated-supervisor-refusal-v1"}),
                       "predecessor_terminal_receipt"),
    "receipt extra key": (dict(receipt={"outcome": "passed"}), "predecessor_terminal_receipt"),
    "receipt cleanup": (dict(receipt={"cleanup_verified": False}), "predecessor_terminal_receipt"),
    "receipt not generated": (dict(receipt={"generated_only": False}), "predecessor_terminal_receipt"),
    "receipt bundle": (dict(receipt={"bundle_sha256": "0" * 64}), "predecessor_terminal_receipt"),
    "receipt terminal": (dict(receipt={"terminal_sha256": "0" * 64}), "predecessor_terminal_receipt"),
    "receipt empty terminal": (dict(receipt={"terminal_bytes": 0}), "predecessor_terminal_receipt"),
    "receipt text bytes": (dict(receipt={"terminal_bytes": "1913"}), "predecessor_terminal_receipt"),
    "receipt malformed": (dict(raw=b"{"), "predecessor_terminal_receipt"),
    "earlier phase": (dict(predecessor={"phase": PRIOR}), "predecessor_phase"),
    "residual container": (dict(predecessor={"residual_cloe_w5_containers": 1}), "predecessor_residue"),
    "residual network": (dict(predecessor={"residual_cloe_networks": 1}), "predecessor_residue"),
    "residual volume": (dict(predecessor={"residual_cloe_volumes": 1}), "predecessor_residue"),
    "sealed study executed": (dict(predecessor={"sealed_study_executed": True}), "predecessor_residue"),
    "predecessor on another source": (dict(predecessor={"candidate": "5" * 40}), "predecessor_source"),
    "same candidate": (dict(projection={"candidate": OLD[0]}), "successor_source"),
    "same tree": (dict(projection={"tree": OLD[1]}), "successor_source"),
    "four stages": (dict(predecessor={"stages_approved": FOUR}), "predecessor_stages"),
    "four stages bound": (dict(predecessor={"stages_approved": FOUR},
                               expected=dataclasses.replace(PASSED_EXPECTED, stages_approved=FOUR)),
                          "predecessor_stages"),
    "two starts consumed": (dict(predecessor={"successor_starts_consumed": 2}), "predecessor_start"),
    "other predecessor bundle": (dict(predecessor={"bundle_sha256": "0" * 64}, receipt={"bundle_sha256": "0" * 64}),
                                 "predecessor_preparation"),
    "other predecessor grant": (dict(predecessor={"grant_sha256": "0" * 64}), "predecessor_preparation"),
    "reused bundle": (dict(projection={"bundle_sha256": "a" * 64}), "successor_bundle"),
    "reused grant": (dict(projection={"draft_grant_sha256": "b" * 64}), "successor_grant"),
    "refused record bound as passed": (dict(predecessor={"refusal": REFUSAL, "launcher_exit": 2}),
                                       "predecessor_passed_fields"),
    "unknown kind": (dict(expected=dataclasses.replace(PASSED_EXPECTED, kind="aborted")), "predecessor_kind"),
}


@pytest.mark.parametrize("label", list(PASSED_REJECTIONS))
def test_passed_successor_boundary_rejects_each_malformed_or_ambiguous_predecessor(label: str) -> None:
    changes, code = PASSED_REJECTIONS[label]
    with pytest.raises(ValueError, match="matched_input:w5_qualification_host_" + code + "$"):
        passed_boundary(**changes)


def test_a_passed_record_bound_as_refused_is_refused() -> None:
    record = PASSED | {"terminal_evidence_sha256": sha(enc(RECEIPT))}
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, record, "a" * 64, "b" * 64,
                                         expected=dataclasses.replace(EXPECTED, phase=SEVEN, stages_approved=FIVE))


def test_the_intent_record_is_the_runner_shape_and_attests_the_passed_result() -> None:
    raw = intent_record(**INTENT)
    assert set(json.loads(raw)) == INTENT_FIELDS and raw == enc(json.loads(raw)) and json.loads(raw)["generated_only"]
    passed_boundary(intent_raw=raw)
    reserve = runner.main.__code__.co_consts
    assert "intent_record" in runner.main.__code__.co_names or any(
        "intent_record" in getattr(const, "co_names", ()) for const in reserve)
