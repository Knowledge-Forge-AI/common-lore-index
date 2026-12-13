"""Prove the W2-BUILD-6 store roles: the route census, the store-role shape, the boundary and the role epoch.

Every home here is a generated SQLite or PostgreSQL configuration written by the in-tree mixed-v1 home writers; no
store is published and no database is opened. Live pins, publications and views are covered by
``w2_setup.int.test.py``.
"""

from __future__ import annotations

from dataclasses import fields, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index_test_support.w2_council_intake_world import refused, sha
from retrieval_evaluation_mixed_homes import write_mixed_v1_postgres_home, write_mixed_v1_sqlite_home
from retrieval_evaluation_mixed_policy import MIXED_V1_BINDING_IDS
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_store_roles as store_roles
from retrieval_evaluation_w2_store_roles import ROLE_ROUTES, STORE_ARMS, StoreRole, role_epoch

DESTINATION = sha(b"generated destination")
NO_POLICY: Any = None


def _role(**changes: Any) -> StoreRole:
    values: dict[str, Any] = {
        "arm": "postgres_native_fts:postgresql", "generation": 1, "store": "postgres_lexical",
        "backend": "postgresql", "login": "generated_login", "database": "generated_lexical",
        "config_sha256": sha(b"generated config"), "admitted_bindings": ("companion", "core"),
        "denied_bindings": ("mailbox",),
    }
    return StoreRole(**(values | changes))


def _home(root: Path, aliases: tuple[str, ...], *, backend: str = "sqlite") -> Path:
    working = root / "working"
    for alias in aliases:
        (working / alias).mkdir(parents=True, exist_ok=True)
    if backend == "sqlite":
        return write_mixed_v1_sqlite_home(root / "home", working, declared_aliases=aliases)
    return write_mixed_v1_postgres_home(root / "home", working, database="generated_graph", user="generated_login",
                                        password="generated-secret", declared_aliases=aliases)


def _pin(admitted: tuple[str, ...], denied: tuple[str, ...]) -> Any:
    return SimpleNamespace(admitted_public_bindings=frozenset(MIXED_V1_BINDING_IDS[a] for a in admitted),
                           denied_bindings={MIXED_V1_BINDING_IDS[a]: "binding_privacy_not_authorized" for a in denied})


def test_the_route_census_matches_the_acceptance_role_census() -> None:
    assert tuple(ROLE_ROUTES) == W3_DEFAULT_ARMS[3:]
    assert tuple(STORE_ARMS) == W3_DEFAULT_ARMS[1:]
    assert set(STORE_ARMS.values()) == set(store_roles.STORE_KINDS)
    assert store_roles.STORE_ALIASES["postgres_lexical"] == ("core", "companion")
    assert set(store_roles.STORE_ALIASES["sqlite_graph"]) == {"core", "companion", "feeds", "mailbox"}


def test_a_store_role_holds_the_read_authority_and_no_password() -> None:
    role = _role()
    assert role.to_dict() == {
        "arm": "postgres_native_fts:postgresql", "generation": 1, "store": "postgres_lexical",
        "backend": "postgresql", "login": "generated_login", "database": "generated_lexical",
        "config_sha256": sha(b"generated config"), "admitted_bindings": ["companion", "core"],
        "denied_bindings": ["mailbox"],
    }
    sqlite = _role(arm="captured_projection_reference:sqlite", store="sqlite_graph", backend="sqlite", login=None,
                   database=None, admitted_bindings=("companion", "core", "feeds"))
    assert sqlite.to_dict()["login"] is None and "password" not in str(sqlite.to_dict())


@pytest.mark.parametrize(("changes", "code"), [
    ({"arm": "current_graph_baseline:postgresql", "store": "postgres_graph"}, "w2_store_roles:role"),
    ({"arm": "native_tools_baseline"}, "w2_store_roles:role"),
    ({"store": "postgres_graph"}, "w2_store_roles:role"),
    ({"backend": "sqlite"}, "w2_store_roles:role"),
    ({"generation": 3}, "w2_store_roles:role"),
    ({"generation": True}, "w2_store_roles:role"),
    ({"login": None}, "w2_store_roles:role"),
    ({"database": ""}, "w2_store_roles:role"),
    ({"login": "x" * 64}, "w2_store_roles:role"),
    ({"config_sha256": "generated config"}, "w2_store_roles:role"),
    ({"admitted_bindings": ("core", "companion")}, "w2_store_roles:boundary"),
    ({"admitted_bindings": ("companion", "core", "feeds")}, "w2_store_roles:boundary"),
    ({"admitted_bindings": ("companion", "core", "mailbox")}, "w2_store_roles:boundary"),
    ({"admitted_bindings": ()}, "w2_store_roles:boundary"),
    ({"denied_bindings": ()}, "w2_store_roles:boundary"),
    ({"denied_bindings": ("feeds",)}, "w2_store_roles:boundary"),
])
def test_a_malformed_store_role_is_refused(changes: dict[str, Any], code: str) -> None:
    refused(code, lambda: _role(**changes))


