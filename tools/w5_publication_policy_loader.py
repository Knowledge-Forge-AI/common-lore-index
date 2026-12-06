"""Read and reconstruct the full W5 projection policy from pinned bytes."""

from dataclasses import replace

from retrieval_body_study_files import read_member
from retrieval_supplement_pin import policy_from_bytes
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_publications import full_policy_digest
from retrieval_w5_matched_rank_plan import PLAN_LIMIT


POLICY_MEMBER = "publication-projection-policy.json"


def load_publication_policy(controls, expected_sha256):
    """Preserve every verified limit when adapting the legacy policy decoder."""
    expected = digest_value(expected_sha256)
    raw = read_member(controls, POLICY_MEMBER, max_bytes=PLAN_LIMIT, expected_sha256="sha256:" + expected)
    row = strict_json(raw, maximum_bytes=PLAN_LIMIT)
    require_match(type(row) is dict and canonical_bytes(row) == raw, "w5_publication_policy_wire")
    max_files = row.pop("max_projected_files", None)
    require_match(type(max_files) is int and max_files > 0, "w5_publication_policy_file_limit")
    policy = replace(policy_from_bytes(canonical_bytes(row)), max_projected_files=max_files).validate()
    require_match(full_policy_digest(policy) == expected, "w5_publication_policy_pin")
    return policy
