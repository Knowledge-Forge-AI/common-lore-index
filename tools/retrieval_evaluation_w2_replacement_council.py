"""W2 supplement council case file and label map: ``council-cases`` and ``label-map`` (W2-SUPP-1; ADR 0242; W2
supplement spec, "Supplement council"; rulings R1 and R2).

**Inputs**, each explicit and digest-bound by the caller: the new pending ledger (``APPROVED_PENDING_LEDGER_SHA256``
at P1), the base pending ledger (``BASE_PENDING_LEDGER_SHA256``), the new inventory and the history (each bound by the
new ledger), the screen inputs (``APPROVED_SCREEN_INPUTS_SHA256``, ``w2_replacement:screen_inputs_digest``) and body
root, the public mixed-v1 catalog and the custodian's historical index. The history's ``catalog_sha256`` must be the
catalog's canonical ASCII digest or its raw-bytes digest (``w2_replacement:council_cases_catalog``).

**Historical index** ``cloe-w2-council-historical-index-v1`` is ``{schema, history_sha256, catalog_sha256, entries}``
with entries ``{commitment, task_id}``. Its digests must be the history's and the history's ``catalog_sha256``, its
entries a bijection from the history's 36 commitments (as the history spells them) onto the catalog's 36 task IDs,
``calibration`` to ``calibration`` and ``exposed_heldout`` to ``held_out`` (``w2_replacement:historical_index``).
Where a commitment's screen-input gold list is complete, its ``(binding, path)`` set must equal its task's
(``w2_replacement:historical_index_gold``).

**Case file** ``cloe-w2-supplement-council-cases-v1`` (canonical ASCII): ``schema``, the six input digests, ``cases``
(``[{label, case}]`` sorted by label bytes, 24 ``N`` and 36 ``H``) and ``judged_pairs``. A case view has exactly
``family``, ``generation``, ``requested_mode``, ``comparability_stratum``, ``question``, ``queries``,
``selected_bindings``, ``gold`` and ``sources``, and every list in it is sorted by canonical ASCII bytes. A candidate's
view comes from its new inventory row; a historical case's from its indexed catalog task (a gold binding is the alias
whose ``binding_id_for_alias`` is the locator's, else ``w2_replacement:council_cases_binding``) and its screen-input
records, whose ``text`` is ``screen_text(read_body(...))`` or null. ``judged_pairs`` are the new ledger's pairs that
involve an added commitment (absent from the base ledger): exactly 339 (``w2_replacement:council_cases_census``), each
``{pair_id, kind, a, b}`` in ledger orientation, sorted by ``pair_id``.

**Labels** are ``N`` or ``H`` and 12 lowercase hex characters from ``secrets`` (injectable for tests), unique across
all 60; a collision is redrawn. The label map is the unchanged ``cloe-w2-council-label-map-v1`` over the new ledger,
naming the case file's digest, entries sorted by label. ``label-map`` reads a map with the intake's ``read_label_map``
against its own declared case-file digest, re-renders the case file with its labels and requires byte equality
(``w2_replacement:label_map_mismatch``). The base case file is never read.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
import re
import secrets
from typing import Any

from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_cohort_rows import read_row
from retrieval_evaluation_w2_council_intake import LABEL_MAP_SCHEMA, read_label_map
from retrieval_evaluation_w2_replacement_screen import body_eligible
from retrieval_evaluation_w2_selection import ALIASES, inventory_rows
from retrieval_evaluation_w2_source_attestation import (
    APPROVED_PROTOCOL_SHA256,
    PendingLedger,
    pair_id,
    read_history,
    read_inventory,
    read_pending_ledger,
)
from retrieval_evaluation_w2_source_screen import read_body, read_screen_inputs, screen_text
from retrieval_supplement_primitives import (
    SupplementError,
    canonical_bytes,
    check_keys,
    digest_bytes,
    fail,
    is_digest,
    require,
    safe_relative_path,
    strict_json,
)

CASES_SCHEMA = "cloe-w2-supplement-council-cases-v1"
INDEX_SCHEMA = "cloe-w2-council-historical-index-v1"
JUDGED_PAIRS = 339
INDEX = "w2_replacement:historical_index"
CATALOG = "w2_replacement:council_cases_catalog"
SPLITS: dict[str, str] = {"calibration": "calibration", "exposed_heldout": "held_out"}
LABEL = re.compile(r"\A[NH][0-9a-f]{12}\Z")
MAX_DRAWS = 1000


@dataclass(frozen=True)
class CouncilInputs:
    """The explicit inputs; the digests are the caller's pins."""

    pending_ledger: bytes
    base_pending_ledger: bytes
    inventory: bytes
    history: bytes
    screen_inputs: bytes
    body_root: Path
    catalog: bytes
    historical_index: bytes
    expected_pending_ledger_sha256: str
    expected_base_sha256: str
    expected_screen_inputs_sha256: str


