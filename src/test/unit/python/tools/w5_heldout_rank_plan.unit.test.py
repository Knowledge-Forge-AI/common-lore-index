"""The maintainer's rank-plan computation agrees with the issuer and the owner's binders; fabricated inputs only."""

from contextlib import contextmanager
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import RECIPE, RUNTIME_V1, TOOLS, World, published_files
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from w5_generated_role_config import RoleConfiguration
from w5_heldout_operational_provisioning import load_operational_provisioning
from src.test.unit.python.tools.w5_rank_evidence_fixtures import provisioning_v5
from w5_heldout_pre_guest_bindings import bind_pre_guest_approvals
from w5_heldout_prepare_primary import prepare_primary
from w5_heldout_publication_inputs import read_publication_program
from w5_heldout_rank_disclosure import disclose_rank, rank_observation_record, read_rank_observation, recipe_sha256
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
from w5_heldout_role_staging import ObservedGuestOwnership, ReleaseInputs, stage_heldout_rank
from w5_heldout_role_programs import DeferredGradeProgram, OperationalRoleStager
from w5_native_control_issuer import RoleProgram
from w5_postgres_grade_transition import StudyDatabase
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template
import w5_heldout_rank_plan as rank_plan

BOOTSTRAP = (TOOLS / "w5_role_source_bootstrap.py").read_bytes()
MANIFEST = b'{"fixture/rank.py":"sha256:' + b"1" * 64 + b'"}'
FILES = published_files()
PROGRAM = read_publication_program(TOOLS.parent)
OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))
CONFIG_SHA = "e" * 64


def _shape(source: str, bootstrap: bytes = BOOTSTRAP, credential: str = "pgpass.secret") -> str:
    template = role_command_template(role="rank", bootstrap=bootstrap, bootstrap_sha256=sha256(bootstrap).hexdigest(),
                                     source_sha256=source, policy_sha256="0" * 64, mode="held_out",
                                     credential=credential)
    return reviewed_command_shape_sha256(template, "rank")


class Issued:
    """One fabricated run: reviewed envelope, reserved primary, issued rank controls and the v3 observation."""

    def __init__(self, tmp_path: Path, *, files=FILES, **pins: str):
        source = "sha256:" + sha256(MANIFEST).hexdigest()
        self.files = files
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()},
                           envelope_pins={"rank_source": source, "rank_command_shape": _shape(source)} | pins
                           ).authorize()
        w = self.world
        self.prepared = prepare_primary(w.ledger, decision_raw=w.decision, expected_decision=digest_bytes(w.decision),
                                        runtime_envelope=w.envelope, review_receipt=w.review, expected_cohort=w.cohort,
                                        source=w.source)
        self.decision = self.prepared.activation.decision_sha256
        members = (("body.cloe.toml", CONFIG_SHA),)
        rank_config = PostgresAuthority(json_digest(members), "cloe_w5_rank")
        self.roles = {"rank": RoleConfiguration(rank_config, CONFIG_SHA, "9" * 64),
                      "grade": RoleConfiguration(PostgresAuthority("8" * 64, "cloe_w5_grade"), "7" * 64, "6" * 64)}
        witness = w.witness
        self.release = ReleaseInputs(witness.runtime_archive_sha256, w.split.release_artifact_sha256,
                                     witness.worker_source_sha256, witness.artifact_profile_sha256,
                                     witness.requirements_sha256)
        controls = w.mounts["rank"]["/controls"]
        os.chown(controls, os.getuid(), os.getgid())
        controls.chmod(0o700)
        (controls / "role-source-manifest.json").write_bytes(MANIFEST)
        self.plan, self.template = stage_heldout_rank(
            mounts=w.mounts, commitment=w.commitment, database_roles=self.roles, files=files,
            program=RoleProgram(BOOTSTRAP, sha256(MANIFEST).hexdigest()), owners=OWNERS, release=self.release,
            prepared_primary=self.prepared, guest_uid=os.getuid(), guest_gid=os.getgid(),
        )
        self.rank_raw = (controls / "rank-plan.json").read_bytes()

    def record(self) -> dict[str, Any]:
        roles = self.roles
        disclosure = disclose_rank(
            commitment=self.world.commitment, files=self.files,
            configuration=roles["rank"].configuration_grant(OWNERS.rank_configuration),
            split=SplitRuntimeAuthority(roles["rank"].authority, roles["grade"].authority, "0" * 64),
        )
        return rank_observation_record(
            decision_sha256=self.decision, endpoint=self.world.endpoint, database_route=self.world.route,
            catalog_identity=self.world.catalog, guest_backings=(("rank", "/controls", (1, 2)),), owners=OWNERS,
            disclosure=disclosure,
        )

    def approve(self, record=None, *, envelope=None, bootstrap=BOOTSTRAP, program=PROGRAM, envelope_sha256=None):
        envelope = self.world.envelope if envelope is None else envelope
        return rank_plan.compute_rank_approval(
            envelope, canonical_bytes(record or self.record()),
            envelope_sha256=digest_bytes(envelope) if envelope_sha256 is None else envelope_sha256,
            decision_sha256=self.decision, rank_bootstrap=bootstrap, publication_program=program,
        )

    def bind(self, approval):
        w = self.world
        return bind_pre_guest_approvals(
            self.prepared, rank_raw=self.rank_raw, expected_rank=approval.rank_sha256, commitment=w.commitment,
            observed_runtime=self.plan.runtime, retirement_raw=approval.retirement_runtime,
            expected_retirement=approval.retirement_sha256, retirement_scope_raw=approval.retirement_scope,
            endpoint=w.endpoint, observe_endpoint=lambda: w.endpoint, route=w.route, catalog_identity=w.catalog,
        )


