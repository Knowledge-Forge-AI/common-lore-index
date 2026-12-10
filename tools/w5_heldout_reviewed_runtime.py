"""Validate the reviewed W5 envelope before spending the primary attempt."""

from dataclasses import dataclass
import re
from types import MappingProxyType
from collections.abc import Mapping
from typing import Any

from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json,
)
from retrieval_w5_matched_launch import MatchedRuntimeWitness

_RUNTIME_SCHEMA = "cloe-w5-heldout-runtime-v1"
_REVIEW_SCHEMA = "cloe-w5-heldout-runtime-review-v1"
_RUNTIME_FIELDS = ("schema", "commit", "tree", "cohort_sha256", "pins")
_REVIEW_FIELDS = ("schema", "runtime_envelope_sha256", "review_result_sha256", "verdict")
_PINS = (
    "protocol", "input_commitment", "rank_source", "grade_source",
    "rank_command_shape", "grade_command_shape", "release_wheel", "oci_archive",
    "model", "model_bootstrap", "model_requirements", "model_source_manifest", "worker_closure",
    "publication_recipe", "owner_plan",
)
_GIT_OBJECT = re.compile(r"\A[0-9a-f]{40}\Z")


@dataclass(frozen=True, slots=True)
class ReviewedRuntime:
    commit: str
    tree: str
    pins: Mapping[str, str]
    review_result_sha256: str

    def verify_rank_witness(self, rank: MatchedRuntimeWitness) -> None:
        """Check the reviewed rank inputs that precede a stage command."""
        require(type(rank) is MatchedRuntimeWitness, "w5_reviewed_runtime:rank_witness")
        observed = {
            "rank_source": rank.source_sha256,
            "oci_archive": rank.runtime_archive_sha256,
            "model": rank.artifact_profile_sha256,
            "model_requirements": rank.requirements_sha256,
            "worker_closure": rank.worker_source_sha256,
            "publication_recipe": rank.publication_recipe_sha256,
        }
        require(all(self.pins[name] == "sha256:" + value for name, value in observed.items()),
                "w5_reviewed_runtime:rank_witness_pins")


def _read_record(raw: bytes, fields: tuple[str, ...], schema: str) -> dict[str, Any]:
    record = check_keys(strict_json(raw, maximum_bytes=8192), fields, schema)
    require(raw == canonical_bytes(record) and record["schema"] == schema, "w5_reviewed_runtime:wire")
    return record


@dataclass(frozen=True, slots=True)
class RuntimePins:
    """The reviewed envelope alone: its source, cohort and normalized pins, without the review receipt."""

    commit: str
    tree: str
    cohort_sha256: str
    pins: Mapping[str, str]


def read_runtime_pins(envelope_raw: bytes) -> RuntimePins:
    """Parse a canonical reviewed envelope; the maintainer's rank-plan computation reads only this."""
    envelope = _read_record(envelope_raw, _RUNTIME_FIELDS, _RUNTIME_SCHEMA)
    commit, tree = envelope["commit"], envelope["tree"]
    require(type(commit) is str and _GIT_OBJECT.fullmatch(commit)
            and type(tree) is str and _GIT_OBJECT.fullmatch(tree), "w5_reviewed_runtime:source_shape")
    cohort = digest_value(envelope["cohort_sha256"], "w5_runtime_cohort")
    pins = check_keys(envelope["pins"], _PINS, "w5_runtime_pins")
    normalized = {name: digest_value(pins[name], "w5_runtime_" + name) for name in _PINS}
    return RuntimePins(commit, tree, cohort, MappingProxyType(normalized))


def bind_reviewed_runtime(
    envelope_raw: bytes, review_raw: bytes, *, expected_cohort: str, source: tuple[str, str],
) -> ReviewedRuntime:
    """Require a canonical operational review record for this runtime and source."""
    runtime = read_runtime_pins(envelope_raw)
    commit, tree = runtime.commit, runtime.tree
    require((commit, tree) == source, "w5_reviewed_runtime:source_changed")
    require(runtime.cohort_sha256 == expected_cohort, "w5_reviewed_runtime:cohort_changed")
    normalized = dict(runtime.pins)

    review = _read_record(review_raw, _REVIEW_FIELDS, _REVIEW_SCHEMA)
    require(review["verdict"] == "pass", "w5_reviewed_runtime:review_verdict")
    require(digest_value(review["runtime_envelope_sha256"], "w5_review_envelope")
            == digest_bytes(envelope_raw), "w5_reviewed_runtime:review_target")
    result = digest_value(review["review_result_sha256"], "w5_review_result")
    return ReviewedRuntime(commit, tree, MappingProxyType(normalized), result)