def test_a_sqlite_role_carries_no_login_and_a_graph_role_needs_a_body_alias() -> None:
    graph = {"arm": "captured_projection_reference:sqlite", "store": "sqlite_graph", "backend": "sqlite",
             "login": None, "database": None}
    refused("w2_store_roles:role", lambda: _role(**(graph | {"login": "generated_login"})))
    refused("w2_store_roles:boundary", lambda: _role(**(graph | {"admitted_bindings": ("feeds",)})))
    assert _role(**(graph | {"admitted_bindings": ("core",)})).admitted_bindings == ("core",)


def test_the_role_epoch_is_deterministic_and_binds_every_field_and_the_destination() -> None:
    role = _role()
    epoch = role_epoch(role, DESTINATION)
    assert epoch == role_epoch(_role(), DESTINATION) and epoch.startswith("sha256:")
    variants: dict[str, dict[str, Any] | None] = {
        "arm": {"arm": "captured_projection_reference:postgresql", "store": "postgres_graph",
                "admitted_bindings": ("companion", "core", "feeds")},
        "generation": {"generation": 2}, "store": None, "backend": None,
        "login": {"login": "other_login"}, "database": {"database": "other_database"},
        "config_sha256": {"config_sha256": sha(b"other config")},
        "admitted_bindings": {"admitted_bindings": ("core",)}, "denied_bindings": None,
    }
    assert set(variants) == {item.name for item in fields(StoreRole)}
    seen = {epoch}
    for changes in variants.values():
        if changes is not None:
            seen.add(role_epoch(replace(role, **changes), DESTINATION))
    seen.add(role_epoch(role, sha(b"advanced destination")))
    assert len(seen) == 1 + sum(value is not None for value in variants.values()) + 1
    refused("w2_store_roles:role", lambda: role_epoch(role.to_dict(), DESTINATION))  # type: ignore[arg-type]
    refused("w2_store_roles_destination:invalid_sha256", lambda: role_epoch(role, "generated destination"))


