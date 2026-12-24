"""Persist the rank journal and its event chain before teardown, and re-read only the copies after it.

ADR 0244, W5 recovery spec section 3.3 (phase R3a). After the rank guest exits, and before any role root, scratch
space or supervisor tmpfs is removed, the owner-side sequential supervisor copies ``ranking/matched-ranking.json``
and every ``ranking/events`` member (``.lock`` and the contiguous ``NNNNN.json`` chain) from the attempt root into a
fresh, empty evidence root, then writes ``evidence-manifest.json`` last. Every copy is exclusive-create, mode 0600
(directories 0700), owned by the evidence root's owner, and read back against its digest. The journal copy must
match the terminal's ``journal_sha256``. With no journal (W5REC-R3b, prompter ruling (a), spec Appendix F) the
manifest records ``journal_sha256: null`` and still lists every existing event-chain member: ``.lock`` and the
contiguous ``NNNNN.json`` chain from ``00000``, or nothing when no chain exists. Such evidence supports no outcome
but ``incomplete_technical`` or ``inadmissible``. A chain that ``MatchedJournal`` could not have written (a gap, an
unknown or non-regular member, rows without ``.lock``) refuses the copy. A missing terminal is recorded as
``terminal_sha256: null`` and any journal is still copied, because nothing then contradicts it. Since W5REC-R6b
(ruling H1, spec Appendix H) the terminal's bytes are also copied, as the root member ``terminal.json`` listed in
the manifest under ``terminal_sha256``, so the host can witness a copied terminal after a supervisor raise. The rank
guest has no evidence mount and never imports this module.

After teardown the host reads only the copies: the evidence root must be private (0700, owned by the host user) at
its pinned identity, and its exact member census is the manifest, ``terminal.json`` exactly when ``terminal_sha256``
is non-null, and, when any chain member is listed, the directories ``ranking/`` and ``ranking/events/`` and the listed
files, each regular, mode 0600, one link. Every digest is re-checked against
the manifest and the census is re-taken after the reads. The module imports only the shared bounded readers, so it
joins no import cycle with the supervisor, the callers or the qualification runner that import it.
"""

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
from typing import Any, cast

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import require_match

RANK_EVIDENCE_TARGET = "/rank-evidence"
MANIFEST = "evidence-manifest.json"
MANIFEST_SCHEMA = "cloe-w5-rank-evidence-manifest-v1"
JOURNAL = "ranking/matched-ranking.json"
EVENTS = "ranking/events"
LOCK = EVENTS + "/.lock"
TERMINAL = "terminal.json"
JOURNAL_LIMIT = 1024 * 1024
EVENT_LIMIT = 16 * 1024
MAX_EVENTS = 146
_TERMINAL_LIMIT = 16 * 1024
_MANIFEST_LIMIT = 64 * 1024
_CENSUS_LIMIT = 6 + MAX_EVENTS  # manifest, terminal.json, ranking/, journal, ranking/events/, .lock and the events
_TERMINAL_SCHEMAS = frozenset({"cloe-w5-matched-ranking-terminal-v1", "cloe-w5-matched-ranking-terminal-v2"})
_MANIFEST_FIELDS = frozenset({"schema", "plan_sha256", "terminal_sha256", "journal_sha256", "members"})
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_EVENT = re.compile(r"[0-9]{5}\.json\Z")
_NOFOLLOW = os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | _NOFOLLOW


@dataclass(frozen=True, slots=True)
class RankEvidence:
    """One verified evidence manifest: its own digest and the copied members as ``(path, sha256)`` rows."""

    manifest_sha256: str
    plan_sha256: str
    terminal_sha256: str | None
    journal_sha256: str | None
    members: tuple[tuple[str, str], ...]


def _digest(value: object) -> bool:
    return type(value) is str and _DIGEST.fullmatch(str(value)) is not None


def _existing(path: object, code: str) -> Path:
    require_match(isinstance(path, Path) and path.is_absolute() and os.path.lexists(path), code)
    checked = cast(Path, path)
    require_match(checked.resolve() == checked, code)
    return checked


def _identity(path: Path) -> tuple[int, int]:
    info = path.lstat()
    return info.st_dev, info.st_ino


def bind_evidence_root(root: object, *, avoid: tuple[Path, ...]) -> tuple[int, int]:
    """A fresh, empty 0700 directory sharing no backing with ``avoid``; structural, so it holds in any deployment."""
    path = _existing(root, "w5_rank_evidence_root")
    info = path.lstat()
    require_match(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700, "w5_rank_evidence_root")
    require_match(not os.listdir(path), "w5_rank_evidence_root_not_empty")
    identity = info.st_dev, info.st_ino
    ancestors = frozenset(_identity(parent) for parent in path.parents)
    for other in avoid:
        other = _existing(other, "w5_rank_evidence_root_overlap")
        other_identity = _identity(other)
        require_match(identity != other_identity and identity not in {_identity(parent) for parent in other.parents}
                      and other_identity not in ancestors, "w5_rank_evidence_root_overlap")
    return identity


