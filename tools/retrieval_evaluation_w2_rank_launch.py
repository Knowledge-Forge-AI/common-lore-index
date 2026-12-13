"""W2 matched rank launch (W2-BUILD-10): one-use grant, one supervised rank role, launcher read-back, rank exit.

``launch_rank`` is run-order step 7. In this order it:

1. reads the grant against the maintainer's separate digest (``read_rank_grant``);
2. checks every root: absolute, resolved, existing, free of ``,`` and ``:``, pairwise disjoint and not nested (and
   the role entry and Python path likewise ASCII and free of ``,`` and ``:``), the
   ledger and attempts roots equal to the grant's identities, the attempts root empty, and neither the exit nor the
   ledger member present;
3. reads the persisted admission against the grant's anchors (``read_rank_inputs``), and requires the binding source
   member, the grant's binding digest and the declaration's ``SOURCE_MEMBER`` digest to agree;
4. requires the live checkout to equal the grant's commit, tree and closure digest, and the declaration's candidate
   closure digests (without the binding and the native plan) to equal the live closure;
5. builds the role recipe and requires its digest to equal the grant's ``role_recipe_sha256``;
6. checks the native platform, both image IDs and an empty label census (``StudyEngine.verify_native_inputs``);
7. consumes the grant by publishing it exclusively as ``<grant hex>.json`` into the ledger root;
8. runs exactly one role under the supervisor, which removes it in every case and requires an empty label census;
9. reads the attempt back itself, after cleanup and with its own in-memory admission: the attempts root has its
   identity and holds exactly the attempt, ``terminal.json`` digests to the role-reported terminal digest, and
   ``read_completed_mixed_attempt`` reproduces the reported journal, stdout and counts;
10. publishes the rank exit exclusively as ``<attempt_id>.json`` into the exit root and returns its bytes.

Every refusal before step 7 leaves the grant unused. A refusal after it uses up the grant but not the attempt unless
the role reserved it; the maintainer may then issue a new grant (new ``grant_serial``) for the same empty attempts
root. No exit is written on any refusal. Refusals are bounded ``w2_rank_launch:<code>``, ``w2_rank_grant:<code>``,
``w2_rank_supervisor:<code>`` or the role's own bounded code.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import os
from pathlib import Path

from retrieval_body_study_files import MAX_MEMBER_BYTES, publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_mixed_admission import read_completed_mixed_attempt
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER
from retrieval_evaluation_w2_rank_adapters import StudyEngine
from retrieval_evaluation_w2_rank_engine import RankAdmission
from retrieval_evaluation_w2_rank_exit import rank_exit, read_rank_grant
from retrieval_evaluation_w2_rank_inputs import read_rank_inputs
from retrieval_evaluation_w2_rank_role import ARGUMENTS
from retrieval_evaluation_w2_rank_supervisor import RoleRecipe, supervise_rank_role
from retrieval_evaluation_w2_seal_inputs import checkout_identity, closure_digests, closure_sha256
from retrieval_supplement_primitives import MAX_JSON_BYTES, digest_bytes, fail, require, strict_json

REPO = Path(__file__).resolve().parents[1]
ROLE_ENTRY = REPO / "tools" / "retrieval_evaluation_w2_rank_role.py"
PYTHON_FLAGS = ("-B", "-s", "-P")
_NETWORK_ID = 64


@dataclass(frozen=True, slots=True)
class Checkout:
    commit: str
    tree: str
    closure_digests: Mapping[str, str]


def live_checkout(repo: Path = REPO) -> Checkout:
    """The clean checkout's commit, tree and live ``matched_closure`` digests (``w2_seal:checkout_dirty`` if dirty)."""
    commit, tree = checkout_identity(repo)
    return Checkout(commit, tree, closure_digests(repo))


@dataclass(frozen=True, slots=True)
class RoleSpec:
    """The role-specific part of the recipe. ``mounts`` are extra same-path binds ``(path, writable)``."""

    network: str
    entry: Path
    python_path: tuple[Path, ...]
    mounts: tuple[tuple[Path, bool], ...]
    extra_args: tuple[str, ...] = ()


def shipped_role(network: str, *, mounts: tuple[tuple[Path, bool], ...], repo: Path = REPO) -> RoleSpec:
    """The shipped role entry with the checkout mounted read-only at its own path, ``tools`` first on the path."""
    return RoleSpec(network, repo / "tools" / ROLE_ENTRY.name, (repo / "tools", repo / "src/main/python"),
                    ((repo, False), *mounts))


