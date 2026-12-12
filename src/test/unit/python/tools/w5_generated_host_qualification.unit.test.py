"""Regression tests for generated supervisor receipts and creation custody."""

from functools import partial
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import w5_generated_rehearsal_grant as generated_grant
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import canonical_bytes
from w5_generated_host_launch import launch_generated_supervisor
from w5_generated_supervisor_lifecycle import (
    REFUSAL,
    TERMINAL,
    failure_reason,
    reconcile_created_supervisor,
    verify_terminal,
)

BUNDLE = "1" * 64
GRANT = "2" * 64
IDENTIFIER = "3" * 64
NAME = "cloe-w5-supervisor-" + "4" * 32
IMAGE = "sha256:" + "5" * 64
DOCUMENT = {"schema": TERMINAL, "bundle_sha256": BUNDLE, "terminal_sha256": "6" * 64, "terminal_bytes": 17}


def frame(document: dict) -> bytes:
    return json.dumps(document).encode() + b"\n"


def test_supervisor_accepts_one_bound_terminal() -> None:
    assert verify_terminal(frame(DOCUMENT), BUNDLE) == DOCUMENT


@pytest.mark.parametrize("bad", (
    b'{"bundle_sha256":"unbound",' + frame(DOCUMENT)[1:],
    frame(DOCUMENT | {"terminal_sha256": 123}),
    frame(DOCUMENT | {"terminal_bytes": True}),
    frame(DOCUMENT | {"unexpected": None}),
    frame(DOCUMENT) * 2,
))
def test_supervisor_refuses_ambiguous_or_invalid_terminal(bad: bytes) -> None:
    with pytest.raises(ValueError):
        verify_terminal(bad, BUNDLE)


def test_refusal_logs_with_conflicting_codes_are_ignored() -> None:
    raw = frame({"schema": REFUSAL, "reason": "matched_input:w5_fixture"})
    logs = Mock(return_value=raw)
    assert failure_reason({"logs": logs}, IDENTIFIER) == "matched_input:w5_fixture"
    logs.return_value = b'{"reason":"RuntimeError",' + raw[1:]
    assert failure_reason({"logs": logs}, IDENTIFIER) is None


def test_create_recovery_refuses_ambiguous_census() -> None:
    inspect = Mock()
    remove = Mock()
    engine = {"census": lambda: {IDENTIFIER, "7" * 64}, "inspect": inspect, "remove_force": remove}
    with pytest.raises(RuntimeError, match="create recovery census"):
        reconcile_created_supervisor(engine, name=NAME, image=IMAGE, inputs={}, bundle_sha256=BUNDLE, grant_sha256=GRANT)
    inspect.assert_not_called()
    remove.assert_not_called()


def test_the_retired_rehearsal_launcher_refuses_before_touching_the_filesystem(tmp_path: Path) -> None:
    missing = tmp_path / "absent"
    with pytest.raises(ValueError, match="matched_input:w5_generated_host_launch_retired$"):
        launch_generated_supervisor(missing, {}, docker=Path("/unused"), review_path=missing / "review.json",
            review_sha256=BUNDLE, bundle_sha256=BUNDLE, grant_sha256=GRANT)
    assert not missing.exists() and list(tmp_path.iterdir()) == []


def _rehearsal_bundle() -> dict:
    return {
        "model_source_closure": {"reader.py": "sha256:" + "8" * 64},
        "postgres": {"archive_sha256": "sha256:" + "9" * 64},
        "roles": {"rank": {"source_manifest_sha256": "a" * 64}},
        "model_artifact_profile_sha256": "sha256:" + "b" * 64,
    }


def _rehearsal_grant(*, interrupt: bool) -> dict:
    starts = dict(generated_grant.APPROVED_STARTS)
    if interrupt:
        starts.update(model=0, grade=0)
    return {
        "schema": generated_grant.SCHEMA,
        "phase": generated_grant.PHASE,
        "mode": "synthetic",
        "bundle_sha256": BUNDLE,
        "protocol_sha256": "c" * 64,
        "operator_decision_sha256": "d" * 64,
        "maximum_starts": starts,
    }


