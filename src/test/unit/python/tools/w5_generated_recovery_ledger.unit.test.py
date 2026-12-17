"""Generated evidence for the generated reservation and recovery ledger builder (ADR 0244, R4b and R4c)."""

import os
from pathlib import Path
from typing import Any

import pytest

from retrieval_supplement_primitives import digest_bytes
from w5_generated_recovery_ledger import (
    build_generated_ledgers, complete_generated_attempt_2, extend_generated_ledger, write_generated_attempt_2_terminal,
    write_generated_diagnostic,
)
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_recovery_ledger import load_recovery_ledger
from w5_recovery_records import (
    ATTEMPT_2_TERMINAL, DISPOSITION_1, O0_KINDS, o0_name, reservation_slot,
)

COHORT = "sha256:" + "9" * 64


def _root(path: Path) -> Path:
    path.mkdir()
    path.chmod(0o700)
    return path


def _roots(base: Path) -> tuple[Path, Path]:
    return _root(base / "reservation"), _root(base / "recovery")


@pytest.mark.parametrize("supersessions", [None, {"launcher": 1, "exposure": 3}, {"provenance": 2}])
def test_built_ledgers_load_cleanly(tmp_path, supersessions):
    reservation, recovery = _roots(tmp_path.resolve())
    built = build_generated_ledgers(reservation, recovery, cohort_sha256=COHORT, supersessions=supersessions)
    assert os.listdir(reservation) == [reservation_slot(COHORT)]
    assert built.primary_sha256 == digest_bytes((reservation / reservation_slot(COHORT)).read_bytes())
    ledger = load_recovery_ledger(recovery, identity=built.recovery_identity, cohort_sha256=COHORT)
    counts = supersessions or {}
    first = ledger.disposition_1
    assert first is not None and first.record is not None
    for kind in O0_KINDS:
        latest = ledger.latest_o0(kind)
        assert latest is not None
        assert latest.name.name == o0_name(kind, COHORT, counts.get(kind, 0))
        assert latest.sha256 == built.o0_sha256[kind]
        assert first.record["o0_records"][kind] == {"name": latest.name.name, "sha256": latest.sha256}
    assert first.sha256 == built.disposition_1_sha256
    assert len(ledger.members) == 4 + sum(counts.values())


def test_builder_is_deterministic_per_cohort(tmp_path):
    first = build_generated_ledgers(*_roots(_mk(tmp_path, "one")), cohort_sha256=COHORT)
    second = build_generated_ledgers(*_roots(_mk(tmp_path, "two")), cohort_sha256=COHORT)
    assert (first.o0_sha256, first.disposition_1_sha256) == (second.o0_sha256, second.disposition_1_sha256)
    other = build_generated_ledgers(*_roots(_mk(tmp_path, "three")), cohort_sha256="sha256:" + "8" * 64)
    assert other.disposition_1_sha256 != first.disposition_1_sha256


def _mk(tmp_path: Path, name: str) -> Path:
    path = tmp_path.resolve() / name
    path.mkdir()
    return path


def test_builder_can_stop_before_disposition_1(tmp_path):
    reservation, recovery = _roots(tmp_path.resolve())
    built = build_generated_ledgers(reservation, recovery, cohort_sha256=COHORT, disposition_1=False)
    assert built.disposition_1_sha256 is None
    assert DISPOSITION_1 not in os.listdir(recovery)
    assert len(load_recovery_ledger(recovery, identity=built.recovery_identity, cohort_sha256=COHORT).members) == 3


