"""Prove the study scope is awaited and closed through direct catalog queries; an in-memory cluster, no PostgreSQL."""

from contextlib import contextmanager

import pytest
from psycopg import OperationalError

from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE, GRADE_LOGIN, PUBLISHER_LOGIN, RANK_LOGIN, STUDY_DATABASE
import w5_heldout_study_scope as scope

DATABASE = DatabaseAttachment("a" * 64, "sha256:" + "1" * 64, "rc010-w5-scope-fixture", ("-c", "fixture"), ())
ROUTE = (BOOTSTRAP_ROUTE.database, BOOTSTRAP_ROUTE.supervisor, BOOTSTRAP_ROUTE.supervisor,
         BOOTSTRAP_ROUTE.server_version_number, True)


class Cluster:
    """Only the statements the scope module issues; every other statement fails the test."""

    def __init__(self, *, observer_login=False, sticky=(), route=ROUTE):
        self.databases = {"postgres", "template0", "template1", STUDY_DATABASE}
        self.roles = {"postgres": True, PUBLISHER_LOGIN: False, RANK_LOGIN: False, GRADE_LOGIN: observer_login,
                      scope.STUDY_OWNER: False}
        self.sticky, self.route, self.statements = set(sticky), route, []
        self.autocommit = True

    def execute(self, query, params=None):
        text = query if type(query) is str else query.as_string(None)
        compact = " ".join(text.split())
        self.statements.append(compact)
        if compact.startswith("SELECT pg_catalog.current_database()"):
            return Row(self.route)
        if compact.startswith("SELECT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = %s AND rolcanlogin)"):
            return Row((self.roles.get(params[0], False),))
        if compact.startswith("DROP DATABASE IF EXISTS"):
            assert compact.endswith("WITH (FORCE)")
            self.databases.discard(compact.split('"')[1])
            return Row(None)
        if compact.startswith("DROP ROLE IF EXISTS"):
            name = compact.split('"')[1]
            if name not in self.sticky:
                self.roles.pop(name, None)
            return Row(None)
        if compact.startswith("SELECT NOT EXISTS (SELECT FROM pg_catalog.pg_database"):
            database, observer, roles = params
            return Row((database not in self.databases, observer not in self.roles,
                        not set(roles) & set(self.roles)))
        raise AssertionError(compact)


class Row:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


def supervisor(cluster, *, refusals=0, owned=True):
    calls = []

    def supervise(*, database, inspect, route, port, postgres_uid):
        calls.append((database, route, port, postgres_uid))
        remaining = [refusals]

        @contextmanager
        def open_admin():
            if remaining[0]:
                remaining[0] -= 1
                raise OperationalError("fixture cluster not ready")
            yield cluster

        return open_admin, lambda: owned

    return supervise, calls


def closer(cluster, **options):
    supervise, calls = supervisor(cluster, **options)
    clock = iter(range(1000))
    return scope.StudyScopeCloser(lambda _identifier: {}, 5439, 70, timeout=5, supervise=supervise,
                                  now=lambda: float(next(clock)), pause=lambda _seconds: None), calls


def test_closure_drops_catalog_then_logins_and_queries_their_absence_directly():
    cluster = Cluster(observer_login=True)
    close, calls = closer(cluster, refusals=2)
    closure = close(DATABASE)
    assert closure == scope.ScopeClosure(True, True, True, True) and closure.closed() and close.closure == closure
    assert calls == [(DATABASE, BOOTSTRAP_ROUTE, 5439, 70)]
    assert STUDY_DATABASE not in cluster.databases and set(cluster.roles) == {"postgres"}
    drops = [statement for statement in cluster.statements if statement.startswith("DROP")]
    assert drops[0] == f'DROP DATABASE IF EXISTS "{STUDY_DATABASE}" WITH (FORCE)'
    assert drops[1:] == [f'DROP ROLE IF EXISTS "{role}"' for role in scope.STUDY_ROLES]
    assert cluster.statements[0].startswith("SELECT pg_catalog.current_database()")
    assert cluster.statements[-1].startswith("SELECT NOT EXISTS")
    with pytest.raises(ValueError, match="w5_heldout_scope_replay"):
        close(DATABASE)


def test_closure_reports_a_surviving_observer_login_and_never_infers_absence():
    cluster = Cluster(sticky={GRADE_LOGIN})
    closure = scope.close_study_scope(cluster, verify_owned_database=lambda: True)
    assert closure == scope.ScopeClosure(True, False, False, False) and not closure.closed()
    with pytest.raises(ValueError, match="w5_heldout_study_scope_open"):
        scope.require_closed(closure)


def test_closure_refuses_a_foreign_route_or_unowned_endpoint_before_dropping_anything():
    for cluster, owned in ((Cluster(route=("study", "postgres", "postgres", 160016, True)), True), (Cluster(), False)):
        with pytest.raises(ValueError, match="w5_transition_database"):
            scope.close_study_scope(cluster, verify_owned_database=lambda: owned)
        assert not any(statement.startswith("DROP") for statement in cluster.statements)


def test_await_admin_ready_waits_then_verifies_the_bootstrap_route_and_times_out():
    cluster = Cluster()
    supervise, calls = supervisor(cluster, refusals=3)
    clock = iter(range(1000))
    scope.await_admin_ready(DATABASE, inspect=lambda _i: {}, port=5439, postgres_uid=70, timeout=10,
                            supervise=supervise, now=lambda: float(next(clock)), pause=lambda _s: None)
    assert calls == [(DATABASE, BOOTSTRAP_ROUTE, 5439, 70)] and cluster.statements[-1].startswith("SELECT pg_catalog")
    supervise, _ = supervisor(Cluster(), refusals=100)
    clock = iter(range(1000))
    with pytest.raises(ValueError, match="w5_generated_postgres_not_ready"):
        scope.await_admin_ready(DATABASE, inspect=lambda _i: {}, port=5439, postgres_uid=70, timeout=3,
                                supervise=supervise, now=lambda: float(next(clock)), pause=lambda _s: None)


def test_scope_closes_on_every_exit_and_an_open_scope_fails_a_completed_run():
    closed = []

    def close(database, closure=scope.ScopeClosure(True, True, False, True)):
        closed.append(database)
        return closure

    assert scope.run_in_study_scope(DATABASE, lambda: b"terminal", close_scope=close) == b"terminal"

    def refuse():
        raise ValueError("matched_input:w5_fixture_refusal")

    with pytest.raises(ValueError, match="w5_fixture_refusal") as raised:
        scope.run_in_study_scope(DATABASE, refuse, close_scope=close)
    assert not getattr(raised.value, "__notes__", None) and closed == [DATABASE, DATABASE]
    def open_catalog(database):
        return close(database, scope.ScopeClosure(False, True, False, True))

    with pytest.raises(ValueError, match="w5_heldout_study_scope_open"):
        scope.run_in_study_scope(DATABASE, lambda: b"terminal", close_scope=open_catalog)


def test_a_closure_failure_after_a_refusal_is_a_bounded_note_on_the_original_error():
    def unreachable(_database):
        raise OSError("/private/path/to/socket")

    def refuse():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt) as raised:
        scope.run_in_study_scope(DATABASE, refuse, close_scope=unreachable)
    assert raised.value.__notes__ == ["study scope closure failed: OSError"]