@pytest.mark.parametrize(
    ("flag", "interrupt", "mode", "refusal"),
    (
        (None, True, "synthetic", "w5_generated_grant_scope"),
        ("rank_after_reservation", False, "synthetic", "w5_generated_grant_scope"),
        ("rank_before_reservation", True, "synthetic", "w5_generated_grant_fixture_control"),
        ("rank_after_reservation", True, "held_out", "w5_generated_grant_scope"),
    ),
)
def test_generated_grant_refuses_mixed_interruption_scope(
    tmp_path: Path, flag: str | None, interrupt: bool, mode: str, refusal: str,
) -> None:
    bundle = _rehearsal_bundle()
    if flag is not None:
        bundle["fixture_control"] = flag
    grant = _rehearsal_grant(interrupt=interrupt) | {"mode": mode}
    with pytest.raises(ValueError, match=refusal):
        generated_grant.bind_grant(
            canonical_bytes(grant), bundle=bundle, bundle_sha256=BUNDLE, backings=tmp_path,
        )


@pytest.mark.parametrize("interrupt", (False, True))
def test_generated_grant_preserves_success_and_rank_only_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupt: bool,
) -> None:
    bundle = _rehearsal_bundle()
    if interrupt:
        bundle["fixture_control"] = "rank_after_reservation"
    grant = _rehearsal_grant(interrupt=interrupt)
    observed = SimpleNamespace(
        protocol_sha256=grant["protocol_sha256"],
        operator_decision_sha256=grant["operator_decision_sha256"],
        split_runtime=SimpleNamespace(
            rank=SimpleNamespace(login=generated_grant.RANK_LOGIN),
            grade=SimpleNamespace(login=generated_grant.GRADE_LOGIN),
        ),
        runtime=SimpleNamespace(
            source_sha256=bundle["roles"]["rank"]["source_manifest_sha256"],
            runtime_archive_sha256=bundle["postgres"]["archive_sha256"].removeprefix("sha256:"),
            worker_source_sha256=closure_identity("worker", bundle["model_source_closure"]).removeprefix("sha256:"),
            artifact_profile_sha256=bundle["model_artifact_profile_sha256"].removeprefix("sha256:"),
        ),
    )
    read_plan = Mock(return_value=observed)
    monkeypatch.setattr(generated_grant, "read_ranking_plan", read_plan)
    authority = generated_grant.bind_grant(
        canonical_bytes(grant), bundle=bundle, bundle_sha256=BUNDLE, backings=tmp_path,
    )
    assert authority.verify_start(BUNDLE)
    with pytest.raises(ValueError, match="w5_generated_grant_start"):
        authority.verify_start(BUNDLE)
    assert authority.approve_rank(GRANT, IDENTIFIER) == GRANT
    read_plan.assert_called_once_with(
        tmp_path / "rank-controls", expected_plan_sha256=GRANT, mode="synthetic",
    )
    if interrupt:
        with pytest.raises(ValueError, match="w5_generated_grant_model_order"):
            authority.approve_model(GRANT, IMAGE)
        with pytest.raises(ValueError, match="w5_generated_grant_grade_order"):
            authority.approve_grade(GRANT, IDENTIFIER, IDENTIFIER)
    else:
        assert authority.approve_model(GRANT, IMAGE)


