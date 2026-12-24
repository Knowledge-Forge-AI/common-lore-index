"""Generated rank-evidence fixtures for the W5 recovery R3a tests; fabricated values only, no Docker.

A guest-side attempt root with a journal and its event chain, a rank authority with a terminal, an empty private
evidence root, and the v5 provisioning record of the unchanged operational support world. Test support stays
byte-identical (recovery spec section 8.2), so the v5 record is derived here from the world's v4 record.
"""

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
from typing import Any

from retrieval_supplement_primitives import canonical_bytes
from w5_heldout_operational_provisioning import PROVISIONING_SCHEMA
from w5_rank_evidence_custody import RankEvidence, copy_rank_evidence

PLAN = "a" * 64
TERMINAL_V1 = "cloe-w5-matched-ranking-terminal-v1"
TERMINAL_V2 = "cloe-w5-matched-ranking-terminal-v2"


def identity(path: Path) -> tuple[int, int]:
    info = path.lstat()
    return info.st_dev, info.st_ino


def private(path: Path) -> Path:
    path.mkdir(mode=0o700)
    return path


def write_private(path: Path, raw: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(descriptor, raw)
    finally:
        os.close(descriptor)


def write_event_chain(ranking: Path, events: int = 2) -> str | None:
    """``events/.lock`` and a contiguous ``NNNNN.json`` chain under ``ranking``, as ``MatchedJournal`` lays them out."""
    chain = private(ranking / "events")
    write_private(chain / ".lock", b"")
    previous = None
    for index in range(events):
        raw = canonical_bytes({"index": index, "kind": "prepared" if index == 0 else "closed",
                               "payload": {"fixture": index}, "previous": previous})
        write_private(chain / f"{index:05d}.json", raw)
        previous = "sha256:" + sha256(raw).hexdigest()
    return previous


def write_journal(attempt: Path, events: int = 2) -> str:
    """``ranking/matched-ranking.json`` and its event chain; returns the journal digest."""
    previous = write_event_chain(private(attempt / "ranking"), events)
    journal = canonical_bytes({"schema": "cloe-w5-matched-ranking-v1", "event_seal": previous, "slots": [],
                               "preflight": "below_floor", "postflight": "verified"})
    write_private(attempt / "ranking/matched-ranking.json", journal)
    return sha256(journal).hexdigest()


def terminal_bytes(plan: str, journal_sha256: str | None, *, schema: str = TERMINAL_V2) -> bytes:
    complete = schema == TERMINAL_V1
    report = {"plan_sha256": plan, "elapsed_ns": 1, "status": "ranking_complete" if complete else "technical_failure",
              "cleanup": "proven", "planned_slots": 72, "ranked_slots": 64 if complete else 0,
              "refused_slots": 8 if complete else 0, "journal_sha256": journal_sha256,
              "journal_owner": None if journal_sha256 is None else [1000, 7]}
    record: dict[str, Any] = {"schema": schema, "mode": "held_out", "stage": "cleanup", "report": report}
    if not complete:
        record |= {"preflight": "ready", "postflight": "technical_failure", "detailed_preflight": "ready",
                   "floor_conditions": [], "technical_conditions": [], "measurement_sha256": None}
    return canonical_bytes(record)


@dataclass(frozen=True)
class RankWorld:
    attempt: Path
    authority: Path
    evidence: Path
    plan: str
    journal_sha256: str | None

    def persist(self, evidence: Path | None = None) -> RankEvidence:
        root = self.evidence if evidence is None else evidence
        return copy_rank_evidence(
            evidence_root=root, evidence_identity=identity(root), attempt=self.attempt,
            attempt_identity=identity(self.attempt), authority=self.authority,
            authority_identity=identity(self.authority), plan_sha256=self.plan,
        )


def rank_world(root: Path, *, plan: str = PLAN, events: int = 2, journal: bool = True,
               terminal: str | None = TERMINAL_V2, evidence: Path | None = None) -> RankWorld:
    """One closed rank under ``root``: ``terminal`` is a schema, or ``None`` for a guest that wrote none."""
    root = root.resolve()
    root.mkdir(mode=0o700, exist_ok=True)
    attempt, authority = private(root / "attempt"), private(root / "rank-authority")
    digest = write_journal(attempt, events) if journal else None
    if terminal is not None:
        write_private(authority / f"terminal-{plan}.json", terminal_bytes(plan, digest, schema=terminal))
    return RankWorld(attempt, authority, private(root / "rank-evidence") if evidence is None else evidence, plan,
                     digest)


def provisioning_v5(world: Any, **changes: Any) -> dict[str, Any]:
    """The support world's record as v5, with a fresh private ``evidence_root`` beside its other roots."""
    evidence = world.root / "rank-evidence"
    if not evidence.exists():
        private(evidence)
    return world.provisioning(**({"schema": PROVISIONING_SCHEMA, "evidence_root": str(evidence)} | changes))
