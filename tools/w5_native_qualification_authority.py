"""Identify the exact built-in qualification fixture without reading study data.

W5REC-R7 (W5 recovery spec sections 8.3 and 9 item 11): exactly two generated qualification cohorts exist, the
native cohort and the below-floor cohort of ``w5_generated_floor_cohort``. Every G layer that requires "the" native
qualification commitment accepts either one and nothing else; ``qualification_archives`` selects the archives for
one of them by its commitment digest.
"""

from dataclasses import asdict
from hashlib import sha256

from retrieval_supplement_primitives import digest_json, strict_json
from retrieval_w5_matched_inputs import InputCommitment, require_match
from w5_generated_floor_cohort import floor_qualification_commitment, make_floor_qualification_archives
from w5_synthetic_matched_archives import make_native_qualification_archives, synthetic_tar


def native_qualification_commitment() -> InputCommitment:
    archives = make_native_qualification_archives()
    header = strict_json(archives.evaluator["cohort.json"], maximum_bytes=4096)
    return InputCommitment(
        header["cohort"], sha256(synthetic_tar(archives.evaluator)).hexdigest(),
        header["case_frame_sha256"], sha256(archives.evaluator["cases.json"]).hexdigest(),
        sha256(synthetic_tar(archives.grader)).hexdigest(),
    )


def generated_qualification_commitments() -> tuple[InputCommitment, InputCommitment]:
    """The native cohort, then the below-floor cohort; no other generated qualification cohort exists."""
    return native_qualification_commitment(), floor_qualification_commitment()


def require_native_qualification_commitment(observed: InputCommitment) -> None:
    """Refuse substitutions even when they reuse a generated cohort name; only the two generated cohorts pass."""
    require_match(type(observed) is InputCommitment and observed in generated_qualification_commitments(),
                  "w5_native_qualification_commitment")


def qualification_archives(cohort_sha256: object, *, code: str = "w5_native_qualification_commitment"):
    """``(commitment, make_archives, expected_floor)`` for one of the two generated cohort digests; else ``code``."""
    native, floor = generated_qualification_commitments()
    choices = {digest_json(asdict(native)): (native, make_native_qualification_archives, False),
               digest_json(asdict(floor)): (floor, make_floor_qualification_archives, True)}
    require_match(type(cohort_sha256) is str and cohort_sha256 in choices, code)
    return choices[str(cohort_sha256)]