def test_native_qualification_inputs_remain_separate(tmp_path: Path) -> None:
    from dataclasses import replace
    import os

    from retrieval_w5_matched_design import DRY_COHORT
    from retrieval_w5_matched_grade_process import GRADE_MEMBER
    from retrieval_w5_matched_launch import EVALUATOR_MEMBER
    from w5_generated_role_roots import allocate_generated_role_roots
    from w5_generated_study_inputs import stage_generated_study_inputs, stage_native_qualification_study_inputs
    from w5_native_qualification_authority import native_qualification_commitment, require_native_qualification_commitment
    from w5_native_role_inspection import check_role_backings

    def materialize(name, stage):
        location = tmp_path / name
        location.mkdir(mode=0o700)
        roles, captured = location / "roles", location / "captured"
        for path in (roles, captured):
            path.mkdir(mode=0o700)
        owner = {"guest_uid": os.getuid(), "guest_gid": os.getgid()}
        mounts = allocate_generated_role_roots(roles, **owner)
        inputs, _, bindings, policy, _ = stage(mounts=mounts, captured=captured, **owner)
        check_role_backings(**mounts)
        assert set(bindings.values()) == policy.selected_binding_ids
        assert {file.name for file in mounts["rank"]["/evaluator"].iterdir()} == {EVALUATOR_MEMBER}
        assert {file.name for file in mounts["grade"]["/grader"].iterdir()} == {GRADE_MEMBER}
        assert all((captured / item.binding / item.path).read_bytes() == item.content for item in inputs.files)
        return inputs

    original = materialize("dry", stage_generated_study_inputs)
    qualified = materialize("qualification", stage_native_qualification_study_inputs)
    assert original.commitment.cohort == DRY_COHORT
    assert qualified.commitment == native_qualification_commitment()
    assert len(qualified.slots) == 72 and len(qualified.files) == 24
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        require_native_qualification_commitment(replace(qualified.commitment, frame_sha256="0" * 64))
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        require_native_qualification_commitment(original.commitment)


