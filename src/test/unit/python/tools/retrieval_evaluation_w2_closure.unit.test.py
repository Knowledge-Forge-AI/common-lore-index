"""Prove the W2 matched closure foundation: test-support-free closure functions, entry registry and matched closure.

ADR 0240 decision 2 and the W2 successor build spec (W2-BUILD-1) require that the closure modules import no test
support, that no module the W2 entries reach statically lies under ``src/test/support/python``, that a fresh import
of each entry loads only matched-closure members (or the standard library), and that the moved
``candidate_source_files`` keeps its harness behavior. Every fixture repository here is generated.
"""

import ast
import hashlib
import json
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

import retrieval_evaluation_admission as admission
import retrieval_evaluation_harness as harness
import retrieval_evaluation_source_closure as source_closure
import retrieval_evaluation_w2_closure as w2
from w5_static_import_closure import ModuleResolver, import_names

REPO = Path(w2.__file__).resolve().parents[1]
NEW_MODULES = (
    "tools/retrieval_evaluation_source_closure.py",
    "tools/retrieval_evaluation_w2_bounded_cli.py",
    "tools/retrieval_evaluation_w2_closure.py",
    "tools/retrieval_evaluation_w2_cohort.py",
    "tools/retrieval_evaluation_w2_cohort_rows.py",
    "tools/retrieval_evaluation_w2_cohort_tasks.py",
    "tools/retrieval_evaluation_w2_council_intake.py",
    "tools/retrieval_evaluation_w2_seal_inputs.py",
    "tools/retrieval_evaluation_w2_seal_records.py",
    "tools/retrieval_evaluation_w2_selection.py",
    "tools/retrieval_evaluation_w2_source_attestation.py",
    "tools/retrieval_evaluation_w2_source_screen.py",
    "tools/retrieval_evaluation_w2_rank_engine.py",
    "tools/retrieval_evaluation_w2_rank_adapters.py",
    "tools/retrieval_evaluation_w2_rank_exit.py",
    "tools/retrieval_evaluation_w2_rank_inputs.py",
    "tools/retrieval_evaluation_w2_rank_launch.py",
    "tools/retrieval_evaluation_w2_rank_role.py",
    "tools/retrieval_evaluation_w2_rank_supervisor.py",
    "tools/retrieval_evaluation_w2_setup.py",
    "tools/retrieval_evaluation_w2_store_roles.py",
    "tools/retrieval_evaluation_w2_stale_controls.py",
    "tools/retrieval_evaluation_w2_grade_exit.py",
    "tools/retrieval_evaluation_w2_grade_release.py",
    "tools/retrieval_evaluation_w2_grade_role.py",
    "tools/retrieval_evaluation_w2_heldout_grade.py",
    "tools/retrieval_evaluation_w2_view_witness.py",
    "tools/retrieval_evaluation_w2_view_probes.py",
    "tools/retrieval_evaluation_w2_custody_main.py",
    "tools/retrieval_evaluation_w2_custody_approvals.py",
    "tools/retrieval_evaluation_w2_custody_io.py",
    "tools/retrieval_evaluation_w2_custody_build.py",
    "tools/retrieval_evaluation_w2_custody_rank.py",
    "tools/retrieval_evaluation_w2_custody_grade.py",
    "tools/retrieval_evaluation_w2_rank_routes.py",
    "tools/retrieval_evaluation_w2_rank_role_live.py",
    "tools/retrieval_evaluation_w2_cell_probe.py",
    "tools/retrieval_evaluation_w2_reachability.py",
    "tools/retrieval_evaluation_w2_reach_sql.py",
    "tools/retrieval_evaluation_w2_cell_feasibility.py",
    "tools/retrieval_evaluation_w2_reselect.py",
    "tools/retrieval_evaluation_w2_query_paths.py",
    "tools/retrieval_evaluation_w2_route_sql.py",
    "tools/retrieval_evaluation_w2_route_reach.py",
    "tools/retrieval_evaluation_w2_cell_record.py",
    "tools/retrieval_evaluation_w2_seal_cells.py",
    "tools/retrieval_evaluation_w2_reach_diagnosis.py",
    "tools/retrieval_evaluation_w2_replacement.py",
    "tools/retrieval_evaluation_w2_replacement_pool.py",
    "tools/retrieval_evaluation_w2_replacement_screen.py",
    "tools/retrieval_evaluation_w2_replacement_lint.py",
    "tools/retrieval_evaluation_w2_replacement_echo.py",
    "tools/retrieval_evaluation_w2_replacement_sources.py",
    "tools/retrieval_evaluation_w2_replacement_council.py",
    "tools/retrieval_evaluation_w2_replacement_probe.py",
    "tools/retrieval_evaluation_w2_replacement_probe_inputs.py",
    "tools/retrieval_evaluation_w2_replacement_receipt.py",
    "tools/retrieval_evaluation_w2_supplement_compose.py",
    "tools/retrieval_evaluation_matched_custody_supplement.py",
    "tools/retrieval_evaluation_w2_seal_supplement.py",
    "tools/retrieval_evaluation_w2_replacement_comparison.py",
)
COHORT_MODULES = (
    "tools/retrieval_evaluation_w2_cohort.py", "tools/retrieval_evaluation_w2_cohort_rows.py",
    "tools/retrieval_evaluation_w2_cohort_tasks.py",
    "tools/retrieval_evaluation_w2_seal_inputs.py", "tools/retrieval_evaluation_w2_seal_records.py",
    "tools/retrieval_evaluation_matched_binding.py", "tools/retrieval_evaluation_matched_custody.py",
    "tools/retrieval_evaluation_mixed_request_projection.py",
    "tools/retrieval_evaluation_matched_custody_supplement.py", "tools/retrieval_evaluation_w2_seal_supplement.py",
)
TEST_SUPPORT = "src/test/support/python/"
RANK_MODULES = (
    "tools/retrieval_evaluation_w2_rank_engine.py", "tools/retrieval_evaluation_w2_rank_adapters.py",
    "tools/retrieval_evaluation_mixed_ranking.py", "tools/retrieval_evaluation_mixed_request_projection.py",
    "tools/retrieval_evaluation_mixed_native_delivery.py",
)
LAUNCH_MODULES = (
    "tools/retrieval_evaluation_w2_rank_launch.py", "tools/retrieval_evaluation_w2_rank_exit.py",
    "tools/retrieval_evaluation_w2_rank_inputs.py", "tools/retrieval_evaluation_w2_rank_supervisor.py",
    "tools/retrieval_evaluation_w2_rank_role.py", "tools/retrieval_evaluation_w2_rank_engine.py",
    "tools/retrieval_evaluation_w2_seal_inputs.py",
)
GRADE_MODULES = (
    "tools/retrieval_evaluation_w2_heldout_grade.py", "tools/retrieval_evaluation_w2_grade_release.py",
    "tools/retrieval_evaluation_w2_grade_role.py", "tools/retrieval_evaluation_w2_grade_exit.py",
    "tools/retrieval_evaluation_matched_grade.py", "tools/retrieval_evaluation_matched_acceptance.py",
    "tools/retrieval_evaluation_w2_rank_exit.py", "tools/retrieval_evaluation_w2_rank_supervisor.py",
)
CUSTODY_MODULES = (
    "tools/retrieval_evaluation_w2_custody_main.py", "tools/retrieval_evaluation_w2_custody_approvals.py",
    "tools/retrieval_evaluation_w2_custody_io.py", "tools/retrieval_evaluation_w2_custody_build.py",
    "tools/retrieval_evaluation_w2_custody_rank.py", "tools/retrieval_evaluation_w2_custody_grade.py",
    "tools/retrieval_evaluation_w2_rank_role_live.py", "tools/retrieval_evaluation_w2_rank_routes.py",
    "tools/retrieval_evaluation_w2_rank_role.py", "tools/retrieval_evaluation_mixed_native_worker.py",
)
SUPPLEMENT_MODULES = (
    "tools/retrieval_evaluation_w2_replacement.py", "tools/retrieval_evaluation_w2_replacement_pool.py",
    "tools/retrieval_evaluation_w2_replacement_screen.py", "tools/retrieval_evaluation_w2_replacement_lint.py",
    "tools/retrieval_evaluation_views.py", "tools/retrieval_evaluation_w2_cohort_tasks.py",
    "tools/retrieval_evaluation_w2_replacement_receipt.py", "tools/retrieval_evaluation_w2_replacement_echo.py",
    "tools/retrieval_evaluation_w2_replacement_sources.py", "tools/retrieval_evaluation_w2_replacement_council.py",
    "tools/retrieval_evaluation_w2_supplement_compose.py",
    "tools/retrieval_evaluation_w2_replacement_comparison.py",
)


