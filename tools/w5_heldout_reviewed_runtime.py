"""Validate the reviewed W5 envelope before spending the primary attempt.

Two envelope schemas are read. ``cloe-w5-heldout-runtime-v1`` keeps its meaning: it pins ``publication_recipe``,
the digest of a recipe that names per-run results. ``cloe-w5-heldout-runtime-v2`` (CALLER5, resolution D1)
replaces that pin with ``publication_inputs``: the digest of the publication recipe's inputs and deterministic
parameters (``w5_heldout_publication_inputs``), knowable before the run. Under v2 the per-run recipe digest is
reported in the rank observation and bound by the maintainer-approved rank plan, never compared with a pin.
Consumers key that difference on ``schema``, never on key presence.
"""

from dataclasses import dataclass
import re
from types import MappingProxyType
from collections.abc import Mapping
from typing import Any

from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json,
)
from retrieval_w5_matched_launch import MatchedRuntimeWitness

RUNTIME_SCHEMA_V1 = "cloe-w5-heldout-runtime-v1"
RUNTIME_SCHEMA_V2 = "cloe-w5-heldout-runtime-v2"
_REVIEW_SCHEMA = "cloe-w5-heldout-runtime-review-v1"
_RUNTIME_FIELDS = ("schema", "commit", "tree", "cohort_sha256", "pins")
_REVIEW_FIELDS = ("schema", "runtime_envelope_sha256", "review_result_sha256", "verdict")
_PINS = (
    "protocol", "input_commitment", "rank_source", "grade_source",
    "rank_command_shape", "grade_command_shape", "release_wheel", "oci_archive",
    "model", "model_bootstrap", "model_requirements", "model_source_manifest", "worker_closure",
    "publication_recipe", "owner_plan",
)
# v2: the same pins, except that the run-output recipe digest becomes the digest of the recipe's inputs.
_PINS_V2 = tuple("publication_inputs" if name == "publication_recipe" else name for name in _PINS)
_SCHEMA_PINS = {RUNTIME_SCHEMA_V1: _PINS, RUNTIME_SCHEMA_V2: _PINS_V2}
_GIT_OBJECT = re.compile(r"\A[0-9a-f]{40}\Z")


@dataclass(frozen=True, slots=True)
class ReviewedRuntime:
    commit: str
    tree: str
    pins: Mapping[str, str]
    review_result_sha256: str
    schema: str

    @property
    def pins_publication_recipe(self) -> bool:
        """True for v1, whose ``publication_recipe`` pin a stage compares; v2 binds it through the rank plan."""
        require(self.schema in _SCHEMA_PINS and set(self.pins) == set(_SCHEMA_PINS[self.schema]),
                "w5_reviewed_runtime:schema_pins")
        return self.schema == RUNTIME_SCHEMA_V1

    def verify_rank_witness(self, rank: MatchedRuntimeWitness) -> None:
        """Check the reviewed rank inputs that precede a stage command."""
        require(type(rank) is MatchedRuntimeWitness, "w5_reviewed_runtime:rank_witness")
        observed = {
            "rank_source": rank.source_sha256,
            "oci_archive": rank.runtime_archive_sha256,
            "model": rank.artifact_profile_sha256,
            "model_requirements": rank.requirements_sha256,
            "worker_closure": rank.worker_source_sha256,
        }
        if self.pins_publication_recipe:
            observed["publication_recipe"] = rank.publication_recipe_sha256
        require(all(self.pins[name] == "sha256:" + value for name, value in observed.items()),
                "w5_reviewed_runtime:rank_witness_pins")


def _read_record(raw: bytes, fields: tuple[str, ...], schemas: tuple[str, ...]) -> dict[str, Any]:
    record = check_keys(strict_json(raw, maximum_bytes=8192), fields, schemas[0])
    require(raw == canonical_bytes(record) and record["schema"] in schemas, "w5_reviewed_runtime:wire")
    return record


@dataclass(frozen=True, slots=True)
class RuntimePins:
    """The reviewed envelope alone: its source, cohort and normalized pins, without the review receipt."""

    commit: str
    tree: str
    cohort_sha256: str
    pins: Mapping[str, str]
    schema: str


def read_runtime_pins(envelope_raw: bytes) -> RuntimePins:
    """Parse a canonical reviewed v1 or v2 envelope; the maintainer's plan computations read only this."""
    envelope = _read_record(envelope_raw, _RUNTIME_FIELDS, (RUNTIME_SCHEMA_V1, RUNTIME_SCHEMA_V2))
    commit, tree = envelope["commit"], envelope["tree"]
    require(type(commit) is str and _GIT_OBJECT.fullmatch(commit)
            and type(tree) is str and _GIT_OBJECT.fullmatch(tree), "w5_reviewed_runtime:source_shape")
    cohort = digest_value(envelope["cohort_sha256"], "w5_runtime_cohort")
    names = _SCHEMA_PINS[envelope["schema"]]
    pins = check_keys(envelope["pins"], names, "w5_runtime_pins")
    normalized = {name: digest_value(pins[name], "w5_runtime_" + name) for name in names}
    return RuntimePins(commit, tree, cohort, MappingProxyType(normalized), envelope["schema"])


def bind_reviewed_runtime(
    envelope_raw: bytes, review_raw: bytes, *, expected_cohort: str, source: tuple[str, str],
) -> ReviewedRuntime:
    """Require a canonical operational review record for this runtime and source."""
    runtime = read_runtime_pins(envelope_raw)
    commit, tree = runtime.commit, runtime.tree
    require((commit, tree) == source, "w5_reviewed_runtime:source_changed")
    require(runtime.cohort_sha256 == expected_cohort, "w5_reviewed_runtime:cohort_changed")
    normalized = dict(runtime.pins)

    review = _read_record(review_raw, _REVIEW_FIELDS, (_REVIEW_SCHEMA,))
    require(review["verdict"] == "pass", "w5_reviewed_runtime:review_verdict")
    require(digest_value(review["runtime_envelope_sha256"], "w5_review_envelope")
            == digest_bytes(envelope_raw), "w5_reviewed_runtime:review_target")
    result = digest_value(review["review_result_sha256"], "w5_review_result")
    return ReviewedRuntime(commit, tree, MappingProxyType(normalized), result, runtime.schema)