def test_native_qualification_publisher_refuses_dry_and_substituted_plans(tmp_path: Path, monkeypatch) -> None:
    from dataclasses import replace
    from hashlib import sha256
    import os

    import w5_generated_postgres_child as child
    import w5_generated_postgres_publication as publication
    from w5_generated_postgres_bootstrap import GeneratedCredentials
    from w5_generated_role_roots import allocate_generated_role_roots
    from w5_generated_study_inputs import stage_native_qualification_study_inputs
    from w5_owned_postgres_network import OwnedNetwork

    root = tmp_path.resolve()
    root.chmod(0o700)
    backings, captured = root / "backings", root / "captured"
    for path in (backings, captured):
        path.mkdir(mode=0o700)
    owner = {"guest_uid": os.getuid(), "guest_gid": os.getgid()}
    mounts = allocate_generated_role_roots(backings, **owner)
    inputs, *_ = stage_native_qualification_study_inputs(mounts=mounts, captured=captured, **owner)
    fixture = SimpleNamespace(inputs=inputs, postgres_home=root / "postgres-publisher", mounts=mounts,
                              credentials=GeneratedCredentials("1" * 48, "2" * 48, "3" * 48))
    psql, catalog_identity = Path("/generated/psql"), "sha256:" + "a" * 64
    with pytest.raises(ValueError, match="w5_pg_publisher_child_cohort"):
        child.stage_generated_publisher(root, fixture, psql=psql, catalog_identity=catalog_identity)
    bad = replace(inputs, commitment=replace(inputs.commitment, frame_sha256="0" * 64))
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        child.stage_native_qualification_publisher(root, SimpleNamespace(inputs=bad), psql=psql, catalog_identity=catalog_identity)
    assert not (root / child.PASS_NAME).exists() and not (root / child.PLAN_NAME).exists()

    passfile, plan_pin = child.stage_native_qualification_publisher(root, fixture, psql=psql, catalog_identity=catalog_identity)
    for name in tuple(os.environ):
        if name.startswith("PG"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("PGPASSFILE", str(passfile))
    monkeypatch.setattr(OwnedNetwork, "matches_current", lambda *_: True)
    publish = Mock(return_value="generated publication")
    monkeypatch.setattr(publication, "_prepare_generated_publication", publish)
    monkeypatch.setattr(child, "publish_generated_postgres_result", lambda value, output: value)
    network = OwnedNetwork(10, 1, 2)
    with pytest.raises(ValueError, match="w5_pg_publisher_child_plan"):
        child.run_generated_publisher_child(root, plan_pin, network)
    assert child.run_native_qualification_publisher_child(root, plan_pin, network) == "generated publication"

    path = root / child.PLAN_NAME
    wire = json.loads(path.read_bytes())
    wire["input_commitment"]["frame_sha256"] = "0" * 64
    changed = canonical_bytes(wire)
    path.write_bytes(changed)
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        child.run_native_qualification_publisher_child(root, sha256(changed).hexdigest(), network)
    assert publish.call_count == 1

    # A plan-write refusal happens before credential publication.
    (root / child.REPORT_DIR).rmdir()
    passfile.unlink()
    with pytest.raises(ValueError, match="io:destination_exists"):
        child.stage_native_qualification_publisher(root, fixture, psql=psql, catalog_identity=catalog_identity)
    assert not passfile.exists()


def test_qualification_setup_checks_bootstrap_and_retires_publisher(tmp_path: Path, monkeypatch) -> None:
    from contextlib import nullcontext
    from dataclasses import replace
    from hashlib import sha256

    import w5_generated_owned_postgres_setup as setup
    import w5_native_qualification_publisher_bootstrap as bootstrap
    from w5_native_qualification_authority import native_qualification_commitment
    from w5_native_qualification_publisher_entry import main as entry

    capsule = tmp_path / "capsule"
    source = capsule / "source"
    (source / "tools").mkdir(parents=True)
    program = Path(bootstrap.__file__).read_bytes()
    member = Path(entry.__code__.co_filename).read_bytes()
    command = capsule / "bootstrap.py"
    command.write_bytes(program)
    entrypoint = source / bootstrap.ENTRY
    entrypoint.write_bytes(member)
    inventory = canonical_bytes({bootstrap.ENTRY: sha256(member).hexdigest()})
    (capsule / "source-manifest.json").write_bytes(inventory)
    runtime = setup.PublisherRuntime(
        capsule, sha256(inventory).hexdigest(), sha256(program).hexdigest(),
        Path("/fixture/python"), Path("/fixture/nsenter"), Path("/fixture/psql"), setup.PORT, 999,
    )
    commitment = native_qualification_commitment()
    fixture = SimpleNamespace(inputs=SimpleNamespace(commitment=commitment), credentials=object())
    owned = {"fixture": fixture, "root": tmp_path, "database": object(), "inspect": Mock()}
    catalog_identity = "sha256:" + "a" * 64
    prepare = partial(setup.prepare_owned_native_qualification_postgres, **owned, publisher=runtime,
                      catalog_identity=catalog_identity)
    events = []
    passfile = tmp_path / "publisher.pass"

    def stage(*args, **kwargs):
        assert (args[0], args[1]) == (tmp_path, fixture)
        passfile.write_bytes(b"test-only passfile")
        events.append("stage")
        return passfile, "1" * 64

    def launch(**kwargs):
        argv = kwargs["command"]
        assert argv[4].encode() == program and argv[-2:] == (runtime.manifest_sha256, "1" * 64)
        assert kwargs["command_sha256"] == sha256(canonical_bytes(argv)).hexdigest()
        assert kwargs["passfile"].is_file()
        events.append("launch")

    supervisor = Mock(return_value=(lambda: nullcontext(object()), lambda *_: True))
    monkeypatch.setattr(setup, "bind_postgres_supervision", supervisor)
    monkeypatch.setattr(setup, "verify_admin_route", Mock())
    monkeypatch.setattr(setup, "prepare_generated_postgres", Mock(return_value="study"))
    monkeypatch.setattr(setup, "stage_native_qualification_publisher", stage)
    monkeypatch.setattr(setup, "run_generated_postgres_publisher", launch)
    monkeypatch.setattr(setup, "retire_generated_publisher", lambda *_, **__: events.append("retire"))
    monkeypatch.setattr(setup, "admit_generated_rank", lambda *_, **__: events.append("admit"))
    monkeypatch.setattr(setup, "bind_generated_publication_controls", Mock(return_value="controls"))

    command.write_bytes(b"alternate bootstrap")
    revised = replace(runtime, bootstrap_sha256=sha256(command.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="w5_qualification_publisher_bootstrap"):
        prepare(publisher=revised)
    command.write_bytes(program)
    entrypoint.write_bytes(b"changed entry")
    with pytest.raises(ValueError, match="w5_publisher_capsule_digest"):
        prepare()
    supervisor.assert_not_called()

    entrypoint.write_bytes(member)
    receipt = tmp_path / setup.REPORT_DIR
    receipt.mkdir()
    (receipt / "publisher-result.json").write_bytes(b"{}")
    study, controls, admit = prepare()
    assert (study, controls) == ("study", "controls")
    assert not passfile.exists()
    admit()
    assert events == ["stage", "launch", "retire", "admit"]
