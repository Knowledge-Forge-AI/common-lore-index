"""Exercise mixed-v1 destination and native launch authority."""

from collections.abc import Callable
from dataclasses import replace
from itertools import product
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from common_lore_index_test_support.w5_semantic_support import make_w5_readback_adapter, make_w5_verified_pin
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID
from retrieval_evaluation_mixed_request_projection import project_mixed_requests
from common_lore_index.retrieval.query_contracts import MatchSurface
from retrieval_evaluation_mixed_native_worker import (
    _read_verified_view, encode_native_view_descriptor, execute_native_query_file, native_file_worker_argv,
)
from retrieval_evaluation_mixed_ranking import (
    NATIVE_LAUNCH_PLAN_MEMBER, NATIVE_LAUNCH_PLAN_SCHEMA, NativeFileLaunchLayout,
    _native_grants, stage_native_file_input,
)
from retrieval_evaluation_mixed_schedule import SCHEMA, ScheduledMixedRequest, decode_mixed_execution_schedule
from retrieval_evaluation_mixed_store_destination import resolve_mixed_store_destination
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_views import (
    MaterializedNativeView, NATIVE_MATERIALIZATION_WITNESS_SCHEMA_V1, NativeMaterializationWitness,
    NativeMaterializedFileWitness, _compute_witness_digest,
)
from retrieval_semantic_provenance import AcceptedStoreReadback
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

ARM = "current_graph_baseline:sqlite"


@pytest.mark.parametrize("substitute,error", (
    (lambda live: replace(live, graph_id="other-graph"), "readback_graph_id_mismatch"),
    (lambda live: replace(live, repository_identity="repo1:other"), "readback_repository_identity_mismatch"),
    (lambda live: replace(live, backend="postgresql"), "readback_backend_mismatch"),
))
def test_mixed_destination_refuses_same_run_route_substitution(
    substitute: Callable[[AcceptedStoreReadback], AcceptedStoreReadback], error: str,
) -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID)
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    assert resolve_mixed_store_destination(ARM, 1, pin).accepted_reference.run_id == 1
    live.current = substitute(live.current)
    with pytest.raises(ValueError, match=error):
        resolve_mixed_store_destination(ARM, 1, pin)


def test_mixed_destination_refuses_publication_advance() -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID)
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    original = resolve_mixed_store_destination(ARM, 1, pin)
    live.advance()
    with pytest.raises(ValueError, match="stale_publication_receipt"):
        resolve_mixed_store_destination(ARM, 1, pin)
    fresh = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    assert resolve_mixed_store_destination(ARM, 2, fresh).sha256 != original.sha256


def test_mixed_destination_refuses_unissued_or_foreign_pin() -> None:
    foreign = make_w5_verified_pin()
    with pytest.raises(ValueError, match="mixed_store_destination:graph"):
        resolve_mixed_store_destination(ARM, 1, foreign)
    with pytest.raises(ValueError, match="mixed_store_destination:unverified_publication"):
        resolve_mixed_store_destination(ARM, 1, replace(foreign, graph_id=MIXED_V1_GRAPH_ID))


def test_mixed_destination_fts_requires_separate_lexical_state() -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID, backend="postgresql")
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    with pytest.raises(ValueError, match="mixed_store_destination:lexical_configuration"):
        resolve_mixed_store_destination("postgres_native_fts:postgresql", 1, pin)


