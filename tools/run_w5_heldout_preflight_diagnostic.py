#!/usr/bin/env python3
"""Run one approved W5 preflight diagnostic (ADR 0244; recovery spec 5.1, 5.2, 5.4, 9 item 9).

Usage: ``run_w5_heldout_preflight_diagnostic.py <host-configuration.json>``

The host configuration is a closed canonical-JSON record of absolute paths and two backing identities; it carries no
secret and no case material. ``prepare_run`` is step 1 of the controller sequence: everything that refuses before a
container exists, including the pre-spend image and worker-source checks of
``w5_preflight_diagnostic_prespend`` (W5REC-R9). ``bind_host`` binds the frozen database, publication and model-staging functions into the
``DiagnosticHost`` that ``run_diagnostic`` drives; a failed publisher child's own refusal code is relayed from the
work root (``relay_publisher_refusal``, W5REC-R11). The publication members the publisher wrote as euid 0 are then
given to the guest (``give_generated_publications_to_guest``, W5REC-R12), as in both primary flows, before the
publisher is retired. ``main`` writes the record through ``record_diagnostic``.

The frozen ``run_owned_database`` reads ``engine["census"]`` as the container-id census of ``run_owned_role``; the
database owner is therefore handed the closed engine with that key bound to the ``ids`` operation. No operation is
added. The PostgreSQL steps (supervision through ``/proc`` and the publisher's ``nsenter``) only run on the Linux
host; on any other host this module is exercised through ``prepare_run`` and fakes (spec G.10, reading R7).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from secrets import token_hex
import sys
from types import MappingProxyType
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE, GeneratedCredentials, prepare_generated_postgres
from w5_generated_publication_ownership import give_generated_publications_to_guest
from w5_generated_rank_admission import retire_generated_publisher
from w5_generated_model_staging import stage_generated_model
from w5_generated_role_config import CONFIG_MEMBER
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_heldout_checkout_identity import checkout_source
from w5_heldout_publication_inputs import (
    check_published_files, publication_inputs_record, publication_inputs_sha256, read_publication_program,
)
from w5_heldout_reviewed_runtime import read_runtime_pins
from w5_heldout_study_scope import await_admin_ready
from w5_native_database_owner import run_owned_database
from w5_native_postgres_supervision import bind_postgres_supervision
from w5_postgres_grade_transition import verify_admin_route
from w5_preflight_diagnostic_capsule import ENTRIES as CAPSULE_KINDS
from w5_preflight_diagnostic_capsule import capsule_manifest_sha256, stage_capsule
from w5_preflight_diagnostic_composition import DiagnosticProvisioning, bind_diagnostic_catalog_publisher
from w5_preflight_diagnostic_controller import (
    DiagnosticHost, GuestOwner, Publication, Worker, guest_root, run_diagnostic,
)
from w5_preflight_diagnostic_engine import bind_diagnostic_engine, call_set_sha256, reserve_database_name
from w5_preflight_diagnostic_grants import grant_measurement_login, grants_sha256, prepare_measurement_configuration
from w5_preflight_diagnostic_plan import (
    DiagnosticAuthority, bind_attempt_1, bind_diagnostic, create_run_root, private_markers_sha256,
    read_custody_directory, verify_computed,
)
from w5_preflight_diagnostic_prespend import check_database_image, check_worker_sources
from w5_preflight_diagnostic_publisher import relay_publisher_refusal
from w5_preflight_diagnostic_render import init_program_sha256
from w5_preflight_diagnostic_state import diagnostic_preconditions, record_diagnostic
from w5_publication_policy_loader import POLICY_MEMBER
from w5_publication_route_loader import RECIPE_MEMBER, SQLITE_CONFIG_MEMBER

REPO = Path(__file__).resolve().parents[1]
HOST_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-host-v1"
HOST_LIMIT = 256 * 1024
RECORD_LIMIT = 64 * 1024
WAIT_TIMEOUT = 1800
MODEL_BOOTSTRAP = "tools/w5_model_worker_preimport.py"
WORKER_MANIFEST = "worker-source-manifest.json"
PROGRAM_GLOB = "w5_preflight_diagnostic_*.py"
ENTRY = "tools/run_w5_heldout_preflight_diagnostic.py"
_RECORDS = ("envelope", "review", "plan", "approval", "attempt_1_envelope")
# The publisher's work root is not configured: it is ``<run root>/publisher-work``, fresh for every run (spec 5.4).
_PATHS = ("custody", "runs_root", "reservation_root", "recovery_root", "model_root", "docker", "socket", "psql",
          "nsenter")
PUBLISHER_WORK = "publisher-work"
_FIELDS = ("schema", "cohort_sha256", "records", *_PATHS, "reservation_identity", "recovery_identity",
           "worker_source_closure", "private_markers", "database")


@dataclass(frozen=True, slots=True)
class HostInputs:
    """The custodian's host configuration: paths, backing identities, the worker closure and the markers.

    ``cohort_sha256`` keeps the ledgers' ``sha256:`` form; the four records carry the bare digest.
    """

    cohort_sha256: str
    records: Mapping[str, Path]
    paths: Mapping[str, Path]
    reservation_identity: tuple[int, int]
    recovery_identity: tuple[int, int]
    worker_source_closure: Mapping[str, str]
    private_markers: tuple[str, ...]
    database_args: tuple[str, ...]
    database_environment: tuple[str, ...]


def _absolute(value: object, code: str) -> Path:
    require_match(type(value) is str and Path(str(value)).is_absolute() and ".." not in Path(str(value)).parts, code)
    return Path(str(value))


def _identity(value: object) -> tuple[int, int]:
    require_match(type(value) is list and len(value) == 2 and all(type(item) is int and item >= 0 for item in value),
                  "w5_diagnostic_host_identity")
    assert isinstance(value, list)
    return value[0], value[1]


def _strings(value: object, code: str, maximum: int) -> tuple[str, ...]:
    require_match(type(value) is list and len(value) <= maximum and all(type(item) is str for item in value), code)
    assert isinstance(value, list)
    return tuple(value)


def read_host_inputs(raw: bytes) -> HostInputs:
    """The closed host configuration; canonical JSON with exactly ``_FIELDS``."""
    require_match(type(raw) is bytes and 0 < len(raw) <= HOST_LIMIT, "w5_diagnostic_host")
    try:
        value = strict_json(raw, maximum_bytes=HOST_LIMIT)
    except Exception:
        require_match(False, "w5_diagnostic_host")
        raise AssertionError("unreachable") from None
    require_match(type(value) is dict and set(value) == set(_FIELDS) and value["schema"] == HOST_SCHEMA
                  and canonical_bytes(value) == raw, "w5_diagnostic_host")
    records = value["records"]
    require_match(type(records) is dict and set(records) == set(_RECORDS), "w5_diagnostic_host_records")
    closure = value["worker_source_closure"]
    require_match(type(closure) is dict and 0 < len(closure) <= 4096
                  and all(type(name) is str and type(pin) is str for name, pin in closure.items()),
                  "w5_diagnostic_host_closure")
    database = value["database"]
    require_match(type(database) is dict and set(database) == {"args", "environment"}, "w5_diagnostic_host_database")
    markers = _strings(value["private_markers"], "w5_diagnostic_host_markers", 256)
    require_match(bool(markers), "w5_diagnostic_host_markers")
    cohort = value["cohort_sha256"]
    require_match(type(cohort) is str and cohort.startswith("sha256:"), "w5_diagnostic_host_cohort")
    digest_value(cohort.removeprefix("sha256:"))
    return HostInputs(
        cohort,
        MappingProxyType({name: _absolute(records[name], "w5_diagnostic_host_records") for name in _RECORDS}),
        MappingProxyType({name: _absolute(value[name], "w5_diagnostic_host_path") for name in _PATHS}),
        _identity(value["reservation_identity"]), _identity(value["recovery_identity"]),
        MappingProxyType(dict(sorted(closure.items()))), markers,
        _strings(database["args"], "w5_diagnostic_host_database", 256),
        _strings(database["environment"], "w5_diagnostic_host_database", 64),
    )


def _read_record(path: Path) -> bytes:
    with path.open("rb") as stream:
        raw = stream.read(RECORD_LIMIT + 1)
    require_match(0 < len(raw) <= RECORD_LIMIT, "w5_diagnostic_host_record")
    return raw


def diagnostic_program(repo: Path) -> dict[str, str]:
    """The envelope's ``diagnostic_program``: every diagnostic tool module and this entry, by SHA-256."""
    paths = sorted({*(path.relative_to(repo).as_posix() for path in (repo / "tools").glob(PROGRAM_GLOB)), ENTRY})
    return {path: sha256((repo / path).read_bytes()).hexdigest() for path in paths}


