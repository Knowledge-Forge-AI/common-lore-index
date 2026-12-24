"""W5 recovery R5b3: P's login on a disposable PostgreSQL and P's publication reads under it (spec 5.1, G.10 R2).

The generated matched cohort is published to SQLite and to the disposable PostgreSQL exactly as in R5a's
``w5_preflight_diagnostic_fit.int.test.py`` (unchanged test support). P's login is then created with the pinned
``GRANTS`` (the study database name is the harness's), and this test checks plan-review finding F6 directly:

- the frozen verification query proves the closed authority, and writes, ``CREATE``, ``TEMPORARY`` tables and
  ``SET ROLE`` all fail under the login;
- P's real read path runs under that login: the frozen ``read_postgres_matched_accepted_publication`` readback through
  ``RankPublicationObserver`` bound to P's own configuration digest, ``bind_matched_postgres`` with no vector
  generation, the capture read through ``bind_matched_provisioning``, and ``measured_public_text``'s rank-text reads,
  which issue no ``SET ROLE``; the requests it builds equal those built over the publisher's own login. The
  provenance readback adapter alone is the fixture's, because the guest's needs the real publisher's retained
  attempts (spec G.10 reading R7).

W5REC-R12 adds the file half of P's reads under the diagnostic host's ownership model: as euid 0, the composition's
own writers leave the publication members root-owned, and a child dropped to the guest uid reads them only after the
handoff ``bind_host.publish`` now makes (spec 8.3 finding, Appendix K.7).
"""

from dataclasses import replace
import os
from pathlib import Path
import re
import sys

import psycopg
import pytest

import w5_preflight_diagnostic_grants as grants
from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_body_fixtures import make_body_identity
from common_lore_index_test_support.retrieval_body_publication_fixture import (
    BodyStoreFixture, publish_body_fixture, write_body_home,
)
from common_lore_index_test_support.retrieval_w5_matched_fixture import EVALUATOR, make_synthetic_archives, synthetic_policy
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_inputs import load_matched_input
from retrieval_w5_matched_observer import config_bytes
from retrieval_w5_matched_postgres import bind_matched_postgres
from retrieval_w5_matched_publications import (
    _PublicationSources, bind_matched_provisioning, full_policy_digest, read_native_capture,
)
from retrieval_w5_publication_readback import read_postgres_matched_accepted_publication
from w5_generated_publication_ownership import give_generated_publications_to_guest
from w5_generated_publication_staging import stage_generated_retained_publication
from w5_preflight_diagnostic_controller import GuestOwner, guest_root
from w5_preflight_diagnostic_inputs import MEASUREMENT_LOGIN
from w5_preflight_diagnostic_requests import build_split_requests, measured_public_text
from w5_retained_publication_runtime import RankPublicationObserver

PROFILE = "sha256:" + "2" * 64
PLAN = "d" * 64
MARKER = "SYNTHETIC_PRIVATE_MARKER"
SECRET = "5" * 48
GUEST = (1000, 1000)


def _connect(database, *, user: str, password: str):
    return psycopg.connect(host=database.host, port=database.port, dbname=database.database, user=user,
                           password=password, autocommit=True, connect_timeout=10)


def _p_home(tmp_path: Path, postgres_home: Path) -> Path:
    """P's configuration: the publisher home's ``body.cloe.toml`` with only its user and password file replaced."""
    home = tmp_path / "measurement-config"
    home.mkdir(mode=0o700)
    credential = home / "pgpass.secret"
    credential.write_text(SECRET)
    credential.chmod(0o600)
    text = (postgres_home / "body.cloe.toml").read_text()
    text, users = re.subn(r'(?m)^user\s*=.*$', f'user = "{MEASUREMENT_LOGIN}"', text)
    text, files = re.subn(r'(?m)^password_file\s*=.*$', f'password_file = "{credential}"', text)
    assert (users, files) == (1, 1)
    (home / "body.cloe.toml").write_text(text)
    return home


