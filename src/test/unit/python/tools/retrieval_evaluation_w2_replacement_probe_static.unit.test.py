"""W2-SUPP-2 replacement ``probe``: static checks that need no world, split from the probe unit test (W2-SUPP-3).

Two groups, both moved unchanged from ``retrieval_evaluation_w2_replacement_probe.unit.test.py``:

- the allocation check: allocation v2 passes under its pins, read at call time, and allocation v1 or an altered v2
  refuses even under its own digest (all three pins set to it, ``w2_replacement_world.pin_allocation``), so every
  shape check runs;
- static call identity: the probe calls each chain function exactly as the custody CLI does, repeats the catalog tail
  event for event, reaches the step 4b core only through ``assess``, and pins the refusal codes of its modules.

The planned census is derived from the allocation (``cells_fixture.planned_census``); no test fixes it.
"""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
from types import ModuleType
from typing import Any
from collections.abc import Callable, Iterator, Mapping

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.w2_council_intake_world import sha
from common_lore_index_test_support.w2_replacement_world import (
    ALLOCATION_PINS, ALLOCATION_V2_PATH as ALLOCATION_V2, allocation_v2_bytes, pin_allocation)
import retrieval_evaluation_w2_cell_feasibility as cell_feasibility
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_custody_build as custody_build
import retrieval_evaluation_w2_custody_cells as custody_cells
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_replacement_probe as probe
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
import retrieval_evaluation_w2_replacement_receipt as receipts
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
from retrieval_supplement_primitives import SupplementError, digest_bytes

ALLOCATION_V1 = ALLOCATION_V2.parent / "cloe-v010-w2-matched-allocation-v1.json"
PLANNED = cells_fixture.planned_census(json.loads(ALLOCATION_V2.read_bytes()))


