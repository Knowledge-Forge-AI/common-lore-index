"""Stage and verify the custodian-approved public mixed-v1 calibration inputs."""

from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path

from retrieval_body_study_files import MAX_MEMBER_BYTES, publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_schema import EvaluationTask, FreezeManifest, TASK_FAMILIES
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json,
)


SCHEMA = "cloe-mixed-public-calibration-projection-v1"
PROJECTION_MEMBER = "tasks/public-calibration-projection.json"
FREEZE_MEMBER = "freeze-v1.json"


@dataclass(frozen=True, slots=True)
class PublicCalibrationCatalog:
    catalog_sha256: str
    tasks: tuple[EvaluationTask, ...]

    def validate(self) -> "PublicCalibrationCatalog":
        digest_value(self.catalog_sha256, "public_calibration_catalog")
        require(len(self.tasks) == 24, "public_calibration:case_count")
        for task in self.tasks:
            task.validate()
            require(task.split == "calibration", "public_calibration:split")
        require(len({task.task_id for task in self.tasks}) == 24, "public_calibration:case_identity")
        require(Counter(task.family for task in self.tasks) == {
            family: calibration_count for family, (_, calibration_count, _) in TASK_FAMILIES.items()
        }, "public_calibration:family_census")
        return self

    def calibration_tasks(self) -> tuple[EvaluationTask, ...]:
        return self.tasks

    def catalog_digest(self) -> str:
        return self.catalog_sha256

    def projection_bytes(self) -> bytes:
        return canonical_bytes({
            "schema": SCHEMA, "catalog_sha256": self.catalog_sha256,
            "tasks": [task.to_dict() for task in self.tasks],
        }, ascii_only=True)


def read_public_calibration_catalog(
    raw: bytes, *, expected_projection_sha256: str, expected_catalog_sha256: str,
) -> PublicCalibrationCatalog:
    """Use independently delivered projection and full catalog digest anchors."""
    anchor = digest_value(expected_projection_sha256, "public_calibration_projection")
    require(type(raw) is bytes and len(raw) <= MAX_JSON_BYTES and digest_bytes(raw) == anchor,
            "public_calibration:projection_digest")
    source = check_keys(strict_json(raw), ("schema", "catalog_sha256", "tasks"), "public_calibration")
    require(source["schema"] == SCHEMA and raw == canonical_bytes(source, ascii_only=True),
            "public_calibration:projection_encoding")
    require(source["catalog_sha256"] == digest_value(expected_catalog_sha256, "public_calibration_catalog"),
            "public_calibration:catalog_binding")
    rows = source["tasks"]
    require(type(rows) is list and len(rows) == 24 and all(type(row) is dict for row in rows),
            "public_calibration:case_count")
    tasks = tuple(EvaluationTask.from_mapping(row) for row in rows)
    require(canonical_bytes([task.to_dict() for task in tasks], ascii_only=True)
            == canonical_bytes(rows, ascii_only=True), "public_calibration:task_encoding")
    return PublicCalibrationCatalog(expected_catalog_sha256, tasks).validate()



def _require_public_source_names(freeze: FreezeManifest) -> None:
    # Only the projection may populate tasks in the calibration fixture.
    require(all(not (set(Path(name).parts) & {"tasks", "baseline"}) and name != FREEZE_MEMBER
                for name in freeze.committed_fixture_files), "public_calibration:unexpected_source_member")



def _read_freeze(
    raw: bytes, *, expected_freeze_sha256: str, expected_catalog_sha256: str,
) -> FreezeManifest:
    expected = digest_value(expected_freeze_sha256, "public_calibration_freeze")
    require(type(raw) is bytes and len(raw) <= MAX_JSON_BYTES and digest_bytes(raw) == expected,
            "public_calibration:freeze_digest")
    record = strict_json(raw)
    require(type(record) is dict, "public_calibration:freeze_object")
    freeze = FreezeManifest.from_mapping(record)
    require(raw == canonical_bytes(freeze.to_dict(), ascii_only=True), "public_calibration:freeze_encoding")
    require(freeze.catalog_sha256 == expected_catalog_sha256, "public_calibration:freeze_catalog_binding")
    _require_public_source_names(freeze)
    return freeze


@dataclass(frozen=True, slots=True)
class PublicCalibrationAnchors:
    """Digests issued independently of the calibration process."""

    projection_sha256: str
    catalog_sha256: str
    freeze_sha256: str


