"""W2 supplement static draft check: ``lint`` (W2-SUPP-1; ADR 0242 decision 2; W2 supplement spec, "Lint"; rulings
R3, R4, R6 and R9).

``lint`` runs over one draft set against the retained rows, the history, the withdrawn rows and the other set, and
returns the failing check names per draft (``A1``, ``A4``, ``A10`` or the B names). Its inputs are the base pending
ledger and inventory, with the history and its catalog (authenticated as ``ledger`` does, including the base pair
values, W2-SUPP-6), attempt 2's exclusions (the withdrawn rows), the base screen
inputs and body root (the only in-tree source of the 36 historical cases' records and gold locators; the history
itself holds only commitments), the allocation (``selection.read_allocation`` against the caller's pin, which the CLI
reads from ``selection.APPROVED_ALLOCATION_SHA256`` at call time), the echo catalog against the caller's
``ECHO_CATALOG_SHA256`` and the two sets. Both sets are the probe's ``cloe-w2-replacement-draft-set-v1``, read by
``probe_inputs.draft_set_rows``: the set under its own label and the other set under the other label
(``w2_replacement:drafts``; prompter ruling (d), W2-SUPP-3). That reader does not apply the row contract, so a row
that fails it is reported as ``shape`` for its draft.

**Body materializability** is the views module's own ``_can_materialize_raw_body`` (imported, not copied) under the
setup's policy, ``build_mixed_v1_projection_policy()``, on a manifest binding and artifact that mirror what capture
records for the setup homes (``retrieval_evaluation_mixed_homes``): source kind ``local-directory``, the home's role,
privacy and retention, and artifact privacy ``raw_source`` as ``source_sealer`` assigns. A record is **captured** when
no discovery exclusion matches its path (the defaults and companion's ``excluded_cache``).

**Checks**, in ``CHECKS`` order (``SLOT_CHECKS`` apply to one slot only):

- ``shape`` (brief rule 1): the row contract (``cohort_rows.read_row``, which applies the ``_source_entry`` path and
  size rules), no ``generated`` path component, no repeated ``(binding, path, generation)``, and no
  ``casefold_collision`` or ``parent_collision`` among the draft's own records with the generation-1 carry. A draft
  that fails ``shape`` is checked for ``identity`` only, because the other checks need a readable row.
- ``identity`` (brief rule 3): exact and normalized content digests (the screen's own normalization), ``(binding,
  path)`` and gold locators, against the retained, historical and withdrawn cases, the set's other drafts and every
  draft of the other set; and a path in both generations of the draft must change its content.
- ``binding_scope`` (brief rule 4): slot 10 selects exactly ``["feeds"]``, slots 1 and 4 select within ``core`` and
  ``companion``, and every source record lies in a selected binding.
- ``metadata_binding``: a guard; no ``feeds`` or ``mailbox`` record is body-materializable.
- ``overlay``: ``_documents``'s ``conflicting_source``, ``casefold_collision`` and ``parent_collision`` over the draft
  paired with every retained row and every readable draft of a different slot, counted only when a draft key is
  involved (``retrieval_evaluation_w2_replacement_sources``).
- ``shell_nix_gold`` (slot 1): at least one positive gold; each is one line, in a selected ``core`` or ``companion``
  record that exists, is captured and body-materializable, with a ``shell`` or ``nix`` suffix in the imported
  ``SUPPORTED_TEXT_FORMATS``; every allocation-pinned arm's query occurs on that line.
- ``cross_source`` (slot 1): the four pinned arms share one query Q, and its token T is defined, by the suffix
  patterns, in a generation-1 ``core`` or ``companion`` record of the draft whose path is not a gold path.
- ``direct_role_gold`` (slot 4): at least one positive gold; each is in a selected ``core`` or ``companion`` record
  that exists, is captured and body-materializable, with a ``python`` or ``markdown`` suffix.
- ``feeds_gold`` (slot 10): exactly one positive gold; every gold is ``feeds``, generation 2, with null lines, on an
  explicit generation-2 ``feeds`` record of the draft that is new or changed from its generation-1 record.
- ``allocation_row``: ``cohort_tasks.map_task`` against the slot's allocation v2 row and cells passes; it checks
  family, generation, route profile and ``check_arms`` (the spec's rule) and also the gold range, the wire plans and
  the task schema, which the catalog step would otherwise refuse only after the probe.
- ``echo`` (brief rule 5; ``retrieval_evaluation_w2_replacement_echo``): reported as ``echo:query`` (q > 1) and
  ``echo:gold_path`` (p > 0).

The verdict is ``pass`` with no failing check and ``fail`` otherwise. The result names checks and slots only, never
content.
"""