def _refused(code: str, action: Any, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(SupplementError) as raised:
        action(*args, **kwargs)
    assert str(raised.value) == code


# --- allocation ---------------------------------------------------------------------------------------------------


def _case(document: dict[str, Any], slot: int) -> dict[str, Any]:
    return next(case for case in document["planned_cases"] if case["slot"] == slot)


def test_allocation_v2_passes_under_both_pins_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = ALLOCATION_V2.read_bytes()
    bound = probe_inputs.require_allocation(raw)
    assert (bound.sha256, bound.census, bound.document) == (sha(raw), PLANNED, json.loads(raw))
    assert PLANNED == 46
    for module, name in ALLOCATION_PINS[:2]:
        with monkeypatch.context() as patched:
            patched.setattr(module, name, sha(b"generated other pin"))
            _refused("w2_replacement:allocation", probe_inputs.require_allocation, raw)


def test_allocation_v1_refuses_even_under_its_own_pins(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = ALLOCATION_V1.read_bytes()
    pin_allocation(monkeypatch, raw)
    _refused("w2_replacement:allocation", probe_inputs.require_allocation, raw)


def _graph_floor(document: dict[str, Any]) -> None:
    _case(document, 1)["required_floors"].append("QUAL-V2-CURRENT_GRAPH_BASELINE-SQLITE-05")


def _drop_floor(document: dict[str, Any]) -> None:
    _case(document, 1)["required_floors"].pop()


def _family(document: dict[str, Any]) -> None:
    _case(document, 1)["family"] = "exact_symbol_and_partial_name"


def _profile(document: dict[str, Any]) -> None:
    _case(document, 1)["public_route_profile"] = "metadata_navigation"


def _generation(document: dict[str, Any]) -> None:
    _case(document, 1)["generation"] = 2


def _no_targets(document: dict[str, Any]) -> None:
    del document["targets"]


def _slot_10_projection_floor(document: dict[str, Any]) -> None:
    _case(document, 10)["required_floors"].append("QUAL-V2-CAPTURED_PROJECTION_REFERENCE-SQLITE-07")


def _slot_10_fts_floor(document: dict[str, Any]) -> None:
    _case(document, 10)["required_floors"].append("QUAL-V2-POSTGRES_NATIVE_FTS-POSTGRESQL-08")


def _slot_10_no_graph_04(document: dict[str, Any]) -> None:
    _case(document, 10)["required_floors"].remove("QUAL-V2-CURRENT_GRAPH_BASELINE-SQLITE-04")


def _slot_10_native(document: dict[str, Any]) -> None:
    floors = _case(document, 10)["required_floors"]
    floors[floors.index("QUAL-V2-NATIVE_TOOLS_BASELINE-05")] = "QUAL-V2-NATIVE_TOOLS_BASELINE-07"


def _slot_10_family(document: dict[str, Any]) -> None:
    _case(document, 10)["family"] = "cross_source_shell_nix_investigation"


def _slot_10_generation(document: dict[str, Any]) -> None:
    _case(document, 10)["generation"] = 1


def _slot_10_profile(document: dict[str, Any]) -> None:
    _case(document, 10)["public_route_profile"] = "metadata_navigation"


def _slot_10_twice(document: dict[str, Any]) -> None:
    document["planned_cases"].append(copy.deepcopy(_case(document, 10)))


def _no_slot_1(document: dict[str, Any]) -> None:
    document["planned_cases"].remove(_case(document, 1))


@pytest.mark.parametrize("edit", [
    _graph_floor, _drop_floor, _family, _profile, _generation, _no_targets, _slot_10_projection_floor,
    _slot_10_fts_floor, _slot_10_no_graph_04, _slot_10_native, _slot_10_family, _slot_10_generation, _slot_10_profile,
    _slot_10_twice, _no_slot_1,
])
def test_an_altered_allocation_refuses_under_its_own_pins(monkeypatch: pytest.MonkeyPatch, edit: Any) -> None:
    raw = allocation_v2_bytes(edit)
    pin_allocation(monkeypatch, raw)
    _refused("w2_replacement:allocation", probe_inputs.require_allocation, raw)


# --- static call identity ------------------------------------------------------------------------------------------

_W2 = "retrieval_evaluation_w2_"
CHAIN_MODULES = tuple(f"{_W2}{name}" for name in (
    "selection", "cohort_tasks", "cohort", "reselect", "setup", "view_witness", "rank_routes", "cell_feasibility",
    "custody_cells", "custody_approvals", "custody_build", "seal_inputs", "cell_probe", "route_reach",
    "reachability")) + ("retrieval_evaluation_matched_binding",)
# The spec's chain functions ("Probe", items 1 to 5) and the setup endpoint helpers both sides call.
CHAIN = frozenset({
    f"{_W2}selection.projection_receipt", f"{_W2}selection.project", f"{_W2}selection.inventory_rows",
    f"{_W2}cohort_tasks.catalog_bytes", "retrieval_evaluation_matched_binding._tasks",
    "retrieval_evaluation_matched_binding._allocation", f"{_W2}cohort.consumed_exclusions",
    f"{_W2}cohort.live_checkout", f"{_W2}setup.build_setup", f"{_W2}setup.open_setup",
    f"{_W2}setup.read_projected_sources", f"{_W2}view_witness.witness", f"{_W2}rank_routes.export_store_password",
    f"{_W2}custody_io.postgres", f"{_W2}custody_io.export_password", f"{_W2}custody_cells.reopen",
    f"{_W2}cell_feasibility.assess",
})
# The spec's bypass list: the ledger, disposition and attestation gates, approval records and selection.
BYPASSED = frozenset({
    f"{_W2}cohort.council_pairs_pin", f"{_W2}selection.reduce", f"{_W2}reselect.select_v2",
    f"{_W2}custody_approvals.approved_bytes", f"{_W2}custody_approvals.approved_value",
    f"{_W2}custody_build.approved_setup", f"{_W2}custody_cells.approved_documents",
    f"{_W2}custody_build.consumed_exclusions",
})
# Plumbing the probe does not need because it reads no approval-gated option and writes no document: option and
# input parsing, step receipts and their checkout pin, and the two wrappers whose bodies are compared above.
NO_DOCUMENT = frozenset({
    f"{_W2}custody_build.step_arguments", f"{_W2}custody_build._inputs", f"{_W2}custody_build.field_of",
    f"{_W2}cohort._json", f"{_W2}custody_build._checkout_pin", f"{_W2}seal_inputs.step_receipt",
    f"{_W2}setup.setup_receipt", f"{_W2}view_witness.witness_receipt", f"{_W2}cohort._catalog_outputs",
    f"{_W2}cohort.chain", f"{_W2}cohort.build_catalog",
})
Call = tuple[str, int, tuple[str, ...]]


def _tree(module: ModuleType) -> ast.Module:
    return ast.parse(Path(str(module.__file__)).read_bytes())


def _resolver(module: ModuleType, tree: ast.Module) -> Callable[[ast.Call], str | None]:
    """A call's target, resolved through the module's import aliases and its own top-level functions."""
    aliases: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            aliases.update({alias.asname or alias.name: alias.name for alias in node.names})
        elif isinstance(node, ast.ImportFrom):
            aliases.update({alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names})
    local = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}

    def resolve(call: ast.Call) -> str | None:
        if isinstance(call.func, ast.Name):
            return aliases.get(call.func.id) or (f"{module.__name__}.{call.func.id}" if call.func.id in local else None)
        if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
            owner = aliases.get(call.func.value.id)
            return None if owner is None else f"{owner}.{call.func.attr}"
        return None

    return resolve


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)


