"""Exercise the operational held-out caller's input loading, refusals and entrypoint; no Docker."""

import ast
from dataclasses import asdict, replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import RUNTIME_V1, World
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
import run_w5_heldout_primary as entry
from src.test.unit.python.tools.w5_rank_evidence_fixtures import provisioning_v5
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
    with pytest.raises(ValueError, match="w5_heldout_floor_qualification_cohort"):
        world.inputs(expected_cohort=caller.FLOOR_QUALIFICATION_COHORT_SHA256)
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
    world = World(tmp_path / "w")
    world.provisioning_record = provisioning_v5(world)
    world.authorize()
    argv = ["--authorization-dir", str(world.authorization), "--ledger", str(world.ledger),
            "--observation-outbox", str(world.outbox), "--cohort-sha256", world.cohort,
            "--docker", "/fixture/docker", "--docker-socket", "/fixture/socket", "--wait-timeout", "1",
            "--controller-timeout", "1", "--reply-timeout", "1"]
    for key, value in world.digests.items():
        argv += ["--" + key.replace("_", "-") + "-sha256", value]
    with pytest.raises(SystemExit):
        entry.main([*argv, "--interrupt-after-reservation"])
    capsys.readouterr()
    with patch.object(entry, "checkout_source", lambda _root: world.source):
        assert entry.main(argv) == 1
    # Before the spend the provisioner verifies the record's PostgreSQL archive against the ``oci_archive`` pin
    # (CALLER6), ahead of the role-program origins; this world's archive bytes are fabricated, so that refuses.
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_release_archive_digest"
    assert not world.spent() and not any(world.outbox.iterdir())
    assert entry.refusal_code(ValueError(f"opened {tmp_path}")) == "w5_heldout_operational_diagnostic_valueerror"


OPERATIONAL_MODULES = ("run_w5_heldout_primary", "w5_heldout_operational_caller", "w5_heldout_operational_provisioner",
                       "w5_heldout_operational_provisioning", "w5_heldout_owner_measurement",
                       "w5_heldout_role_provision", "w5_heldout_role_staging", "w5_heldout_model_admission",
                       "w5_heldout_study_scope", "w5_study_publication_producer", "w5_study_publication_readers",
                       "w5_study_catalog_producer", "w5_heldout_catalog_publisher", "w5_heldout_publisher_child",
                       "w5_heldout_study_inputs", "w5_heldout_rank_disclosure", "w5_heldout_rank_plan",
                       "w5_heldout_cohort_markers", "w5_heldout_publication_inputs", "w5_heldout_role_programs",
                       "w5_heldout_grade_disclosure", "w5_heldout_grade_plan", "w5_heldout_release_identity",
                       "w5_heldout_checkout_identity", "w5_rank_entry_render", "run_w5_heldout_successor",
                       "w5_heldout_successor_caller", "w5_heldout_successor_owner")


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
    import w5_heldout_cohort_markers as markers

    assert markers.NATIVE_QUALIFICATION_COHORT == digest_json(asdict(native_qualification_commitment()))
    assert caller.NATIVE_QUALIFICATION_COHORT is markers.NATIVE_QUALIFICATION_COHORT


def test_pinned_floor_qualification_cohort_is_current_and_refused_by_the_authority_check(tmp_path):
    """R7 ruling F5: the pin equals R7's floor cohort digest; directly built inputs refuse before any setup."""
    from w5_generated_floor_cohort import floor_qualification_commitment

    assert caller.FLOOR_QUALIFICATION_COHORT_SHA256 == digest_json(asdict(floor_qualification_commitment()))
    assert caller.FLOOR_QUALIFICATION_COHORT_SHA256 != caller.NATIVE_QUALIFICATION_COHORT
    world = World(tmp_path / "w").authorize()
    for cohort, code in ((caller.FLOOR_QUALIFICATION_COHORT_SHA256, "w5_heldout_floor_qualification_cohort"),
                         (caller.NATIVE_QUALIFICATION_COHORT, "w5_heldout_non_operational_cohort")):
        with pytest.raises(ValueError, match=code):
            caller.verify_operational_authority(replace(world.inputs(), expected_cohort=cohort), source=world.source)
    assert not world.events and not world.spent() and not any(world.outbox.iterdir())


