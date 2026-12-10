"""Exercise the operational held-out caller's input loading, refusals and entrypoint; no Docker."""

import ast
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import World
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
import run_w5_heldout_primary as entry
import w5_heldout_operational_caller as caller

TOOLS = Path(caller.__file__).resolve().parent


def test_retagged_image_and_substituted_decision_bytes_refuse_while_loading(tmp_path):
    world = World(tmp_path / "w").authorize(manifest_changes={"database_plan": asdict(replace(
        World(tmp_path / "x").plan, image="postgres:16"))})
    with pytest.raises(ValueError, match="w5_heldout_operational_image_reference"):
        world.inputs()
    world = World(tmp_path / "y").authorize()
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        world.inputs(digests=world.digests | {"activation_decision": digest_bytes(b"substituted decision")})
    assert not world.spent()


@pytest.mark.parametrize(("arguments", "code"), [
    ({"manifest_changes": {"fixture_control": {}}}, "w5_heldout_non_operational_launch_manifest"),
    ({"manifest_changes": {"interrupt_after_reservation": True}}, "w5_heldout_non_operational_launch_manifest"),
    ({"manifest_changes": {"qualification_failure_point": "before_observer"}},
     "w5_heldout_non_operational_launch_manifest"),
    ({"manifest_changes": {"provisioning": {"qualification_failure_point": "after_observer"}}},
     "w5_heldout_non_operational_launch_manifest"),
    ({"manifest_changes": {"schema": "cloe-w5-native-qualification-launch-v1"}}, "w5_heldout_non_operational"),
    ({"decision_changes": {"attempt_binding_sha256": "sha256:" + "0" * 64}}, "w5_heldout_non_operational"),
    ({"decision_changes": {"predecessor_sha256": "sha256:" + "0" * 64}}, "w5_heldout_successor_unsupported"),
    ({"extra_members": {"grant-review-draft.json": b"{}"}}, "w5_heldout_authorization_members"),
    ({"extra_members": {"rank-pins.json": b"{}"}}, "w5_heldout_authorization_members"),
])
def test_qualification_records_generated_grants_and_successors_are_refused(tmp_path, arguments, code):
    world = World(tmp_path / "w").authorize(**arguments)
    with pytest.raises(ValueError, match=code):
        world.run()
    assert not world.events and not world.spent()


@pytest.mark.parametrize("manifest_changes", [
    {"schema": "cloe-w5-heldout-operational-launch-v1"},
    {"provisioning": None} | {"schema": "cloe-w5-heldout-operational-launch-v2"},
])
def test_v1_manifest_and_a_manifest_without_provisioning_are_refused(tmp_path, manifest_changes):
    world = World(tmp_path / "w")
    if manifest_changes.get("provisioning", "kept") is None:
        world.provisioning_record = None
        world.authorize()
        raw = json.loads(world.manifest)
        del raw["provisioning"]
        (world.authorization / caller.STATIC_MEMBERS["launch_manifest"]).write_bytes(canonical_bytes(raw))
        world.digests["launch_manifest"] = digest_bytes(canonical_bytes(raw))
        code = "w5_heldout_operational_manifest"
    else:
        world.authorize(manifest_changes=manifest_changes)
        code = "w5_heldout_operational_manifest_wire"
    with pytest.raises(ValueError, match=code):
        world.inputs()


def test_qualification_home_and_cohort_and_custody_drift_are_refused(tmp_path):
    from w5_heldout_qualification_owner import create_qualification_home

    home = create_qualification_home(tmp_path / "home")
    world = World(home.root / "w").authorize()
    with pytest.raises(ValueError, match="w5_heldout_qualification_home"):
        world.inputs()
    world = World(tmp_path / "w").authorize()
    with pytest.raises(ValueError, match="w5_heldout_non_operational_cohort"):
        world.inputs(expected_cohort=caller.NATIVE_QUALIFICATION_COHORT)
    with pytest.raises(ValueError, match="w5_heldout_operational_root_overlap"):
        world.inputs(outbox=world.ledger)
    (world.outbox / "stale.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_heldout_outbox_not_empty"):
        world.inputs()
    (world.outbox / "stale.json").unlink()
    world.authorization.chmod(0o755)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        world.inputs()
    world.authorization.chmod(0o700)
    inputs = world.inputs()
    world.authorization.chmod(0o750)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        world.run(inputs)
    assert world.events == ["provisioning-verified"] and not world.spent()