from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import hashlib
from pathlib import Path, PurePosixPath
from typing import Any

from common_lore_index.artifacts import ManifestArtifact, ManifestBinding
from common_lore_index.artifacts.references import ArtifactLocator, ArtifactReference
from common_lore_index.graph._discovery_selection import DEFAULT_DISCOVERY_EXCLUDE_PATHS, first_matching_exclude
from common_lore_index.retrieval.projection_policy import SUPPORTED_TEXT_FORMATS
from common_lore_index.storage.staging_family_contracts import PrivacyClassification
from retrieval_evaluation_mixed_policy import binding_id_for_alias, build_mixed_v1_projection_policy
from retrieval_evaluation_views import _can_materialize_raw_body
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_cohort_rows import FTS, NATIVE, PROJECTION_ARMS, read_row
from retrieval_evaluation_w2_cohort_tasks import map_task, row_documents
import retrieval_evaluation_w2_replacement_echo as echo
import retrieval_evaluation_w2_replacement_pool as pool
from retrieval_evaluation_w2_replacement_probe_inputs import draft_set_rows
from retrieval_evaluation_w2_replacement_sources import defines, defining_token, overlay_codes, own_collisions
from retrieval_evaluation_w2_selection import read_allocation
from retrieval_evaluation_w2_source_screen import BODY_BINDINGS, SourceCase, _normalized_digest, read_screen_inputs
from retrieval_supplement_primitives import SupplementError, digest_bytes, require, strict_json

CHECKS: tuple[str, ...] = ("shape", "identity", "binding_scope", "metadata_binding", "overlay", "shell_nix_gold",
                           "cross_source", "direct_role_gold", "feeds_gold", "allocation_row", "echo")
SLOT_CHECKS: dict[str, int] = {"shell_nix_gold": 1, "cross_source": 1, "direct_role_gold": 4, "feeds_gold": 10}
METADATA_BINDINGS: tuple[str, ...] = ("feeds", "mailbox")
FEEDS_SLOT = 10
CROSS_SOURCE_ARMS: tuple[str, ...] = (*PROJECTION_ARMS, NATIVE, FTS)
# (privacy, evidence retention, resolution policy, role, exclude paths) per alias, as the setup homes render them.
HOME_BINDINGS: dict[str, tuple[str, str, str, str, tuple[str, ...]]] = {
    "core": ("public-dev", "full-authorized", "allow-declared", "source", ()),
    "companion": ("public-dev", "full-authorized", "allow-declared", "companion", ("excluded_cache",)),
    "feeds": ("public-dev", "metadata-only", "isolated", "feeds", ()),
    "mailbox": ("private-memory", "metadata-only", "isolated", "mailbox", ()),
}
GOLD_FORMATS: dict[int, frozenset[str]] = {1: frozenset({"shell", "nix"}), 4: frozenset({"python", "markdown"})}
_POLICY = build_mixed_v1_projection_policy()
_SYNTHETIC = "1" * 64