def json_digest(value) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


def test_maintainer_computation_and_owner_binders_agree_for_a_fabricated_run(tmp_path):
    issued = Issued(tmp_path)
    approval = issued.approve()
    assert approval.rank_sha256 == issued.plan.identity()
    plan, retirement = issued.bind(approval)
    assert plan == issued.plan and retirement.scope.launch_sha256 == issued.plan.identity()
    reply = json.loads(approval.rank_pins)
    assert reply == {"schema": "cloe-w5-heldout-rank-pins-v1",
                     "observation_sha256": digest_bytes(canonical_bytes(issued.record())),
                     "rank_sha256": issued.plan.identity(), "retirement_sha256": approval.retirement_sha256}
    computed, template = rank_plan.compute_rank_plan(
        issued.prepared.runtime, read_rank_observation(issued.record()).disclosure, OWNERS,
        decision_sha256=issued.decision, rank_bootstrap=BOOTSTRAP, publication_program=PROGRAM)
    assert computed == issued.plan and template == issued.template
    assert computed.runtime.publication_recipe_sha256 == recipe_sha256(RECIPE)


def _substituted(record, path, value):
    changed = json.loads(json.dumps(record))
    target = changed
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return changed


@pytest.mark.parametrize("path", [
    ("rank_configuration", "credential_sha256"),
    ("publication", "catalog_sha256"),
    ("publication", "recipe", "postgres_result_sha256"),
    ("publication", "recipe", "sqlite_result_sha256"),
    ("guest_owners", "attempt"),
    ("guest_owners", "rank_configuration"),
])
def test_each_substituted_observation_digest_yields_a_plan_and_retirement_the_binders_refuse(tmp_path, path):
    issued = Issued(tmp_path)
    honest = issued.approve()
    value = [1, 99] if path[0] == "guest_owners" else "0" * 64
    approval = issued.approve(_substituted(issued.record(), path, value))
    assert approval.rank_sha256 != honest.rank_sha256 and approval.retirement_sha256 != honest.retirement_sha256
    with pytest.raises(ValueError, match="rank_plan_binding"):
        issued.bind(approval)


def test_a_substituted_template_refuses_in_the_computation_or_at_the_binder(tmp_path):
    issued = Issued(tmp_path)
    # Another bootstrap than the envelope's reviewed shape covers refuses in the maintainer's computation.
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_command_shape"):
        issued.approve(bootstrap=BOOTSTRAP + b"\n# substituted\n")
    # An envelope reviewed for another template computes a different plan, which the owner's binder refuses.
    other = BOOTSTRAP + b"\n# substituted\n"
    envelope = json.loads(issued.world.envelope)
    envelope["pins"]["rank_command_shape"] = _shape(envelope["pins"]["rank_source"], other)
    approval = issued.approve(envelope=canonical_bytes(envelope), bootstrap=other)
    assert approval.rank_sha256 != issued.plan.identity()
    with pytest.raises(ValueError, match="rank_plan_binding"):
        issued.bind(approval)