def test_entrypoint_has_no_interruption_switch_and_refuses_before_spending(tmp_path, capsys):
    options = {option for action in entry.build_parser()._actions for option in action.option_strings}
    assert options == {
        "-h", "--help", "--authorization-dir", "--ledger", "--observation-outbox", "--runtime-envelope-sha256",
        "--review-receipt-sha256", "--review-result-sha256", "--activation-decision-sha256",
        "--launch-manifest-sha256", "--cohort-sha256", "--docker", "--docker-socket", "--wait-timeout",
        "--controller-timeout", "--reply-timeout",
    }
    world = World(tmp_path / "w").authorize()
    argv = ["--authorization-dir", str(world.authorization), "--ledger", str(world.ledger),
            "--observation-outbox", str(world.outbox), "--cohort-sha256", world.cohort,
            "--docker", "/fixture/docker", "--docker-socket", "/fixture/socket", "--wait-timeout", "1",
            "--controller-timeout", "1", "--reply-timeout", "1"]
    for key, value in world.digests.items():
        argv += ["--" + key.replace("_", "-") + "-sha256", value]
    with pytest.raises(SystemExit):
        entry.main([*argv, "--interrupt-after-reservation"])
    capsys.readouterr()
    with patch.object(entry, "checkout_source", lambda: world.source):
        assert entry.main(argv) == 1
    # The catalog publisher is bound now; without an operational role-program stager it still refuses pre-spend.
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_operational_role_programs_unavailable"
    assert not world.spent() and not any(world.outbox.iterdir())
    assert entry.refusal_code(ValueError(f"opened {tmp_path}")) == "w5_heldout_operational_diagnostic_valueerror"


OPERATIONAL_MODULES = ("run_w5_heldout_primary", "w5_heldout_operational_caller", "w5_heldout_operational_provisioner",
                       "w5_heldout_operational_provisioning", "w5_heldout_owner_measurement",
                       "w5_heldout_role_provision", "w5_heldout_role_staging", "w5_heldout_model_admission",
                       "w5_heldout_study_scope", "w5_study_publication_producer", "w5_study_publication_readers",
                       "w5_study_catalog_producer", "w5_heldout_catalog_publisher", "w5_heldout_publisher_child",
                       "w5_heldout_study_inputs", "w5_heldout_rank_disclosure", "w5_heldout_rank_plan")


def test_operational_modules_never_load_test_support_or_qualification_owners():
    for name in (module + ".py" for module in OPERATIONAL_MODULES):
        tree = ast.parse((TOOLS / name).read_text(encoding="utf-8"))
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        assert not any(module and ("test_support" in module or "qualification" in module) for module in imported)
    probe = ("import sys, " + ", ".join(OPERATIONAL_MODULES) + "; "
             "print(sorted(m for m in sys.modules if 'test_support' in m or 'native_qualification' in m "
             "or 'heldout_qualification' in m))")
    paths = [str(TOOLS), str(TOOLS.parent / "src" / "main" / "python")]
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True,
                            env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)}, cwd=TOOLS.parent)
    assert result.stdout.strip() == "[]"


def test_pinned_native_qualification_cohort_is_current():
    from w5_native_qualification_authority import native_qualification_commitment

    assert caller.NATIVE_QUALIFICATION_COHORT == digest_json(asdict(native_qualification_commitment()))