@dataclass(frozen=True)
class Cases:
    """Everything a case file is rendered from, except the labels."""

    ledger: PendingLedger
    header: dict[str, str]
    views: dict[str, dict[str, Any]]
    judged: tuple[tuple[str, str, str, str], ...]


def _sorted(values: Any) -> list[Any]:
    return sorted(values, key=lambda value: canonical_bytes(value, ascii_only=True))


def candidate_view(row: Mapping[str, Any]) -> dict[str, Any]:
    """A candidate's case view from its inventory row (which holds the row contract)."""
    return {
        "family": row["family"], "generation": row["generation"], "requested_mode": row["requested_mode"],
        "comparability_stratum": row["comparability_stratum"], "question": row["question"],
        "queries": _sorted({plan["query"] for plan in row["query_plan"].values() if plan["query"]}),
        "selected_bindings": _sorted(row["selected_bindings"]),
        "gold": _sorted({"binding": gold["binding"], "path": gold["relative_path"], "start_line": gold["start_line"],
                         "end_line": gold["end_line"], "relevance_grade": gold["relevance_grade"],
                         "note": gold["evidence"]} for gold in row["gold_targets"]),
        "sources": _sorted({"binding": record["binding"], "path": record["relative_path"],
                            "generation": record["generation"],
                            "eligible": body_eligible(record, row["selected_bindings"]),
                            "text": record["content"]} for record in row["source_records"]),
    }


def gold_alias(binding_id: object) -> str:
    """The mixed-v1 alias whose ``binding_id_for_alias`` is ``binding_id``."""
    aliases = [alias for alias in ALIASES if binding_id_for_alias(alias) == binding_id]
    require(len(aliases) == 1, "w2_replacement:council_cases_binding")
    return aliases[0]


def _text(root: Path, body: object) -> str | None:
    raw = read_body(root, safe_relative_path(body)) if body is not None else None
    return screen_text(raw) if raw is not None else None


def historical_view(task: Mapping[str, Any], entry: Mapping[str, Any], root: Path) -> dict[str, Any]:
    """A historical case's view from its catalog task and its validated screen-input entry."""
    query = task["permitted_query_plan"]["query"]
    require(type(query) is str, CATALOG)
    return {
        "family": task["family"], "generation": task["generation"], "requested_mode": task["requested_mode"],
        "comparability_stratum": task["comparability_stratum"], "question": task["question"],
        "queries": [query], "selected_bindings": _sorted(task["selected_bindings"]),
        "gold": _sorted({"binding": gold_alias(target["locator"]["binding_id"]),
                         "path": target["locator"]["source_relative_path"],
                         "start_line": target["locator"]["start_line"], "end_line": target["locator"]["end_line"],
                         "relevance_grade": target["relevance_grade"], "note": target["rationale"]}
                        for target in task["gold_targets"]),
        "sources": _sorted({"binding": record["binding"], "path": record["path"], "generation": None,
                            "eligible": record["eligible"], "text": _text(root, record["body"])}
                           for record in entry["records"]),
    }