def test_a_different_random_job_id_computes_its_own_plan_and_is_bound(tmp_path):
    """D1: a run whose recipe names another ``direct-<token>`` result digest is not refused; its plan binds it."""
    files = published_files(replace(RECIPE, postgres_result_sha256="0" * 64))
    other = Issued(tmp_path, files=files)
    approval = other.approve()
    plan, _retirement = other.bind(approval)
    assert plan.runtime.publication_recipe_sha256 == sha256(files.recipe).hexdigest() != recipe_sha256(RECIPE)
    # The other run's observation, presented with the first recipe, computes a plan this run's binder refuses.
    record = other.record()
    record["publication"]["recipe"] = asdict(RECIPE)
    substituted = other.approve(record)
    assert substituted.rank_sha256 != approval.rank_sha256
    with pytest.raises(ValueError, match="rank_plan_binding"):
        other.bind(substituted)


@pytest.mark.parametrize(("pins", "code"), [
    ({"publication_inputs": "sha256:" + "0" * 64}, "w5_heldout_rank_plan_publication_inputs"),
    ({"input_commitment": "sha256:" + "0" * 64}, "w5_heldout_rank_plan_commitment"),
])
def test_envelope_pins_the_observation_cannot_meet_refuse_the_computation(tmp_path, pins, code):
    issued = Issued(tmp_path)
    envelope = json.loads(issued.world.envelope)
    envelope["pins"].update(pins)
    with pytest.raises(ValueError, match=code):
        issued.approve(envelope=canonical_bytes(envelope))


def test_a_changed_recipe_input_refuses_the_computation(tmp_path):
    """D1: a changed program member or a recipe naming another graph refuses; v1 envelopes are not read."""
    issued = Issued(tmp_path)
    program = dict(PROGRAM) | {"tools/w5_heldout_catalog_publisher.py": "0" * 64}
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_publication_inputs"):
        issued.approve(program=program)
    record = issued.record()
    record["publication"]["recipe"]["postgres_graph"] = "other-graph"
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_publication_recipe"):
        issued.approve(record)
    envelope = json.loads(issued.world.envelope)
    envelope["schema"] = RUNTIME_V1
    envelope["pins"]["publication_recipe"] = envelope["pins"].pop("publication_inputs")
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_envelope_schema"):
        issued.approve(envelope=canonical_bytes(envelope))


def test_envelope_bytes_must_match_the_supplied_digest(tmp_path):
    """Finding 3: the pure computation checks the envelope bytes against their digest, then their canonical form."""
    issued = Issued(tmp_path)
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_envelope_digest"):
        issued.approve(envelope_sha256="sha256:" + "0" * 64)
    loose = json.dumps(json.loads(issued.world.envelope), indent=1).encode()
    with pytest.raises(ValueError, match="w5_reviewed_runtime:wire"):
        issued.approve(envelope=loose)


def test_observation_parser_refuses_secrets_unknown_keys_and_another_decision(tmp_path):
    issued = Issued(tmp_path)
    record = issued.record()
    with pytest.raises(ValueError, match="w5_heldout_rank_observation_forbidden"):
        read_rank_observation(record | {"rank_configuration": record["rank_configuration"] | {"credential": "x"}})
    with pytest.raises(ValueError, match="w5_heldout_rank_observation:unknown_fields"):
        read_rank_observation(record | {"rank_plan_hint": "x"})
    with pytest.raises(ValueError, match="w5_heldout_rank_observation_schema"):
        read_rank_observation(record | {"schema": "cloe-w5-heldout-rank-observation-v3"})
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_decision"):
        issued.approve(record | {"decision_sha256": "sha256:" + "0" * 64})
    with pytest.raises(ValueError, match="w5_heldout_rank_plan_observation_wire"):
        rank_plan.compute_rank_approval(issued.world.envelope, json.dumps(record, indent=1).encode(),
                                        envelope_sha256=digest_bytes(issued.world.envelope),
                                        decision_sha256=issued.decision, rank_bootstrap=BOOTSTRAP,
                                        publication_program=PROGRAM)


