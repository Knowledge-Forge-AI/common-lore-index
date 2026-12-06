"""Regression tests for generated supervisor receipts and creation custody."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from w5_generated_host_launch import launch_generated_supervisor
from w5_generated_supervisor_lifecycle import (
    REFUSAL,
    TERMINAL,
    failure_reason,
    reconcile_created_supervisor,
    verify_terminal,
)

BUNDLE = "1" * 64
GRANT = "2" * 64
IDENTIFIER = "3" * 64
NAME = "cloe-w5-supervisor-" + "4" * 32
IMAGE = "sha256:" + "5" * 64
DOCUMENT = {"schema": TERMINAL, "bundle_sha256": BUNDLE, "terminal_sha256": "6" * 64, "terminal_bytes": 17}


def frame(document: dict) -> bytes:
    return json.dumps(document).encode() + b"\n"


def test_supervisor_accepts_one_bound_terminal() -> None:
    assert verify_terminal(frame(DOCUMENT), BUNDLE) == DOCUMENT


@pytest.mark.parametrize("bad", (
    b'{"bundle_sha256":"unbound",' + frame(DOCUMENT)[1:],
    frame(DOCUMENT | {"terminal_sha256": 123}),
    frame(DOCUMENT | {"terminal_bytes": True}),
    frame(DOCUMENT | {"unexpected": None}),
    frame(DOCUMENT) * 2,
))
def test_supervisor_refuses_ambiguous_or_invalid_terminal(bad: bytes) -> None:
    with pytest.raises(ValueError):
        verify_terminal(bad, BUNDLE)


def test_refusal_logs_with_conflicting_codes_are_ignored() -> None:
    raw = frame({"schema": REFUSAL, "reason": "matched_input:w5_fixture"})
    logs = Mock(return_value=raw)
    assert failure_reason({"logs": logs}, IDENTIFIER) == "matched_input:w5_fixture"
    logs.return_value = b'{"reason":"RuntimeError",' + raw[1:]
    assert failure_reason({"logs": logs}, IDENTIFIER) is None


def test_create_recovery_refuses_ambiguous_census() -> None:
    inspect = Mock()
    remove = Mock()
    engine = {"census": lambda: {IDENTIFIER, "7" * 64}, "inspect": inspect, "remove_force": remove}
    with pytest.raises(RuntimeError, match="create recovery census"):
        reconcile_created_supervisor(engine, name=NAME, image=IMAGE, inputs={}, bundle_sha256=BUNDLE, grant_sha256=GRANT)
    inspect.assert_not_called()
    remove.assert_not_called()


def test_consumed_host_intent_refuses_before_loading_grant(tmp_path: Path) -> None:
    (tmp_path / "intent.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_generated_host_run_root"):
        launch_generated_supervisor(tmp_path, {}, docker=Path("/unused"), review_path=tmp_path / "review.json",
            review_sha256=BUNDLE, bundle_sha256=BUNDLE, grant_sha256=GRANT)