def test_only_operational_modules_import_the_operational_caller():
    """Finding 4: the generated and qualification paths read the shared constants from the neutral module."""
    importers = set()
    for path in TOOLS.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        names |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        if "w5_heldout_operational_caller" in names:
            importers.add(path.stem)
    assert importers and importers <= set(OPERATIONAL_MODULES)
    assert not {"w5_generated_postgres_publication", "w5_heldout_qualification_owner"} & importers
    markers = ast.parse((TOOLS / "w5_heldout_cohort_markers.py").read_text(encoding="utf-8"))
    assert not any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(markers))


def test_a_v1_envelope_refuses_before_any_setup(tmp_path):
    world = World(tmp_path / "w", envelope_schema=RUNTIME_V1).authorize()
    with pytest.raises(ValueError, match="w5_heldout_operational_runtime_schema"):
        world.run()
    assert not world.events and not world.spent() and not any(world.outbox.iterdir())


def test_the_recipe_pin_is_compared_only_under_the_v1_schema(tmp_path):
    """F7: the shared reader keys the recipe check on the parsed schema, not on key presence."""
    from w5_heldout_reviewed_runtime import bind_reviewed_runtime

    for schema, refuses in ((RUNTIME_V1, True), ("cloe-w5-heldout-runtime-v2", False)):
        world = World(tmp_path / schema, envelope_schema=schema).authorize()
        reviewed = bind_reviewed_runtime(world.envelope, world.review, expected_cohort=world.cohort,
                                         source=world.source)
        assert reviewed.schema == schema and reviewed.pins_publication_recipe is refuses
        reviewed.verify_rank_witness(world.witness)
        other = replace(world.witness, publication_recipe_sha256="0" * 64)
        if refuses:
            with pytest.raises(ValueError, match="w5_reviewed_runtime:rank_witness_pins"):
                reviewed.verify_rank_witness(other)
        else:
            reviewed.verify_rank_witness(other)


def _provisioning(program: dict[str, str]) -> Any:
    return SimpleNamespace(publication_program=program)


def test_the_entrypoint_binds_the_checkout_map_only_at_the_envelope_pinned_digest(tmp_path):
    """CALLER6: the stager's map bytes come from this checkout and must hash to the program's map digest."""
    from w5_heldout_publication_inputs import ROLE_SOURCE_MAP

    program = {ROLE_SOURCE_MAP: hashlib.sha256((TOOLS.parent / ROLE_SOURCE_MAP).read_bytes()).hexdigest()}
    bound = entry.rank_source_inputs(_provisioning(program))
    assert (bound.repo, bound.map_sha256) == (entry.REPO_ROOT, program[ROLE_SOURCE_MAP])
    assert hashlib.sha256(bound.map_raw).hexdigest() == bound.map_sha256
    for changed in ({ROLE_SOURCE_MAP: "0" * 64}, {}):
        with pytest.raises(ValueError, match="w5_heldout_operational_rank_source_map"):
            entry.rank_source_inputs(_provisioning(changed))
    with pytest.raises(ValueError, match="w5_heldout_operational_rank_source_map"):
        entry.rank_source_inputs(_provisioning(program), tmp_path)


def test_checkout_source_refuses_a_dirty_or_unreadable_checkout(tmp_path):
    from w5_heldout_checkout_identity import checkout_source

    with pytest.raises(RuntimeError, match="w5_heldout_operational_source"):
        checkout_source(tmp_path)


@pytest.mark.parametrize("failure", [subprocess.TimeoutExpired("git", 30), FileNotFoundError("git"),
                                     b"\xff", b"1" * 40 + b"\n"])
def test_checkout_source_bounds_git_failures_and_drops_git_environment(tmp_path, monkeypatch, failure):
    import w5_heldout_checkout_identity as identity

    seen: list[dict[str, str]] = []
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")

    def run(argv, **kwargs):
        seen.append(kwargs["env"])
        if isinstance(failure, BaseException):
            raise failure
        out = b"" if "status" in argv else failure
        return SimpleNamespace(returncode=0, stdout=out)

    monkeypatch.setattr(identity.subprocess, "run", run)
    with pytest.raises(RuntimeError, match=r"\Aw5_heldout_operational_source\Z"):
        identity.checkout_source(tmp_path)
    assert seen and not any(key.startswith("GIT_") for env in seen for key in env)
