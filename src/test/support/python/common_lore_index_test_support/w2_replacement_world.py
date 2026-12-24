"""Generated W2 supplement world for W2-SUPP-1 unit tests (ADR 0242; W2 supplement spec).

Every input is generated, except the public mixed-v1 calibration catalog, which ``lint`` reads only for its echo
thresholds. The base is ``w2_council_intake_world.World`` over the 24 real-contract rows of
``w2_cohort_world.cohort_rows`` (allocation v2, two rows per slot, ``slot = index // 2 + 1``), so the base pending
ledger, inventory, history, screen inputs and body root are the council-intake world's. The history also names the
``catalog_sha256`` of a generated 36-task council catalog (``council_catalog``, a valid ``TaskCatalog``) whose gold
sets equal the historical cases' screen gold locators. Historical case NN is task ``gen-NN``'s case pin,
``sha(canon(task))`` (``case_pins``), and every base pair value is ``host_comparison`` over the two questions, an
independent copy of the host tool that wrote the real base ledger, so the values vary by pair as the real ones do
(W2-SUPP-6; ``base_world``). The withdrawn rows are the six of slots 1, 4 and 10 (indices 0, 1, 6, 7, 18 and 19),
named by a generated canonical exclusions document.

Drafts are ``w2_cohort_world.real_row`` rows fitted to allocation v2 (passed explicitly, never through the selection
pin) and then to each slot's brief; each question quotes one of its queries once and no gold path (echo q = 1, p = 0):

- slot 1 (XS, ``body_literal``): the four pinned arms share the literal Q, which sits on line 1 of the gold, a new
  ``core`` ``.sh`` record; Q's token is defined (``cross_source``) in a ``companion`` ``.nix`` record;
- slot 4 (ES, ``metadata_navigation``): a gold on a Python definition in a new ``core`` ``.py`` record;
- slot 10 (AB, ``metadata_substring``, generation 2): only ``feeds`` selected, one ``feeds`` record changed by the
  generation-2 overlay, with a whole-record gold (null lines) on its generation-2 version.

Paths live under ``fixture/d<set><slot>/`` and contents carry the draft's tag, so the two passing sets share nothing
with each other, the base rows or the history. A draft set is written in the probe's
``cloe-w2-replacement-draft-set-v1`` format, the only one (prompter ruling (d), W2-SUPP-3). ``receipt`` builds a probe
receipt whose census and record verdict (``record_census``) agree with its draft verdicts, and whose drafts own their
slots' six planned routes under allocation v2 (``planned_routes``, prompter ruling (b)). Nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
import json
from pathlib import Path
import re
from typing import Any
import unicodedata

import pytest

from common_lore_index_test_support.w2_cohort_world import cohort_rows, real_row
from common_lore_index_test_support.w2_council_intake_world import World, canon, descriptor, sha, words
from common_lore_index_test_support.w2_selection_world import REPO, SECRET_MARKERS, source
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_schema import TASK_CATALOG_SCHEMA_VERSION, TASK_FAMILIES
import retrieval_evaluation_w2_cell_record as cell_record
from retrieval_evaluation_w2_cohort_rows import FTS, NATIVE, PROJECTION_ARMS
from retrieval_evaluation_w2_replacement_probe_inputs import DRAFT_SET_SCHEMA
import retrieval_evaluation_w2_replacement_receipt as receipt_module
from retrieval_evaluation_w2_reselect import EXCLUSIONS_SCHEMA
import retrieval_evaluation_w2_selection as selection_module
from retrieval_evaluation_w2_selection import INVENTORY_SCHEMA
from retrieval_supplement_primitives import canonical_bytes

ALLOCATION_V2_PATH = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v2.json"
ALLOCATION_V2_SHA256 = "sha256:1047e6a5c7968909e0ffa668da8bedc0a217acea5d5cb71a6f3fb000958743ff"
ECHO_CATALOG_PATH = REPO / "src/test/fixtures/retrieval_evaluation/mixed-v1/tasks/catalog-v1.json"
WITHDRAWN_INDICES = (0, 1, 6, 7, 18, 19)
SLOTS = (1, 4, 10)
CONTENT_MARKER = "generatedcontentmarker"


def allocation_v2() -> tuple[bytes, dict[int, dict[str, Any]], dict[str, dict[str, Any]]]:
    raw = ALLOCATION_V2_PATH.read_bytes()
    document = json.loads(raw)
    return (raw, {case["slot"]: case for case in document["planned_cases"]},
            {target["id"]: target["cell"] for target in document["targets"]})


# The three allocation pins the probe's allocation check reads at call time (binding, selection, cell record).
ALLOCATION_PINS = ((binding, "APPROVED_ALLOCATION_SHA256"), (selection_module, "APPROVED_ALLOCATION_SHA256"),
                   (cell_record, "ALLOCATION_SHA256"))


def allocation_v2_bytes(edit: Callable[[dict[str, Any]], None] | None = None) -> bytes:
    """Allocation v2 as canonical ASCII JSON, after ``edit`` changes the parsed document in place."""
    document = json.loads(ALLOCATION_V2_PATH.read_bytes())
    if edit is not None:
        edit(document)
    return canonical_bytes(document, ascii_only=True)


def pin_allocation(monkeypatch: pytest.MonkeyPatch, raw: bytes) -> None:
    """Point all three allocation pins at ``raw``, so an altered allocation is checked under its own digest."""
    for module, name in ALLOCATION_PINS:
        monkeypatch.setattr(module, name, sha(raw))


def _question(query: str, index: int) -> str:
    return f"Where does {query} appear? {SECRET_MARKERS[0]}-{index:02d}"


def draft_row(set_name: str, slot: int) -> dict[str, Any]:
    """One passing draft for ``slot`` of set ``set_name``."""
    _, planned, cells = allocation_v2()
    tag = f"d{set_name.lower()}{slot:02d}"
    index = 50 + 20 * ("AB".index(set_name)) + slot
    row = real_row(index, {"source_records": []}, planned[slot], cells)
    base = f"fixture/{tag}"
    lines: tuple[int | None, int | None] = (1, 1)
    if slot == 1:
        token = f"{tag}_build_target"
        for arm in (*PROJECTION_ARMS, NATIVE, FTS):
            row["query_plan"][arm]["query"] = token
        records = [source("core", f"{base}/run.sh", 1, "eligible",
                          f"echo {token}\n{words(tag + CONTENT_MARKER)}"),
                   source("companion", f"{base}/defs.nix", 1, "distractor", f"{{\n  {token} = \"{tag}\";\n}}\n")]
        gold = {"binding": "core", "relative_path": f"{base}/run.sh", "generation": 1}
        query = token
    elif slot == 4:
        records = [source("core", f"{base}/module.py", 1, "eligible",
                          f"def generated_{tag}_symbol():\n    return '{tag}{CONTENT_MARKER}'\n"),
                   source("companion", f"{base}/notes.txt", 1, "distractor", words(f"{tag}note"))]
        gold = {"binding": "core", "relative_path": f"{base}/module.py", "generation": 1}
        query = row["query_plan"][NATIVE]["query"]
    else:
        records = [source("feeds", f"{base}/feed.txt", 1, "eligible", words(f"{tag}old")),
                   source("feeds", f"{base}/feed.txt", 2, "eligible", words(f"{tag}new{CONTENT_MARKER}"))]
        gold = {"binding": "feeds", "relative_path": f"{base}/feed.txt", "generation": 2}
        row["selected_bindings"] = ["feeds"]
        lines = (None, None)
        query = row["query_plan"][NATIVE]["query"]
    row["source_records"] = records
    row["gold_targets"] = [{**row["gold_targets"][0], **gold, "start_line": lines[0], "end_line": lines[1]}]
    row["question"] = _question(query, index)
    return row


def draft_set(set_name: str, rows: list[dict[str, Any]] | None = None, **fields: Any) -> bytes:
    """The probe's draft-set document; ``fields`` replaces or adds top-level keys."""
    return canon({"schema": DRAFT_SET_SCHEMA, "set": set_name,
                  "drafts": rows if rows is not None else [draft_row(set_name, slot) for slot in SLOTS], **fields})


