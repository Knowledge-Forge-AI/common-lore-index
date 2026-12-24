"""W2 teardown and matched grade release (W2-BUILD-11, run-order step 8).

Ported, non-mechanically, from ``draft-w2-owned-rank-teardown.py`` and ``draft-rc010-w2-owned-grade-release-direct.py``.
The drafts read the legacy ``authority.json`` and wrote ``cloe-mixed-rank-exit-v1`` and the legacy mixed release; this
port reads the W2 rank exit (``read_rank_exit`` with the maintainer's digest) and the persisted rank inputs, and writes
``cloe-w2-matched-grade-release-v1`` with ``matched_binding_sha256``.

``teardown`` (step 8a) requires the rank exit by digest, the live checkout equal to the exit's, an empty study-label
census, exactly three named custody roots each absent under an existing resolved parent, and exactly eight named
setup and control databases none of which is in the custodian's live database census. It returns ``cloe-w2-matched-teardown-v1`` bytes naming counts only.

``grade_release`` (step 8b) requires, in order: the rank exit, the teardown receipt naming it, the binding equal to the
external pin and the exit's, the live checkout equal to the exit's, the persisted rank inputs read against the exit's
anchors with the admitted closure equal to the live closure, the launcher-independent read-back of the completed
attempt, the setup-cost and stale-control receipts by the maintainer's digests and scoped to the exit and the live
closure, and an empty mode-0700 grade root and an empty release root. It then probes the grade root's identity in a
grade role (``identity`` mode, ``--network none``) and publishes, each exclusively, ``rank-exit.json``,
``teardown.json``, ``setup-cost.json``, ``stale-controls.json`` and last ``release.json`` into the release root.
Refusals are bounded ``w2_teardown:<code>`` or ``w2_grade_release:<code>`` values, or the codes of the readers it calls.
"""

from collections.abc import Callable, Iterable, Mapping
import os
from pathlib import Path
import stat
from typing import Any

from retrieval_body_study_files import publish_member, read_member
from retrieval_evaluation_matched_binding import SOURCE_MEMBER, matched_document_pins
from retrieval_evaluation_matched_grade import _FIELDS, RELEASE_SCHEMA
from retrieval_evaluation_mixed_admission import read_completed_mixed_attempt
from retrieval_evaluation_mixed_grade import read_grade_release
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER
from retrieval_evaluation_w2_grade_exit import (
    TEARDOWN_DATABASES, TEARDOWN_ROOTS, read_identity_frame, read_teardown, teardown_receipt,
)
from retrieval_evaluation_w2_grade_role import GRADE, IDENTITY, RANK_EXIT_MEMBER, RELEASE_MEMBER
from retrieval_evaluation_w2_rank_adapters import StudyEngine
from retrieval_evaluation_w2_rank_engine import RankAdmission
from retrieval_evaluation_w2_rank_exit import read_rank_exit
from retrieval_evaluation_w2_rank_inputs import read_rank_inputs
from retrieval_evaluation_w2_rank_launch import PYTHON_FLAGS, REPO, Checkout, RoleSpec
from retrieval_evaluation_w2_rank_supervisor import RoleRecipe, supervise_rank_role
from retrieval_evaluation_w2_seal_inputs import closure_sha256
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, digest_bytes, digest_value, fail, require, strict_json,
)

TEARDOWN_MEMBER = "teardown.json"
SETUP_COST_MEMBER = "setup-cost.json"
STALE_CONTROLS_MEMBER = "stale-controls.json"
SCOPE = ("binding_sha256", "admission_sha256", "destinations_sha256", "candidate_closure_digests")
_CONTROLS = (("cloe-w2-matched-setup-cost-v1", ("measurements", "role_epochs")),
             ("cloe-w2-matched-stale-controls-v1", ("routes",)))
ROLE_ENTRY = REPO / "tools" / "retrieval_evaluation_w2_grade_role.py"


def shipped_grade_role(*, repo: Path = REPO) -> RoleSpec:
    """The shipped grade role: ``--network none``, the checkout read-only at its own path, ``tools`` first."""
    return RoleSpec("none", repo / "tools" / ROLE_ENTRY.name, (repo / "tools", repo / "src/main/python"),
                    ((repo, False),))