def recompute(repo: Path, authority: DiagnosticAuthority, markers: tuple[str, ...]) -> dict[str, object]:
    """Every envelope value the controller can recompute on its own checkout (spec 5.6)."""
    return {
        "publication_inputs_sha256": digest_value(
            publication_inputs_sha256(authority.commitment, read_publication_program(repo)).removeprefix("sha256:")),
        "diagnostic_program": diagnostic_program(repo),
        "init_program_sha256": init_program_sha256(),
        "grants_sha256": grants_sha256(),
        "private_markers_sha256": private_markers_sha256(markers),
        "engine_call_set_sha256": call_set_sha256(),
        "capsules": {kind: capsule_manifest_sha256(repo, kind) for kind in CAPSULE_KINDS},
    }


@dataclass(frozen=True, slots=True)
class PreparedRun:
    authority: DiagnosticAuthority
    custody_identity: tuple[int, int]
    root: Path


def prepare_run(inputs: HostInputs, *, engine: Mapping[str, Callable[..., Any]], repo: Path,
                source: Callable[[Path], tuple[str, str]] = checkout_source) -> PreparedRun:
    """Step 1 of the sequence: every refusal that comes before a container, a volume or a record."""
    require_match(type(inputs) is HostInputs, "w5_diagnostic_host")
    index = diagnostic_preconditions(
        reservation_root=inputs.paths["reservation_root"], reservation_identity=inputs.reservation_identity,
        recovery_root=inputs.paths["recovery_root"], recovery_identity=inputs.recovery_identity,
        cohort_sha256=inputs.cohort_sha256)
    raw = {name: _read_record(path) for name, path in inputs.records.items()}
    authority = bind_diagnostic(envelope_raw=raw["envelope"], review_raw=raw["review"], plan_raw=raw["plan"],
                                approval_raw=raw["approval"], head=source(repo), index=index)
    require_match("sha256:" + authority.cohort_sha256 == inputs.cohort_sha256, "w5_diagnostic_plan_cohort")
    bind_attempt_1(authority, attempt_1_envelope_raw=raw["attempt_1_envelope"],
                   attempt_1_pins=read_runtime_pins(raw["attempt_1_envelope"]).pins)
    verify_computed(authority, recompute(repo, authority, inputs.private_markers))
    check_worker_pins(inputs, authority, repo)
    # W5REC-R9 (O2 findings B1, m18, M6): the database image and the on-disk worker sources, before any spend.
    check_database_image(authority, inputs.database_args)
    check_worker_sources(authority, model_root=inputs.paths["model_root"], closure=inputs.worker_source_closure)
    custody_identity = read_custody_directory(inputs.paths["custody"], authority.commitment)
    containers, volumes = engine["census"]()
    require_match(not containers and not volumes, "w5_diagnostic_stale_resources")
    root = create_run_root(inputs.paths["runs_root"], index=index, approval_sha256=authority.approval_sha256)
    return PreparedRun(authority, custody_identity, root)