def read_catalog(raw: bytes, catalog_sha256: object) -> dict[str, dict[str, Any]]:
    """The catalog's tasks by ID; its canonical or raw digest must be the history's ``catalog_sha256``."""
    try:
        document = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
        digests = {digest_bytes(raw), digest_bytes(canonical_bytes(document, ascii_only=True))}
        tasks = {task["task_id"]: task for task in document["tasks"]}
        require(len(tasks) == len(document["tasks"]) and all(type(name) is str for name in tasks), CATALOG)
    except (SupplementError, AttributeError, KeyError, TypeError):
        fail(CATALOG)
    require(catalog_sha256 in digests, CATALOG)
    return tasks


def read_historical_index(raw: bytes, history_raw: bytes, catalog_sha256: str,
                          tasks: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """Historical commitment to catalog task ID: a split-preserving bijection over the history and the catalog."""
    history = strict_json(history_raw, maximum_bytes=MAX_JSON_BYTES)
    split_of = {commitment: split for split in SPLITS for commitment in history[split]}
    try:
        document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES),
                              ("schema", "history_sha256", "catalog_sha256", "entries"), INDEX)
        entries = [check_keys(entry, ("commitment", "task_id"), INDEX) for entry in document["entries"]]
    except (SupplementError, TypeError):
        fail(INDEX)
    require(document["schema"] == INDEX_SCHEMA and document["history_sha256"] == digest_bytes(history_raw)
            and document["catalog_sha256"] == catalog_sha256
            and all(type(entry["commitment"]) is str and type(entry["task_id"]) is str for entry in entries), INDEX)
    index = {entry["commitment"]: entry["task_id"] for entry in entries}
    require(len(index) == len(entries) == len(set(index.values())) and set(index) == set(split_of)
            and set(index.values()) == set(tasks)
            and all(tasks[task].get("split") == SPLITS[split_of[commitment]] for commitment, task in index.items()),
            INDEX)
    return index


