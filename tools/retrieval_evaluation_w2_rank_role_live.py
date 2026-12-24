"""Shipped W2 rank role bootstrap with the live routes (W2-BUILD-12; resolves "Role routes unbound").

The role recipe runs this entry with the rank role's six arguments followed by two extra arguments: the routes
config path (``<request_root>/role/routes.json``) and its digest, both pinned by the grant's recipe digest. It calls
``retrieval_evaluation_w2_rank_role.main`` unchanged with a route provider that reads the config by digest and binds
the real store and native routes (``retrieval_evaluation_w2_rank_routes.live_routes``). The provider runs after the
role has read its inputs, so every refusal, including a wrong extra argument (``w2_rank_role:arguments``) or config
(``w2_rank_routes:*``), is one bounded refusal frame. ``retrieval_evaluation_w2_rank_role`` run as a script still
refuses with ``w2_rank_role:routes_unbound``.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
import sys
from typing import BinaryIO

from retrieval_body_study_files import read_member
from retrieval_evaluation_w2_rank_engine import RankAdmission
from retrieval_evaluation_w2_rank_role import ARGUMENTS, RankRoutes
from retrieval_evaluation_w2_rank_role import main as role_main
from retrieval_evaluation_w2_rank_routes import ROUTES_MEMBER, live_routes, read_routes_config
from retrieval_supplement_primitives import MAX_JSON_BYTES, require

EXTRA_ARGUMENTS = ("routes_config", "routes_config_sha256")


def main(argv: Sequence[str], *, stdout: BinaryIO | None = None) -> int:
    """Run the shipped role once with the live routes the two extra arguments name."""
    words = list(argv)
    extra = words[len(ARGUMENTS):]

    def provide(_admission: RankAdmission) -> RankRoutes:
        require(len(extra) == len(EXTRA_ARGUMENTS) and all(type(value) is str for value in extra),
                "w2_rank_role:arguments")
        path = Path(extra[0])
        require(path.is_absolute() and path.resolve() == path, "w2_rank_role:arguments")
        raw = read_member(path.parent, path.name, max_bytes=MAX_JSON_BYTES, expected_sha256=extra[1])
        config = read_routes_config(raw, extra[1])
        require(path == Path(config["request_root"]) / ROUTES_MEMBER, "w2_rank_routes:config")
        return live_routes(raw, extra[1])

    return role_main(words[:len(ARGUMENTS)], routes=provide, stdout=stdout)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