def planned_routes(slot: int) -> list[dict[str, Any]]:
    """Slot ``slot``'s six planned routes under allocation v2, as the receipt lists the routes a draft owns."""
    return receipt_module.planned_routes(json.loads(ALLOCATION_V2_PATH.read_bytes()), slot)


def exclusions_bytes(commitments: list[str], *, incompatible: list[list[str]] | None = None) -> bytes:
    excluded = sorted(({"commitment": commitment, "reason": "pinned_mismatch", "iteration": 1}
                       for commitment in commitments), key=lambda row: (row["commitment"], row["reason"]))
    return canon({"schema": EXCLUSIONS_SCHEMA, "previous_sha256": sha(b"generated previous exclusions"),
                  "excluded": excluded,
                  "incompatible": [{"members": sorted(members), "reason": "unattributed", "iteration": 1}
                                   for members in (incompatible or [])],
                  "iterations": 1})


def record_census(*, feasible: bool = True, **counts: int) -> dict[str, int]:
    """A step 4b census over allocation v2's planned memberships: feasible, or one planned route short of it."""
    planned = cell_record.allocation_census(ALLOCATION_V2_PATH.read_bytes())
    census = {**dict.fromkeys(cell_record.CENSUS_FIELDS, 0), "routes": cell_record.ROUTES, "planned": planned,
              "planned_feasible": planned if feasible else planned - 1}
    return {**census, **counts}


