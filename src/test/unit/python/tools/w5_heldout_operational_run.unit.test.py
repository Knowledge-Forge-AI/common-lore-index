"""Exercise the operational held-out run order, approvals, quiet gate and scope closure; no Docker."""

from dataclasses import asdict, replace
import json

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import SETUP, TEARDOWN, World
from retrieval_supplement_primitives import digest_bytes, digest_json
from w5_heldout_study_scope import ScopeClosure
from w5_native_postgres_admission import LABEL
from w5_retirement_runtime_authority_draft import endpoint_sha256
import w5_heldout_operational_caller as caller


def test_primary_binds_maintainer_pins_after_quiet_setup_and_before_dispatch(tmp_path):
    world = World(tmp_path / "w").authorize()
    assert world.run() == b"terminal:" + b"1" * 64
    assert world.events == [*SETUP, "observe-endpoint", "bind-approved-controls", "dispatch-bound-guests", *TEARDOWN]
    slot, = world.spent()
    assert slot == caller.primary_slot(world.cohort)
    observation = json.loads((world.outbox / caller.RANK_OBSERVATION).read_bytes())
    assert observation["endpoint_sha256"] == endpoint_sha256(world.endpoint)
    assert not {"rank_sha256", "rank_plan_sha256", "retirement_sha256", "command_sha256"} & set(observation)
    # v4 keeps v3's per-run digests and reports the published recipe itself, never pinned (D1).
    assert observation["schema"] == "cloe-w5-heldout-rank-observation-v4"
    assert observation["guest_owners"] == {name: list(value) for name, value in asdict(world.owners).items()}
    assert observation["attachment_sha256"] == world.endpoint.attachment_sha256
    assert observation["input_commitment"] == asdict(world.commitment)
    assert observation["rank_configuration"] == {"members": [["body.cloe.toml", "b" * 64]],
                                                 "credential_name": "pgpass.secret", "credential_sha256": "5" * 64}
    assert observation["split_runtime"]["rank"]["login"] == "fixture_rank"
    assert observation["publication"]["recipe"] == asdict(world.recipe)
    assert "recipe_sha256" not in observation["publication"]
    grade = json.loads((world.outbox / caller.GRADE_OBSERVATION).read_bytes())
    assert grade["rank_observation_sha256"] == digest_bytes((world.outbox / caller.RANK_OBSERVATION).read_bytes())
    assert grade["schema"] == "cloe-w5-heldout-grade-observation-v3"
    assert set(grade) == {"schema", "rank_observation_sha256", "terminal_sha256", "database_sha256",
                          "publication_pair_sha256", "rank_custody_sha256", "grade_configuration",
                          "ranking_retirement"}
    # Booleans and the witness digest only; the bare retirement digest never reaches the observation.
    assert set(grade["ranking_retirement"]) == {"login_disabled", "sessions_exhausted", "witness_sha256"}
    assert "retirement_sha256" not in json.dumps(grade)
    assert (grade["terminal_sha256"], grade["database_sha256"]) == ("2" * 64, "3" * 64)
    assert "grade_plan_sha256" not in grade and "credential" not in json.dumps(grade).replace("credential_", "")


@pytest.mark.parametrize(("change", "code"), [
    ({"source": ("3" * 40, "2" * 40)}, "w5_reviewed_runtime:source_changed"),
    ({"plan_changes": {"command": ("--pull", "never", "--platform", "linux/arm64", "sha256:" + "1" * 64, "-c", "altered")}},
     "w5_heldout_operational_owner_plan"),
    ({"envelope_pins": {"owner_plan": "sha256:" + "0" * 64}}, "w5_heldout_operational_owner_plan"),
    ({"decision": {"ledger_inode": 1}}, "w5_heldout_ledger_identity"),
    ({"decision": {"max_attempts": 2}}, "w5_activation:one_attempt"),
    ({"review": {"verdict": "fail"}}, "w5_reviewed_runtime:review_verdict"),
])
def test_stale_source_altered_command_and_decision_drift_refuse_before_setup(tmp_path, change, code):
    world = World(tmp_path / "w", plan_changes=change.get("plan_changes"), envelope_pins=change.get("envelope_pins"))
    if "plan_changes" in change:
        world.pins["owner_plan"] = digest_json(asdict(replace(world.plan, command=World(tmp_path / "x").plan.command)))
    world.authorize(decision_changes=change.get("decision"), review_changes=change.get("review"))
    with pytest.raises(ValueError, match=code):
        world.run(source=change.get("source"))
    assert not world.events and not world.spent() and not any(world.outbox.iterdir())


