"""W5 recovery R5a: the fusion-projection-gap and zero-entry disclosures and the exclusion join (spec section 5.3).

The join is exercised with real admission outcomes on the public-text fixture: an exclusion recorded for an admitted
pair, built exactly as ``retrieval_public_text_descriptors.py:357`` builds it, and exclusions that
``admit_document_pair`` records before admission (gate G2) and at gate G4. The disclosures are then measured on the
generated matched cohort, where they must be counted without raising a condition or moving ``C`` or the digest.
"""

import ast
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5, ready_fit, synthetic_policy
from common_lore_index_test_support.w5_public_text_artifacts import SyntheticStudy
import retrieval_w5_matched_floor as floor
import w5_preflight_diagnostic_requests as requests
import w5_rank_public_text_readback as readback
from retrieval_public_text_admission import AdmittedPair, admit_document_pair
from retrieval_public_text_contracts import (
    ARTIFACT_NOT_IN_MANIFEST, PROJECTION_RECORD_MISSING, SELECTED_EVIDENCE_MISSING, PairExclusion, SpanRow,
)
from retrieval_semantic_generator_kernel import SemanticMode, SemanticText
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_publications import MatchedPublications, bind_matched_publications, full_policy_digest
from w5_preflight_diagnostic_disclosure import exclusion_category, exclusion_files
from w5_preflight_diagnostic_measurement import measure
from w5_preflight_diagnostic_requests import MeasuredText, SplitRequests

_PLAN = "a" * 64


def _admission(tmp_path: Path) -> tuple[SyntheticStudy, Any, dict, dict]:
    study = SyntheticStudy(tmp_path)
    projection_inputs = study.cell.current.projection_inputs
    assert projection_inputs is not None
    manifest = projection_inputs.manifest
    bindings = {binding.binding_id: binding for binding in manifest.bindings}
    entries = {(entry.binding_id, entry.source_relative_path): entry for entry in manifest.entries}
    (representation,) = study.representations().verified_entries
    return study, representation, bindings, entries


def _stub_pair(binding: str, paths: tuple[str, ...]) -> Any:
    files = tuple(SimpleNamespace(binding="core", path=path) for path in paths)
    return SimpleNamespace(inputs=SimpleNamespace(files=files), binding_ids={"core": binding})


def test_the_join_maps_admitted_and_pre_admission_exclusions_to_the_selected_file(tmp_path: Path) -> None:
    study, representation, bindings, entries = _admission(tmp_path)
    admit: dict[str, Any] = dict(policy=study.policy, entries_by_key=entries, run_id=study.pin.run_id,
                                 private_markers=study.scope.markers)
    admitted = admit_document_pair(representation, bindings_by_id=bindings, rows=study.rows, **admit)
    assert isinstance(admitted, AdmittedPair)
    # As retrieval_public_text_descriptors.py:357 records it for an admitted pair.
    recorded = PairExclusion(admitted.representation.canonical_key, admitted.entry.binding_id, PROJECTION_RECORD_MISSING)
    early = admit_document_pair(representation, bindings_by_id={}, rows=study.rows, **admit)       # gate G2
    unselectable = admit_document_pair(representation, bindings_by_id=bindings, rows=(), **admit)  # gate G4
    assert isinstance(early, PairExclusion) and early.reason == ARTIFACT_NOT_IN_MANIFEST
    assert isinstance(unselectable, PairExclusion) and unselectable.reason == SELECTED_EVIDENCE_MISSING
    text = MeasuredText((representation,), study.rows, study.pin.run_id)
    pair = _stub_pair(study.core, (admitted.source_relative_path, "pkg/other.py"))
    joined = exclusion_files(pair, (recorded, early), text)
    expected = frozenset({("core", admitted.source_relative_path)})
    assert joined == {recorded: expected, early: expected}
    # G4: the span rows the preparation read hold no selectable row, so no path exists and the exclusion covers none.
    assert exclusion_files(pair, (unselectable,), MeasuredText((representation,), (), study.pin.run_id)) == {
        unselectable: frozenset()}
    # Outside the universe, or in a binding the pair does not hold, the exclusion covers no file.
    assert exclusion_files(_stub_pair(study.core, ("pkg/other.py",)), (recorded,), text) == {recorded: frozenset()}
    assert exclusion_files(_stub_pair("bind1:" + "9" * 64, (admitted.source_relative_path,)), (recorded,), text) \
        == {recorded: frozenset()}


def test_an_exclusion_that_maps_to_several_files_covers_each() -> None:
    """Real reports hold one representation per (key, binding); the join still covers every file it reaches."""
    binding = "bind1:" + "1" * 64
    reps = tuple(SimpleNamespace(canonical_key="k", source_binding_id=binding, evidence_keys=frozenset({f"ev{i}"}))
                 for i in (1, 2))
    rows = tuple(SpanRow("k", f"ev{i}", 1, 1, f"core/{name}", {"binding_id": binding, "source_relative_path": name},
                         "defined_by", 1, 2) for i, name in ((1, "a.py"), (2, "b.py")))
    exclusion = PairExclusion("k", binding, PROJECTION_RECORD_MISSING)
    joined = exclusion_files(_stub_pair(binding, ("a.py", "b.py", "c.py")), (exclusion,), MeasuredText(reps, rows, 1))
    assert joined == {exclusion: frozenset({("core", "a.py"), ("core", "b.py")})}