def _require_root(path: Path, identity: tuple[int, int], code: str) -> None:
    """The source root is still the measured directory, so nothing is copied after its teardown."""
    require_match(isinstance(path, Path) and os.path.lexists(path) and not path.is_symlink(), code)
    info = path.lstat()
    require_match(stat.S_ISDIR(info.st_mode) and (info.st_dev, info.st_ino) == identity, code)


def _read_terminal(authority: Path, plan_sha256: str) -> tuple[bytes | None, str | None]:
    name = f"terminal-{plan_sha256}.json"
    if not os.path.lexists(authority / name):
        return None, None
    raw = read_member(authority, name, max_bytes=_TERMINAL_LIMIT)
    terminal = strict_json(raw, maximum_bytes=_TERMINAL_LIMIT)
    report = terminal.get("report") if type(terminal) is dict else None
    require_match(type(terminal) is dict and raw == canonical_bytes(terminal) and terminal.get("schema") in _TERMINAL_SCHEMAS
                  and type(report) is dict and report.get("plan_sha256") == plan_sha256 and "journal_sha256" in report
                  and (report["journal_sha256"] is None or _digest(report["journal_sha256"])), "w5_rank_evidence_terminal")
    return raw, cast(dict[str, Any], report)["journal_sha256"]


def _event_names(attempt: Path) -> list[str]:
    ranking, events = attempt / "ranking", attempt / EVENTS
    require_match(not ranking.is_symlink() and not events.is_symlink() and events.is_dir(), "w5_rank_evidence_events")
    names = sorted(os.listdir(events))
    rows = [name for name in names if name != ".lock"]
    require_match(".lock" in names and all(_EVENT.fullmatch(name) for name in rows)
                  and rows == [f"{index:05d}.json" for index in range(len(rows))] and 1 <= len(rows) <= MAX_EVENTS,
                  "w5_rank_evidence_events")
    return rows


def _chain_names(attempt: Path) -> list[str]:
    """A journal-less partial chain: ``.lock`` and ``00000``.. in order, or nothing when no chain was started."""
    ranking, events = attempt / "ranking", attempt / EVENTS
    if not os.path.lexists(ranking):
        return []
    require_match(not ranking.is_symlink() and ranking.is_dir(), "w5_rank_evidence_events")
    if not os.path.lexists(events):
        return []
    require_match(not events.is_symlink() and events.is_dir(), "w5_rank_evidence_events")
    names = sorted(os.listdir(events))
    rows = [name for name in names if name != ".lock"]
    require_match(all(_EVENT.fullmatch(name) for name in rows) and len(rows) <= MAX_EVENTS
                  and rows == [f"{index:05d}.json" for index in range(len(rows))]
                  and (".lock" in names or not rows), "w5_rank_evidence_events")
    return names


def _read_sources(attempt: Path, *, terminal: bytes | None, expected: str | None) -> dict[str, bytes]:
    """The journal and its whole event chain; without a journal, every existing chain member (ruling (a))."""
    present = os.path.lexists(attempt / JOURNAL)
    if terminal is not None:
        require_match(present is (expected is not None), "w5_rank_evidence_journal_unbound")
    if not present:
        return {f"{EVENTS}/{name}": read_member(attempt, f"{EVENTS}/{name}", max_bytes=EVENT_LIMIT)
                for name in _chain_names(attempt)}
    journal = read_member(attempt, JOURNAL, max_bytes=JOURNAL_LIMIT)
    require_match(terminal is None or sha256(journal).hexdigest() == expected, "w5_rank_evidence_journal_digest")
    rows = _event_names(attempt)
    sources = {JOURNAL: journal, LOCK: read_member(attempt, LOCK, max_bytes=EVENT_LIMIT)}
    for name in rows:
        sources[f"{EVENTS}/{name}"] = read_member(attempt, f"{EVENTS}/{name}", max_bytes=EVENT_LIMIT)
    return sources


def _settle(fd: int, mode: int, owner: tuple[int, int]) -> None:
    """The root-run G supervisor hands each copy to the evidence root's owner; the mode never depends on umask."""
    if os.geteuid() == 0:
        os.fchown(fd, *owner)
    os.fchmod(fd, mode)
    info = os.fstat(fd)
    require_match(stat.S_IMODE(info.st_mode) == mode and info.st_uid == owner[0], "w5_rank_evidence_copy_owner")


def _directory(parent: int, name: str, owner: tuple[int, int]) -> int:
    os.mkdir(name, 0o700, dir_fd=parent)
    child = os.open(name, _DIRECTORY, dir_fd=parent)
    _settle(child, 0o700, owner)
    return child


