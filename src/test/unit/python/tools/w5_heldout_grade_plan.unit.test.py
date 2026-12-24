"""G4: the maintainer's grade plan agrees with the held-out grade binder (v3: retirement witness); fabricated."""

from collections.abc import Callable
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World, published_files
from common_lore_index_test_support.w5_rank_evidence import write_rank_evidence
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from w5_generated_role_config import CREDENTIAL_MEMBER, RoleConfiguration
from w5_heldout_grade_disclosure import (
    disclose_grade, grade_observation_record, read_grade_observation, witness_retirement,
)
from w5_heldout_prepare_primary import prepare_primary
from w5_heldout_publication_inputs import read_publication_program
from w5_heldout_rank_disclosure import disclose_rank, rank_observation_record, read_rank_observation
from w5_heldout_role_programs import DeferredGradeProgram
from w5_heldout_role_staging import ObservedGuestOwnership, ReleaseInputs, bind_heldout_grade_release, stage_heldout_rank
from w5_native_control_issuer import RoleProgram
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template
import w5_heldout_grade_plan as grade_plan
import w5_heldout_rank_plan as rank_plan

BOOTSTRAP = (TOOLS / "w5_role_source_bootstrap.py").read_bytes()
RANK_MANIFEST = b'{"fixture/rank.py":"sha256:' + b"1" * 64 + b'"}'
GRADE_MANIFEST = b'{"fixture/grade.py":"sha256:' + b"2" * 64 + b'"}'
FILES = published_files()
PROGRAM = read_publication_program(TOOLS.parent)
OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))
PAIR = "9" * 64
DATABASE = "a" * 64
RANK_LOGIN = "cloe_w5_rank"


@pytest.fixture(autouse=True)
def reviewed_checkout(monkeypatch):
    """The CLI's checkout identity is faked to the World envelope's commit and tree; no git is run."""
    monkeypatch.setattr(grade_plan, "checkout_source", lambda _root: ("1" * 40, "2" * 40))


def _raising(failure: str) -> Callable[[Path], tuple[str, str]]:
    def source(_root: Path) -> tuple[str, str]:
        raise RuntimeError(failure)
    return source


def _json_digest(value) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


def _source(manifest: bytes) -> str:
    return "sha256:" + sha256(manifest).hexdigest()


def _shape(role: str, source: str, bootstrap: bytes = BOOTSTRAP) -> str:
    template = role_command_template(role=role, bootstrap=bootstrap, bootstrap_sha256=sha256(bootstrap).hexdigest(),
                                     source_sha256=source, policy_sha256="0" * 64, mode="held_out",
                                     credential=CREDENTIAL_MEMBER)
    return reviewed_command_shape_sha256(template, role)