def _families(split: int) -> list[str]:
    return [family for family, counts in TASK_FAMILIES.items() for _ in range(counts[split])]


def council_catalog() -> dict[str, Any]:
    """36 generated catalog tasks, a valid ``TaskCatalog`` (each task exactly ``EvaluationTask.to_dict()``'s keys).

    Task ``gen-NN`` (split by NN < 24, families per ``TASK_FAMILIES``) carries historical case NN's screen gold. Its
    question shares some tokens with the generated candidate questions, so pair values vary.
    """
    families = [*_families(1), *_families(2)]
    tasks = []
    for index, family in enumerate(families):
        tag = f"h{index:02d}"
        tasks.append({
            "task_id": f"gen-{index:02d}", "split": "calibration" if index < 24 else "held_out", "family": family,
            "generation": 1, "requested_mode": "literal_captured_text", "comparability_stratum": "body",
            "question": f"Find generated historical marker {index % 12} for {tag}?",
            "permitted_query_plan": {"query": f"generated_{tag}_query", "limit": 10},
            "graph_id": "generated-graph", "selected_bindings": ["core", "companion"], "source_path_prefix": None,
            "intended_match_surface": "generated_surface", "comparator_exposure": {"native": "generated_exposure"},
            "expected_capability_state": "available", "expected_refusal_code": None, "grading_rule": "ranked_positive",
            "gold_targets": [{"locator": {"binding_id": binding_id_for_alias("companion"),
                                          "source_relative_path": f"fixture/{tag}/gold.txt", "start_line": 1,
                                          "end_line": 1, "canonical_key": None, "evidence_key": None,
                                          "link_kind": None},
                              "relevance_grade": 1, "rationale": f"generated rationale {tag}", "canonical_key": None}],
        })
    return {"fixture_id": "generated-council-catalog", "schema_version": TASK_CATALOG_SCHEMA_VERSION, "tasks": tasks}


def case_pins(catalog: dict[str, Any]) -> list[str]:
    """Each task's case pin in task order: ``sha256:`` and the SHA-256 of its canonical ASCII JSON."""
    return [sha(canon(task)) for task in catalog["tasks"]]


def host_comparison(left_question: str, right_question: str) -> dict[str, Any]:
    """An independent copy of the host tool that wrote the real base pending ledger's pair values (W2-SUPP-6)."""
    left, right = (tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))
                   for text in (left_question, right_question))
    union = set(left) | set(right)
    return {"normalized_intent_exact": left == right,
            "token_similarity_per_mille": 1000 * len(set(left) & set(right)) // len(union) if union else 0,
            "paraphrase": "pending", "equivalent_gold": "pending"}