def _write(root: Path, relative: str, data: bytes) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _required_paths() -> tuple[str, ...]:
    """The literal ``required`` tuple of ``candidate_source_files``, read from its source."""
    tree = ast.parse((REPO / NEW_MODULES[0]).read_bytes())
    function = next(node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "candidate_source_files")
    assignment = next(node for node in function.body if isinstance(node, ast.Assign)
                      and [target.id for target in node.targets if isinstance(target, ast.Name)] == ["required"])
    return ast.literal_eval(assignment.value)


def test_the_registry_and_roots_are_pinned() -> None:
    assert w2.W2_ROOTS == ("tools", "src/main/python", "src/test/support/python")
    assert w2.W2_ENTRIES == (
        "retrieval_evaluation_w2_closure",
        "retrieval_evaluation_w2_cohort",
        "retrieval_evaluation_w2_council_intake",
        "retrieval_evaluation_w2_selection",
        "retrieval_evaluation_w2_source_attestation",
        "retrieval_evaluation_w2_rank_engine",
        "retrieval_evaluation_w2_rank_launch",
        "retrieval_evaluation_w2_setup",
        "retrieval_evaluation_w2_stale_controls",
        "retrieval_evaluation_w2_heldout_grade",
        "retrieval_evaluation_w2_view_witness",
        "retrieval_evaluation_w2_custody_main",
        "retrieval_evaluation_w2_rank_role_live",
        "retrieval_evaluation_w2_cell_probe",
        "retrieval_evaluation_w2_reachability",
        "retrieval_evaluation_w2_cell_feasibility",
        "retrieval_evaluation_w2_reselect",
        "retrieval_evaluation_w2_query_paths",
        "retrieval_evaluation_w2_route_sql",
        "retrieval_evaluation_w2_route_reach",
        "retrieval_evaluation_w2_cell_record",
        "retrieval_evaluation_w2_seal_cells",
        "retrieval_evaluation_w2_reach_diagnosis",
        "retrieval_evaluation_w2_custody_cells",
        "retrieval_evaluation_w2_replacement",
        "retrieval_evaluation_w2_replacement_probe",
        "retrieval_evaluation_w2_replacement_probe_inputs",
        "retrieval_evaluation_w2_replacement_receipt",
    )
    assert len(set(w2.W2_ENTRIES)) == len(w2.W2_ENTRIES)
    resolver = ModuleResolver(REPO, w2.W2_ROOTS)
    for entry in w2.W2_ENTRIES:
        path = resolver.file(entry)
        assert path is not None and path.parent == REPO / "tools"
        assert path.name.startswith("retrieval_evaluation_w2_") and path.suffix == ".py"