@pytest.mark.parametrize(
    ("change", "reason"),
    (
        ("missing", "native_plan_bytes"),
        ("oversized", "native_plan_bytes"),
        ("noncanonical", "native_plan_encoding"),
        ("schema", "native_plan_encoding"),
        ("census", "native_plan_census"),
        ("ordinal", "native_plan_slot"),
        ("boolean_ordinal", "native_plan_slot"),
        ("request", "native_plan_slot"),
    ),
)
def test_native_plan_requires_an_exact_canonical_schedule(change: str, reason: str) -> None:
    cases = tuple((f"generated-{index:02d}", 1 + index % 2) for index in range(12))
    schedule_raw = canonical_bytes({
        "schema": SCHEMA, "attempt_id": "generated-plan",
        "entries": [
            {
                "task_id": task, "generation": generation, "arm": arm, "repetition": repetition,
                "request_sha256": digest_bytes(f"{arm}/{task}/{repetition}".encode()),
            }
            for arm, (task, generation), repetition in product(W3_DEFAULT_ARMS, cases, (1, 2, 3))
        ],
    })
    schedule = decode_mixed_execution_schedule(
        schedule_raw, expected_sha256=digest_bytes(schedule_raw),
        expected_attempt_id="generated-plan", expected_cases=cases,
    )
    destination = digest_bytes(b"native destination")
    command = digest_bytes(b"native command")
    slots = [
        {
            "ordinal": entry.ordinal, "request_sha256": entry.request_sha256,
            "destination_sha256": destination, "command_sha256": command,
        }
        for entry in schedule.entries if entry.arm == "native_tools_baseline"
    ]
    assert len(slots) == 36
    schema = NATIVE_LAUNCH_PLAN_SCHEMA
    if change == "schema":
        schema = "unrecognized"
    elif change == "census":
        slots.pop()
    elif change == "ordinal":
        slots[0]["ordinal"] = slots[1]["ordinal"]
    elif change == "boolean_ordinal":
        assert slots[0]["ordinal"] == 0
        slots[0]["ordinal"] = False
    elif change == "request":
        slots[0]["request_sha256"] = digest_bytes(b"different request")
    raw = canonical_bytes({"schema": schema, "slots": slots})
    if change == "oversized":
        raw += b" " * (16 * 1024)
    elif change == "noncanonical":
        raw += b"\n"
    source_files = {} if change == "missing" else {NATIVE_LAUNCH_PLAN_MEMBER: raw}
    declaration = {"candidate_closure_digests": {NATIVE_LAUNCH_PLAN_MEMBER: digest_bytes(raw)}}

    with pytest.raises(ValueError, match=f"mixed_ranking:{reason}"):
        _native_grants(declaration, schedule, source_files)



def test_bound_native_worker_refuses_writable_request_mount(tmp_path: Path) -> None:
    inputs, view, receipt = (tmp_path / name for name in ("inputs", "view", "receipt"))
    for root in (inputs, view, receipt):
        root.mkdir(mode=0o700)
    digest = digest_bytes(b"generated digest")
    with pytest.raises(ValueError, match="mixed_native_worker:input_mount_writable"):
        execute_native_query_file(
            inputs, view, receipt, request_sha256=digest,
            destination_sha256=digest, view_descriptor_sha256=digest,
        )
    assert not any(receipt.iterdir())



def test_custodian_projection_sanitizes_malformed_catalog_rows() -> None:
    raw = canonical_bytes({
        "schema_version": "cloe-retrieval-task-catalog-v1", "fixture_id": "generated", "tasks": [42],
    }, ascii_only=True)
    with pytest.raises(ValueError, match="mixed_projection:catalog_schema"):
        project_mixed_requests(
            raw, expected_catalog_sha256=digest_bytes(raw), expected_cases=(),
            attempt_id="generated", destination_digests={},
        )



def _witnessed_view(root: Path, content: bytes) -> MaterializedNativeView:
    name = "core/example.py"
    entry = NativeMaterializedFileWitness(
        "generated-binding", "core", "generated-snapshot", "example.py", name,
        "captured_text", len(content), digest_bytes(content),
    )
    draft = NativeMaterializationWitness(
        NATIVE_MATERIALIZATION_WITNESS_SCHEMA_V1, MIXED_V1_GRAPH_ID, "bundle", "manifest",
        "candidate", "policy", (("generated-binding", 1, "generated-snapshot"),),
        ("core",), False, {}, (entry,), len(content), "sha256:" + "0" * 64,
    )
    witness = replace(draft, witness_digest=_compute_witness_digest(draft._payload_without_digest()))
    return MaterializedNativeView(
        root, (name,), {name: ("generated-binding", "example.py")},
        {name: MatchSurface.CAPTURED_TEXT}, {}, witness,
    )


