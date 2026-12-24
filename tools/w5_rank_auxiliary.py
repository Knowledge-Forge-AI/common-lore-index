"""Load the rank-only attempt controls pinned by its source capsule."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from retrieval_body_study_files import read_member
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_public_text_sources import closure_identity
from retrieval_semantic_generator_worker_contracts import ATTEMPT_ID_PATTERN, WORKER_SOURCE_FILES
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_rank_command_adapter import RankControls


RANK_AUXILIARY_MEMBER = "rank-auxiliary.json"
RANK_AUXILIARY_LIMIT = 1024 * 1024


@dataclass(frozen=True, slots=True)
class RankAuxiliary:
    attempt: str
    closure: Mapping[str, str]
    markers: tuple[str, ...] = field(repr=False)

    def worker_source_sha256(self):
        return closure_identity("worker", self.closure)[7:]

    def bind_plan(self, plan):
        require_match(self.worker_source_sha256() == digest_value(plan.runtime.worker_source_sha256),
                      "w5_rank_auxiliary_worker_source")
        return RankControls(plan.commitment, plan.protocol_sha256, plan.operator_decision_sha256,
                            PrivateMarkerScope.create(self.markers), self.attempt, self.closure)


def read_rank_auxiliary(root, expected_sha256):
    """Read exact attempt, marker, and worker manifest bytes."""
    pin = "sha256:" + digest_value(expected_sha256)
    raw = read_member(root, RANK_AUXILIARY_MEMBER, max_bytes=RANK_AUXILIARY_LIMIT, expected_sha256=pin)
    row = check_keys(strict_json(raw, maximum_bytes=RANK_AUXILIARY_LIMIT),
                     ("attempt_id", "private_markers", "worker_source_closure"), "w5_rank_auxiliary")
    require_match(canonical_bytes(row) == raw, "w5_rank_auxiliary_wire")
    attempt = row["attempt_id"]
    require_match(type(attempt) is str and ATTEMPT_ID_PATTERN.fullmatch(attempt) is not None,
                  "w5_rank_auxiliary_attempt")
    closure = row["worker_source_closure"]
    require_match(type(closure) is dict and set(closure) == set(WORKER_SOURCE_FILES)
                  and all(type(value) is str and value.startswith("sha256:")
                          and value == "sha256:" + digest_value(value[7:]) for value in closure.values()),
                  "w5_rank_auxiliary_worker_source")
    markers = row["private_markers"]
    require_match(type(markers) is list and all(type(marker) is str for marker in markers), "w5_rank_auxiliary_markers")
    return RankAuxiliary(attempt, MappingProxyType(closure), tuple(markers))