def test_the_new_modules_import_no_test_support_and_use_no_assert() -> None:
    for relative in NEW_MODULES:
        raw = (REPO / relative).read_bytes()
        module = Path(relative).stem
        names = set(import_names(raw, module, False))
        assert names and not any(name.split(".")[0] == "common_lore_index_test_support" for name in names)
        assert not any(isinstance(node, ast.Assert) for node in ast.walk(ast.parse(raw)))


def test_no_module_reachable_from_the_entries_resolves_under_test_support() -> None:
    files = w2.entry_closure(REPO)
    assert {"tools/retrieval_evaluation_w2_closure.py", "tools/retrieval_evaluation_source_closure.py",
            "tools/retrieval_evaluation_w2_council_intake.py", "tools/retrieval_evaluation_w2_source_attestation.py",
            "tools/retrieval_evaluation_w2_source_screen.py", "tools/retrieval_evaluation_w2_bounded_cli.py",
            "tools/retrieval_supplement_primitives.py", "tools/retrieval_evaluation_w2_selection.py",
            *COHORT_MODULES} <= set(files)
    assert not any(name.startswith(TEST_SUPPORT) for name in files)


def test_the_rank_engine_entry_reaches_the_mixed_ranking_and_the_ported_drafts() -> None:
    files = w2.entry_closure(REPO)
    assert set(RANK_MODULES) <= set(files)
    assert not any(name.startswith(TEST_SUPPORT) for name in files)