def role_recipe(
    role: RoleSpec, *, sdk_image: str, inputs_root: Path, request_root: Path, attempts_root: Path,
    anchors: tuple[str, str, str], user: str | None = None,
) -> RoleRecipe:
    """The exact recipe whose digest the grant binds; computable by the custodian before the grant is issued."""
    arguments = (str(inputs_root), str(request_root), str(attempts_root), *anchors)
    require(len(arguments) == len(ARGUMENTS), "w2_rank_launch:role_arguments")
    command = (*PYTHON_FLAGS, str(role.entry), *arguments, *role.extra_args)
    mounts = ((str(inputs_root), False), (str(request_root), False), (str(attempts_root), True),
              *((str(path), writable) for path, writable in role.mounts))
    return RoleRecipe(sdk_image, role.network, user or f"{os.geteuid()}:{os.getegid()}", mounts,
                      tuple(str(path) for path in role.python_path), command)


def _plain_text(value: str) -> bool:
    """ASCII and free of the mount (``,``), ``PYTHONPATH`` and bind (``:``) separators and of newlines."""
    return value.isascii() and not any(char in value for char in ",:\n\0")


def _plain_directory(path: object) -> bool:
    return (isinstance(path, Path) and path.is_absolute() and os.path.realpath(path) == str(path) and path.is_dir()
            and _plain_text(str(path)))


def _disjoint(paths: list[Path]) -> bool:
    return all(left != right and not left.is_relative_to(right) and not right.is_relative_to(left)
               for index, left in enumerate(paths) for right in paths[index + 1:])


def _check_roots(role: RoleSpec, roots: tuple[Path, ...]) -> None:
    mounts = [path for path, _ in role.mounts]
    require(all(_plain_directory(path) for path in (*roots, *mounts)) and _disjoint([*roots, *mounts]),
            "w2_rank_launch:roots")
    readonly = [path for path, writable in role.mounts if not writable]
    require(isinstance(role.entry, Path) and role.entry.is_absolute() and role.entry.is_file()
            and os.path.realpath(role.entry) == str(role.entry)
            and all(isinstance(path, Path) and path.is_absolute() for path in role.python_path)
            and all(_plain_text(str(path)) for path in (role.entry, *role.python_path))
            and all(any(path.is_relative_to(root) for root in readonly) for path in (role.entry, *role.python_path))
            and all(type(arg) is str and arg.isascii() and "\0" not in arg for arg in role.extra_args),
            "w2_rank_launch:role_entry")
    network = role.network
    require(network == "none" or (network.startswith("container:") and len(network) == 10 + _NETWORK_ID),
            "w2_rank_launch:network")


def _identity(root: Path) -> list[int]:
    try:
        return list(root_identity(root))
    except (OSError, RuntimeError, ValueError):
        fail("w2_rank_launch:roots")


def _admitted_sources(admission: RankAdmission, grant: Mapping[str, object], checkout: Checkout) -> None:
    closure = dict(strict_json(admission.declaration)["candidate_closure_digests"])
    binding = admission.source_files.get(SOURCE_MEMBER)
    require(type(binding) is bytes and digest_bytes(binding) == grant["binding_sha256"] == closure.pop(SOURCE_MEMBER, None),
            "w2_rank_grant:binding")
    require((checkout.commit, checkout.tree) == (grant["commit"], grant["tree"])
            and closure_sha256(checkout.closure_digests) == grant["closure_sha256"], "w2_rank_grant:checkout")
    require(closure.pop(NATIVE_LAUNCH_PLAN_MEMBER, None) is not None and closure == dict(checkout.closure_digests),
            "w2_rank_launch:admitted_sources")


