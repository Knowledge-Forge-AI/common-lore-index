"""W2 held-out entry registry and matched candidate closure (ADR 0240 decision 2).

The W2 matched candidate closure is ``candidate_source_files`` together with every repository module the registered
W2 held-out entry points reach through static imports, resolved in the runtime ``sys.path`` order: ``tools/`` (the
script directory) first, then ``src/main/python`` and ``src/test/support/python`` as ``PYTHONPATH`` gives them. The
walk is the unmodified W5 walker in ``w5_static_import_closure``, so the closure contains W5-owned modules (ADR 0240,
Consequences). No W2 held-out entry may reach ``common_lore_index_test_support``; a walk that does is refused rather
than recorded. Both functions read the registry at call time and take no entry override.

``W2_ENTRIES`` holds this closure module, which every W2 role imports to recompute ``matched_closure``, and the
held-out entry modules registered so far: the council intake and the source attestation (W2-BUILD-2), reduce,
select and source projection (W2-BUILD-3), and the catalog and sealer (W2-BUILD-5), which reaches the matched binding
and the mixed request projection and so brings their ``src/main`` imports into the closure. Each phase that adds a
held-out entry point registers it here and updates the pinned registry test.

W2-BUILD-9 appends the rank engine, ``retrieval_evaluation_w2_rank_engine``, which reaches the mixed ranking and the
ported owned-rank drafts. Entries are appended in phase order, so the registry is distinct but no longer sorted.

W2-BUILD-10 appends the rank launch, ``retrieval_evaluation_w2_rank_launch``, which reaches the grant and rank exit
schemas, the persisted rank inputs, the in-tree supervisor and the rank role entry.

W2-BUILD-12 appends the custodian CLI, ``retrieval_evaluation_w2_custody_main``, which reaches every run-order step,
and the live rank role bootstrap, ``retrieval_evaluation_w2_rank_role_live``, which the grant's recipe runs by path
and which reaches the live store and native routes.

W2-RERUN-1 (ADR 0241) appends the cell probe, ``retrieval_evaluation_w2_cell_probe``, which reaches the witness's
live seam, the mixed request projection and the slot-v2 cell reader.
W2-RERUN-2 appends the gold reachability census, ``retrieval_evaluation_w2_reachability``, which reaches its
read-only graph and FTS census SQL and the product's accepted-publication helpers.
W2-RERUN-3 appends the cell feasibility record, ``retrieval_evaluation_w2_cell_feasibility``, which reaches the
cell probe and the reachability census, and selection v2, ``retrieval_evaluation_w2_reselect``.
W2-RERUN-2A appends the route returnability census, ``retrieval_evaluation_w2_route_reach``, its read-only route
census SQL, ``retrieval_evaluation_w2_route_sql``, and the descriptor-only query paths,
``retrieval_evaluation_w2_query_paths``, which reach the arm adapters' dispatch helpers and the product's
navigation admission and location readers.
W2-RERUN-4 appends the feasibility record reader that binding v3 uses,
``retrieval_evaluation_w2_cell_record``, and the seal's step 4b checks, ``retrieval_evaluation_w2_seal_cells``.
W2-RERUN-6 appends the custodian reach diagnosis, ``retrieval_evaluation_w2_reach_diagnosis``, which reaches route
returnability, the query paths and the witness's pinned file-node read.
W2-RERUN-5 appends the custodian's step 4b, ``retrieval_evaluation_w2_custody_cells``, which reaches the feasibility
record and the custody build step helpers.
W2-SUPP-1 (ADR 0242) appends the supplement custodian CLI, ``retrieval_evaluation_w2_replacement``, which reaches the
replacement pool, screen and lint modules, the views module's body-materializability rule and the catalog mapping.
W2-SUPP-1B adds no entry: the same CLI also reaches the probe-receipt module, the echo and source-overlay checks and
the council case-file module.
W2-SUPP-2 (ADR 0242, ADR 0243) appends the custodian's replacement ``probe``,
``retrieval_evaluation_w2_replacement_probe``, which reaches the custody chain's catalog, setup, witness and step 4b
functions, and its static inputs and draft classes, ``retrieval_evaluation_w2_replacement_probe_inputs``.
W2-SUPP-2B appends the probe receipt format, writer bytes, reader and tool digest,
``retrieval_evaluation_w2_replacement_receipt``, the single receipt owner that ``probe`` writes with and W2-SUPP-1's
``ledger`` reads with. W2-SUPP-12 adds no entry.
W2-SUPP-3 adds no entry: the supplement CLI's ``precheck`` and ``compose`` steps reach the compose module,
``retrieval_evaluation_w2_supplement_compose``, which reaches the council intake's readers.
W2-SUPP-4 adds no entry: the cohort's seal reaches the v3 seal inputs, ``retrieval_evaluation_w2_seal_supplement``,
and the custody module reaches custody record v3's section checks, ``retrieval_evaluation_matched_custody_supplement``.
"""

from __future__ import annotations

from pathlib import Path

from retrieval_evaluation_source_closure import candidate_source_files
from w5_static_import_closure import static_closure

W2_ROOTS: tuple[str, ...] = ("tools", "src/main/python", "src/test/support/python")
W2_ENTRIES: tuple[str, ...] = (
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
_TEST_SUPPORT_PREFIX = "src/test/support/python/"


def entry_closure(repo: Path) -> dict[str, bytes]:
    """Repository-relative path to working-tree bytes for every module ``W2_ENTRIES`` reach statically."""
    files = static_closure(repo, W2_ROOTS, W2_ENTRIES)
    if any(name.startswith(_TEST_SUPPORT_PREFIX) for name in files):
        raise ValueError("w2_closure_test_support")
    return files


def matched_closure(repo: Path) -> dict[str, bytes]:
    """The W2 matched candidate closure: ``candidate_source_files`` united with the entry closure, path-sorted."""
    files = dict(candidate_source_files(repo))
    for name, raw in entry_closure(repo).items():
        if files.setdefault(name, raw) != raw:
            raise ValueError("w2_closure_member_conflict")
    return dict(sorted(files.items()))
