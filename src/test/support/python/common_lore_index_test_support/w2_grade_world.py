"""Generated W2-BUILD-11 grade world: grade roots, custody documents, control receipts and a grade role double.

``grade_world`` takes a generated rank world and the rank exit its launch wrote, creates the grade-side roots
(mode 0700), publishes the generated binding documents into the custody root, and builds a setup-cost and a
stale-control receipt scoped to that exit and the generated checkout. ``grade_docker`` is a ``GeneratedDocker`` whose
``start`` runs the shipped grade role ``main`` in process on the recipe's own arguments. ``in_process_rank`` produces
the rank exit with the shipped rank role in process, as the W2-BUILD-10 unit tests do.
"""

from dataclasses import dataclass
import io
from itertools import product
from pathlib import Path
from typing import Any

from common_lore_index_test_support.w2_rank_world import GeneratedDocker, RankWorld, grant_for
from retrieval_body_study_files import publish_member
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_grade_release as release
from retrieval_evaluation_w2_grade_role import main as grade_main
from retrieval_evaluation_w2_rank_exit import read_rank_exit
import retrieval_evaluation_w2_rank_launch as launch
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

REPO = Path(launch.__file__).resolve().parents[1]
GRADE_ROOTS = ("custody", "release", "grade", "grade_exits")
DATABASES = ("generated_graph_gen1", "generated_lexical_gen1", "generated_graph_gen2", "generated_lexical_gen2",
             "generated_control_graph_gen1", "generated_control_lexical_gen1", "generated_control_graph_gen2",
             "generated_control_lexical_gen2")
ROLE_ARMS = tuple(arm for arm in W3_DEFAULT_ARMS if arm.startswith(("captured_projection", "postgres_native_fts")))


@dataclass
class GradeWorld:
    rank: RankWorld
    roots: dict[str, Path]
    rank_exit: bytes
    setup_cost: bytes
    stale_controls: bytes

    @property
    def removed_roots(self) -> tuple[Path, ...]:
        base = self.roots["base"]
        return (base / "setup-work", base / "control-root", base / "request-root")


def rank_role(world: RankWorld) -> launch.RoleSpec:
    return launch.shipped_role("none", mounts=((world.roots["work"], False), (world.roots["receipts"], True)),
                               repo=REPO)


def in_process_rank(world: RankWorld) -> bytes:
    """The rank exit of one in-process rank of the generated world."""
    roots = world.roots
    grant = grant_for(world, rank_role(world))
    return launch.launch_rank(
        grant_raw=grant, expected_grant_sha256=digest_bytes(grant), inputs_root=roots["inputs"],
        request_root=roots["requests"], attempts_root=roots["attempts"], ledger_root=roots["ledger"],
        exit_root=roots["exits"], role=rank_role(world), run_docker=GeneratedDocker(world.config),
        checkout=world.checkout)


def control_receipts(world: RankWorld, rank_exit: bytes, **scope_overrides: Any) -> tuple[bytes, bytes]:
    """Generated setup-cost and stale-control receipts in exactly acceptance's shape, scoped to ``rank_exit``."""
    exit_record = read_rank_exit(rank_exit, digest_bytes(rank_exit))
    scope = {"binding_sha256": exit_record["binding_sha256"], "admission_sha256": exit_record["admission_sha256"],
             "destinations_sha256": exit_record["destinations_sha256"],
             "candidate_closure_digests": dict(world.checkout.closure_digests)} | scope_overrides
    epochs = {f"{arm}/{gen}": digest_bytes(f"generated role {arm}/{gen}".encode())
              for arm, gen in product(ROLE_ARMS, (1, 2))}
    setup = canonical_bytes({
        "schema": "cloe-w2-matched-setup-cost-v1", **scope, "role_epochs": epochs,
        "measurements": {f"{view}_gen{gen}": 100 for view, gen in product(
            ("sqlite_projection", "postgres_projection", "postgres_lexical"), (1, 2))},
    }, ascii_only=True)
    stale = canonical_bytes({
        "schema": "cloe-w2-matched-stale-controls-v1", **scope,
        "routes": [{"arm": arm, "generation": gen, "outcome": "refused",
                    "accepted_destination_sha256": world.study.destinations[arm, gen],
                    "stale_pin_sha256": digest_bytes(f"generated stale {arm}/{gen}".encode()),
                    "role_epoch_sha256": epochs[f"{arm}/{gen}"], "outcome_sha256": digest_bytes(b"generated outcome"),
                    "expected_capability": "stale", "observed_capability": "stale"}
                   for arm, gen in product(ROLE_ARMS, (1, 2))],
    }, ascii_only=True)
    return setup, stale