def test_builder_refuses_unfit_roots(tmp_path):
    base = tmp_path.resolve()
    reservation, recovery = _roots(base)
    (recovery / "stale").write_text("")
    with pytest.raises(ValueError, match="w5_generated_recovery_root_not_empty"):
        build_generated_ledgers(reservation, recovery, cohort_sha256=COHORT)
    assert os.listdir(reservation) == []
    nested = _root(reservation / "inner")
    with pytest.raises(ValueError, match="w5_generated_recovery_root_not_empty"):
        build_generated_ledgers(reservation, nested, cohort_sha256=COHORT)
    # Two empty roots can share backing only by being the same directory.
    alone = _root(base / "alone")
    with pytest.raises(ValueError, match="w5_generated_recovery_root_overlap"):
        build_generated_ledgers(alone, alone, cohort_sha256=COHORT)
    assert os.listdir(alone) == []
    loose = _root(base / "loose")
    loose.chmod(0o755)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        build_generated_ledgers(_root(base / "fresh"), loose, cohort_sha256=COHORT)
    with pytest.raises(ValueError, match="w5_generated_supersessions"):
        build_generated_ledgers(_root(base / "r1"), _root(base / "r2"), cohort_sha256=COHORT,
                                supersessions={"launcher": 4})
    home = _mk(tmp_path, "home")
    (home / QUALIFICATION_HOME_MARKER).write_text("")
    with pytest.raises(ValueError, match="w5_recovery_qualification_home"):
        build_generated_ledgers(_root(home / "reservation"), _root(home / "recovery"), cohort_sha256=COHORT)


def _place(root: Path, name: str, raw: bytes) -> None:
    """Stands in for R6's attempt 2 terminal, which the builder never places."""
    fd = os.open(root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(fd, raw)
    os.close(fd)


@pytest.mark.parametrize("branch,diagnostics,kinds", [
    ("a", 2, ["attempt_2_disposition", "attempt_2_review", "attempt_2_terminal", "decision"]),
    ("b", 2, ["attempt_2_disposition", "attempt_2_review", "attempt_2_terminal", "decision"]),
    ("c", 2, ["terminal_disposition"]),
    ("d", 0, ["terminal_disposition"]),
    ("d", 3, ["terminal_disposition"]),
    ("e", 0, ["terminal_disposition"]),
    ("e", 4, ["terminal_disposition"]),
])
def test_extended_ledgers_hold_each_new_kind_and_load_cleanly(tmp_path, branch, diagnostics, kinds):
    reservation, recovery = _roots(tmp_path.resolve())
    built = build_generated_ledgers(reservation, recovery, cohort_sha256=COHORT)
    options: dict[str, Any] = {"identity": built.recovery_identity, "cohort_sha256": COHORT}
    for index in range(1, diagnostics + 1):
        write_generated_diagnostic(reservation, recovery, reservation_identity=built.reservation_identity,
                                   recovery_identity=built.recovery_identity, cohort_sha256=COHORT)
    written = extend_generated_ledger(recovery, branch=branch, **options)
    if branch in ("a", "b"):
        write_generated_attempt_2_terminal(recovery, **options)
        written |= complete_generated_attempt_2(recovery, **options)
    ledger = load_recovery_ledger(recovery, **options)
    added = sorted(item.name.kind for item in ledger.members.values()
                   if item.name.kind not in ("o0", "disposition", "diagnostic", "review"))
    assert added == kinds
    assert {name: ledger.members[name].sha256 for name in written} == written
    assert [item.name.index for item in ledger.reviews] == [1]


def test_attempt_2_records_wait_for_the_placed_terminal_and_can_stop_after_o8(tmp_path):
    reservation, recovery = _roots(tmp_path.resolve())
    built = build_generated_ledgers(reservation, recovery, cohort_sha256=COHORT)
    options: dict[str, Any] = {"identity": built.recovery_identity, "cohort_sha256": COHORT}
    with pytest.raises(ValueError, match="w5_generated_recovery_diagnostics"):
        extend_generated_ledger(recovery, branch="b", **options)
    for index in (1, 2):
        write_generated_diagnostic(reservation, recovery, reservation_identity=built.reservation_identity,
                                   recovery_identity=built.recovery_identity, cohort_sha256=COHORT)
    extend_generated_ledger(recovery, branch="b", **options)
    with pytest.raises(ValueError, match="w5_generated_recovery_extension_state"):
        extend_generated_ledger(recovery, branch="b", **options)
    with pytest.raises(ValueError, match="w5_generated_attempt_2_terminal_missing"):
        complete_generated_attempt_2(recovery, **options)
    write_generated_attempt_2_terminal(recovery, **options)
    assert list(complete_generated_attempt_2(recovery, disposition=False, **options)) == ["w5r-attempt-2-review.json"]
    assert "w5r-attempt-2-disposition-1.json" not in os.listdir(recovery)
    with pytest.raises(ValueError, match="w5_generated_recovery_branch"):
        extend_generated_ledger(recovery, branch="f", **options)