def _model_bootstrap(repo: Path, authority: DiagnosticAuthority) -> bytes:
    raw = (repo / MODEL_BOOTSTRAP).read_bytes()
    require_match("sha256:" + sha256(raw).hexdigest() == authority.pins["model_bootstrap"],
                  "w5_diagnostic_model_bootstrap")
    return raw


def check_worker_pins(inputs: HostInputs, authority: DiagnosticAuthority, repo: Path) -> None:
    """The worker source closure and the model bootstrap against their envelope pins, before the run root exists."""
    require_match(closure_identity("worker", dict(inputs.worker_source_closure)) == authority.pins["worker_closure"],
                  "w5_diagnostic_worker_closure")
    _model_bootstrap(repo, authority)


def bind_host(
    prepared: PreparedRun, inputs: HostInputs, *, engine: Mapping[str, Callable[..., Any]], repo: Path,
    supervise=bind_postgres_supervision, bind_publisher=bind_diagnostic_catalog_publisher,
) -> DiagnosticHost:
    """The frozen database, publication and staging functions behind the controller's host steps."""
    authority = prepared.authority
    settings = authority.runtime
    guest = {"guest_uid": settings.guest_uid, "guest_gid": settings.guest_gid}
    closure = dict(inputs.worker_source_closure)
    # ``prepare_run`` refused both off their pins already; the bytes are re-read and re-checked here.
    check_worker_pins(inputs, authority, repo)
    bootstrap = _model_bootstrap(repo, authority)
    state: dict[str, Any] = {}
    # ``run_owned_database`` reads the container-id census under the frozen key; it is the closed ``ids`` operation.
    database_engine = MappingProxyType({**engine, "census": engine["ids"]})

    def own_database(body: Callable[[str], bytes]) -> bytes:
        def rehearsal(attachment) -> bytes:
            state["database"] = attachment
            return body(attachment.identifier)

        return run_owned_database(
            engine=database_engine, image=settings.database_image, phase=settings.phase, args=inputs.database_args,
            approved_args_sha256=settings.database_args_sha256, environment=inputs.database_environment,
            await_ready=lambda attachment: await_admin_ready(
                attachment, inspect=engine["inspect"], port=settings.postgres_port,
                postgres_uid=settings.postgres_uid, supervise=supervise),
            run_rehearsal=rehearsal, reserve_name=reserve_database_name,
        )

    def publish(database: str, root: Path) -> Publication:
        attachment = state["database"]
        require_match(attachment.identifier == database and "published" not in state, "w5_diagnostic_publish_order")
        state["published"] = True
        owner = GuestOwner(settings.guest_uid, settings.guest_gid)

        def private(parent: Path, name: str) -> Path:
            return guest_root(parent, name, owner)

        credentials = GeneratedCredentials(publisher=token_hex(24), rank=token_hex(24), grade=token_hex(24))

        def supervised(route):
            return supervise(database=attachment, inspect=engine["inspect"], route=route, port=settings.postgres_port,
                             postgres_uid=settings.postgres_uid)

        open_admin, verify_admin = supervised(BOOTSTRAP_ROUTE)
        with open_admin() as connection:
            verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_admin)
            route = prepare_generated_postgres(connection, credentials=credentials, verify_owned_database=verify_admin)
        parent = root / "publication"
        parent.mkdir(mode=0o700)
        # The rank configuration the frozen body still writes lands on a root no container mounts (spec 5.2).
        mounts = {"rank": {"/evaluator": private(parent, "evaluator"),
                           "/publications": private(parent, "publications"),
                           "/postgres-config": private(parent, "rank-config-unmounted")}}
        work_root = root / PUBLISHER_WORK
        work_root.mkdir(mode=0o700)
        provisioning = DiagnosticProvisioning(
            work_root, inputs.paths["custody"], prepared.custody_identity, authority.commitment,
            authority.catalog_identity, inputs.paths["psql"], inputs.paths["nsenter"])
        try:
            catalog = bind_publisher(provisioning=provisioning, inspect=engine["inspect"])(
                prepared=None, database=attachment, route=route, mounts=mounts, credentials=credentials,
                catalog_identity=authority.catalog_identity, **guest)
        except Exception as error:
            # W5REC-R11: the child's stderr is discarded, so its closed refusal code is relayed from its member.
            raise relay_publisher_refusal(work_root, error) from None
        check_published_files(catalog.files, publication_inputs_record(authority.commitment,
                                                                      read_publication_program(repo)))
        # W5REC-R12: the three members were written as euid 0; P reads them as the guest, as the primary flows do.
        give_generated_publications_to_guest(mounts["rank"]["/publications"], **guest)
        secret = token_hex(24)
        open_study, verify_study = supervised(route)
        with open_study() as connection:
            retire_generated_publisher(connection, route=route, verify_owned_database=verify_study)
            verify_admin_route(connection, route, verify_study)
            grant_measurement_login(connection, secret=secret)
        template = read_member(work_root / "postgres-publisher", CONFIG_MEMBER,
                               max_bytes=256 * 1024)
        postgres_config = private(parent, "measurement-config")
        configuration = prepare_measurement_configuration(
            template, template_sha256=sha256(template).hexdigest(), root=postgres_config, secret=secret, **guest)
        files = catalog.files
        controls = private(parent, "controls")
        publish_control = bind_guest_member_publisher(controls, maximum=256 * 1024, **guest)
        members = {RECIPE_MEMBER: files.recipe, SQLITE_CONFIG_MEMBER: files.sqlite_config, POLICY_MEMBER: files.profile}
        for name, raw in members.items():
            publish_control(name, raw)
        digests = {"recipe_sha256": sha256(files.recipe).hexdigest(),
                   "sqlite_config_sha256": sha256(files.sqlite_config).hexdigest(),
                   "policy_sha256": sha256(files.profile).hexdigest(),
                   "sqlite_route_sha256": digest_value(files.sqlite_route_sha256)}
        return Publication(mounts["rank"]["/evaluator"], mounts["rank"]["/publications"], controls,
                           MappingProxyType(digests), postgres_config, configuration.authority.configuration_sha256)

    def stage_worker(root: Path) -> Worker:
        parent = root / "worker"
        parent.mkdir(mode=0o700)
        owner = GuestOwner(settings.guest_uid, settings.guest_gid)
        mounts = {name: guest_root(parent, name[1:], owner) for name in ("/source", "/control", "/model")}
        model_root = inputs.paths["model_root"]
        manifest_pin = authority.pins["model_source_manifest"]
        manifest = read_member(model_root, WORKER_MANIFEST, max_bytes=1024 * 1024, expected_sha256=manifest_pin)
        stage_generated_model(
            mounts=mounts, worker_source=model_root / "source", manifest=manifest,
            manifest_sha256=manifest_pin.removeprefix("sha256:"), artifacts=model_root / "artifacts",
            artifact_profile_sha256=authority.artifact_profile_sha256,
            requirements_sha256=authority.pins["model_requirements"].removeprefix("sha256:"), **guest)
        return Worker(MappingProxyType(mounts), bootstrap, manifest_pin.removeprefix("sha256:"),
                      authority.pins["model_requirements"].removeprefix("sha256:"), MappingProxyType(closure))

    def stage(root: Path, kind: str) -> None:
        stage_capsule(root, repo=repo, kind=kind, expected_manifest_sha256=authority.capsules[kind], **guest)

    return DiagnosticHost(own_database, publish, stage_worker, stage, inputs.private_markers)


