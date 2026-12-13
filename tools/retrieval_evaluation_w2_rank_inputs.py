"""Persisted W2 rank inputs (W2-BUILD-10): the ``RankAdmission`` that crosses from step 6 to the rank role.

``write_rank_inputs`` publishes, into an existing empty root and each member exclusively, ``declaration.json``,
``schedule.json``, every admitted source file under ``sources/`` (the candidate sources, the binding as
``SOURCE_MEMBER`` and the native launch plan), and last the manifest ``rank-inputs.json``. The manifest is
``cloe-w2-matched-rank-inputs-v1``: ``{schema, attempt_id, admission_sha256, schedule_sha256, destinations_sha256,
cases, destinations, source_files}`` in canonical ASCII JSON. A partial set has no manifest and is refused.

``read_rank_inputs`` takes its anchors from the grant (or, inside the role, from the grant-bound recipe): the
declaration must digest to ``admission_sha256``, the schedule to ``schedule_sha256`` and the ordered destinations to
``destinations_sha256`` (``destinations_digest``, the grade release's rule). The manifest's source digests must equal
the anchored declaration's ``candidate_closure_digests`` and every source member is read against its digest. Nothing
here names a task, gold, membership or safety field. Refusals are bounded ``w2_rank_inputs:<code>`` values.
"""

from collections.abc import Mapping
import os
from pathlib import Path
from types import MappingProxyType
from typing import Any

from retrieval_body_study_files import MAX_MEMBER_BYTES, publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_admission import MixedAdmission
from retrieval_evaluation_w2_rank_engine import RankAdmission
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, fail, is_digest, require, safe_id,
    strict_json,
)

INPUTS_SCHEMA = "cloe-w2-matched-rank-inputs-v1"
MANIFEST = "rank-inputs.json"
DECLARATION = "declaration.json"
SCHEDULE = "schedule.json"
SOURCES = "sources/"
MANIFEST_FIELDS = ("schema", "attempt_id", "admission_sha256", "schedule_sha256", "destinations_sha256", "cases",
                   "destinations", "source_files")
MAX_MANIFEST_BYTES = 4 * 1024 * 1024


def destinations_digest(destinations: tuple[str, ...]) -> str:
    """The ordered per-slot destination digest rule the grade release checks (``destinations_sha256``)."""
    return digest_bytes(canonical_bytes(list(destinations)))


def _empty(root: Path) -> tuple[int, int]:
    try:
        identity = root_identity(root)
        empty = not os.listdir(root)
    except (OSError, RuntimeError, ValueError):
        fail("w2_rank_inputs:root")
    require(empty, "w2_rank_inputs:root")
    return identity


def write_rank_inputs(root: Path, admission: RankAdmission) -> str:
    """Publish the admission into an existing empty root; returns the manifest digest."""
    identity = _empty(root)
    sources = dict(admission.source_files)
    require(all(type(name) is str and type(raw) is bytes for name, raw in sources.items()), "w2_rank_inputs:sources")
    manifest = canonical_bytes({
        "schema": INPUTS_SCHEMA, "attempt_id": admission.attempt_id, "admission_sha256": admission.admission_sha256,
        "schedule_sha256": admission.schedule_sha256, "destinations_sha256": destinations_digest(admission.destinations),
        "cases": [list(case) for case in admission.authority.cases], "destinations": list(admission.destinations),
        "source_files": {name: digest_bytes(raw) for name, raw in sorted(sources.items())},
    }, ascii_only=True)
    require(len(manifest) <= MAX_MANIFEST_BYTES, "w2_rank_inputs:manifest")
    try:
        publish_member(root, DECLARATION, admission.declaration)
        publish_member(root, SCHEDULE, admission.schedule)
        for name, raw in sorted(sources.items()):
            publish_member(root, SOURCES + name, raw)
        publish_member(root, MANIFEST, manifest)
        unchanged = root_identity(root) == identity
    except (OSError, RuntimeError, ValueError):
        fail("w2_rank_inputs:publish")
    require(unchanged, "w2_rank_inputs:root_replaced")
    return digest_bytes(manifest)


def _cases(value: object) -> tuple[tuple[str, int], ...]:
    if not isinstance(value, list) or not value:
        fail("w2_rank_inputs:manifest")
    cases: list[tuple[str, int]] = []
    for row in value:
        require(type(row) is list and len(row) == 2 and type(row[0]) is str and type(row[1]) is int,
                "w2_rank_inputs:manifest")
        cases.append((str(row[0]), int(row[1])))
    return tuple(cases)


def _manifest(raw: bytes, anchors: Mapping[str, str]) -> dict[str, Any]:
    try:
        manifest = check_keys(strict_json(raw, maximum_bytes=MAX_MANIFEST_BYTES), MANIFEST_FIELDS, "w2_rank_inputs")
        safe_id(manifest["attempt_id"], "w2_rank_inputs")
    except ValueError:
        fail("w2_rank_inputs:manifest")
    destinations, files = manifest["destinations"], manifest["source_files"]
    require(manifest["schema"] == INPUTS_SCHEMA and raw == canonical_bytes(manifest, ascii_only=True)
            and type(destinations) is list and all(is_digest(value) for value in destinations)
            and type(files) is dict and all(type(name) is str and is_digest(value) for name, value in files.items()),
            "w2_rank_inputs:manifest")
    require(all(manifest[key] == value for key, value in anchors.items())
            and destinations_digest(tuple(destinations)) == anchors["destinations_sha256"], "w2_rank_inputs:anchor")
    return manifest


def read_rank_inputs(
    root: Path, *, admission_sha256: str, schedule_sha256: str, destinations_sha256: str,
) -> RankAdmission:
    """The persisted admission, read against the grant's anchors and the declaration's own source digests."""
    anchors = {"admission_sha256": digest_value(admission_sha256, "w2_rank_inputs_anchor"),
               "schedule_sha256": digest_value(schedule_sha256, "w2_rank_inputs_anchor"),
               "destinations_sha256": digest_value(destinations_sha256, "w2_rank_inputs_anchor")}
    try:
        identity = root_identity(root)
        manifest = _manifest(read_member(root, MANIFEST, max_bytes=MAX_MANIFEST_BYTES), anchors)
        declaration = read_member(root, DECLARATION, max_bytes=MAX_JSON_BYTES, expected_sha256=anchors["admission_sha256"])
        schedule = read_member(root, SCHEDULE, max_bytes=MAX_JSON_BYTES, expected_sha256=anchors["schedule_sha256"])
    except (OSError, RuntimeError, ValueError) as error:
        if str(error).startswith("w2_rank_inputs:"):
            raise
        fail("w2_rank_inputs:member")
    try:
        closure = strict_json(declaration)["candidate_closure_digests"]
    except (KeyError, TypeError, ValueError):
        fail("w2_rank_inputs:declaration")
    require(closure == manifest["source_files"], "w2_rank_inputs:sources")
    try:
        files = {name: read_member(root, SOURCES + name, max_bytes=MAX_MEMBER_BYTES, expected_sha256=digest)
                 for name, digest in manifest["source_files"].items()}
        unchanged = root_identity(root) == identity
    except (OSError, RuntimeError, ValueError):
        fail("w2_rank_inputs:member")
    require(unchanged, "w2_rank_inputs:root_replaced")
    authority = MixedAdmission(anchors["admission_sha256"], _cases(manifest["cases"]))
    return RankAdmission(manifest["attempt_id"], declaration, schedule, authority, MappingProxyType(files),
                         tuple(manifest["destinations"]))
