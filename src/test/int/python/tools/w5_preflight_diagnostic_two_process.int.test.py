"""W5REC-R13: P's two stages as two fresh processes on one real PostgreSQL (ADR 0244; spec 8.3, Appendix K.11).

NATIVE10-C diagnostic 1 on H4 (``11cb31e6``) passed publication, P-requests, admission and both modes, then
P-measure refused ``w5_diagnostic_measurement_requests``: P runs its stages in two one-use containers, each stage
built its private marker scope with a fresh random id, and the id enters every descriptor identity, document record id
and the representation report identity. The earlier integration tests built both stages in one process from one scope.

Here each stage is the guest's real ``main([stage])`` in its own subprocess, with its own ``PYTHONHASHSEED``, scratch,
``TMPDIR``, input and output roots. Every stage input comes from ``encode_measurement_input`` with the run's one
``privacy_scope_id``, as the controller writes them. Only ``guest.ROOTS`` and ``guest.MEASUREMENT_LOGIN`` are
rebound: the login is unique to this test because a PostgreSQL role is cluster-wide.
"""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest

import w5_preflight_diagnostic_grants as grants
from common_lore_index.ops.config_local import (
    LocalSqliteConfig, build_local_sqlite_config_from_payload, load_graph_registry_config_home,
    sqlite_graph_database_path,
)
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_body_fixtures import make_body_identity
from common_lore_index_test_support.retrieval_body_publication_fixture import publish_body_fixture, write_body_home
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    EVALUATOR, make_synthetic_archives, synthetic_policy,
)
from common_lore_index_test_support.w5_public_text_artifacts import synthetic_raw_component
from retrieval_body_study_files import publish_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import load_matched_input
from retrieval_w5_matched_launch import EVALUATOR_MEMBER
from retrieval_w5_matched_observer import config_bytes
from runner_coverage_observer import launch_observed_process
from w5_generated_publication_controls import bind_generated_publication_controls
from w5_generated_publication_staging import stage_generated_retained_publication
from w5_preflight_diagnostic_identities import MEMBER as IDENTITIES_MEMBER
from w5_preflight_diagnostic_inputs import (
    COMMITMENT_FIELDS, INPUT_MEMBER, MEASUREMENT_MEMBER, MODES, REQUEST_MEMBERS, VERIFIER_MEMBERS,
    encode_measurement_input,
)
from w5_preflight_diagnostic_output import read_measurement
from w5_preflight_diagnostic_verifier import verify_split_response
from w5_publication_controls_binding import measure_sqlite_route
from w5_publication_policy_loader import POLICY_MEMBER
from w5_publication_route_loader import RECIPE_MEMBER, SQLITE_CONFIG_MEMBER

PROFILE_HEX = "2" * 64
PLAN = "d" * 64
MARKER = "SYNTHETIC_PRIVATE_MARKER"
SECRET = "5" * 48
ATTEMPTS = {"document": "w5-diag-document-1", "query": "w5-diag-query-1"}
# The guest's real entry, with only its fixed roots and its login rebound for this harness.
DRIVER = """
import json, sys
from pathlib import Path
import w5_preflight_diagnostic_guest as guest
guest.ROOTS = {name: Path(path) for name, path in json.loads(sys.argv[2]).items()}
guest.MEASUREMENT_LOGIN = sys.argv[3]
sys.exit(guest.main([sys.argv[1]]))
"""


def _p_home(base: Path, postgres_home: Path, login: str) -> Path:
    """P's configuration: the publisher home's ``body.cloe.toml`` with only its user and password file replaced."""
    home = base / "measurement-config"
    home.mkdir(mode=0o700)
    credential = home / "pgpass.secret"
    credential.write_text(SECRET)
    credential.chmod(0o600)
    text = (postgres_home / "body.cloe.toml").read_text()
    text, users = re.subn(r"(?m)^user\s*=.*$", f'user = "{login}"', text)
    text, files = re.subn(r"(?m)^password_file\s*=.*$", f'password_file = "{credential}"', text)
    assert (users, files) == (1, 1)
    (home / "body.cloe.toml").write_text(text)
    return home


