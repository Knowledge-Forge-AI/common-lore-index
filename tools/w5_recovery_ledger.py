"""The W5 recovery ledger: root checks, a validating loader and the validating writer (ADR 0244).

Recovery spec sections 0, 5.4, 6 and 7.4. The ledger is a custodian-owned, append-only directory: members are
exclusive-create, mode 0600, single-link regular files that are never rewritten, named by the closed ``w5r-*``
census. The loader reads every member through one no-follow directory descriptor under a shared ``flock``. The
writer holds an exclusive ``flock`` on that descriptor from the load through publication, so two cooperating writers
cannot both pass the write-time rules; every refusal happens before any byte is written. A crashed publication can
leave a temporary member, which the loader then refuses (fail closed). R6 parses the attempt 2 terminal and checks O8
against it (``w5_recovery_attempt_2_terminal``). Every cited diagnostic must be present with exactly the cited digest.

R5b parses diagnostics (each carrying its H), writes them after disposition-1 and never after the decision, and
checks a review's ``head`` against them (section 7.4.5); ``w5_preflight_diagnostic_state`` holds the 5.4 preconditions.

R4c adds the section 7.4 records and every chain rule of section 7.4.1. The terminal disposition (O6) and the O9
disposition close the ledger: the writer then refuses every kind. The loader holds at most one of the decision and
O6, the decision's review is the latest review and its ``head`` equals that review's, O6 names the latest review
and every present diagnostic, and O9 needs O8, which needs the attempt 2 terminal, which needs the decision. So a
review, diagnostic or decision placed after O6 is refused at load as well as at write.
"""

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import os
from pathlib import Path
import stat
from typing import Any

from retrieval_body_study_files import publish_pinned_root_member
from retrieval_w5_matched_inputs import require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_native_role_inspection import Backing
from w5_recovery_records import (
    ATTEMPT_2_DISPOSITION, ATTEMPT_2_REVIEW, ATTEMPT_2_TERMINAL, DISPOSITION_1, EXPOSURE_CLASSES, MAX_DIAGNOSTICS,
    MAX_RECORD_BYTES, MAX_REVIEWS, MAX_SUPERSESSIONS, O0_KINDS, TERMINAL_DISPOSITION, MemberName, attempt_2_label,
    classify_member_name, sha256_hex,
)
from w5_recovery_attempt_2_terminal import review_terminal_rules
from w5_recovery_review import encode_record, parse_record

_MAX_MEMBERS = 32


@dataclass(frozen=True, slots=True)
class LedgerMember:
    name: MemberName
    raw: bytes
    sha256: str
    record: Mapping[str, Any] | None


@dataclass(frozen=True, slots=True)
class RecoveryLedger:
    """A validated view: every chain rule below holds for exactly these members."""

    cohort_sha256: str
    identity: tuple[int, int]
    members: Mapping[str, LedgerMember]
    o0_chains: Mapping[str, tuple[LedgerMember, ...]]
    reviews: tuple[LedgerMember, ...]
    diagnostics: tuple[LedgerMember, ...]

    def latest_o0(self, kind: str) -> LedgerMember | None:
        chain = self.o0_chains[kind]
        return chain[-1] if chain else None

    def member(self, name: str) -> LedgerMember | None:
        return self.members.get(name)

    @property
    def disposition_1(self) -> LedgerMember | None:
        return self.members.get(DISPOSITION_1)

    @property
    def decision(self) -> LedgerMember | None:
        return next((item for item in self.members.values() if item.name.kind == "decision"), None)


def refuse_qualification_home(path: Path) -> None:
    for directory in (path, *path.parents):
        require_match(not os.path.lexists(directory / QUALIFICATION_HOME_MARKER), "w5_recovery_qualification_home")


def _backing(path: Path) -> Backing:
    require_match(isinstance(path, Path) and path.is_absolute() and path.resolve(strict=True) == path,
                  "w5_recovery_other_root")
    info = path.stat()
    return Backing((info.st_dev, info.st_ino), frozenset((item.st_dev, item.st_ino)
                                                         for item in (parent.stat() for parent in path.parents)))


