"""Compose the generated qualification inside the existing disposable Linux engine.

W5REC-R7: the bundle's ``cohort_sha256`` selects one of the two generated qualification cohorts. The below-floor
cohort requires ``qualification_expected_floor: true`` and the native cohort forbids it. An optional
``expected_measurement_sha256`` (bare hex) is carried into the issued rank plan. An expected floor excludes both a
failure point and an expected measurement, and a failure point excludes an expected measurement.
A non-complete rank terminal's witness record is written whole in the rank-terminal frame before this module
returns it; the startup's TERMINAL line then binds its digest and length.
"""

import os
import re
import sys
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from retrieval_public_text_sources import closure_identity
from retrieval_semantic_generator_artifacts import derive_offline_requirements
from retrieval_supplement_primitives import canonical_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_docker_role_engine import bind_role_engine
from w5_generated_guest_ownership import bind_generated_guest_owner_probe
from w5_generated_inner_daemon import owned_inner_engine
from w5_generated_inner_rehearsal import (
    GUEST_GID,
    GUEST_UID,
    INPUTS,
    OWNER_TOOLS,
    WORK,
    archive_pin,
    read_pin,
)
from w5_generated_owned_postgres_setup import PublisherRuntime
from w5_generated_rehearsal_fixture import prepare_native_qualification_fixture
from w5_heldout_role_staging import ReleaseInputs
from w5_generated_runtime_archive_load import load_native_pair, open_verified_archive
from w5_heldout_native_owner import HeldOutDatabasePlan
from w5_native_control_issuer import RoleProgram
from w5_native_model_runner import ModelInputPins
from w5_heldout_qualification_owner import (
    QUALIFICATION_FAILURE_POINTS,
    create_qualification_home,
    run_failure_point_qualification,
    run_heldout_qualification,
)
from w5_heldout_study_scope import StudyScopeCloser
from w5_native_qualification_authority import qualification_archives
from w5_native_qualification_owner import (
    PublicationObservation,
    QualificationApproval,
    QualificationScope,
)
from w5_native_qualification_stage_frames import write_rank_terminal_frame
from w5_postgres_archive_identity import archive_process_identity
from w5_rank_evidence_custody import RANK_EVIDENCE_TARGET

PHASE = "rc010-w5-native-qualification1"
_BARE = re.compile(r"[0-9a-f]{64}")
# The startup's runtime approval names this home's ledger and approvals; the operational caller refuses it.
QUALIFICATION_HOME = WORK / "qualification-home"
# The outer envelope's one writable bind; the supervisor copies the rank journal here before teardown.
RANK_EVIDENCE = Path(RANK_EVIDENCE_TARGET)


@dataclass(frozen=True, slots=True)
class InnerQualificationAuthority:
    bundle_sha256: str
    verify_start: Callable[[str], bool]
    confirm_preparation: Callable[[QualificationScope], bool]
    approve_runtime: Callable[[PublicationObservation], QualificationApproval]


def load_qualification_guest_programs(bundle):
    bootstrap = read_pin(OWNER_TOOLS, "w5_role_source_bootstrap.py", bundle["role_bootstrap_sha256"])
    aux = strict_json(read_pin(INPUTS / "guest/rank/controls", "rank-auxiliary.json", bundle["rank_auxiliary_sha256"]))
    require_match(aux["attempt_id"] == PHASE and aux["worker_source_closure"] == bundle["model_source_closure"],
                  "w5_qualification_guest_controls")
    programs, origins = {}, {}
    require_match(set(bundle["roles"]) == {"rank", "grade"}, "w5_qualification_capsule_roles")
    for role in ("rank", "grade"):
        pins = bundle["roles"][role]
        programs[role] = RoleProgram(bootstrap, digest_value(pins["source_manifest_sha256"]))
        origins[role] = {"origin": INPUTS / "guest" / role, "source_manifest_sha256": pins["source_manifest_sha256"],
                         "runtime_control_sha256": pins["runtime_receipt_sha256"],
                         "rank_auxiliary_sha256": bundle["rank_auxiliary_sha256"] if role == "rank" else None}
    return programs, origins