def _private(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chown(path, os.getuid(), os.getgid())
    path.chmod(0o700)
    return path


ENVELOPE_PINS = {
    "rank_source": _source(RANK_MANIFEST), "rank_command_shape": _shape("rank", _source(RANK_MANIFEST)),
    "grade_source": _source(GRADE_MANIFEST), "grade_command_shape": _shape("grade", _source(GRADE_MANIFEST)),
}


class Run:
    """One fabricated held-out run: issued rank, closed rank evidence, and the real deferred grade release."""

    def __init__(self, tmp_path: Path, *, stage=None):
        self.world = w = World(tmp_path / "w", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()},
                               envelope_pins=ENVELOPE_PINS).authorize()
        self.prepared = prepare_primary(w.ledger, decision_raw=w.decision, expected_decision=digest_bytes(w.decision),
                                        runtime_envelope=w.envelope, review_receipt=w.review, expected_cohort=w.cohort,
                                        source=w.source)
        self.decision = self.prepared.activation.decision_sha256
        rank_members, grade_members = (("body.cloe.toml", "e" * 64),), (("body.cloe.toml", "7" * 64),)
        self.roles = {
            "rank": RoleConfiguration(PostgresAuthority(_json_digest(rank_members), "cloe_w5_rank"), "e" * 64, "9" * 64),
            "grade": RoleConfiguration(PostgresAuthority(_json_digest(grade_members), "cloe_w5_grade"), "7" * 64,
                                       "6" * 64),
        }
        witness = w.witness
        release = ReleaseInputs(witness.runtime_archive_sha256, w.split.release_artifact_sha256,
                                witness.worker_source_sha256, witness.artifact_profile_sha256,
                                witness.requirements_sha256)
        rank_controls = _private(w.mounts["rank"]["/controls"])
        (rank_controls / "role-source-manifest.json").write_bytes(RANK_MANIFEST)
        self.rank, _template = stage_heldout_rank(
            mounts=w.mounts, commitment=w.commitment, database_roles=self.roles, files=FILES,
            program=RoleProgram(BOOTSTRAP, sha256(RANK_MANIFEST).hexdigest()), owners=OWNERS, release=release,
            prepared_primary=self.prepared, guest_uid=os.getuid(), guest_gid=os.getgid(),
        )
        self.rank_raw = canonical_bytes(self.rank_record())
        authority = _private(w.mounts["rank"]["/rank-authority"])
        attempt = _private(w.mounts["rank"]["/attempt"])
        self.rank_exit, self.custody = write_rank_evidence(authority, attempt, self.rank, pair=PAIR)
        self.origin = _private(tmp_path / "origin" / "grade" / "controls")
        (self.origin / "role-source-manifest.json").write_bytes(GRADE_MANIFEST)
        self.controls = _private(w.mounts["grade"]["/controls"])
        self.staged: list[str] = []
        self.disclosed: list[dict[str, Any]] = []
        self.approvals: list[tuple[str, str, str]] = []
        self.substitute: Callable[[dict[str, Any]], dict[str, Any]] | None = None  # rewrites the published grade observation before the maintainer reads it
        self.honest: list[str] = []

        def staged() -> None:
            assert sorted(path.name for path in self.controls.iterdir()) == []
            self.staged.append("grade")
            if stage is not None:
                stage()

        def disclose(**values) -> None:
            self.disclosed.append(values)

        self.authorize, self.load_plan, _load_template = bind_heldout_grade_release(
            mounts=w.mounts, commitment=w.commitment, database_roles=self.roles, files=FILES,
            program=RoleProgram(BOOTSTRAP, sha256(GRADE_MANIFEST).hexdigest()), owners=OWNERS, rank=self.rank,
            rank_approval_sha256=self.rank.identity(), approve_grade=self._approve, prepared_primary=self.prepared,
            guest_uid=os.getuid(), guest_gid=os.getgid(),
            deferred_program=DeferredGradeProgram(self.origin, staged), disclose=disclose,
        )

    def rank_record(self) -> dict[str, Any]:
        disclosure = disclose_rank(
            commitment=self.world.commitment, files=FILES,
            configuration=self.roles["rank"].configuration_grant(OWNERS.rank_configuration),
            split=SplitRuntimeAuthority(self.roles["rank"].authority, self.roles["grade"].authority, "0" * 64),
        )
        return rank_observation_record(
            decision_sha256=self.decision, endpoint=self.world.endpoint, database_route=self.world.route,
            catalog_identity=self.world.catalog, guest_backings=(("rank", "/controls", (1, 2)),), owners=OWNERS,
            disclosure=disclosure,
        )

    def retirement_sha256(self, rank_raw: bytes | None = None) -> str:
        """The retirement digest the maintainer approved with the rank plan, recomputed from the rank observation."""
        return rank_plan.compute_rank_approval(
            self.world.envelope, rank_raw or self.rank_raw, envelope_sha256=digest_bytes(self.world.envelope),
            decision_sha256=self.decision, rank_bootstrap=BOOTSTRAP, publication_program=PROGRAM,
        ).retirement_sha256

    def grade_record(self, **retirement: Any) -> dict[str, Any]:
        values = dict(self.disclosed[-1])
        values.pop("plan_sha256")
        witness = dict(retirement_sha256=self.retirement_sha256(), terminal_sha256=values["terminal_sha256"],
                       rank_login=RANK_LOGIN, login_disabled=True, sessions_exhausted=True) | retirement
        return grade_observation_record(rank_observation_sha256=digest_bytes(self.rank_raw),
                                        disclosure=disclose_grade(**values,
                                                                  ranking_retirement=witness_retirement(**witness)))

    def approve(self, record=None, *, envelope=None, rank_raw=None, bootstrap=BOOTSTRAP, envelope_sha256=None,
                decision=None):
        envelope = self.world.envelope if envelope is None else envelope
        return grade_plan.compute_grade_approval(
            envelope, self.rank_raw if rank_raw is None else rank_raw, canonical_bytes(record or self.grade_record()),
            envelope_sha256=digest_bytes(envelope) if envelope_sha256 is None else envelope_sha256,
            decision_sha256=decision or self.decision, role_bootstrap=bootstrap, publication_program=PROGRAM,
        )

    def _approve(self, expected: str, terminal: str, database: str) -> str:
        """The host waits here; the maintainer computes the digest from the published observations only."""
        assert self.staged == [] and sorted(path.name for path in self.controls.iterdir()) == []
        self.approvals.append((expected, terminal, database))
        record = self.grade_record()
        self.honest.append(self.approve(record).grade_plan_sha256)
        return self.approve(record if self.substitute is None else self.substitute(record)).grade_plan_sha256

    def release(self) -> str:
        return self.authorize(self.rank_exit, self.rank_exit.ranking_terminal_sha256, DATABASE)


