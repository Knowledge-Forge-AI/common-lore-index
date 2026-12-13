"""Generated W2 cohort world whose step 4b is infeasible at iteration 1 and feasible at iteration 2 (W2-RERUN-5).

``w2_cohort_world.cohort_rows`` with a generation-1 ``mailbox`` record per candidate (as the W2-BUILD-12 rehearsal
has) cannot be feasible. Every ``core`` and ``companion`` file is captured text in the native view, so the
metadata-stratum native floors of slots 1 and 10 observe ``captured_text`` (``pinned_mismatch``). The ``.txt`` gold of
the ``graph_navigation`` floors of slots 4, 6 and 7 is ``not_returnable`` there. These rows change only generated
data, and no tool or status. The witness still needs an indexed ``core`` text file in every generation, and the
attestation still needs its 22 screened candidates (825 body-screen pairs), so:

- **Companion files are unrendered.** Every ``companion`` record moves to ``fixture/cNN/companion.dat``. ``.dat`` is
  not a supported text format, so no view materializes it, while the attestation still screens eligible bodies by
  content, not suffix. ``core.txt`` stays captured text for the witness's per-generation probe.
- **Body gold moves to ``core``.** Each remaining positive row gains a generation-1 ``core`` gold file:
  ``notes.md`` with a Markdown heading on line 1 for slots 4, 6 and 7 (navigation can return a heading), ``gold.txt``
  otherwise. The slot-12 direct handoff's locator and shared token follow it.
- **Slot 1 and slot 10's candidate B** select ``companion`` and ``feeds`` only. Their eligible body becomes an
  unrendered ``companion`` record (still screened) and the gold is a ``feeds`` file: generation-1 ``feeds-g1.txt`` for
  slot 1, the candidate's own generation-2 ``feeds.txt`` for slot 10. Their native scope is extracted metadata only.
- **Slot 10's candidate A**, first of the slot in descriptor order, is shaped like B but also selects ``core`` and owns
  no ``core`` record. Its native scope therefore holds only the co-selected candidates' captured-text ``core`` files.

At iteration 1 the only failing route is A's native route. Attribution records one ``native_surface`` pair of A with
each co-selected candidate and excludes no one. Selection v2 then skips A, because A completes a pair with candidates
already chosen, and picks B, and iteration 2 is ``feasible``. ``w2_cell_feasibility.int.test.py`` asserts both
verdicts. Nothing here is custody data.
"""

from __future__ import annotations

from typing import Any

from common_lore_index_test_support.w2_cohort_world import cohort_rows
from common_lore_index_test_support.w2_council_intake_world import descriptor, words
from common_lore_index_test_support.w2_selection_world import source
from retrieval_evaluation_w2_cell_feasibility import next_exclusions
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
from retrieval_evaluation_w2_cohort_rows import NATIVE

NAVIGATION_SLOTS = (4, 6, 7)
METADATA_SLOTS = (1, 10)
SLOT_10 = (18, 19)


def mailbox_rows() -> list[dict[str, Any]]:
    """The W2-BUILD-12 rehearsal rows: ``cohort_rows`` with a generation-1 ``mailbox`` record per candidate."""
    rows = cohort_rows()
    for index, row in enumerate(rows):
        row["source_records"].append(source("mailbox", f"fixture/c{index:02d}/mailbox.txt", 1, "distractor",
                                            words(f"cm{index}")))
    return rows


def _gold(row: dict[str, Any], binding: str, path: str, generation: int) -> None:
    row["gold_targets"][0].update(binding=binding, relative_path=path, generation=generation, start_line=1, end_line=1)


def _metadata_only(row: dict[str, Any], tag: str, gold: str, generation: int) -> None:
    """Select ``companion`` and ``feeds`` only; the eligible body stays screened as an unrendered ``companion``."""
    row["selected_bindings"] = ["companion", "feeds"]
    for record in row["source_records"]:
        if record["binding"] == "core" and record["role"] == "eligible":
            record.update(binding="companion", relative_path=f"{tag}/companion-body.dat")
    _gold(row, "feeds", gold, generation)


def _rows(candidate_a: int) -> list[dict[str, Any]]:
    rows = mailbox_rows()
    for index, row in enumerate(rows):
        tag = f"fixture/c{index:02d}"
        for record in row["source_records"]:
            if record["binding"] == "companion":
                record["relative_path"] = f"{tag}/companion.dat"
        if not row["gold_targets"]:
            continue
        if row["slot"] == 1:
            row["source_records"].append(source("feeds", f"{tag}/feeds-g1.txt", 1, "distractor", words(f"cg{index}")))
            _metadata_only(row, tag, f"{tag}/feeds-g1.txt", 1)
        elif row["slot"] == 10 and index != candidate_a:
            _metadata_only(row, tag, f"{tag}/feeds.txt", 2)
        elif row["slot"] == 10:
            _metadata_only(row, tag, f"{tag}/feeds.txt", 2)
            row["selected_bindings"] = ["companion", "core", "feeds"]
            row["source_records"] = [record for record in row["source_records"] if record["binding"] != "core"]
        else:
            heading = row["slot"] in NAVIGATION_SLOTS
            path = f"{tag}/notes.md" if heading else f"{tag}/gold.txt"
            content = words(f"cn{index}")
            if heading:
                content = f"# Notes{index:02d} heading cn{index}h\n\n{content}"
            row["source_records"].append(source("core", path, 1, "distractor", content))
            _gold(row, "core", path, 1)
            if row["intended_match_surface"] == "direct_handoff":
                for arm, plan in row["query_plan"].items():
                    plan["query"] = f"core:{path}:1-1" if arm == NATIVE else f"cn{index}w0"
    return rows


def feasible_rows() -> list[dict[str, Any]]:
    """The rows above, with A the slot-10 candidate that sorts first in descriptor order once its row is written."""
    for candidate_a in SLOT_10:
        rows = _rows(candidate_a)
        if min(SLOT_10, key=lambda index: descriptor(rows[index])) == candidate_a:
            return rows
    raise ValueError("generated slot-10 rows give no descriptor-first candidate A")


def slot_10(rows: list[dict[str, Any]]) -> tuple[str, str]:
    """The descriptor commitments of slot 10's candidates A and B."""
    first, second = sorted(descriptor(rows[index]) for index in SLOT_10)
    return first, second


def exclusions_chain(*iterations: tuple[str, ...]) -> list[bytes]:
    """Generated cumulative exclusions documents, one per iteration, each excluding the given commitments.

    Each document is written by the step 4b writer itself (``next_exclusions``), so every one passes the reader.
    """
    documents: list[bytes] = []
    previous = EMPTY_EXCLUSIONS
    for number, commitments in enumerate(iterations, start=1):
        previous = next_exclusions(previous, {(name, "not_completed") for name in commitments}, set(), number)
        documents.append(previous)
    return documents
