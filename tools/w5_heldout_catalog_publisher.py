"""Publish the held-out study catalog into the provisional database after the spend and before rank binding.

The publisher takes only the two pinned inputs the activation design binds: the sealed cohort commitment (in the
provisioning record, equal to the reviewed envelope's ``input_commitment`` pin before the spend) and the
publication recipe (reviewed source: ``w5_heldout_study_inputs`` reproduces the generated recipe, and the
provisioner compares the resulting recipe digest with the envelope's ``publication_recipe`` pin). Bodies presented
after the spend that do not match the commitment's digests refuse. It reuses the generated path's producers:
``w5_study_publication_producer`` for the SQLite and PostgreSQL homes and accepted publications,
``w5_generated_publication_staging`` for the retained closure, ``w5_generated_role_config`` for the role grants,
``w5_generated_postgres_launch`` to run ``w5_heldout_publisher_child`` in the owned network namespace (which calls
``w5_study_catalog_producer``), and ``w5_generated_publication_controls`` to bind the guest publication files.
It never decodes questions or golds. Cohort-neutral: no test support and no qualification module is imported.
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
import os
from pathlib import Path
import stat
import sys
from types import SimpleNamespace
from typing import Any

import common_lore_index
from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home, sqlite_graph_database_path
from retrieval_body_study_files import publish_member, read_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_postgres_bootstrap import PUBLISHER_LOGIN, STUDY_DATABASE, GeneratedCredentials
from w5_generated_postgres_launch import run_generated_postgres_publisher
from w5_generated_publication_controls import bind_generated_publication_controls
from w5_generated_publication_staging import stage_generated_retained_publication
from w5_generated_role_config import CONFIG_MEMBER, PORT, prepare_generated_role_configurations
from w5_heldout_operational_provisioner import OperationalCatalog
from w5_heldout_operational_provisioning import OperationalProvisioning
from w5_heldout_publisher_child import BOOTSTRAP, PASS_NAME, PLAN_NAME, REPORT_DIR, SCHEMA, verify_work_root
from w5_heldout_study_inputs import HELDOUT_BODY_IDENTITY, stage_heldout_study_inputs
from w5_study_publication_producer import publish_body_fixture, write_body_home

TOOLS = Path(__file__).resolve().parent
PACKAGE_ROOT = Path(common_lore_index.__file__).resolve().parents[1]


@dataclass(frozen=True, slots=True)
class PostgresEndpoint:
    """The publisher home's PostgreSQL route; the password is the setup-only publisher login's."""

    host: str
    port: int
    database: str
    user: str
    password: str | None


def _write_passfile(path: Path, credential: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(credential)
        stream.flush()
        os.fsync(stream.fileno())
    info = path.lstat()
    require_match(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
                  "w5_heldout_publisher_passfile")


def publisher_command(plan_sha256: str, *, python: Path, tools: Path = TOOLS,
                      package_root: Path = PACKAGE_ROOT) -> tuple[str, ...]:
    """The child argv before the owned network descriptor triple ``run_generated_postgres_publisher`` appends."""
    require_match(python.is_absolute() and tools.is_absolute() and package_root.is_absolute(),
                  "w5_heldout_publisher_command")
    return (str(python), "-I", "-B", "-c", BOOTSTRAP, str(tools), str(package_root), plan_sha256)


def bind_operational_catalog_publisher(
    *, provisioning: OperationalProvisioning, inspect: Callable[[str], Mapping[str, Any]], timeout: int = 240,
    run_publisher=run_generated_postgres_publisher, python: Path = Path(sys.executable),
) -> Callable[..., OperationalCatalog]:
    """Return the provisioner's ``publish_catalog`` seam; it publishes at most once."""
    require_match(type(provisioning) is OperationalProvisioning and type(timeout) is int and 0 < timeout <= 300,
                  "w5_heldout_publisher_scope")
    used = False

    def publish_catalog(*, prepared, database: DatabaseAttachment, route, mounts, credentials: GeneratedCredentials,
                        catalog_identity: str, guest_uid: int, guest_gid: int) -> OperationalCatalog:
        nonlocal used
        require_match(not used and catalog_identity == provisioning.catalog_identity
                      and type(credentials) is GeneratedCredentials, "w5_heldout_publisher_scope")
        used = True
        del prepared, route  # the provisioner checks both; publication needs neither
        credentials.verify()
        guest = {"guest_uid": guest_uid, "guest_gid": guest_gid}
        root = provisioning.work_root
        verify_work_root(root)
        require_match(not any(root.iterdir()), "w5_heldout_publisher_root")
        captured = root / "captured"
        captured.mkdir(mode=0o700)
        study = stage_heldout_study_inputs(
            source=provisioning.cohort_inputs, source_identity=provisioning.cohort_inputs_identity, mounts=mounts,
            captured=captured, commitment=provisioning.input_commitment, **guest,
        )
        publications = mounts["rank"]["/publications"]
        identity = HELDOUT_BODY_IDENTITY
        sqlite_home = write_body_home(publications / "sqlite-local", captured, identity=identity,
                                      bindings=dict(study.bindings), policy=study.publication_policy)
        accepted = publish_body_fixture(sqlite_home, identity=identity, policy=study.policy)
        sqlite_result_sha256 = stage_generated_retained_publication(accepted, publications)
        config = load_graph_registry_config_home(sqlite_home)
        require_match(type(config) is LocalSqliteConfig, "w5_heldout_publisher_sqlite_config")
        assert type(config) is LocalSqliteConfig
        graph, = config.graphs
        endpoint = PostgresEndpoint("127.0.0.1", PORT, STUDY_DATABASE, PUBLISHER_LOGIN, credentials.publisher)
        bodies = study.bodies
        home = root / "postgres-publisher"
        passfile = root / PASS_NAME
        secrets = (passfile, home / "pgpass.secret")
        # The home's pgpass.secret carries the publisher credential, so cleanup covers every step after it is written.
        try:
            postgres_home = write_body_home(home, captured, identity=identity, bindings=dict(study.bindings),
                                            policy=study.publication_policy, postgres=endpoint)
            require_match(postgres_home == home, "w5_heldout_publisher_home")
            template = read_member(postgres_home, CONFIG_MEMBER, max_bytes=256 * 1024)
            roles = prepare_generated_role_configurations(
                template, template_sha256=sha256(template).hexdigest(), rank_root=mounts["rank"]["/postgres-config"],
                grade_root=mounts["grade"]["/postgres-config"], credentials=credentials, **guest,
            )
            raw = canonical_bytes({
                "schema": SCHEMA, "psql": str(provisioning.psql), "catalog_identity": catalog_identity,
                "input_commitment": asdict(bodies.commitment), "public": list(bodies.public),
                "denied": list(bodies.denied), "postgres_home": str(postgres_home), "publications": str(publications),
            })
            publish_member(root, PLAN_NAME, raw)
            (root / REPORT_DIR).mkdir(mode=0o700)
            _write_passfile(passfile, f"127.0.0.1:{PORT}:{STUDY_DATABASE}:{PUBLISHER_LOGIN}:"
                                      f"{credentials.publisher}\n".encode("ascii"))
            command = publisher_command(sha256(raw).hexdigest(), python=python)
            run_publisher(database=database, inspect=inspect, nsenter=provisioning.nsenter, command=command,
                          command_sha256=sha256(canonical_bytes(command)).hexdigest(), work_root=root,
                          passfile=passfile, timeout=timeout)
        finally:
            # The publisher login is retired by the provisioner next; its credential never outlives the child.
            for path in secrets:
                path.unlink(missing_ok=True)
        output = root / REPORT_DIR
        report = read_member(output, "publisher-result.json", max_bytes=8192)
        fixture = SimpleNamespace(mounts=mounts, sqlite_database=sqlite_graph_database_path(config, graph),
                                  projection_policy=study.policy, sqlite_result_sha256=sqlite_result_sha256)
        files = bind_generated_publication_controls(fixture, postgres_output=output,
                                                    postgres_report_sha256=sha256(report).hexdigest())
        return OperationalCatalog(bodies.commitment, roles, files)

    return publish_catalog