def _calls(module: ModuleType, functions: tuple[str, ...] | None = None) -> set[Call]:
    """Every call in the named top-level functions, its target resolved through the module's import aliases."""
    tree = _tree(module)
    resolve = _resolver(module, tree)
    found: set[Call] = set()
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef) or (functions is not None and function.name not in functions):
            continue
        for call in ast.walk(function):
            if isinstance(call, ast.Call) and (target := resolve(call)) is not None:
                found.add((target, len(call.args), tuple(sorted(str(item.arg) for item in call.keywords))))
    return found


def _custody_calls() -> set[Call]:
    return (_calls(custody_build, ("select", "setup", "witness_step")) | _calls(cohort, ("build_catalog", "chain"))
            | _calls(custody_cells, ("cells_step", "reopen")))


def _probe_calls() -> set[Call]:
    return _calls(probe) | _calls(probe_inputs)


def _in_chain_modules(calls: set[Call]) -> set[str]:
    return {target for target, _, _ in calls if target.rpartition(".")[0] in CHAIN_MODULES}


def test_the_probe_calls_each_chain_function_exactly_as_the_custody_cli_does() -> None:
    custody, probed = _custody_calls(), _probe_calls()
    for target in sorted(CHAIN):
        expected = {call for call in custody if call[0] == target}
        assert expected, target
        assert {call for call in probed if call[0] == target} == expected, target


def test_the_custody_calls_the_probe_omits_are_exactly_the_bypass_and_no_document_lists() -> None:
    custody, probed = _in_chain_modules(_custody_calls()), _in_chain_modules(_probe_calls())
    assert probed <= custody
    assert custody - probed == BYPASSED | NO_DOCUMENT
    assert not BYPASSED & NO_DOCUMENT and not (BYPASSED | NO_DOCUMENT) & CHAIN


def _evaluation_order(node: ast.AST) -> Iterator[ast.Call]:
    """Calls in evaluation order: a call's function expression and arguments before the call itself."""
    if isinstance(node, ast.Call):
        for child in (node.func, *node.args, *(keyword.value for keyword in node.keywords)):
            yield from _evaluation_order(child)
        yield node
        return
    for nested in ast.iter_child_nodes(node):
        yield from _evaluation_order(nested)


_STRICT = "retrieval_supplement_primitives.strict_json"
# The one normalization the sentinel allows: ``cohort._json`` is ``strict_json`` at its default bound
# (``MAX_JSON_BYTES``), and the probe calls ``strict_json`` because ``cohort._json`` is outside its call graph
# (``NO_DOCUMENT``). Nothing else is mapped or dropped implicitly.
NORMALIZED = {f"{_W2}cohort._json": _STRICT}


def _walk(module: ModuleType, function: str) -> list[tuple[str, ast.Call]]:
    """Every resolved call and every ``require``/``fail`` code in one function, in evaluation order, with its node."""
    tree = _tree(module)
    resolve = _resolver(module, tree)
    events: list[tuple[str, ast.Call]] = []
    for call in _evaluation_order(_function(tree, function)):
        if isinstance(call.func, ast.Name) and call.func.id in {"require", "fail"}:
            code = call.args[-1] if call.args else None
            assert isinstance(code, ast.Constant) and isinstance(code.value, str), (function, ast.unparse(call))
            events.append((f"code:{code.value}", call))
        elif (target := resolve(call)) is not None:
            events.append((NORMALIZED.get(target, target), call))
    return events


