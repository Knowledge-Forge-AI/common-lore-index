"""Deterministic mixed-v1 retrieval evaluation fixture materialization and config builders (S2).

The fixture root and home writers live in the tools-owned ``retrieval_evaluation_mixed_homes``.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from retrieval_evaluation_mixed_homes import (
    MIXED_V1_FIXTURE_ROOT as MIXED_V1_FIXTURE_ROOT,
    write_mixed_v1_postgres_home as write_mixed_v1_postgres_home,
    write_mixed_v1_sqlite_home as write_mixed_v1_sqlite_home,
)
from retrieval_evaluation_mixed_policy import (
    MIXED_V1_ALIAS_BY_BINDING_ID as MIXED_V1_ALIAS_BY_BINDING_ID,
    MIXED_V1_BINDING_IDS as MIXED_V1_BINDING_IDS,
    MIXED_V1_BINDINGS as MIXED_V1_BINDINGS,
    MIXED_V1_GRAPH_ID as MIXED_V1_GRAPH_ID,
    binding_id_for_alias as binding_id_for_alias,
    build_mixed_v1_projection_policy as build_mixed_v1_projection_policy,
)


def _load_python_sources_manifest() -> dict[str, Any]:
    manifest_path = MIXED_V1_FIXTURE_ROOT / "python-sources-v1.json"
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("invalid python-sources-v1.json")
    return raw


def _generate_edge_case_files(companion_root: Path) -> None:
    gen_dir = companion_root / "generated"
    gen_dir.mkdir(parents=True, exist_ok=True)

    trunc_lines: list[str] = [
        "# Deterministic Truncatable Prose Reference (mixed-v1)",
        "",
        "TRUNCATABLE_PROSE_PREFIX_MARKER_V1: findable within projected 262144-byte prefix.",
        "",
    ]
    filler = "Deterministic reference paragraph line for bounded chunk and file truncation proof. "
    trunc_lines.extend(f"Line {idx:04d}: {filler}" for idx in range(3400))
    trunc_lines.append(
        "TRUNCATABLE_PROSE_BEYOND_CAP_MARKER_V1: located past the 262144-byte per-file projection cap."
    )
    (gen_dir / "truncatable_prose.md").write_bytes(("\n".join(trunc_lines) + "\n").encode("utf-8"))

    oversized_header = "OVERSIZED_EXCLUSIVE_SENTINEL_8841: over 1 MiB artifact input bound.\n"
    oversized_block = ("0123456789abcdef" * 5 + "\n") * 13500
    (gen_dir / "oversized_dump.txt").write_bytes((oversized_header + oversized_block).encode("utf-8"))

    long_line = "# Long line multibyte note\n" + ("Δ-quorum-λ-verified-" * 520) + "LONG_LINE_TAIL_MARKER_V1\n"
    (gen_dir / "long_line_notes.md").write_bytes(long_line.encode("utf-8"))

    crlf_bytes = (
        b"CRLF Normalized Notes\r\n"
        b"CRLF_NORMALIZED_CITATION_MARKER_V1: line two with crlf\r\n"
        b"Standalone CR line three\r"
        b"Final LF line four\n"
    )
    (gen_dir / "crlf_notes.txt").write_bytes(crlf_bytes)
    nul_bytes = (
        b"Deterministic NUL-byte rejection test fixture file for mixed-v1 companion corpus.\n"
        b"This header exceeds the one-hundred-sixty character text summary window so that\n"
        b"metadata payload observations remain valid JSONB while body decoding rejects NUL.\n"
        b"\x00BINARY_NUL_REJECTED_MARKER_V1\n"
    )
    (gen_dir / "binary_nul.txt").write_bytes(nul_bytes)
    (gen_dir / "invalid_utf8.txt").write_bytes(b"valid ascii header\n\xff\xfeINVALID_UTF8_REJECTED_MARKER_V1\n")


def materialize_mixed_v1_working_copy(
    target_root: Path,
    *,
    generation: int = 1,
) -> Path:
    """Materialize a complete mixed-v1 working copy for generation 1 or 2."""
    if generation not in (1, 2):
        raise ValueError(f"unsupported mixed-v1 generation: {generation!r}")
    if target_root.exists():
        shutil.rmtree(target_root)
    target_root.mkdir(parents=True, exist_ok=True)

    for alias in MIXED_V1_BINDINGS:
        shutil.copytree(MIXED_V1_FIXTURE_ROOT / alias, target_root / alias)

    py_manifest = _load_python_sources_manifest()
    py_files: dict[str, str] = dict(py_manifest["generation_1"])
    if generation == 2:
        for deleted_rel in py_manifest.get("generation_2_deleted", ()):
            py_files.pop(deleted_rel, None)
        for rel_path, content in py_manifest.get("generation_2_overrides", {}).items():
            py_files[rel_path] = content

    for rel_path, content in sorted(py_files.items()):
        dest = target_root / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content.encode("utf-8"))

    for sh_rel in ("core/scripts/bootstrap.sh", "companion/deploy.sh"):
        sh_path = target_root / sh_rel
        if sh_path.is_file():
            os.chmod(sh_path, 0o755)

    _generate_edge_case_files(target_root / "companion")
    return target_root


def compute_working_copy_digests(
    working_copy_root: Path,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Compute sorted SHA-256 and byte-size inventory across all four binding roots."""
    inventory: dict[tuple[str, str], dict[str, Any]] = {}
    for alias in MIXED_V1_BINDINGS:
        binding_root = working_copy_root / alias
        if not binding_root.is_dir():
            continue
        for file_path in sorted(binding_root.rglob("*")):
            if not file_path.is_file():
                continue
            rel_posix = file_path.relative_to(binding_root).as_posix()
            raw = file_path.read_bytes()
            inventory[(alias, rel_posix)] = {
                "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "size_bytes": len(raw),
            }
    return inventory


__all__ = [
    "MIXED_V1_ALIAS_BY_BINDING_ID",
    "MIXED_V1_BINDINGS",
    "MIXED_V1_BINDING_IDS",
    "MIXED_V1_FIXTURE_ROOT",
    "MIXED_V1_GRAPH_ID",
    "binding_id_for_alias",
    "build_mixed_v1_projection_policy",
    "compute_working_copy_digests",
    "materialize_mixed_v1_working_copy",
    "write_mixed_v1_postgres_home",
    "write_mixed_v1_sqlite_home",
]