def test_the_rank_launch_entry_reaches_the_schemas_inputs_supervisor_and_role() -> None:
    files = w2.entry_closure(REPO)
    assert set(LAUNCH_MODULES) <= set(files)
    assert not any(name.startswith(TEST_SUPPORT) for name in files)


def test_the_heldout_grade_entry_reaches_the_release_role_schemas_grade_and_acceptance() -> None:
    files = w2.entry_closure(REPO)
    assert set(GRADE_MODULES) <= set(files)
    assert not any(name.startswith(TEST_SUPPORT) for name in files)


def test_the_custody_entries_reach_every_step_the_live_routes_and_the_native_worker() -> None:
    files = w2.entry_closure(REPO)
    assert set(CUSTODY_MODULES) <= set(files)
    assert not any(name.startswith(TEST_SUPPORT) for name in files)


def test_the_supplement_entry_reaches_its_producers_lint_and_the_views_rule() -> None:
    files = w2.entry_closure(REPO)
    assert set(SUPPLEMENT_MODULES) <= set(files)
    assert not any(name.startswith(TEST_SUPPORT) for name in files)


def test_an_entry_that_reaches_test_support_is_refused(tmp_path: Path, monkeypatch) -> None:
    repo = tmp_path.resolve()
    _write(repo, "src/main/python/w2probe_main/__init__.py", b"")
    _write(repo, "src/main/python/w2probe_main/helper.py", b"VALUE = 1\n")
    _write(repo, "src/test/support/python/common_lore_index_test_support/__init__.py", b"")
    _write(repo, "src/test/support/python/common_lore_index_test_support/generated.py", b"VALUE = 2\n")
    _write(repo, "tools/retrieval_evaluation_w2_clean.py", b"from w2probe_main.helper import VALUE\n")
    _write(repo, "tools/retrieval_evaluation_w2_inner.py",
           b"def late():\n    import common_lore_index_test_support.generated\n")
    _write(repo, "tools/retrieval_evaluation_w2_leaky.py", b"import retrieval_evaluation_w2_inner\n")
    monkeypatch.setattr(w2, "W2_ENTRIES", ("retrieval_evaluation_w2_clean",))
    assert set(w2.entry_closure(repo)) == {
        "tools/retrieval_evaluation_w2_clean.py", "src/main/python/w2probe_main/__init__.py",
        "src/main/python/w2probe_main/helper.py"}
    monkeypatch.setattr(w2, "W2_ENTRIES", ("retrieval_evaluation_w2_clean", "retrieval_evaluation_w2_leaky"))
    with pytest.raises(ValueError, match="^w2_closure_test_support$"):
        w2.entry_closure(repo)
    monkeypatch.setattr(w2, "candidate_source_files", lambda _repo: {})
    with pytest.raises(ValueError, match="^w2_closure_test_support$"):
        w2.matched_closure(repo)


def test_a_fresh_interpreter_import_of_each_entry_loads_only_matched_closure_members(tmp_path: Path) -> None:
    stdlib = {Path(sysconfig.get_path(key)).resolve() for key in ("stdlib", "platstdlib")}
    matched = set(w2.matched_closure(REPO))
    seen: set[str] = set()
    for entry in w2.W2_ENTRIES:
        program = (
            "import json, sys\n"
            f"sys.path[:0] = {[str(REPO / root) for root in w2.W2_ROOTS]!r}\n"
            f"__import__({entry!r})\n"
            "print(json.dumps({'names': sorted(sys.modules), 'files': sorted({m.__file__ for m in"
            " list(sys.modules.values()) if isinstance(getattr(m, '__file__', None), str)})}))\n"
        )
        # One isolated interpreter per entry, with no site import and an empty environment: no inherited PYTHONPATH,
        # user site, .pth hooks or site-packages, so only the explicit roots and the standard library are importable.
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", program], env={}, cwd=tmp_path,
                                capture_output=True, check=True, timeout=120)
        loaded = json.loads(result.stdout)
        files = {Path(name).resolve() for name in loaded["files"]}
        foreign = sorted(str(path) for path in files
                         if not path.is_relative_to(REPO) and not any(path.is_relative_to(root) for root in stdlib))
        assert foreign == []
        repository = {path.relative_to(REPO).as_posix() for path in files if path.is_relative_to(REPO)}
        assert repository <= matched
        assert not any(name.split(".")[0] == "common_lore_index_test_support" for name in loaded["names"])
        seen |= repository
    assert {"tools/retrieval_evaluation_w2_closure.py", "tools/w5_static_import_closure.py",
            "tools/retrieval_evaluation_w2_council_intake.py", "tools/retrieval_evaluation_w2_source_attestation.py",
            "tools/retrieval_evaluation_w2_source_screen.py", "tools/retrieval_evaluation_w2_bounded_cli.py",
            "tools/retrieval_supplement_primitives.py", "tools/retrieval_evaluation_w2_selection.py",
            *COHORT_MODULES} <= seen


