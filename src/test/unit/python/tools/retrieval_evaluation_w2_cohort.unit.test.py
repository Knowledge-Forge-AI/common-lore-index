"""Prove the W2-BUILD-5 catalog step: the inventory-to-catalog mapping, its pins and the bounded ``catalog`` CLI.

The world is ``common_lore_index_test_support.w2_cohort_world``. These tests pin the task-ID rule and the mapping
from a selected row's ``task`` object, refuse a per-arm plan conflict in both forms, a gold locator outside its
record, on another path or on an unselected binding, and a wrong generation census, recompute reduce, select and the
projection receipt, and refuse a council pair-file digest other than the pin before anything is written. The CLI
writes mode-0600 outputs exclusively and prints only digests, counts, the commit and the tree.
"""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_cohort_world import CLOSURE, COMMIT, TREE, CohortWorld, cohort_rows
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from common_lore_index_test_support.w2_selection_world import SECRET_MARKERS
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_mixed_policy import binding_id_for_alias
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_supplement_primitives import SupplementError

NATIVE = "native_tools_baseline"


@pytest.fixture
def cw(tmp_path: Path, monkeypatch: Any) -> CohortWorld:
    world = CohortWorld(tmp_path.resolve())
    world.pin(monkeypatch)
    return world


def _edited(root: Path, monkeypatch: Any, edit: Callable[[dict[str, Any]], None], slot: int = 1) -> CohortWorld:
    """A world under ``root`` whose two rows in ``slot`` are changed by ``edit``, so the selected row changes."""
    rows = cohort_rows()
    for row in rows:
        if row["slot"] == slot:
            edit(row)
    root.mkdir(parents=True)
    world = CohortWorld(root, rows)
    world.pin(monkeypatch)
    return world


def test_the_catalog_maps_the_selected_rows_under_the_task_id_rule(cw: CohortWorld) -> None:
    raw, receipt, checkout = cohort.build_catalog(cw.catalog_documents())
    catalog = json.loads(raw)
    assert raw == canon(catalog) and catalog["schema"] == "cloe-w2-matched-heldout-catalog-v1"
    selected = json.loads(cw.documents["selection"])["selected"]
    rows = {sha_row: row for sha_row, row in ((cw.sw.commitment(index), row) for index, row in enumerate(cw.rows))}
    allocation = json.loads(cw.documents["allocation"])["planned_cases"]
    for slot, (task, commitment, case) in enumerate(zip(catalog["tasks"], selected, allocation, strict=True), start=1):
        source = rows[commitment]["task"]
        assert task["task_id"] == f"w2-matched-{slot:02d}" and task["split"] == "held_out"
        assert (task["family"], task["generation"]) == (case["family"], case["generation"])
        assert task["selected_bindings"] == rows[commitment]["selected_bindings"]
        assert task["comparator_exposure"] == dict(cohort.binding._EXPOSURES)
        assert task["permitted_query_plan"] == {key: value for plan in source["plans"].values()
                                                for key, value in plan.items()}
        for field in ("question", "graph_id", "requested_mode", "intended_match_surface", "comparability_stratum",
                      "gold_targets", "expected_capability_state", "expected_refusal_code", "grading_rule"):
            assert task[field] == source[field]
    assert json.loads(receipt) == {
        "schema": "cloe-w2-matched-step-receipt-v1", "step": "catalog", "commit": COMMIT, "tree": TREE,
        "closure_sha256": sha(canon(CLOSURE)), "outputs": {
            "pair_ledger_sha256": sha(cw.documents["pair_ledger"]),
            "overlap_receipt_sha256": sha(cw.documents["overlap"]), "selection_sha256": sha(cw.documents["selection"]),
            "source_projection_sha256": sha(cw.documents["projection"]), "catalog_sha256": sha(raw)}}
    assert (checkout.commit, checkout.tree, checkout.closure) == (COMMIT, TREE, CLOSURE)


def _conflict_value(row: dict[str, Any]) -> None:
    plans = row["task"]["plans"]
    plans[NATIVE]["query"] = plans[NATIVE]["query"] + "-other"


def _conflict_restriction(row: dict[str, Any]) -> None:
    plans = row["task"]["plans"]
    plans["postgres_native_fts:postgresql"]["limit"] = 5


@pytest.mark.parametrize("edit", [_conflict_value, _conflict_restriction])
def test_a_per_arm_plan_conflict_is_refused(tmp_path: Path, monkeypatch: Any,
                                            edit: Callable[[dict[str, Any]], None]) -> None:
    world = _edited(tmp_path / "edited", monkeypatch, edit)
    refused("w2_catalog:plan_conflict", lambda: cohort.build_catalog(world.catalog_documents()))


