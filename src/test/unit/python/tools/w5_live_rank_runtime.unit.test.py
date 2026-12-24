"""Prove the live rank runtime reads canonical study state through the owner role in every mode."""

import ast
from collections.abc import Callable
import inspect
import json
from contextlib import AbstractContextManager, contextmanager
from hashlib import sha256
from types import SimpleNamespace
from typing import Any, get_args, get_type_hints

import pytest

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_launch import MatchedLaunchPlan as RealMatchedLaunchPlan
import w5_live_rank_runtime as runtime
import w5_rank_existing_study_role_read as role_read
import w5_role_sources.rank.retrieval_w5_matched_postgres as rank_postgres
import w5_role_sources.rank.w5_retained_publication_runtime as rank_publication


MODES = get_args(get_type_hints(RealMatchedLaunchPlan)["mode"])
PLAN, RECIPE, POLICY, CATALOG_RECORD, WORKER_SOURCE = ("1" * 64, "2" * 64, "3" * 64, "4" * 64, "5" * 64)
AUTHORITY = PostgresAuthority("6" * 64, "fixture_rank_login")
OWNER = "fixture_study_owner"


def test_parametrized_modes_match_the_launch_plan_contract():
    assert MODES == ("synthetic", "held_out")


class FakePlan:
    def __init__(self, mode):
        self.mode = mode
        self.commitment = object()
        self.split_runtime = SimpleNamespace(rank=AUTHORITY)
        self.runtime = SimpleNamespace(worker_source_sha256=WORKER_SOURCE)

    def identity(self):
        return PLAN


class FakeInputs:
    def __init__(self, plan):
        self.commitment = plan.commitment
        self.public_bindings = ("fixture-binding",)

    def is_factory_issued(self):
        return True


class FakeCatalog:
    def __init__(self, owner):
        self.names = SimpleNamespace(owner=owner)

    def to_private_dict(self):
        return {"record": CATALOG_RECORD, "owner": self.names.owner}


class FakeRecipe:
    postgres_graph = "fixture-graph"
    postgres_result_sha256 = "7" * 64

    def __init__(self, events):
        self.events = events

    def verify(self, approved):
        self.events.append(("recipe.verify", approved))


def _bind_runtime(monkeypatch, tmp_path, events):
    """Replace every live boundary with a recorder while keeping the real admission checks."""
    sentinel = object()

    class Observer:
        def __init__(self, authority, *, generated_text_study_owner):
            self.authority, self.owner = authority, generated_text_study_owner
            events.append(("observer", authority, generated_text_study_owner))

    def provenance(readback, *, policy):
        events.append(("readback", readback()))
        return "pg-pin"

    def read_postgres(config, graph, *, observer):
        events.append(("read_postgres", observer))
        return SimpleNamespace(repository_id="fixture-repo"), "receipt", {"mapping": True}

    def bind_postgres(config, **kwargs):
        events.append(("bind_matched_postgres", kwargs))
        return "rank-postgres"

    def prepare(config, **kwargs):
        events.append(("prepare_rank_public_text", kwargs["observer"]))
        return "preparation"

    exchange = SimpleNamespace(request_raw=b"request", ready=SimpleNamespace(request_sha256="8" * 64))
    for name, value in {
        "MatchedLaunchPlan": FakePlan, "MatchedInput": FakeInputs, "StudyCatalog": FakeCatalog,
        "PublicationRecipe": FakeRecipe, "RankPublicationObserver": Observer,
        "full_policy_digest": lambda policy: POLICY, "require_scope": lambda scope: scope,
        "closure_identity": lambda role, sources: "sha256:" + WORKER_SOURCE,
        "ATTEMPT": tmp_path, "PUBLICATIONS": tmp_path, "WORKER_EXCHANGE": tmp_path,
        "bind_retained_sqlite": lambda *a, **k: ("sqlite", SimpleNamespace(manifest=1, bundle=2, store=3)),
        "materialize_native_search_view": lambda *a, **k: "view",
        "verify_publication_provenance_from_adapter": provenance,
        "read_postgres_matched_accepted_publication": read_postgres,
        "retained_inputs": lambda *a: "retained", "AcceptedStoreReadback": lambda *a: a,
        "bind_matched_postgres": bind_postgres, "bind_matched_provisioning": lambda *a, **k: "capture",
        "prepare_rank_public_text": prepare, "publish_worker_request": lambda *a, **k: exchange,
        "expected_matched_worker_admission_sha256": lambda *a, **k: "9" * 64,
        "read_worker_response": lambda *a, **k: "response",
        "bind_worker_ranking_runtime": lambda *a, **k: sentinel,
    }.items():
        monkeypatch.setattr(runtime, name, value)
    return sentinel


