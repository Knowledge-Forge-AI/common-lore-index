"""Owned homes and public CLI readback for configuration migration integration."""
from pathlib import Path
import json
import stat
from typing import Any

from common_lore_index_test_support.cli_integration import OPS_CONFIG_TEMPLATE, run_cli_module
from common_lore_index_test_support.sqlite_local_fixtures import graph_toml, sqlite_home_toml

SECRET = "migration-int-secret-sentinel"
OVERLAY = 'schema_version = 1\n[service]\nlog_level = "debug"\n'
OPERATION = ".cloe-config-migration"


def make_home(tmp_path: Path, backend: str, source: Path | None = None) -> Path:
    home = tmp_path / "home with spaces"
    home.mkdir()
    base = OPS_CONFIG_TEMPLATE.replace('password_env = "REPOMAP_PG_PASSWORD"', f'password = "{SECRET}"')
    if backend == "sqlite":
        base = sqlite_home_toml(graph_toml("one", source or "/not-read/source"))
    (home / "00-project.rp.toml").write_text(base)
    (home / "90-machine.rpl.toml").write_text(OVERLAY)
    for path in home.iterdir():
        path.chmod(0o644)
    home.chmod(0o700)
    return home


def tree(root: Path) -> dict[str, tuple[int, bytes | None]]:
    found: dict[str, tuple[int, bytes | None]] = {".": (root.lstat().st_mode, None)}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        found[str(path.relative_to(root))] = (info.st_mode, path.read_bytes() if stat.S_ISREG(info.st_mode) else None)
    return found


def cli(home: Path, command: str, *flags: str, code: int = 0) -> dict[str, Any]:
    result = run_cli_module("ops", f"config-migration-{command}", "--cloe-home", str(home), *flags, "--json")
    assert result.returncode == code, result.stderr
    assert SECRET not in result.stdout + result.stderr and str(home) not in result.stdout + result.stderr
    payload: dict[str, Any] = json.loads(result.stdout)
    assert payload["schema"] == "cloe-config-migration-result-v1" and payload["operation"] == command
    return payload


def graphs(home: Path) -> list[str]:
    checked = run_cli_module("ops", "config-check", "--cloe-home", str(home), "--json")
    assert checked.returncode == 0, checked.stderr
    payload = json.loads(checked.stdout)
    assert payload["valid"] is True and SECRET not in checked.stdout
    return sorted(graph["id"] for graph in payload["graphs"])