def manifest_binding(alias: str) -> ManifestBinding:
    """The binding capture records for a setup-home alias (``source_sealer``'s field mapping)."""
    privacy, retention, resolution, role, _ = HOME_BINDINGS[alias]
    return ManifestBinding(
        binding_id=binding_id_for_alias(alias), revision=1, snapshot_id=f"snap1:{_SYNTHETIC}",
        source_definition_id=f"src1:mixed-v1-{alias}", source_kind="local-directory",
        acquisition_method="sealed-local-copy", selection_policy_id=f"select1:{_SYNTHETIC}",
        ignore_policy_id=f"ignore1:{_SYNTHETIC}", privacy_policy=privacy, role=role, input_name=alias, alias=alias,
        logical_root=alias, evidence_retention_policy=retention, extractor_profile="default",
        resolution_policy=resolution, repository_scope=f"mixed-v1-{alias}")


def materializable(alias: str, path: str, raw: bytes) -> bool:
    """``_can_materialize_raw_body`` under the setup's policy for one record of a setup-home binding."""
    reference = ArtifactReference(
        content_digest="sha256:" + hashlib.sha256(raw).hexdigest(), size_bytes=len(raw),
        media_type="application/octet-stream", record_format="bytes-v1", privacy=PrivacyClassification.RAW_SOURCE,
        locator=ArtifactLocator("filesystem", "objects/w2-replacement-lint"))
    artifact = ManifestArtifact(binding_id_for_alias(alias), path, reference, False)
    return _can_materialize_raw_body(_POLICY, manifest_binding(alias), artifact)[0]


def captured(alias: str, path: str) -> bool:
    """No discovery exclusion (the defaults, then the home's own) matches the path."""
    return first_matching_exclude(path, (*DEFAULT_DISCOVERY_EXCLUDE_PATHS, *HOME_BINDINGS[alias][4])) is None


@dataclass(frozen=True)
class Fingerprint:
    """The identities brief rule 3 compares."""

    exact: frozenset[str]
    normalized: frozenset[str]
    paths: frozenset[tuple[str, str]]
    gold: frozenset[tuple[str, str]]

    def overlaps(self, other: Fingerprint) -> bool:
        return bool(self.exact & other.exact or self.normalized & other.normalized or self.paths & other.paths
                    or self.gold & other.gold)


