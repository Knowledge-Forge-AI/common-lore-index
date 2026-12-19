"""The diagnostic-only composition of the frozen held-out publication functions (ADR 0244; R5b2 ruling S1).

Recovery spec section 5.2. The diagnostic does not run ``publish_catalog``
(``w5_heldout_catalog_publisher.py:85-151``), because that function stages ``grade.tar`` into the grade role's
``/grader`` and writes the grade role's configuration and credential. It runs this composition instead, with **no
grade staging**: ``grade.tar`` never enters diagnostic custody, and no grade configuration or credential file is
written. Every other statement is the frozen one. The unit test states the bound exactly: each function's
``ast.unparse`` text (docstring dropped) equals the frozen function's after only the listed source-text substitutions
and line removals:

- ``publish_catalog`` below equals the frozen inner function statement by statement, except the study-inputs
  statement (``stage_diagnostic_study_inputs``, same keywords) and the role-configuration statement
  (``prepare_rank_role_configuration``, without ``grade_root``);
- ``bind_diagnostic_catalog_publisher`` equals ``bind_operational_catalog_publisher`` except its scope check, which
  names ``DiagnosticProvisioning``: the seven fields the body reads, and nothing else;
- ``stage_diagnostic_study_inputs`` equals ``stage_heldout_study_inputs`` without the grade branch, keeping the
  root-isolation conjuncts that name no grade mount and requiring the mount map to hold only ``rank`` (spec G.10,
  reading R3);
- ``prepare_rank_role_configuration`` equals ``prepare_generated_role_configurations`` without the grade root and
  the grade configuration and credential write;
- (W5REC-R11) in both ``publish_catalog`` and the binder, the sealed plan's ``'schema': SCHEMA`` becomes
  ``'schema': DIAGNOSTIC_SCHEMA, 'kind': diagnostic_publication_kind(bodies.commitment)``, and the child command
  ``publisher_command(`` becomes ``diagnostic_publisher_command(``;
- (W5REC-R11) ``diagnostic_publisher_command`` equals ``publisher_command`` with ``BOOTSTRAP`` replaced by
  ``DIAGNOSTIC_BOOTSTRAP``, so the child is ``w5_preflight_diagnostic_publisher`` (its own text bounds are in that
  module's unit test).

The diagnostic child publishes through ``prepare_diagnostic_postgres_publication``: kind ``native10c`` (derived from
the commitment, and re-checked by the child) accepts only the generated native-qualification cohort that NATIVE10-C
runs on, and kind ``operational`` is the frozen held-out entry with its guard. At H2 the frozen child refused the
NATIVE10-C cohort (``w5_heldout_pg_publication_scope``), so NATIVE10-C could never publish (spec 8.3 finding).

The rank configuration the body still writes goes to a scratch root that no container mounts. Host-side only; it
decodes no case row (``read_heldout_bodies`` hashes ``cases.json`` and never decodes it).
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path
import sys
import tomllib
from types import SimpleNamespace
from typing import Any

from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home, sqlite_graph_database_path
from retrieval_body_study_files import publish_member, read_member, read_pinned_root
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from retrieval_w5_matched_launch import EVALUATOR_MEMBER
from retrieval_w5_matched_archive import read_matched_archive
from w5_generated_postgres_bootstrap import PUBLISHER_LOGIN, RANK_LOGIN, STUDY_DATABASE, GeneratedCredentials
from w5_generated_postgres_launch import run_generated_postgres_publisher
from w5_generated_publication_controls import bind_generated_publication_controls
from w5_generated_publication_staging import stage_generated_retained_publication
from w5_generated_role_config import CONFIG_LIMIT, CONFIG_MEMBER, CREDENTIAL_MEMBER, PORT, RoleConfiguration, _render
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_heldout_catalog_publisher import PACKAGE_ROOT, TOOLS, PostgresEndpoint, _write_passfile
from w5_heldout_operational_provisioner import OperationalCatalog
from w5_heldout_publisher_child import PASS_NAME, PLAN_NAME, REPORT_DIR, verify_work_root
from w5_heldout_study_inputs import (
    _ARCHIVE_LIMIT, EVALUATOR_SOURCE, HELDOUT_BODY_IDENTITY, HeldOutStudyInputs, heldout_projection_policy,
    read_heldout_bodies,
)
from w5_docker_role_launcher import DatabaseAttachment
from w5_preflight_diagnostic_publisher import DIAGNOSTIC_BOOTSTRAP, DIAGNOSTIC_SCHEMA, diagnostic_publication_kind
from w5_study_publication_producer import publish_body_fixture, write_body_home


@dataclass(frozen=True, slots=True)
class DiagnosticProvisioning:
    """Exactly the seven provisioning fields the frozen ``publish_catalog`` body reads."""

    work_root: Path
    cohort_inputs: Path
    cohort_inputs_identity: tuple[int, int]
    input_commitment: InputCommitment
    catalog_identity: str
    psql: Path
    nsenter: Path


def stage_diagnostic_study_inputs(
    *, source: Path, source_identity: tuple[int, int], mounts, captured: Path, commitment: InputCommitment,
    guest_uid: int, guest_gid: int,
) -> HeldOutStudyInputs:
    """Copy the committed evaluator archive to /evaluator, then write the public working copy; no grade branch."""
    evaluator = mounts["rank"]["/evaluator"]
    require_match(set(mounts) == {"rank"}
                  and all(not any(path.iterdir()) for path in (evaluator, captured))
                  and captured.resolve(strict=True) == captured
                  and all(not (captured.is_relative_to(path) or path.is_relative_to(captured))
                          for roles in mounts.values() for path in roles.values()), "w5_heldout_study_input_roots")
    with read_pinned_root(source, expected_identity=source_identity) as read:
        evaluation = read(EVALUATOR_SOURCE, max_bytes=_ARCHIVE_LIMIT, expected_sha256="sha256:"
                          + commitment.evaluation_sha256)
    publisher = dict(guest_uid=guest_uid, guest_gid=guest_gid, maximum=_ARCHIVE_LIMIT)
    bind_guest_member_publisher(evaluator, **publisher)(EVALUATOR_MEMBER, evaluation)
    # The archive verified here is the one the guests receive.
    bodies = read_heldout_bodies(read_matched_archive(evaluator, EVALUATOR_MEMBER,
                                                      expected_sha256=commitment.evaluation_sha256), commitment)
    policy, known = heldout_projection_policy(bodies.public, bodies.denied)
    bindings = {alias: known[alias] for alias in bodies.public}
    for item in bodies.files:
        publish_member(captured, f"{item.binding}/{item.path}", item.content)
    publication_policy = replace(policy, bindings={key: policy.bindings[key] for key in bindings.values()})
    return HeldOutStudyInputs(bodies, bindings, policy, publication_policy)


def prepare_rank_role_configuration(
    template: bytes, *, template_sha256, rank_root: Path, credentials, guest_uid, guest_gid,
):
    """Stage the exact rank config and credential files; no grade root and no grade write."""
    require_match(type(template) is bytes and 0 < len(template) <= CONFIG_LIMIT
                  and sha256(template).hexdigest() == digest_value(template_sha256)
                  and type(credentials) is GeneratedCredentials, "w5_generated_role_config_template")
    credentials.verify()
    text = template.decode("utf-8")
    data = tomllib.loads(text)
    postgres = data.get("postgres")
    graphs = data.get("graphs")
    require_match(data.get("storage") == {"backend": "postgresql"} and type(postgres) is dict
                  and set(postgres) == {"host", "port", "database", "user", "password_file"}
                  and (postgres["host"], postgres["port"], postgres["database"], postgres["user"])
                  == ("127.0.0.1", PORT, STUDY_DATABASE, PUBLISHER_LOGIN)
                  and type(postgres["password_file"]) is str and Path(postgres["password_file"]).is_absolute()
                  and Path(postgres["password_file"]).name == CREDENTIAL_MEMBER
                  and type(graphs) is list and len(graphs) == 1 and type(graphs[0]) is dict
                  and graphs[0].get("database") == STUDY_DATABASE,
                  "w5_generated_role_config_route")
    require_match(not any(rank_root.iterdir()), "w5_generated_role_config_roots")
    stages = []
    for login, secret, root in ((RANK_LOGIN, credentials.rank, rank_root),):
        config = _render(text, data, login)
        require_match(len(config) <= CONFIG_LIMIT, "w5_generated_role_config_projection")
        publish = bind_guest_member_publisher(root, guest_uid=guest_uid, guest_gid=guest_gid, maximum=CONFIG_LIMIT)
        stages.append((login, config, secret.encode("ascii"), publish))

    results = []
    for login, config, secret, publish in stages:
        credential_pin = publish(CREDENTIAL_MEMBER, secret)
        config_pin = publish(CONFIG_MEMBER, config)
        digest = digest_json(((CONFIG_MEMBER, config_pin),)).removeprefix("sha256:")
        results.append(RoleConfiguration(PostgresAuthority(digest, login), config_pin, credential_pin))
    rank, = results
    return {"rank": rank}


def diagnostic_publisher_command(plan_sha256: str, *, python: Path, tools: Path = TOOLS,
                                 package_root: Path = PACKAGE_ROOT) -> tuple[str, ...]:
    """The diagnostic child's argv: the frozen ``publisher_command`` with ``DIAGNOSTIC_BOOTSTRAP``."""
    require_match(python.is_absolute() and tools.is_absolute() and package_root.is_absolute(),
                  "w5_heldout_publisher_command")
    return (str(python), "-I", "-B", "-c", DIAGNOSTIC_BOOTSTRAP, str(tools), str(package_root), plan_sha256)