def _events(module: ModuleType, function: str) -> list[str]:
    return [event for event, _ in _walk(module, function)]


# The operand substitutions the sentinel allows, each named here and nothing else: ``chain`` reads its stored step
# documents by key where the probe holds the corresponding value (attempt 2's inventory, its own probe selection, the
# canonical empty exclusions of iteration 1, the allocation and criteria bytes), ``_json`` is ``NORMALIZED``'s, and
# ``chain`` binds ``selected`` and ``catalog`` to names that the probe inlines or calls ``raw``.
OPERANDS: dict[str, str] = {
    "documents['inventory']": "inventory", "documents['selection']": "chosen",
    "documents['cell_exclusions']": "EMPTY_EXCLUSIONS", "documents['criteria']": "criteria_raw",
    "documents['allocation']": "allocation_raw", "_json": "strict_json",
    "selected": "strict_json(chosen)['selected']", "catalog": "raw",
}


class _Substitute(ast.NodeTransformer):
    """Replace each loaded name or subscript whose source text is a key of ``table`` with the parsed value."""

    def __init__(self, table: Mapping[str, str]) -> None:
        self.table = {key: ast.parse(value, mode="eval").body for key, value in table.items()}

    def _replace(self, node: ast.Name | ast.Subscript) -> ast.AST:
        if isinstance(node.ctx, ast.Load) and (value := self.table.get(ast.unparse(node))) is not None:
            return copy.deepcopy(value)
        return self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return self._replace(node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        return self._replace(node)


def _operands(module: ModuleType, function: str, table: Mapping[str, str] | None = None) -> list[str]:
    """Each event's arguments and keywords as source text, after ``table``'s substitutions, in evaluation order."""
    texts: list[str] = []
    for _, call in _walk(module, function):
        node = _Substitute(table or {}).visit(copy.deepcopy(call))
        assert isinstance(node, ast.Call)
        texts.append(", ".join([*(ast.unparse(item) for item in node.args),
                                *(f"{item.arg}={ast.unparse(item.value)}" for item in node.keywords)]))
    return texts


# ``cohort.chain`` in evaluation order, each event marked with whether ``probe.catalog`` must repeat it. The dropped
# events are the bypassed calls (``council_pairs_pin``, ``reduce`` and ``select_v2`` with the overlap digest it is
# given) and the checks that compare stored step documents, which the probe does not have. The allocation pin that
# ``select_v2`` checks is ``require_allocation``'s.
CHAIN_EVENTS: tuple[tuple[str, bool], ...] = (
    ("code:w2_cohort:inputs", False),
    (f"{_W2}cohort.council_pairs_pin", False),
    (f"{_W2}selection.reduce", False),
    ("code:w2_cohort:overlap_mismatch", False),
    ("retrieval_supplement_primitives.digest_bytes", False),
    (f"{_W2}cohort.consumed_exclusions", True),
    (f"{_W2}reselect.select_v2", False),
    ("code:w2_cohort:selection_mismatch", False),
    ("retrieval_supplement_primitives.digest_bytes", True),
    (f"{_W2}selection.projection_receipt", True),
    ("code:w2_cohort:projection_mismatch", False),
    ("retrieval_supplement_primitives.digest_bytes", True),
    ("code:w2_cohort:criteria_pin", True),
    (_STRICT, True),
    (f"{_W2}selection.inventory_rows", True),
    (_STRICT, True),
    (_STRICT, True),
    (f"{_W2}cohort_tasks.catalog_bytes", True),
    ("retrieval_evaluation_matched_binding._tasks", True),
    ("retrieval_evaluation_matched_binding._allocation", True),
)


def test_the_catalog_copy_repeats_the_tail_of_chain_event_for_event() -> None:
    # ``probe.catalog`` re-derives the tail of ``cohort.chain`` (the probe has no stored documents to compare). Any
    # change to ``chain`` (a call, a check code, their order) fails the literal pin until the copy is reviewed
    # against it; any divergence of the copy from the kept events fails the second assertion.
    assert _events(cohort, "chain") == [event for event, _ in CHAIN_EVENTS]
    assert _events(probe, "catalog") == [event for event, kept in CHAIN_EVENTS if kept]


def test_the_catalog_copy_passes_chains_operands_to_every_kept_event() -> None:
    # Operands too: another pin constant, subscript, argument or keyword in a kept event of either function fails,
    # unless it is one of ``OPERANDS``' named substitutions.
    chain_operands = _operands(cohort, "chain", OPERANDS)
    kept = [text for text, (_, keep) in zip(chain_operands, CHAIN_EVENTS, strict=True) if keep]
    assert _operands(probe, "catalog") == kept


def test_the_operand_sentinel_sees_a_changed_pin_or_argument(tmp_path: Path) -> None:
    def operands(body: str) -> list[str]:
        source = tmp_path / "generated_operand_module.py"
        source.write_text(f"def checked(documents, value):\n    {body}\n")
        module = ModuleType("generated_operand_module")
        module.__file__ = str(source)
        return _operands(module, "checked", OPERANDS)

    base = operands("require(digest_bytes(documents['criteria']) == PIN_A, 'generated')")
    assert base == ["digest_bytes(criteria_raw) == PIN_A, 'generated'"]
    assert operands("require(digest_bytes(documents['criteria']) == PIN_B, 'generated')") != base
    assert operands("require(digest_bytes(documents['history']) == PIN_A, 'generated')") != base


def test_the_sentinel_refuses_a_non_literal_code(tmp_path: Path) -> None:
    source = tmp_path / "generated_sentinel_module.py"
    source.write_text("CODE = 'generated'\n\n\ndef checked(value):\n    require(value, CODE)\n")
    module = ModuleType("generated_sentinel_module")
    module.__file__ = str(source)
    with pytest.raises(AssertionError):
        _events(module, "checked")


def _module_codes(module: ModuleType, forwarding: str | None = None) -> set[str]:
    """Every ``require``/``fail`` code in the module, a module-level string constant resolved to its value.

    ``forwarding`` names the one function that refuses with a ``code`` parameter; the codes its callers pass count.
    """
    def value_of(node: ast.expr) -> object:
        return node.value if isinstance(node, ast.Constant) else getattr(module, getattr(node, "id", ""), None)

    codes: set[str] = set()
    for call in ast.walk(_tree(module)):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
            continue
        if call.func.id in {"require", "fail"}:
            node = call.args[-1]
            if forwarding is not None and isinstance(node, ast.Name) and node.id == "code":
                continue
            values = [value_of(node)]
        elif call.func.id == forwarding:
            values = [value_of(call.args[-1])]
        else:
            continue
        assert all(type(value) is str for value in values), ast.unparse(call)
        codes.update(str(value) for value in values)
    return codes


def test_the_refusal_codes_of_the_probe_modules_are_pinned() -> None:
    assert _module_codes(probe, "probe_names") == {
        "usage", "w2_cohort:criteria_pin", "w2_custody:projection", "w2_custody:roots", "w2_replacement:databases",
        "w2_replacement:endpoint", "w2_replacement:probe_receipt", "w2_replacement:psql",
        "w2_replacement:receipt_round", "w2_replacement:teardown"}
    assert _module_codes(probe_inputs) == {
        "w2_replacement:allocation", "w2_replacement:base_selection", "w2_replacement:census",
        "w2_replacement:drafts", "w2_replacement:record"}
    assert _module_codes(receipts) == {"w2_replacement:probe_receipt"}


def test_the_probe_reaches_the_step_4b_core_only_through_assess() -> None:
    for module in (probe, probe_inputs):
        tree = ast.parse(Path(str(module.__file__)).read_bytes())
        names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        names |= {str(node.module) for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        assert not names & {f"{_W2}{name}" for name in ("cell_probe", "route_reach", "reachability",
                                                         "custody_approvals", "custody_build")}
        assert not any(isinstance(node, ast.Assert) for node in ast.walk(tree))
