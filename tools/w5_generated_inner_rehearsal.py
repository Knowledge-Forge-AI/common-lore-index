"""Wire the frozen generated rehearsal inputs inside the disposable supervisor."""

from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
from typing import Callable

from retrieval_body_study_files import read_member
from retrieval_public_text_sources import closure_identity
from retrieval_semantic_generator_artifacts import derive_offline_requirements
from retrieval_supplement_primitives import canonical_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_docker_role_engine import bind_role_engine
from w5_generated_guest_ownership import bind_generated_guest_owner_probe
from w5_generated_inner_daemon import owned_inner_engine
from w5_generated_model_admission import bind_generated_model_admission
from w5_generated_owned_postgres_setup import PublisherRuntime
from w5_generated_rehearsal_fixture import prepare_generated_rehearsal_fixture
from w5_generated_rehearsal_owner import RehearsalDockerd, run_generated_rehearsal
from w5_generated_role_staging import ReleaseInputs
from w5_generated_runtime_archive_load import ArchivePin, load_native_pair, open_verified_archive
from w5_native_control_issuer import RoleProgram
from w5_native_model_runner import ModelInputPins
from w5_postgres_archive_identity import archive_process_identity


INPUTS = Path("/inputs")
WORK = Path("/work")
OWNER_TOOLS = INPUTS / "owner/source/tools"
PHASE = "rc010-w5-generated-execution1"
GUEST_UID = GUEST_GID = 1000


@dataclass(frozen=True, slots=True)
class RehearsalAuthority:
    bundle_sha256: str
    protocol_sha256: str
    decision_sha256: str
    verify_start: Callable[[str], bool]
    approve_rank: Callable[[str, str], str]
    approve_model: Callable[[str, str], bool]
    approve_grade: Callable[[str, str, str], str]


def read_pin(root, member, digest, *, maximum=65536):
    require_match(root.resolve(strict=True) == root and os.statvfs(root).f_flag & os.ST_RDONLY != 0,
                  "w5_generated_native_readonly_input")
    return read_member(root, member, max_bytes=maximum, expected_sha256="sha256:" + digest_value(digest))


def archive_pin(filename, source):
    return ArchivePin(INPUTS / filename, source["archive_bytes"], source["archive_sha256"],
                      source["config"], tuple(source["rootfs"]))


def load_guest_programs(bundle):
    bootstrap = read_pin(OWNER_TOOLS, "w5_role_source_bootstrap.py", bundle["role_bootstrap_sha256"])
    body = read_pin(INPUTS / "guest/rank/controls", "rank-auxiliary.json", bundle["rank_auxiliary_sha256"])
    aux = strict_json(body)
    require_match(aux["attempt_id"] == PHASE and aux["worker_source_closure"] == bundle["model_source_closure"],
                  "w5_generated_native_role_controls")
    programs, sources = {}, {}
    for role in ("rank", "grade"):
        entry = bundle["roles"][role]
        origin = INPUTS / "guest" / role
        programs[role] = RoleProgram(bootstrap, entry["source_manifest_sha256"])
        sources[role] = {
            "origin": origin, "source_manifest_sha256": entry["source_manifest_sha256"],
            "runtime_control_sha256": entry["host_runtime_receipt_sha256"],
            "rank_auxiliary_sha256": bundle["rank_auxiliary_sha256"] if role == "rank" else None,
        }
    return programs, sources


