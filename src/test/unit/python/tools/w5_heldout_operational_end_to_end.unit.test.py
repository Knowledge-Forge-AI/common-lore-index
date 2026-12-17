"""The operational held-out entrypoint spends once and completes end to end; fabricated inputs, no Docker.

Real here: the entrypoint, input loader, provisioning loader, operational provisioner, role-program stager (over
fabricated capsule and model origins), role provisioner, rank and grade control issuance, the deferred grade
release, the held-out owner and lease binders, the maintainer's rank and grade computations, and the held-out
rank check at the study boundary. Faked: the checkout identity, the disposable engine, owner measurement, the
catalog publisher (its files meet the pinned publication inputs), the database primitives and scope closer,
endpoint observation, and the guest study itself (it writes fabricated closed-rank evidence, then waits for the
grade authorization). Model admission is not exercised here; it stays unit-only.

W5REC-R3a: the record is v5. The fake study persists the closed rank through the real copy into the record's
``evidence_root`` (as the sequential supervisor does); the entry re-reads only those copies after teardown.

CALLER6: the rank origin is the real operational render over a synthetic checkout (``rank_source_inputs`` is
faked to bind it), the release wheel is fabricated and checked for real, the archive check is faked (its own unit
test proves it), and the fake study route answers the fresh ranking-retirement query. A grade staging failure
after approval, and a false or failed retirement read, each leave no grade plan, no pending control and a closed
scope.
"""

from contextlib import ExitStack, contextmanager
from functools import partial
from hashlib import sha256
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World, published_files
from common_lore_index_test_support.w5_heldout_role_program_origins import (
    build_role_program_origins, patched_model_profile,
)
from common_lore_index_test_support.w5_rank_evidence import write_rank_evidence
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from retrieval_w5_matched_authority import PostgresAuthority
from w5_docker_native_study import _verify_held_out_rank
from w5_generated_role_config import CREDENTIAL_MEMBER, RoleConfiguration
from w5_heldout_publication_inputs import read_publication_program
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_heldout_study_scope import ScopeClosure
from w5_postgres_grade_transition import StudyDatabase
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template
import run_w5_heldout_primary as entry
import w5_generated_capsule_staging
import w5_heldout_grade_plan as grade_plan
import w5_heldout_native_owner as owner
import w5_heldout_operational_caller as caller
import w5_heldout_operational_provisioner as provisioner
import w5_heldout_rank_plan as rank_plan
from src.test.unit.python.tools.w5_rank_evidence_fixtures import identity, provisioning_v5, write_event_chain
from w5_rank_evidence_custody import copy_rank_evidence, read_rank_evidence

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


def _json_digest(value) -> str:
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
    """One fabricated operational run: authorization directory, origins, and the maintainer's separate view."""

    def __init__(self, tmp_path: Path):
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
        w.provisioning_record = provisioning_v5(w, artifacts=self.origins.artifacts_record(capsules, model),
                                                release=self.origins.release_record(w.archive_path))
        w.authorize()
        rank_members, grade_members = (("body.cloe.toml", "e" * 64),), (("body.cloe.toml", "7" * 64),)
        self.roles = {
            "rank": RoleConfiguration(PostgresAuthority(_json_digest(rank_members), "cloe_w5_rank"), "e" * 64, "9" * 64),
            "grade": RoleConfiguration(PostgresAuthority(_json_digest(grade_members), "cloe_w5_grade"), "7" * 64,
                                       "6" * 64),
        }
        self.events: list[str] = []
        self.study: dict[str, Any] = {}
        self.archive_checks: list[tuple] = []
        self.retirement = lambda: (True, True)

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
            enter(patch.object(entry, "bind_operational_owner_measurement", lambda **_k: lambda *_a: OWNERS))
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


