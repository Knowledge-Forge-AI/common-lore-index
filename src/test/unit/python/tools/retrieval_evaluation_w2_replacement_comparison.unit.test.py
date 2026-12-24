"""Prove the W2-SUPP-6 pair comparison (``retrieval_evaluation_w2_replacement_comparison``).

``tokens`` and ``comparison`` reproduce the host tool that wrote attempt 2's base pending ledger; the vectors below are
literal expectations (NFKC, casefold, underscore splitting, digits, duplicates and the empty union), not outputs of a
second implementation. ``historical_questions`` maps the history's case pins to the questions of the catalog it names,
over the generated ``ReplacementWorld``.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from common_lore_index_test_support.w2_replacement_world import ReplacementWorld, council_catalog, host_comparison
import retrieval_evaluation_w2_replacement_comparison as comparison
import retrieval_evaluation_w2_source_attestation as attestation


def value(exact: bool, similarity: int) -> dict[str, Any]:
    return {"normalized_intent_exact": exact, "token_similarity_per_mille": similarity, "paraphrase": "pending",
            "equivalent_gold": "pending"}


@pytest.mark.parametrize(("text", "expected"), [
    ("ＡＢＣ ﬁle", ("abc", "file")),  # NFKC: fullwidth letters and the fi ligature
    ("Straße", ("strasse",)),  # casefold, not lower
    ("STRASSE", ("strasse",)),
    ("Café CAFÉ", ("café", "café")),  # NFKC composes, casefold folds
    ("foo_bar baz", ("foo", "bar", "baz")),  # an underscore splits a token
    ("slot 10, v2.0", ("slot", "10", "v2", "0")),
    ("naïve—text", ("naïve", "text")),
    ("__ --", ()),
    ("", ()),
])
def test_tokens_reproduce_the_host_tool(text: str, expected: tuple[str, ...]) -> None:
    assert comparison.tokens(text) == expected


@pytest.mark.parametrize(("left", "right", "expected"), [
    (("a", "b"), ("b", "c"), value(False, 333)),  # one of three
    (("a", "b", "c"), ("b", "c"), value(False, 666)),  # floor division
    (("a", "b", "a"), ("b", "a"), value(False, 1000)),  # same set, different tuple
    (("a", "b"), ("a", "b"), value(True, 1000)),
    (("a",), ("b",), value(False, 0)),
    ((), (), value(True, 0)),  # empty union
    ((), ("a",), value(False, 0)),
])
def test_comparison_reproduces_the_host_tool(left: tuple[str, ...], right: tuple[str, ...],
                                             expected: dict[str, Any]) -> None:
    result = comparison.comparison(left, right)
    assert result == expected and canon(result) == canon(expected)
    assert type(result["normalized_intent_exact"]) is bool and type(result["token_similarity_per_mille"]) is int


def test_pair_value_compares_the_two_questions_tokens() -> None:
    assert comparison.pair_value("Find X!", "find x") == value(True, 1000)
    assert comparison.pair_value("foo_bar", "foo bar") == value(True, 1000)
    assert comparison.pair_value("①", "1") == value(True, 1000)  # NFKC: a circled digit is a digit
    assert comparison.pair_value("___", "") == value(True, 0)
    for left, right in (("Find generated marker 1.", "Where does marker 1 appear?"), ("a b c", "c d")):
        assert comparison.pair_value(left, right) == host_comparison(left, right)


def test_a_pending_value_has_exactly_the_four_keys_and_pending_judgements() -> None:
    assert comparison.is_pending_value(value(False, 10))
    assert not comparison.is_pending_value("pending")
    assert not comparison.is_pending_value({**value(False, 10), "note": "x"})
    assert not comparison.is_pending_value({key: item for key, item in value(False, 10).items() if key != "paraphrase"})
    assert not comparison.is_pending_value({**value(False, 10), "equivalent_gold": "distinct"})
    assert comparison.same_value(value(True, 0), value(True, 0))
    assert not comparison.same_value({**value(True, 0), "normalized_intent_exact": 1}, value(True, 0))
    assert not comparison.same_value({**value(True, 0), "token_similarity_per_mille": 0.0}, value(True, 0))


# --- historical questions ------------------------------------------------------------------------------------


@pytest.fixture
def world(tmp_path: Path) -> ReplacementWorld:
    return ReplacementWorld(tmp_path)


def ledger(world: ReplacementWorld) -> attestation.PendingLedger:
    return attestation.read_pending_ledger(world.world.pending_raw, expected_sha256=world.world.ledger,
                                           expected_protocol_sha256=attestation.APPROVED_PROTOCOL_SHA256)


def questions(world: ReplacementWorld, catalog_raw: bytes | None = None,
              history_raw: bytes | None = None, pending: attestation.PendingLedger | None = None) -> dict[str, str]:
    return comparison.historical_questions(world.world.history_raw if history_raw is None else history_raw,
                                           world.catalog_raw if catalog_raw is None else catalog_raw,
                                           ledger(world) if pending is None else pending)


def with_history(world: ReplacementWorld, historical: list[str], catalog_raw: bytes,
                 **fields: Any) -> tuple[bytes, attestation.PendingLedger]:
    """A history over ``historical`` naming ``catalog_raw``, and the world's ledger pointed at it."""
    history = canon({"calibration": historical[:24], "exposed_heldout": historical[24:],
                     "catalog_sha256": sha(catalog_raw), **fields})
    return history, replace(ledger(world), history_sha256=sha(history), historical=tuple(sorted(historical)))


