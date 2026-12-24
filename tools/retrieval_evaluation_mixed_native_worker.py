"""Run a query-file native worker so scheduled request bytes stay out of argv."""

import hashlib
import os
from pathlib import Path
import stat
import sys

from common_lore_index.retrieval.query_contracts import MatchSurface
from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES, decode_mixed_execution_request
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_views import (
    MaterializedNativeView, NATIVE_MATERIALIZATION_WITNESS_SCHEMA_V1, NativeMaterializedFileWitness,
)
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, require, safe_relative_path, strict_json,
)


_NATIVE_FILE_BOOTSTRAP = """\
import os
from pathlib import Path
import sys

source = Path(sys.argv.pop(1))
if source.resolve() != source or not (os.statvfs(source).f_flag & os.ST_RDONLY):
    raise ValueError("mixed_native_worker:source_mount")
for target in map(Path, sys.argv[1:4]):
    if source.is_relative_to(target) or target.is_relative_to(source):
        raise ValueError("mixed_native_worker:source_overlap")
sys.path[:0] = [str(source / "tools"), str(source / "src/main/python")]
from retrieval_evaluation_mixed_native_worker import main

main()
"""


def encode_native_view_descriptor(view: MaterializedNativeView) -> bytes:
    """Serialize the materialization witness committed by the native destination."""
    witness = view.materialization_witness
    require(witness is not None, "mixed_native_worker:witness_missing")
    assert witness is not None
    return canonical_bytes(witness.to_dict(), ascii_only=True)


def native_file_worker_argv(
    interpreter: Path, source_root: Path, input_root: Path, view_root: Path, receipt_root: Path, *,
    request_sha256: str, destination_sha256: str, view_descriptor_sha256: str,
) -> tuple[str, ...]:
    """Plan the isolated worker invocation from paths and commitments alone."""
    paths = (interpreter, source_root, input_root, view_root, receipt_root)
    require(all(path.is_absolute() and ".." not in path.parts and "\0" not in str(path)
                for path in paths), "mixed_native_worker:launch_path")
    return (
        str(interpreter), "-I", "-B", "-c", _NATIVE_FILE_BOOTSTRAP,
        *(str(path) for path in paths[1:]),
        digest_value(request_sha256, "mixed_native_worker_request"),
        digest_value(destination_sha256, "mixed_native_worker_destination"),
        digest_value(view_descriptor_sha256, "mixed_native_worker_view_descriptor"),
    )


_WITNESS_FIELDS = (
    "schema_version", "graph_id", "publication_bundle_id", "snapshot_manifest_id", "graph_candidate_id",
    "policy_digest", "snapshot_vector", "selected_aliases", "include_extracted_metadata_for_non_body",
    "excluded_bindings", "files", "total_bytes", "witness_digest",
)
_FILE_FIELDS = (
    "binding_id", "alias", "snapshot_id", "source_relative_path", "view_relative_path",
    "match_surface", "byte_length", "content_sha256",
)


def _directory_identity(root: Path) -> tuple[int, int]:
    observed = root.stat(follow_symlinks=False)
    require(stat.S_ISDIR(observed.st_mode), "mixed_native_worker:view_root")
    return observed.st_dev, observed.st_ino


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _verify_file(path: Path, expected: NativeMaterializedFileWitness) -> None:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as stream:
        before = os.fstat(stream.fileno())
        require(bool(os.fstatvfs(stream.fileno()).f_flag & os.ST_RDONLY), "mixed_native_worker:view_mount_writable")
        require(stat.S_ISREG(before.st_mode) and before.st_size == expected.byte_length,
                "mixed_native_worker:file_size")
        digest = hashlib.sha256()
        remaining = expected.byte_length
        while remaining:
            chunk = stream.read(min(65536, remaining))
            require(bool(chunk), "mixed_native_worker:file_size")
            digest.update(chunk)
            remaining -= len(chunk)
        after = os.fstat(stream.fileno())
        require(_file_identity(before) == _file_identity(after) and not stream.read(1)
                and "sha256:" + digest.hexdigest() == expected.content_sha256,
                "mixed_native_worker:file_digest")