def test_maintainer_computation_agrees_with_the_grade_binder_for_a_fabricated_run(tmp_path):
    run = Run(tmp_path)
    expected = run.release()
    assert run.approvals == [(expected, run.rank_exit.ranking_terminal_sha256, DATABASE)]
    assert run.disclosed[0]["plan_sha256"] == expected and run.staged == ["grade"]
    written = sorted(run.controls.iterdir(), key=lambda path: path.stat().st_mtime_ns)
    assert written[-1].name == "grade-plan.json"
    assert run.load_plan() == (run.controls / "grade-plan.json").read_bytes()
    rank = json.loads(run.rank_raw)
    observed = read_grade_observation(run.grade_record(),
                                      configuration_owner=tuple(rank["guest_owners"]["grade_configuration"]))
    plan, _template = grade_plan.compute_grade_plan(
        run.prepared.runtime, read_rank_observation(rank).disclosure, OWNERS, observed.disclosure,
        decision_sha256=run.decision, role_bootstrap=BOOTSTRAP, publication_program=PROGRAM,
        retirement_sha256=run.retirement_sha256())
    assert plan.identity() == expected
    assert observed.disclosure.rank_custody_sha256 == run.custody.removeprefix("sha256:")
    # The grade observation is digests only: no plan digest, credential or password reaches the maintainer.
    text = canonical_bytes(run.grade_record()).decode()
    assert expected not in text and "password" not in text


def _substituted(record, path, value):
    changed = json.loads(json.dumps(record))
    target = changed
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return changed


@pytest.mark.parametrize(("path", "value", "code"), [
    (("terminal_sha256",), "0" * 64, "w5_heldout_grade_plan_retirement_witness"),
    (("publication_pair_sha256",), "0" * 64, None),
    (("rank_custody_sha256",), "0" * 64, None),
    (("grade_configuration", "credential_sha256"), "0" * 64, None),
    (("grade_configuration", "members"), [["body.cloe.toml", "0" * 64]], "w5_heldout_grade_plan_configuration"),
    (("grade_configuration", "credential_name"), "other.secret", "w5_heldout_grade_plan_command_shape"),
])
def test_each_substituted_grade_observation_value_refuses(tmp_path, path, value, code):
    run = Run(tmp_path)
    run.substitute = lambda record: _substituted(record, path, value)
    with pytest.raises(ValueError, match=code or "w5_generated_grade_release_approval"):
        run.release()
    # The honest computation in the same callback matched the binder's expected digest.
    assert [expected for expected, _terminal, _database in run.approvals] == run.honest
    assert run.staged == [] and sorted(path.name for path in run.controls.iterdir()) == []


def test_the_database_witness_is_not_a_plan_input(tmp_path):
    """The admitted-observer witness binds the host's observation check, not the plan digest."""
    run = Run(tmp_path)
    expected = run.release()
    record = _substituted(run.grade_record(), ("database_sha256",), "0" * 64)
    assert run.approve(record).grade_plan_sha256 == expected