def bind_diagnostic_catalog_publisher(
    *, provisioning: DiagnosticProvisioning, inspect: Callable[[str], Mapping[str, Any]], timeout: int = 240,
    run_publisher=run_generated_postgres_publisher, python: Path = Path(sys.executable),
) -> Callable[..., OperationalCatalog]:
    """Return the diagnostic's ``publish_catalog``; it publishes at most once."""
    require_match(type(provisioning) is DiagnosticProvisioning and type(timeout) is int and 0 < timeout <= 300,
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
        study = stage_diagnostic_study_inputs(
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
            roles = prepare_rank_role_configuration(
                template, template_sha256=sha256(template).hexdigest(), rank_root=mounts["rank"]["/postgres-config"],
                credentials=credentials, **guest,
            )
            raw = canonical_bytes({
                "schema": DIAGNOSTIC_SCHEMA, "kind": diagnostic_publication_kind(bodies.commitment),
                "psql": str(provisioning.psql), "catalog_identity": catalog_identity,
                "input_commitment": asdict(bodies.commitment), "public": list(bodies.public),
                "denied": list(bodies.denied), "postgres_home": str(postgres_home), "publications": str(publications),
            })
            publish_member(root, PLAN_NAME, raw)
            (root / REPORT_DIR).mkdir(mode=0o700)
            _write_passfile(passfile, f"127.0.0.1:{PORT}:{STUDY_DATABASE}:{PUBLISHER_LOGIN}:"
                                      f"{credentials.publisher}\n".encode("ascii"))
            command = diagnostic_publisher_command(sha256(raw).hexdigest(), python=python)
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
