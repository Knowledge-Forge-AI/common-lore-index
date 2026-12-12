"""Multi-binding SQLite Local graph TOML renderer (CLOE-RC010-CI175-FIXES3).

``common_lore_index_test_support.sqlite_local_fixtures`` re-exports ``multi_graph_toml``.
"""

from collections.abc import Sequence
from pathlib import Path


def multi_graph_toml(graph_id: str, bindings: Sequence[tuple[str, Path | str]]) -> str:
    text = (
        f'[[graphs]]\nid = "{graph_id}"\nname = "{graph_id}"\nenabled = true\n'
        'mcp_visible = true\nrefresh_policy = "manual"\n'
    )
    for alias, root in bindings:
        text += (
            f'[[graphs.source_bindings]]\nschema_version = 1\nsource_definition_id = "src1:{alias}"\n'
            f'alias = "{alias}"\nrevision = 1\nkind = "folder"\nroot_path = "{root}"\n'
            f'repository_name = "{alias}"\nlogical_root = "{alias}"\nprivacy = "public-dev"\n'
            'evidence_retention = "inherit"\nextractor_profile = "default"\n'
            'resolution_policy = "isolated"\nrole = "source"\nenabled = true\n'
        )
    return text
