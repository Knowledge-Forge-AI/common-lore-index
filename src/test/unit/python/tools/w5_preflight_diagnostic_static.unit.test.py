"""W5 recovery R5a: static and AST exclusions in the measurement guest P (spec sections 5.1 and 9, item 8).

Supporting evidence only (section 5.1): the fusion guarantee rests on the container split. P's own modules do not
import the worker output parser or receipt, the verifier child, any executor or similarity code, and never call one.

**Disclosed transitive reach.** Section 5.1 says P never imports ``retrieval_semantic_generator_output_parser`` or
``retrieval_semantic_generator_output_receipt``, but also mandates reuse that reaches them statically:
``attest_matched_baselines`` (``retrieval_w5_matched_baselines.py:14`` -> ``retrieval_public_text_fusion.py:30`` ->
``retrieval_semantic_experiment_evaluator`` -> the parser), ``matched_worker_queries`` and
``matched_document_records`` (``retrieval_w5_matched_worker_queries.py:12`` imports the receipt), and
``build_matched_worker_request``'s guards (``retrieval_w5_matched_exact.py:26`` imports the receipt). R5a reads
"never imports" as P's own import statements; the test pins the exact set of first-hop modules through which the
parser and receipt are reachable, so any new path fails.
"""

import ast
from pathlib import Path
import re

import pytest

from w5_static_import_closure import import_names, static_closure

_REPO = Path(__file__).resolve().parents[5]
_P = ("w5_preflight_diagnostic_requests", "w5_preflight_diagnostic_measurement", "w5_preflight_diagnostic_disclosure")
_DIAGNOSTIC = (*_P, "w5_preflight_diagnostic_output", "w5_preflight_diagnostic_exchange")
_PARSER = "retrieval_semantic_generator_output_parser"
_RECEIPT = "retrieval_semantic_generator_output_receipt"
_VERIFIER = "w5_preflight_diagnostic_verifier"
# First-hop imports of P through which the parser or receipt is statically reachable. Baselines and worker_queries
# are mandated reuse; ``retrieval_w5_matched_exact`` is an R5a choice (its request guards and study profile), which
# also puts matched_worker_fit, verify_matched_worker_generation, provision_matched_worker_batch and the vector-read
# path in P's import graph; the AST call ban below keeps P from calling them.
_REACHING = {
    "retrieval_w5_matched_baselines": {_PARSER, _RECEIPT},
    "retrieval_w5_matched_exact": {_PARSER, _RECEIPT},
    "retrieval_w5_matched_worker_queries": {_RECEIPT},
}
_FORBIDDEN_CALLS = {
    "matched_worker_fit", "provision_matched_worker_batch", "verify_matched_worker_generation",
    "bind_matched_query_vectors", "matched_worker_seal", "bind_matched_exact_reader", "parse_verified_worker_response",
    "MatchedAttempt", "run_matched_ranking", "run_next", "rank", "query", "classify_preflight", "launch_preflight",
    "read_exact_study", "require_study_generation", "_import_study_batch", "verify_split_response",
}
_FORBIDDEN_PREFIXES = ("execute_matched_", "execute_native_baseline")
_SIMILARITY = re.compile(r"cosine|similar|distance|(?<![a-z])dot(?![a-z])|norm|fuse|fusion|vector|rank|score", re.I)
# Names P takes verbatim from the rank-text read and the publication capture; none computes a similarity or rank.
_ALLOWED_NAMES = {"vector_generation_id", "snapshot_vector", "read_rank_text", "decode_rank_text_rows",
                  "T7_FUSION_COMPONENT_UNREADY"}


def _tree(module: str) -> ast.Module:
    return ast.parse((_REPO / "tools" / f"{module}.py").read_text())


def _imports(module: str) -> set[str]:
    raw = (_REPO / "tools" / f"{module}.py").read_bytes()
    return {name.split(".")[0] for name in import_names(raw, module, False)}


@pytest.mark.parametrize("module", _P)
def test_p_never_imports_the_parser_receipt_or_verifier_directly(module: str) -> None:
    assert not _imports(module) & {_PARSER, _RECEIPT, _VERIFIER}


def test_the_transitive_parser_reach_is_exactly_the_mandated_reuse() -> None:
    first_hop = set().union(*(_imports(module) for module in _P)) - set(_DIAGNOSTIC)
    reaching = {}
    for module in sorted(first_hop):
        if not (_REPO / "tools" / f"{module}.py").is_file():
            continue
        closure = static_closure(_REPO, ("tools", "src/main/python"), (module,))
        hit = {name for name in (_PARSER, _RECEIPT) if f"tools/{name}.py" in closure}
        if hit:
            reaching[module] = hit
    assert reaching == _REACHING


def test_the_verifier_and_host_modules_stay_separate() -> None:
    verifier = _imports(_VERIFIER)
    assert _PARSER in verifier and not verifier & set(_P)
    assert "w5_preflight_diagnostic_exchange" in verifier
    for module in ("w5_preflight_diagnostic_output", "w5_preflight_diagnostic_exchange"):
        assert not _imports(module) & {_PARSER, _RECEIPT, *_P, _VERIFIER, "retrieval_w5_matched_inputs"}


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    return node.func.attr if isinstance(node.func, ast.Attribute) else None


@pytest.mark.parametrize("module", _P)
def test_p_calls_no_executor_ranking_query_or_worker_verification(module: str) -> None:
    calls = {_call_name(node) for node in ast.walk(_tree(module)) if isinstance(node, ast.Call)}
    assert not calls & _FORBIDDEN_CALLS
    assert not [name for name in calls if name and name.startswith(_FORBIDDEN_PREFIXES)]
    imported = {alias.asname or alias.name for node in ast.walk(_tree(module))
                if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
    assert not imported & _FORBIDDEN_CALLS and not [name for name in imported if name.startswith(_FORBIDDEN_PREFIXES)]


@pytest.mark.parametrize("module", (*_P, "w5_preflight_diagnostic_output", "w5_preflight_diagnostic_exchange"))
def test_no_diagnostic_module_holds_similarity_code(module: str) -> None:
    tree = _tree(module)
    assert not [node for node in ast.walk(tree) if isinstance(node, (ast.MatMult,))]
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    names |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    names |= {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    names |= {alias.asname or alias.name for node in ast.walk(tree)
              if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
    assert not {name for name in names if _SIMILARITY.search(name)} - _ALLOWED_NAMES
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.Call) and _call_name(node) in {"sum", "zip"}
                and any(isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Mult) for arg in ast.walk(node))]


def test_no_diagnostic_module_reads_or_writes_a_file_or_the_network() -> None:
    for module in (*_DIAGNOSTIC, _VERIFIER):
        imported = _imports(module)
        assert not imported & {"socket", "subprocess", "urllib", "http", "os", "shutil", "pathlib", "docker"}, module
        calls = {_call_name(node) for node in ast.walk(_tree(module)) if isinstance(node, ast.Call)}
        assert not calls & {"open", "read_bytes", "write_bytes", "read_text", "write_text", "unlink"}, module