def expected_qualification(bundle, *, floor):
    """The bundle's expected measurement digest (or None) once its W5REC-R7 fields agree with the selected cohort."""
    expected_floor = bundle.get("qualification_expected_floor")
    measurement = bundle.get("expected_measurement_sha256")
    failure_point = bundle.get("qualification_failure_point")
    require_match(expected_floor in (None, True) and (expected_floor is True) is floor
                  and (measurement is None or (type(measurement) is str and _BARE.fullmatch(measurement) is not None))
                  and not (floor and (failure_point is not None or measurement is not None))
                  and not (failure_point is not None and measurement is not None), "w5_qualification_inner_expected")
    return measurement


def run_inner_qualification(*, authority, docker, dockerd, python, nsenter, psql, wait_timeout, controller_timeout):
    """Validate the generated bundle and reuse its exact retained SDK and database."""
    require_match(type(authority) is InnerQualificationAuthority, "w5_qualification_inner_authority")
    raw = read_pin(INPUTS, "bundle.json", authority.bundle_sha256)
    bundle = strict_json(raw)
    cohort = bundle.get("cohort_sha256") if type(bundle) is dict else None
    commitment, make_archives, floor = qualification_archives(cohort, code="w5_qualification_inner_scope")
    require_match(raw == canonical_bytes(bundle) and bundle["mode"] == "generated-native-qualification"
                  and bundle["attempt_id"] == PHASE and cohort == digest_json(asdict(commitment))
                  and bundle["native_platform"] == "linux/arm64" and bundle["slots"] == 72
                  and bundle["sealed_inputs_opened"] is False and "fixture_control" not in bundle,
                  "w5_qualification_inner_scope")
    # A reviewed failure-point selection is carried only by the approved bundle; absent, the run is unchanged.
    failure_point = bundle.get("qualification_failure_point")
    require_match(failure_point is None or failure_point in QUALIFICATION_FAILURE_POINTS,
                  "w5_qualification_inner_failure_point")
    expected_measurement = expected_qualification(bundle, floor=floor)
    require_match(authority.verify_start(sha256(raw).hexdigest()) is True, "w5_qualification_inner_start")
    require_match(WORK.resolve(strict=True) == WORK and WORK.is_mount() and WORK.stat().st_uid == os.geteuid()
                  and not any(WORK.iterdir()), "w5_qualification_inner_work")
    require_match(RANK_EVIDENCE.is_dir() and RANK_EVIDENCE.resolve(strict=True) == RANK_EVIDENCE
                  and RANK_EVIDENCE.is_mount() and not RANK_EVIDENCE.is_relative_to(WORK)
                  and not RANK_EVIDENCE.is_relative_to(INPUTS) and not any(RANK_EVIDENCE.iterdir()),
                  "w5_qualification_inner_rank_evidence")
    sdk, postgres = archive_pin("sdk.tar", bundle["child_sdk"]), archive_pin("postgres.tar", bundle["postgres"])
    postgres.validate()
    with ExitStack() as stack:
        archive = open_verified_archive(stack, postgres, readonly=True)
        postgres_uid, environment = archive_process_identity(archive, config_sha256=postgres.image_id, layers=postgres.layers)
    args = tuple(bundle["postgres_create_arguments"])
    require_match(sha256(canonical_bytes(args)).hexdigest() == bundle["postgres_create_sha256"],
                  "w5_qualification_inner_database_command")
    programs, capsules = load_qualification_guest_programs(bundle)
    worker = INPUTS / "worker"
    manifest = read_pin(worker, "worker-source-manifest.json", bundle["model_manifest_sha256"])
    model_bootstrap = read_pin(OWNER_TOOLS, "w5_model_worker_preimport.py", bundle["model_bootstrap_sha256"])
    ownership_probe = read_pin(OWNER_TOOLS, "w5_generated_guest_ownership_probe.py", bundle["ownership_probe_sha256"])
    artifact_profile = digest_value(bundle["model_artifact_profile_sha256"].removeprefix("sha256:"))
    closure = bundle["model_source_closure"]
    worker_source = digest_value(closure_identity("worker", closure).removeprefix("sha256:"))
    requirements = sha256(derive_offline_requirements().encode()).hexdigest()
    root = WORK / "qualification"
    root.mkdir(mode=0o700)
    fixture = prepare_native_qualification_fixture(
        root, owner_uid=GUEST_UID, owner_gid=GUEST_GID, capsules=capsules,
        worker_inputs={"worker_source": worker / "source", "manifest": manifest,
                       "manifest_sha256": bundle["model_manifest_sha256"], "artifacts": INPUTS / "artifacts",
                       "artifact_profile_sha256": artifact_profile, "requirements_sha256": requirements},
        make_archives=make_archives,
    )
    require_match(fixture.inputs.commitment == commitment, "w5_qualification_inner_scope")
    release = ReleaseInputs(postgres.archive_digest.removeprefix("sha256:"), bundle["release_wheel_sha256"],
                            worker_source, artifact_profile, requirements)
    pins = ModelInputPins(bundle["model_bootstrap_sha256"], bundle["model_manifest_sha256"], requirements, artifact_profile)
    publisher = PublisherRuntime(INPUTS / "publisher", bundle["publisher_source_sha256"], bundle["publisher_bootstrap_sha256"],
                                 python, nsenter, psql, 5439, postgres_uid)
    plan = HeldOutDatabasePlan(postgres.image_id, PHASE, args, bundle["postgres_create_sha256"], environment, 5439,
                               postgres_uid, sdk.image_id, GUEST_UID, GUEST_GID)
    catalog = digest_json({"schema": "cloe-w5-native-qualification-catalog-v1", "cohort": cohort, "scope": PHASE})
    source = bundle["candidate_commit"], bundle["candidate_tree"]
    with owned_inner_engine(docker=docker, dockerd=dockerd, diagnostic=WORK / "dockerd.log") as socket:
        load_native_pair(docker=docker, sdk=sdk, postgres=postgres)
        engine = bind_role_engine(docker, socket, verify_database=None, wait_timeout=wait_timeout, database_owner=True)
        measure = bind_generated_guest_owner_probe(docker=docker, socket=socket, probe=ownership_probe,
                                                   probe_sha256=bundle["ownership_probe_sha256"])
        close_scope = StudyScopeCloser(engine["inspect"], plan.postgres_port, postgres_uid)
        qualification = dict(
            approve_runtime=authority.approve_runtime, fixture=fixture, root=root, source=source,
            confirm_preparation=authority.confirm_preparation, database_plan=plan, engine=engine, publisher=publisher,
            catalog_identity=catalog, programs=programs, release=release, measure_guest_owners=measure,
            model_bootstrap=model_bootstrap, model_pins=pins, worker_source_closure=closure, attempt_id=PHASE,
            docker=docker, socket=socket, wait_timeout=wait_timeout, controller_timeout=controller_timeout,
            close_scope=close_scope, evidence_root=RANK_EVIDENCE, expected_measurement_sha256=expected_measurement,
        )
        home = create_qualification_home(QUALIFICATION_HOME)
        if failure_point is None:
            terminal = run_heldout_qualification(home=home, observer=None, **qualification)
            # W5REC-R7: a witness record reaches the host whole in this frame, before the startup's TERMINAL line.
            write_rank_terminal_frame(terminal, bundle_sha256=sha256(raw).hexdigest(), stream=sys.stdout.buffer)
            return terminal
        # The returned failure record replaces the terminal; the startup prints it whole in a failure terminal line.
        return run_failure_point_qualification(failure_point, home=home, image=sdk.image_id, phase=PHASE,
                                               **qualification)
