"""Prove W2-SUPP-1 ``council-cases`` and ``label-map`` (W2 supplement spec, "Supplement council"; rulings R1, R2).

The world runs the real ``ledger`` build and ``screen-inputs`` over ``ReplacementWorld``, so the inputs are the new
pending ledger and inventory, the base ledger, the history (naming the generated council catalog's digest), the new
screen inputs and body root, the catalog and the custodian's historical index (historical case NN to task
``gen-NN``). Labels come from a deterministic draw where a test needs them. The tests pin the case-file contract, the
339-pair census, the label rules, the label-map verifier and every refusal.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator
import copy
from dataclasses import replace
from itertools import count
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, descriptor, refused, sha, words
from common_lore_index_test_support.w2_replacement_world import ReplacementWorld
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_w2_council_intake import LABEL_MAP_SCHEMA, read_label_map
import retrieval_evaluation_w2_replacement_council as council
import retrieval_evaluation_w2_replacement_pool as pool
import retrieval_evaluation_w2_replacement_screen as screen
from retrieval_evaluation_w2_source_attestation import pair_id
from retrieval_supplement_primitives import canonical_bytes

VIEW_KEYS = {"family", "generation", "requested_mode", "comparability_stratum", "question", "queries",
             "selected_bindings", "gold", "sources"}


class Council:
    """The real ``ledger`` and ``screen-inputs`` outputs over a replacement world, as council inputs."""

    def __init__(self, root: Path) -> None:
        self.world = ReplacementWorld(root)
        world = self.world
        self.result = pool.build_ledger(world.world.pending_raw, world.world.inventory_raw, world.exclusions,
                                        world.set_raw("A"), world.set_raw("B"), history_raw=world.world.history_raw,
                                        catalog_raw=world.catalog_raw, expected_base_sha256=world.world.ledger)
        self.bodies = root / "new-bodies"
        self.screen = screen.build_screen_inputs(
            world.world.pending_raw, world.screen_raw, world.world.bodies, self.result.ledger_raw,
            self.result.inventory_raw, expected_base_sha256=world.world.ledger, target=self.bodies).raw

    def inputs(self, **overrides: Any) -> council.CouncilInputs:
        world = self.world
        built = council.CouncilInputs(
            pending_ledger=self.result.ledger_raw, base_pending_ledger=world.world.pending_raw,
            inventory=self.result.inventory_raw, history=world.world.history_raw, screen_inputs=self.screen,
            body_root=self.bodies, catalog=world.catalog_raw, historical_index=world.historical_index(),
            expected_pending_ledger_sha256=sha(self.result.ledger_raw), expected_base_sha256=world.world.ledger,
            expected_screen_inputs_sha256=sha(self.screen))
        return replace(built, **overrides)


@pytest.fixture
def setup(tmp_path: Path) -> Council:
    return Council(tmp_path)


def counter_draw() -> Callable[[], str]:
    numbers: Iterator[int] = count(1)
    return lambda: f"{next(numbers):012x}"


def build(setup: Council, **overrides: Any) -> tuple[bytes, bytes]:
    return council.council_cases(setup.inputs(**overrides), counter_draw())


def test_the_case_file_holds_every_case_and_the_judged_pairs(setup: Council) -> None:
    case_raw, map_raw = build(setup)
    document = json.loads(case_raw)
    assert case_raw == canonical_bytes(document, ascii_only=True)
    assert list(document) == sorted(document)
    assert set(document) == {"schema", "pending_ledger_sha256", "inventory_sha256", "history_sha256",
                             "screen_inputs_sha256", "catalog_sha256", "historical_index_sha256", "cases",
                             "judged_pairs"}
    world = setup.world
    assert (document["schema"], document["pending_ledger_sha256"], document["inventory_sha256"]) == (
        council.CASES_SCHEMA, sha(setup.result.ledger_raw), sha(setup.result.inventory_raw))
    assert (document["history_sha256"], document["screen_inputs_sha256"], document["catalog_sha256"],
            document["historical_index_sha256"]) == (sha(world.world.history_raw), sha(setup.screen),
                                                     sha(world.catalog_raw), sha(world.historical_index()))
    labels = [row["label"] for row in document["cases"]]
    assert labels == sorted(labels, key=str.encode) and len(set(labels)) == 60
    assert Counter(label[0] for label in labels) == {"N": 24, "H": 36}
    assert all(council.LABEL.match(label) for label in labels)
    for row in document["cases"]:
        assert set(row) == {"label", "case"} and set(row["case"]) == VIEW_KEYS
        for key in ("queries", "selected_bindings", "gold", "sources"):
            values = row["case"][key]
            assert values == sorted(values, key=lambda value: canonical_bytes(value, ascii_only=True))
    judged = document["judged_pairs"]
    assert len(judged) == council.JUDGED_PAIRS == 339
    assert [row["pair_id"] for row in judged] == sorted(row["pair_id"] for row in judged)
    by_label = {row["label"] for row in document["cases"]}
    assert all(set(row) == {"pair_id", "kind", "a", "b"} and {row["a"], row["b"]} <= by_label for row in judged)
    kinds = Counter((row["kind"], row["a"][0], row["b"][0]) for row in judged)
    assert kinds == {("historical", "N", "H"): 216, ("internal", "N", "N"): 123}
    entries = json.loads(map_raw)
    assert entries["schema"] == LABEL_MAP_SCHEMA and entries["council_cases_sha256"] == sha(case_raw)
    assert [entry["label"] for entry in entries["entries"]] == sorted(labels, key=str.encode)


def test_candidate_eligibility_is_the_screen_inputs_rule(setup: Council) -> None:
    # Finding 4: council and screen-inputs share ``screen.body_eligible`` (role, core or companion, selected).
    case_raw, map_raw = build(setup)
    labels = {entry["commitment"]: entry["label"] for entry in json.loads(map_raw)["entries"]}
    cases = {row["label"]: row["case"] for row in json.loads(case_raw)["cases"]}
    screened = json.loads(setup.screen)["cases"]
    for commitment in setup.result.added:
        view = sorted((source["binding"], source["path"], source["eligible"])
                      for source in cases[labels[commitment]]["sources"])
        assert view == sorted((record["binding"], record["path"], record["eligible"])
                              for record in screened[commitment]["records"])
    rows = {descriptor(row): row for row in json.loads(setup.result.inventory_raw)["candidates"]}
    for commitment, row in rows.items():
        assert sorted(source["eligible"] for source in cases[labels[commitment]]["sources"]) == sorted(
            screen.body_eligible(record, row["selected_bindings"]) for record in row["source_records"])
    draft = copy.deepcopy(setup.world.sets["A"][0])
    assert {(source["binding"], source["eligible"]) for source in council.candidate_view(draft)["sources"]} == {
        ("core", True), ("companion", False)}
    draft["selected_bindings"] = ["companion"]
    draft["source_records"][1]["role"] = "eligible"
    assert {(source["binding"], source["eligible"]) for source in council.candidate_view(draft)["sources"]} == {
        ("core", False), ("companion", True)}


def test_judged_pairs_are_the_new_ledgers_pairs_that_involve_an_added_commitment(setup: Council) -> None:
    case_raw, map_raw = build(setup)
    labels = {entry["commitment"]: entry["label"] for entry in json.loads(map_raw)["entries"]}
    added = set(setup.result.added)
    ledger = sha(setup.result.ledger_raw)
    expected = []
    for row in json.loads(case_raw)["judged_pairs"]:
        commitments = {label: commitment for commitment, label in labels.items()}
        left, right = commitments[row["a"]], commitments[row["b"]]
        assert left in added or right in added
        assert row["pair_id"] == pair_id(ledger, row["kind"], left, right)
        expected.append((row["kind"], left, right))
    retained = set(setup.result.retained)
    internal = Counter(len({left, right} & retained) for kind, left, right in expected if kind == "internal")
    assert internal == {1: 108, 0: 15}
    assert all(left < right for kind, left, right in expected if kind == "internal")


def test_candidate_and_historical_views_come_from_their_rows_tasks_and_screen_records(setup: Council) -> None:
    case_raw, map_raw = build(setup)
    labels = {entry["commitment"]: entry["label"] for entry in json.loads(map_raw)["entries"]}
    cases = {row["label"]: row["case"] for row in json.loads(case_raw)["cases"]}
    draft = setup.world.sets["A"][0]
    view = cases[labels[descriptor(draft)]]
    assert view["question"] == draft["question"] and view["family"] == draft["family"]
    assert view["queries"] == sorted({plan["query"] for plan in draft["query_plan"].values() if plan["query"]})
    gold = draft["gold_targets"][0]
    assert view["gold"] == [{"binding": "core", "path": gold["relative_path"], "start_line": 1, "end_line": 1,
                             "relevance_grade": gold["relevance_grade"], "note": gold["evidence"]}]
    assert [(source["binding"], source["path"], source["generation"], source["eligible"], source["text"])
            for source in view["sources"]] == sorted(
        (record["binding"], record["relative_path"], 1, record["role"] == "eligible", record["content"])
        for record in draft["source_records"])
    ten = cases[labels[descriptor(setup.world.sets["B"][2])]]
    assert [(gold["start_line"], gold["end_line"]) for gold in ten["gold"]] == [(None, None)]
    assert [(source["generation"], source["eligible"]) for source in ten["sources"]] == [(1, False), (2, False)]
    history = setup.world.world.hists
    first = cases[labels[history[0]]]
    task = json.loads(setup.world.catalog_raw)["tasks"][0]
    assert (first["question"], first["queries"], first["selected_bindings"]) == (
        task["question"], [task["permitted_query_plan"]["query"]], sorted(task["selected_bindings"]))
    assert first["gold"] == [{"binding": "companion", "path": "fixture/h00/gold.txt", "start_line": 1, "end_line": 1,
                              "relevance_grade": 1, "note": "generated rationale h00"}]
    assert [(source["binding"], source["generation"], source["eligible"], source["text"])
            for source in first["sources"]] == [("core", None, True, words("he0")), ("feeds", None, False, words("hf0"))]
    identity = cases[labels[history[27]]]
    assert ("companion", True, None) in {(source["binding"], source["eligible"], source["text"])
                                         for source in identity["sources"]}


def test_labels_are_fresh_and_a_collision_is_redrawn(setup: Council) -> None:
    draws = iter(["000000000001", "000000000001", *(f"{number:012x}" for number in range(2, 100))])
    case_raw, map_raw = council.council_cases(setup.inputs(), lambda: next(draws))
    assert len({entry["label"] for entry in json.loads(map_raw)["entries"]}) == 60
    refused("w2_replacement:labels", lambda: council.council_cases(setup.inputs(), lambda: "ABC"))
    refused("w2_replacement:labels", lambda: council.council_cases(setup.inputs(), lambda: "000000000001"))
    first, second = council.council_cases(setup.inputs()), council.council_cases(setup.inputs())
    assert first[0] != second[0] and first[1] != second[1]


# --- label map ----------------------------------------------------------------------------------------------


def test_label_map_verifies_by_re_rendering(setup: Council) -> None:
    case_raw, map_raw = build(setup)
    assert council.verify_label_map(setup.inputs(), case_raw, map_raw) == {
        "council_cases_sha256": sha(case_raw), "label_map_sha256": sha(map_raw)}
    ledger = setup.result.ledger_raw
    labels = read_label_map(map_raw, council.prepare(setup.inputs()).ledger,
                            expected_council_cases_sha256=sha(case_raw))
    assert len(labels) == 60 and sha(ledger) == json.loads(map_raw)["pending_ledger_sha256"]


def _map_with(map_raw: bytes, edit: Callable[[dict[str, Any]], None]) -> bytes:
    document = json.loads(map_raw)
    edit(document)
    return canon(document)


@pytest.mark.parametrize("case", ["case_file", "swapped_labels", "class_label", "declared", "undeclared"])
def test_label_map_refuses_any_difference(setup: Council, case: str) -> None:
    case_raw, map_raw = build(setup)
    document = json.loads(map_raw)
    candidates = [index for index, entry in enumerate(document["entries"]) if entry["label"].startswith("N")]
    code = "w2_replacement:label_map_mismatch"
    if case == "case_file":
        case_raw = case_raw.replace(b'"judged_pairs":[', b'"judged_pairs":[ ', 1)
    elif case == "swapped_labels":
        first, second = (document["entries"][index] for index in candidates[:2])
        first["commitment"], second["commitment"] = second["commitment"], first["commitment"]
        map_raw = canon(document)
    elif case == "class_label":
        historical = next(entry for entry in document["entries"] if entry["label"].startswith("H"))
        candidate = document["entries"][candidates[0]]
        candidate["commitment"], historical["commitment"] = historical["commitment"], candidate["commitment"]
        map_raw = canon(document)
        code = "w2_replacement:labels"
    elif case == "declared":
        map_raw = _map_with(map_raw, lambda value: value.update(council_cases_sha256=sha(b"other cases")))
    else:
        map_raw = _map_with(map_raw, lambda value: value.update(council_cases_sha256=None))
    refused(code, lambda: council.verify_label_map(setup.inputs(), case_raw, map_raw))


# --- refusals ------------------------------------------------------------------------------------------------


def test_the_catalog_must_be_the_one_the_history_names(setup: Council) -> None:
    raw = setup.world.catalog_raw
    other = json.loads(raw)
    other["tasks"][0]["question"] = "Another generated question?"
    refused(council.CATALOG, lambda: build(setup, catalog=canon(other)))
    pretty = json.dumps(json.loads(raw), indent=1).encode("ascii")
    assert sha(pretty) != sha(raw)
    build(setup, catalog=pretty)  # the canonical ASCII digest is accepted for the same document
    repeated = json.loads(raw)
    repeated["tasks"][1]["task_id"] = repeated["tasks"][0]["task_id"]
    refused(council.CATALOG, lambda: build(setup, catalog=canon(repeated)))
    refused(council.CATALOG, lambda: build(setup, catalog=b"[]"))


def _index(setup: Council, edit: Callable[[list[dict[str, Any]]], object] | None = None, **fields: Any) -> bytes:
    entries = json.loads(setup.world.historical_index())["entries"]
    if edit is not None:
        edit(entries)
    return setup.world.historical_index(entries, **fields)


@pytest.mark.parametrize("case", ["schema", "history", "catalog", "missing", "repeated_task", "split", "extra_key",
                                  "entry_type"])
def test_the_historical_index_is_a_split_preserving_bijection(setup: Council, case: str) -> None:
    def swap_split(entries: list[dict[str, Any]]) -> None:
        entries[0]["task_id"], entries[30]["task_id"] = entries[30]["task_id"], entries[0]["task_id"]

    raw = {
        "schema": lambda: _index(setup, schema="other"),
        "history": lambda: _index(setup, history_sha256=sha(b"other history")),
        "catalog": lambda: _index(setup, catalog_sha256=sha(b"other catalog")),
        "missing": lambda: _index(setup, lambda entries: entries.pop()),
        "repeated_task": lambda: _index(setup, lambda entries: entries[1].update(task_id=entries[0]["task_id"])),
        "split": lambda: _index(setup, swap_split),
        "extra_key": lambda: _index(setup, lambda entries: entries[0].update(note="x")),
        "entry_type": lambda: _index(setup, lambda entries: entries[0].update(task_id=["gen-00"])),
    }[case]()
    refused(council.INDEX, lambda: build(setup, historical_index=raw))


def test_a_complete_screen_gold_list_must_match_the_indexed_task(setup: Council) -> None:
    def swap(entries: list[dict[str, str]]) -> None:
        entries[0]["task_id"], entries[1]["task_id"] = entries[1]["task_id"], entries[0]["task_id"]

    refused("w2_replacement:historical_index_gold", lambda: build(setup, historical_index=_index(setup, swap)))


def test_an_incomplete_screen_gold_list_is_not_compared(tmp_path: Path) -> None:
    setup = Council(tmp_path)
    document = json.loads(setup.screen)
    history = setup.world.world.hists
    document["cases"][history[0]]["gold_locators"] = None
    document["cases"][history[1]]["gold_locators"] = None
    setup.screen = canon(document)

    def swap(entries: list[dict[str, str]]) -> None:
        entries[0]["task_id"], entries[1]["task_id"] = entries[1]["task_id"], entries[0]["task_id"]

    build(setup, historical_index=_index(setup, swap))


def test_screen_inputs_ledger_and_census_are_bound(setup: Council) -> None:
    refused("w2_replacement:screen_inputs_digest", lambda: build(setup, expected_screen_inputs_sha256=sha(b"x")))
    refused("w2_attestation:pending_ledger_digest", lambda: build(setup, expected_pending_ledger_sha256=sha(b"x")))
    refused("w2_attestation:pending_ledger_digest", lambda: build(setup, expected_base_sha256=sha(b"x")))
    same = setup.inputs(base_pending_ledger=setup.result.ledger_raw,
                        expected_base_sha256=sha(setup.result.ledger_raw))
    refused("w2_replacement:council_cases_census", lambda: council.council_cases(same, counter_draw()))


def test_a_gold_binding_is_the_alias_whose_binding_id_matches() -> None:
    assert {council.gold_alias(binding_id_for_alias(alias)) for alias in ("core", "companion", "feeds", "mailbox")} \
        == {"core", "companion", "feeds", "mailbox"}
    refused("w2_replacement:council_cases_binding", lambda: council.gold_alias("bind1:generated-unknown"))
    refused("w2_replacement:council_cases_binding", lambda: council.gold_alias(None))