def _open(mode, catalog, events):
    plan = FakePlan(mode)
    catalog_sha256 = sha256(canonical_bytes(catalog.to_private_dict())).hexdigest()
    # The fakes stand in for the typed live boundaries, so the call is checked through the widened signature.
    open_live: Callable[..., AbstractContextManager[object]] = runtime.open_live_rank_runtime
    return open_live(
        FakeInputs(plan), plan=plan, approved_plan_sha256=PLAN, sqlite_config="sqlite-config",
        postgres_config="postgres-config", recipe=FakeRecipe(events), approved_recipe_sha256=RECIPE,
        policy="policy", approved_policy_sha256=POLICY, catalog=catalog, approved_catalog_sha256=catalog_sha256,
        scope="scope", attempt_id="attempt", source_closure={"worker": "fixture"},
        check_owner=lambda: events.append(("check_owner",)), check_worker_cleanup=lambda response: None,
    )


@pytest.mark.parametrize("mode", MODES)
def test_every_mode_reads_through_the_study_owner_role(monkeypatch, tmp_path, mode):
    events: list[tuple[Any, ...]] = []
    sentinel = _bind_runtime(monkeypatch, tmp_path, events)
    catalog = FakeCatalog(OWNER)

    with _open(mode, catalog, events) as result:
        assert result is sentinel

    assert [event for event in events if event[0] == "observer"] == [("observer", AUTHORITY, OWNER)]
    (bound,) = [event[1] for event in events if event[0] == "bind_matched_postgres"]
    assert bound["generated_rank_login"] == AUTHORITY.login
    assert bound["study_catalog"] is catalog
    (observer,) = [event[1] for event in events if event[0] == "read_postgres"]
    assert observer.owner == OWNER and observer.authority is AUTHORITY
    assert [event[1] for event in events if event[0] == "prepare_rank_public_text"] == [observer]


@pytest.mark.parametrize("mode", MODES)
def test_owner_equal_to_rank_login_is_refused_in_every_mode(monkeypatch, tmp_path, mode):
    events: list[tuple[Any, ...]] = []
    _bind_runtime(monkeypatch, tmp_path, events)

    with pytest.raises(ValueError, match="^matched_input:w5_rank_runtime_catalog$"):
        with _open(mode, FakeCatalog(AUTHORITY.login), events):
            pass

    assert events == []


def _keyword(source_tree, function, keyword):
    calls = [node for node in ast.walk(source_tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == function]
    assert len(calls) == 1
    (value,) = [item.value for item in calls[0].keywords if item.arg == keyword]
    return value


def test_owner_and_login_are_passed_unconditionally():
    tree = ast.parse(inspect.getsource(runtime.open_live_rank_runtime).lstrip())
    owner = _keyword(tree, "RankPublicationObserver", "generated_text_study_owner")
    login = _keyword(tree, "bind_matched_postgres", "generated_rank_login")

    assert ast.unparse(owner) == "catalog.names.owner"
    assert ast.unparse(login) == "authority.login"


def test_rank_text_with_an_owner_never_reads_directly(monkeypatch):
    calls = []
    repository = "fixture-repository"
    monkeypatch.setattr(rank_publication, "config_bytes", lambda config: "sha256:" + AUTHORITY.configuration_sha256)
    monkeypatch.setattr(rank_publication, "lexical_connection_parameters",
                        lambda config, graph, read_only: SimpleNamespace(user=AUTHORITY.login))
    monkeypatch.setattr(rank_publication, "local_graph_binding",
                        lambda graph: SimpleNamespace(repository_identity=repository))
    monkeypatch.setattr(rank_publication, "postgres_text_query", lambda value: f"SELECT '{value}'")

    @contextmanager
    def scope(params, read_only):
        yield "connection"

    def study_role_read(connection, **kwargs):
        calls.append(kwargs)
        return (json.dumps({"text": "fixture"}),)

    def direct_read(*args):
        raise AssertionError("direct canonical read")

    monkeypatch.setattr(rank_publication, "lexical_connection_scope", scope)
    monkeypatch.setattr(rank_publication, "read_rank_text_from_study_role", study_role_read)
    monkeypatch.setattr(rank_publication.RankPublicationObserver, "_read_payload", direct_read)
    observer = rank_publication.RankPublicationObserver(AUTHORITY, generated_text_study_owner=OWNER)

    assert observer.read_rank_text("config", "graph", f"SELECT '{repository}'") == {"text": "fixture"}
    assert [(call["rank_login"], call["study_owner"]) for call in calls] == [(AUTHORITY.login, OWNER)]


def test_lexical_read_with_a_rank_login_enters_the_owner_role(monkeypatch):
    events: list[object] = []

    class Connection:
        def close(self):
            events.append("close")

    connection = Connection()
    monkeypatch.setattr(rank_postgres, "StudyCatalog", FakeCatalog)
    monkeypatch.setattr(rank_postgres, "open_psycopg_lexical_connection", lambda params: connection)
    monkeypatch.setattr(role_read, "enter_read_only_study_role",
                        lambda opened, **kwargs: events.append((opened, kwargs)))
    bound = SimpleNamespace(generated_rank_login=AUTHORITY.login, study_catalog=FakeCatalog(OWNER))
    params = SimpleNamespace(user=AUTHORITY.login, read_only=True)

    open_read: Callable[..., object] = rank_postgres.MatchedPostgres._open_lexical_read
    assert open_read(bound, params) is connection
    assert events == [(connection, {"rank_login": AUTHORITY.login, "study_owner": OWNER})]
