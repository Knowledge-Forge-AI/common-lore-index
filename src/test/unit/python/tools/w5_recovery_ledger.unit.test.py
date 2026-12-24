"""Generated evidence for the W5 recovery-ledger root checks, loader and validating writer (ADR 0244, R4b, R4c)."""

import fcntl
import hashlib
import os
from pathlib import Path
import stat
from typing import Any

import pytest

from retrieval_supplement_primitives import canonical_bytes
from w5_generated_recovery_ledger import (
    build_generated_ledgers, generated_attempt_2_observation, generated_attempt_2_terminal, generated_diagnostic,
    write_generated_diagnostic,
)
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_recovery_ledger import bind_recovery_root, load_recovery_ledger, write_recovery_record
from w5_recovery_records import (
    ATTEMPT_1_RECORD, ATTEMPT_2_TERMINAL, CANDIDATE_COMMIT, DISPOSITION_1, DISPOSITION_SCHEMA, EXPOSURE_CLASSES,
    O0_KINDS, decision_name, diagnostic_name, o0_name, reservation_slot, review_name,
)

COHORT = "sha256:" + "7" * 64
COMMON = ["host_rank_terminal_unwitnessed", "rank_journal_not_persisted"]
HEAD = {"commit": "a" * 40, "tree": "b" * 40}


def _root(path: Path) -> Path:
    path.mkdir()
    path.chmod(0o700)
    return path


@pytest.fixture
def roots(tmp_path):
    base = tmp_path.resolve()
    return _root(base / "reservation"), _root(base / "recovery")


def _identity(root: Path) -> tuple[int, int]:
    info = root.stat()
    return info.st_dev, info.st_ino


def _write(root: Path, name: str, record: dict) -> str:
    return write_recovery_record(root, name, record, identity=_identity(root), cohort_sha256=COHORT)


def _load(root: Path):
    return load_recovery_ledger(root, identity=_identity(root), cohort_sha256=COHORT)


def _terminal_raw() -> bytes:
    """A valid R6 attempt 2 terminal (a kept floor), so only the ledger rules can refuse it."""
    observation = generated_attempt_2_observation(COHORT, "inconclusive_floor", ("F5_multi_entry_file",))
    return canonical_bytes(generated_attempt_2_terminal(COHORT, observation))


