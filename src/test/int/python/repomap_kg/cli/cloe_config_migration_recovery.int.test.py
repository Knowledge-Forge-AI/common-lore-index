"""Verify public migration recovery from durable interruptions in an owned home."""

import json
from pathlib import Path

import pytest

from common_lore_index.ops import config_migration as migration
from common_lore_index.ops import config_migration_recovery as recovery
from common_lore_index.ops.config_migration_fs import Home
from common_lore_index_test_support.config_migration_fixture import OPERATION, OVERLAY, cli, graphs, make_home, tree


class InterruptedMigration(BaseException):
    """Leave the durable operation residue for a fresh CLI invocation."""


def _journal(home: Path) -> dict:
    return json.loads((home / OPERATION / "journal.json").read_bytes())


@pytest.mark.parametrize("backend", ["sqlite", "postgresql"])
def test_cli_recovers_an_interrupted_overlay_publication(tmp_path, monkeypatch, backend):
    home = make_home(tmp_path, backend)
    last = home / "zz-final.rpl.toml"
    last.write_text(OVERLAY.replace("debug", "info"), encoding="utf-8")
    last.chmod(0o640)
    original = tree(home)
    link = Home.link

    def interrupt(bound, source, target, *, source_in_op=False):
        link(bound, source, target, source_in_op=source_in_op)
        if source == "90-machine.rpl.toml":
            bound.sync()
            raise InterruptedMigration

    with monkeypatch.context() as boundary:
        boundary.setattr(Home, "link", interrupt)
        with pytest.raises(InterruptedMigration):
            migration.apply_cloe_config_migration(home, confirmed=True)

    assert _journal(home)["state"] == "publishing"
    assert (home / "00-project.cloe.toml").is_file() and not (home / "00-project.rp.toml").exists()
    assert (home / "90-machine.rpl.toml").samefile(home / "90-machine.local.cloe.toml")
    assert last.is_file() and not (home / "zz-final.local.cloe.toml").exists()
    partial = tree(home)
    for operation in ("apply", "finalize"):
        denied = cli(home, operation, "--yes", code=1)
        assert denied["refusals"][0]["code"] == "config-migration-recovery-required"
        assert denied["writes_performed"] == 0 and tree(home) == partial
    preview = cli(home, "rollback", "--dry-run")
    assert preview["result"] == "would-roll-back" and preview["writes_performed"] == 0
    assert tree(home) == partial
    assert cli(home, "rollback", "--yes")["result"] == "rolled-back"
    assert tree(home) == original
    assert cli(home, "rollback", "--yes")["result"] == "nothing-to-recover"
    assert cli(home, "apply", "--yes")["result"] == "applied"
    assert graphs(home) == (["one"] if backend == "sqlite" else ["repo-map"])
    assert cli(home, "finalize", "--yes")["result"] == "finalized"
    assert (home / "zz-final.local.cloe.toml").stat().st_mode & 0o777 == 0o640


def test_cli_discards_an_interrupted_prepared_migration(tmp_path, monkeypatch):
    home = make_home(tmp_path, "sqlite")
    original = tree(home)
    write = migration.write_journal

    def interrupt(bound, journal, state=None):
        write(bound, journal, state)
        if state == "prepared":
            raise InterruptedMigration

    with monkeypatch.context() as boundary:
        boundary.setattr(migration, "write_journal", interrupt)
        with pytest.raises(InterruptedMigration):
            migration.apply_cloe_config_migration(home, confirmed=True)

    assert _journal(home)["state"] == "prepared"
    interrupted = tree(home)
    assert cli(home, "rollback")["result"] == "would-discard" and tree(home) == interrupted
    assert cli(home, "rollback", "--yes")["result"] == "discarded" and tree(home) == original


@pytest.mark.parametrize("checkpoint", ["staged", "linked"])
def test_cli_resumes_an_interrupted_backup_restore(tmp_path, monkeypatch, checkpoint):
    home = make_home(tmp_path, "sqlite")
    original = tree(home)
    assert cli(home, "apply", "--yes")["result"] == "applied"
    (home / "90-machine.local.cloe.toml").unlink()
    write = recovery.write_journal
    link = Home.link

    def interrupt_staged(bound, journal, state=None):
        write(bound, journal, state)
        if state is None and journal["entries"][1]["restored_ino"] is not None:
            raise InterruptedMigration

    def interrupt_linked(bound, source, target, *, source_in_op=False):
        link(bound, source, target, source_in_op=source_in_op)
        if source_in_op and target == "90-machine.rpl.toml":
            bound.sync()
            raise InterruptedMigration

    with monkeypatch.context() as boundary:
        if checkpoint == "staged":
            boundary.setattr(recovery, "write_journal", interrupt_staged)
        else:
            boundary.setattr(Home, "link", interrupt_linked)
        with pytest.raises(InterruptedMigration):
            migration.rollback_cloe_config_migration(home, confirmed=True)

    assert _journal(home)["state"] == "rolling-back"
    staged = home / OPERATION / "restore-0001.tmp"
    original_name = home / "90-machine.rpl.toml"
    assert staged.is_file() and staged.read_bytes() == original[original_name.name][1]
    assert original_name.exists() == (checkpoint == "linked")
    if checkpoint == "linked":
        assert original_name.samefile(staged)
    interrupted = tree(home)
    assert cli(home, "rollback", "--dry-run")["result"] == "would-roll-back" and tree(home) == interrupted
    assert cli(home, "rollback", "--yes")["result"] == "rolled-back" and tree(home) == original


def test_cli_resumes_finalization_without_reopening_rollback(tmp_path, monkeypatch):
    home = make_home(tmp_path, "postgresql")
    assert cli(home, "apply", "--yes")["result"] == "applied"
    published = {name: row for name, row in tree(home).items() if not name.startswith(OPERATION)}
    unlink = Home.unlink

    def interrupt(bound, name, *, in_op=False):
        unlink(bound, name, in_op=in_op)
        if in_op and name == "backup-0000.bin":
            bound.sync(in_op=True)
            raise InterruptedMigration

    with monkeypatch.context() as boundary:
        boundary.setattr(Home, "unlink", interrupt)
        with pytest.raises(InterruptedMigration):
            migration.finalize_cloe_config_migration(home, confirmed=True)

    assert _journal(home)["state"] == "finalizing"
    interrupted = tree(home)
    refusal = cli(home, "rollback", "--yes", code=1)
    assert refusal["refusals"][0]["code"] == "config-migration-rollback-unavailable"
    assert refusal["writes_performed"] == 0 and tree(home) == interrupted
    assert cli(home, "finalize", "--dry-run")["result"] == "would-finalize" and tree(home) == interrupted
    assert cli(home, "finalize", "--yes")["result"] == "finalized" and tree(home) == published
    assert graphs(home) == ["repo-map"]
