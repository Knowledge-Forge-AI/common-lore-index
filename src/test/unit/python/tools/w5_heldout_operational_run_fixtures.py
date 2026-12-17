"""The operational held-out end-to-end run harness; fabricated inputs and generated cohorts only, no Docker.

Moved out of ``w5_heldout_operational_end_to_end.unit.test.py`` unchanged by W5REC-R4a, so that the test module and
this harness each stay within the clean profiles' 400-line bound. ``Run`` is that module's fabricated run: the real
entrypoint, loaders, provisioner, stager and maintainer computations, with the checkout identity, engine, owner
measurement, catalog publisher, database primitives, endpoint observation and guest study faked.

``GeneratedRun`` (W5REC-R4a, spec sections 3.4 and 9 item 5) carries a generated cohort's commitment into that world,
measures the role roots' real identities, and runs the real launch on the lease's approved plan; it copies the
evidence and witnesses the terminal with the real R3a and R3b modules and returns the witness record, or, with
``raise_after_copy``, drops the terminal before the copy and raises (Appendix F, reading R8).
"""

from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from functools import partial
from hashlib import sha256
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World, published_files
from common_lore_index_test_support.w5_heldout_role_program_origins import (
    build_role_program_origins, patched_model_profile,
)
from common_lore_index_test_support.w5_rank_evidence import write_rank_evidence
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_inputs import InputCommitment
from w5_docker_native_study import _verify_held_out_rank
from w5_generated_role_config import CREDENTIAL_MEMBER, RoleConfiguration
from w5_heldout_publication_inputs import publication_inputs_sha256, read_publication_program
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_heldout_study_scope import ScopeClosure
from w5_postgres_grade_transition import StudyDatabase
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template
import run_w5_heldout_primary as entry
import w5_heldout_grade_plan as grade_plan
import w5_heldout_native_owner as owner
import w5_heldout_operational_caller as caller
import w5_heldout_operational_provisioner as provisioner
import w5_heldout_rank_plan as rank_plan
from src.test.unit.python.tools.w5_rank_evidence_fixtures import identity, provisioning_v5, write_event_chain
from src.test.unit.python.tools.w5_rank_floor_fixtures import GeneratedRank, witness_rank
from w5_rank_evidence_custody import copy_rank_evidence

BOOTSTRAP = (TOOLS / "w5_role_source_bootstrap.py").read_bytes()
PROGRAM = read_publication_program(TOOLS.parent)
OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))
PAIR = "9" * 64
DATABASE_WITNESS = "a" * 64


def _shape(role: str, source: str) -> str:
    template = role_command_template(role=role, bootstrap=BOOTSTRAP, bootstrap_sha256=sha256(BOOTSTRAP).hexdigest(),
                                     source_sha256=source, policy_sha256="0" * 64, mode="held_out",
                                     credential=CREDENTIAL_MEMBER)
    return reviewed_command_shape_sha256(template, role)


def json_digest(value) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


class _Admin:
    autocommit = True

    def __init__(self, route, retirement):
        self.route = route
        self.retirement = retirement

    def execute(self, query, params=None):
        if "pg_stat_activity" in query:
            # The fresh ranking-retirement read: its login (cloe_w5_rank) is disabled and has no session.
            assert params == ("cloe_w5_rank",) * 3
            answer = self.retirement()
            return SimpleNamespace(fetchone=lambda: answer)
        return SimpleNamespace(fetchone=lambda: (self.route.database, self.route.supervisor, self.route.supervisor,
                                                 self.route.server_version_number, True))