def _place(root: Path, name: str, raw: bytes, mode: int = 0o600) -> str:
    fd = os.open(root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    os.write(fd, raw)
    os.close(fd)
    os.chmod(root / name, mode)
    return hashlib.sha256(raw).hexdigest()


def _o0(kind: str, **changes) -> dict:
    records: dict[str, dict[str, Any]] = {
        "launcher": {"schema": "cloe-w5-recovery-launcher-record-v1", "launcher_sha256": "1" * 64,
                     "run_record_sha256": "2" * 64, "exported_members": [], "supervisor_removed": True,
                     "residual_journal": "none"},
        "provenance": {"schema": "cloe-w5-recovery-provenance-v1", "approval_pin_sha256": "3" * 64,
                       "terminal_name_sha256": "3" * 64, "report_plan_sha256": "3" * 64, "matched": True,
                       "run_record_names_approved_image": True, "run_record_names_approved_wheel": True},
        "exposure": {"schema": "cloe-w5-recovery-exposure-scan-v1", "scanned_member_sha256s": ["4" * 64],
                     "class_counts": dict.fromkeys(EXPOSURE_CLASSES, 0)},
    }
    return {**records[kind], **changes}


def _disposition_1(refs: dict) -> dict:
    return {"schema": DISPOSITION_SCHEMA, "reservation_slot": reservation_slot(COHORT),
            "candidate_commit": CANDIDATE_COMMIT, "attempt_record": dict(ATTEMPT_1_RECORD),
            "classification": "incomplete_technical", "exposure": "none", "o0_records": refs}


def _ready(roots, **kwargs):
    reservation, recovery = roots
    return build_generated_ledgers(reservation, recovery, cohort_sha256=COHORT, **kwargs)


def _review(first: str, index: int = 1, branch: str = "d", diagnostics=(), cause: str = "cap_reached") -> dict:
    a = branch == "a"
    return {
        "schema": "cloe-w5-heldout-recovery-review-v1", "index": index, "disposition_1_sha256": first,
        "diagnostics": list(diagnostics), "comparison": dict.fromkeys(
            ("head", "p_old_verdict", "conditions", "disclosures", "request_caps_passed", "measurement_sha256"), True)
        | {"p_old_clauses": [True] * 10} if a else None,
        "p_old": {"verdict": "below_floor", "clauses": [i == 3 for i in range(10)]} if a else None,
        "classification": {"floor": [], "technical": []} if a else None, "request_caps_passed": True if a else None,
        "disclosures": {"gap": 0, "gap_covered": 0, "zero_entry_measured": 1, "zero_entry_unmeasured": 0}
        if a else None,
        "attributions": [{"subject": 3, "ruling": "T6"}] if a else [], "branch": branch,
        "cause": cause if branch == "e" else None,
        "defect_codes": sorted([*COMMON, "R_lexical_entries_exactly_one"]) if a else COMMON,
        "expected_measurement_sha256": "f" * 64 if a else None, "head": dict(HEAD) if a else None,
    }


def _diagnostics(roots: tuple[Path, Path], count: int = 2) -> list[dict]:
    """Parseable diagnostics on ``HEAD``, written through the section 5.4 entry point (R5b)."""
    reservation, recovery = roots
    return [{"name": diagnostic_name(n, COHORT), "sha256": write_generated_diagnostic(
        reservation, recovery, reservation_identity=_identity(reservation), recovery_identity=_identity(recovery),
        cohort_sha256=COHORT, head=HEAD)} for n in range(1, count + 1)]


def _decision(first: str, review: dict, review_ref: dict) -> dict:
    return {"schema": "cloe-w5-heldout-recovery-decision-v1", "index": 1,
            "reservation_slot": reservation_slot(COHORT), "disposition_1_sha256": first,
            "branch": review["branch"], "review": review_ref, "diagnostics": review["diagnostics"],
            "defect_codes": review["defect_codes"], "floor_conditions": review["classification"]["floor"],
            "expected_measurement_sha256": review["expected_measurement_sha256"], "head": review["head"]}


def test_root_checks(tmp_path):
    base = tmp_path.resolve()
    root = _root(base / "recovery")
    other = _root(base / "outbox")
    assert bind_recovery_root(root, others=[other]).identity == _identity(root)
    for overlapping in (root, base, root / "inner"):
        if not overlapping.exists():
            _root(overlapping)
        with pytest.raises(ValueError, match="w5_recovery_root_overlap"):
            bind_recovery_root(root, others=[overlapping])
    with pytest.raises(ValueError, match="w5_recovery_other_root"):
        bind_recovery_root(root, others=[Path("outbox")])
    link = base / "link"
    link.symlink_to(root)
    with pytest.raises(ValueError, match="w5_authority_root_path"):
        bind_recovery_root(link)
    with pytest.raises(ValueError, match="w5_authority_root_path"):
        bind_recovery_root(Path("recovery"))
    open_root = _root(base / "open")
    open_root.chmod(0o750)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        bind_recovery_root(open_root)
    (base / QUALIFICATION_HOME_MARKER).write_text("")
    with pytest.raises(ValueError, match="w5_recovery_qualification_home"):
        bind_recovery_root(root)


def test_loader_refuses_another_root_identity(roots):
    _, recovery = roots
    with pytest.raises(ValueError, match="w5_recovery_root_drift"):
        load_recovery_ledger(recovery, identity=_identity(roots[0]), cohort_sha256=COHORT)


def test_invalid_record_is_refused_before_any_write(roots):
    _, recovery = roots
    with pytest.raises(ValueError, match="unknown_fields"):
        _write(recovery, o0_name("launcher", COHORT), _o0("launcher", extra=1))
    with pytest.raises(ValueError, match="w5_diagnostic_record"):
        _write(recovery, diagnostic_name(1, COHORT), {})
    with pytest.raises(ValueError, match="w5_recovery_disposition_1_missing"):
        _write(recovery, review_name(1), _review("0" * 64))
    assert os.listdir(recovery) == []


def test_writer_publishes_exclusive_private_members(roots):
    _, recovery = roots
    name = o0_name("launcher", COHORT)
    digest = _write(recovery, name, _o0("launcher"))
    info = os.stat(recovery / name, follow_symlinks=False)
    assert stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1
    assert digest == hashlib.sha256((recovery / name).read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="w5_recovery_member_exists"):
        _write(recovery, name, _o0("launcher"))
    assert os.listdir(recovery) == [name]


def test_supersession_chain_order_digest_and_cap(roots):
    _, recovery = roots
    name = o0_name("provenance", COHORT)
    previous = _write(recovery, name, _o0("provenance"))
    with pytest.raises(ValueError, match="w5_recovery_supersession_order"):
        _write(recovery, o0_name("provenance", COHORT, 2), _o0("provenance", supersedes_sha256=previous, reason="x"))
    with pytest.raises(ValueError, match="w5_recovery_supersession_digest"):
        _write(recovery, o0_name("provenance", COHORT, 1), _o0("provenance", supersedes_sha256="0" * 64, reason="x"))
    for index in (1, 2, 3):
        previous = _write(recovery, o0_name("provenance", COHORT, index),
                          _o0("provenance", supersedes_sha256=previous, reason=f"fix {index}"))
    with pytest.raises(ValueError, match="w5_recovery_member_name"):
        _write(recovery, name[:-5] + "-s4.json", _o0("provenance", supersedes_sha256=previous, reason="fix 4"))
    assert _load(recovery).latest_o0("provenance").sha256 == previous


def test_no_o0_record_after_disposition_1(roots):
    generated = _ready(roots)
    _, recovery = roots
    for kind in O0_KINDS:
        with pytest.raises(ValueError, match="w5_recovery_o0_after_disposition_1"):
            _write(recovery, o0_name(kind, COHORT, 1),
                   _o0(kind, supersedes_sha256=generated.o0_sha256[kind], reason="late"))


@pytest.mark.parametrize("exposure_class", EXPOSURE_CLASSES)
def test_disposition_1_refused_for_any_nonzero_exposure_class(roots, exposure_class):
    _ready(roots, disposition_1=False)
    _, recovery = roots
    refs = {kind: {"name": o0_name(kind, COHORT), "sha256": _load(recovery).latest_o0(kind).sha256}
            for kind in O0_KINDS}
    counts = dict.fromkeys(EXPOSURE_CLASSES, 0) | {exposure_class: 1}
    refs["exposure"] = {"name": o0_name("exposure", COHORT, 1), "sha256": _write(
        recovery, o0_name("exposure", COHORT, 1),
        _o0("exposure", class_counts=counts, supersedes_sha256=refs["exposure"]["sha256"], reason="rescan"))}
    with pytest.raises(ValueError, match="w5_recovery_exposure_nonzero"):
        _write(recovery, DISPOSITION_1, _disposition_1(refs))
    assert DISPOSITION_1 not in os.listdir(recovery)


def test_disposition_1_must_name_the_latest_record_of_each_kind(roots):
    _ready(roots, supersessions={"launcher": 1}, disposition_1=False)
    _, recovery = roots
    ledger = _load(recovery)
    latest = {kind: {"name": ledger.latest_o0(kind).name.name, "sha256": ledger.latest_o0(kind).sha256}
              for kind in O0_KINDS}
    stale = dict(latest, launcher={"name": o0_name("launcher", COHORT),
                                   "sha256": ledger.o0_chains["launcher"][0].sha256})
    wrong = dict(latest, provenance={"name": latest["provenance"]["name"], "sha256": "0" * 64})
    for refs in (stale, wrong):
        with pytest.raises(ValueError, match="w5_recovery_disposition_1_o0"):
            _write(recovery, DISPOSITION_1, _disposition_1(refs))
    _write(recovery, DISPOSITION_1, _disposition_1(latest))


def test_disposition_1_refused_when_a_kind_is_missing(roots):
    _, recovery = roots
    refs = {kind: {"name": o0_name(kind, COHORT), "sha256": _write(recovery, o0_name(kind, COHORT), _o0(kind))}
            for kind in ("launcher", "provenance")}
    refs["exposure"] = {"name": o0_name("exposure", COHORT), "sha256": "4" * 64}
    with pytest.raises(ValueError, match="w5_recovery_disposition_1_o0"):
        _write(recovery, DISPOSITION_1, _disposition_1(refs))


def test_loader_refuses_a_hand_placed_stale_disposition_1(roots):
    generated = _ready(roots)
    _, recovery = roots
    late = _o0("launcher", supersedes_sha256=generated.o0_sha256["launcher"], reason="placed by hand")
    _place(recovery, o0_name("launcher", COHORT, 1), canonical_bytes(late))
    with pytest.raises(ValueError, match="w5_recovery_disposition_1_o0"):
        _load(recovery)


@pytest.mark.parametrize("change,code", [
    (lambda root: _place(root, ".hidden.body-tmp", b"{}"), "w5_recovery_member_name"),
    (lambda root: _place(root, "w5r-review-1.json", b"{}", 0o644), "w5_recovery_member_custody"),
    (lambda root: _place(root, ATTEMPT_2_TERMINAL, _terminal_raw()), "w5_recovery_attempt_2_without_decision"),
    (lambda root: os.link(root / DISPOSITION_1, root.parent / "second-link"), "w5_recovery_member_custody"),
    (lambda root: (root / diagnostic_name(1, COHORT)).symlink_to(root / DISPOSITION_1), "w5_recovery_member_custody"),
    (lambda root: _place(root, diagnostic_name(2, COHORT), canonical_bytes(generated_diagnostic(COHORT, 2))),
     "w5_recovery_diagnostic_order"),
    (lambda root: _place(root, diagnostic_name(1, COHORT), b"{}"), "w5_diagnostic_record"),
    (lambda root: _place(root, review_name(1), canonical_bytes(_review("0" * 64))), "disposition_1_reference"),
    (lambda root: _place(root, review_name(1), canonical_bytes(_review("0" * 64)) + b" "), "noncanonical"),
])
def test_loader_refusals(roots, change, code):
    _ready(roots)
    change(roots[1])
    with pytest.raises(ValueError, match=code):
        _load(roots[1])


def test_reviews_run_in_order_and_cap_reached_needs_the_cap(roots):
    generated = _ready(roots)
    _, recovery = roots
    first = generated.disposition_1_sha256
    with pytest.raises(ValueError, match="w5_recovery_review_order"):
        _write(recovery, review_name(2), _review(first, 2))
    with pytest.raises(ValueError, match="disposition_1_reference"):
        _write(recovery, review_name(1), _review("0" * 64))
    with pytest.raises(ValueError, match="w5_recovery_cap_not_reached"):
        _write(recovery, review_name(1), _review(first, 1, "e"))
    _write(recovery, review_name(1), _review(first, 1, "e", cause="o0_record_unresolved"))
    _write(recovery, review_name(2), _review(first, 2, "e", cause="o0_error_after_disposition_1"))
    _write(recovery, review_name(3), _review(first, 3, "e"))
    assert [item.name.index for item in _load(recovery).reviews] == [1, 2, 3]


def test_cap_reached_at_the_last_diagnostic(roots):
    generated = _ready(roots)
    _, recovery = roots
    _diagnostics(roots, 4)
    _write(recovery, review_name(1), _review(generated.disposition_1_sha256, 1, "e"))


def test_a_review_must_cite_present_diagnostics_by_their_exact_digest(roots):
    generated = _ready(roots)
    _, recovery = roots
    first = generated.disposition_1_sha256
    cited = _diagnostics(roots)
    disagree = _review(first, 1, "a")["comparison"] | {"measurement_sha256": False}

    def review(diagnostics: list[dict]) -> dict:
        return _review(first, 1, "e", diagnostics, cause="diagnostics_disagree") | {"comparison": disagree,
                                                                                   "head": dict(HEAD)}

    with pytest.raises(ValueError, match="w5_recovery_diagnostic_reference"):
        _write(recovery, review_name(1), review([cited[0], {**cited[1], "sha256": "0" * 64}]))
    (recovery / diagnostic_name(2, COHORT)).unlink()
    with pytest.raises(ValueError, match="w5_recovery_diagnostic_reference"):
        _write(recovery, review_name(1), review(cited))
    assert review_name(1) not in os.listdir(recovery)


def test_loader_refuses_a_review_citing_an_absent_diagnostic(roots):
    generated = _ready(roots)
    _, recovery = roots
    review = _review(generated.disposition_1_sha256, 1, "e", [{"name": diagnostic_name(1, COHORT), "sha256": "9" * 64}],
                     cause="fewer_than_two_complete_diagnostics")
    _place(recovery, review_name(1), canonical_bytes(review))
    with pytest.raises(ValueError, match="w5_recovery_diagnostic_reference"):
        _load(recovery)


@pytest.mark.parametrize("name", ["w5r-attempt-1-disposition-3.json", "w5r-attempt-2-disposition-2.json"])
def test_dispositions_the_spec_does_not_name_stay_outside_the_census(roots, name):
    generated = _ready(roots)
    _, recovery = roots
    later = {"schema": DISPOSITION_SCHEMA, "previous_sha256": generated.disposition_1_sha256}
    with pytest.raises(ValueError, match="w5_recovery_member_name"):
        _write(recovery, name, later)
    _place(recovery, name, canonical_bytes(later))
    with pytest.raises(ValueError, match="w5_recovery_member_name"):
        _load(recovery)


def test_decision_rests_on_the_latest_review_and_closes_reviews(roots):
    generated = _ready(roots)
    _, recovery = roots
    first = generated.disposition_1_sha256
    review = _review(first, 1, "a", _diagnostics(roots))
    ref = {"name": review_name(1), "sha256": _write(recovery, review_name(1), review)}
    for changes, code in (({"review": {**ref, "sha256": "0" * 64}}, "decision_latest_review"),
                          ({"expected_measurement_sha256": "e" * 64}, "decision_review_mismatch"),
                          ({"defect_codes": sorted([*COMMON, "R_other"])}, "decision_review_mismatch")):
        with pytest.raises(ValueError, match=code):
            _write(recovery, decision_name(COHORT), {**_decision(first, review, ref), **changes})
    _write(recovery, decision_name(COHORT), _decision(first, review, ref))
    with pytest.raises(ValueError, match="w5_recovery_review_closed"):
        _write(recovery, review_name(2), _review(first, 2))
    _place(recovery, ATTEMPT_2_TERMINAL, _terminal_raw())
    assert _load(recovery).decision.name.kind == "decision"


def test_a_held_lock_refuses_writers_and_readers(roots):
    _, recovery = roots
    fd = os.open(recovery, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        with pytest.raises(ValueError, match="w5_recovery_ledger_busy"):
            _write(recovery, o0_name("launcher", COHORT), _o0("launcher"))
        with pytest.raises(ValueError, match="w5_recovery_ledger_busy"):
            _load(recovery)
    finally:
        os.close(fd)
    assert os.listdir(recovery) == []


def test_a_umask_that_would_strip_owner_bits_is_refused_before_writing(roots):
    _, recovery = roots
    previous = os.umask(0o277)
    try:
        with pytest.raises(ValueError, match="w5_recovery_umask"):
            _write(recovery, o0_name("launcher", COHORT), _o0("launcher"))
    finally:
        os.umask(previous)
    assert os.listdir(recovery) == []
