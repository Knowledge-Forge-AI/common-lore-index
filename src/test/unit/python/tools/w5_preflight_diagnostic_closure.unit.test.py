"""W5 recovery R5b3: no new module enters a frozen closure; P and V keep their import split (spec 8.1, 5.1).

Section 8.1 item 4(c) admits the new ``tools/w5_preflight_diagnostic_*.py`` modules and the entry only if they reach
no sealed-study or treatment closure. On the working tree this test computes the W2 ``matched_closure`` (item 3), the
4(a) closure, both item 5 views (via the role-source map's ``roles.rank`` keys), the role-source map, the host import
census and the item 7 publication-program map, and requires none to name a new module. The capsule closures of P and V
(spec G.10 reading R5) keep R5a's split: V never reaches a P module, and P never reaches the verifier.

W5REC-R6b (spec Appendix H.4): the successor entry joins ``PROGRAM_ENTRIES`` and reaches the recovery ledger, whose
validator parses diagnostic records with ``w5_preflight_diagnostic_output``. Section 8.1 item 7 admits that module:
it imports only the standard library, is a ``tools/w5_*`` path on the 4(c) allow-list and is no ``PUBLICATION_PROGRAM``
file. The item 7 assertions therefore allow exactly that module, and only as reached through ``w5_recovery_review``.
"""

import sys

import ast
import json
from pathlib import Path

import pytest

from retrieval_evaluation_w2_closure import matched_closure
from w5_heldout_publication_inputs import read_publication_program
from w5_preflight_diagnostic_capsule import ENTRIES, ROOTS, capsule_members
from w5_heldout_publication_inputs import PUBLICATION_PROGRAM
from w5_static_import_closure import import_names, static_closure

_REPO = Path(__file__).resolve().parents[5]
NEW = tuple(sorted({path.relative_to(_REPO).as_posix()
                    for path in (_REPO / "tools").glob("w5_preflight_diagnostic_*.py")}
                   | {"tools/run_w5_heldout_preflight_diagnostic.py"}))
R5B3 = ("capsule", "child", "composition", "controller", "engine", "grants", "guest", "inputs", "plan", "render")
TREATMENT = tuple(f"retrieval_w5_matched_{name}" for name in (
    "baselines", "postgres", "exact", "publications", "worker_queries", "vector_read", "observer"))
P_MODULES = {"w5_preflight_diagnostic_guest", "w5_preflight_diagnostic_requests", "w5_preflight_diagnostic_measurement",
             "w5_preflight_diagnostic_disclosure"}


ITEM_7_ALLOWED = {"tools/w5_preflight_diagnostic_output.py"}


def _names(paths) -> set[str]:
    return {Path(path).name for path in paths}


def test_the_new_modules_are_present() -> None:
    for name in R5B3:
        assert f"tools/w5_preflight_diagnostic_{name}.py" in NEW
    assert "tools/run_w5_heldout_preflight_diagnostic.py" in NEW


def test_no_new_module_is_in_the_w2_matched_closure() -> None:
    assert not set(NEW) & set(matched_closure(_REPO))


def test_no_new_module_is_in_the_4a_closure() -> None:
    entries = tuple(sorted(path.stem for path in (_REPO / "tools").glob("retrieval_evaluation*.py")))
    closure = static_closure(_REPO, ("tools", "src/main/python", "src/test/support/python"), entries)
    assert not set(NEW) & set(closure)


def test_no_new_module_is_in_either_item_5_view() -> None:
    host = static_closure(_REPO, ("tools", "src/main/python"), TREATMENT)
    assert not set(NEW) & set(host)
    roles = json.loads((_REPO / "tools/w5_role_sources/source-map-v1.json").read_text())["roles"]
    # The rank-effective view's members are all ``roles.rank`` keys (item 5(b)), so it holds no new module either.
    assert not set(NEW) & set(roles["rank"])