def test_p_reads_the_publications_under_its_own_login_and_nothing_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    custody = tmp_path / "custody"
    commitment = make_synthetic_archives().write(custody, include_grade=False)
    inputs = load_matched_input(custody, EVALUATOR, commitment)
    policy, bindings = synthetic_policy()
    identity = make_body_identity()
    source = tmp_path / "captured"
    published = {alias: bindings[alias] for alias in inputs.public_bindings}
    published_policy = replace(policy, bindings={key: policy.bindings[key] for key in published.values()})
    for alias in published:
        (source / alias).mkdir(parents=True)
    for row in inputs.files:
        (source / row.binding / row.path).write_bytes(row.content)
    sqlite_home = write_body_home(tmp_path / "sqlite", source, identity=identity, bindings=published,
                                  policy=published_policy)
    sqlite = BodyStoreFixture(publish_body_fixture(sqlite_home, identity=identity, policy=policy))
    view = materialize_native_search_view(
        tmp_path / "native", manifest=sqlite.published.manifest, bundle=sqlite.published.bundle,
        store=sqlite.published.store, policy=policy, selected_aliases=inputs.public_bindings,
        include_extracted_metadata_for_non_body=False,
    )
    with temporary_postgres() as database:
        postgres_home = write_body_home(tmp_path / "postgres", source, identity=identity, bindings=published,
                                        policy=published_policy, postgres=database)
        postgres = BodyStoreFixture(publish_body_fixture(
            postgres_home, identity=identity, policy=policy, psql_command=database.psql_command,
        ), psql_command=database.psql_command)
        publisher_config = load_graph_registry_config_home(postgres_home)
        assert isinstance(publisher_config, OpsConfig)
        lexical = build_graph_lexical_generation(
            publisher_config, identity.graph_id, authorize_body=True,
            selected_binding_ids=tuple(sorted(policy.selected_binding_ids)),
        )
        assert lexical.result == "published", lexical.refusal_code

        # The pinned grants, on the harness's study database.
        monkeypatch.setattr(grants, "STUDY_DATABASE", database.database)
        with _connect(database, user=database.user, password=database.password) as admin:
            # Fail closed: PUBLIC's default TEMPORARY (and this harness's CREATE on ``public``) reach the login, so
            # the verification refuses and the whole grant transaction rolls back.
            with pytest.raises(ValueError, match="w5_diagnostic_measurement_grants"):
                grants.grant_measurement_login(admin, secret=SECRET)
            assert admin.execute("SELECT count(*) FROM pg_catalog.pg_roles WHERE rolname = %s",
                                 (MEASUREMENT_LOGIN,)).fetchone() == (0,)
            # The diagnostic database's state: ``prepare_generated_postgres`` revokes CONNECT and TEMPORARY from
            # PUBLIC, and a PostgreSQL 15+ database from template0 grants PUBLIC no CREATE on ``public``.
            admin.execute(f'REVOKE CONNECT, TEMPORARY ON DATABASE "{database.database}" FROM PUBLIC')
            admin.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            grants.grant_measurement_login(admin, secret=SECRET)
            grants.verify_measurement_login(admin)
            with pytest.raises(ValueError, match="w5_diagnostic_measurement_login_exists"):
                grants.grant_measurement_login(admin, secret=SECRET)
            lexical_table = admin.execute(
                "SELECT c.relname FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'cloe_lexical' AND c.relkind = 'r' ORDER BY c.relname LIMIT 1").fetchone()[0]

        with _connect(database, user=MEASUREMENT_LOGIN, password=SECRET) as reader:
            assert reader.execute(f'SELECT count(*) >= 0 FROM cloe_lexical."{lexical_table}"').fetchone() == (True,)
            for statement in (f'DELETE FROM cloe_lexical."{lexical_table}"',
                              "CREATE TABLE public.w5_diagnostic_probe (x int)",
                              "CREATE TEMPORARY TABLE w5_diagnostic_probe (x int)",
                              f'SET ROLE "{database.user}"',
                              "CREATE SCHEMA w5_diagnostic_probe"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    reader.execute(statement)

        # P's own read path, under its own login and configuration digest.
        config = load_graph_registry_config_home(_p_home(tmp_path, postgres_home))
        assert isinstance(config, OpsConfig)
        observer = RankPublicationObserver(PostgresAuthority(config_bytes(config).removeprefix("sha256:"),
                                                             MEASUREMENT_LOGIN))
        graph, = config.graphs
        accepted, _receipt, _mapping = read_postgres_matched_accepted_publication(config, graph.id, observer=observer)
        assert str(accepted.repository_id) == postgres.pin.repository_identity

        # The provenance readback adapter is the fixture's (the guest's own adapter also needs the retained
        # publisher attempts, which only the real publisher writes); every other read below is P's login.
        readback = postgres.adapter

        pg_reader = bind_matched_postgres(config, pin=postgres.pin, policy=policy, read_vector_generation=lambda: None)
        sources: _PublicationSources = {
            "sqlite": sqlite.pin, "postgres": postgres.pin, "sqlite_policy": policy, "postgres_policy": policy,
            "expected_policy_sha256": full_policy_digest(policy),
            "read_sqlite_capture": lambda: read_native_capture(view, sqlite.pin, policy),
            "read_postgres_capture": pg_reader,
        }
        provisioning = bind_matched_provisioning(inputs, **sources)
        scope = PrivateMarkerScope.create((MARKER,))
        prepared, text = measured_public_text(config, pin=postgres.pin, observer=observer,
                                              readback_adapter=readback, policy=policy, scope=scope)
        split = build_split_requests(provisioning, prepared, scope=scope, document_attempt_id="w5-diag-document-1",
                                     query_attempt_id="w5-diag-query-1", plan_sha256=PLAN,
                                     artifact_profile_identity=PROFILE)
        # The same requests as over the publisher's login: the login changes the authority, not the bytes.
        reference = build_split_requests(provisioning, postgres.public_text(scope), scope=scope,
                                         document_attempt_id="w5-diag-document-1", query_attempt_id="w5-diag-query-1",
                                         plan_sha256=PLAN, artifact_profile_identity=PROFILE)
        assert (split.document, split.query) == (reference.document, reference.query)
        assert text.run_id == postgres.pin.run_id


def _guest_reads(publications: Path) -> int:
    """Read every member below ``publications`` as P does: the guest uid and gid, no capability, ``/`` the mount.

    A forked child enters ``publications`` with ``chroot``, as P's bind mount makes it P's ``/publications``, drops
    to the guest (``setuid`` from root clears every capability) and opens each file. Exit 0 is success, 13 is a
    ``PermissionError`` (NATIVE10-C's failure on H3) and 1 is anything else.
    """
    pid = os.fork()
    if pid == 0:  # pragma: no cover - the child's coverage is not collected
        code = 1
        try:
            os.chroot(publications)
            os.chdir("/")
            os.setgroups([])
            os.setgid(GUEST[1])
            os.setuid(GUEST[0])
            stack, files = ["/"], 0
            while stack:
                for item in os.scandir(stack.pop()):
                    if item.is_dir(follow_symlinks=False):
                        stack.append(item.path)
                    else:
                        with open(item.path, "rb") as stream:
                            stream.read(1)
                        files += 1
            code = 0 if files else 1
        except PermissionError:
            code = 13
        finally:
            os._exit(code)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status)