def test_the_configuration_digest_covers_the_home_configuration_bytes(tmp_path: Path) -> None:
    home = _home(tmp_path.resolve(), ("core", "companion"))
    first = store_roles.config_sha256(load_graph_registry_config_home(home))
    assert first == store_roles.config_sha256(load_graph_registry_config_home(home))
    config_file = home / "repomap.local.cloe.toml"
    config_file.write_text(config_file.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert store_roles.config_sha256(load_graph_registry_config_home(home)) != first


def test_the_boundary_follows_the_declared_aliases_and_always_denies_the_mailbox(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    graph = load_graph_registry_config_home(_home(root / "graph", ("core", "companion", "mailbox")))
    assert store_roles.declared_aliases(graph) == ("companion", "core", "mailbox")
    store_roles.check_boundary("sqlite_graph", _pin(("companion", "core"), ("mailbox",)), graph)
    for pin in (_pin(("companion", "core", "mailbox"), ()), _pin(("core",), ("mailbox",)),
                _pin(("companion", "core"), ()), _pin(("companion", "core", "feeds"), ("mailbox",))):
        refused("w2_store_roles:boundary", lambda pin=pin: store_roles.check_boundary("sqlite_graph", pin, graph))
    refused("w2_store_roles:boundary", lambda: store_roles.check_boundary(
        "postgres_lexical", _pin(("companion", "core"), ("mailbox",)), graph))
    lexical = load_graph_registry_config_home(_home(root / "lexical", ("core", "companion"), backend="postgresql"))
    store_roles.check_boundary("postgres_lexical", _pin(("companion", "core"), ("mailbox",)), lexical)
    feeds_only = load_graph_registry_config_home(_home(root / "feeds", ("feeds",)))
    refused("w2_store_roles:boundary", lambda: store_roles.check_boundary(
        "sqlite_graph", _pin(("feeds",), ("mailbox",)), feeds_only))


def _view_state(aliases: tuple[str, ...]) -> Any:
    bindings = [SimpleNamespace(binding_id=MIXED_V1_BINDING_IDS[alias]) for alias in aliases]
    return SimpleNamespace(manifest=SimpleNamespace(bindings=bindings), bundle=None, store=None)


@pytest.mark.parametrize(("excluded", "paths", "accepted"), [
    (("feeds", "mailbox"), ("core/a.txt", "companion/b.txt", "feeds/.extracted-metadata/c.json"), True),
    (("feeds",), ("core/a.txt",), False),
    (("feeds", "mailbox", "core"), ("companion/b.txt",), False),
    (("feeds", "mailbox"), ("core/a.txt", "mailbox/d.txt"), False),
    (("feeds", "mailbox"), ("core/a.txt", "mailbox/.extracted-metadata/d.json"), False),
    (("feeds", "mailbox"), ("core/a.txt", "feeds/c.txt"), False),
])
def test_the_native_view_excludes_exactly_feeds_and_mailbox_bodies(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, excluded: tuple[str, ...], paths: tuple[str, ...],
        accepted: bool) -> None:
    view = SimpleNamespace(excluded_bindings={MIXED_V1_BINDING_IDS[alias]: "generated" for alias in excluded},
                           selected_relative_paths=paths)
    monkeypatch.setattr(store_roles, "materialize_native_search_view", lambda *_args, **_kwargs: view)
    state = _view_state(("core", "companion", "feeds", "mailbox"))

    def build() -> object:
        return store_roles.native_view(state, tmp_path / "native", policy=NO_POLICY, create=True)

    if accepted:
        assert build() is view
    else:
        refused("w2_store_roles:view_boundary", build)


def test_the_native_view_follows_the_declared_bindings_and_needs_a_fresh_root(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    view: Any = SimpleNamespace(excluded_bindings={MIXED_V1_BINDING_IDS["feeds"]: "generated"},
                                selected_relative_paths=("core/a.txt",))
    monkeypatch.setattr(store_roles, "materialize_native_search_view", lambda *_args, **_kwargs: view)
    root = tmp_path / "native"
    assert store_roles.native_view(_view_state(("core", "feeds")), root, policy=NO_POLICY,
                                   create=True) is view
    refused("w2_store_roles:view_boundary", lambda: store_roles.native_view(
        _view_state(("core", "feeds", "mailbox")), root, policy=NO_POLICY, create=True))
    root.mkdir()
    refused("w2_store_roles:native_root", lambda: store_roles.native_view(
        _view_state(("core", "feeds")), root, policy=NO_POLICY, create=True))


def test_the_lexical_build_must_publish_input_bytes_over_the_declared_body_aliases(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path.resolve()
    lexical = _home(root / "lexical", ("core", "companion"), backend="postgresql")
    calls: list[tuple[str, ...]] = []
    outcome = {"result": "published", "aggregate_input_bytes": 17}

    def build(_config: object, graph_id: str, *, selected_binding_ids: tuple[str, ...],
              authorize_body: bool) -> SimpleNamespace:
        calls.append(selected_binding_ids)
        return SimpleNamespace(**outcome)

    monkeypatch.setattr(store_roles, "build_graph_lexical_generation", build)
    assert store_roles.build_lexical(lexical) == 17
    assert calls == [tuple(MIXED_V1_BINDING_IDS[alias] for alias in ("companion", "core"))]
    for changes in ({"result": "unchanged"}, {"aggregate_input_bytes": 0}, {"aggregate_input_bytes": True},
                    {"aggregate_input_bytes": None}):
        outcome.update({"result": "published", "aggregate_input_bytes": 17} | changes)
        refused("w2_store_roles:lexical_build", lambda: store_roles.build_lexical(lexical))
    refused("w2_store_roles:backend", lambda: store_roles.build_lexical(_home(root / "graph", ("core",))))


def test_a_route_role_needs_a_real_role_route_and_the_live_epoch_follows_the_destination(
        monkeypatch: pytest.MonkeyPatch) -> None:
    fake = SimpleNamespace(arm="postgres_native_fts:postgresql")
    refused("w2_store_roles:route", lambda: store_roles.route_role(fake, 1))  # type: ignore[arg-type]
    refused("w2_store_roles:route", lambda: store_roles.live_role_epoch(fake, 1))  # type: ignore[arg-type]
    current = {"sha256": DESTINATION}
    route = SimpleNamespace(destination=lambda _generation: SimpleNamespace(sha256=current["sha256"]))
    monkeypatch.setattr(store_roles, "route_role", lambda _route, _generation: _role())
    authorized = store_roles.live_role_epoch(route, 1)  # type: ignore[arg-type]
    assert authorized == role_epoch(_role(), DESTINATION)
    current["sha256"] = sha(b"publication advanced")
    assert store_roles.live_role_epoch(route, 1) != authorized  # type: ignore[arg-type]
