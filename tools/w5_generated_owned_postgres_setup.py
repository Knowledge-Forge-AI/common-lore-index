"""Prepare the isolated generated publication using the verified database owner."""

from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep

from psycopg import OperationalError

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE, prepare_generated_postgres
from w5_generated_postgres_child import REPORT_DIR, stage_generated_publisher, stage_native_qualification_publisher
from w5_generated_postgres_launch import run_generated_postgres_publisher
from w5_generated_publication_controls import bind_generated_publication_controls
from w5_generated_rank_admission import admit_generated_rank, retire_generated_publisher
from w5_generated_role_config import PORT
from w5_native_postgres_supervision import bind_postgres_supervision
from w5_native_qualification_authority import require_native_qualification_commitment
from w5_native_qualification_publisher_bootstrap import verify_publisher_source
from w5_postgres_grade_transition import verify_admin_route


@dataclass(frozen=True, slots=True)
class PublisherRuntime:
    capsule: Path
    manifest_sha256: str
    bootstrap_sha256: str
    python: Path
    nsenter: Path
    psql: Path
    database_port: int
    database_uid: int


def _wait_for_admin(stack, open_admin, *, now, pause, timeout):
    deadline = now() + timeout
    while True:
        try:
            return stack.enter_context(open_admin())
        except (FileNotFoundError, OperationalError):
            pass
        except ValueError as error:
            if str(error) != "matched_input:w5_postgres_supervisor_process":
                raise
        remaining = deadline - now()
        require_match(remaining > 0, "w5_generated_postgres_not_ready")
        pause(min(remaining, 0.2))


def prepare_owned_generated_postgres(
    *, fixture, root, database, inspect, publisher: PublisherRuntime, catalog_identity, timeout=120,
    now=monotonic, pause=sleep,
):
    """Run the generated bootstrap, publisher and receipt checks in one owned lease."""
    return _prepare_owned_postgres(
        fixture=fixture, root=root, database=database, inspect=inspect, publisher=publisher,
        catalog_identity=catalog_identity, timeout=timeout, now=now, pause=pause,
        stage_publisher=stage_generated_publisher, qualification=False,
    )


def prepare_owned_native_qualification_postgres(
    *, fixture, root, database, inspect, publisher: PublisherRuntime, catalog_identity, timeout=120,
    now=monotonic, pause=sleep,
):
    """Prepare the owned endpoint from the built-in native qualification fixture."""
    require_native_qualification_commitment(fixture.inputs.commitment)
    return _prepare_owned_postgres(
        fixture=fixture, root=root, database=database, inspect=inspect, publisher=publisher,
        catalog_identity=catalog_identity, timeout=timeout, now=now, pause=pause,
        stage_publisher=stage_native_qualification_publisher, qualification=True,
    )


def _prepare_owned_postgres(
    *, fixture, root, database, inspect, publisher, catalog_identity, timeout, now, pause,
    stage_publisher, qualification,
):
    require_match(type(publisher) is PublisherRuntime and publisher.database_port == PORT
                  and type(timeout) is int and 0 < timeout <= 240,
                  "w5_generated_postgres_setup_runtime")
    capsule = publisher.capsule
    require_match(capsule.is_absolute() and capsule.resolve(strict=True) == capsule and capsule.is_dir(),
                  "w5_generated_postgres_setup_capsule")
    program = read_member(capsule, "bootstrap.py", max_bytes=64 * 1024,
                          expected_sha256="sha256:" + digest_value(publisher.bootstrap_sha256))
    read_member(capsule, "source-manifest.json", max_bytes=1024 * 1024,
                expected_sha256="sha256:" + digest_value(publisher.manifest_sha256))
    if qualification:
        expected_bootstrap = Path(__file__).with_name("w5_native_qualification_publisher_bootstrap.py").read_bytes()
        require_match(program == expected_bootstrap, "w5_qualification_publisher_bootstrap")
        verify_publisher_source(capsule / "source", capsule / "source-manifest.json", publisher.manifest_sha256)
    open_admin, verify_owned = bind_postgres_supervision(
        database=database, inspect=inspect, route=BOOTSTRAP_ROUTE,
        port=publisher.database_port, postgres_uid=publisher.database_uid,
    )
    with ExitStack() as stack:
        connection = _wait_for_admin(stack, open_admin, now=now, pause=pause, timeout=min(20, timeout))
        verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_owned)
        study_database = prepare_generated_postgres(connection, credentials=fixture.credentials, verify_owned_database=verify_owned)

    open_study_admin, verify_study = bind_postgres_supervision(
        database=database, inspect=inspect, route=study_database,
        port=publisher.database_port, postgres_uid=publisher.database_uid,
    )

    def retire():
        with open_study_admin() as connection:
            retire_generated_publisher(connection, route=study_database, verify_owned_database=verify_study,
                                       now=now, pause=pause)

    passfile = None
    primary = None
    try:
        passfile, plan_sha = stage_publisher(root, fixture, psql=publisher.psql, catalog_identity=catalog_identity)
        command = (
            str(publisher.python), "-I", "-B", "-c", program.decode("utf-8"), str(capsule / "source"),
            str(capsule / "source-manifest.json"), publisher.manifest_sha256, plan_sha,
        )
        run_generated_postgres_publisher(
            database=database, inspect=inspect, nsenter=publisher.nsenter, command=command,
            command_sha256=sha256(canonical_bytes(command)).hexdigest(), work_root=root, passfile=passfile, timeout=timeout,
        )
    except BaseException as error:
        primary = error
        try:
            retire()
        except Exception as retirement_error:
            error.add_note("publisher retirement failed: " + type(retirement_error).__name__)
        raise
    else:
        try:
            retire()
        except BaseException as error:
            primary = error
            raise
    finally:
        if passfile is not None:
            try:
                passfile.unlink(missing_ok=True)
            except OSError as cleanup_error:
                if primary is None:
                    raise
                primary.add_note("publisher passfile cleanup failed: " + type(cleanup_error).__name__)
    output = root / REPORT_DIR
    raw = read_member(output, "publisher-result.json", max_bytes=8192)
    controls = bind_generated_publication_controls(
        fixture, postgres_output=output, postgres_report_sha256=sha256(raw).hexdigest(),
    )

    def admit_rank():
        with open_study_admin() as connection:
            admit_generated_rank(connection, route=study_database, catalog_identity=catalog_identity,
                                 verify_owned_database=verify_study)

    return study_database, controls, admit_rank