def test_no_new_module_is_named_by_the_role_source_map_or_the_host_census() -> None:
    source_map = (_REPO / "tools/w5_role_sources/source-map-v1.json").read_text()
    census = json.loads((_REPO / "tools/w5_native_qualification_host_closure.json").read_text())
    for path in NEW:
        assert Path(path).stem not in source_map
        assert path not in census["members"]
    roles = json.loads(source_map)["roles"]
    for role in ("rank", "grade", "owner", "model"):
        entries = roles[role]
        origins = {value.get("tracked_origin") for value in entries.values() if isinstance(value, dict)}
        assert not set(NEW) & (set(entries) | origins)


def test_no_new_module_is_in_the_item_7_member_map() -> None:
    program = read_publication_program(_REPO)
    assert set(NEW) & set(program) == ITEM_7_ALLOWED
    # Allowed only through the recovery validator (R6b), as a stdlib-only module outside the publication program.
    importers = {member for member in program if member.startswith("tools/") and member.endswith(".py")
                 and "w5_preflight_diagnostic_output" in _first_hop(Path(member).stem)}
    assert importers == {"tools/w5_recovery_review.py"}
    assert _first_hop("w5_preflight_diagnostic_output") <= set(sys.stdlib_module_names)
    assert not ITEM_7_ALLOWED & set(PUBLICATION_PROGRAM)


@pytest.fixture(scope="module")
def capsules() -> dict[str, set[str]]:
    return {kind: {Path(path).stem for path in capsule_members(_REPO, kind)} for kind in ENTRIES}


def test_the_verifier_capsule_reaches_no_p_module(capsules: dict[str, set[str]]) -> None:
    assert "w5_preflight_diagnostic_child" in capsules["verifier"]
    assert not P_MODULES & capsules["verifier"]


def test_the_measurement_capsule_never_reaches_the_verifier_or_the_child(capsules: dict[str, set[str]]) -> None:
    assert "w5_preflight_diagnostic_guest" in capsules["measurement"]
    assert not {"w5_preflight_diagnostic_verifier", "w5_preflight_diagnostic_child"} & capsules["measurement"]


def test_the_capsules_are_closures_over_tools_and_main_only() -> None:
    assert ROOTS == ("tools", "src/main/python")
    for kind in ENTRIES:
        assert all(path.startswith(("tools/", "python/")) for path in capsule_members(_REPO, kind))


def _first_hop(module: str) -> set[str]:
    raw = (_REPO / "tools" / f"{module}.py").read_bytes()
    return {name.split(".")[0] for name in import_names(raw, module, False)}


def test_p_entrys_own_imports_keep_r5as_bans() -> None:
    hop = _first_hop("w5_preflight_diagnostic_guest")
    assert not {"retrieval_semantic_generator_output_parser", "retrieval_semantic_generator_output_receipt",
                "w5_preflight_diagnostic_verifier", "w5_preflight_diagnostic_child", "subprocess"} & hop


def test_the_controller_and_entry_never_decode_cases_or_parse_responses() -> None:
    banned = {"load_matched_input", "parse_worker_request", "read_verifier_output", "verify_split_response",
              "build_split_requests", "measured_public_text", "fit_from_outputs", "read_model_members"}
    for module in ("w5_preflight_diagnostic_controller", "run_w5_heldout_preflight_diagnostic"):
        tree = ast.parse((_REPO / "tools" / f"{module}.py").read_text())
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {
            node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)} | {
            alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) for alias in node.names}
        assert not banned & names, module
        assert not {"w5_preflight_diagnostic_guest", "w5_preflight_diagnostic_child",
                    "w5_preflight_diagnostic_requests", "w5_preflight_diagnostic_measurement"} & _first_hop(module)


def test_the_tool_names_are_on_the_4c_allow_list() -> None:
    for path in NEW:
        name = Path(path).name
        assert name.startswith(("w5_", "run_w5_")) and name not in {
            "w5_static_import_closure.py", "w5_study_publication_reader_core.py"}
    assert _names(NEW) & _names(read_publication_program(_REPO)) == _names(ITEM_7_ALLOWED)
