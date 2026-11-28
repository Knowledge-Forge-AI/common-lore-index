"""Run a query-file native worker so scheduled request bytes stay out of argv."""

import os
from pathlib import Path
import sys

from common_lore_index.retrieval.query_contracts import MatchSurface
from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES, decode_mixed_execution_request
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_views import MaterializedNativeView
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, require, safe_relative_path, strict_json,
)


def execute_native_query_file(
    input_root: Path, view_root: Path, receipt_root: Path, *,
    request_sha256: str, destination_sha256: str, view_descriptor_sha256: str,
) -> bytes:
    """Read one sealed request and write the same-process delivery metadata."""
    input_identity = root_identity(input_root)
    receipt_identity = root_identity(receipt_root)
    require(view_root.is_absolute() and view_root.resolve() == view_root and view_root.is_dir(),
            "mixed_native_worker:view_root")
    roots = (input_root, view_root, receipt_root)
    require(input_identity != receipt_identity and len(set(roots)) == len(roots)
            and not any(left.is_relative_to(right) for left in roots for right in roots if left != right),
            "mixed_native_worker:overlapping_roots")
    require(all(os.statvfs(root).f_flag & os.ST_RDONLY for root in (input_root, view_root)),
            "mixed_native_worker:input_mount_writable")
    require(not any(receipt_root.iterdir()), "mixed_native_worker:receipt_root_not_empty")
    raw = read_member(input_root, "request.json", max_bytes=MAX_REQUEST_BYTES, expected_sha256=request_sha256)
    request = decode_mixed_execution_request(
        raw, expected_sha256=request_sha256, destination_sha256=destination_sha256,
    )
    require(request.arm == "native_tools_baseline", "mixed_native_worker:wrong_arm")
    descriptor_raw = read_member(
        input_root, "view.json", max_bytes=MAX_JSON_BYTES, expected_sha256=view_descriptor_sha256,
    )
    descriptor = check_keys(strict_json(descriptor_raw), ("paths", "bindings", "surfaces", "excluded"),
                            "mixed_native_worker_view")
    require(descriptor_raw == canonical_bytes(descriptor), "mixed_native_worker:view_encoding")
    bindings = descriptor["bindings"]
    surfaces = descriptor["surfaces"]
    excluded = descriptor["excluded"]
    require(type(bindings) is dict and all(type(item) is list and len(item) == 2
            and all(type(value) is str for value in item) for item in bindings.values()),
            "mixed_native_worker:view_bindings")
    require(type(excluded) is dict and all(type(value) is str for value in excluded.values()),
            "mixed_native_worker:view_exclusions")
    require(type(descriptor["paths"]) is list and type(surfaces) is dict,
            "mixed_native_worker:view_members")
    paths = tuple(safe_relative_path(path) for path in descriptor["paths"])
    require(len(paths) == len(set(paths)) and set(paths) == set(bindings) == set(surfaces),
            "mixed_native_worker:view_paths")
    require(all(type(value) is str and value in {surface.value for surface in MatchSurface}
                for value in surfaces.values()), "mixed_native_worker:view_surfaces")
    view = MaterializedNativeView(
        view_root, paths, {path: (value[0], safe_relative_path(value[1])) for path, value in bindings.items()},
        {path: MatchSurface(value) for path, value in surfaces.items()}, excluded,
    )
    require(root_identity(input_root) == input_identity, "mixed_native_worker:input_root_replaced")
    state, envelope, elapsed, accounting = execute_native_baseline_task(request, view)
    frame = canonical_bytes(envelope.to_dict(), ascii_only=True) + b"\n"
    require(root_identity(receipt_root) == receipt_identity, "mixed_native_worker:receipt_root_replaced")
    publish_member(receipt_root, "metadata.json", canonical_bytes({
        "request_sha256": request_sha256, "destination_sha256": destination_sha256,
        "stdout_sha256": digest_bytes(frame), "state": state.value, "elapsed_ns": elapsed,
        "byte_accounting": accounting.to_dict(),
    }))
    return frame


def main() -> None:
    input_path, view_path, receipt_path, request, destination, view = sys.argv[1:]
    sys.stdout.buffer.write(execute_native_query_file(
        Path(input_path), Path(view_path), Path(receipt_path),
        request_sha256=request, destination_sha256=destination, view_descriptor_sha256=view,
    ))


if __name__ == "__main__":
    main()