def _publish(base: Path, database: Any, inputs: Any, policy: Any, bindings: Any) -> tuple[dict[str, Path], Path, dict]:
    """The generated cohort's SQLite and PostgreSQL publications, retained in one root, and their controls."""
    parent = base / "publication"
    parent.mkdir(mode=0o700)
    dirs = {name: parent / name for name in ("evaluator", "publications", "controls")}
    for path in dirs.values():
        path.mkdir(mode=0o700)
    publications = dirs["publications"]
    identity = make_body_identity()
    source = base / "captured"
    published = {alias: bindings[alias] for alias in inputs.public_bindings}
    published_policy = replace(policy, bindings={key: policy.bindings[key] for key in published.values()})
    for alias in published:
        (source / alias).mkdir(parents=True)
    for row in inputs.files:
        (source / row.binding / row.path).write_bytes(row.content)
    sqlite_home = write_body_home(publications / "sqlite-local", source, identity=identity, bindings=published,
                                  policy=published_policy)
    sqlite_result = stage_generated_retained_publication(
        publish_body_fixture(sqlite_home, identity=identity, policy=policy), publications)
    sqlite_config = load_graph_registry_config_home(sqlite_home)
    assert isinstance(sqlite_config, LocalSqliteConfig)
    sqlite_graph, = sqlite_config.graphs
    postgres_home = write_body_home(base / "postgres", source, identity=identity, bindings=published,
                                    policy=published_policy, postgres=database)
    accepted = publish_body_fixture(postgres_home, identity=identity, policy=policy, psql_command=database.psql_command)
    publisher_config = load_graph_registry_config_home(postgres_home)
    assert isinstance(publisher_config, OpsConfig)
    lexical = build_graph_lexical_generation(publisher_config, identity.graph_id, authorize_body=True,
                                             selected_binding_ids=tuple(sorted(policy.selected_binding_ids)))
    assert lexical.result == "published", lexical.refusal_code
    pg_result = stage_generated_retained_publication(accepted, publications)
    output = base / "pg-output"
    output.mkdir(mode=0o700)
    catalog = b"{}"
    publish_member(output, "study-catalog.json", catalog)
    report = canonical_bytes({"schema": "cloe-w5-generated-postgres-publication-v1", "graph_id": identity.graph_id,
                              "retained_result_sha256": pg_result,
                              "study_catalog_sha256": hashlib.sha256(catalog).hexdigest()})
    publish_member(output, "publisher-result.json", report)
    fixture = SimpleNamespace(mounts={"rank": {"/publications": publications}},
                              sqlite_database=sqlite_graph_database_path(sqlite_config, sqlite_graph),
                              projection_policy=policy, sqlite_result_sha256=sqlite_result)
    files = bind_generated_publication_controls(fixture, postgres_output=output,
                                                postgres_report_sha256=hashlib.sha256(report).hexdigest())
    for name, raw in {RECIPE_MEMBER: files.recipe, SQLITE_CONFIG_MEMBER: files.sqlite_config,
                      POLICY_MEMBER: files.profile}.items():
        publish_member(dirs["controls"], name, raw)
    # The route digest is over the absolute paths P sees, so it is measured here as P's ``_route`` does.
    guest_sqlite = build_local_sqlite_config_from_payload(
        json.loads(files.sqlite_config), config_path=str(dirs["controls"] / SQLITE_CONFIG_MEMBER),
        config_home=str(publications / "sqlite-local"), config_files=(SQLITE_CONFIG_MEMBER,))
    digests = {"recipe_sha256": hashlib.sha256(files.recipe).hexdigest(),
               "sqlite_config_sha256": hashlib.sha256(files.sqlite_config).hexdigest(),
               "policy_sha256": hashlib.sha256(files.profile).hexdigest(),
               "sqlite_route_sha256": measure_sqlite_route(guest_sqlite, sqlite_graph.id, publications)}
    return dirs, postgres_home, digests


def _tree(root: Path) -> list[tuple[str, str]]:
    return sorted((str(path.relative_to(root)), hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "")
                  for path in root.rglob("*"))