def _read_verified_view(raw: bytes, root: Path, *, graph_id: str, destination_sha256: str) -> MaterializedNativeView:
    witness = check_keys(strict_json(raw), _WITNESS_FIELDS, "mixed_native_worker_witness")
    require(raw == canonical_bytes(witness, ascii_only=True), "mixed_native_worker:view_encoding")
    digest = witness.pop("witness_digest")
    require(witness["schema_version"] == NATIVE_MATERIALIZATION_WITNESS_SCHEMA_V1
            and witness["graph_id"] == graph_id and digest == destination_sha256
            and digest == digest_bytes(canonical_bytes(witness, ascii_only=True)),
            "mixed_native_worker:view_destination")
    files = witness["files"]
    excluded = witness["excluded_bindings"]
    require(type(files) is list and type(excluded) is dict
            and all(type(value) is str for value in excluded.values()), "mixed_native_worker:view_members")
    entries = {}
    for row in files:
        item = NativeMaterializedFileWitness(**check_keys(row, _FILE_FIELDS, "mixed_native_worker_file")).validate()
        name = safe_relative_path(item.view_relative_path)
        require(name not in entries, "mixed_native_worker:view_paths")
        entries[name] = item
    total_bytes = witness["total_bytes"]
    require(type(total_bytes) is int and sum(item.byte_length for item in entries.values()) == total_bytes,
            "mixed_native_worker:view_total_bytes")

    def refuse_unreadable(error: OSError) -> None:
        raise ValueError("mixed_native_worker:view_unreadable") from error

    seen = set()
    for directory, dirs, filenames in os.walk(root, onerror=refuse_unreadable):
        parent = Path(directory)
        require(not any((parent / name).is_symlink() for name in (*dirs, *filenames)),
                "mixed_native_worker:view_symlink")
        for filename in filenames:
            path = parent / filename
            name = path.relative_to(root).as_posix()
            require(name in entries, "mixed_native_worker:view_census")
            _verify_file(path, entries[name])
            seen.add(name)
    require(seen == entries.keys(), "mixed_native_worker:view_census")
    return MaterializedNativeView(
        root, tuple(entries), {name: (item.binding_id, item.source_relative_path) for name, item in entries.items()},
        {name: MatchSurface(item.match_surface) for name, item in entries.items()}, excluded,
    )


def execute_native_query_file(
    input_root: Path, view_root: Path, receipt_root: Path, *,
    request_sha256: str, destination_sha256: str, view_descriptor_sha256: str,
) -> bytes:
    """Read one sealed request and write the same-process delivery metadata."""
    input_identity = root_identity(input_root)
    receipt_identity = root_identity(receipt_root)
    require(view_root.is_absolute() and view_root.resolve() == view_root, "mixed_native_worker:view_root")
    view_identity = _directory_identity(view_root)
    roots = (input_root, view_root, receipt_root)
    require(len({input_identity, view_identity, receipt_identity}) == len(roots)
            and not any(left.is_relative_to(right) for left in roots for right in roots if left != right),
            "mixed_native_worker:overlapping_roots")
    require(all(os.statvfs(root).f_flag & os.ST_RDONLY for root in (input_root, view_root)),
            "mixed_native_worker:input_mount_writable")
    require(not any(receipt_root.iterdir()), "mixed_native_worker:receipt_root_not_empty")
    require({path.name for path in input_root.iterdir()} == {"request.json", "view.json"},
            "mixed_native_worker:input_census")
    raw = read_member(input_root, "request.json", max_bytes=MAX_REQUEST_BYTES, expected_sha256=request_sha256)
    request = decode_mixed_execution_request(
        raw, expected_sha256=request_sha256, destination_sha256=destination_sha256,
    )
    require(request.arm == "native_tools_baseline", "mixed_native_worker:wrong_arm")
    descriptor_raw = read_member(
        input_root, "view.json", max_bytes=MAX_JSON_BYTES, expected_sha256=view_descriptor_sha256,
    )
    view = _read_verified_view(descriptor_raw, view_root, graph_id=request.graph_id,
                               destination_sha256=destination_sha256)
    require(root_identity(input_root) == input_identity, "mixed_native_worker:input_root_replaced")
    require(_directory_identity(view_root) == view_identity, "mixed_native_worker:view_root_replaced")
    state, envelope, elapsed, accounting = execute_native_baseline_task(request, view)
    frame = canonical_bytes(envelope.to_dict(), ascii_only=True) + b"\n"
    require(_directory_identity(view_root) == view_identity, "mixed_native_worker:view_root_replaced")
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
