"""Await and close the disposable PostgreSQL study scope through the owned admin route.

The closure queries the owned cluster directly: it drops the study database and every study login, then reads
``pg_database`` and ``pg_roles`` to prove the catalog and the observer login are absent. It runs while the
database container is still running, so absence is observed, never inferred from container removal.
Cohort-neutral: no test support and no qualification module is imported.
"""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
import re
from time import monotonic, sleep
from typing import Any

from psycopg import OperationalError, sql

from retrieval_public_text_study_schema import OWNER as STUDY_OWNER
from retrieval_w5_matched_inputs import require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE, GRADE_LOGIN, PUBLISHER_LOGIN, RANK_LOGIN, STUDY_DATABASE
from w5_native_postgres_supervision import bind_postgres_supervision
from w5_postgres_grade_transition import verify_admin_route

OBSERVER_LOGIN = GRADE_LOGIN
STUDY_ROLES = (GRADE_LOGIN, RANK_LOGIN, PUBLISHER_LOGIN, STUDY_OWNER)
_CODE = re.compile(r"(?:matched_input:)?w5_[a-z0-9_:]{1,120}\Z")


def wait_for_admin(stack, open_admin, *, now, pause, timeout):
    """Enter the owned admin connection once the cluster accepts it, within a bounded deadline."""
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


@dataclass(frozen=True, slots=True)
class ScopeClosure:
    """Direct observations of the owned cluster after the study scope was closed."""

    catalog_absent: bool
    observer_absent: bool
    observer_was_login: bool
    logins_absent: bool

    def closed(self) -> bool:
        return self.catalog_absent is True and self.observer_absent is True and self.logins_absent is True


def close_study_scope(connection, *, verify_owned_database: Callable[[], bool]) -> ScopeClosure:
    """Drop the study catalog and study logins, then query both catalogs for their absence."""
    verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_owned_database)
    login = connection.execute("""
        SELECT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = %s AND rolcanlogin)
    """, (OBSERVER_LOGIN,)).fetchone()
    require_match(type(login) is tuple and len(login) == 1 and type(login[0]) is bool, "w5_heldout_scope_observer")
    connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(STUDY_DATABASE)))
    for role in STUDY_ROLES:
        connection.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))
    verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_owned_database)
    state = connection.execute("""
        SELECT NOT EXISTS (SELECT FROM pg_catalog.pg_database WHERE datname = %s),
               NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = %s),
               NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = ANY(%s))
    """, (STUDY_DATABASE, OBSERVER_LOGIN, list(STUDY_ROLES))).fetchone()
    require_match(type(state) is tuple and len(state) == 3 and all(type(value) is bool for value in state),
                  "w5_heldout_scope_state")
    return ScopeClosure(state[0], state[1], login[0], state[2])


@dataclass(slots=True)
class StudyScopeCloser:
    """Close one run's study scope once, keeping the observation for failure verification."""

    inspect: Callable[[str], dict]
    port: int
    postgres_uid: int
    timeout: int = 20
    supervise: Callable[..., Any] = bind_postgres_supervision
    now: Callable[[], float] = monotonic
    pause: Callable[[float], None] = sleep
    closure: ScopeClosure | None = field(default=None, init=False)

    def __call__(self, database: DatabaseAttachment) -> ScopeClosure:
        require_match(self.closure is None, "w5_heldout_scope_replay")
        open_admin, verify = self.supervise(database=database, inspect=self.inspect, route=BOOTSTRAP_ROUTE,
                                            port=self.port, postgres_uid=self.postgres_uid)
        with ExitStack() as stack:
            connection = wait_for_admin(stack, open_admin, now=self.now, pause=self.pause, timeout=self.timeout)
            closure = close_study_scope(connection, verify_owned_database=verify)
        self.closure = closure
        return closure


def await_admin_ready(
    database: DatabaseAttachment, *, inspect, port, postgres_uid, timeout=20, supervise=bind_postgres_supervision,
    now=monotonic, pause=sleep,
) -> None:
    """Return once the owned cluster answers on its supervised bootstrap route."""
    open_admin, verify = supervise(database=database, inspect=inspect, route=BOOTSTRAP_ROUTE, port=port,
                                   postgres_uid=postgres_uid)
    with ExitStack() as stack:
        connection = wait_for_admin(stack, open_admin, now=now, pause=pause, timeout=timeout)
        verify_admin_route(connection, BOOTSTRAP_ROUTE, verify)


def require_closed(closure: object) -> None:
    require_match(type(closure) is ScopeClosure and closure.closed(), "w5_heldout_study_scope_open")


def run_in_study_scope(database: DatabaseAttachment, body: Callable[[], Any], *,
                       close_scope: Callable[[DatabaseAttachment], ScopeClosure]):
    """Run ``body`` and close the study scope on every exit while the database container still runs.

    A closure failure fails a successful run. After a failed run it is attached to the primary error as a
    note, so the original refusal stays the reported cause.
    """
    try:
        result = body()
    except BaseException as error:
        try:
            require_closed(close_scope(database))
        except Exception as closure_error:
            text = str(closure_error)
            reason = text if _CODE.fullmatch(text) else type(closure_error).__name__
            error.add_note("study scope closure failed: " + reason)
        raise
    require_closed(close_scope(database))
    return result