def _plain(path: object) -> bool:
    return (isinstance(path, Path) and path.is_absolute() and os.path.realpath(path) == str(path)
            and str(path).isascii() and not any(char in str(path) for char in ",:\n\0"))


def disjoint(paths: list[Path]) -> bool:
    return all(left != right and not left.is_relative_to(right) and not right.is_relative_to(left)
               for index, left in enumerate(paths) for right in paths[index + 1:])


def check_role(role: RoleSpec, roots: tuple[Path, ...], code: str) -> None:
    """Every root and role mount plain, existing and pairwise disjoint; the entry read-only; network ``none``."""
    mounts = [path for path, _ in role.mounts]
    require(all(_plain(path) and path.is_dir() for path in (*roots, *mounts)) and disjoint([*roots, *mounts]),
            f"{code}:roots")
    readonly = [path for path, writable in role.mounts if not writable]
    require(_plain(role.entry) and role.entry.is_file() and all(_plain(path) for path in role.python_path)
            and all(any(path.is_relative_to(root) for root in readonly) for path in (role.entry, *role.python_path))
            and all(type(arg) is str and arg.isascii() and "\0" not in arg for arg in role.extra_args),
            f"{code}:role_entry")
    require(role.network == "none", f"{code}:network")


def grade_recipe(role: RoleSpec, *, sdk_image: str, arguments: tuple[str, ...],
                 mounts: tuple[tuple[Path, bool], ...], user: str | None = None) -> RoleRecipe:
    """A grade role recipe: same-path ``mounts`` then the role's own, and ``python3 -B -s -P <entry> <arguments>``."""
    command = (*PYTHON_FLAGS, str(role.entry), *arguments, *role.extra_args)
    binds = tuple((str(path), writable) for path, writable in (*mounts, *role.mounts))
    return RoleRecipe(sdk_image, role.network, user or f"{os.geteuid()}:{os.getegid()}", binds,
                      tuple(str(path) for path in role.python_path), command)


def grade_mode_recipe(role: RoleSpec, *, sdk_image: str, roots: Mapping[str, Path], release_sha256: str,
                      user: str | None = None) -> RoleRecipe:
    """The ``grade`` recipe: inputs, attempts, custody and release read-only, the grade root writable."""
    order = ("inputs", "attempts", "custody", "grade", "release")
    return grade_recipe(role, sdk_image=sdk_image, user=user,
                        arguments=(GRADE, *(str(roots[name]) for name in order), release_sha256),
                        mounts=tuple((roots[name], name == "grade") for name in order))


def engine_for(run_docker: Callable[..., bytes], sdk_image: str) -> StudyEngine:
    """The grade role has no database, so the engine's database image is the SDK image and only ``none`` is used."""
    engine = StudyEngine(run_docker, sdk=sdk_image, postgres=sdk_image)
    engine.verify_native_inputs()
    return engine


def probe_grade_root(*, run_docker: Callable[..., bytes], sdk_image: str, role: RoleSpec, grade_root: Path,
                     timeout_seconds: float = 120.0) -> list[int]:
    """The grade root's ``(st_dev, st_ino)`` as a grade role sees it, mounted as the grade will mount it."""
    recipe = grade_recipe(role, sdk_image=sdk_image, arguments=(IDENTITY, str(grade_root)), mounts=((grade_root, True),))
    outcome = supervise_rank_role(engine_for(run_docker, sdk_image), recipe, timeout_seconds=timeout_seconds,
                                  read_frame=read_identity_frame)
    return list(outcome.frame["grade_root_identity"])


def _same_checkout(checkout: Checkout, record: Mapping[str, Any], code: str) -> None:
    require((checkout.commit, checkout.tree) == (record["commit"], record["tree"])
            and closure_sha256(checkout.closure_digests) == record["closure_sha256"], code)