@pytest.fixture
def reviewed_checkout(monkeypatch):
    """The CLI's checkout identity is faked to the World envelope's commit and tree; no git is run."""
    monkeypatch.setattr(rank_plan, "checkout_source", lambda _root: ("1" * 40, "2" * 40))


def test_cli_reads_only_the_pinned_inputs_and_writes_pins_last(tmp_path, capsys, reviewed_checkout):
    issued = Issued(tmp_path)
    custody = tmp_path / "custody"
    custody.mkdir(mode=0o700)
    (custody / "runtime-envelope.json").write_bytes(issued.world.envelope)
    observation = canonical_bytes(issued.record())
    (custody / "rank-observation.json").write_bytes(observation)
    output = tmp_path / "reply"
    output.mkdir(mode=0o700)
    argv = ["--runtime-envelope", str(custody / "runtime-envelope.json"),
            "--runtime-envelope-sha256", digest_bytes(issued.world.envelope),
            "--rank-observation", str(custody / "rank-observation.json"),
            "--rank-observation-sha256", digest_bytes(observation),
            "--decision-sha256", issued.decision, "--output", str(output)]
    assert rank_plan.main(argv) == 0
    assert f"rank_sha256={issued.plan.identity()}" in capsys.readouterr().out
    written = sorted(output.iterdir(), key=lambda path: path.stat().st_mtime_ns)
    assert [path.name for path in written][-1] == "rank-pins.json"
    assert {path.name for path in written} == {"retirement-scope.json", "retirement-runtime.json", "rank-pins.json"}
    approval = issued.approve()
    assert (output / "rank-pins.json").read_bytes() == approval.rank_pins
    assert (output / "retirement-scope.json").read_bytes() == approval.retirement_scope
    # Replies are exclusive: a second run refuses instead of overwriting.
    assert rank_plan.main(argv) == 1
    assert "destination_exists" in capsys.readouterr().err
    bad = [*argv[:3], "sha256:" + "0" * 64, *argv[4:]]
    assert rank_plan.main(bad) == 1


@pytest.mark.parametrize(("result", "code"), [
    (("3" * 40, "2" * 40), "w5_heldout_rank_plan_checkout"),
    (("1" * 40, "4" * 40), "w5_heldout_rank_plan_checkout"),
    ("w5_heldout_operational_source_dirty", "w5_heldout_rank_plan_checkout_dirty"),
    ("w5_heldout_operational_source", "w5_heldout_rank_plan_checkout"),
])
def test_cli_refuses_another_or_dirty_checkout_before_reading_or_writing(tmp_path, capsys, monkeypatch, result, code):
    """Finding e: the maintainer CLI computes only from the envelope's own clean commit and tree."""
    issued = Issued(tmp_path)

    def source(_root):
        if isinstance(result, str):
            raise RuntimeError(result)
        return result

    monkeypatch.setattr(rank_plan, "checkout_source", source)
    monkeypatch.setattr(rank_plan, "read_publication_program", lambda _repo: pytest.fail("read after refusal"))
    custody = tmp_path / "custody"
    custody.mkdir(mode=0o700)
    (custody / "runtime-envelope.json").write_bytes(issued.world.envelope)
    observation = canonical_bytes(issued.record())
    (custody / "rank-observation.json").write_bytes(observation)
    output = tmp_path / "reply"
    output.mkdir(mode=0o700)
    argv = ["--runtime-envelope", str(custody / "runtime-envelope.json"),
            "--runtime-envelope-sha256", digest_bytes(issued.world.envelope),
            "--rank-observation", str(custody / "rank-observation.json"),
            "--rank-observation-sha256", digest_bytes(observation),
            "--decision-sha256", issued.decision, "--output", str(output)]
    assert rank_plan.main(argv) == 1
    assert capsys.readouterr().err.strip() == "matched_input:" + code
    assert not any(output.iterdir())


class _Admin:
    autocommit = True

    def __init__(self, route):
        self.route = route

    def execute(self, query, params=None):
        return SimpleNamespace(fetchone=lambda: (self.route.database, self.route.supervisor, self.route.supervisor,
                                                 self.route.server_version_number, True))