def test_the_operational_entrypoint_spends_once_and_completes_end_to_end(tmp_path, capsys):
    run = Run(tmp_path.resolve())
    w = run.world
    assert run.main() == 0, capsys.readouterr().err
    assert capsys.readouterr().out.strip() == "w5_heldout_operational_primary_complete"
    # One primary slot spent; both observations published and both replies consumed.
    assert len(w.spent()) == 1 and next(iter(w.spent())).startswith("primary-")
    assert sorted(path.name for path in w.outbox.iterdir()) == [caller.GRADE_OBSERVATION, caller.RANK_OBSERVATION]
    assert run.events == ["catalog-published", "maintainer-rank", "rank-admitted", "rank-closed",
                          "rank-evidence-persisted", "maintainer-grade", "grade-released", "scope-closed"]
    # The evidence root holds the persisted journal of the approved plan; the entry re-read it after teardown.
    evidence = w.root / "rank-evidence"
    persisted = read_rank_evidence(evidence, expected_identity=identity(evidence))
    assert persisted == run.study["evidence"] and persisted is not None and persisted.journal_sha256 is not None
    assert persisted.plan_sha256 == run.study["rank_plan"]
    # The maintainer's computed grade plan is the one the binder released, and grade-plan.json was written last.
    assert run.study["approved"] == run.study["maintainer_grade"]
    controls = run.study["grade_controls"]
    assert controls[-1].name == "grade-plan.json" and run.study["plan"] == controls[-1].read_bytes()
    # The grade program was staged from the pinned origin only after approval.
    assert "role-source-manifest.json" in {path.name for path in controls}
    assert {"entry", "grade.py", "tools", "grade_helper.py"} <= set(run.study["grade_source"])
    assert w.events == ["database-created", "database-started", "database-stopped", "database-removed"]
    # The archive was checked once, before the spend, against the record's path, the pin and the owner plan.
    [(path, pin, plan, inspect)] = run.archive_checks
    assert (path, pin, plan) == (w.archive_path, w.pins["oci_archive"], w.plan) and callable(inspect)


def _assert_no_grade_program(run: "Run") -> None:
    w = run.world
    assert len(w.spent()) == 1 and "grade-released" not in run.events and "scope-closed" in run.events
    roots = run.study["grade_roots"]
    assert not any(roots["/controls"].iterdir()) and not any(roots["/source"].iterdir())
    assert not any(roots["/assessment"].iterdir()) and "approved" not in run.study
    assert w.events == ["database-created", "database-started", "database-stopped", "database-removed"]


def test_a_grade_staging_failure_after_approval_leaves_no_grade_program(tmp_path, capsys, monkeypatch):
    """Finding b, end to end: the real stager fails mid-way after the grade approval matched."""
    run = Run(tmp_path.resolve())
    real = w5_generated_capsule_staging.read_member
    calls = {"grade": 0}

    def failing(root, name, **kwargs):
        if root.name == "source" and root.parent.name == "grade":
            calls["grade"] += 1
            if calls["grade"] > 2:
                raise OSError("fixture: grade origin read failed")
        return real(root, name, **kwargs)

    monkeypatch.setattr(w5_generated_capsule_staging, "read_member", failing)
    assert run.main() == 1
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_role_programs_grade_staging"
    assert "maintainer-grade" in run.events and calls["grade"] == 3
    _assert_no_grade_program(run)


@pytest.mark.parametrize(("answer", "code"), [
    ((False, True), "matched_input:w5_heldout_grade_plan_retirement"),
    ((True, False), "matched_input:w5_heldout_grade_plan_retirement"),
    ((True, 1), "matched_input:w5_heldout_operational_retirement_query"),
    (None, "matched_input:w5_heldout_operational_retirement_query"),
])
def test_a_false_or_failed_retirement_read_refuses_after_the_spend_and_closes_the_scope(tmp_path, capsys, answer,
                                                                                         code):
    """Finding d: the fresh read runs after the transition; it refuses before the grade approval is requested."""
    run = Run(tmp_path.resolve())
    run.retirement = lambda: answer
    assert run.main() == 1
    assert capsys.readouterr().err.strip() == code
    assert "maintainer-grade" not in run.events
    assert caller.GRADE_OBSERVATION not in {path.name for path in run.world.outbox.iterdir()}
    _assert_no_grade_program(run)


def test_a_replayed_run_refuses_before_any_setup(tmp_path, capsys):
    """The consumed authorization directory (it now holds the replies) refuses before the ledger is read."""
    run = Run(tmp_path.resolve())
    assert run.main() == 0
    capsys.readouterr()
    spent = run.world.spent()
    assert run.main() == 1
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_authorization_members"
    assert run.world.spent() == spent


@pytest.mark.parametrize("member", ["rank/controls/role-runtime.json", "grade/source/entry/grade.py"])
def test_a_changed_origin_refuses_before_the_spend(tmp_path, capsys, member):
    run = Run(tmp_path.resolve())
    target = tmp_path.resolve() / "origins" / "capsules" / member
    target.write_bytes(target.read_bytes() + b"# changed\n")
    assert run.main() == 1
    assert capsys.readouterr().err.strip().startswith("matched_input:w5_heldout_role_programs_")
    assert not run.world.spent() and run.events == []