def teardown(*, rank_exit_raw: bytes, expected_rank_exit_sha256: str, run_docker: Callable[..., bytes],
             removed_roots: tuple[Path, ...], databases: tuple[str, ...],
             database_census: Callable[[], Iterable[str]], checkout: Checkout) -> bytes:
    """Step 8a: the study label census is empty, the custody roots are gone and the databases are dropped."""
    exit_record = read_rank_exit(rank_exit_raw, expected_rank_exit_sha256)
    _same_checkout(checkout, exit_record, "w2_teardown:checkout")
    sdk = exit_record["role"]["sdk_image"]
    require(not StudyEngine(run_docker, sdk=sdk, postgres=sdk).list_study_containers(), "w2_teardown:census")
    require(len(removed_roots) == TEARDOWN_ROOTS and len(set(removed_roots)) == len(removed_roots)
            and all(isinstance(root, Path) and root.is_absolute() and _plain(root.parent) and root.parent.is_dir()
                    and not os.path.lexists(root) for root in removed_roots), "w2_teardown:residue")
    require(len(databases) == TEARDOWN_DATABASES and len(set(databases)) == len(databases)
            and all(type(name) is str and name.isascii() and bool(name) for name in databases), "w2_teardown:databases")
    try:
        live = {str(name) for name in database_census()}
    except (OSError, RuntimeError, ValueError):
        fail("w2_teardown:databases")
    require(not live.intersection(databases), "w2_teardown:databases")
    return teardown_receipt(
        rank_exit_sha256=digest_bytes(rank_exit_raw), binding_sha256=exit_record["binding_sha256"],
        attempt_id=exit_record["attempt_id"], commit=exit_record["commit"], tree=exit_record["tree"],
        closure_sha256=exit_record["closure_sha256"], label_census_after=0, removed_roots=len(removed_roots),
        absent_databases=len(databases),
    )


def read_controls(*, setup_cost_raw: bytes, expected_setup_cost_sha256: str, stale_controls_raw: bytes,
                  expected_stale_controls_sha256: str, rank_exit: Mapping[str, Any], closure: Mapping[str, str],
                  code: str) -> None:
    """Both control receipts by digest, in canonical ASCII, scoped to the rank exit and the live candidate closure."""
    scope = {"binding_sha256": rank_exit["binding_sha256"], "admission_sha256": rank_exit["admission_sha256"],
             "destinations_sha256": rank_exit["destinations_sha256"], "candidate_closure_digests": dict(closure)}
    pairs = ((setup_cost_raw, expected_setup_cost_sha256), (stale_controls_raw, expected_stale_controls_sha256))
    for (raw, expected), (schema, extra) in zip(pairs, _CONTROLS, strict=True):
        pin = digest_value(expected, "w2_control_expected")
        ok = type(raw) is bytes and len(raw) <= MAX_JSON_BYTES and digest_bytes(raw) == pin
        try:
            record = strict_json(raw) if ok else None
        except ValueError:
            record = None
        require(isinstance(record, dict) and set(record) == {"schema", *SCOPE, *extra} and record["schema"] == schema
                and raw == canonical_bytes(record, ascii_only=True)
                and all(record[key] == value for key, value in scope.items()), f"{code}:controls")


def read_back(admission: RankAdmission, attempts_root: Path, rank_exit: Mapping[str, Any], code: str) -> None:
    """The completed attempt, read back against the exit's terminal, journal and stdout digests and counts."""
    attempt = admission.attempt_id
    try:
        listing = sorted(os.listdir(attempts_root))
        terminal = read_member(attempts_root / attempt, "terminal.json", max_bytes=MAX_JSON_BYTES)
        stream = read_completed_mixed_attempt(
            attempts_root / attempt, admission.declaration, admission.schedule, admission.authority,
            expected_terminal_sha256=digest_bytes(terminal), expected_destinations=admission.destinations,
        )
    except (OSError, RuntimeError, ValueError):
        fail(f"{code}:readback")
    native = stream.native_stdout
    require(listing == [attempt] and digest_bytes(terminal) == rank_exit["rank_terminal_sha256"]
            and native is not None and stream.observation_count == rank_exit["observation_count"]
            and native.delivered_frames == rank_exit["delivered_frames"]
            and stream.journal_sha256 == rank_exit["rank_journal_sha256"]
            and native.sha256 == rank_exit["native_stdout_sha256"], f"{code}:readback")


def admitted(inputs_root: Path, anchors: Mapping[str, Any], binding_sha256: str, checkout: Checkout,
             code: str) -> RankAdmission:
    """The persisted admission against the anchors, carrying the binding and the live candidate closure."""
    admission = read_rank_inputs(inputs_root, admission_sha256=anchors["admission_sha256"],
                                 schedule_sha256=anchors["schedule_sha256"],
                                 destinations_sha256=anchors["destinations_sha256"])
    closure = dict(strict_json(admission.declaration)["candidate_closure_digests"])
    binding = admission.source_files.get(SOURCE_MEMBER)
    require(admission.attempt_id == anchors["attempt_id"] and type(binding) is bytes
            and digest_bytes(binding) == binding_sha256 == closure.pop(SOURCE_MEMBER, None)
            and closure.pop(NATIVE_LAUNCH_PLAN_MEMBER, None) is not None and closure == dict(checkout.closure_digests),
            f"{code}:admission")
    return admission


