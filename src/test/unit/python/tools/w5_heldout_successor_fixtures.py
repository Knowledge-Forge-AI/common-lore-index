"""Generated successor worlds for the W5 recovery R6 tests (spec section 7.6, Appendix H); fabricated values, no Docker.

The unchanged operational support world supplies the authorization members, reservation ledger, outbox, engine,
provisioner and maintainer. Here its reservation ledger also receives attempt 1's generated ``primary-<P>.json``,
and a separate recovery ledger receives the O0 records, disposition-1, two diagnostics on the world's H and the
review and decision for branch (a) or (b). Every record goes through the validating writers. The diagnostics bind
this module's reviewed diagnostic envelope, whose ``input_commitment`` pin is the world's commitment.

Test support stays byte-identical (recovery spec section 8.2), so the run harness lives here: it fakes the owner's
guest study and endpoint observation as ``World.run`` does, and persists the closed rank through the real copy.
"""

from collections.abc import Callable
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import Any
from unittest.mock import patch

from common_lore_index_test_support.w5_heldout_operational_world import World
from retrieval_supplement_primitives import canonical_bytes
from src.test.unit.python.tools.w5_rank_evidence_fixtures import TERMINAL_V1, private, rank_world
from w5_generated_recovery_ledger import build_generated_ledgers, extend_generated_ledger, generated_diagnostic
import w5_heldout_native_owner as owner
from w5_heldout_successor_caller import ENVELOPE_SCHEMA, SuccessorInputs, run_operational_successor
from w5_preflight_diagnostic_state import diagnostic_preconditions, record_diagnostic
from w5_recovery_ledger import load_recovery_ledger
from w5_recovery_records import decision_name

HEAD = {"commit": "1" * 40, "tree": "2" * 40}
Persist = Callable[[World, str, Path], Any]


def envelope_bytes(world: World, **changes: Any) -> bytes:
    """The reviewed diagnostic envelope, reduced to the fields the successor reads (ruling F5)."""
    return canonical_bytes({"schema": ENVELOPE_SCHEMA, "cohort_sha256": world.cohort.removeprefix("sha256:"),
                            "pins": {"input_commitment": world.cohort}} | changes)


def persist_rank(*, terminal: str | None = TERMINAL_V1, journal: bool = True, raise_after: bool = False) -> Persist:
    """The closed rank's copies, as the sequential supervisor persists them before teardown."""
    def persist(world: World, approved: str, evidence: Path):
        copied = rank_world(world.root / "rank-scratch", plan=approved, journal=journal, terminal=terminal,
                            evidence=evidence).persist()
        if raise_after:
            raise ValueError("matched_input:w5_generated_guest_failure")
        return copied
    return persist


class SuccessorWorld:
    """One world whose recovery ledger ends in the decision for ``branch``; ``diagnostics`` < 2 stops before it."""

    def __init__(self, base: Path, *, branch: str = "a", decision: bool = True, disposition_1: bool = True,
                 envelope_changes: dict[str, Any] | None = None, head: dict[str, str] | None = None) -> None:
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.world = World(base.resolve() / "w").authorize()
        world = self.world
        self.recovery = world.private("recovery")
        self.envelope = envelope_bytes(world, **(envelope_changes or {}))
        built = build_generated_ledgers(world.ledger, self.recovery, cohort_sha256=world.cohort,
                                        disposition_1=disposition_1)
        self.identity = built.recovery_identity
        self.roots: dict[str, Any] = {
            "reservation_root": world.ledger, "reservation_identity": built.reservation_identity,
            "recovery_root": self.recovery, "recovery_identity": self.identity, "cohort_sha256": world.cohort,
        }
        envelope_sha256 = sha256(self.envelope).hexdigest()
        for _ in range(2 if disposition_1 else 0):
            index = diagnostic_preconditions(**self.roots)
            record = generated_diagnostic(world.cohort, index, head=head or HEAD)
            record_diagnostic(record | {"envelope_sha256": envelope_sha256}, **self.roots)
        self.decision_sha256 = "0" * 64
        if decision and disposition_1:
            written = extend_generated_ledger(self.recovery, identity=self.identity, cohort_sha256=world.cohort,
                                              branch=branch)
            self.decision_sha256 = written[decision_name(world.cohort)]
        self.evidence = private(world.root / "rank-evidence")
        self.expected: list[str] = []

    @property
    def options(self) -> dict[str, Any]:
        return {"identity": self.identity, "cohort_sha256": self.world.cohort}

    def successor(self, **changes: Any) -> SuccessorInputs:
        return replace(SuccessorInputs(self.recovery, self.identity, self.decision_sha256, self.envelope,
                                       self.world.cohort), **changes)

    def ledger(self):
        return load_recovery_ledger(self.recovery, **self.options)

    def bind_provisioner(self, expected: str):
        self.expected.append(expected)
        return self.world.provisioner()

    def run(self, persist: Persist | None = None, *, grade: bool = True, successor: SuccessorInputs | None = None,
            inputs=None, source: tuple[str, str] | None = None, returned: bytes = b"rank-terminal"):
        """Drive ``run_operational_successor`` with the faked guest study; grade approval names the copied terminal.

        Without ``grade`` the study returns a non-grade result (the tests stand in the witness), as a floor would."""
        world, clock = self.world, iter(range(10_000))
        persist = persist or persist_rank()

        def run_guests(**kwargs):
            with kwargs["owned_runtime"] as lease:
                assert lease.rank_approval_sha256 == world.ranked[-1].identity()
                copied = persist(world, lease.rank_approval_sha256, kwargs["evidence_root"])
            world.events.append("dispatch-bound-guests")
            if not grade:
                return returned
            terminal = "2" * 64 if copied is None or copied.terminal_sha256 is None else copied.terminal_sha256
            world.grade_disclosure = replace(world.grade_disclosure, terminal_sha256=terminal)
            return b"terminal:" + world.grade_approvals[-1]("1" * 64, terminal, "3" * 64).encode("ascii")

        def observe(current, *, inspect, port, postgres_uid):
            world.events.append("observe-endpoint")
            return world.live_endpoint

        with patch.object(owner, "run_docker_native_study", run_guests), \
                patch.object(owner, "observe_endpoint", observe):
            return run_operational_successor(
                inputs or world.inputs(), successor or self.successor(), source=source or world.source,
                bind_provisioner=self.bind_provisioner, engine=world.engine(), docker=Path("/fixture/docker"),
                socket=Path("/fixture/socket"), wait_timeout=1, controller_timeout=1, reply_timeout=5,
                evidence_root=self.evidence, now=lambda: float(next(clock)), pause=world.maintainer_pause,
            )