def _read_back(admission: RankAdmission, attempts_root: Path, grant: Mapping[str, object],
               frame: Mapping[str, object]) -> None:
    """The launcher's own read of the attempt, after the role was removed and the label census was empty."""
    attempt = admission.attempt_id
    try:
        listing = sorted(os.listdir(attempts_root))
    except OSError:
        fail("w2_rank_launch:attempts_root")
    require(_identity(attempts_root) == grant["attempts_root_identity"] and listing == [attempt],
            "w2_rank_launch:attempts_root")
    require(frame["attempt_id"] == attempt and frame["admission_sha256"] == admission.admission_sha256,
            "w2_rank_launch:role_report")
    directory = attempts_root / attempt
    try:
        terminal = read_member(directory, "terminal.json", max_bytes=MAX_JSON_BYTES)
    except (OSError, ValueError):
        fail("w2_rank_launch:readback")
    require(digest_bytes(terminal) == frame["terminal_sha256"], "w2_rank_launch:terminal_report")
    try:
        stream = read_completed_mixed_attempt(
            directory, admission.declaration, admission.schedule, admission.authority,
            expected_terminal_sha256=digest_bytes(terminal), expected_destinations=admission.destinations,
        )
    except (OSError, RuntimeError, ValueError):
        fail("w2_rank_launch:readback")
    native = stream.native_stdout
    require(native is not None and stream.observation_count == frame["observation_count"]
            and native.delivered_frames == frame["delivered_frames"]
            and stream.journal_sha256 == frame["journal_sha256"] and native.sha256 == frame["native_stdout_sha256"],
            "w2_rank_launch:readback")


def launch_rank(
    *,
    grant_raw: bytes,
    expected_grant_sha256: str,
    inputs_root: Path,
    request_root: Path,
    attempts_root: Path,
    ledger_root: Path,
    exit_root: Path,
    role: RoleSpec,
    run_docker: Callable[..., bytes],
    checkout: Checkout,
    timeout_seconds: float = 900.0,
) -> bytes:
    """Step 7: consume the grant, rank once in one supervised role, read back, and publish the rank exit."""
    grant = read_rank_grant(grant_raw, expected_grant_sha256)
    grant_sha256 = digest_bytes(grant_raw)
    _check_roots(role, (inputs_root, request_root, attempts_root, ledger_root, exit_root))
    require(_identity(ledger_root) == grant["ledger_root_identity"]
            and _identity(attempts_root) == grant["attempts_root_identity"], "w2_rank_grant:roots")
    exit_name, ledger_name = f"{grant['attempt_id']}.json", grant_sha256.removeprefix("sha256:") + ".json"
    require(not os.path.lexists(ledger_root / ledger_name), "w2_rank_grant:replayed")
    require(not os.listdir(attempts_root), "w2_rank_launch:attempts_root")
    require(not os.path.lexists(exit_root / exit_name), "w2_rank_launch:exit_exists")
    admission = read_rank_inputs(inputs_root, admission_sha256=grant["admission_sha256"],
                                 schedule_sha256=grant["schedule_sha256"],
                                 destinations_sha256=grant["destinations_sha256"])
    require(admission.attempt_id == grant["attempt_id"], "w2_rank_grant:admission")
    _admitted_sources(admission, grant, checkout)
    anchors = (grant["admission_sha256"], grant["schedule_sha256"], grant["destinations_sha256"])
    recipe = role_recipe(role, sdk_image=grant["sdk_image"], inputs_root=inputs_root, request_root=request_root,
                         attempts_root=attempts_root, anchors=anchors)
    require(recipe.sha256 == grant["role_recipe_sha256"], "w2_rank_grant:role_recipe")
    try:
        entry_sha256 = digest_bytes(read_member(role.entry.parent, role.entry.name, max_bytes=MAX_MEMBER_BYTES))
    except (OSError, ValueError):
        fail("w2_rank_launch:role_entry")
    engine = StudyEngine(run_docker, sdk=grant["sdk_image"], postgres=grant["postgres_image"])
    engine.verify_native_inputs()
    try:
        publish_member(ledger_root, ledger_name, grant_raw)
    except (OSError, ValueError):
        fail("w2_rank_grant:replayed")
    outcome = supervise_rank_role(engine, recipe, timeout_seconds=timeout_seconds)
    _read_back(admission, attempts_root, grant, outcome.frame)
    raw = rank_exit(grant, grant_sha256=grant_sha256, frame=outcome.frame, role={
        "sdk_image": grant["sdk_image"], "recipe_sha256": recipe.sha256, "entry_sha256": entry_sha256,
        "container_id": outcome.container_id, "exit_code": outcome.exit_code, "oom_killed": outcome.oom_killed,
        "stderr_sha256": outcome.stderr_sha256,
    })
    try:
        publish_member(exit_root, exit_name, raw)
    except (OSError, ValueError):
        fail("w2_rank_launch:exit_publish")
    return raw
