"""The copied terminal is evidence member ``terminal.json`` (W5 recovery R6, ruling H1; spec 3.3); generated, no Docker.

The copy writes the terminal bytes by exclusive create, 0600, as the manifest's last row under the digest the
manifest already records. ``parse_manifest`` and the ``read_rank_evidence`` census accept the member exactly when
``terminal_sha256`` is non-null; the ``ranking/`` directories exist exactly when a chain member is listed.
"""

import json
import stat

import pytest

from retrieval_supplement_primitives import canonical_bytes
from src.test.unit.python.tools.w5_rank_evidence_fixtures import TERMINAL_V1, TERMINAL_V2, identity, rank_world
from w5_rank_evidence_custody import (
    JOURNAL, LOCK, MANIFEST, MAX_EVENTS, TERMINAL, parse_manifest, read_rank_evidence, require_persisted_journal,
)


def _copy(tmp_path, **kwargs):
    world = rank_world(tmp_path / "rank", **kwargs)
    return world, world.persist()


@pytest.mark.parametrize("schema", [TERMINAL_V1, TERMINAL_V2])
def test_the_terminal_is_copied_as_the_last_manifest_row(tmp_path, schema):
    world, evidence = _copy(tmp_path, terminal=schema)
    copied = world.evidence / TERMINAL
    assert copied.read_bytes() == (world.authority / f"terminal-{world.plan}.json").read_bytes()
    assert stat.S_IMODE(copied.lstat().st_mode) == 0o600 and copied.lstat().st_nlink == 1
    assert evidence.members[-1] == (TERMINAL, evidence.terminal_sha256)
    assert {JOURNAL, LOCK} <= {path for path, _digest in evidence.members}
    assert read_rank_evidence(world.evidence, expected_identity=identity(world.evidence)) == evidence


def test_a_terminal_only_copy_has_no_ranking_directories(tmp_path):
    world, evidence = _copy(tmp_path, journal=False, events=0)
    assert evidence.members == ((TERMINAL, evidence.terminal_sha256),)
    assert sorted(path.name for path in world.evidence.iterdir()) == [MANIFEST, TERMINAL]
    assert read_rank_evidence(world.evidence, expected_identity=identity(world.evidence)) == evidence


def test_a_chain_without_a_terminal_lists_no_terminal_member(tmp_path):
    world, evidence = _copy(tmp_path, terminal=None)
    assert evidence.terminal_sha256 is None and all(path != TERMINAL for path, _digest in evidence.members)
    assert not (world.evidence / TERMINAL).exists()
    assert read_rank_evidence(world.evidence, expected_identity=identity(world.evidence)) == evidence


@pytest.mark.parametrize("schema", [TERMINAL_V1, TERMINAL_V2, None])
def test_a_full_event_chain_with_or_without_the_terminal_passes_the_census(tmp_path, schema):
    """A complete ranking writes MAX_EVENTS events; with ``terminal.json`` the census holds 6 + MAX_EVENTS entries."""
    world, evidence = _copy(tmp_path, events=MAX_EVENTS, terminal=schema)
    assert read_rank_evidence(world.evidence, expected_identity=identity(world.evidence)) == evidence
    if schema is not None:
        assert require_persisted_journal(world.evidence, expected_identity=identity(world.evidence),
                                         plan_sha256=world.plan) == evidence


def _manifest(world) -> dict:
    return json.loads((world.evidence / MANIFEST).read_bytes())


@pytest.mark.parametrize("forge", ["missing", "digest", "not-last", "unlisted-terminal", "null-terminal-listed"])
def test_a_forged_terminal_row_is_refused(tmp_path, forge):
    world, _evidence = _copy(tmp_path)
    manifest = _manifest(world)
    rows = manifest["members"]
    if forge == "missing":
        rows.pop()
    elif forge == "digest":
        rows[-1]["sha256"] = "0" * 64
    elif forge == "not-last":
        rows.insert(0, rows.pop())
    elif forge == "unlisted-terminal":
        manifest["terminal_sha256"] = None
    else:
        manifest["terminal_sha256"], rows[-1]["sha256"] = None, "0" * 64
    with pytest.raises(ValueError, match="w5_rank_evidence_manifest"):
        parse_manifest(canonical_bytes(manifest))


@pytest.mark.parametrize("change", ["extra", "missing", "mode"])
def test_the_census_requires_the_terminal_member_exactly_when_listed(tmp_path, change):
    world, _evidence = _copy(tmp_path, terminal=None if change == "extra" else TERMINAL_V2)
    member = world.evidence / TERMINAL
    if change == "extra":
        member.write_bytes(b"{}")
        member.chmod(0o600)
    elif change == "missing":
        member.unlink()
    else:
        member.chmod(0o644)
    with pytest.raises(ValueError, match="w5_rank_evidence"):
        read_rank_evidence(world.evidence, expected_identity=identity(world.evidence))