def test_native_file_invocation_binds_only_paths_and_digests() -> None:
    view = _witnessed_view(Path("/materialized"), b"generated content")
    witness = view.materialization_witness
    assert witness is not None
    descriptor = encode_native_view_descriptor(view)
    assert descriptor == canonical_bytes(witness.to_dict(), ascii_only=True)
    request = digest_bytes(b"generated query")
    destination = witness.witness_digest
    descriptor_sha256 = digest_bytes(descriptor)
    paths = (Path("/usr/local/bin/python3"), Path("/source"), Path("/request"), view.view_root, Path("/receipt"))
    argv = native_file_worker_argv(
        *paths, request_sha256=request, destination_sha256=destination, view_descriptor_sha256=descriptor_sha256,
    )
    assert argv[:4] == (str(paths[0]), "-I", "-B", "-c")
    assert argv[5:] == (*map(str, paths[1:]), request, destination, descriptor_sha256)
    assert all("generated query" not in arg for arg in argv)
    with pytest.raises(ValueError, match="mixed_native_worker:launch_path"):
        native_file_worker_argv(
            *paths[:-1], Path("../receipt"), request_sha256=request,
            destination_sha256=destination, view_descriptor_sha256=descriptor_sha256,
        )



def test_native_worker_verifies_mounted_bytes_against_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = _witnessed_view(tmp_path, b"expected")
    witness = view.materialization_witness
    assert witness is not None
    raw = encode_native_view_descriptor(view)
    source = tmp_path / view.selected_relative_paths[0]
    source.parent.mkdir()
    source.write_bytes(b"expected")
    with pytest.raises(ValueError, match="mixed_native_worker:view_mount_writable"):
        _read_verified_view(raw, tmp_path, graph_id=MIXED_V1_GRAPH_ID,
                            destination_sha256=witness.witness_digest)
    monkeypatch.setattr(os, "fstatvfs", lambda _: SimpleNamespace(f_flag=os.ST_RDONLY))
    checked = _read_verified_view(raw, tmp_path, graph_id=MIXED_V1_GRAPH_ID,
                                  destination_sha256=witness.witness_digest)
    assert checked.path_to_binding == view.path_to_binding and checked.path_to_surface == view.path_to_surface
    with pytest.raises(ValueError, match="mixed_native_worker:view_destination"):
        _read_verified_view(raw, tmp_path, graph_id=MIXED_V1_GRAPH_ID,
                            destination_sha256=digest_bytes(b"unrelated witness"))
    unexpected = tmp_path / "unexpected"
    unexpected.write_bytes(b"extra")
    with pytest.raises(ValueError, match="mixed_native_worker:view_census"):
        _read_verified_view(raw, tmp_path, graph_id=MIXED_V1_GRAPH_ID,
                            destination_sha256=witness.witness_digest)
    unexpected.unlink()
    source.write_bytes(b"modified")
    with pytest.raises(ValueError, match="mixed_native_worker:file_digest"):
        _read_verified_view(raw, tmp_path, graph_id=MIXED_V1_GRAPH_ID,
                            destination_sha256=witness.witness_digest)



def test_native_route_binds_staged_files_and_one_receipt_directory(tmp_path: Path) -> None:
    stage, receipts = tmp_path / "stage", tmp_path / "receipts"
    stage.mkdir(mode=0o700)
    receipts.mkdir(mode=0o700)
    raw = b"generated scheduled query"
    view = _witnessed_view(tmp_path / "materialized", b"generated content")
    entry = ScheduledMixedRequest(0, "generated", 1, "native_tools_baseline", 1, digest_bytes(raw))
    layout = NativeFileLaunchLayout(Path("/usr/local/bin/python3"), tmp_path, stage, receipts, view, 10)
    metadata_root = receipts / "slot-000"
    planned = layout.plan(entry)
    assert planned.metadata_root == metadata_root and planned.argv[-4] == str(metadata_root)
    assert not metadata_root.exists()

    stage_native_file_input(stage, entry, raw, view)
    assert (stage / "slot-000/request.json").read_bytes() == raw
    assert (stage / "slot-000/view.json").read_bytes() == encode_native_view_descriptor(view)
    with pytest.raises(ValueError, match="mixed_ranking:native_file_request"):
        layout(entry, b"substitution")
    assert not metadata_root.exists()
    assert layout(entry, raw) == planned and metadata_root.is_dir()
    with pytest.raises(FileExistsError):
        layout(entry, raw)