@pytest.mark.parametrize(("path", "value", "moves_rank_plan"), [
    (("publication", "catalog_sha256"), "0" * 64, True),
    (("publication", "recipe", "postgres_result_sha256"), "0" * 64, True),
    (("guest_owners", "grader"), [1, 99], False),
])
def test_a_substituted_rank_observation_value_yields_another_grade_plan(tmp_path, path, value, moves_rank_plan):
    run = Run(tmp_path)
    expected = run.release()
    rank_raw = canonical_bytes(_substituted(json.loads(run.rank_raw), path, value))
    moved = {"rank_observation_sha256": digest_bytes(rank_raw)}
    # The approved retirement moves with the rank plan, so the old witness refuses; a re-witnessed run differs.
    assert (run.retirement_sha256(rank_raw) != run.retirement_sha256()) is moves_rank_plan
    if moves_rank_plan:
        with pytest.raises(ValueError, match="w5_heldout_grade_plan_retirement_witness"):
            run.approve(run.grade_record() | moved, rank_raw=rank_raw)
    record = run.grade_record(retirement_sha256=run.retirement_sha256(rank_raw)) | moved
    assert run.approve(record, rank_raw=rank_raw).grade_plan_sha256 != expected


def test_reviewed_pins_bootstrap_and_decision_cannot_be_substituted(tmp_path):
    run = Run(tmp_path)
    run.release()
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_command_shape"):
        run.approve(bootstrap=BOOTSTRAP + b"\n# substituted\n")
    with pytest.raises(ValueError, match="w5_heldout_grade_plan_decision"):
        run.approve(decision="sha256:" + "0" * 64)
    for pins, code in (
        ({"grade_command_shape": "sha256:" + "0" * 64}, "w5_heldout_grade_plan_command_shape"),
        ({"grade_source": ENVELOPE_PINS["rank_source"]}, "w5_heldout_grade_plan_source"),
        ({"grade_source": "sha256:" + "0" * 64}, "w5_heldout_grade_plan_command_shape"),
    ):
        envelope = json.loads(run.world.envelope)
        envelope["pins"].update(pins)
        with pytest.raises(ValueError, match=code):
            run.approve(envelope=canonical_bytes(envelope))
    # Finding 3: the envelope bytes must hash to the supplied digest.
    with pytest.raises(ValueError, match="w5_heldout_grade_plan_envelope_digest"):
        run.approve(envelope_sha256="sha256:" + "0" * 64)


def test_grade_observation_parser_refuses_another_rank_observation_secrets_and_v1(tmp_path):
    run = Run(tmp_path)
    run.release()
    record = run.grade_record()
    with pytest.raises(ValueError, match="w5_heldout_grade_plan_rank_observation"):
        run.approve(record | {"rank_observation_sha256": "sha256:" + "0" * 64})
    with pytest.raises(ValueError, match="w5_heldout_grade_observation_forbidden"):
        run.approve(record | {"grade_plan_sha256": "0" * 64})
    with pytest.raises(ValueError, match="w5_heldout_grade_observation_forbidden"):
        run.approve(_substituted(record, ("grade_configuration", "password"), "x"))
    for schema in ("cloe-w5-heldout-grade-observation-v1", "cloe-w5-heldout-grade-observation-v2"):
        with pytest.raises(ValueError, match="w5_heldout_grade_observation_schema"):
            run.approve(record | {"schema": schema})
    with pytest.raises(ValueError, match="w5_heldout_grade_plan_observation_wire"):
        grade_plan.compute_grade_approval(
            run.world.envelope, run.rank_raw, json.dumps(record, indent=1).encode(),
            envelope_sha256=digest_bytes(run.world.envelope), decision_sha256=run.decision,
            role_bootstrap=BOOTSTRAP, publication_program=PROGRAM)


def test_a_deferred_stage_failing_after_approval_leaves_no_launchable_grade(tmp_path):
    """F5: an origin tampered between issuance and staging refuses; no plan or pending control is written."""
    def tampered() -> None:
        raise ValueError("w5_heldout_role_programs_grade_staging")

    run = Run(tmp_path, stage=tampered)
    with pytest.raises(ValueError, match="w5_heldout_role_programs_grade_staging"):
        run.release()
    assert len(run.approvals) == 1 and sorted(path.name for path in run.controls.iterdir()) == []
    with pytest.raises(ValueError, match="w5_generated_grade_release_replay"):
        run.release()
    with pytest.raises(ValueError, match="w5_generated_grade_release_unapproved"):
        run.load_plan()