class Run:
    """One fabricated operational run: authorization directory, origins, and the maintainer's separate view.

    ``commitment`` replaces the world's fabricated cohort commitment (and the pins derived from it) before the
    authorization directory is written, so a generated cohort's real rank can run under the issued plan.
    """

    def __init__(self, tmp_path: Path, commitment: InputCommitment | None = None):
        origins_root = tmp_path / "origins"
        origins_root.mkdir(mode=0o700)
        capsules, model = origins_root / "capsules", origins_root / "model"
        capsules.mkdir(mode=0o700)
        model.mkdir(mode=0o700)
        probe = World(tmp_path / "probe")
        self.origins = build_role_program_origins(
            capsules, model, attempt_id=probe.plan.phase,
            oci_archive=probe.pins["oci_archive"].removeprefix("sha256:"), work_root=origins_root / "work",
        )
        pins = dict(self.origins.pins)
        assert pins["rank_command_shape"] == _shape("rank", pins["rank_source"])
        pins["grade_command_shape"] = _shape("grade", pins["grade_source"])
        self.world = w = World(tmp_path / "w", envelope_pins=pins, worker_closure=self.origins.worker_source_closure,
                               plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()})
        if commitment is not None:
            w.commitment, w.cohort = commitment, digest_json(asdict(commitment))
            w.pins["input_commitment"] = w.cohort
            w.pins["publication_inputs"] = publication_inputs_sha256(commitment, PROGRAM)
        w.provisioning_record = provisioning_v5(w, artifacts=self.origins.artifacts_record(capsules, model),
                                                release=self.origins.release_record(w.archive_path))
        w.authorize()
        rank_members, grade_members = (("body.cloe.toml", "e" * 64),), (("body.cloe.toml", "7" * 64),)
        self.roles = {
            "rank": RoleConfiguration(PostgresAuthority(json_digest(rank_members), "cloe_w5_rank"), "e" * 64, "9" * 64),
            "grade": RoleConfiguration(PostgresAuthority(json_digest(grade_members), "cloe_w5_grade"), "7" * 64,
                                       "6" * 64),
        }
        self.events: list[str] = []
        self.study: dict[str, Any] = {}
        self.archive_checks: list[tuple] = []
        self.retirement = lambda: (True, True)
        self.measure: Any = lambda *_a: OWNERS

    # Maintainer -------------------------------------------------------------------------------------------------
    def maintainer_pause(self, _seconds) -> None:
        w = self.world
        outbox, authorization = w.outbox, w.authorization
        decision = w.digests["activation_decision"]
        if (outbox / caller.RANK_OBSERVATION).exists() and not (authorization / caller.RANK_PINS).exists():
            approval = rank_plan.compute_rank_approval(
                w.envelope, (outbox / caller.RANK_OBSERVATION).read_bytes(), envelope_sha256=digest_bytes(w.envelope),
                decision_sha256=decision, rank_bootstrap=BOOTSTRAP, publication_program=PROGRAM,
            )
            for name, raw in (("retirement-scope.json", approval.retirement_scope),
                              ("retirement-runtime.json", approval.retirement_runtime),
                              (caller.RANK_PINS, approval.rank_pins)):
                (authorization / name).write_bytes(raw)
            self.events.append("maintainer-rank")
        elif (outbox / caller.GRADE_OBSERVATION).exists() and not (authorization / caller.GRADE_APPROVAL).exists():
            grade = grade_plan.compute_grade_approval(
                w.envelope, (outbox / caller.RANK_OBSERVATION).read_bytes(),
                (outbox / caller.GRADE_OBSERVATION).read_bytes(), envelope_sha256=digest_bytes(w.envelope),
                decision_sha256=decision, role_bootstrap=BOOTSTRAP, publication_program=PROGRAM,
            )
            (authorization / caller.GRADE_APPROVAL).write_bytes(grade.reply)
            self.study["maintainer_grade"] = grade.grade_plan_sha256
            self.events.append("maintainer-grade")

    # Fakes ------------------------------------------------------------------------------------------------------
    def publish(self, *, mounts, **_kwargs):
        for name in ("sqlite-local", "sqlite-attempts", "postgres-attempts"):
            (mounts["rank"]["/publications"] / name).mkdir(mode=0o700)
        self.events.append("catalog-published")
        return provisioner.OperationalCatalog(self.world.commitment, self.roles, published_files())

    def supervise(self, *, database, inspect, route, port, postgres_uid):
        @contextmanager
        def admin():
            yield _Admin(route, self.retirement)

        return admin, lambda: True

    def run_guests(self, **kwargs):
        prepared = kwargs["prepared_primary"]
        assert prepared.claim_launch()
        with kwargs["owned_runtime"] as lease:
            _verify_held_out_rank(prepared, lease, kwargs["model_pins"], kwargs["reviewed_grade_source"],
                                  kwargs["worker_source_closure"])
            grade_roots = lease.role_roots["grade"]
            self.study["grade_roots"] = grade_roots
            assert not any(grade_roots["/controls"].iterdir()) and not any(grade_roots["/source"].iterdir())
            rank_roots = lease.role_roots["rank"]
            rank_exit, _custody = write_rank_evidence(rank_roots["/rank-authority"], rank_roots["/attempt"],
                                                      lease.rank_plan, pair=PAIR)
            self.events.append("rank-closed")
            # The supervisor's copy: the journal and its event chain, before any teardown.
            write_event_chain(rank_roots["/attempt"] / "ranking")
            evidence = kwargs["evidence_root"]
            self.study["evidence"] = copy_rank_evidence(
                evidence_root=evidence, evidence_identity=identity(evidence), attempt=rank_roots["/attempt"],
                attempt_identity=identity(rank_roots["/attempt"]), authority=rank_roots["/rank-authority"],
                authority_identity=identity(rank_roots["/rank-authority"]), plan_sha256=lease.rank_approval_sha256)
            self.study["rank_plan"] = lease.rank_approval_sha256
            self.events.append("rank-evidence-persisted")
            approved = kwargs["await_grade_authorization"](rank_exit, rank_exit.ranking_terminal_sha256,
                                                           DATABASE_WITNESS)
            template = kwargs["load_grade_template"]()
            assert prepared.runtime.pins["grade_command_shape"] == reviewed_command_shape_sha256(template, "grade")
            self.study.update(approved=approved, plan=kwargs["load_grade_plan"](),
                              grade_controls=sorted(grade_roots["/controls"].iterdir(),
                                                    key=lambda path: path.stat().st_mtime_ns),
                              grade_source=sorted(path.name for path in grade_roots["/source"].rglob("*")))
            self.events.append("grade-released")
        return b"fixture study complete"

    def argv(self) -> list[str]:
        w = self.world
        argv = ["--authorization-dir", str(w.authorization), "--ledger", str(w.ledger),
                "--observation-outbox", str(w.outbox), "--cohort-sha256", w.cohort,
                "--docker", "/fixture/docker", "--docker-socket", "/fixture/socket", "--wait-timeout", "1",
                "--controller-timeout", "1", "--reply-timeout", "5"]
        for key, value in w.digests.items():
            argv += ["--" + key.replace("_", "-") + "-sha256", value]
        return argv

    def main(self) -> int:
        w = self.world
        clock = iter(range(100_000))
        real_provisioner = entry.bind_operational_provisioner
        real_run = entry.run_operational_primary

        def observe(current, *, inspect, port, postgres_uid):
            assert inspect(current.identifier)["State"]["Running"] is True
            return w.live_endpoint

        def close_scope(*_args, **_kwargs):
            def closer(current):
                self.events.append("scope-closed")
                return ScopeClosure(True, True, True, True)
            return closer

        with ExitStack() as stack:
            enter = stack.enter_context
            enter(patched_model_profile(self.origins.document))
            enter(patch.object(entry, "checkout_source", lambda _root: w.source))
            enter(patch.object(entry, "rank_source_inputs", lambda _provisioning: self.origins.rank_source()))
            enter(patch.object(provisioner, "verify_runtime_archive",
                               lambda *args: self.archive_checks.append(args)))
            enter(patch.object(entry, "bind_role_engine", lambda *_a, **_k: w.engine()))
            enter(patch.object(entry, "bind_operational_owner_measurement", lambda **_k: self.measure))
            enter(patch.object(entry, "bind_operational_catalog_publisher", lambda **_k: self.publish))
            enter(patch.object(entry, "bind_operational_provisioner",
                               partial(real_provisioner, supervise=self.supervise)))
            enter(patch.object(entry, "run_operational_primary",
                               partial(real_run, now=lambda: float(next(clock)), pause=self.maintainer_pause)))
            enter(patch.object(provisioner, "await_admin_ready", lambda *_a, **_k: None))
            enter(patch.object(provisioner, "StudyScopeCloser", close_scope))
            enter(patch.object(provisioner, "prepare_generated_postgres",
                               lambda *_a, **_k: StudyDatabase("w5_synthetic", "postgres", 160016)))
            enter(patch.object(provisioner, "retire_generated_publisher", lambda *_a, **_k: None))
            enter(patch.object(provisioner, "admit_generated_rank",
                               lambda *_a, **_k: self.events.append("rank-admitted")))
            enter(patch.object(owner, "observe_endpoint", observe))
            enter(patch.object(owner, "run_docker_native_study", self.run_guests))
            return entry.main(self.argv())


