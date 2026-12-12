from __future__ import annotations

from pathlib import Path
import tomllib

import sys

import common_lore_index
import json
import pytest


repo_root = Path(__file__).resolve().parents[5]
tools_dir = repo_root / "tools"
if str(tools_dir) not in sys.path:
    sys.path.insert(0, str(tools_dir))

from ci.public_export_policy import DEFAULT_TARGET_VERSION
from installed_experience_pins import CANDIDATE_VERSION


def test_version_consistency() -> None:
    pyproject_path = repo_root / "pyproject.toml"
    with open(pyproject_path, "rb") as f:
        pyproject = tomllib.load(f)
    pyproject_version = pyproject["project"]["version"]
    lock = tomllib.loads((repo_root / "uv.lock").read_text(encoding="utf-8"))
    editable, = [row for row in lock["package"] if row.get("source") == {"editable": "."}]
    assert editable["name"] == pyproject["project"]["name"]
    assert (CANDIDATE_VERSION == pyproject_version == editable["version"]
            == common_lore_index.__version__ == DEFAULT_TARGET_VERSION)


@pytest.mark.parametrize(
    ("old_version", "new_version", "expected_bundle_ids", "expected_payload_hashes"),
    [
        pytest.param(
            "0.0.3", "0.0.4",
            ("bundle1:723185f89f9f45ddd5154dfba6fe6383b6cca7f5c57f033be8b2506e1e6bb403",
             "bundle1:1a8a2a2cd3970c5a14189c5de51767420ac2aa31f442d38d302187e28a6df4f9"),
            ("791b50aa061af7373b945ce165888d75edb3c790d20a241850292ed7b8a92939",
             "f3f21fc8870f582c65864ace5261af10404ab72984a3565cbeee34564172fd8a"),
            id="0.0.3-to-0.0.4",
        ),
        pytest.param(
            "0.0.4", "0.1.0",
            ("bundle1:1a8a2a2cd3970c5a14189c5de51767420ac2aa31f442d38d302187e28a6df4f9",
             "bundle1:089ec55f77b9cc6708eba3ff7d784b2edea6a6659243973ca58f6c054d531051"),
            ("f3f21fc8870f582c65864ace5261af10404ab72984a3565cbeee34564172fd8a",
             "514356524da6f8eac57b9cb1ebd61db30776a6482167940305e259a83a175f9e"),
            id="0.0.4-to-0.1.0",
        ),
    ],
)
def test_locator_bundle_reproduces_exact_release_version_identities(
    monkeypatch: pytest.MonkeyPatch,
    old_version: str,
    new_version: str,
    expected_bundle_ids: tuple[str, str],
    expected_payload_hashes: tuple[str, str],
) -> None:
    from common_lore_index.extractors.documents import markdown
    from common_lore_index_test_support.node_location_fixtures import entry_response_differences, locator_bundle

    monkeypatch.setattr(markdown, "__version__", old_version)
    previous = locator_bundle()
    monkeypatch.setattr(markdown, "__version__", new_version)
    current = locator_bundle()
    assert (previous.bundle_id, current.bundle_id) == expected_bundle_ids
    old_frames = [json.loads(line) for line in previous.canonical_bytes().splitlines()]
    new_frames = [json.loads(line) for line in current.canonical_bytes().splitlines()]
    assert len(old_frames) == len(new_frames)
    assert old_frames[0] == new_frames[0]
    changes = [difference for family in previous.families if family != "raw_observations"
               for difference in entry_response_differences(
                   {str(row["family_ordinal"]): row for row in previous.families[family]},
                   {str(row["family_ordinal"]): row for row in current.families[family]}, family)]
    assert changes == [("canonical_evidence/5/extractor_version", old_version, new_version)]
    previous_rows = {row["source_ordinal"]: row for row in previous.families["raw_observations"]}
    current_rows = {row["source_ordinal"]: row for row in current.families["raw_observations"]}
    assert previous_rows.keys() == current_rows.keys()
    changed = []
    for ordinal, original in previous_rows.items():
        updated = current_rows[ordinal]
        if original == updated:
            continue
        before, after = dict(original), dict(updated)
        old_value, new_value = before.pop("payload_json"), after.pop("payload_json")
        assert isinstance(old_value, dict) and isinstance(new_value, dict)
        old_payload, new_payload = dict(old_value), dict(new_value)
        assert old_payload["extractor"] == "repo-markdown"
        assert old_payload.pop("extractor_version") == old_version
        assert new_payload.pop("extractor_version") == new_version
        assert old_payload == new_payload
        changed.append((before.pop("payload_hash"), after.pop("payload_hash")))
        assert before == after
    assert changed == [expected_payload_hashes]