def test_exclusion_categories_are_closed() -> None:
    assert exclusion_category(PROJECTION_RECORD_MISSING) == PROJECTION_RECORD_MISSING
    assert exclusion_category("public_text_pre_open_excluded:binding_not_selected") == "public_text_pre_open_excluded"
    with pytest.raises(ValueError, match="w5_diagnostic_exclusion_reason$"):
        exclusion_category("generated_unlisted:reason")


class _Postgres:
    config = object()
    publication = SimpleNamespace(graph_id="graph-generated")

    def admits_lexical(self, request: Any) -> bool:
        return True


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> None:
    from common_lore_index.retrieval.lexical_envelopes import LexicalScopeResolution
    from common_lore_index.retrieval.query_contracts import QueryScope

    def resolve(*, graph_id: str, lexical_policy: Any, request: Any) -> Any:
        scope = QueryScope(graph_id=graph_id, backend="postgresql",
                           selected_binding_ids=request.selected_binding_ids).validate()
        selected = request.selected_binding_ids
        return LexicalScopeResolution(scope, request.resolved_requested_mode(), request.effective_query_mode(),
                                      selected, selected, (), None)
    monkeypatch.setattr(floor, "resolve_ops_graph", lambda config, graph_id: SimpleNamespace(id=graph_id))
    monkeypatch.setattr(floor, "build_lexical_generation_policy", lambda graph: ("policy", graph.id))
    monkeypatch.setattr(floor, "resolve_lexical_query_scope", resolve)


def _pair(tmp_path: Path, entries: dict[int, int]) -> MatchedPublications:
    pair, _, _, captures, _, _ = bind_synthetic_w5(tmp_path)
    rows = list(captures[1].files)
    for index, count in entries.items():
        rows[index] = replace(rows[index], lexical_entries=count)
    captures[1] = replace(captures[1], files=tuple(rows))
    policy, _ = synthetic_policy()
    return bind_matched_publications(
        pair.inputs, sqlite=pair.sqlite, postgres=pair.postgres, sqlite_policy=policy, postgres_policy=policy,
        expected_policy_sha256=full_policy_digest(policy),
        read_sqlite_capture=lambda: captures[0], read_postgres_capture=lambda: captures[1],
    )


def _measure(pair: MatchedPublications, fit: Any, exclusions: tuple = (), text: MeasuredText | None = None) -> dict:
    postgres = _Postgres()
    readiness = MatchedBaselineReadiness(pair, None, postgres, Path("/generated/git"), (1, 2, 3, 4),  # type: ignore[arg-type]
                                         MappingProxyType(dict(ready_fit(pair).reachable_baselines)))
    object.__setattr__(readiness, "_issued_identity", id(readiness))
    queries = tuple(SemanticText(f"query:matched-{ordinal:02}", "generated clue", SemanticMode.QUERY)
                    for ordinal in sorted(floor.census(pair).queries))
    split = SplitRequests(b"{}", b"{}", (), queries, True)
    return measure(pair, fit, baseline_readiness=readiness, postgres=postgres, plan_sha256=_PLAN, requests=split,
                   preparation=SimpleNamespace(exclusions=exclusions),  # type: ignore[arg-type]
                   text=text or MeasuredText((), (), 1))


def _gap_join(pair: MatchedPublications, indexes: tuple[int, ...]) -> tuple[tuple[PairExclusion, ...], MeasuredText]:
    """One exclusion per indexed file, joined to it through admission's own span-row selection."""
    reps, rows, exclusions = [], [], []
    for index in indexes:
        file = pair.inputs.files[index]
        binding = pair.binding_ids[file.binding]
        key = f"python.function:generated.n{index}"
        reps.append(SimpleNamespace(canonical_key=key, source_binding_id=binding, evidence_keys=frozenset({"ev"})))
        rows.append(SpanRow(key, "ev", 1, 1, file.path, {"binding_id": binding, "source_relative_path": file.path},
                            "defined_by", 1, 2))
        exclusions.append(PairExclusion(key, binding, PROJECTION_RECORD_MISSING))
    return tuple(exclusions), MeasuredText(tuple(reps), tuple(rows), 1)


def _without(pair: MatchedPublications, gaps: tuple[int, ...]) -> Any:
    keys = [(file.binding, file.path) for file in pair.inputs.files]
    fit = ready_fit(pair)
    return replace(fit, document_tokens={key: () if keys.index(key) in gaps else value
                                         for key, value in fit.document_tokens.items()})


def _c(result: dict) -> tuple:
    return (tuple(sorted(name for name, entry in result["conditions"].items() if entry["held"])),
            result["p_old"]["verdict"] == "ready")