def run_inner_rehearsal(*, authority, docker, dockerd, python, nsenter, psql, wait_timeout, controller_timeout):
    """Run only the bound generated cohort after an independent start decision."""
    raw = read_pin(INPUTS, "bundle.json", authority.bundle_sha256)
    bundle = strict_json(raw)
    require_match(bundle["mode"] == "synthetic" and bundle["slots"] == 72 and bundle["attempt_id"] == PHASE
                  and bundle["native_platform"] == "linux/arm64" and bundle["sealed_inputs_opened"] is False
                  and bundle["study_authority"] == "none", "w5_generated_native_scope")
    require_match(authority.verify_start(sha256(raw).hexdigest()) is True, "w5_generated_native_start_authority")
    digest_value(authority.protocol_sha256)
    digest_value(authority.decision_sha256)
    require_match(WORK.resolve(strict=True) == WORK and WORK.is_mount() and WORK.stat().st_uid == os.geteuid()
                  and not any(WORK.iterdir()), "w5_generated_native_work_root")
    sdk, postgres = archive_pin("sdk.tar", bundle["child_sdk"]), archive_pin("postgres.tar", bundle["postgres"])
    postgres.validate()
    with ExitStack() as stack:
        archive = open_verified_archive(stack, postgres, readonly=True)
        postgres_uid, environment = archive_process_identity(archive, config_sha256=postgres.image_id, layers=postgres.layers)
    command = tuple(bundle["postgres_create_arguments"])
    require_match(sha256(canonical_bytes(command)).hexdigest() == bundle["postgres_create_sha256"],
                  "w5_generated_native_database_command")
    programs, sources = load_guest_programs(bundle)
    worker = INPUTS / "worker"
    manifest = read_pin(worker, "worker-source-manifest.json", bundle["model_manifest_sha256"])
    model_bootstrap = read_pin(OWNER_TOOLS, "w5_model_worker_preimport.py", bundle["model_bootstrap_sha256"])
    ownership_probe = read_pin(OWNER_TOOLS, "w5_generated_guest_ownership_probe.py", bundle["ownership_probe_sha256"])
    artifact_profile = digest_value(bundle["model_artifact_profile_sha256"].removeprefix("sha256:"))
    worker_source_sha256 = digest_value(closure_identity("worker", bundle["model_source_closure"]).removeprefix("sha256:"))
    requirements = sha256(derive_offline_requirements().encode()).hexdigest()
    root = WORK / "rehearsal"
    root.mkdir(mode=0o700)
    fixture = prepare_generated_rehearsal_fixture(
        root, owner_uid=GUEST_UID, owner_gid=GUEST_GID, capsules=sources,
        worker_inputs={
            "worker_source": worker / "source", "manifest": manifest, "manifest_sha256": bundle["model_manifest_sha256"],
            "artifacts": INPUTS / "artifacts", "artifact_profile_sha256": artifact_profile,
            "requirements_sha256": requirements,
        },
    )
    pins = ModelInputPins(bundle["model_bootstrap_sha256"], bundle["model_manifest_sha256"], requirements, artifact_profile)
    release = ReleaseInputs(digest_value(postgres.archive_digest.removeprefix("sha256:")), bundle["release_wheel_sha256"],
                            worker_source_sha256, artifact_profile, requirements)
    publisher = PublisherRuntime(INPUTS / "publisher", bundle["publisher_source_sha256"],
                                 bundle["publisher_bootstrap_sha256"], python, nsenter, psql, 5439, postgres_uid)
    admit = bind_generated_model_admission(attempt_id=PHASE, worker_source_closure=bundle["model_source_closure"],
                                           confirm_model_authorization=authority.approve_model)
    catalog = digest_json({"schema": "cloe-generated-w5-catalog-v1", "input": bundle["rank_auxiliary_sha256"]})
    with owned_inner_engine(docker=docker, dockerd=dockerd, diagnostic=WORK / "dockerd.log") as socket:
        load_native_pair(docker=docker, sdk=sdk, postgres=postgres)
        engine = bind_role_engine(docker, socket, verify_database=None, wait_timeout=wait_timeout, database_owner=True)
        runtime = RehearsalDockerd(docker, socket, PHASE, sdk.image_id, postgres.image_id, command,
                                  bundle["postgres_create_sha256"], environment, GUEST_UID, GUEST_GID)
        owners = bind_generated_guest_owner_probe(docker=docker, socket=socket, probe=ownership_probe,
                                                 probe_sha256=bundle["ownership_probe_sha256"])
        require_match("fixture_control" not in bundle or bundle["fixture_control"] == "rank_after_reservation",
                      "w5_generated_native_fixture_control")
        return run_generated_rehearsal(
            fixture=fixture, root=root, owned_engine=engine, docker_runtime=runtime, publisher=publisher,
            catalog_identity=catalog, approved_protocol=authority.protocol_sha256,
            operator_decision=authority.decision_sha256, capsule_programs=programs, release=release,
            measure_guest_owners=owners, approve_rank=authority.approve_rank, approve_grade=authority.approve_grade,
            admit_component=admit, model_bootstrap=model_bootstrap, model_pins=pins,
            worker_source_closure=bundle["model_source_closure"], attempt_id=PHASE,
            wait_timeout=wait_timeout, controller_timeout=controller_timeout,
            interrupt_after_reservation=bundle.get("fixture_control") == "rank_after_reservation",
        )