def _empty_private(root: Path, *, private: bool) -> bool:
    try:
        mode = os.stat(root).st_mode
        return stat.S_ISDIR(mode) and not os.listdir(root) and (not private or stat.S_IMODE(mode) == 0o700)
    except OSError:
        return False


def grade_release(
    *, rank_exit_raw: bytes, expected_rank_exit_sha256: str, teardown_raw: bytes, expected_teardown_sha256: str,
    binding_raw: bytes, expected_binding_sha256: str, setup_cost_raw: bytes, expected_setup_cost_sha256: str,
    stale_controls_raw: bytes, expected_stale_controls_sha256: str, inputs_root: Path, attempts_root: Path,
    release_root: Path, grade_root: Path, role: RoleSpec, run_docker: Callable[..., bytes], checkout: Checkout,
    timeout_seconds: float = 120.0,
) -> bytes:
    """Step 8b: verify the rank, teardown and controls, probe the grade root, and publish the release set."""
    exit_record = read_rank_exit(rank_exit_raw, expected_rank_exit_sha256)
    exit_sha256 = digest_bytes(rank_exit_raw)
    torn = read_teardown(teardown_raw, expected_teardown_sha256)
    require(torn["rank_exit_sha256"] == exit_sha256
            and all(torn[key] == exit_record[key] for key in ("binding_sha256", "attempt_id", "commit", "tree",
                                                              "closure_sha256")), "w2_grade_release:teardown")
    binding_pin = digest_value(expected_binding_sha256, "w2_grade_release_binding")
    require(type(binding_raw) is bytes and digest_bytes(binding_raw) == binding_pin == exit_record["binding_sha256"],
            "w2_grade_release:binding")
    _same_checkout(checkout, exit_record, "w2_grade_release:checkout")
    check_role(role, (inputs_root, attempts_root, release_root, grade_root), "w2_grade_release")
    admission = admitted(inputs_root, exit_record, binding_pin, checkout, "w2_grade_release")
    read_back(admission, attempts_root, exit_record, "w2_grade_release")
    read_controls(setup_cost_raw=setup_cost_raw, expected_setup_cost_sha256=expected_setup_cost_sha256,
                  stale_controls_raw=stale_controls_raw, expected_stale_controls_sha256=expected_stale_controls_sha256,
                  rank_exit=exit_record, closure=checkout.closure_digests, code="w2_grade_release")
    require(_empty_private(grade_root, private=True), "w2_grade_release:grade_root")
    require(_empty_private(release_root, private=False), "w2_grade_release:release_root")
    identity = probe_grade_root(run_docker=run_docker, sdk_image=exit_record["role"]["sdk_image"], role=role,
                                grade_root=grade_root, timeout_seconds=timeout_seconds)
    require(_empty_private(grade_root, private=True), "w2_grade_release:grade_root")
    record = {key: exit_record[key] for key in ("attempt_id", "admission_sha256", "schedule_sha256",
                                                "rank_terminal_sha256", "rank_journal_sha256",
                                                "native_stdout_sha256", "destinations_sha256")}
    raw = canonical_bytes(record | {
        "schema": RELEASE_SCHEMA, "gold_sha256": matched_document_pins(binding_raw, binding_pin)["catalog"],
        "grade_root_identity": identity, "rank_exit_sha256": exit_sha256, "matched_binding_sha256": binding_pin,
    })
    read_grade_release(raw, digest_bytes(raw), RELEASE_SCHEMA, _FIELDS)
    try:
        for name, payload in ((RANK_EXIT_MEMBER, rank_exit_raw), (TEARDOWN_MEMBER, teardown_raw),
                              (SETUP_COST_MEMBER, setup_cost_raw), (STALE_CONTROLS_MEMBER, stale_controls_raw),
                              (RELEASE_MEMBER, raw)):
            publish_member(release_root, name, payload)
    except (OSError, ValueError):
        fail("w2_grade_release:release_publish")
    return raw