def test_a_plan_outside_its_arm_keys_or_arms_is_refused(tmp_path: Path, monkeypatch: Any) -> None:
    def extra(row: dict[str, Any]) -> None:
        row["task"]["plans"]["postgres_native_fts:postgresql"]["fixed_strings"] = True

    world = _edited(tmp_path / "edited", monkeypatch, extra)
    refused("w2_catalog:plan_fields", lambda: cohort.build_catalog(world.catalog_documents()))


def _gold(field: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def edit(row: dict[str, Any]) -> None:
        for gold in row["task"]["gold_targets"]:
            gold["locator"][field] = value
    return edit


@pytest.mark.parametrize("edit", [
    _gold("start_line", 2), _gold("end_line", 3), _gold("source_relative_path", "fixture/other/companion.txt"),
    _gold("binding_id", binding_id_for_alias("feeds")), _gold("binding_id", "bind1:generated-unknown"),
])
def test_a_gold_locator_outside_its_source_is_refused(tmp_path: Path, monkeypatch: Any,
                                                      edit: Callable[[dict[str, Any]], None]) -> None:
    world = _edited(tmp_path / "edited", monkeypatch, edit)
    refused("w2_catalog:gold_range", lambda: cohort.build_catalog(world.catalog_documents()))


def test_a_gold_locator_on_an_unselected_binding_is_refused(tmp_path: Path, monkeypatch: Any) -> None:
    def edit(row: dict[str, Any]) -> None:
        row["selected_bindings"] = ["core"]

    world = _edited(tmp_path / "edited", monkeypatch, edit)
    refused("w2_catalog:gold_range", lambda: cohort.build_catalog(world.catalog_documents()))


def test_a_wrong_generation_census_is_refused(tmp_path: Path, monkeypatch: Any) -> None:
    def generation(row: dict[str, Any]) -> None:
        row["task"]["generation"] = 3 - row["task"]["generation"]

    world = _edited(tmp_path / "edited", monkeypatch, generation)
    refused("w2_catalog:generation_census", lambda: cohort.build_catalog(world.catalog_documents()))

    def family(row: dict[str, Any]) -> None:
        row["task"]["family"] = "direct_location_zero_graph_calls"

    world = _edited(tmp_path / "family", monkeypatch, family)
    refused("w2_catalog:generation_census", lambda: cohort.build_catalog(world.catalog_documents()))

    def sources(row: dict[str, Any]) -> None:
        row["selected_bindings"] = ["core"]

    world = _edited(tmp_path / "sources", monkeypatch, sources, slot=12)
    assert not any(record["binding"] == "core" for row in world.rows[22:] for record in row["source_records"])
    refused("w2_catalog:generation_census", lambda: cohort.build_catalog(world.catalog_documents()))


def test_a_row_outside_the_contract_is_refused_without_echoing_keys(tmp_path: Path, monkeypatch: Any) -> None:
    def edit(row: dict[str, Any]) -> None:
        row["task"]["generated_unknown_key"] = "generated"

    world = _edited(tmp_path / "edited", monkeypatch, edit)
    refused("w2_catalog:task:unknown_fields", lambda: cohort.build_catalog(world.catalog_documents()))

    def graph(row: dict[str, Any]) -> None:
        row["task"]["graph_id"] = "generated-graph"

    world = _edited(tmp_path / "graph", monkeypatch, graph)
    refused("w2_catalog:graph", lambda: cohort.build_catalog(world.catalog_documents()))


@pytest.mark.parametrize(("name", "code"), [("overlap", "w2_cohort:overlap_mismatch"),
                                            ("selection", "w2_cohort:selection_mismatch"),
                                            ("projection", "w2_cohort:projection_mismatch")])
def test_every_step_two_document_is_recomputed(cw: CohortWorld, name: str, code: str) -> None:
    documents = cw.catalog_documents()
    document = json.loads(documents[name])
    if name == "selection":
        document["selected"] = list(reversed(document["selected"]))
    elif name == "overlap":
        document["eligible"] = document["eligible"][1:]
    else:
        document["selected_cases"] = 11
    documents[name] = canon(document)
    refused(code, lambda: cohort.build_catalog(documents))


def test_the_council_pins_are_checked_first(cw: CohortWorld, monkeypatch: Any) -> None:
    documents = cw.catalog_documents()
    monkeypatch.setattr(custody, "APPROVED_COUNCIL_PAIRS_SHA256", sha(b"generated other pair file"))
    refused("w2_cohort:council_pairs_pin", lambda: cohort.build_catalog(documents))
    monkeypatch.setattr(custody, "APPROVED_DISPOSITION_SHA256", sha(b"generated other disposition"))
    refused("w2_cohort:disposition_pin", lambda: cohort.build_catalog(documents))


def test_the_criteria_must_be_the_pinned_criteria(cw: CohortWorld) -> None:
    documents = cw.catalog_documents()
    documents["criteria"] = documents["criteria"] + b" "
    refused("w2_cohort:criteria_pin", lambda: cohort.build_catalog(documents))


# --- CLI ------------------------------------------------------------------------------------------------------


def _argv(paths: dict[str, Path], out: Path) -> list[str]:
    argv = ["catalog"]
    for name in cohort.CATALOG_FIELDS:
        argv += [f"--{name.replace('_', '-')}", str(paths[name])]
    return argv + ["--catalog-output", str(out / "catalog.json"), "--receipt-output", str(out / "receipt.json")]


def test_the_catalog_cli_writes_exclusive_outputs_and_prints_only_digests(cw: CohortWorld, tmp_path: Path,
                                                                          capsys: Any) -> None:
    paths = cw.write_inputs(cw.catalog_documents())
    out = tmp_path.resolve() / "out"
    out.mkdir()
    assert cohort.main(_argv(paths, out)) == 0
    printed = capsys.readouterr()
    summary = json.loads(printed.out)
    assert printed.err == "" and printed.out == canon(summary).decode() + "\n"
    catalog, receipt = (out / "catalog.json").read_bytes(), (out / "receipt.json").read_bytes()
    assert summary == {**json.loads(receipt)["outputs"], "catalog_receipt_sha256": sha(receipt),
                       "closure_sha256": sha(canon(CLOSURE)), "commit": COMMIT, "tasks": 12, "tree": TREE}
    assert summary["catalog_sha256"] == sha(catalog)
    for name in ("catalog.json", "receipt.json"):
        assert stat.S_IMODE((out / name).stat().st_mode) == 0o600
    for secret in (*SECRET_MARKERS, "fixture/", str(tmp_path), "generated-candidate", "GeneratedMarker"):
        assert secret not in printed.out
    assert cohort.main(_argv(paths, out)) == 2
    again = capsys.readouterr()
    assert again.out == "" and again.err == "retrieval_evaluation_w2_cohort refused: w2_cohort:output_exists\n"
    assert (out / "catalog.json").read_bytes() == catalog


def test_the_catalog_cli_refuses_a_wrong_pair_file_before_any_write(cw: CohortWorld, tmp_path: Path,
                                                                    monkeypatch: Any, capsys: Any) -> None:
    paths = cw.write_inputs(cw.catalog_documents())
    out = tmp_path.resolve() / "out"
    out.mkdir()
    monkeypatch.setattr(custody, "APPROVED_COUNCIL_PAIRS_SHA256", sha(b"generated other pair file"))
    assert cohort.main(_argv(paths, out)) == 2
    refusal = capsys.readouterr()
    assert refusal.out == ""
    assert refusal.err == "retrieval_evaluation_w2_cohort refused: w2_cohort:council_pairs_pin\n"
    assert list(out.iterdir()) == []


def test_the_catalog_cli_refuses_overlapping_outputs_and_bad_usage(cw: CohortWorld, tmp_path: Path,
                                                                   capsys: Any) -> None:
    paths = cw.write_inputs(cw.catalog_documents())
    out = tmp_path.resolve() / "out"
    out.mkdir()
    argv = _argv(paths, out)
    argv[-1] = str(out / "catalog.json" / "receipt.json")
    assert cohort.main(argv) == 2
    assert capsys.readouterr().err == "retrieval_evaluation_w2_cohort refused: w2_cohort:output_overlap\n"
    for bad in ([], ["rank"], [*_argv(paths, out), "--repo", str(tmp_path)]):
        assert cohort.main(bad) == 2
        assert capsys.readouterr().err == "retrieval_evaluation_w2_cohort refused: usage\n"
    assert list(out.iterdir()) == []


def test_the_live_checkout_must_be_clean(cw: CohortWorld, monkeypatch: Any) -> None:
    def dirty(repo: Path) -> tuple[str, str]:
        raise SupplementError("w2_seal:checkout_dirty")

    monkeypatch.setattr(seal_inputs, "checkout_identity", dirty)
    refused("w2_seal:checkout_dirty", lambda: cohort.build_catalog(cw.catalog_documents()))