def test_retagged_model_pin_refuses_after_spend_without_grade_controls(tmp_path):
    world = World(tmp_path / "w", envelope_pins={"model": "sha256:" + "0" * 64}).authorize()
    spent_before = None
    with pytest.raises(ValueError, match="w5_reviewed_runtime:rank_witness_pins"):
        world.run()
    spent_before = world.spent()
    assert len(spent_before) == 1 and world.events[:len(SETUP)] == SETUP
    world.assert_closed_before_grade()


@pytest.mark.parametrize(("reply", "code"), [
    ({"rank_sha256": "0" * 64}, "rank_plan_binding"),
    ({"retirement_sha256": "0" * 64}, "member_digest_mismatch"),
    ({"observation_sha256": "sha256:" + "0" * 64}, "w5_heldout_rank_pins_observation"),
])
def test_rank_approval_substitution_refuses_with_spent_record_intact(tmp_path, reply, code):
    world = World(tmp_path / "w").authorize()
    world.reply.update(reply)
    with pytest.raises(ValueError, match=code):
        world.run()
    assert len(world.spent()) == 1
    world.assert_closed_before_grade()


def test_observer_drift_and_altered_rank_template_refuse_before_grade_controls(tmp_path):
    world = World(tmp_path / "w").authorize()

    def drift():
        world.live_endpoint = replace(world.endpoint, process_start=2)

    world.on_rank_reply = drift
    with pytest.raises(ValueError, match="w5_retirement_attachment_drift"):
        world.run()
    world.assert_closed_before_grade()
    world = World(tmp_path / "t").authorize()
    altered = (*world.template[:-1], world.template[-1] + "-altered")
    with pytest.raises(ValueError, match="w5_heldout_lease_rank_template"):
        world.run(provisioner=world.provisioner(template=altered))
    world.assert_closed_before_grade()


def test_repeated_reservation_across_distinct_roots_refuses_before_setup(tmp_path):
    world = World(tmp_path / "w").authorize()
    world.run()
    spent = world.spent()
    world.events.clear()
    world.mounts = {role: {target: path.with_name(path.name + "-second") for target, path in paths.items()}
                    for role, paths in world.mounts.items()}
    for paths in world.mounts.values():
        for path in paths.values():
            path.mkdir(exist_ok=True)
    world.pins["grade_command_shape"] = "sha256:" + "4" * 64  # a distinct decision for the same cohort
    world.authorize("authorization-second", "outbox-second")
    with pytest.raises(ValueError, match="w5_heldout_primary_slot_exists"):
        world.run()
    assert not world.events and world.spent() == spent
    replaced = world.ledger.with_name("ledger-original")
    world.ledger.rename(replaced)
    world.ledger.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="w5_heldout_ledger_identity"):
        world.run()
    assert not world.events and not world.spent()
    assert {path.name: path.read_bytes() for path in replaced.iterdir()} == spent


def test_guest_container_before_binding_refuses_and_unrelated_containers_do_not(tmp_path):
    world = World(tmp_path / "w").authorize()
    world.guest("/unrelated-service", {})
    world.run()
    world = World(tmp_path / "g").authorize()
    world.guest("/cloe-w5-rank-" + "0" * 32, {LABEL: world.plan.phase})
    with pytest.raises(ValueError, match="w5_heldout_guest_started_before_binding"):
        world.run()
    assert world.events == ["provisioning-verified", "database-created", "database-started", "database-ready", *TEARDOWN]
    world = World(tmp_path / "late").authorize()
    world.on_rank_reply = lambda: world.guest("/other", {LABEL: world.plan.phase})
    with pytest.raises(ValueError, match="w5_heldout_guest_started_before_binding"):
        world.run()
    assert "bind-approved-controls" not in world.events
    world.assert_closed_before_grade()


