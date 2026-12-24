"""Prove the in-tree qualification runner records exactly one result: refusal, qualified failure or terminal.

CLOE-RC010-W5-FAILPOINT-TERMINAL1: a declared failure point may end only with its own failure terminal after exactly
the stages before it; a TERMINAL needs no declared point and all five approvals; a refusal exits two.
"""

import json
from pathlib import Path

import pytest

from common_lore_index_test_support.w5_native_qualification_host_cases import (
    PASSED_TERMINAL, PHASE8, REFUSAL, written as _written,
)
import run_w5_generated_qualification as runner
from retrieval_supplement_primitives import canonical_bytes
from w5_native_qualification_attempt import STAGES, enc


def _failure_terminal(point: str = "before_observer") -> dict:
    from w5_native_qualification_stage_frames import (
        FAILURE_REFUSALS, failure_terminal_line, read_failure_terminal,
    )
    record = canonical_bytes({
        "schema": "cloe-w5-heldout-qualification-failure-v1", "point": point, "refusal": FAILURE_REFUSALS[point],
        "reservation_sha256": "1" * 64, "terminal_sha256": "2" * 64,
        "scope": {"catalog_absent": True, "observer_absent": True, "observer_was_login": point == "after_observer",
                  "logins_absent": True}})
    terminal = read_failure_terminal(failure_terminal_line(record, bundle_sha256="c" * 64, failure_point=point),
                                     bundle_sha256="c" * 64)
    assert terminal is not None
    return terminal




@pytest.mark.parametrize("point, approved", (("before_observer", list(STAGES[:3])), ("after_observer", list(STAGES[:4]))))
def test_a_qualified_failure_writes_only_its_failure_qualified_record(tmp_path: Path, capsys, point: str,
                                                                      approved: list) -> None:
    from w5_native_qualification_attempt import FAILURE_QUALIFIED_SCHEMA, verify_failure_qualified_record

    root = tmp_path.resolve()
    terminal = _failure_terminal(point)
    runner.write_result(root, PHASE8, terminal, failure_point=point, approved=approved)
    assert _written(root) == [f"evidence/{PHASE8}-FAILURE-QUALIFIED.json"]
    raw = (root / f"evidence/{PHASE8}-FAILURE-QUALIFIED.json").read_bytes()
    assert raw == enc({
        "schema": FAILURE_QUALIFIED_SCHEMA, "bundle_sha256": "c" * 64, "failure_point": point,
        "stages_approved": approved, "failure_record": terminal["failure_record"],
        "failure_record_sha256": terminal["failure_record_sha256"],
        "failure_record_bytes": terminal["failure_record_bytes"], "cleanup_verified": True, "generated_only": True})
    verify_failure_qualified_record(raw, {"bundle_sha256": "c" * 64, "failure_point": point,
                                          "failure_record_sha256": terminal["failure_record_sha256"]})
    assert json.loads(capsys.readouterr().out) == {"failure_qualified": point, "stages_approved": approved}


WRITE_REFUSALS = {
    "declared point, ordinary terminal": (PASSED_TERMINAL, "before_observer", list(STAGES[:3]), "failure_terminal"),
    "declared point, other point": (_failure_terminal("after_observer"), "before_observer", list(STAGES[:3]),
                                    "failure_terminal"),
    "declared point, model approved too": (_failure_terminal(), "before_observer", list(STAGES[:4]),
                                           "failure_terminal"),
    "declared point, rank missing": (_failure_terminal(), "before_observer", list(STAGES[:2]), "failure_terminal"),
    "declared point, all five": (_failure_terminal("after_observer"), "after_observer", list(STAGES),
                                 "failure_terminal"),
    "undeclared failure terminal": (_failure_terminal(), None, list(STAGES[:3]), "terminal_stages"),
    "undeclared failure terminal, all five": (_failure_terminal(), None, list(STAGES), "terminal_stages"),
    "terminal after four approvals": (PASSED_TERMINAL, None, list(STAGES[:4]), "terminal_stages"),
    "terminal without publication": (PASSED_TERMINAL, None, list(STAGES[1:]), "terminal_stages"),
}


@pytest.mark.parametrize("label", list(WRITE_REFUSALS))
def test_any_other_result_is_refused_without_writing(tmp_path: Path, label: str) -> None:
    terminal, point, approved, code = WRITE_REFUSALS[label]
    root = tmp_path.resolve()
    with pytest.raises(ValueError, match="w5_qualification_host_" + code + "$"):
        runner.write_result(root, PHASE8, terminal, failure_point=point, approved=approved)
    assert _written(root) == []


def test_a_terminal_is_written_only_after_all_five_approvals(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    runner.write_result(root, PHASE8, PASSED_TERMINAL, failure_point=None, approved=list(STAGES))
    assert _written(root) == [f"evidence/{PHASE8}-TERMINAL.json"]
    assert (root / f"evidence/{PHASE8}-TERMINAL.json").read_bytes() == enc(
        PASSED_TERMINAL | {"cleanup_verified": True, "generated_only": True})


@pytest.mark.parametrize("point", (None, "before_observer"))
def test_a_refusal_is_still_recorded_and_exits_two(tmp_path: Path, point) -> None:
    root = tmp_path.resolve()
    refusal = {"schema": runner.REFUSAL_RESULT, "reason": REFUSAL, "exit_status": 2}
    with pytest.raises(SystemExit) as raised:
        runner.write_result(root, PHASE8, refusal, failure_point=point, approved=list(STAGES[:2]))
    assert raised.value.code == 2 and _written(root) == [f"evidence/{PHASE8}-REFUSAL.json"]
    assert (root / f"evidence/{PHASE8}-REFUSAL.json").read_bytes() == enc(refusal | {"generated_only": True})