@pytest.mark.skipif(not sys.platform.startswith("linux") or os.geteuid() != 0,
                    reason="the diagnostic host's ownership model needs euid 0 on Linux (the integration sandbox)")
def test_p_reads_the_publications_the_diagnostic_wrote_as_root_only_after_the_handoff(tmp_path: Path) -> None:
    """W5REC-R12: the composition's own writers leave root-owned members; the guest reads them after the handoff.

    The three members are written as euid 0 by the functions ``w5_preflight_diagnostic_composition`` calls
    (``write_body_home``, ``publish_body_fixture``, ``stage_generated_retained_publication``); the PostgreSQL
    attempts, which the publisher child writes, are one root-owned file here. Before the handoff the guest cannot
    read them, as P-requests could not on H3. After ``give_generated_publications_to_guest``, the call
    ``bind_host.publish`` now makes, every member is the guest's and readable.
    """
    base = tmp_path.resolve()
    parent = base / "publication"
    parent.mkdir(mode=0o700)
    publications = guest_root(parent, "publications", GuestOwner(*GUEST))
    custody = base / "custody"
    commitment = make_synthetic_archives().write(custody, include_grade=False)
    inputs = load_matched_input(custody, EVALUATOR, commitment)
    policy, bindings = synthetic_policy()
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
    stage_generated_retained_publication(publish_body_fixture(sqlite_home, identity=identity, policy=policy),
                                         publications)
    (publications / "postgres-attempts").mkdir(mode=0o700)
    (publications / "postgres-attempts" / "portable-result.json").write_bytes(b"{}")
    (publications / "postgres-attempts" / "portable-result.json").chmod(0o600)
    members = [path.lstat() for path in publications.rglob("*")]
    assert {path.name for path in publications.iterdir()} == {"sqlite-local", "sqlite-attempts", "postgres-attempts"}
    assert members and {info.st_uid for info in members} == {0}

    assert _guest_reads(publications) == 13
    staged = give_generated_publications_to_guest(publications, guest_uid=GUEST[0], guest_gid=GUEST[1])
    assert staged == len(members)
    assert {(info.st_uid, info.st_gid) for info in (path.lstat() for path in publications.rglob("*"))} == {GUEST}
    assert _guest_reads(publications) == 0