def test_outbox_inside_a_guest_root_refuses_before_rank_observation(tmp_path):
    world = World(tmp_path / "w").authorize()
    world.mounts["model"]["/response"] = world.outbox
    with pytest.raises(ValueError, match="w5_heldout_outbox_guest_overlap"):
        world.run()
    assert not any(world.outbox.iterdir()) and len(world.spent()) == 1
    world.assert_closed_before_grade()


def test_grade_approval_binds_the_exact_plan_observation_and_deadline(tmp_path):
    world = World(tmp_path / "w").authorize()
    inputs = world.inputs()
    clock = iter(range(100))
    channel = caller.AuthorizationChannel(inputs.authorization, inputs.authorization_identity, inputs.outbox,
                                          inputs.outbox_identity, 3, lambda: float(next(clock)), lambda _s: None)
    disclosure = world.grade_disclosure
    # The disclosure must name the terminal and database the supervisor reports; nothing is published otherwise.
    for terminal, database in (("4" * 64, "3" * 64), ("2" * 64, "4" * 64)):
        with pytest.raises(ValueError, match="w5_heldout_grade_observation_mismatch"):
            caller.approve_grade(channel, "sha256:" + "9" * 64, "1" * 64, terminal, database, disclosure)
    assert not any(world.outbox.iterdir())
    with pytest.raises(TimeoutError, match="w5_heldout_reply_timeout"):
        caller.approve_grade(channel, "sha256:" + "9" * 64, "1" * 64, "2" * 64, "3" * 64, disclosure)
    (world.outbox / caller.GRADE_OBSERVATION).unlink()
    world.grade_reply = {"grade_plan_sha256": "0" * 64}
    channel = replace(channel, pause=world.maintainer_pause)
    with pytest.raises(ValueError, match="w5_heldout_grade_approval_plan"):
        caller.approve_grade(channel, "sha256:" + "9" * 64, "1" * 64, "2" * 64, "3" * 64, disclosure)
    for path in (world.outbox / caller.GRADE_OBSERVATION, world.authorization / caller.GRADE_APPROVAL):
        path.unlink()
    world.grade_reply = {"observation_sha256": "sha256:" + "0" * 64}
    with pytest.raises(ValueError, match="w5_heldout_grade_approval_observation"):
        caller.approve_grade(channel, "sha256:" + "9" * 64, "1" * 64, "2" * 64, "3" * 64, disclosure)


@pytest.mark.parametrize("closure", [ScopeClosure(False, True, True, True), ScopeClosure(True, False, True, True),
                                     ScopeClosure(True, True, False, False), None])
def test_open_study_scope_fails_a_completed_run_after_dispatch(tmp_path, closure):
    world = World(tmp_path / "w").authorize()
    world.closure = closure
    with pytest.raises(ValueError, match="w5_heldout_study_scope_open"):
        world.run()
    assert world.events[-3:] == TEARDOWN and "dispatch-bound-guests" in world.events and len(world.spent()) == 1


def test_scope_closure_failure_after_a_refusal_keeps_the_refusal_as_the_cause(tmp_path):
    world = World(tmp_path / "w").authorize()
    world.reply.update({"rank_sha256": "0" * 64})
    world.closure = ScopeClosure(False, True, False, True)
    with pytest.raises(ValueError, match="rank_plan_binding") as raised:
        world.run()
    assert raised.value.__notes__ == ["study scope closure failed: matched_input:w5_heldout_study_scope_open"]
    assert world.events[-3:] == TEARDOWN
    world.assert_closed_before_grade()
