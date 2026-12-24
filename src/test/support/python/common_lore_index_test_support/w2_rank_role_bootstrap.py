"""Generated W2-BUILD-10 rank role bootstrap: the shipped role entry with generated routes, run inside a test role.

The last argument names the generated routes config; the six before it are the shipped role's own arguments.
"""

from pathlib import Path
import sys

from common_lore_index_test_support.w2_rank_routes import route_provider
from retrieval_evaluation_w2_rank_role import main

if __name__ == "__main__":
    *arguments, config = sys.argv[1:]
    raise SystemExit(main(arguments, routes=route_provider(Path(config))))
