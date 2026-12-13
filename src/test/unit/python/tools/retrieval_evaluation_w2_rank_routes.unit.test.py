"""W2-BUILD-12 live rank routes, the live role bootstrap and the custody I/O helpers, on generated values only.

The routes config is canonical and read by digest; the bootstrap passes the role's six arguments to the shipped role
unchanged and refuses a wrong extra argument or config path inside the provider; the store password comes from the
setup homes' one password file. The custody helpers read the password from a private file, bind the database census
to a ``psql`` command, and check images and the database container through the Docker callable.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import retrieval_evaluation_w2_custody_io as custody_io
from retrieval_evaluation_w2_rank_adapters import SEALED_DATABASE_LABEL, SEALED_STUDY_LABEL
from retrieval_evaluation_w2_rank_role import ARGUMENTS
import retrieval_evaluation_w2_rank_role_live as role_live
import retrieval_evaluation_w2_rank_routes as routes
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

DIGEST = "sha256:" + "a" * 64


def refused(code: str, action: Any) -> None:
    with pytest.raises(ValueError, match=f"^{code}$"):
        action()


def config(root: Path, **overrides: Any) -> bytes:
    options: dict[str, Any] = {"work_root": root / "work", "request_root": root / "request", "source_root": root / "checkout",
               "setup_record_raw": b"{}", "destinations_raw": b"[]"}
    return routes.routes_config(**(options | overrides))


def test_the_routes_config_is_canonical_and_read_by_digest(tmp_path: Path) -> None:
    raw = config(tmp_path)
    read = routes.read_routes_config(raw, digest_bytes(raw))
    assert tuple(read) == tuple(sorted(routes.ROUTES_FIELDS))
    assert read["interpreter"] == "/usr/local/bin/python3" and read["psql_command"] == "/usr/bin/psql"
    assert read["setup_record_sha256"] == digest_bytes(b"{}") and read["request_root"] == str(tmp_path / "request")
    refused("w2_rank_routes:digest", lambda: routes.read_routes_config(raw, DIGEST))
    document = dict(read)
    for name, value in (("timeout_seconds", 0), ("work_root", "relative/work"), ("schema", "other"),
                        ("setup_record_sha256", "a" * 64)):
        edited = canonical_bytes(document | {name: value}, ascii_only=True)
        refused("w2_rank_routes:config", lambda edited=edited: routes.read_routes_config(edited, digest_bytes(edited)))
    extra = canonical_bytes(document | {"extra": 1}, ascii_only=True)
    refused("w2_rank_routes:config", lambda: routes.read_routes_config(extra, digest_bytes(extra)))
    spaced = raw.replace(b",", b", ", 1)
    refused("w2_rank_routes:config", lambda: routes.read_routes_config(spaced, digest_bytes(spaced)))
    refused("w2_rank_routes:config", lambda: config(tmp_path, timeout_seconds=7200))


def test_native_views_and_inputs_live_under_the_request_root_and_receipts_under_the_work_root(tmp_path: Path) -> None:
    assert routes.view_root(tmp_path, 2) == tmp_path / "native-views" / "2"
    assert (routes.INPUTS_DIRECTORY, routes.RECEIPTS_DIRECTORY) == ("native-inputs", "rank-native-receipts")
    assert routes.ROUTES_MEMBER.startswith("role/") and routes.SETUP_RECORD_MEMBER.startswith("role/")


def _setup(tmp_path: Path, passwords: dict[str, bytes | None]) -> Any:
    homes = {}
    for name, password in passwords.items():
        home = tmp_path / name
        home.mkdir()
        if password is not None:
            (home / routes.PASSWORD_MEMBER).write_bytes(password)
        homes[(name, 1)] = SimpleNamespace(home=home)
    return SimpleNamespace(store_routes=homes)


def test_the_store_password_comes_from_the_homes_one_password_file(tmp_path: Path,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PGPASSWORD", raising=False)
    for name in ("none", "one", "two", "bad"):
        (tmp_path / name).mkdir()
    routes.export_store_password(_setup(tmp_path / "none", {"sqlite": None}))
    assert "PGPASSWORD" not in os.environ
    routes.export_store_password(_setup(tmp_path / "one", {"sqlite": None, "graph": b"secret", "lexical": b"secret"}))
    assert os.environ["PGPASSWORD"] == "secret"
    refused("w2_rank_routes:password",
            lambda: routes.export_store_password(_setup(tmp_path / "two", {"graph": b"one", "lexical": b"two"})))
    refused("w2_rank_routes:password",
            lambda: routes.export_store_password(_setup(tmp_path / "bad", {"graph": b"line\nbreak"})))


def test_the_live_bootstrap_passes_six_arguments_and_binds_routes_from_the_pinned_config(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    request = tmp_path.resolve() / "request"
    raw = config(tmp_path.resolve(), request_root=request)
    (request / "role").mkdir(parents=True)
    (request / routes.ROUTES_MEMBER).write_bytes(raw)
    seen: dict[str, Any] = {}

    def fake_main(words: list[str], *, routes: Any, stdout: Any) -> int:
        seen["words"], seen["routes"] = words, routes
        return 0

    monkeypatch.setattr(role_live, "role_main", fake_main)
    monkeypatch.setattr(role_live, "live_routes", lambda config_raw, expected: ("bound", config_raw, expected))
    arguments = [f"argument-{index}" for index in range(len(ARGUMENTS))]
    assert len(ARGUMENTS) == 6 and role_live.EXTRA_ARGUMENTS == ("routes_config", "routes_config_sha256")
    path = str(request / routes.ROUTES_MEMBER)
    assert role_live.main([*arguments, path, digest_bytes(raw)]) == 0
    assert seen["words"] == arguments
    assert seen["routes"](None) == ("bound", raw, digest_bytes(raw))
    for extra, code in (([], "w2_rank_role:arguments"), ([path], "w2_rank_role:arguments"),
                        (["relative/routes.json", digest_bytes(raw)], "w2_rank_role:arguments"),
                        ([path, DIGEST], "io:member_digest_mismatch")):
        role_live.main([*arguments, *extra])
        refused(code, lambda: seen["routes"](None))
    elsewhere = tmp_path.resolve() / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "routes.json").write_bytes(raw)
    role_live.main([*arguments, str(elsewhere / "routes.json"), digest_bytes(raw)])
    refused("w2_rank_routes:config", lambda: seen["routes"](None))


def test_the_password_file_must_be_private_and_one_line(tmp_path: Path) -> None:
    path = tmp_path / "password"
    path.write_text("generated-secret\n")
    path.chmod(0o600)
    assert custody_io.read_password(path) == "generated-secret"
    path.chmod(0o644)
    refused("w2_custody:password_file", lambda: custody_io.read_password(path))
    path.chmod(0o600)
    path.write_text("two\nlines\n")
    refused("w2_custody:password_file", lambda: custody_io.read_password(path))
    refused("w2_custody:password_file", lambda: custody_io.read_password(tmp_path / "absent"))


def _endpoint(tmp_path: Path, script: str) -> Any:
    tmp_path.mkdir(exist_ok=True)
    psql = tmp_path.resolve() / "psql"
    psql.write_text(script)
    psql.chmod(0o700)
    password = tmp_path / "password"
    password.write_text("generated-secret")
    password.chmod(0o600)
    return SimpleNamespace(pg_host="127.0.0.1", pg_port="5432", pg_user="postgres", pg_password_file=password,
                           psql=psql)


def test_the_database_census_runs_the_custodians_psql_with_the_password(tmp_path: Path) -> None:
    arguments = _endpoint(tmp_path, '#!/bin/sh\n[ "$PGPASSWORD" = generated-secret ] || exit 9\n'
                                    'printf "postgres\\ntemplate1\\n%s\\n" "$#"\n')
    assert custody_io.database_census(arguments, database="postgres")() == ("postgres", "template1", "16")
    failing = _endpoint(tmp_path / "failing", "#!/bin/sh\nexit 2\n")
    with pytest.raises(RuntimeError, match="^w2_custody:census$"):
        custody_io.database_census(failing, database="postgres")()
    refused("usage", lambda: custody_io.database_census(arguments, database="drop table"))


def test_roots_must_be_resolved_plain_and_outside_the_checkout(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    assert custody_io.plain_root(root) == root
    refused("w2_custody:roots", lambda: custody_io.plain_root(custody_io.REPO / "docs"))
    refused("w2_custody:roots", lambda: custody_io.plain_root(root / "absent"))
    assert custody_io.plain_root(root / "absent", exists=False) == root / "absent"
    (root / "link").symlink_to(root)
    refused("w2_custody:roots", lambda: custody_io.plain_root(root / "link"))
    refused("w2_custody:roots", lambda: custody_io.plain_root(root / "a:b", exists=False))
    refused("w2_custody:roots", lambda: custody_io.plain_root(Path("relative"), exists=False))


def test_images_must_be_local_arm64_and_the_database_container_labelled(tmp_path: Path) -> None:
    image, postgres, container = "sha256:" + "1" * 64, "sha256:" + "2" * 64, "3" * 64
    rows: dict[str, Any] = {"Id": container, "Image": postgres, "State": {"Running": True},
                            "Config": {"Labels": {"org.common-lore-index.phase": SEALED_DATABASE_LABEL}}}

    def docker(*args: str, check: bool = True) -> bytes:
        if args[:2] == ("image", "inspect"):
            return f"{args[2]} arm64".encode() if args[2] == image else b""
        return canonical_bytes([rows])

    assert custody_io.local_image(docker, image) == image
    refused("w2_custody:image", lambda: custody_io.local_image(docker, postgres))
    refused("w2_custody:image", lambda: custody_io.local_image(docker, "postgres:16"))
    assert custody_io.database_container(docker, container, postgres) == f"container:{container}"
    edits: tuple[dict[str, Any], ...] = (
        {"Image": image}, {"State": {"Running": False}},
        {"Config": {"Labels": {"org.common-lore-index.phase": SEALED_STUDY_LABEL}}}, {"Config": {}})
    for edit in edits:
        previous = dict(rows)
        rows.update(edit)
        refused("w2_custody:database_container", lambda: custody_io.database_container(docker, container, postgres))
        rows.clear()
        rows.update(previous)
    refused("w2_custody:database_container", lambda: custody_io.database_container(docker, "name", postgres))