def assert_no_grade_program(run: "Run") -> None:
    w = run.world
    assert len(w.spent()) == 1 and "grade-released" not in run.events and "scope-closed" in run.events
    roots = run.study["grade_roots"]
    assert not any(roots["/controls"].iterdir()) and not any(roots["/source"].iterdir())
    assert not any(roots["/assessment"].iterdir()) and "approved" not in run.study
    assert w.events == ["database-created", "database-started", "database-stopped", "database-removed"]


def _measured(_runtime, mounts) -> ObservedGuestOwnership:
    """The roots' real identities, as the guest ownership probe reports them, so the real launch's custody holds."""
    rank, grade = mounts["rank"], mounts["grade"]
    return ObservedGuestOwnership(*(identity(path) for path in (
        rank["/attempt"], rank["/evaluator"], rank["/rank-authority"], grade["/grade-authority"],
        rank["/postgres-config"], grade["/postgres-config"], grade["/grader"], grade["/assessment"])))


class GeneratedRun(Run):
    """The study runs the real launch on the lease's approved plan over a generated cohort, copies the evidence and
    witnesses the terminal with the real R3a/R3b modules; ``raise_after_copy`` drops the terminal first and raises."""

    def __init__(self, tmp_path: Path, *, raise_after_copy: bool = False, **rank):
        configuration = json_digest((("body.cloe.toml", "e" * 64),))
        self.generated = GeneratedRank(tmp_path / "generated", configuration_sha256=configuration, **rank)
        super().__init__(tmp_path, commitment=self.generated.pair.inputs.commitment)
        assert self.roles["rank"].authority.configuration_sha256 == configuration
        self.measure, self.raise_after_copy = _measured, raise_after_copy

    def run_guests(self, **kwargs):
        prepared = kwargs["prepared_primary"]
        assert prepared.claim_launch()
        with kwargs["owned_runtime"] as lease:
            _verify_held_out_rank(prepared, lease, kwargs["model_pins"], kwargs["reviewed_grade_source"],
                                  kwargs["worker_source_closure"])
            rank_roots, grade_roots = lease.role_roots["rank"], lease.role_roots["grade"]
            self.study["grade_roots"] = grade_roots
            plan, authority = lease.rank_plan, rank_roots["/rank-authority"]
            self.generated.publish_evaluator(rank_roots["/evaluator"])
            self.generated.run(plan, attempt=rank_roots["/attempt"], evaluator=rank_roots["/evaluator"],
                               authority=authority)
            self.events.append("rank-closed")
            if self.raise_after_copy:
                (authority / f"terminal-{lease.rank_approval_sha256}.json").unlink()
            evidence = kwargs["evidence_root"]
            self.study["evidence"] = copied = copy_rank_evidence(
                evidence_root=evidence, evidence_identity=identity(evidence), attempt=rank_roots["/attempt"],
                attempt_identity=identity(rank_roots["/attempt"]), authority=authority,
                authority_identity=identity(authority), plan_sha256=lease.rank_approval_sha256)
            self.study["rank_plan"] = lease.rank_approval_sha256
            self.events.append("rank-evidence-persisted")
            if self.raise_after_copy:
                raise ValueError("matched_input:w5_generated_guest_failure")
            witness = witness_rank(plan, authority=authority, grade_authority=grade_roots["/grade-authority"],
                                   assessment=grade_roots["/assessment"], evidence=copied)
            self.study["witness"] = witness
        return witness.record()