def _copy(parent: int, name: str, raw: bytes, owner: tuple[int, int]) -> str:
    """Exclusive-create, write, sync, then read back by name against the digest."""
    descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600, dir_fd=parent)
    try:
        _settle(descriptor, 0o600, owner)
        view = memoryview(raw)
        while view:
            view = view[os.write(descriptor, view):]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    descriptor = os.open(name, os.O_RDONLY | _NOFOLLOW, dir_fd=parent)
    try:
        chunks, total = [], 0
        while chunk := os.read(descriptor, min(65536, len(raw) + 1 - total)):
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(descriptor)
    digest = sha256(raw).hexdigest()
    require_match(total == len(raw) and sha256(b"".join(chunks)).hexdigest() == digest, "w5_rank_evidence_readback")
    return digest


def copy_rank_evidence(
    *, evidence_root: Path, evidence_identity: tuple[int, int], attempt: Path, attempt_identity: tuple[int, int],
    authority: Path, authority_identity: tuple[int, int], plan_sha256: str,
) -> RankEvidence:
    """Copy after the rank guest exits and before teardown; refuse a removed or replaced source or a used root."""
    require_match(_digest(plan_sha256), "w5_rank_evidence_plan")
    _require_root(attempt, attempt_identity, "w5_rank_evidence_attempt")
    _require_root(authority, authority_identity, "w5_rank_evidence_authority")
    terminal, expected = _read_terminal(authority, plan_sha256)
    sources = _read_sources(attempt, terminal=terminal, expected=expected)
    _require_root(attempt, attempt_identity, "w5_rank_evidence_attempt")
    _require_root(authority, authority_identity, "w5_rank_evidence_authority")
    _require_root(evidence_root, evidence_identity, "w5_rank_evidence_root")
    root = os.open(evidence_root, _DIRECTORY)
    opened: list[int] = [root]
    try:
        info = os.fstat(root)
        require_match((info.st_dev, info.st_ino) == evidence_identity and not os.listdir(root),
                      "w5_rank_evidence_root_not_empty")
        owner = info.st_uid, info.st_gid
        rows: list[tuple[str, str]] = []
        if sources:
            ranking = _directory(root, "ranking", owner)
            opened.append(ranking)
            events = _directory(ranking, "events", owner)
            opened.append(events)
            for path, raw in sorted(sources.items()):
                parent, name = (events, path.removeprefix(EVENTS + "/")) if path.startswith(EVENTS + "/") \
                    else (ranking, path.removeprefix("ranking/"))
                rows.append((path, _copy(parent, name, raw, owner)))
        journal = sha256(sources[JOURNAL]).hexdigest() if JOURNAL in sources else None
        if terminal is not None:
            # Ruling H1: the terminal's bytes, under the digest the manifest already records; sorts after ``ranking/``.
            rows.append((TERMINAL, _copy(root, TERMINAL, terminal, owner)))
        manifest = canonical_bytes({
            "schema": MANIFEST_SCHEMA, "plan_sha256": plan_sha256,
            "terminal_sha256": None if terminal is None else sha256(terminal).hexdigest(), "journal_sha256": journal,
            "members": [{"path": path, "sha256": digest} for path, digest in rows],
        })
        _copy(root, MANIFEST, manifest, owner)
    finally:
        for descriptor in reversed(opened):
            os.close(descriptor)
    return parse_manifest(manifest)


def parse_manifest(raw: bytes) -> RankEvidence:
    """The canonical manifest; with a journal, exactly the journal, the lock and a contiguous event chain of at least
    one event; without one, no chain member or the lock and a contiguous chain of zero or more events (ruling (a)).
    The last row is ``terminal.json`` exactly when ``terminal_sha256`` is non-null, under that digest (ruling H1)."""
    manifest = strict_json(raw, maximum_bytes=_MANIFEST_LIMIT)
    require_match(type(manifest) is dict and set(manifest) == _MANIFEST_FIELDS and raw == canonical_bytes(manifest)
                  and manifest["schema"] == MANIFEST_SCHEMA and _digest(manifest["plan_sha256"])
                  and all(manifest[name] is None or _digest(manifest[name]) for name in ("terminal_sha256", "journal_sha256"))
                  and type(manifest["members"]) is list, "w5_rank_evidence_manifest")
    rows = []
    for item in manifest["members"]:
        require_match(type(item) is dict and set(item) == {"path", "sha256"} and type(item["path"]) is str
                      and _digest(item["sha256"]), "w5_rank_evidence_manifest")
        rows.append((item["path"], item["sha256"]))
    copied = manifest["terminal_sha256"] is not None
    require_match(bool(rows) and rows[-1] == (TERMINAL, manifest["terminal_sha256"]) if copied
                  else all(path != TERMINAL for path, _digest_value in rows), "w5_rank_evidence_manifest")
    chain = rows[:-1] if copied else rows
    paths = [path for path, _digest_value in chain]
    events = [path for path in paths if path.startswith(EVENTS + "/") and path != LOCK]
    if manifest["journal_sha256"] is None:
        require_match(not chain or (paths == sorted(set(paths)) and set(paths) == {LOCK, *events}
                                   and events == [f"{EVENTS}/{index:05d}.json" for index in range(len(events))]
                                   and len(events) <= MAX_EVENTS), "w5_rank_evidence_manifest")
    else:
        require_match(paths == sorted(set(paths)) and set(paths) == {JOURNAL, LOCK, *events}
                      and events == [f"{EVENTS}/{index:05d}.json" for index in range(len(events))]
                      and 1 <= len(events) <= MAX_EVENTS and dict(chain)[JOURNAL] == manifest["journal_sha256"],
                      "w5_rank_evidence_manifest")
    return RankEvidence(sha256(raw).hexdigest(), manifest["plan_sha256"], manifest["terminal_sha256"],
                        manifest["journal_sha256"], tuple(rows))