@pytest.mark.parametrize("covered", ((0,), ()))
def test_a_gap_file_is_counted_covered_or_not_and_moves_nothing(tmp_path: Path, service: None, covered: tuple) -> None:
    pair = _pair(tmp_path, {})
    exclusions, text = _gap_join(pair, covered)
    baseline = _measure(pair, ready_fit(pair))
    result = _measure(pair, _without(pair, (0,)), exclusions, text)
    disclosures = result["disclosures"]
    assert (disclosures["gap"], disclosures["gap_covered"]) == (1, len(covered))
    assert disclosures["lexical_table"]["one"] == {"with_fit": 23, "without_fit": 1}
    assert disclosures["exclusions"]["public_text_projection_record_missing"] == len(covered)
    assert _c(result)[0] == () and result["conditions"]["F1_eligible_files"] == {"held": False, "count": 1}
    # C is unchanged by the join: the classification and digest do not depend on the exclusions.
    assert _measure(pair, _without(pair, (0,)))["measurement_sha256"] == result["measurement_sha256"]
    assert _c(_measure(pair, _without(pair, (0,)))) == _c(result)
    assert baseline["disclosures"]["gap"] == 0


def test_file_less_g4_exclusions_are_disclosed_and_move_nothing(tmp_path: Path, service: None) -> None:
    """R5a ruling 2 (R5b2): a G4 exclusion the join maps to no file is counted in ``g4_fileless``, not in ``gap_covered``;
    a G4 exclusion that the join does map to a file is not file-less."""
    pair = _pair(tmp_path, {})
    mapped, text = _gap_join(pair, (0,))
    mapped_g4 = PairExclusion(mapped[0].canonical_key, mapped[0].source_binding_id, SELECTED_EVIDENCE_MISSING)
    fileless = tuple(PairExclusion(f"python.function:generated.g4n{i}", mapped[0].source_binding_id,
                                   SELECTED_EVIDENCE_MISSING) for i in (1, 2))
    fit = _without(pair, (0,))
    result = _measure(pair, fit, (mapped_g4, *fileless), text)
    disclosures = result["disclosures"]
    assert disclosures["exclusions"][SELECTED_EVIDENCE_MISSING] == 3 and disclosures["g4_fileless"] == 2
    assert (disclosures["gap"], disclosures["gap_covered"]) == (1, 1)
    assert _measure(pair, fit)["disclosures"]["g4_fileless"] == 0
    assert _c(result) == _c(_measure(pair, fit))
    assert result["measurement_sha256"] == _measure(pair, fit)["measurement_sha256"]


@pytest.mark.parametrize("measured", (True, False))
def test_a_zero_entry_file_is_counted_measured_or_not_and_moves_nothing(
    tmp_path: Path, service: None, measured: bool,
) -> None:
    pair = _pair(tmp_path, {0: 0})
    fit = ready_fit(pair) if measured else _without(pair, (0,))
    result = _measure(pair, fit)
    disclosures = result["disclosures"]
    assert (disclosures["zero_entry_measured"], disclosures["zero_entry_unmeasured"]) == (int(measured), int(not measured))
    assert disclosures["gap"] == 0 and _c(result)[0] == ()
    # The 43d6659c predicate rejected every zero-entry file (clause 4); C does not (spec section 4.2, T6).
    assert result["p_old"]["verdict"] == "below_floor" and result["p_old"]["clauses"][3] is True


def _function(path: Path, name: str) -> ast.FunctionDef:
    return next(node for node in ast.walk(ast.parse(path.read_text()))
                if isinstance(node, ast.FunctionDef) and node.name == name)


def test_measured_public_text_differs_from_the_rank_text_read_only_in_its_reader_and_return() -> None:
    original = _function(Path(readback.__file__), "prepare_rank_public_text")
    measured = _function(Path(requests.__file__), "measured_public_text")
    assert ast.dump(original.args) == ast.dump(measured.args)
    shared = original.body[1:-1]
    assert [ast.dump(node) for node in measured.body[1:1 + len(shared)]] == [ast.dump(node) for node in shared]
    (call,) = [node.value for node in original.body[-1:] if isinstance(node, ast.Return)]
    prepared = next(node.value for node in measured.body if isinstance(node, ast.Assign)
                    and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "preparation")
    assert isinstance(call, ast.Call) and isinstance(prepared, ast.Call)
    assert ast.dump(call.func) == ast.dump(prepared.func)
    before = {item.arg: ast.dump(item.value) for item in call.keywords}
    after = {item.arg: ast.dump(item.value) for item in prepared.keywords}
    assert set(before) == set(after) and {name for name in before if before[name] != after[name]} == {
        "read_representations"}
    keeping = next(node.value for node in measured.body if isinstance(node, ast.Assign)
                   and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "read_representations")
    assert isinstance(keeping, ast.Call) and ast.dump(keeping.args[1]) == before["read_representations"]
