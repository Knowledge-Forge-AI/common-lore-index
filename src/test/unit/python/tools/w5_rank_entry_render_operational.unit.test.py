"""The operational (CALLER6) rank entry render of the real map, its auxiliary checks and the CLI options.

These tests were split unchanged from ``w5_rank_entry_render.unit.test.py`` by CLOE-RC010-RELEASE-HYGIENE1 so that
each module meets the 400-line file-length profile; no test or assertion was edited.
"""


import json
from pathlib import Path

import pytest

import w5_rank_entry_render as render
from retrieval_semantic_generator_worker_contracts import WORKER_SOURCE_FILES
from retrieval_supplement_primitives import canonical_bytes
from src.test.unit.python.tools.w5_rank_entry_render_fixtures import (
    REPO, QUALIFICATION_ENTRY, RUNTIME_RECEIPT, OPERATIONAL_ATTEMPT, OPERATIONAL_MARKERS, OPERATIONAL_AUXILIARY,
    OPERATIONAL_ENTRY, OPERATIONAL_MANIFEST, OPERATIONAL_SHAPE, sha, rendered, _real_map, _operational,
)


def test_the_operational_render_of_the_real_map_is_golden_and_replaces_only_the_entry_row() -> None:
    raw, mapping = _real_map()
    source = _operational()
    auxiliary = render.render_rank_auxiliary(REPO, attempt_id=OPERATIONAL_ATTEMPT, private_markers=OPERATIONAL_MARKERS)
    assert sha(auxiliary) == OPERATIONAL_AUXILIARY
    assert sha(source.entry) == OPERATIONAL_ENTRY != QUALIFICATION_ENTRY
    assert source.entry == rendered(rank_auxiliary_sha256=OPERATIONAL_AUXILIARY)
    assert source.manifest_sha256 == OPERATIONAL_MANIFEST and source.attempt_id == OPERATIONAL_ATTEMPT
    assert render.rank_command_shape(source.bootstrap, source.manifest_sha256) == OPERATIONAL_SHAPE
    qualification = json.loads(canonical_bytes({m: "sha256:" + r["sha256"] for m, r in mapping["roles"]["rank"].items()}))
    operational = json.loads(source.manifest)
    assert {m for m in operational if operational[m] != qualification[m]} == {render.ENTRY}
    assert set(source.tracked) == {m for m, r in mapping["roles"]["rank"].items() if "tracked_origin" in r}


def test_the_rank_credential_is_the_generated_role_configuration_member() -> None:
    from w5_generated_role_config import CREDENTIAL_MEMBER
    assert render.RANK_CREDENTIAL == CREDENTIAL_MEMBER


@pytest.mark.parametrize("attempt, markers, code", (
    (render.QUALIFICATION_ATTEMPT_ID, OPERATIONAL_MARKERS, "operational_attempt"),
    ("bad attempt id", OPERATIONAL_MARKERS, "operational_attempt"),
    (OPERATIONAL_ATTEMPT, [], "operational_markers"),
    (OPERATIONAL_ATTEMPT, ["  "], "operational_markers"),
    (OPERATIONAL_ATTEMPT, ["bad\u0000marker"], "operational_markers"),
    (OPERATIONAL_ATTEMPT, "MARKER", "operational_markers"),
))
def test_the_operational_auxiliary_names_a_new_attempt_and_valid_markers(attempt, markers, code) -> None:
    raw = canonical_bytes({"attempt_id": attempt, "private_markers": markers,
                           "worker_source_closure": dict(render.worker_closure(REPO).digests)})
    with pytest.raises(ValueError, match="w5_rank_capsule_" + code + "$"):
        _operational(auxiliary=raw)


def test_the_operational_auxiliary_must_be_the_in_tree_canonical_render() -> None:
    good = json.loads(render.render_rank_auxiliary(REPO, attempt_id=OPERATIONAL_ATTEMPT,
                                                   private_markers=OPERATIONAL_MARKERS))
    stale = dict(good, worker_source_closure=dict(good["worker_source_closure"],
                                                  **{WORKER_SOURCE_FILES[0]: "sha256:" + "0" * 64}))
    for raw in (canonical_bytes(stale), json.dumps(good, indent=1).encode(),
                canonical_bytes(dict(good, extra="x"))):
        with pytest.raises(ValueError, match="w5_rank_capsule_operational_auxiliary$"):
            _operational(auxiliary=raw)


def test_the_operational_render_refuses_map_receipt_and_manifest_drift() -> None:
    raw, mapping = _real_map()
    with pytest.raises(ValueError, match="w5_rank_capsule_map$"):
        _operational(map_sha256="0" * 64)
    mapping["manifest_sha256"]["rank"] = "1" * 64
    drifted = json.dumps(mapping, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(ValueError, match="w5_rank_capsule_manifest$"):
        _operational(map_raw=drifted)
    with pytest.raises(ValueError, match="w5_rank_capsule_runtime_receipt$"):
        _operational(receipt=canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"role": "grade"}))


def test_the_cli_requires_both_operational_options_and_reads_canonical_markers(tmp_path: Path, capsys) -> None:
    with pytest.raises(SystemExit) as exited:
        render.main(["--map-sha256", "0" * 64, "--installed", str(tmp_path), "--runtime-receipt", str(tmp_path / "r"),
                     "--output", str(tmp_path / "o"), "--operational-attempt-id", OPERATIONAL_ATTEMPT])
    assert exited.value.code == 2 and "required together" in capsys.readouterr().err
    markers = tmp_path.resolve() / "markers.json"
    markers.write_bytes(canonical_bytes(list(OPERATIONAL_MARKERS)))
    assert render.read_private_markers(markers) == OPERATIONAL_MARKERS
    for raw in (b'[ "A"]', canonical_bytes([]), canonical_bytes(["A", 1])):
        markers.write_bytes(raw)
        with pytest.raises(ValueError, match="w5_rank_capsule_operational_markers$"):
            render.read_private_markers(markers)