def prepare(inputs: CouncilInputs) -> Cases:
    """Read and check every input; build every case view and the judged pairs."""
    ledger = read_pending_ledger(inputs.pending_ledger, expected_sha256=inputs.expected_pending_ledger_sha256,
                                 expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    base = read_pending_ledger(inputs.base_pending_ledger, expected_sha256=inputs.expected_base_sha256,
                               expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    inventory_rows(inputs.inventory)
    rows = read_inventory(inputs.inventory, ledger)
    read_history(inputs.history, ledger)
    catalog_sha256 = strict_json(inputs.history, maximum_bytes=MAX_JSON_BYTES).get("catalog_sha256")
    require(is_digest(catalog_sha256), CATALOG)
    tasks = read_catalog(inputs.catalog, catalog_sha256)
    require(digest_bytes(inputs.screen_inputs) == inputs.expected_screen_inputs_sha256,
            "w2_replacement:screen_inputs_digest")
    screened = read_screen_inputs(inputs.screen_inputs, ledger_sha256=ledger.sha256,
                                  commitments=frozenset(ledger.candidates + ledger.historical),
                                  body_root=inputs.body_root)
    entries = strict_json(inputs.screen_inputs, maximum_bytes=MAX_JSON_BYTES)["cases"]
    index = read_historical_index(inputs.historical_index, inputs.history, catalog_sha256, tasks)
    views = {commitment: candidate_view(read_row(row)) for commitment, row in rows.items()}
    for commitment, name in index.items():
        try:
            views[commitment] = historical_view(tasks[name], entries[commitment], inputs.body_root)
        except (AttributeError, KeyError, TypeError):
            fail(CATALOG)
        if screened[commitment].gold_complete:
            require(set(screened[commitment].gold) == {(gold["binding"], gold["path"])
                                                       for gold in views[commitment]["gold"]},
                    "w2_replacement:historical_index_gold")
    added = set(ledger.candidates) - set(base.candidates)
    judged = tuple(sorted((pair_id(ledger.sha256, kind, left, right), kind, left, right)
                          for kind, left, right in ledger.pairs() if left in added or right in added))
    require(len(judged) == JUDGED_PAIRS, "w2_replacement:council_cases_census")
    header = {"pending_ledger_sha256": ledger.sha256, "inventory_sha256": digest_bytes(inputs.inventory),
              "history_sha256": digest_bytes(inputs.history), "screen_inputs_sha256": digest_bytes(inputs.screen_inputs),
              "catalog_sha256": catalog_sha256, "historical_index_sha256": digest_bytes(inputs.historical_index)}
    return Cases(ledger, header, views, judged)


def render(cases: Cases, labels: Mapping[str, str]) -> bytes:
    """The canonical ASCII case file under ``labels`` (commitment to label)."""
    return canonical_bytes({
        "schema": CASES_SCHEMA, **cases.header,
        "cases": sorted(({"label": labels[commitment], "case": view} for commitment, view in cases.views.items()),
                        key=lambda row: row["label"].encode("ascii")),
        "judged_pairs": [{"pair_id": identifier, "kind": kind, "a": labels[left], "b": labels[right]}
                         for identifier, kind, left, right in cases.judged],
    }, ascii_only=True)


def label_map_bytes(ledger: PendingLedger, council_cases_sha256: str, labels: Mapping[str, str]) -> bytes:
    """The unchanged ``cloe-w2-council-label-map-v1``, entries sorted by label."""
    entries = sorted(({"label": label, "commitment": commitment} for commitment, label in labels.items()),
                     key=lambda entry: entry["label"].encode("ascii"))
    return canonical_bytes({"schema": LABEL_MAP_SCHEMA, "pending_ledger_sha256": ledger.sha256,
                            "council_cases_sha256": council_cases_sha256, "entries": entries}, ascii_only=True)


def draw_labels(ledger: PendingLedger, draw: Callable[[], str] = lambda: secrets.token_hex(6)) -> dict[str, str]:
    """Fresh opaque labels: ``N`` for the 24 candidates, ``H`` for the 36 historical cases; collisions redrawn."""
    labels: dict[str, str] = {}
    for prefix, commitments in (("N", ledger.candidates), ("H", ledger.historical)):
        for commitment in commitments:
            for _ in range(MAX_DRAWS):
                label = prefix + draw()
                require(LABEL.match(label) is not None, "w2_replacement:labels")
                if label not in labels.values():
                    labels[commitment] = label
                    break
            else:
                fail("w2_replacement:labels")
    return labels


def council_cases(inputs: CouncilInputs, draw: Callable[[], str] | None = None) -> tuple[bytes, bytes]:
    """The case file and its label map; the map is read back with the intake's reader before returning."""
    cases = prepare(inputs)
    labels = draw_labels(cases.ledger) if draw is None else draw_labels(cases.ledger, draw)
    case_raw = render(cases, labels)
    map_raw = label_map_bytes(cases.ledger, digest_bytes(case_raw), labels)
    read_label_map(map_raw, cases.ledger, expected_council_cases_sha256=digest_bytes(case_raw))
    return case_raw, map_raw


def verify_label_map(inputs: CouncilInputs, case_raw: bytes, map_raw: bytes) -> dict[str, str]:
    """Read the map against its declared case-file digest, re-render, and require byte equality."""
    cases = prepare(inputs)
    document = strict_json(map_raw, maximum_bytes=MAX_JSON_BYTES)
    declared = document.get("council_cases_sha256") if isinstance(document, dict) else None
    require(is_digest(declared), "w2_replacement:label_map_mismatch")
    by_label = read_label_map(map_raw, cases.ledger, expected_council_cases_sha256=str(declared))
    labels = {commitment: label for label, commitment in by_label.items()}
    candidates = set(cases.ledger.candidates)
    require(all(LABEL.match(label) is not None and label.startswith("N") == (commitment in candidates)
                for commitment, label in labels.items()), "w2_replacement:labels")
    require(render(cases, labels) == case_raw and digest_bytes(case_raw) == declared,
            "w2_replacement:label_map_mismatch")
    return {"council_cases_sha256": digest_bytes(case_raw), "label_map_sha256": digest_bytes(map_raw)}
