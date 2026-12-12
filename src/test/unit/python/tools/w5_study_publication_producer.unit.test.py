"""Pin the product-side W5 study publication producer moved out of test support.

Every moved definition's source segment is pinned to its pre-move bytes (the NATIVE7-exercised test-support
blobs). Four definitions differ by one listed edit each; reversing that edit must reproduce the pre-move digest.
Test support must re-export the same objects, and the producer must never load test support.
"""

import ast
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

import pytest

import w5_study_catalog_producer as catalog
import w5_study_publication_producer as producer
import w5_study_publication_reader_core as reader_core
import w5_study_publication_readers as readers

TOOLS = Path(producer.__file__).resolve().parent
MODULES = {"w5_study_publication_reader_core": reader_core, "w5_study_publication_producer": producer,
           "w5_study_catalog_producer": catalog}
# Pre-move sha256 of each definition's exact source segment in its test-support module.
PRE_MOVE = {
    "w5_study_publication_reader_core": {
        "PublishedCorpusState": "26957c1e7fb1980701ba7ad2eba78f297de30551070bb28ef260221299674c84",
        "_find_manifest_in_store": "83034190c431b1c8864df96188e10bf197c63cba335f58dda2f12fbc97ddc74c",
        "_load_and_validate_retained_attempt": "550e5f9d8d8e0e5cdac11160eb68705de61fedac0b9b69f45daa8831974dc774",
        "read_sqlite_accepted_publication": "ccfefcc07323b4e0a8fcaf47fa3a14ecab92d229f61ba7bf7fb04e5db6d16d13",
        "_FixturePublicationReader": "7430f82b1d52c2cded2251fd8ba767761c52df0d360b1630dae344b8b8db18e2",
        "read_postgres_matched_accepted_publication":
            "26fb96a56e14537c854d9784f16ef0be2fa61cfa04043ea3a87fb172546a607a",
        "read_postgres_accepted_publication": "3e359ca65ced44c07559b4d2fa5c242af9999ff6427f15eb685c5a93a7d52229",
    },
    "w5_study_publication_producer": {
        "_quoted": "d9fd3d13dcde4d6817a28137de6e9b3787d2c4c26e73da0122e0146ca2ead49b",
        "write_body_home": "d742c2a9bfde18c4f13840ca0f329607324fc3fca69818097a1341e32af12e9a",
        "publish_body_fixture": "7f4ea46721e2eb4e1bf9198b31ef39ccffd9b534c30379391b77150645f2bcde",
    },
    "w5_study_catalog_producer": {
        "READ_ROLE": "c347867943a4ec518c832cfb16b7dd8ff2909a1f2d9cafe045c58007746fb192",
        "WRITE_ROLE": "aa899717ad048a6249c55c85173e11b8f8ce5f17ab40f43dbf36281f5d81f752",
        "HNSW_OWNER_ROLE": "68da7ad56e893664dc7c72ec26516e37e10a525002681ac1d0f8dfd8e149ab3c",
        "_ROLE": "e1135696c0534ff8e59f087d389970ab9d2a4f91efc8f7646f748a3cad42facf",
        "PostgresHandle": "2fafbcb859f6d9823c8270a93117af759015fb862765099c1d8d55d11a83c2e8",
        "_role_sql": "6a299c22b22e4e975a2886471a2acd79358e2df272c876cf45dc76a575dfaae4",
        "execute_sql": "f2669b76a75847239e6f842a2ad3bd746cb71e7773de4e9cfda405a3bcec6707",
        "install_candidate_schema": "05b1aaf0886dc66abad867db155e20e1f3485a2979c9613c1b6221189c25a883",
        "_env": "0173e6869427152bb6e2a0d34f38d1e38e65d3679a48116e1e21c9956812d5ac",
        "run_study_sql": "c833104a4e566bf841c7cf87fa0fe9ceaa39568c3856414eee0f4440f84bc0fe",
        "_as_owner": "1725b981ffef3098454bb0a7c433d0995ffc8fb2f1b979c3f10616d3a91d5691",
        "_json_object": "19791b026249c774ef63bbef0d694510a1f894b446ea326b65a1c23d0622caf2",
        "create_study_relations": "9d4420de7e8148887d07ca648897784c5d1cacf0c54b3f77d696f56da213e579",
    },
}
# The only edits: the graph id is explicit (every producer call passed it), and the PostgreSQL annotation is
# structural. Each pair is (current text, pre-move text).
EDITS = {
    "read_sqlite_accepted_publication": ("graph_id: str,", "graph_id: str = MIXED_V1_GRAPH_ID,"),
    "read_postgres_accepted_publication": ("graph_id: str,", "graph_id: str = MIXED_V1_GRAPH_ID,"),
    "read_postgres_matched_accepted_publication": ("graph_id: str,", 'graph_id: str = "mixed-v1",'),
    "write_body_home": ("postgres: PostgresEndpoint | None = None,",
                        "postgres: PostgresContainerDatabase | None = None,"),
}
NEW = {"w5_study_publication_producer": {"PostgresEndpoint"}}