def test_the_harness_keeps_the_moved_candidate_source_functions() -> None:
    for module in (admission, harness):
        assert module.candidate_source_files is source_closure.candidate_source_files
        assert module.source_digests is source_closure.source_digests
    assert w2.candidate_source_files is source_closure.candidate_source_files


def test_candidate_source_files_snapshots_required_files_and_globs_on_a_generated_repo(tmp_path: Path) -> None:
    repo = tmp_path.resolve()
    required = _required_paths()
    assert required[0] == "src/main/python/common_lore_index/retrieval" and len(set(required)) == len(required)
    (repo / required[0]).mkdir(parents=True)
    for relative in required[1:]:
        _write(repo, relative, f"generated {relative}\n".encode())
    hits = (
        "src/main/python/common_lore_index/retrieval/generated_a.py",
        "src/main/python/common_lore_index/storage/lexical_generated.py",
        "src/main/python/common_lore_index/storage/postgres_navigation_generated.py",
        "src/main/python/common_lore_index/ops/lexical_generated.py",
        "tools/retrieval_evaluation_generated.py",
        "tools/retrieval_evaluationx.py",
    )
    misses = (
        "src/main/python/common_lore_index/retrieval/nested/generated.py",
        "src/main/python/common_lore_index/retrieval/generated.txt",
        "src/main/python/common_lore_index/storage/generated.py",
        "src/main/python/common_lore_index/storage/lexical_generated.txt",
        "src/main/python/common_lore_index/ops/generated_lexical.py",
        "tools/retrieval_other_generated.py",
        "tools/nested/retrieval_evaluation_generated.py",
    )
    for relative in hits + misses:
        _write(repo, relative, f"generated {relative}\n".encode())
    files = source_closure.candidate_source_files(repo)
    assert set(files) == set(required[1:]) | set(hits)
    assert all(data == f"generated {name}\n".encode() for name, data in files.items())
    assert list(files) == [path.relative_to(repo).as_posix() for path in sorted(repo / name for name in files)]
    assert admission.candidate_source_files(repo) == files
    (repo / required[1]).unlink()
    with pytest.raises(FileNotFoundError, match=f"^required candidate closure file missing: {required[1]}$"):
        source_closure.candidate_source_files(repo)


def test_source_digests_are_prefixed_sha256_hex() -> None:
    files = {"b.py": b"generated b\n", "a.py": b""}
    assert source_closure.source_digests(files) == {
        "b.py": "sha256:" + hashlib.sha256(b"generated b\n").hexdigest(),
        "a.py": "sha256:" + hashlib.sha256(b"").hexdigest()}


def test_the_matched_closure_is_the_sorted_union_and_contains_the_w5_walker() -> None:
    candidate = source_closure.candidate_source_files(REPO)
    entries = w2.entry_closure(REPO)
    matched = w2.matched_closure(REPO)
    assert set(matched) == set(candidate) | set(entries)
    assert all(matched[name] == raw for name, raw in (candidate | entries).items())
    assert list(matched) == sorted(matched)
    assert {"tools/w5_static_import_closure.py", "tools/retrieval_w5_matched_inputs.py",
            "tools/retrieval_evaluation_w2_closure.py", "tools/retrieval_evaluation_source_closure.py",
            "tools/retrieval_evaluation_admission.py"} <= set(matched)


def test_a_member_with_conflicting_bytes_is_refused(monkeypatch) -> None:
    entries = w2.entry_closure(REPO)
    altered = {"tools/retrieval_evaluation_w2_closure.py":
               entries["tools/retrieval_evaluation_w2_closure.py"] + b"# generated drift\n"}
    monkeypatch.setattr(w2, "candidate_source_files", lambda _repo: altered)
    with pytest.raises(ValueError, match="^w2_closure_member_conflict$"):
        w2.matched_closure(REPO)