def stage_public_calibration_fixture(
    committed_root: Path,
    output_root: Path,
    *,
    freeze_raw: bytes,
    projection_raw: bytes,
    anchors: PublicCalibrationAnchors,
) -> None:
    """Stage the exact frozen content and public projection in a fresh owned root."""
    read_public_calibration_catalog(
        projection_raw, expected_projection_sha256=anchors.projection_sha256,
        expected_catalog_sha256=anchors.catalog_sha256,
    )
    freeze = _read_freeze(freeze_raw, expected_freeze_sha256=anchors.freeze_sha256,
                          expected_catalog_sha256=anchors.catalog_sha256)
    require(not committed_root.is_relative_to(output_root) and not output_root.is_relative_to(committed_root),
            "public_calibration:overlapping_fixture_roots")
    identity = root_identity(output_root)
    require(not any(output_root.iterdir()), "public_calibration:fixture_root_not_empty")
    for name, digest in freeze.committed_fixture_files.items():
        raw = read_member(committed_root, name, max_bytes=MAX_MEMBER_BYTES, expected_sha256=digest)
        require(root_identity(output_root) == identity, "public_calibration:fixture_root_replaced")
        publish_member(output_root, name, raw)
    require(root_identity(output_root) == identity, "public_calibration:fixture_root_replaced")
    publish_member(output_root, FREEZE_MEMBER, freeze_raw)
    publish_member(output_root, PROJECTION_MEMBER, projection_raw)


def _require_fixture_census(fixture_root: Path, freeze: FreezeManifest) -> None:
    seen = set()
    for path in fixture_root.rglob("*"):
        require(not path.is_symlink(), "public_calibration:fixture_symlink")
        if path.is_dir():
            continue
        require(path.is_file(), "public_calibration:fixture_special_file")
        seen.add(path.relative_to(fixture_root).as_posix())
    require(seen == set(freeze.committed_fixture_files) | {FREEZE_MEMBER, PROJECTION_MEMBER},
            "public_calibration:fixture_census")


def verified_public_calibration_archive(
    fixture_root: Path, catalog: PublicCalibrationCatalog, freeze: FreezeManifest,
) -> dict[str, bytes]:
    """Read only committed public members at the final admission boundary."""
    catalog.validate()
    require(freeze.catalog_sha256 == catalog.catalog_digest(), "public_calibration:freeze_catalog_binding")
    identity = root_identity(fixture_root)
    _require_public_source_names(freeze)
    _require_fixture_census(fixture_root, freeze)
    require(bool(os.statvfs(fixture_root).f_flag & os.ST_RDONLY), "public_calibration:fixture_not_read_only")
    digests = dict(freeze.committed_fixture_files)
    digests[FREEZE_MEMBER] = freeze.freeze_digest()
    digests[PROJECTION_MEMBER] = digest_bytes(catalog.projection_bytes())
    members = {
        name: read_member(fixture_root, name, max_bytes=MAX_MEMBER_BYTES, expected_sha256=digest)
        for name, digest in sorted(digests.items())
    }
    require(root_identity(fixture_root) == identity, "public_calibration:fixture_root_replaced")
    return members


def read_public_calibration_fixture(
    fixture_root: Path, *, anchors: PublicCalibrationAnchors,
) -> tuple[PublicCalibrationCatalog, FreezeManifest]:
    """Read the pinned inputs and refuse a mount that would archive extra files."""
    identity = root_identity(fixture_root)
    freeze_raw = read_member(fixture_root, FREEZE_MEMBER, max_bytes=MAX_JSON_BYTES,
                             expected_sha256=anchors.freeze_sha256)
    freeze = _read_freeze(freeze_raw, expected_freeze_sha256=anchors.freeze_sha256,
                          expected_catalog_sha256=anchors.catalog_sha256)
    _require_fixture_census(fixture_root, freeze)
    projection_raw = read_member(fixture_root, PROJECTION_MEMBER, max_bytes=MAX_JSON_BYTES,
                                 expected_sha256=anchors.projection_sha256)
    catalog = read_public_calibration_catalog(
        projection_raw, expected_projection_sha256=anchors.projection_sha256,
        expected_catalog_sha256=anchors.catalog_sha256,
    )
    require(root_identity(fixture_root) == identity, "public_calibration:fixture_root_replaced")
    return catalog, freeze