def bind_recovery_root(root: Path, *, others: Iterable[Path] = ()) -> Backing:
    """Measure a private recovery root that shares no backing with any other root the caller holds.

    ``others`` are the reservation ledger, authorization root, outboxes, evidence roots, cohort inputs and role
    roots (spec section 0). The root is absolute, symlink-free, mode 0700, owned by this user, and outside every
    qualification home.
    """
    require_match(isinstance(root, Path), "w5_recovery_root")
    refuse_qualification_home(root)
    backing = private_authority_backing(root)
    for other in others:
        require_match(not backing.overlaps(_backing(other)), "w5_recovery_root_overlap")
    return backing


@contextmanager
def _locked_root(root: Path, identity: tuple[int, int], operation: int) -> Iterator[int]:
    require_match(isinstance(root, Path), "w5_recovery_root")
    refuse_qualification_home(root)
    require_match(private_authority_backing(root).identity == identity, "w5_recovery_root_drift")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(root, flags)
    except OSError:
        require_match(False, "w5_recovery_root_open")
        raise
    try:
        opened = os.fstat(fd)
        require_match((opened.st_dev, opened.st_ino) == identity and opened.st_uid == os.geteuid()
                      and stat.S_IMODE(opened.st_mode) == 0o700, "w5_recovery_root_drift")
        try:
            fcntl.flock(fd, operation | fcntl.LOCK_NB)
        except OSError:
            require_match(False, "w5_recovery_ledger_busy")
        yield fd
    finally:
        os.close(fd)