def base_world(root: Path, rows: list[dict[str, Any]], catalog: dict[str, Any] | None = None) -> World:
    """The council-intake world over ``rows``: historical cases are the catalog's case pins, and every pair value is
    ``host_comparison`` over the two questions."""
    catalog = council_catalog() if catalog is None else catalog
    pins = case_pins(catalog)
    questions = {descriptor(row): row["question"] for row in rows}
    questions.update({pin: task["question"] for pin, task in zip(pins, catalog["tasks"], strict=True)})
    return World(root, rows=copy.deepcopy(rows), inventory_schema=INVENTORY_SCHEMA,
                 history_fields={"catalog_sha256": sha(canon(catalog))}, historical=pins,
                 pair_value=lambda left, right: host_comparison(questions[left], questions[right]))


class ReplacementWorld:
    """The base council-intake world, its withdrawn rows and two passing draft sets; edit, then call the tools."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.rows = cohort_rows()
        self.catalog_raw = canon(council_catalog())
        self.world = base_world(root, self.rows)
        self.withdrawn = [descriptor(self.rows[index]) for index in WITHDRAWN_INDICES]
        self.exclusions = exclusions_bytes(self.withdrawn)
        self.sets = {name: [draft_row(name, slot) for slot in SLOTS] for name in "AB"}
        self.allocation_raw, self.planned, self.cells = allocation_v2()
        self.echo_raw = ECHO_CATALOG_PATH.read_bytes()

    @property
    def screen_raw(self) -> bytes:
        return canon(self.world.screen)

    def set_raw(self, name: str) -> bytes:
        return draft_set(name, self.sets[name])

    def retained(self) -> list[str]:
        return sorted(descriptor(row) for index, row in enumerate(self.rows) if index not in WITHDRAWN_INDICES)

    def cohort(self) -> list[str]:
        """Nine retained commitments in slot order: the first retained row of every other slot."""
        firsts: dict[int, str] = {}
        for index, row in enumerate(self.rows):
            if index not in WITHDRAWN_INDICES:
                firsts.setdefault(row["slot"], descriptor(row))
        return [firsts[slot] for slot in receipt_module.COHORT_SLOTS]

    def historical_index(self, entries: list[dict[str, str]] | None = None, **fields: Any) -> bytes:
        """The custodian's index: historical case NN maps to task ``gen-NN``."""
        default = [{"commitment": commitment, "task_id": f"gen-{index:02d}"}
                   for index, commitment in enumerate(self.world.hists)]
        return canon({"schema": "cloe-w2-council-historical-index-v1", "history_sha256": sha(self.world.history_raw),
                      "catalog_sha256": sha(self.catalog_raw), "entries": default if entries is None else entries,
                      **fields})

    def receipt(self, set_name: str, round_: int, *, verdicts: tuple[str, str, str] = ("feasible",) * 3,
                **fields: Any) -> tuple[str, bytes]:
        """A probe receipt for the set's current drafts, named as the probe writes it.

        Its census and record verdict agree with ``verdicts`` (``record_census``) unless ``fields`` replaces them.
        """
        feasible = all(verdict == "feasible" for verdict in verdicts)
        document = {
            "schema": receipt_module.RECEIPT_SCHEMA, "set": set_name, "round": round_,
            "probe_tool_sha256": receipt_module.probe_tool_sha256(), "allocation_sha256": ALLOCATION_V2_SHA256,
            "census": record_census(feasible=feasible), "verdict": "feasible" if feasible else "infeasible",
            "cohort": self.cohort(),
            "drafts": [{"slot": slot, "commitment": descriptor(row), "verdict": verdict,
                        "routes": planned_routes(slot)}
                       for slot, row, verdict in zip(SLOTS, self.sets[set_name], verdicts, strict=True)],
            **fields,
        }
        return f"probe-receipt-{set_name}-{round_}.json", canon(document)

    def receipts(self) -> list[tuple[str, bytes]]:
        return [self.receipt("A", 1, verdicts=("feasible", "pinned_mismatch", "feasible")), self.receipt("A", 2),
                self.receipt("B", 1)]

    def write(self, documents: dict[str, bytes]) -> dict[str, Path]:
        """Write ``documents`` under ``root/inputs`` and return the option-to-path map."""
        inputs = self.root / "inputs"
        inputs.mkdir(exist_ok=True)
        paths = {name: inputs / f"{name}.json" for name in documents}
        for name, raw in documents.items():
            paths[name].write_bytes(raw)
        return paths