def _segments(module: str) -> dict[str, str]:
    source = (TOOLS / (module + ".py")).read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    found = {}
    for node in ast.parse(source).body:
        name = getattr(node, "name", None)
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        if name is not None and not name.startswith("__"):
            decorators = getattr(node, "decorator_list", None)
            start = (decorators[0].lineno if decorators else node.lineno) - 1
            found[name] = "".join(lines[start:node.end_lineno])
    return found


@pytest.mark.parametrize("module", sorted(PRE_MOVE))
def test_moved_definitions_reproduce_their_pre_move_bytes(module):
    segments = _segments(module)
    assert set(segments) == set(PRE_MOVE[module]) | NEW.get(module, set())
    for name, digest in PRE_MOVE[module].items():
        text = segments[name]
        if name in EDITS:
            current, previous = EDITS[name]
            assert text.count(current) == 1
            text = text.replace(current, previous)
        assert sha256(text.encode("utf-8")).hexdigest() == digest, name


def test_test_support_re_exports_the_product_objects():
    from common_lore_index_test_support import (
        retrieval_body_publication_fixture as body,
        retrieval_evaluation_publication as evaluation,
        w5_experiment_postgres as experiment,
        w5_public_text_postgres as public_text,
    )

    assert body.publish_body_fixture is producer.publish_body_fixture
    assert body.write_body_home is producer.write_body_home
    assert evaluation.PublishedCorpusState is readers.PublishedCorpusState
    assert evaluation._load_and_validate_retained_attempt is readers._load_and_validate_retained_attempt
    # CI175-FIXES3: the readers module is a re-export of the single-file reader core.
    for name in (*readers.__all__, "_load_and_validate_retained_attempt"):
        assert getattr(readers, name) is getattr(reader_core, name)
    for name in ("PostgresHandle", "execute_sql", "install_candidate_schema", "READ_ROLE", "WRITE_ROLE",
                 "HNSW_OWNER_ROLE", "_role_sql"):
        assert getattr(experiment, name) is getattr(catalog, name)
    for name in ("run_study_sql", "create_study_relations", "_as_owner", "_json_object"):
        assert getattr(public_text, name) is getattr(catalog, name)
    # The mixed-v1 defaults stay test support's: its readers are thin wrappers over the explicit product readers.
    assert evaluation.read_sqlite_accepted_publication is not readers.read_sqlite_accepted_publication


def test_generated_callers_import_the_product_producer():
    for name in ("w5_generated_postgres_publication", "w5_generated_publication_staging"):
        tree = ast.parse((TOOLS / (name + ".py")).read_text(encoding="utf-8"))
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        assert not any(module and "test_support" in module for module in imported)
        assert imported & {"w5_study_publication_producer", "w5_study_publication_readers", "w5_study_catalog_producer"}


def test_producer_never_loads_test_support():
    for module in MODULES:
        tree = ast.parse((TOOLS / (module + ".py")).read_text(encoding="utf-8"))
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        assert not any(name and ("test_support" in name or "qualification" in name) for name in imported)
    probe = ("import sys, " + ", ".join(MODULES) + "; "
             "print(sorted(m for m in sys.modules if 'test_support' in m or 'qualification' in m))")
    paths = [str(TOOLS), str(TOOLS.parent / "src" / "main" / "python")]
    result = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path[:0] = sys.argv[1:]; " + probe, *paths],
                            capture_output=True, text=True, check=True, cwd=TOOLS.parent,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert result.stdout.strip() == "[]"
