"""W2 grade role entry (W2-BUILD-11): what runs inside the one grade container, and its identity probe.

Ported, non-mechanically, from the grade half of ``draft-w2-owned-grade-and-assess.py`` (its ``grader.py identity``
and ``grader.py grade`` commands). The role is started with ``--network none`` under the in-tree supervisor; every
root is an absolute same-path bind mount, and only the grade root is writable.

- ``identity <grade_root>`` writes the grade root's ``(st_dev, st_ino)`` as this role sees it. A container engine may
  report a different identity for a bind mount than the host does, so the grade release records the role's view.
- ``grade <inputs_root> <attempts_root> <custody_root> <grade_root> <release_root> <release_sha256>`` reads the release
  by the maintainer's digest, the persisted rank inputs against the release's anchors, and the rank exit by the
  release's digest, then calls ``grade_matched_attempt`` once. The live candidate digests are the anchored
  declaration's closure without the binding and native plan members; the launcher proved them equal to the live
  checkout before the role started. The scorecard is not computed here: the launcher scores after cleanup.

Each mode writes exactly one frame line (``retrieval_evaluation_w2_grade_exit``) and exits 0, or writes one bounded
refusal and exits 3. Any ``Exception`` other than a bounded refusal is ``w2_grade_role:failed``.
"""

from collections.abc import Sequence
import os
from pathlib import Path
import sys
from typing import BinaryIO

from retrieval_body_study_files import read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_matched_grade import _FIELDS, RELEASE_SCHEMA, grade_matched_attempt
from retrieval_evaluation_mixed_admission import _decode_admission
from retrieval_evaluation_mixed_grade import read_grade_release
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER
from retrieval_evaluation_w2_grade_exit import ROLE_FAILED, role_identity_frame, role_refusal_frame, role_result_frame
from retrieval_evaluation_w2_rank_engine import RankAdmission
from retrieval_evaluation_w2_rank_inputs import read_rank_inputs
from retrieval_supplement_primitives import MAX_JSON_BYTES, digest_bytes, require, strict_json

IDENTITY = "identity"
GRADE = "grade"
GRADE_ARGUMENTS = ("inputs_root", "attempts_root", "custody_root", "grade_root", "release_root", "release_sha256")
RELEASE_MEMBER = "release.json"
RANK_EXIT_MEMBER = "rank-exit.json"
REFUSAL_EXIT = 3


def _root(value: str) -> Path:
    require(type(value) is str and os.path.isabs(value) and os.path.realpath(value) == value, "w2_grade_role:arguments")
    return Path(value)


def grade_destinations(admission: RankAdmission) -> dict[tuple[str, int], str]:
    """The ``(arm, generation)`` destinations of the admitted schedule; one digest per route (``w2_grade:destinations``)."""
    _, schedule = _decode_admission(admission.declaration, admission.schedule, admission.authority)
    routes: dict[tuple[str, int], str] = {}
    for entry, destination in zip(schedule.entries, admission.destinations, strict=True):
        require(routes.setdefault((entry.arm, entry.generation), destination) == destination,
                "w2_grade:destinations")
    require(len(routes) == 12 and len(set(routes.values())) == 12, "w2_grade:destinations")
    return routes


def admitted_candidates(admission: RankAdmission) -> dict[str, str]:
    """The declaration's candidate closure without the binding and native launch plan members."""
    declared = dict(strict_json(admission.declaration)["candidate_closure_digests"])
    declared.pop(SOURCE_MEMBER, None)
    declared.pop(NATIVE_LAUNCH_PLAN_MEMBER, None)
    return declared


def run_grade(argv: Sequence[str]) -> bytes:
    """Grade once from the release root; returns the result frame without its newline."""
    require(len(argv) == len(GRADE_ARGUMENTS) and all(type(value) is str for value in argv), "w2_grade_role:arguments")
    inputs, attempts, custody, grade, releases = (_root(value) for value in argv[:5])
    release_sha256 = argv[5]
    release_raw = read_member(releases, RELEASE_MEMBER, max_bytes=MAX_JSON_BYTES, expected_sha256=release_sha256)
    release = read_grade_release(release_raw, release_sha256, RELEASE_SCHEMA, _FIELDS)
    admission = read_rank_inputs(inputs, admission_sha256=release["admission_sha256"],
                                 schedule_sha256=release["schedule_sha256"],
                                 destinations_sha256=release["destinations_sha256"])
    require(admission.attempt_id == release["attempt_id"], "w2_grade_role:admission")
    rank_exit_raw = read_member(releases, RANK_EXIT_MEMBER, max_bytes=MAX_JSON_BYTES,
                                expected_sha256=release["rank_exit_sha256"])
    binding_raw = admission.source_files[SOURCE_MEMBER]
    terminal = grade_matched_attempt(
        attempts / admission.attempt_id, custody, grade, release_raw, admission.declaration, admission.schedule,
        admission.authority, binding_raw=binding_raw, expected_binding_sha256=release["matched_binding_sha256"],
        expected_release_sha256=release_sha256, rank_exit_raw=rank_exit_raw,
        destination_digests=grade_destinations(admission), live_candidate_digests=admitted_candidates(admission),
    )
    raw = read_member(terminal.parent, terminal.name, max_bytes=4 * 1024 * 1024)
    return role_result_frame(attempt_id=admission.attempt_id, release_sha256=digest_bytes(release_raw),
                             grade_terminal_sha256=digest_bytes(raw))


def run_role(argv: Sequence[str]) -> bytes:
    """Dispatch one mode; returns its frame without the newline."""
    require(bool(argv) and type(argv[0]) is str, "w2_grade_role:arguments")
    mode, rest = argv[0], argv[1:]
    if mode == IDENTITY:
        require(len(rest) == 1, "w2_grade_role:arguments")
        return role_identity_frame(root_identity(_root(rest[0])))
    require(mode == GRADE, "w2_grade_role:arguments")
    return run_grade(rest)


def main(argv: Sequence[str], *, stdout: BinaryIO | None = None) -> int:
    """Write one frame line; 0 for a result, ``REFUSAL_EXIT`` for any refusal or other ``Exception``."""
    stream = sys.stdout.buffer if stdout is None else stdout
    code = REFUSAL_EXIT
    try:
        frame, code = run_role(argv), 0
    except (OSError, RuntimeError, ValueError) as error:
        frame = role_refusal_frame(str(error))
    except Exception:
        frame = role_refusal_frame(ROLE_FAILED)
    stream.write(frame + b"\n")
    stream.flush()
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