def _census(root: Path) -> dict[str, tuple[str, int, int, int, int, int]]:
    """Every member by path relative to the root, without following links; only 0700 directories and 0600 files."""
    rows: dict[str, tuple[str, int, int, int, int, int]] = {}
    pending = [""]
    while pending:
        relative = pending.pop()
        with os.scandir(root / relative if relative else root) as entries:
            for entry in entries:
                path = f"{relative}/{entry.name}" if relative else entry.name
                info = entry.stat(follow_symlinks=False)
                require_match(len(rows) < _CENSUS_LIMIT, "w5_rank_evidence_census")
                if stat.S_ISDIR(info.st_mode):
                    require_match(stat.S_IMODE(info.st_mode) == 0o700 and info.st_uid == os.geteuid(),
                                  "w5_rank_evidence_member_mode")
                    kind = "directory"
                    pending.append(path)
                else:
                    require_match(stat.S_ISREG(info.st_mode), "w5_rank_evidence_member_type")
                    require_match(stat.S_IMODE(info.st_mode) == 0o600 and info.st_uid == os.geteuid()
                                  and info.st_nlink == 1, "w5_rank_evidence_member_mode")
                    kind = "file"
                rows[path] = (kind, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return rows


def read_rank_evidence(root: object, *, expected_identity: tuple[int, int]) -> RankEvidence | None:
    """Re-read the persisted copies after teardown; ``None`` only for a still-empty evidence root."""
    path = _existing(root, "w5_rank_evidence_root")
    info = path.lstat()
    require_match(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700 and info.st_uid == os.geteuid()
                  and (info.st_dev, info.st_ino) == expected_identity, "w5_rank_evidence_root_owner")
    before = _census(path)
    if not before:
        return None
    require_match(before.get(MANIFEST, ("",))[0] == "file", "w5_rank_evidence_census")
    evidence = parse_manifest(read_member(path, MANIFEST, max_bytes=_MANIFEST_LIMIT))
    expected = {MANIFEST: "file"} | {member: "file" for member, _ in evidence.members}
    if any(member != TERMINAL for member, _ in evidence.members):
        expected |= {"ranking": "directory", EVENTS: "directory"}
    require_match({member: row[0] for member, row in before.items()} == expected, "w5_rank_evidence_census")
    for member, digest in evidence.members:
        limit = {JOURNAL: JOURNAL_LIMIT, TERMINAL: _TERMINAL_LIMIT}.get(member, EVENT_LIMIT)
        read_member(path, member, max_bytes=limit, expected_sha256="sha256:" + digest)
    require_match(_census(path) == before and _identity(path) == expected_identity, "w5_rank_evidence_changed")
    return evidence


def require_persisted_journal(root: object, *, expected_identity: tuple[int, int], plan_sha256: object) -> RankEvidence:
    """A completed rank's persisted copies: a terminal, a journal and the approved plan."""
    evidence = read_rank_evidence(root, expected_identity=expected_identity)
    require_match(evidence is not None and evidence.journal_sha256 is not None and evidence.terminal_sha256 is not None
                  and evidence.plan_sha256 == plan_sha256, "w5_rank_evidence_journal_required")
    return cast(RankEvidence, evidence)


def describe_rank_evidence(root: object, *, expected_identity: tuple[int, int]) -> str:
    """A bounded note for a failed run: the verified manifest digest, ``empty``, or the refusal type."""
    try:
        evidence = read_rank_evidence(root, expected_identity=expected_identity)
    except (ValueError, OSError) as failure:
        return "w5_rank_evidence_unverified:" + type(failure).__name__
    return "w5_rank_evidence:" + ("empty" if evidence is None else evidence.manifest_sha256)