def main(argv: list[str], *, repo: Path = REPO, bind_engine=bind_diagnostic_engine, host_binder=bind_host,
         source: Callable[[Path], tuple[str, str]] = checkout_source) -> int:
    """Run one diagnostic; a refusal before the run root exists writes nothing."""
    if len(argv) != 1:
        print("usage: run_w5_heldout_preflight_diagnostic.py <host-configuration.json>", file=sys.stderr)
        return 2
    try:
        inputs = read_host_inputs(_absolute(argv[0], "w5_diagnostic_host").read_bytes())
    except (OSError, ValueError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    try:
        engine = bind_engine(inputs.paths["docker"], inputs.paths["socket"], phase=_phase(inputs),
                             wait_timeout=WAIT_TIMEOUT)
        prepared = prepare_run(inputs, engine=engine, repo=repo, source=source)
    except ValueError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    host = host_binder(prepared, inputs, engine=engine, repo=repo)
    record = run_diagnostic(prepared.authority, engine=engine, host=host, root=prepared.root)
    digest = record_diagnostic(
        record, reservation_root=inputs.paths["reservation_root"], reservation_identity=inputs.reservation_identity,
        recovery_root=inputs.paths["recovery_root"], recovery_identity=inputs.recovery_identity,
        cohort_sha256=inputs.cohort_sha256)
    print(json.dumps({"diagnostic": record["index"], "record_sha256": digest,
                      "incomplete_cause": record.get("incomplete_cause")}, sort_keys=True))
    return 0


def _phase(inputs: HostInputs) -> str:
    """The envelope's runtime phase, read before binding so the engine labels every container with it; the envelope
    is then bound in full by ``prepare_run`` before any engine call other than the name-only census."""
    envelope = strict_json(_read_record(inputs.records["envelope"]), maximum_bytes=RECORD_LIMIT)
    require_match(type(envelope) is dict and type(envelope.get("runtime")) is dict
                  and type(envelope["runtime"].get("phase")) is str, "w5_diagnostic_envelope_runtime")
    return str(envelope["runtime"]["phase"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