def test_historical_questions_map_each_case_pin_to_its_tasks_question(world: ReplacementWorld) -> None:
    tasks = json.loads(world.catalog_raw)["tasks"]
    assert questions(world) == {pin: task["question"] for pin, task in zip(world.world.hists, tasks, strict=True)}
    assert len(set(questions(world).values())) == 36


def test_the_recipe_mapping_agrees_with_the_historical_index(world: ReplacementWorld) -> None:
    # Plan-review finding 2: the council's custodian index and the case-pin recipe name the same task.
    by_id = {task["task_id"]: task["question"] for task in json.loads(world.catalog_raw)["tasks"]}
    mapped = questions(world)
    entries = json.loads(world.historical_index())["entries"]
    assert len(entries) == 36 and all(mapped[entry["commitment"]] == by_id[entry["task_id"]] for entry in entries)


def test_a_prefixed_or_bare_spelling_matches(world: ReplacementWorld) -> None:
    bare = [pin.removeprefix("sha256:") for pin in world.world.hists]
    history, pending = with_history(world, bare, world.catalog_raw)
    mapped = questions(world, history_raw=history, pending=pending)
    assert set(mapped) == set(bare) and set(mapped.values()) == set(questions(world).values())


def test_the_catalog_must_be_the_one_the_history_names(world: ReplacementWorld) -> None:
    other = json.loads(world.catalog_raw)
    other["tasks"][0]["question"] = "Find another generated question?"
    refused(comparison.CATALOG, lambda: questions(world, canon(other)))
    pretty = json.dumps(json.loads(world.catalog_raw), indent=1).encode("ascii")
    assert sha(pretty) != sha(world.catalog_raw) and questions(world, pretty) == questions(world)
    refused(comparison.CATALOG, lambda: questions(world, b"[]"))
    refused(comparison.CATALOG, lambda: questions(world, b"not json"))


def test_the_history_must_be_the_ledgers_and_name_a_catalog_digest(world: ReplacementWorld) -> None:
    refused("w2_attestation:history_digest", lambda: questions(world, history_raw=world.world.history_raw + b" "))
    history, pending = with_history(world, list(world.world.hists), world.catalog_raw, catalog_sha256="none")
    refused(comparison.CATALOG, lambda: questions(world, history_raw=history, pending=pending))


@pytest.mark.parametrize("case", ["family_count", "split_count", "task_type", "locator_keys", "gold_type", "generation"])
def test_a_catalog_that_fails_task_catalog_validation_is_refused(world: ReplacementWorld, case: str) -> None:
    # Plan-review finding 4: the history names this exact catalog, so only the TaskCatalog reader can refuse it.
    document = council_catalog()
    task = document["tasks"][0]
    if case == "family_count":
        task["family"] = document["tasks"][30]["family"] if task["family"] != document["tasks"][30]["family"] \
            else document["tasks"][35]["family"]
    elif case == "split_count":
        task["split"] = "held_out"
    elif case == "task_type":
        document["tasks"][0] = ["generated"]
    elif case == "locator_keys":
        task["gold_targets"][0]["locator"]["note"] = "generated"
    elif case == "gold_type":
        task["gold_targets"] = "generated"
    else:
        task["generation"] = "one"
    raw = canon(document)
    history, pending = with_history(world, list(world.world.hists), raw)
    refused(comparison.CATALOG, lambda: questions(world, raw, history, pending))


def test_every_historical_commitment_must_name_a_task(world: ReplacementWorld) -> None:
    historical = [sha(b"generated stranger"), *world.world.hists[1:]]
    history, pending = with_history(world, historical, world.catalog_raw)
    refused(comparison.CATALOG, lambda: questions(world, history_raw=history, pending=pending))