def _provision(tmp_path, monkeypatch):
    """Drive the operational provisioner through the real role provisioner and issuer; database calls are faked."""
    import w5_heldout_operational_provisioner as provisioner

    source = "sha256:" + sha256(MANIFEST).hexdigest()
    world = World(tmp_path / "p", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()},
                  envelope_pins={"rank_source": source, "rank_command_shape": _shape(source)}).authorize()
    loaded = load_operational_provisioning(provisioning_v5(world), plan=world.plan, repo=TOOLS.parent,
                                           avoid=(world.authorization, world.ledger, world.outbox))
    members = (("body.cloe.toml", CONFIG_SHA),)
    roles = {"rank": RoleConfiguration(PostgresAuthority(json_digest(members), "cloe_w5_rank"), CONFIG_SHA, "9" * 64),
             "grade": RoleConfiguration(PostgresAuthority("8" * 64, "cloe_w5_grade"), "7" * 64, "6" * 64)}

    @contextmanager
    def admin(route):
        yield _Admin(route)

    def supervise(*, database, inspect, route, port, postgres_uid):
        return (lambda: admin(route)), lambda: True

    def stage_programs(*, mounts, guest_uid, guest_gid):
        (mounts["rank"]["/controls"] / "role-source-manifest.json").write_bytes(MANIFEST)

    def publish(*, mounts, **_kwargs):
        # The publication tree the real publisher leaves; its contents are not this test's subject.
        for name in ("sqlite-local", "sqlite-attempts", "postgres-attempts"):
            (mounts["rank"]["/publications"] / name).mkdir(mode=0o700)
        return provisioner.OperationalCatalog(world.commitment, roles, FILES)

    route = StudyDatabase("w5_synthetic", "postgres", 160016)
    monkeypatch.setattr(provisioner, "prepare_generated_postgres", lambda *_a, **_k: route)
    monkeypatch.setattr(provisioner, "retire_generated_publisher", lambda *_a, **_k: None)
    # The archive check is proved in ``w5_heldout_release_identity``; World's archive bytes are fabricated.
    monkeypatch.setattr(provisioner, "verify_runtime_archive", lambda *_args: None)
    bound = provisioner.bind_operational_provisioner(
        database_plan=world.plan, engine={"inspect": lambda _i: {}}, provisioning=loaded.provisioning,
        publish_catalog=publish, measure_guest_owners=lambda *_: OWNERS,
        role_programs=OperationalRoleStager(lambda _reviewed: None, stage_programs,
                                            lambda **_: DeferredGradeProgram(world.root, lambda: None)),
        inspect_image=lambda _image: b"[]", supervise=supervise,
    )
    bound.require_available(bind_reviewed_runtime(world.envelope, world.review, expected_cohort=world.cohort,
                                                  source=world.source))
    prepared = prepare_primary(world.ledger, decision_raw=world.decision, expected_decision=digest_bytes(world.decision),
                               runtime_envelope=world.envelope, review_receipt=world.review,
                               expected_cohort=world.cohort, source=world.source)
    offer = bound.provision_rank(prepared, world.database)
    return provisioner, bound, offer, prepared


def test_owner_side_disclosure_reproduces_the_issued_plan_before_publication(tmp_path, monkeypatch):
    _provisioner, bound, offer, prepared = _provision(tmp_path, monkeypatch)
    disclosure = bound.rank_disclosure()
    plan, template = rank_plan.compute_rank_plan(prepared.runtime, disclosure, OWNERS,
                                                 decision_sha256=prepared.activation.decision_sha256,
                                                 rank_bootstrap=BOOTSTRAP, publication_program=PROGRAM)
    assert canonical_bytes(asdict(plan)) == offer.rank_raw and template == offer.rank_template
    with pytest.raises(ValueError, match="w5_heldout_operational_owner_order"):
        bound.rank_disclosure()


def test_owner_side_disclosure_that_does_not_reproduce_the_plan_refuses(tmp_path, monkeypatch):
    import w5_heldout_operational_provisioner as provisioner

    real = rank_plan.compute_rank_plan
    monkeypatch.setattr(provisioner, "compute_rank_plan", lambda *a, **k: (
        replace(real(*a, **k)[0], attempt_owner=(1, 99)), real(*a, **k)[1]))
    _provisioner, bound, _offer, _prepared = _provision(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="w5_heldout_operational_rank_disclosure"):
        bound.rank_disclosure()
