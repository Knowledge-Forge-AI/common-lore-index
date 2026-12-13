"""W2 rank role entry (W2-BUILD-10): what runs inside the one rank container.

The role takes exactly six arguments, all fixed by the grant-bound recipe: the inputs root, the request root, the
attempts root (each an absolute same-path bind mount), and the admission, schedule and destinations digests. It reads
the persisted ``RankAdmission`` against those digests, asks its route provider for the store routes, the native routes
and the envelope validator, calls ``run_admitted_rank`` once, and writes exactly one frame line to stdout: the role
result (``RankResult`` without ``directory``) or one bounded refusal code. It writes nothing else to stdout. Any
``Exception`` other than a bounded refusal still writes one line, ``w2_rank_role:failed``; only a ``BaseException``
that is not an ``Exception`` (an interrupt or ``SystemExit``) ends the role without a frame.

Route binding: the live store and native routes come from the W2-BUILD-6 setup and store roles, which this base does
not contain. Run as a script, the module therefore refuses with ``w2_rank_role:routes_unbound``; W2-BUILD-12 must bind
the real routes. Tests bind generated routes by calling ``main`` with a route provider.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any, BinaryIO

from retrieval_evaluation_mixed_ranking import MixedNativeRoute
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_w2_rank_engine import RankAdmission, run_admitted_rank
from retrieval_evaluation_w2_rank_exit import ROLE_FAILED, role_refusal_frame, role_result_frame
from retrieval_evaluation_w2_rank_inputs import read_rank_inputs
from retrieval_supplement_primitives import fail, require

ARGUMENTS = ("inputs_root", "request_root", "attempts_root", "admission_sha256", "schedule_sha256",
             "destinations_sha256")
REFUSAL_EXIT = 3


@dataclass(frozen=True, slots=True)
class RankRoutes:
    store_routes: Mapping[tuple[str, int], MixedStoreRoute]
    native_routes: Mapping[int, MixedNativeRoute]
    validate_envelope: Callable[[dict[str, Any]], None]


RouteProvider = Callable[[RankAdmission], RankRoutes]


def _root(value: str) -> Path:
    path = Path(value)
    require(path.is_absolute() and path.resolve() == path, "w2_rank_role:arguments")
    return path


def run_role(argv: Sequence[str], *, routes: RouteProvider) -> bytes:
    """Rank once from the persisted inputs; returns the result frame without its newline."""
    require(len(argv) == len(ARGUMENTS) and all(type(value) is str for value in argv), "w2_rank_role:arguments")
    inputs, requests, attempts = (_root(value) for value in argv[:3])
    admission = read_rank_inputs(inputs, admission_sha256=argv[3], schedule_sha256=argv[4],
                                 destinations_sha256=argv[5])
    bound = routes(admission)
    if not isinstance(bound, RankRoutes):
        fail("w2_rank_role:routes")
    result = run_admitted_rank(
        admission, attempts_root=attempts, request_root=requests, store_routes=bound.store_routes,
        native_routes=bound.native_routes, validate_envelope=bound.validate_envelope,
    )
    return role_result_frame(result)


def main(argv: Sequence[str], *, routes: RouteProvider | None, stdout: BinaryIO | None = None) -> int:
    """Write one frame line; 0 for a result, ``REFUSAL_EXIT`` for any refusal or other ``Exception``."""
    stream = sys.stdout.buffer if stdout is None else stdout
    code = REFUSAL_EXIT
    try:
        if routes is None:
            fail("w2_rank_role:routes_unbound")
        frame, code = run_role(argv, routes=routes), 0
    except FileExistsError:
        frame = role_refusal_frame("w2_rank_role:attempt_exists")
    except (OSError, RuntimeError, ValueError) as error:
        frame = role_refusal_frame(str(error))
    except Exception:
        frame = role_refusal_frame(ROLE_FAILED)
    stream.write(frame + b"\n")
    stream.flush()
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], routes=None))