def grade_world(world: RankWorld, rank_exit: bytes) -> GradeWorld:
    base = world.roots["inputs"].parent
    roots = dict(world.roots) | {"base": base} | {name: base / name for name in GRADE_ROOTS}
    for name in GRADE_ROOTS:
        roots[name].mkdir(mode=0o700)
    for name, payload in world.fixture.documents.items():
        publish_member(roots["custody"], name + ".json", payload)
    setup, stale = control_receipts(world, rank_exit)
    return GradeWorld(world, roots, rank_exit, setup, stale)


def grade_start(docker: GeneratedDocker, container: str, row: dict[str, Any]) -> tuple[bytes, int, bool]:
    """The shipped grade role ``main`` on the recipe's own arguments (after ``-B -s -P <entry>``), in process."""
    del docker, container
    stdout = io.BytesIO()
    code = grade_main(row["Config"]["Cmd"][4:], stdout=stdout)
    return stdout.getvalue(), code, False


def grade_docker(world: GradeWorld) -> GeneratedDocker:
    return GeneratedDocker(world.rank.config, on_start=grade_start)


def teardown_receipt(world: GradeWorld, docker: Any, **overrides: Any) -> bytes:
    arguments: dict[str, Any] = {
        "rank_exit_raw": world.rank_exit, "expected_rank_exit_sha256": digest_bytes(world.rank_exit),
        "run_docker": docker, "removed_roots": world.removed_roots, "databases": DATABASES,
        "database_census": lambda: ("postgres", "template0", "template1"), "checkout": world.rank.checkout,
    } | overrides
    return release.teardown(**arguments)


def release_arguments(world: GradeWorld, teardown: bytes, docker: Any, role: launch.RoleSpec) -> dict[str, Any]:
    roots, binding = world.roots, world.rank.fixture.binding
    return {
        "rank_exit_raw": world.rank_exit, "expected_rank_exit_sha256": digest_bytes(world.rank_exit),
        "teardown_raw": teardown, "expected_teardown_sha256": digest_bytes(teardown), "binding_raw": binding,
        "expected_binding_sha256": digest_bytes(binding), "setup_cost_raw": world.setup_cost,
        "expected_setup_cost_sha256": digest_bytes(world.setup_cost), "stale_controls_raw": world.stale_controls,
        "expected_stale_controls_sha256": digest_bytes(world.stale_controls), "inputs_root": roots["inputs"],
        "attempts_root": roots["attempts"], "release_root": roots["release"], "grade_root": roots["grade"],
        "role": role, "run_docker": docker, "checkout": world.rank.checkout,
    }


def launch_arguments(world: GradeWorld, release_raw: bytes, teardown: bytes, docker: Any,
                     role: launch.RoleSpec) -> dict[str, Any]:
    roots = world.roots
    return {
        "release_root": roots["release"], "expected_release_sha256": digest_bytes(release_raw),
        "expected_teardown_sha256": digest_bytes(teardown),
        "expected_setup_cost_sha256": digest_bytes(world.setup_cost),
        "expected_stale_controls_sha256": digest_bytes(world.stale_controls), "inputs_root": roots["inputs"],
        "attempts_root": roots["attempts"], "custody_root": roots["custody"], "grade_root": roots["grade"],
        "exit_root": roots["grade_exits"], "role": role, "run_docker": docker, "checkout": world.rank.checkout,
    }


__all__ = ("DATABASES", "GradeWorld", "control_receipts", "grade_docker", "grade_start", "grade_world",
           "in_process_rank", "launch_arguments", "rank_role", "release_arguments", "teardown_receipt")