def _read(fd: int, name: str, limit: int) -> bytes:
    nofollow = os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        before = os.stat(name, dir_fd=fd, follow_symlinks=False)
        require_match(stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode) == 0o600
                      and before.st_uid == os.geteuid() and before.st_nlink == 1
                      and 0 < before.st_size <= limit, "w5_recovery_member_custody")
        member = os.open(name, os.O_RDONLY | os.O_NONBLOCK | nofollow, dir_fd=fd)
    except OSError:
        require_match(False, "w5_recovery_member_unreadable")
        raise
    try:
        opened = os.fstat(member)
        identity = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        require_match((opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) == identity,
                      "w5_recovery_member_changed")
        chunks: list[bytes] = []
        total = 0
        while chunk := os.read(member, limit + 1 - total):
            chunks.append(chunk)
            total += len(chunk)
            require_match(total <= limit, "w5_recovery_member_custody")
        raw = b"".join(chunks)
        after = os.fstat(member)
    finally:
        os.close(member)
    require_match(len(raw) == before.st_size and (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                  == identity, "w5_recovery_member_changed")
    return raw


def _ref(member: LedgerMember | None) -> dict[str, str] | None:
    return None if member is None else {"name": member.name.name, "sha256": member.sha256}


def _o0_chains(members: Mapping[str, LedgerMember]) -> dict[str, tuple[LedgerMember, ...]]:
    chains: dict[str, tuple[LedgerMember, ...]] = {}
    for kind in O0_KINDS:
        chain = sorted((item for item in members.values() if item.name.o0_kind == kind), key=lambda m: m.name.index)
        require_match([item.name.index for item in chain] == list(range(len(chain)))
                      and len(chain) <= MAX_SUPERSESSIONS + 1, "w5_recovery_supersession_order")
        for previous, current in zip(chain, chain[1:], strict=False):
            assert current.record is not None
            require_match(current.record["supersedes_sha256"] == previous.sha256, "w5_recovery_supersession_digest")
        chains[kind] = tuple(chain)
    return chains


def _check_chains(ledger: RecoveryLedger) -> None:
    members = ledger.members
    first = ledger.disposition_1
    if first is not None:
        assert first.record is not None
        # Disposition-1 names the latest record of each kind, so a supersession written after it fails here.
        for kind in O0_KINDS:
            latest = ledger.latest_o0(kind)
            require_match(latest is not None and first.record["o0_records"][kind]
                          == {"name": latest.name.name, "sha256": latest.sha256}, "w5_recovery_disposition_1_o0")
    require_match([item.name.index for item in ledger.reviews] == list(range(1, len(ledger.reviews) + 1)),
                  "w5_recovery_review_order")
    require_match([item.name.index for item in ledger.diagnostics] == list(range(1, len(ledger.diagnostics) + 1)),
                  "w5_recovery_diagnostic_order")
    for item in (*ledger.reviews, *(m for m in members.values() if m.name.kind == "decision")):
        assert item.record is not None
        require_match(first is not None and item.record["disposition_1_sha256"] == first.sha256,
                      "w5_recovery_disposition_1_reference")
        # Members are never rewritten, so a cited diagnostic must stay present with exactly the cited bytes.
        for cited in item.record["diagnostics"]:
            require_match(_ref(ledger.member(cited["name"])) == cited, "w5_recovery_diagnostic_reference")
    for item in ledger.reviews:
        assert item.record is not None
        _review_diagnostic_rules(ledger, item.record)
    require_match(ledger.decision is not None or ATTEMPT_2_TERMINAL not in members,
                  "w5_recovery_attempt_2_without_decision")
    require_match(first is not None or len(members) == sum(len(chain) for chain in ledger.o0_chains.values()),
                  "w5_recovery_without_disposition_1")
    decision = ledger.decision
    require_match(decision is None or TERMINAL_DISPOSITION not in members, "w5_recovery_one_ending")
    if decision is not None:
        assert decision.record is not None
        latest = ledger.reviews[-1] if ledger.reviews else None
        require_match(latest is not None and decision.record["review"] == _ref(latest),
                      "w5_recovery_decision_latest_review")
        assert latest is not None and latest.record is not None
        require_match(decision.record["head"] == latest.record["head"], "w5_recovery_decision_head")
    for name, rule in ((TERMINAL_DISPOSITION, _terminal_rules), (ATTEMPT_2_REVIEW, _attempt_2_review_rules),
                       (ATTEMPT_2_DISPOSITION, _attempt_2_disposition_rules)):
        if (member := members.get(name)) is not None:
            assert member.record is not None
            rule(ledger, member.record)


def _review_diagnostic_rules(ledger: RecoveryLedger, record: Mapping[str, Any]) -> None:
    """Section 7.4.5 rules that rest only on the cited, never-rewritten diagnostics, so they hold at write and load."""
    members = [ledger.member(ref["name"]) for ref in record["diagnostics"]]
    require_match([_ref(item) for item in members] == record["diagnostics"], "w5_recovery_diagnostic_reference")
    cited = [item.record for item in members if item is not None and item.record is not None]
    if record["head"] is not None:
        require_match(all(item["head"] == record["head"] for item in cited), "w5_recovery_review_head_diagnostic")
    comparison = record["comparison"]
    if comparison is not None and comparison["head"] is False:
        require_match(len(cited) == 2 and cited[0]["head"] != cited[1]["head"], "w5_recovery_review_head_flag")
    if comparison is not None and comparison["head"] is True:
        # Section 5.4: a counted pair is two complete diagnostics on the same H.
        require_match(all(item["status"] == "complete" for item in cited), "w5_recovery_review_incomplete_diagnostic")


def _terminal_rules(ledger: RecoveryLedger, record: Mapping[str, Any]) -> None:
    """O6 against the ledger without it: one ending, the latest review, every present diagnostic (section 7.4.2)."""
    require_match(ledger.decision is None, "w5_recovery_one_ending")
    latest = ledger.reviews[-1] if ledger.reviews else None
    require_match(record["previous"] == _ref(ledger.disposition_1), "w5_recovery_terminal_previous")
    require_match(latest is not None and record["review"] == _ref(latest), "w5_recovery_terminal_latest_review")
    require_match(record["diagnostics"] == [_ref(item) for item in ledger.diagnostics],
                  "w5_recovery_terminal_diagnostics")
    assert latest is not None and latest.record is not None
    require_match(all(record[field] == latest.record[field]
                      for field in ("branch", "cause", "classification", "defect_codes")),
                  "w5_recovery_terminal_review_mismatch")


def _attempt_2_review_rules(ledger: RecoveryLedger, record: Mapping[str, Any]) -> None:
    """O8 against the decision and the attempt 2 terminal (sections 7.4.3 and 7.4.5)."""
    decision, terminal = ledger.decision, ledger.member(ATTEMPT_2_TERMINAL)
    require_match(decision is not None and record["decision"] == _ref(decision)
                  and record["attempt_2_terminal"] == _ref(terminal), "w5_recovery_attempt_2_review_order")
    assert decision is not None and decision.record is not None and terminal is not None and terminal.record is not None
    kept = {"inconclusive_floor": "b", "ranking_complete": "a"}.get(record["reviewed_outcome"])
    require_match(kept is None or decision.record["branch"] == kept, "w5_recovery_attempt_2_review_branch")
    review_terminal_rules(terminal.record, record, decision.record)


def _attempt_2_disposition_rules(ledger: RecoveryLedger, record: Mapping[str, Any]) -> None:
    """O9 against disposition-1, O8 and the decision, with the section 7.4.4 label rules (section 7.4.4)."""
    review, decision = ledger.member(ATTEMPT_2_REVIEW), ledger.decision
    require_match(review is not None and decision is not None and record["review"] == _ref(review)
                  and record["decision"] == _ref(decision) and record["previous"] == _ref(ledger.disposition_1),
                  "w5_recovery_attempt_2_disposition_order")
    assert review is not None and review.record is not None and decision is not None and decision.record is not None
    require_match(record["head"] == decision.record["head"], "w5_recovery_attempt_2_disposition_head")
    require_match(record["reviewed_outcome"] == review.record["reviewed_outcome"]
                  and record["exposure"] == review.record["exposure"], "w5_recovery_attempt_2_disposition_review")
    expected = attempt_2_label(review.record["reviewed_outcome"], review.record["o0_error_after_decision"])
    require_match((record["label"], record["w5_outcome"], record["maintainer_decides"]) == expected,
                  "w5_recovery_attempt_2_disposition_label")


def _view(members: Mapping[str, LedgerMember], identity: tuple[int, int], cohort_sha256: str) -> RecoveryLedger:
    require_match(len(members) <= _MAX_MEMBERS, "w5_recovery_member_census")
    ledger = RecoveryLedger(
        cohort_sha256, identity, dict(members), _o0_chains(members),
        tuple(sorted((m for m in members.values() if m.name.kind == "review"), key=lambda m: m.name.index)),
        tuple(sorted((m for m in members.values() if m.name.kind == "diagnostic"), key=lambda m: m.name.index)),
    )
    _check_chains(ledger)
    return ledger


def _load(fd: int, identity: tuple[int, int], cohort_sha256: str) -> RecoveryLedger:
    names = os.listdir(fd)
    require_match(len(names) <= _MAX_MEMBERS, "w5_recovery_member_census")
    members: dict[str, LedgerMember] = {}
    for name in sorted(names):
        member = classify_member_name(name, cohort_sha256)
        raw = _read(fd, name, MAX_RECORD_BYTES)
        members[name] = LedgerMember(member, raw, sha256_hex(raw), parse_record(name, raw, cohort_sha256))
    require_match(sorted(os.listdir(fd)) == sorted(names), "w5_recovery_member_census_changed")
    return _view(members, identity, cohort_sha256)


def load_recovery_ledger(root: Path, *, identity: tuple[int, int], cohort_sha256: str) -> RecoveryLedger:
    """Load and validate every member of the pinned recovery root."""
    with _locked_root(root, identity, fcntl.LOCK_SH) as fd:
        return _load(fd, identity, cohort_sha256)


def _write_rules(ledger: RecoveryLedger, named: MemberName, record: Mapping[str, Any]) -> None:
    # Section 7.4.1: nothing this spec defines is written after O6 or O9.
    require_match(TERMINAL_DISPOSITION not in ledger.members and ATTEMPT_2_DISPOSITION not in ledger.members,
                  "w5_recovery_closed")
    first = ledger.disposition_1
    if named.kind == "o0":
        assert named.o0_kind is not None
        require_match(first is None, "w5_recovery_o0_after_disposition_1")
        chain = ledger.o0_chains[named.o0_kind]
        require_match(named.index == len(chain), "w5_recovery_supersession_order")
        require_match(not named.index or record["supersedes_sha256"] == chain[-1].sha256,
                      "w5_recovery_supersession_digest")
        return
    require_match(named.kind in ("disposition", "diagnostic", "review", "decision", "terminal_disposition",
                                 "attempt_2_terminal", "attempt_2_review", "attempt_2_disposition"),
                  "w5_recovery_writer_kind")
    if named.name == DISPOSITION_1:
        for kind in O0_KINDS:
            latest = ledger.latest_o0(kind)
            require_match(latest is not None and record["o0_records"][kind] == _ref(latest),
                          "w5_recovery_disposition_1_o0")
        exposure = ledger.latest_o0("exposure")
        assert exposure is not None and exposure.record is not None
        counts = exposure.record["class_counts"]
        require_match(all(counts[name] == 0 for name in EXPOSURE_CLASSES), "w5_recovery_exposure_nonzero")
        return
    require_match(first is not None, "w5_recovery_disposition_1_missing")
    latest_review = ledger.reviews[-1] if ledger.reviews else None
    if named.kind == "diagnostic":
        # Section 7.4.1 (R4c F1): the loader cannot see write order. The cap of four is in the member name.
        require_match(ledger.decision is None, "w5_recovery_diagnostic_after_decision")
        require_match(named.index == len(ledger.diagnostics) + 1, "w5_recovery_diagnostic_order")
        return
    if named.kind == "review":
        require_match(ledger.decision is None, "w5_recovery_review_closed")
        require_match(named.index == len(ledger.reviews) + 1, "w5_recovery_review_order")
        # Section 5.4: the cap is reached at the last review or once the last diagnostic exists.
        require_match(record["cause"] != "cap_reached" or named.index == MAX_REVIEWS
                      or len(ledger.diagnostics) == MAX_DIAGNOSTICS, "w5_recovery_cap_not_reached")
        _review_diagnostic_rules(ledger, record)
        # Section 7.4.5, write time only: a review cannot rest on a pair from an H superseded by a restart.
        newest = ledger.diagnostics[-1].record if ledger.diagnostics else None
        require_match(record["head"] is None or (newest is not None and record["head"] == newest["head"]),
                      "w5_recovery_review_head_latest")
        return
    if named.kind == "decision":
        require_match(latest_review is not None and record["review"] == _ref(latest_review),
                      "w5_recovery_decision_latest_review")
        assert latest_review is not None and latest_review.record is not None
        review = latest_review.record
        require_match(record["branch"] == review["branch"] and record["defect_codes"] == review["defect_codes"]
                      and record["diagnostics"] == review["diagnostics"]
                      and record["expected_measurement_sha256"] == review["expected_measurement_sha256"]
                      and record["floor_conditions"] == review["classification"]["floor"],
                      "w5_recovery_decision_review_mismatch")
        require_match(record["head"] == review["head"], "w5_recovery_decision_head")
        return
    # The attempt 2 terminal needs only the decision, which the loader rules below already require (section 7.4.1).
    rule = {"terminal_disposition": _terminal_rules, "attempt_2_review": _attempt_2_review_rules,
            "attempt_2_terminal": lambda _ledger, _record: None,
            "attempt_2_disposition": _attempt_2_disposition_rules}[named.kind]
    rule(ledger, record)


def _require_private_umask() -> None:
    # Published members are created 0600; a umask clearing either bit would make them unloadable afterwards.
    # Reading the umask means setting it briefly, so the writer is not safe to call from several threads at once.
    mask = os.umask(0o077)
    os.umask(mask)
    require_match(mask & 0o600 == 0, "w5_recovery_umask")


def write_recovery_record(
    root: Path, name: str, record: Mapping[str, Any], *, identity: tuple[int, int], cohort_sha256: str,
) -> str:
    """Validate, check the write-time rules, then exclusively publish one record; return its digest (hex)."""
    raw = encode_record(name, record, cohort_sha256)
    named = classify_member_name(name, cohort_sha256)
    decoded = parse_record(name, raw, cohort_sha256)
    _require_private_umask()
    with _locked_root(root, identity, fcntl.LOCK_EX) as fd:
        ledger = _load(fd, identity, cohort_sha256)
        require_match(name not in ledger.members, "w5_recovery_member_exists")
        _write_rules(ledger, named, decoded)
        # Every loader rule must already hold for the ledger with this member, before anything is written.
        _view({**ledger.members, name: LedgerMember(named, raw, sha256_hex(raw), decoded)}, identity, cohort_sha256)
        publish_pinned_root_member(root, name, raw, expected_identity=identity)
        reloaded = _load(fd, identity, cohort_sha256)
        written = reloaded.member(name)
        require_match(written is not None and written.raw == raw, "w5_recovery_readback")
    return sha256_hex(raw)
