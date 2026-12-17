"""The generated below-floor qualification cohort (W5 recovery spec sections 8.3 and 9 item 11; phase W5REC-R7).

NATIVE10-A runs G on this cohort and expects ``inconclusive_floor`` with exactly ``F5_multi_entry_file``. It is the
native qualification cohort with one change: the public, gold-free ``oak/specimen_11.py`` is long enough that the
product chunker (80 lines per chunk under the held-out projection limits) projects it as exactly two lexical
entries. Every other member is built by the unchanged ``w5_synthetic_matched_archives`` helpers, so the two cohorts
differ only in that file, its source-frame row and the digests that cover them; ``_archives`` with the unchanged
source rebuilds the native cohort byte for byte (a unit test pins that). Each extra line is a short comment, so
neither chunk approaches the record-token or byte limits and no other F or T condition can arise from it.
"""

from hashlib import sha1, sha256

from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_design import plan_slots
from retrieval_w5_matched_inputs import InputCommitment
from w5_synthetic_matched_archives import (
    DENIED, NATIVE_QUALIFICATION_COHORT, PUBLIC, SyntheticArchives, _cases, _grade, _plans, _source, synthetic_tar,
)

FLOOR_QUALIFICATION_COHORT = "generated-native-qualification-floor"
FLOOR_FILE = ("oak", "specimen_11.py")
FLOOR_CONDITIONS = ("F5_multi_entry_file",)
FLOOR_LINES = 96


def floor_file_bytes() -> bytes:
    """The two-entry file: the native file's three lines, then short comment lines up to ``FLOOR_LINES``."""
    alias, path = FLOOR_FILE
    number = int(path.removeprefix("specimen_").removesuffix(".py"))
    head = f"def canopy_{number}():\n    # synthetic evidence\n    return '{alias} branch {number}'\n"
    return (head + "".join(f"# ring {line}\n" for line in range(4, FLOOR_LINES + 1))).encode()


def _floor_source() -> tuple[dict, dict[str, bytes]]:
    frame, members = _source()
    alias, path = FLOOR_FILE
    raw = floor_file_bytes()
    rows = [row for row in frame["files"] if (row["binding"], row["path"]) == FLOOR_FILE]
    if len(rows) != 1 or f"population/{alias}/{path}" not in members:
        raise ValueError("matched_input:w5_generated_floor_cohort_source")
    rows[0].update(bytes=len(raw), sha256=sha256(raw).hexdigest(), order_key=sha256(raw).hexdigest(),
                   blob=sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest())
    members[f"population/{alias}/{path}"] = raw
    return frame, members


def _archives(cohort: str, source) -> SyntheticArchives:
    """``_make_generated_archives`` of ``w5_synthetic_matched_archives`` with the population source as a parameter."""
    cases = _cases()
    rows, native, lexical = _plans(cases)
    frame, members = source()
    members.update({"cases.json": canonical_bytes(rows), "source-frame.json": canonical_bytes(frame),
                    "native-plans.json": canonical_bytes(native), "lexical-plans.json": canonical_bytes(lexical),
                    "schedule.json": canonical_bytes([{"ordinal": slot.ordinal, "arm": slot.arm.value}
                                                      for slot in plan_slots(cases)])})
    frame_sha = sha256(canonical_bytes(frame | {"original_frame_profile": "synthetic"})).hexdigest()
    cases_sha = sha256(members["cases.json"]).hexdigest()
    grade = _grade(cohort, frame_sha, cases_sha)
    members["cohort.json"] = canonical_bytes({
        "cohort": cohort, "phase": "CLOE-W5-HELDOUT-COHORT1", "generation": 1,
        "case_frame_sha256": frame_sha, "cases_sha256": cases_sha,
        "grading_commitment_sha256": sha256(synthetic_tar(grade)).hexdigest(),
        "runtime_authorized": False, "binding_policy": dict.fromkeys(PUBLIC, "public-dev") | dict.fromkeys(DENIED, "denied"),
    })
    return SyntheticArchives(members, grade)


def make_floor_qualification_archives() -> SyntheticArchives:
    """The generated below-floor cohort: the native cohort with ``FLOOR_FILE`` projected as two entries."""
    return _archives(FLOOR_QUALIFICATION_COHORT, _floor_source)


def archives_commitment(archives: SyntheticArchives) -> InputCommitment:
    """The input commitment of generated archives, as ``native_qualification_commitment`` derives it."""
    header = strict_json(archives.evaluator["cohort.json"], maximum_bytes=4096)
    return InputCommitment(
        header["cohort"], sha256(synthetic_tar(archives.evaluator)).hexdigest(),
        header["case_frame_sha256"], sha256(archives.evaluator["cases.json"]).hexdigest(),
        sha256(synthetic_tar(archives.grader)).hexdigest(),
    )


def floor_qualification_commitment() -> InputCommitment:
    return archives_commitment(make_floor_qualification_archives())


__all__ = ("FLOOR_CONDITIONS", "FLOOR_FILE", "FLOOR_LINES", "FLOOR_QUALIFICATION_COHORT", "NATIVE_QUALIFICATION_COHORT",
           "archives_commitment", "floor_file_bytes", "floor_qualification_commitment",
           "make_floor_qualification_archives")
