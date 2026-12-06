"""Identify the exact built-in qualification fixture without reading study data."""

from hashlib import sha256

from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import InputCommitment, require_match
from common_lore_index_test_support.retrieval_w5_matched_fixture import make_native_qualification_archives, synthetic_tar


def native_qualification_commitment() -> InputCommitment:
    archives = make_native_qualification_archives()
    header = strict_json(archives.evaluator["cohort.json"], maximum_bytes=4096)
    return InputCommitment(
        header["cohort"], sha256(synthetic_tar(archives.evaluator)).hexdigest(),
        header["case_frame_sha256"], sha256(archives.evaluator["cases.json"]).hexdigest(),
        sha256(synthetic_tar(archives.grader)).hexdigest(),
    )


def require_native_qualification_commitment(observed: InputCommitment) -> None:
    """Refuse substitutions even when they reuse the generated cohort name."""
    require_match(type(observed) is InputCommitment and observed == native_qualification_commitment(),
                  "w5_native_qualification_commitment")