def test_p_requests_and_measure_agree_across_two_processes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = tmp_path.resolve()
    custody = base / "custody"
    commitment = make_synthetic_archives().write(custody, include_grade=False)
    inputs = load_matched_input(custody, EVALUATOR, commitment)
    policy, bindings = synthetic_policy()
    login = "w5_diagnostic_measure_" + secrets.token_hex(4)
    driver = base / "driver.py"
    driver.write_text(DRIVER)
    with temporary_postgres() as database:
        dirs, postgres_home, publication = _publish(base, database, inputs, policy, bindings)
        (dirs["evaluator"] / EVALUATOR_MEMBER).write_bytes((custody / EVALUATOR).read_bytes())
        monkeypatch.setattr(grants, "STUDY_DATABASE", database.database)
        monkeypatch.setattr(grants, "MEASUREMENT_LOGIN", login)
        with psycopg.connect(host=database.host, port=database.port, dbname=database.database, user=database.user,
                             password=database.password, autocommit=True, connect_timeout=10) as admin:
            admin.execute(f'REVOKE CONNECT, TEMPORARY ON DATABASE "{database.database}" FROM PUBLIC')
            admin.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            grants.grant_measurement_login(admin, secret=SECRET)
        p_config = _p_home(base, postgres_home, login)
        measurement_config = load_graph_registry_config_home(p_config)
        assert isinstance(measurement_config, OpsConfig)
        authority = config_bytes(measurement_config).removeprefix("sha256:")
        scope_id = "ptscope1:" + secrets.token_hex(32)

        def stage(name: str, kind: str, seed: str, *, scope: str = scope_id, digests: dict | None = None,
                  relayed: dict[str, bytes] | None = None) -> tuple[subprocess.CompletedProcess, Path]:
            run = base / name
            run.mkdir(mode=0o700)
            roots = {"controls": dirs["controls"], "evaluator": dirs["evaluator"],
                     "publications": dirs["publications"], "postgres_config": p_config}
            for key in ("input", "output", "scratch"):
                roots[key] = run / key
                roots[key].mkdir(mode=0o700)
            raw = encode_measurement_input(
                stage=kind, plan_sha256=PLAN, attempt_ids=ATTEMPTS, artifact_profile_sha256=PROFILE_HEX,
                input_commitment={field: getattr(commitment, field) for field in COMMITMENT_FIELDS},
                authority_sha256=authority, publication=publication, private_markers=[MARKER],
                privacy_scope_id=scope, request_sha256=digests)
            for member, data in {INPUT_MEMBER: raw, **(relayed or {})}.items():
                publish_member(roots["input"], member, data)
            env = {**os.environ, "PYTHONHASHSEED": seed, "TMPDIR": str(roots["scratch"]),
                   "PYTHONPATH": os.pathsep.join(item for item in sys.path if item)}
            result = launch_observed_process(
                [sys.executable, str(driver), kind, json.dumps({key: str(path) for key, path in roots.items()}), login],
                family="cli_module", pid_namespace_relation="shared", env=env, text=True, timeout=600, cwd=str(run))
            return result, roots["output"]

        before = _tree(dirs["publications"])
        outputs = {}
        for name, seed in (("requests-a", "1"), ("requests-b", "3")):
            result, output = stage(name, "requests", seed)
            assert result.returncode == 0, result.stderr[-6000:]
            outputs[name] = {member: (output / member).read_bytes()
                             for member in (*REQUEST_MEMBERS.values(), IDENTITIES_MEMBER)}
        # Two processes, two hash seeds, two scratch roots: the same R_D, R_Q and identities, byte for byte.
        assert outputs["requests-a"] == outputs["requests-b"]
        assert _tree(dirs["publications"]) == before
        requests = {mode: outputs["requests-a"][REQUEST_MEMBERS[mode]] for mode in MODES}
        assert not any(scope_id.encode() in raw or MARKER.encode() in raw for raw in requests.values())
        digests = {mode: hashlib.sha256(requests[mode]).hexdigest() for mode in MODES}
        relayed = {}
        for mode in MODES:
            raw = synthetic_raw_component(base / f"worker-{mode}", requests[mode])
            relayed[VERIFIER_MEMBERS[mode]] = verify_split_response(
                mode=mode, request_raw=requests[mode], members=dict(raw.members),
                expected_request_sha256=raw.digests["request"],
                expected_controller_admission_sha256=raw.digests["admission"],
                expected_artifact_profile_identity="sha256:" + PROFILE_HEX, expected_source_closure=dict(raw.closure))
        result, output = stage("measure", "measure", "2", digests=digests, relayed=relayed)
        assert result.returncode == 0, result.stderr[-6000:]
        assert sorted(path.name for path in output.iterdir()) == [MEASUREMENT_MEMBER]
        measurement = read_measurement((output / MEASUREMENT_MEMBER).read_bytes())
        assert measurement["commitment_sha256"] == commitment.evaluation_sha256
        # H4's failure through the real entry: a measure stage under another fresh scope id rebuilds other bytes.
        other = "ptscope1:" + secrets.token_hex(32)
        result, output = stage("measure-other", "measure", "4", scope=other, digests=digests, relayed=relayed)
        assert result.returncode != 0 and "w5_diagnostic_measurement_requests" in result.stderr
        assert not any(output.iterdir())
