"""Exercise owner orchestration with an in-process disposable-engine fixture."""

from dataclasses import asdict, replace
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from hashlib import sha256
from retrieval_body_study_contracts import BodyStudyRefusal
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
from w5_docker_role_launcher import DatabaseAttachment
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_native_role_inspection import ROLE_MOUNTS, SHARED_RANK_GRADE_ROOTS
from w5_retirement_attachment_draft import Endpoint
from w5_retirement_runtime_authority_draft import endpoint_sha256
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template, role_command_template_sha256
from w5_native_model_runner import ModelInputPins
from w5_native_postgres_admission import LABEL, TEMPORARY_FILESYSTEMS
from w5_postgres_grade_transition import StudyDatabase
from w5_heldout_study_scope import ScopeClosure
import w5_heldout_native_owner as owner


def sha(raw):
    return sha256(raw).hexdigest()


def test_owner_binds_independent_approvals_before_guest_dispatch(tmp_path):
    events = []
    command = ("--pull", "never", "--platform", "linux/arm64", "sha256:" + "1" * 64, "-c", "fixture")
    plan = owner.HeldOutDatabasePlan(
        command[-3], "generated-owner", command, sha(canonical_bytes(command)), (),
        5432, 500, "sha256:" + "2" * 64, 1000, 1000,
    )
    database = DatabaseAttachment("a" * 64, plan.image, plan.phase, plan.command[-2:], ())
    cohort = digest_bytes(b"generated cohort")
    source = ("1" * 40, "2" * 40)
    commitment = InputCommitment("generated-owner", *("3" * 64,) * 4)
    catalog = digest_bytes(b"generated catalog")
    bootstrap = b"generated role bootstrap"
    rank_source = "4" * 64
    template = role_command_template(
        role="rank", bootstrap=bootstrap, bootstrap_sha256=sha(bootstrap),
        source_sha256="sha256:" + rank_source, policy_sha256="5" * 64,
        mode="held_out", credential="generated-pass",
    )
    witness = MatchedRuntimeWitness(
        rank_source, role_command_template_sha256(template), "6" * 64, "7" * 64,
        "8" * 64, "9" * 64, "a" * 64,
    )
    split = SplitRuntimeAuthority(
        PostgresAuthority("b" * 64, "fixture_rank"), PostgresAuthority("c" * 64, "fixture_grade"), "d" * 64,
    )
    pins = {
        "protocol": "sha256:" + "e" * 64,
        "input_commitment": digest_json(asdict(commitment)),
        "rank_source": "sha256:" + rank_source,
        "grade_source": "sha256:" + "f" * 64,
        "rank_command_shape": reviewed_command_shape_sha256(template, "rank"),
        "grade_command_shape": "sha256:" + "1" * 64,
        "release_wheel": "sha256:" + split.release_artifact_sha256,
        "oci_archive": "sha256:" + witness.runtime_archive_sha256,
        "model": "sha256:" + witness.artifact_profile_sha256,
        "model_bootstrap": "sha256:" + "2" * 64,
        "model_requirements": "sha256:" + witness.requirements_sha256,
        "model_source_manifest": "sha256:" + "3" * 64,
        "worker_closure": "sha256:" + witness.worker_source_sha256,
        "publication_recipe": "sha256:" + witness.publication_recipe_sha256,
        "owner_plan": digest_json(asdict(plan)),
    }
    envelope_raw = canonical_bytes({
        "schema": "cloe-w5-heldout-runtime-v1", "commit": source[0], "tree": source[1],
        "cohort_sha256": cohort, "pins": pins,
    })
    review_raw = canonical_bytes({
        "schema": "cloe-w5-heldout-runtime-review-v1", "runtime_envelope_sha256": digest_bytes(envelope_raw),
        "review_result_sha256": digest_bytes(b"fixture review result"), "verdict": "pass",
    })
    route = StudyDatabase("fixture", "fixture_admin", 160015)
    endpoint = Endpoint(database.identity(), 140, 1, (1, 2, plan.postgres_uid, 4))
    live_endpoint = endpoint
    mounts: dict[str, dict[str, Path]] = {}
    for role, (readable, writable) in ROLE_MOUNTS.items():
        mounts[role] = {}
        for target in readable | writable:
            directory = "shared" if role in ("rank", "grade") and target in SHARED_RANK_GRADE_ROOTS else role
            path = tmp_path / directory / target.removeprefix("/")
            path.mkdir(parents=True, exist_ok=True)
            mounts[role][target] = path
    fixture_root: Path | None = None
    approval_root: Path | None = None
    row: dict[str, Any] = {}

    def ready(current):
        assert current == database
        events.append("database-ready")

    def create_database(argv):
        assert fixture_root is not None and len(tuple(fixture_root.iterdir())) == 1
        assert not row and argv[0] == "--name" and argv[2:4] == ("--label", f"{LABEL}={plan.phase}")
        assert argv[4:] == plan.command
        row.update({
            "Id": database.identifier, "Image": plan.image, "Name": "/" + argv[1], "RestartCount": 0,
            "Config": {"User": "postgres", "Entrypoint": ["/bin/sh"], "Cmd": list(database.command),
                       "Env": [], "Labels": {LABEL: plan.phase}},
            "HostConfig": {
                "NetworkMode": "none", "PortBindings": {}, "PublishAllPorts": False,
                "ReadonlyRootfs": True, "Privileged": False, "CapDrop": ["ALL"],
                "SecurityOpt": ["no-new-privileges=true"],
                "Tmpfs": {target: ",".join(sorted(options)) for target, options in TEMPORARY_FILESYSTEMS.items()},
                "AutoRemove": False, "RestartPolicy": {"Name": "no"},
            },
            "NetworkSettings": {"Ports": {}, "Networks": {}}, "Mounts": [],
            "State": {"Status": "created", "Running": False, "Pid": 0,
                      "ExitCode": 0, "Dead": False, "Error": "", "OOMKilled": False},
        })
        events.append("database-created")
        return database.identifier

    def inspect(identifier):
        assert identifier == database.identifier and row
        return deepcopy(row)

    def start(identifier):
        assert inspect(identifier)["State"]["Status"] == "created"
        row["State"].update(Status="running", Running=True, Pid=140)
        events.append("database-started")

    def stop(identifier):
        assert inspect(identifier)["State"]["Status"] == "running"
        row["State"].update(Status="exited", Running=False, Pid=0)
        events.append("database-stopped")

    def remove(identifier):
        assert inspect(identifier)["State"]["Status"] == "exited"
        row.clear()
        events.append("database-removed")

    engine = dict(create_database=create_database, inspect=inspect, start=start, stop=stop, remove=remove,
                  wait=lambda identifier: inspect(identifier)["State"]["ExitCode"],
                  census=lambda: {database.identifier} if row else set())

    ranked = []

    def provision(prepared, current):
        events.append("rank-offer")
        assert current == database
        rank = MatchedLaunchPlan(
            commitment, "held_out", prepared.activation.decision_sha256.removeprefix("sha256:"),
            pins["protocol"].removeprefix("sha256:"), witness, (1, 2), (1, 3), (1, 4), (1, 5), split_runtime=split,
        )
        ranked.append(rank)
        return owner.HeldOutRankOffer(
            route, mounts, canonical_bytes(asdict(rank)), template, commitment, witness, catalog,
        )

    def observe(current, *, inspect, port, postgres_uid):
        assert current == database and port == plan.postgres_port and postgres_uid == plan.postgres_uid
        assert inspect(current.identifier)["State"]["Running"] is True
        events.append("observe-endpoint")
        return live_endpoint

    def approve(observation):
        events.append("approve-rank")
        rank = ranked[-1]
        assert canonical_bytes(asdict(rank)) == observation.rank_raw and observation.endpoint == endpoint
        assert observation.database_route == route and observation.catalog_identity == catalog
        assert len(observation.guest_backings) == sum(len(paths) for paths in mounts.values())
        scope = canonical_bytes({
            "schema": "cloe-w5-retirement-scope-v1", "launch_sha256": rank.identity(),
            "attachment_sha256": endpoint.attachment_sha256, "catalog_identity": catalog, **asdict(route),
        })
        retirement = canonical_bytes({
            "schema": "cloe-w5-retirement-runtime-v1", "scope_sha256": sha(scope),
            "endpoint_sha256": endpoint_sha256(endpoint),
        })
        assert approval_root is not None
        (approval_root / "retirement-runtime.json").write_bytes(retirement)
        (approval_root / "retirement-scope.json").write_bytes(scope)
        return owner.HeldOutApprovalPins(rank.identity(), sha(retirement))

    def bind(prepared, lease):
        events.append("bind-approved-controls")
        assert lease.database == database and lease.rank_plan == ranked[-1]

        def noop(*_, **__):
            return None

        return owner.HeldOutGuestControls(
            sha(bootstrap), b"generated bootstrap", ModelInputPins(*("5" * 64,) * 4),
            {}, "fixture", noop, noop, noop, noop, "7" * 64, (1000, 1),
        )

    def run_guests(**kwargs):
        assert kwargs["prepared_primary"].activation.cohort_sha256 == cohort
        assert kwargs["retirement_runtime"].endpoint == endpoint
        with kwargs["owned_runtime"] as lease:
            assert lease.database == database
            assert lease.rank_approval_sha256 == ranked[-1].identity()
        events.append("dispatch-bound-guests")
        return b"generated terminal"

    def close_scope(current):
        assert current == database and row["State"]["Running"] is True
        events.append("scope-closed")
        return ScopeClosure(True, True, False, True)

    def refuse_approval(*_):
        events.append("refuse-rank-approval")
        raise ValueError("generated rank approval refusal")

    def arguments(ledger, authorize):
        nonlocal approval_root
        approval_root = ledger.with_name(ledger.name + "-approvals")
        approval_root.mkdir(mode=0o700, exist_ok=True)
        info = ledger.stat()
        raw = canonical_bytes({
            "schema": "cloe-w5-heldout-primary-activation-v1",
            "runtime_envelope_sha256": digest_bytes(envelope_raw), "review_receipt_sha256": digest_bytes(review_raw),
            "cohort_sha256": cohort, "ledger_device": info.st_dev, "ledger_inode": info.st_ino,
            "max_attempts": 1,
        })
        return dict(
            ledger=ledger, decision_raw=raw, expected_decision=digest_bytes(raw), runtime_envelope=envelope_raw,
            review_receipt=review_raw, review_result=b"fixture review result",
            expected_cohort=cohort, source=source,
            database_plan=plan, engine=engine, await_database_ready=ready, provision_rank=provision,
            approval_root=approval_root, approve_rank=authorize, bind_guest_controls=bind, close_scope=close_scope,
            docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), wait_timeout=1, controller_timeout=1,
        )

    with (
        patch.object(owner, "run_docker_native_study", run_guests),
        patch.object(owner, "observe_endpoint", observe),
    ):
        root = tmp_path
        fixture_root = root / "first"
        fixture_root.mkdir(mode=0o700)
        try:
            owner.run_heldout_primary_owner(**(arguments(fixture_root, approve) | {
                "database_plan": replace(plan, postgres_uid=501),
            }))
        except ValueError as error:
            assert "w5_heldout_owner_plan" in str(error)
        else:
            raise AssertionError("Accepted alternate owner plan")
        try:
            owner.run_heldout_primary_owner(**(arguments(fixture_root, approve) | {"review_result": b"substitute result"}))
        except ValueError as error:
            assert "w5_heldout_owner_review_artifact" in str(error)
        else:
            raise AssertionError("Accepted alternate review artifact")
        assert not events and not list(fixture_root.iterdir())
        assert owner.run_heldout_primary_owner(**arguments(fixture_root, approve)) == b"generated terminal"
        assert events == ["database-created", "database-started", "database-ready", "rank-offer",
                          "observe-endpoint", "approve-rank", "observe-endpoint", "bind-approved-controls",
                          "dispatch-bound-guests", "scope-closed", "database-stopped", "database-removed"]
        assert not row
        fixture_root = root / "second"
        fixture_root.mkdir(mode=0o700)
        events.clear()
        try:
            owner.run_heldout_primary_owner(**arguments(fixture_root, refuse_approval))
        except ValueError as error:
            assert str(error) == "generated rank approval refusal"
        else:
            raise AssertionError("Accepted a stage approval refusal")
        assert events == ["database-created", "database-started", "database-ready", "rank-offer",
                          "observe-endpoint", "refuse-rank-approval",
                          "scope-closed", "database-stopped", "database-removed"]
        assert not row
        assert len(tuple(fixture_root.iterdir())) == 1

        fixture_root = root / "wrong-retirement"
        fixture_root.mkdir(mode=0o700)
        events.clear()

        def wrong_retirement(*args):
            return replace(approve(*args), retirement_sha256="0" * 64)

        try:
            owner.run_heldout_primary_owner(**arguments(fixture_root, wrong_retirement))
        except BodyStudyRefusal as error:
            assert "member_digest_mismatch" in str(error)
        else:
            raise AssertionError("Accepted an altered retirement approval")
        assert events == ["database-created", "database-started", "database-ready", "rank-offer",
                          "observe-endpoint", "approve-rank",
                          "scope-closed", "database-stopped", "database-removed"]
        assert not row

        fixture_root = root / "drifted-endpoint"
        fixture_root.mkdir(mode=0o700)
        events.clear()

        def approve_then_drift(*args):
            nonlocal live_endpoint
            approval = approve(*args)
            live_endpoint = replace(endpoint, process_start=2)
            return approval

        try:
            owner.run_heldout_primary_owner(**arguments(fixture_root, approve_then_drift))
        except ValueError as error:
            assert "w5_retirement_attachment_drift" in str(error)
        else:
            raise AssertionError("Accepted a database endpoint change after approval")
        assert events == ["database-created", "database-started", "database-ready", "rank-offer",
                          "observe-endpoint", "approve-rank", "observe-endpoint",
                          "scope-closed", "database-stopped", "database-removed"]
        assert not row

        fixture_root = root / "nested-approval"
        fixture_root.mkdir(mode=0o700)
        nested = mounts["grade"]["/controls"] / "authority"
        nested.mkdir(mode=0o700)
        events.clear()
        try:
            owner.run_heldout_primary_owner(**(arguments(fixture_root, approve) | {"approval_root": nested}))
        except ValueError as error:
            assert "w5_authority_guest_overlap" in str(error)
        else:
            raise AssertionError("Accepted a guest-mounted authority backing")
        assert events == ["database-created", "database-started", "database-ready", "rank-offer",
                          "scope-closed", "database-stopped", "database-removed"]
        assert not row

        fixture_root = root / "preflight"
        fixture_root.mkdir(mode=0o700)
        candidate = arguments(fixture_root, approve)
        events.clear()
        assert approval_root is not None
        approval_root.chmod(0o755)
        with pytest.raises(ValueError, match="w5_authority_root_mode"):
            owner.run_heldout_primary_owner(**candidate)
        approval_root.chmod(0o700)
        with pytest.raises(ValueError, match="w5_authority_ledger_overlap"):
            owner.run_heldout_primary_owner(**(candidate | {"approval_root": fixture_root}))
        assert not events and not list(fixture_root.iterdir())

        fixture_root = root / "guest-drift"
        fixture_root.mkdir(mode=0o700)
        events.clear()
        live_endpoint = endpoint
        grader = mounts["grade"]["/grader"]

        def approve_then_replace_backing(observation):
            approval = approve(observation)
            grader.rename(grader.with_name("original-grader"))
            grader.mkdir(mode=0o700)
            return approval

        with pytest.raises(ValueError, match="w5_heldout_owner_authority_drift"):
            owner.run_heldout_primary_owner(**arguments(fixture_root, approve_then_replace_backing))
        assert events == ["database-created", "database-started", "database-ready", "rank-offer",
                          "observe-endpoint", "approve-rank", "scope-closed", "database-stopped", "database-removed"]
        assert not row