def _records(row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The row's well-formed source records; anything else is ``shape``'s to report."""
    records = row.get("source_records")
    return [record for record in records if isinstance(record, dict) and type(record.get("binding")) is str
            and type(record.get("relative_path")) is str and type(record.get("content")) is str
            and type(record.get("generation")) is int] if isinstance(records, list) else []


def row_fingerprint(row: Mapping[str, Any]) -> Fingerprint:
    records = _records(row)
    raws = [record["content"].encode("utf-8") for record in records]
    golds = row.get("gold_targets")
    gold = {(target["binding"], target["relative_path"]) for target in golds if isinstance(target, dict)
            and type(target.get("binding")) is str and type(target.get("relative_path")) is str} \
        if isinstance(golds, list) else set()
    return Fingerprint(frozenset(digest_bytes(raw) for raw in raws if raw),
                       frozenset(value for raw in raws if (value := _normalized_digest(raw)) is not None),
                       frozenset((record["binding"], record["relative_path"]) for record in records), frozenset(gold))


def case_fingerprint(case: SourceCase) -> Fingerprint:
    return Fingerprint(case.values("exact"), case.values("normalized"), case.paths, case.gold)


def readable(row: Any) -> bool:
    try:
        read_row(row)
    except SupplementError:
        return False
    return True


def shape(row: Any) -> bool:
    if not readable(row):
        return False
    keys = [(record["binding"], record["relative_path"], record["generation"]) for record in row["source_records"]]
    return not pool.has_generated_path(row) and len(set(keys)) == len(keys) and not own_collisions(row)


def changes_in_place(row: Mapping[str, Any]) -> bool:
    """A path in both generations of one draft carries different content in each."""
    by_key: dict[tuple[str, str], dict[int, str]] = {}
    for record in _records(row):
        by_key.setdefault((record["binding"], record["relative_path"]), {})[record["generation"]] = record["content"]
    return all(versions.get(1) != versions.get(2) for versions in by_key.values() if len(versions) > 1)


def binding_scope(row: Mapping[str, Any]) -> bool:
    selected = row["selected_bindings"]
    scoped = selected == ["feeds"] if row["slot"] == FEEDS_SLOT else set(selected) <= set(BODY_BINDINGS)
    return scoped and all(record["binding"] in selected for record in row["source_records"])


def metadata_binding(row: Mapping[str, Any]) -> bool:
    return not any(materializable(record["binding"], record["relative_path"], record["content"].encode("utf-8"))
                   for record in row["source_records"] if record["binding"] in METADATA_BINDINGS)


def overlay(row: Mapping[str, Any], neighbours: Sequence[Mapping[str, Any]]) -> bool:
    return not any(overlay_codes(row, other) for other in neighbours if other["slot"] != row["slot"])


def _gold_line(raw: bytes, gold: Mapping[str, Any]) -> bytes | None:
    lines = raw.split(b"\n")
    start = gold["start_line"]
    return lines[start - 1] if type(start) is int and gold["end_line"] == start and 1 <= start <= len(lines) else None


def body_gold(row: Mapping[str, Any], formats: frozenset[str], *, single_line: bool) -> bool:
    """Every positive gold sits in a selected, existing, captured, body-materializable body record of a format."""
    positives = [gold for gold in row["gold_targets"] if gold["relevance_grade"] > 0]
    documents = row_documents(row)
    queries = [plan["query"].encode("utf-8") for plan in row["query_plan"].values()
               if plan["contract_status"] == "allocation_pinned"]
    for gold in positives:
        alias, path = gold["binding"], gold["relative_path"]
        raw = documents.get((row["generation"], alias, path))
        if not (raw is not None and alias in BODY_BINDINGS and alias in row["selected_bindings"]
                and captured(alias, path) and materializable(alias, path, raw)
                and SUPPORTED_TEXT_FORMATS.get(PurePosixPath(path).suffix.lower()) in formats):
            return False
        if single_line:
            line = _gold_line(raw, gold)
            if line is None or not all(query and query in line for query in queries):
                return False
    return bool(positives)


def cross_source(row: Mapping[str, Any]) -> bool:
    """The pinned arms share Q, and Q's token is defined in a generation-1 body record that is not a gold path."""
    queries = {row["query_plan"][arm]["query"] for arm in CROSS_SOURCE_ARMS}
    token = defining_token(next(iter(queries))) if len(queries) == 1 else None
    golds = {gold["relative_path"] for gold in row["gold_targets"]}
    return token is not None and any(
        record["generation"] == 1 and record["binding"] in BODY_BINDINGS and record["relative_path"] not in golds
        and defines(record["relative_path"], record["content"], token) for record in row["source_records"])


def feeds_gold(row: Mapping[str, Any]) -> bool:
    """One positive whole-record ``feeds`` gold in generation 2, on a record the draft adds or changes there."""
    golds = row["gold_targets"]
    contents = {(record["generation"], record["binding"], record["relative_path"]): record["content"]
                for record in row["source_records"]}
    for gold in golds:
        path = gold["relative_path"]
        added = contents.get((2, "feeds", path))
        if not ((gold["binding"], gold["generation"], gold["start_line"], gold["end_line"]) == ("feeds", 2, None, None)
                and added is not None and contents.get((1, "feeds", path)) != added):
            return False
    return sum(gold["relevance_grade"] > 0 for gold in golds) == 1


def allocation_row(row: Mapping[str, Any], case: Mapping[str, Any], cells: Mapping[str, Any]) -> bool:
    try:
        map_task(row, row["slot"], case, cells)
    except SupplementError:
        return False
    return True


@dataclass(frozen=True)
class Context:
    """Everything a draft is compared with, and the allocation."""

    others: tuple[Fingerprint, ...]
    neighbours: tuple[Mapping[str, Any], ...]
    planned: dict[int, Mapping[str, Any]]
    cells: dict[str, Any]


def draft_checks(row: Any, context: Context, peers: Sequence[Fingerprint]) -> list[str]:
    """The failing check names of one draft, in ``CHECKS`` order."""
    failing: list[str] = []
    readable_row = shape(row)
    if not readable_row:
        failing.append("shape")
    mine = row_fingerprint(row)
    if any(mine.overlaps(other) for other in (*context.others, *peers)) or not changes_in_place(row):
        failing.append("identity")
    if not readable_row:
        return failing
    slot = row["slot"]
    tests: dict[str, Callable[[], bool]] = {
        "binding_scope": lambda: binding_scope(row),
        "metadata_binding": lambda: metadata_binding(row),
        "overlay": lambda: overlay(row, context.neighbours),
        "shell_nix_gold": lambda: body_gold(row, GOLD_FORMATS[1], single_line=True),
        "cross_source": lambda: cross_source(row),
        "direct_role_gold": lambda: body_gold(row, GOLD_FORMATS[4], single_line=False),
        "feeds_gold": lambda: feeds_gold(row),
        "allocation_row": lambda: allocation_row(row, context.planned[slot], context.cells),
    }
    failing += [name for name, test in tests.items() if SLOT_CHECKS.get(name, slot) == slot and not test()]
    return failing + echo.draft_failures(row)


@dataclass(frozen=True)
class LintInputs:
    """The explicit inputs; the digests are the caller's pins."""

    set_name: str
    drafts: bytes
    other_drafts: bytes
    base_pending_ledger: bytes
    base_inventory: bytes
    history: bytes
    catalog: bytes
    exclusions: bytes
    base_screen_inputs: bytes
    base_body_root: Path
    allocation: bytes
    echo_catalog: bytes
    expected_base_sha256: str
    expected_allocation_sha256: str
    expected_echo_sha256: str


def _allocation(raw: bytes, expected: str) -> tuple[dict[int, Mapping[str, Any]], dict[str, Any]]:
    read_allocation(raw, expected_allocation=expected)
    allocation = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    targets = allocation.get("targets")
    require(isinstance(targets, list) and all(isinstance(target, dict) and isinstance(target.get("cell"), dict)
                                              for target in targets), "w2_replacement:allocation")
    return ({case["slot"]: case for case in allocation["planned_cases"]},
            {target["id"]: target["cell"] for target in targets})


def lint(inputs: LintInputs) -> dict[str, Any]:
    """The lint result: the set, failing check names per draft and the verdict."""
    require(inputs.set_name in pool.SETS, "usage")
    base = pool.read_base(inputs.base_pending_ledger, inputs.base_inventory, history_raw=inputs.history,
                          catalog_raw=inputs.catalog, expected_ledger_sha256=inputs.expected_base_sha256)
    withdrawn = pool.withdrawn_commitments(base, inputs.exclusions)
    cases = read_screen_inputs(inputs.base_screen_inputs, ledger_sha256=base.ledger.sha256,
                               commitments=frozenset(base.ledger.candidates + base.ledger.historical),
                               body_root=inputs.base_body_root)
    planned, cells = _allocation(inputs.allocation, inputs.expected_allocation_sha256)
    echo.read_echo_catalog(inputs.echo_catalog, expected_sha256=inputs.expected_echo_sha256)
    other_name = next(name for name in pool.SETS if name != inputs.set_name)
    drafts = draft_set_rows(inputs.drafts, inputs.set_name)
    others = draft_set_rows(inputs.other_drafts, other_name)
    retained = tuple(row for commitment, row in base.rows.items() if commitment not in withdrawn)
    context = Context(
        others=(*(row_fingerprint(row) for row in base.rows.values()),
                *(case_fingerprint(cases[commitment]) for commitment in base.ledger.historical),
                *(row_fingerprint(row) for row in others)),
        neighbours=(*retained, *(row for row in (*drafts, *others) if readable(row))),
        planned=planned, cells=cells)
    fingerprints = [row_fingerprint(row) for row in drafts]
    result = {f"{inputs.set_name}{row['slot']}": draft_checks(
        row, context, [print_ for other, print_ in enumerate(fingerprints) if other != index])
        for index, row in enumerate(drafts)}
    return {"set": inputs.set_name, "drafts": result,
            "verdict": "fail" if any(result.values()) else "pass"}