def _cli_argv(run: Run, tmp_path: Path) -> tuple[bytes, Path, list[str]]:
    """Write the three custody inputs and return the grade observation, the reply directory and the CLI argv."""
    custody = _private(tmp_path / "custody")
    grade_raw = canonical_bytes(run.grade_record())
    inputs = {"runtime-envelope": run.world.envelope, "rank-observation": run.rank_raw, "grade-observation": grade_raw}
    argv: list[str] = []
    for name, raw in inputs.items():
        (custody / f"{name}.json").write_bytes(raw)
        argv += [f"--{name}", str(custody / f"{name}.json"), f"--{name}-sha256", digest_bytes(raw)]
    output = _private(tmp_path / "reply")
    return grade_raw, output, [*argv, "--decision-sha256", run.decision, "--output", str(output)]


def test_cli_reads_only_the_pinned_inputs_and_writes_the_approval_exclusively(tmp_path, capsys):
    run = Run(tmp_path)
    expected = run.release()
    grade_raw, output, argv = _cli_argv(run, tmp_path)
    assert grade_plan.main(argv) == 0
    assert f"grade_plan_sha256={expected}" in capsys.readouterr().out
    assert [path.name for path in output.iterdir()] == ["grade-approval.json"]
    assert json.loads((output / "grade-approval.json").read_bytes()) == {
        "schema": "cloe-w5-heldout-grade-approval-v1", "observation_sha256": digest_bytes(grade_raw),
        "grade_plan_sha256": expected,
    }
    assert grade_plan.main(argv) == 1
    assert "destination_exists" in capsys.readouterr().err
    bad = [*argv[:11], "sha256:" + "0" * 64, *argv[12:]]
    assert bad[10] == "--grade-observation-sha256"
    (output / "grade-approval.json").unlink()
    assert grade_plan.main(bad) == 1
    assert not (output / "grade-approval.json").exists()


@pytest.mark.parametrize(("retirement", "code"), [
    ({"retirement_sha256": "0" * 64}, "w5_heldout_grade_plan_retirement_witness"),
    ({"terminal_sha256": "0" * 64}, "w5_heldout_grade_plan_retirement_witness"),
    ({"rank_login": "cloe_w5_other"}, "w5_heldout_grade_plan_retirement_witness"),
    ({"login_disabled": False}, "w5_heldout_grade_plan_retirement"),
    ({"sessions_exhausted": False}, "w5_heldout_grade_plan_retirement"),
])
def test_a_substituted_or_unretired_ranking_login_refuses(tmp_path, retirement, code):  # finding d
    run = Run(tmp_path)
    run.release()
    with pytest.raises(ValueError, match=code + "$"):
        run.approve(run.grade_record(**retirement))


@pytest.mark.parametrize("value", [1, "true", None])
def test_the_retirement_booleans_must_be_json_booleans(tmp_path, value):
    run = Run(tmp_path)
    run.release()
    for field in ("login_disabled", "sessions_exhausted"):
        with pytest.raises(ValueError, match="w5_heldout_grade_observation_retirement"):
            run.approve(_substituted(run.grade_record(), ("ranking_retirement", field), value))


def test_the_observation_never_carries_the_bare_retirement_digest(tmp_path):
    run = Run(tmp_path)
    run.release()
    record = run.grade_record()
    assert run.retirement_sha256() not in canonical_bytes(record).decode()
    for changed in (record | {"retirement_sha256": run.retirement_sha256()},
                    _substituted(record, ("ranking_retirement", "retirement_sha256"), run.retirement_sha256())):
        with pytest.raises(ValueError, match="w5_heldout_grade_observation_forbidden"):
            run.approve(changed)


@pytest.mark.parametrize(("source", "code"), [
    (lambda _root: ("3" * 40, "2" * 40), "w5_heldout_grade_plan_checkout"),
    (lambda _root: ("1" * 40, "4" * 40), "w5_heldout_grade_plan_checkout"),
    (_raising("w5_heldout_operational_source_dirty"), "w5_heldout_grade_plan_checkout_dirty"),
    (_raising("w5_heldout_operational_source"), "w5_heldout_grade_plan_checkout"),
])
def test_cli_refuses_another_or_dirty_checkout_before_reading_or_writing(tmp_path, capsys, monkeypatch, source, code):
    run = Run(tmp_path)
    run.release()
    monkeypatch.setattr(grade_plan, "checkout_source", source)
    monkeypatch.setattr(grade_plan, "read_publication_program", lambda _repo: pytest.fail("read after refusal"))
    _grade_raw, output, argv = _cli_argv(run, tmp_path)
    assert grade_plan.main(argv) == 1
    assert capsys.readouterr().err.strip() == "matched_input:" + code
    assert not any(output.iterdir())
