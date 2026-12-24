# W2 rerun: cell feasibility, gold reachability and attempt 2

Status: accepted under
[ADR 0241](../adr/2026/12/0241-w2-rerun-cell-feasibility-and-reachability.md),
which amends [ADR 0240](../adr/2026/12/0240-w2-successor-build-custody-and-binding.md).
This spec extends [the W2 successor build spec](cloe-w2-successor-build-v1.md).
Everything there still holds unless this spec says otherwise. Building these
tools authorizes no custody step. Each custody step needs the maintainer
approval listed under "Run order (attempt 2)". Attempt 3 is specified in
[the W2 supplement spec](cloe-w2-supplement-v1.md).

## Scope

**In scope:**

- custody step 4b (`cells`): cell feasibility and gold reachability on the
  live setup;
- the exclusions document, attribution and selection v2;
- binding v3, custody record v2 and the seal refusals;
- the read-only `diagnose` subcommand;
- the attempt-2 run order, iteration recovery and re-pins.

**Out of scope:**

- any change to the criteria, allocation, floors, cells, required floors,
  schedule, cost rules, invariants or fixed-denominator diagnostic;
- `src/main`, `pyproject.toml` and any file pinned by
  `tools/w5_native_qualification_host_closure.json` or
  `tools/w5_role_sources/source-map-v1.json`, including
  `retrieval_evaluation_native.py`, `retrieval_evaluation_views.py`,
  `retrieval_evaluation_grading.py`, `retrieval_evaluation_schema.py`,
  `retrieval_evaluation_scope.py` and `retrieval_evaluation_mixed_policy.py`;
- the view witness's behaviour (`retrieval_evaluation_w2_view_witness.py`
  and `retrieval_evaluation_w2_view_probes.py` are not edited);
- any attempt-1 case text, inventory, journal, custody root or scorecard
  (implementation and review dispatches use generated fixtures only).

## Plan disposition

The design dispatch's plan was **amended**, not accepted as written. Its core
choices are kept:

- step 4b runs every route through the live adapters with a nonce query;
- an infeasible membership is handled by ineligibility, not by re-derivation;
- reachability is a locator-only witness;
- attempt 2 uses fresh roots.

Each plan-review finding was dispositioned as follows:

| Finding | Disposition |
|---|---|
| 1. Feasibility depends on the cohort | Accepted. ADR 0241 decision 2 attributes each failure to its contributors: an intrinsic failure excludes the task's candidate, and an interaction failure records an incompatible set. W2-RERUN-1 and W2-RERUN-3 test a captured-text file contributed by a co-selected candidate. |
| 2. Reachability must use the grader's semantics | Accepted. Reachability uses `_locator_matches_gold`. The witness's containment rule is unchanged. |
| 3. Graph coverage is wider than the file node | Accepted. The graph read is a census of every node location at the gold path. The file-node lookup survives only as a field of `diagnose`. |
| 4. R2 digest equality | Accepted. Empty exclusions emit byte-identical selection v1, and a test checks exact bytes. |
| 5. Exposure and credibility | Accepted. ADR 0241 Consequences states it outright. |
| 6. Direct-handoff routes before the seal | Accepted, with a justification. Only cell fields and execution state are kept, and hits are discarded before any other reading. |
| 7. Hit-dependent native failure paths | Accepted. They are named in ADR 0241 and under "This spec would be wrong if". |
| 8. Amendment scope | Accepted. ADR 0241 Status names the eligibility rules it amends, and the overlap receipt stays attestation-only. |
| 9. Retention and `W2_ENTRIES` | Accepted. Every phase lists both. |
| 10. Naming | Accepted. The step is `cells`, and its codes are `w2_cell_feasibility:*` and `w2_cell_exclusions:*`. |

The plan's separate diagnosis root with `w2diag_*` databases is replaced.
`diagnose` runs on iteration 1 of attempt 2, which rebuilds the attempt-1
cohort anyway.

The closeout amended the reviewed product. It dispositioned each work-review
finding as follows:

| Finding | Disposition |
|---|---|
| 1. No working path for selection v2 | Accepted. W2-RERUN-3 extends the projection reader to accept v2. W2-RERUN-4 makes `cohort.chain` and the seal take the consumed exclusions document. W2-RERUN-5 edits `custody_build.select`. Binding v3 pins `cell_exclusions`. |
| 2. One-sided bias statement | Accepted, with the rule split. Unreachable planned gold excludes a case only on a baseline arm. On a non-baseline arm the case is kept and counted. ADR 0241 decision 3 states the bias in both directions. |
| 3. Attribution not causal | Accepted. Native surface failures are attributed to the candidates that supply a non-metadata scoped file, with pairwise incompatibility. Other failures that cannot be isolated are `unattributed`. |
| 4. Probe refusal code and slot dict | Accepted. Step 4b calls `view_probes._execute` in its own guard, and the slot dict is named. |
| 5. Zero-hit equivalence and exclusions identity | Accepted. The equivalence test requires at least one real hit. `exclusions_sha256` means the consumed document, and a feasible step 4b writes none. |

## Definitions

- **Route.** One of the 72 pairs in `product(tasks, W3_DEFAULT_ARMS)`, in
  catalog order.
- **Planned membership.** A route whose arm appears in the task's allocation
  `required_floors`. Their number is the bound allocation's census, the
  sum of its targets' `planned_distinct_positives`: 45 under allocation v1
  and 46 under allocation v2 (ADR 0243). Its **pinned cell** is the
  allocation target's `cell`.
- **Route scope.** The projected source records visible to the route,
  defined by these three filters:
  - the task's generation tree, after generation 2 overlays generation 1
    (`_documents`);
  - restricted to the task's selected bindings;
  - restricted to paths that the route arm adapter's own prefix filter admits
    for the task's `source_path_prefix` (see "Prefix ruling" below).
- **Prefix ruling (W2-RERUN-3).** This spec first named
  `source_path_matches_prefix` for route scope, while reachability applies
  each arm adapter's own prefix filter (`reachability._prefix`). **Each arm
  adapter's own filter governs eligibility.** Contributors are computed with
  the same predicate the reachability census uses. The reasons are:
  - Attribution must name every candidate whose records the route can
    actually see. The narrower rule could leave out a candidate that only the
    captured projection's `startswith` filter admits, even when that
    candidate is the real cause.
  - `source_path_matches_prefix` is the native and graph filter. The
    captured-projection filter (`startswith`) and the FTS filter (the
    normalized prefix or a descendant) admit a superset of it. So the ruling
    can only widen a contributor set. It can turn a sole-contributor exclusion
    into an `unattributed` set, never the reverse.
  - Contributors and reachability read one scope, so the two cannot
    disagree.
  - Every real W2 catalog task has a null prefix
    (`retrieval_evaluation_w2_cohort_tasks`), and with a null prefix every
    filter admits every path. The two rules therefore differ only on
    generated or rescoped tasks.

  A unit test pins `_prefix` on null, partial-segment, canonical and
  trailing-slash prefixes, and checks the superset property. If a later phase
  changes `_prefix`, contributors follow it, and that test fails until the
  change is reviewed.
- **Contributors.** The selected candidates with at least one source record
  in the route scope. Only `_documents` merges candidates, so contributors are
  computed from the inventory rows of the selected commitments.
- **Own candidate.** The selected candidate whose catalog task the route
  belongs to.
- **Baseline arm.** `native_tools_baseline`, `current_graph_baseline:sqlite`
  or `current_graph_baseline:postgresql`. The other three arms of
  `W3_DEFAULT_ARMS` are **non-baseline arms**.
- **Causal contributors (native surface).** The contributors that supply at
  least one scoped file whose projected surface is not extracted metadata.
- **Consumed exclusions.** The exclusions document that an iteration's
  `select` took as input. At iteration 1 it is the canonical empty document.
- **Nonce.** The string `w2cell` followed by the first 24 lowercase hex
  characters of `SHA-256(catalog_sha256 + "\n" + destinations_sha256)`.

## Schemas

All documents are canonical ASCII JSON. None holds case text, a query, a
question, a gold path or a filesystem path. Task IDs, arms, generations,
candidate commitments, enumerations, counts and digests are allowed.

### Cell feasibility record v1

`cloe-w2-matched-cell-feasibility-v1`:

| Field | Meaning |
|---|---|
| `iteration` | 1 to 4 |
| `selection_sha256`, `catalog_sha256`, `destinations_sha256`, `exposure_sha256` | The approved inputs |
| `prior_exclusions_sha256` | The consumed exclusions (always a digest; at iteration 1, the canonical empty document's) |
| `nonce_sha256` | Digest of the nonce |
| `routes` | 72 rows in route order, described below |
| `census` | `routes` 72, `planned` (the bound allocation's census: 45 under v1, 46 under v2; ADR 0243), `planned_feasible`, `not_completed`, `unplanned_floor_hits`, `baseline_unreachable_gold`, `nonbaseline_unreachable_gold`, `unattributed`, `unplanned_unreachable` (a count only) |
| `verdict` | `feasible` only when `planned_feasible` equals the bound allocation's census and `not_completed`, `unplanned_floor_hits` and `baseline_unreachable_gold` are 0; otherwise `infeasible`. `nonbaseline_unreachable_gold` never changes the verdict. |

The census counts have these units (W2-RERUN-3):

- `planned_feasible` counts planned routes whose `cell_status` is
  `pinned_match`.
- `not_completed` and `unplanned_floor_hits` count routes.
- The three unreachable counts count (route, positive gold) pairs.
  - `baseline_unreachable_gold` and `nonbaseline_unreachable_gold` cover
    planned routes only.
  - `unplanned_unreachable` covers unplanned routes, and includes their
    `lookup_refused` golds.
- `unattributed` counts the distinct `unattributed` member sets this record
  derives.
- A gold is unreachable when its class is anything other than `match_*`. A
  class that W2-RERUN-2A or later adds is therefore unreachable, and needs no
  change to the record.

Each route row holds these fields:

- the route's identity: `task_id`, `arm`, `generation`;
- `planned_floor`: the floor ID, or `null`;
- `probe`: `nonce`, or `direct_locator` on direct-handoff routes;
- `execution_state`;
- `observed_cell`: exactly the nine `CELL_FIELDS`;
- `cell_status`: `pinned_match`, `pinned_mismatch`, `not_completed`,
  `unplanned_clear` or `unplanned_floor_hit`;
- `gold`: on planned memberships, one reachability class per positive gold
  target in catalog order; otherwise `null`;
- `query_path`: the path that `query_path` derives for the route and passes
  to `reach_route` (W2-RERUN-4, prompter ruling 1). Every route has one. If a
  route's path cannot be derived, step 4b refuses
  `w2_cell_feasibility:reachability`; that defect is never counted as
  unreachable gold;
- `contributors`: sorted candidate commitments;
- `own`: the own candidate's commitment;
- `attribution` (W2-RERUN-4): `excluded`, the sorted reasons this route
  excludes `own` for, and `incompatible`, the sorted `{members, reason}` sets
  this route derives. Both are empty on every route of a feasible record. The
  seal counts `excluded_by_arm` from these fields.

### Cell exclusions v1

`cloe-w2-matched-cell-exclusions-v1` holds the following:

- **`previous_sha256`.** The previous exclusions document, or `null`.
- **`excluded`.** Sorted rows of `commitment`, `reason` and `iteration`. The
  `reason` is `pinned_mismatch`, `not_completed`, `unplanned_floor_hit` or
  `gold_reachability`.
- **`incompatible`.** Sorted rows of `members`, `reason` and `iteration`,
  where `members` is a sorted list of two or more commitments. The `reason`
  is `native_surface`, which always has exactly two members, or
  `unattributed`.
- **`iterations`.** The number of iterations so far.

The canonical empty document has `previous_sha256` null, empty `excluded`
and `incompatible`, and `iterations` 0. Its bytes are a module constant.

Attribution follows ADR 0241 decision 2:

- **Native surface.** If the own candidate is a causal contributor, it is
  excluded. Otherwise there is one `native_surface` pair per causal
  contributor.
- **Baseline-unreachable gold.** The own candidate is excluded.
- **Everything else.** The own candidate is excluded when it is the only
  contributor. Otherwise the whole contributor set is recorded as one
  `unattributed` set.

W2-RERUN-3 reads these rules literally and invents no other rule:

- **Native surface trigger.** The trigger is a planned native route that is
  `pinned_mismatch`, whose pinned `match_surface` is `stored_metadata`, and
  whose observed surface differs. A native mismatch with a stored-metadata
  observed surface, and a native `not_completed`, fall under "Everything
  else".
- **Causal contributors.** They are read from the live native view. A scoped
  file is one in the adapter's own scope (selected bindings and prefix),
  with a view surface other than stored metadata, and it is mapped to its
  owners in the merged tree.
- **No causal contributor.** Then no pair is recorded. If the record adds
  nothing else, it refuses `no_progress`.
  - The adapter can report `captured_text` with nothing in scope, whenever
    the task's intended surface is not `extracted_metadata`
    (`retrieval_evaluation_native.py`).
  - This case is not unreachable: a unit test covers an empty scope, a
    captured file outside the task's bindings, and a metadata-only scope.
- **"Only contributor" includes none.** ADR 0241 decision 2 says "If `o` is
  the only contributor (or there are none), `o` is excluded". The code
  follows the ADR: a failing route with no contributors excludes `o`.
- **Two or more contributors without `o`.** The whole contributor set is
  recorded, as written, and `o` is not added to it.
- **Single contributor other than `o` (prompter ruling 2, W2-RERUN-4).** A
  failing route whose only contributor `c` is not `o` records the
  incompatible pair `{c, o}`. This is the same rule decision 2 applies to
  native-surface failures. The pair's reason is `native_surface`, because the
  ruling names that rule, and `unattributed` would count an identified culprit
  as unattributed. This reason choice awaits prompter ratification.
  `w2_cell_exclusions:shape` no longer refuses this case; it still refuses a
  malformed exclusions document. Background:
  - The catalog guarantees that `o` has a record at the task's generation in
    a selected binding, and real catalogs have a null prefix.
  - So the case needs every in-scope record of `o` to be a generation-1
    record shadowed by another candidate's generation-2 record at the same
    binding and path.
- **Several reasons for one commitment.** Rows are unique by
  `(commitment, reason)` and by `(members, reason)`, so no precedence is
  needed. A commitment excluded for two reasons in one iteration has two
  rows. The same members with two reasons give two rows.
- **What "new" means.** A row is new when its key is not in the consumed
  document. A re-derived row keeps its original iteration.
- **Rows per iteration.** Every iteration from 1 to `iterations` has at least
  one row, because otherwise that iteration would have refused `no_progress`.
  The reader checks this.
- **Placement.** The reader (`parse_exclusions`) and the empty constant live
  in `retrieval_evaluation_w2_reselect`. That way selection v2 does not
  import the probe stack. The writer, attribution and stickiness live in
  `retrieval_evaluation_w2_cell_feasibility`.

It is cumulative: every row of the previous document appears unchanged
(`w2_cell_exclusions:not_sticky`). An infeasible record whose attribution adds
nothing new refuses with `w2_cell_exclusions:no_progress`. That cannot happen
when the selection respected the previous document, so it indicates a defect.

### Selection v2

- **Empty exclusions.** `select` with an empty exclusions document, or with
  none, returns exactly the bytes of `cloe-w2-matched-selection-v1`.
- **Non-empty exclusions.** Selection emits `cloe-w2-matched-selection-v2`,
  which is v1's fields plus `cell_exclusions_sha256`.
- **Rule (ADR 0241 decision 2).**
  - Eligibility is the overlap receipt's `eligible` set minus `excluded`. It
    needs at least 12 candidates (`w2_selection:eligible_census`).
  - Slots are filled in slot order. In each slot, the first candidate in
    descriptor order is chosen that is eligible and that completes no
    `incompatible` set with the candidates already chosen. An unfilled slot
    refuses `w2_selection:unfilled_slot`.
- **Readers.** Every reader of the selection must accept v2:
  - **Projection.** The projection reader (`_selected_documents`, through
    `projection_receipt` and `project`) accepts v2. v2 means exactly v1's
    keys plus `cell_exclusions_sha256`, which must be a digest. v1 input
    behaves byte-identically.
  - **Chain.** `cohort.chain` takes the consumed exclusions document as
    `cell_exclusions`. It checks that the document's digest equals the
    selection's `cell_exclusions_sha256`, or that the document is the
    canonical empty document when the selection is v1. It then recomputes
    the selection with the v2 rule and requires byte equality.
  - **Inputs.** `cell_exclusions` joins the chain inputs that `select` and
    `seal` pass.

### Reachability classes

Each class is computed per (route, positive gold) by matching each exposure
location against the gold with `_locator_matches_gold`. The classes are:

- `match_null_lines`: a location at the gold's binding and path where either
  side has null lines;
- `match_overlap`: a location at the gold's binding and path whose span
  overlaps the gold span;
- `path_no_overlap`: locations at the gold's binding and path exist, but none
  matches;
- `path_absent`: no location at the gold's binding and path;
- `lookup_refused`: the read failed, or the publication pin did not match.

Only `match_*` is reachable. `lookup_refused` on a planned membership refuses
the step (`w2_cell_feasibility:reachability`). It is never turned into an
exclusion.

What "exposure location" means differs by arm. Each read applies the arm
adapter's own selected-binding and prefix filters.

| Arm | Exposure read |
|---|---|
| Graph (both backends) | Every `(binding, path, start_line, end_line)` of every canonical node's evidence in the destination's accepted publication. It is pinned with the same accepted-run or expected-publication predicate that `node_locations` uses, and read-only. |
| Captured projection (both backends) | The projection's file rows for the destination, with captured line ranges where the projection records them and null lines otherwise |
| PostgreSQL FTS | The published lexical generation's `cloe_lexical.documents` and `cloe_lexical.chunks` rows for the destination's generation, with chunk line ranges |
| Native | Membership of the gold's view path in the adapter's scoped set. Lines are null, because a native file is wholly visible. |

#### Returnability per (arm, query path) (W2-RERUN-2A amendment)

`reach()` is exposure-only. It proves a gold is represented, not that the
arm can return it, so it is not an eligibility test. Eligibility uses
`reach_route(setup, arm, query_path, golds)`
(`tools/retrieval_evaluation_w2_route_reach.py`). W2-RERUN-4 switches the
eligibility caller to it. `reach()`, `classify()`, `GoldLocatorSet` and
`Reach` are unchanged.

**New class.** `not_returnable` is appended to `CLASSES`: the gold matches
the exposure, but no location the route's query path can return. It is not
reachable. Only `reach_route` emits it. The precedence is:

1. `lookup_refused`: any read, pin or destination failure, for every gold;
2. `match_null_lines` or `match_overlap` against the *returnable* locations;
3. `not_returnable`;
4. the exposure's `path_no_overlap` or `path_absent`.

`locations_at_path` counts the scoped exposure. On graph observation routes,
the exposure also includes every raw observation at the gold pair.

**Query path.** `query_path(setup, descriptor)`
(`tools/retrieval_evaluation_w2_query_paths.py`) takes a `RouteDescriptor`.
The descriptor holds the route identity, its scope, `requested_mode`,
`intended_match_surface` and the plan's direct-handoff `workflow` flag. It
holds no question, query, pattern or other plan text. Only the W2 requested
modes and match surfaces are accepted; anything else refuses
`w2_reachability:input`, so `graph_investigation` and `semantic_discovery`
never reach a path. No new refusal code is added. The path follows each
adapter's own dispatch order:

| Arm | Query path |
|---|---|
| Graph (both backends) | Body-safety refusal (`_evaluate_graph_body_safety_refusal` on the live config) or `literal_captured_text`: `not_applicable`. Direct handoff: `graph_handoff`. `ranked_discovery`: `graph_navigation`. `current_literal_enumeration` and `exact_identity`: `graph_observations`. |
| Native | Every selected binding unauthorized in the view and the surface `captured_text`: `not_applicable`. Direct handoff: `native_handoff`. Otherwise `native_grep`, including a scope with no files. |
| Projection (both backends) | Direct handoff, a feeds- or mailbox-only scope off `captured_text`, or every selected binding excluded or unresolved in the projection: `not_applicable`. Otherwise `projection_literal`. |
| FTS | The same descriptor cases, or every selected binding excluded by `_evaluate_resolved_binding`: `not_applicable`. Otherwise `fts_lexical`. |

The adapters are not edited. A unit test runs each real adapter with its
downstream entry points stubbed and requires the path it reaches to equal
`query_path`. It covers every arm, W2 mode, W2 surface, workflow flag, and
binding sets that include feeds, mailbox and partial exclusions.

**Returnable locations.** Each rule comes from the code the arm runs:

| Query path | Returnable |
|---|---|
| `graph_navigation` | Rows whose role, computed in SQL by the product's `_EVIDENCE_ROLE_SQL`, is `direct`. Navigation returns only direct-role evidence: the Python definition and Markdown document, heading, ADR and skill producers on their own node kind. The identity is the location source's `binding_id` and `source_relative_path`, read as `_execute_navigation_or_locations_mode` reads a location built by the product's `_location_from_vector`, with no prefixed-path fallback. With exactly one selected binding, the node also needs one direct row that the product's own `_Admission` over `source_scope_admission` admits for that binding. That is navigation's single-binding source check. With several bindings, no admission applies. |
| `graph_handoff` | Direct rows of any node, identified as `_execute_direct_handoff` identifies them: the source fields, else the prefixed graph path. |
| `graph_observations` | `raw_observations` of the accepted run that pass `_validate_metadata` against the accepted snapshot vector, located by `_locator_from_observation_row`. A row the reader would reject is `not_returnable`. If a selected binding is absent from the vector, the reader refuses every query, so nothing is returnable. |
| `native_grep` | Scoped view files whose materialization witness `byte_length` (`retrieval_evaluation_views` file records, reached through `setup.native_stores`) is above 0. An empty file yields no `git grep` line. |
| `native_handoff` | Those files whose surface is `captured_text`, because the handoff opens the raw body at `alias/path`. |
| `projection_literal` | Chunk ranges of projected files that `_find_file_matches` can match. It skips a file with no chunks or whose first chunk is the empty-file record. |
| `fts_lexical` | Chunks in bindings that `_evaluate_resolved_binding` admits, with a positive start line. The empty-file chunk (lines 0 to 0) is never returned. Phrase and literal styles cannot match empty text. A ranked match on its path alias tokens fails `EvaluationLocator.validate` in the lexical envelope. |
| `not_applicable` | Nothing. |

**What the classes cover.**

- `not_returnable` covers two cases: "this arm has no query path for the
  route" (`not_applicable`) and "this evidence kind cannot be returned on
  this path". The caller passes the path, so it records the path beside the
  class.
- On handoff paths, returnable means *kind-returnable*, not *returnable for
  this task*. The graph handoff reads one canonical key from the plan, with
  `limit=5`. The native handoff returns exactly the plan's own locator, and
  refuses `direct_handoff_scope_mismatch` when that locator is out of scope.
  `RouteDescriptor` carries neither.

**Allowed columns per census.** These replace the blanket `kind` ban (ruling
(e)). The role SQL reads `link.link_kind`, `e.raw_kind` and `subject.kind`,
but no census selects them.

| Census | Selected columns |
|---|---|
| RERUN-2 graph census | Evidence metadata `binding_id` and `source_relative_path`, `path`, `start_line`, `end_line`, plus `has_accepted` and `expected_publication_matches` on PostgreSQL |
| RERUN-2 FTS census | `repository_id`, `binding_id`, `source_relative_path`, `start_line`, `end_line` |
| Graph route census | `node_id`, `run_id`, `evidence_role`, `path`, `start_line`, `end_line`, the evidence-metadata keys `binding_id`, `binding_alias`, `binding_revision`, `snapshot_id` and `source_relative_path` (type-preserved; on SQLite as `json_type` and `json_extract` pairs), and `runs.snapshot_vector_json` |
| Observation census | `path`, the JSON type of the payload `metadata`, and the metadata keys `binding_id`, `binding_revision`, `snapshot_id`, `source_relative_path`, `start_line`, `line` and `end_line` (type-preserved), plus the accepted publication's snapshot vector |

The route censuses read `canonical_nodes`, `canonical_node_evidence`,
`canonical_evidence`, `runs` and `raw_observations`, under the same
accepted-publication pins as the RERUN-2 census. `runs.snapshot_vector_json`
is the input of navigation's admission (ruling (d)), and `raw_observations`
is allowed by ruling (c). Neither census reads a whole payload, `kind`,
`source_id`, chunk or document text, or a node name or key.

### Reach diagnosis v1

`cloe-w2-reach-diagnosis-v1` is private to the custodian. It holds a row for
each named task, arm and positive gold, with these fields:

- `class`;
- `query_path`, the `query_path` value passed to `reach_route` for that
  task and arm (W2-RERUN-2A amendment). `not_returnable` alone does not say
  whether the arm has no path for the route (`not_applicable`) or cannot
  return the gold's evidence kind on its path; this field separates them;
- `locations_at_path`, a count;
- on graph arms only, `file_node`: one of `covering_span`, `null_lines`,
  `other_lines`, `absent` or `refused`.

It also holds the selection, catalog, projection-receipt and destinations
digests.

### Custody record v2

`cloe-w2-matched-custody-record-v2` is custody record v1 plus three sections:

| Section | Fields |
|---|---|
| `cell_feasibility` | `record_sha256`, `exclusions_sha256` (the final selection's consumed exclusions, equal to the record's `prior_exclusions_sha256` and the binding's `cell_exclusions`), `iterations`, `eligible_after_exclusions`, the census counts of the final record including `nonbaseline_unreachable_gold`, and `excluded_by_arm` (the per-arm count of exclusions and incompatible sets by reason, from every iteration) |
| `prior_attempts` | A list with one row for `rc010-w2-heldout-1`: `binding_sha256`, `scorecard_sha256`, `disposition: "terminal_not_accepted_superseded"` |
| `outcome_exposure` | `parties`, using the same row shape as `case_exposure`, with `tunes_retrieval: false`; `attested_by: "custodian"` |

W2-RERUN-4 fixes the open details as follows:

- **`excluded_by_arm`.** It has six arms × six reasons, all counts. The seal
  takes the records of iterations 1 to k − 1 as a custodian input
  (`prior_cells`). It rebuilds every earlier exclusions document from the
  consumed one, because the writer is cumulative and deterministic. It then
  checks the chain:
  - each record `j` is `infeasible`, has `iteration` `j`, and consumes `E_{j−1}`;
  - the rows record `j`'s routes derive, minus `E_{j−1}`'s rows, are exactly
    the rows of iteration `j`;
  - the rebuilt `E_{k−1}` equals the consumed bytes.

  A row is counted once on each arm whose route derived it in the iteration
  that added it. A row re-derived in a later iteration is not counted again.
  The record reader also checks each route's `attribution` against the route
  itself, so a row cannot be credited to the wrong arm. Native causality is
  not in the record, so it checks necessary conditions only:
  - each excluded reason is the route's failing `cell_status`, or
    `gold_reachability` on a baseline arm with unreachable gold;
  - incompatible sets appear only on a failing route that does not exclude
    `own` for that failure;
  - a `native_surface` pair holds `own` and one of the route's contributors;
  - an `unattributed` set is the route's whole contributor set, and the
    route's only set.

  Any defect refuses `w2_seal:cell_feasibility`.
- **`eligible_after_exclusions`.** It uses selection v2's rule: the overlap
  receipt's `eligible` set minus the excluded commitments.
- **`prior_attempts`.** The `binding_sha256` and `scorecard_sha256` are the
  digests of attempt 1's binding and scorecard files, which the sealer reads
  and hashes but never parses (ADR 0241 decision 5). The two digests must
  differ (`w2_seal:prior_attempt`).
- **`outcome_exposure.parties`.**
  - The prompter, as `role: "prompter"` and `kind: "custodian"`, with the
    same identifier as `case_exposure`'s prompter.
  - A `dispatch_run` party for every run of each design-dispatch role:
    `design-planner`, `design-plan-reviewer`, `design-producer`,
    `design-work-reviewer` and `design-closeout`. Each is identified by the
    digest of its run record, which the sealer reads; a supplied digest
    refuses. A role may have more than one run, as `case_exposure`'s dispatch
    roles may, because "Discrepancies recorded" asks for every party; the
    same run twice under one role refuses.
  - Every role needs at least one run (`w2_seal:outcome_parties`). The role
    names are W2-RERUN-4's, chosen for the parties under "Discrepancies
    recorded".
  - An unreadable run record or attempt-1 file refuses
    `w2_seal:custody_file`, as every custody file the sealer reads does.
  - They live in a table separate from `case_exposure`'s party kinds, so
    custody record v1's validation is unchanged.

The authenticator checks these conditions:

- `12 ≤ eligible_after_exclusions ≤ construction.census.eligible`;
- the final record's census has verdict `feasible`;
- `record_sha256` equals the binding's `cell_feasibility` document;
- `exclusions_sha256` equals the binding's `cell_exclusions` document.

W2-RERUN-4 adds these checks under binding v3:

- the record's census and iteration equal the custody section's;
- the bound exclusions document's `iterations` is the record's minus 1;
- the record binds the custody selection, the bound catalog, exposure and
  exclusions, and the freeze's destinations.

The authenticator cannot recompute `excluded_by_arm`, because binding v3 does
not pin the earlier records. It checks bounds against the bound exclusions
document instead: for each reason, every arm's count is at most the number of
rows with that reason, and the sum over arms is at least that number.

### Binding v3

`cloe-w2-matched-study-binding-v3` pins ten documents:

- the eight v2 documents;
- `cell_feasibility`, the final record;
- `cell_exclusions`, the final selection's consumed exclusions.

The custody document must be custody record v2. With both documents bound, a
verifier can recompute the selection from the binding alone.

New seals refuse binding v1 and v2 (`w2_seal:binding_version`). Readers keep
accepting v2 only to reprint attempt 1's retained scorecard. `SOURCE_MEMBER`
and the rank admission semantics are unchanged.

## Step 4b (`cells`)

**Inputs.** The approvals `select`, `setup` and `witness`, plus:

- the destinations document, setup record, catalog, criteria, allocation,
  projection receipt and source root;
- the selection and inventory;
- the iteration number;
- the consumed exclusions, which are the canonical empty document at
  iteration 1.

**Order.** Each check refuses with the code shown:

1. Parse the inputs and check their approvals and digests (as in W2-BUILD-12).
2. `open_setup`. Recompute every destination. They must equal the approved
   `destinations_sha256` (`w2_cell_feasibility:setup`).
3. Derive the nonce. Refuse if it occurs in any projected byte, or in the
   catalog (`w2_cell_feasibility:nonce`).
4. For each route, build the request with the same request builder the rank
   inputs use (`retrieval_evaluation_mixed_request`). Then:
   - on a non-direct route, replace `query`, `graph_query` and every
     `patterns` entry with the nonce;
   - run the request through the witness's unwrapped live seam
     (`retrieval_evaluation_w2_view_probes._execute`), inside step 4b's own
     exception guard. Step 4b does not call `run`, which would refuse with
     `w2_witness:probe`;
   - an adapter exception, or a non-direct probe with any hit, refuses
     (`w2_cell_feasibility:probe`);
   - on a direct route, drop `envelope.hits` before computing anything else;
   - compute the observed cell with `upgrade_slot_to_v2` and `cell_key`.
     The slot dict is `{"comparability_stratum":
     task.comparability_stratum}`. `backend` is derived as `matched_quality`
     derives it. `comparator_exposure` is the route's label in the approved
     exposure document. Then classify `cell_status`.
5. Run reachability for each planned membership's positive golds, and count
   reachability on unplanned routes. Unreachable gold counts as
   `baseline_unreachable_gold` or `nonbaseline_unreachable_gold` by the
   arm's class.
6. Compute contributors and attribution, then write the record. If the
   verdict is `infeasible`, also write the next exclusions document. If it is
   `feasible`, write no exclusions document.
7. Print one line: `cell_feasibility_sha256`, `cell_exclusions_sha256`,
   `verdict` and the census counts. `cell_exclusions_sha256` names the next
   document when the verdict is `infeasible`, and the consumed document when
   it is `feasible`.

**Approval.** `approvals/cells.json` names both digests. If the verdict is
`feasible`, it is consumed by the `seal`, whose `cell_exclusions` input must
match it. Otherwise it is consumed by the next iteration's `select`.

## Refusal codes added

| Code | Where |
|---|---|
| `w2_cell_feasibility:{setup,nonce,probe,reachability,iteration}` | Step 4b (`iteration`: a fifth iteration was requested, or the iteration number does not follow the exclusions document) |
| `w2_cell_exclusions:{not_sticky,no_progress,shape}` | Exclusions reader and writer |
| `w2_selection:exclusions` | Selection given an exclusions document whose digest is not approved, or that is malformed |
| `w2_seal:{cell_feasibility,gold_reachability,binding_version}` | Seal |
| `w2_seal:{outcome_parties,prior_attempt}` | Seal (W2-RERUN-4): an outcome-exposure party set that is incomplete, names an unknown role, repeats a run under one role or gives a precomputed digest; attempt 1's binding or scorecard argument is missing, or both files are the same bytes. An unreadable file refuses `w2_seal:custody_file` |
| `w2_cell_record`, `w2_cell_record:{binding,verdict,census,excluded_by_arm,exclusions,attribution}` | Binding v3's light record reader (W2-RERUN-4) |
| `matched_custody:{cell_feasibility,cell_pins,iterations,eligible_after_exclusions,cell_census,excluded_by_arm,prior_attempts,prior_binding,prior_scorecard,outcome_exposure,attested_by,outcome_parties}` | Custody record v2's sections (W2-RERUN-4) |
| `w2_diagnose:{cohort,task}` | `diagnose` (`task`: an unknown task ID) |
| `w2_approval:*` | Unchanged; the step table gains `cells` |

## Common acceptance for every phase

Each phase is one implementation dispatch of at most four hours. Every phase
meets the [common acceptance of the build
spec](cloe-w2-successor-build-v1.md#common-acceptance-for-every-phase), and
also these checks:

- **Generated fixtures only.** No attempt-1 identifier other than the attempt
  ID, and no custody path, label or case text, appears in code, tests or
  output.
- **Retention and closure.** Every new module and test has its owner and tool
  entries in `tools/ci/python_retention_inventory.json`. Every new tools
  module is registered in `W2_ENTRIES` in
  `tools/retrieval_evaluation_w2_closure.py`. The closure guard test passes.
- **Files that must not change.** `git diff --name-only` shows none of these:
  - `src/main`, `pyproject.toml` or any W5-pinned path;
  - `retrieval_evaluation_w2_view_witness.py` or
    `retrieval_evaluation_w2_view_probes.py`;
  - the allocation and criteria JSON.
- **Module limits.** Modules stay under 400 lines, with no `assert` and no
  test-support import from a held-out module.
  `retrieval_evaluation_w2_setup.py` (400 lines) is not grown.
  `retrieval_evaluation_w2_selection.py` (398 lines) changes only as
  W2-RERUN-3 allows.
- **Verification.** Exact scoped unit and integration selectors run with
  `--no-coverage`, as `repo-map-testing-standards` requires, and so do ruff and
  mypy on the changed files.

## Phases

### W2-RERUN-1 Cell probe and nonce equivalence

- **Files.**
  - `tools/retrieval_evaluation_w2_cell_probe.py` (new `W2_ENTRIES` entry):
    the nonce, request substitution, probing all 72 routes, the observed cell
    and `cell_status`.
  - `src/test/unit/python/tools/retrieval_evaluation_w2_cell_probe.unit.test.py`.
  - `src/test/int/python/repomap_kg/retrieval/w2_cell_probe.int.test.py`, on
    generated destinations built like `w2_view_witness.int.test.py`.
- **Tests.**
  - **Native mechanism, generated.** A metadata-stratum native task's planned
    cell is `pinned_match` when its scope holds only extracted-metadata
    files. It is `pinned_mismatch` when a co-selected generated candidate
    contributes one `captured_text` file under the same binding and prefix.
  - **Floor hits and refusals.**
    - An unplanned route landing in a floor cell is `unplanned_floor_hit`.
    - A nonce present in a generated source refuses `nonce`.
    - A stub adapter returning a hit refuses `probe`, and so does a stub that
      raises.
  - **Direct routes.** A direct route's hits are never read. A stub envelope
    whose hits raise on access is accepted.
  - **Probe refusal code.** A raising adapter refuses
    `w2_cell_feasibility:probe`, never `w2_witness:probe`.
  - **Equivalence.** For every arm and every distinct target-cell shape
    present in the generated fixture, the nonce probe's cell equals the cell
    of the task's real generated query.
    - The fixture is built so that each compared real query returns at least
      one hit, and the test asserts this. A zero-hit real query does not
      count toward equivalence.
    - The real query's cell is computed by `matched_quality`'s own path,
      from a full generated grade row. The probe's cell is computed from the
      one-field slot dict. The two must be equal.
    - The real query runs only inside this test, on generated data.
- **Acceptance.** If equivalence fails for any arm, the phase stops and
  returns to design, and nothing later is built.

### W2-RERUN-2 Locator-only reachability

- **Files.**
  - `tools/retrieval_evaluation_w2_reachability.py` (new `W2_ENTRIES`
    entry), plus `tools/retrieval_evaluation_w2_reach_sql.py` if the two
    backends' census SQL does not fit in one module. It holds:
    - the type `GoldLocatorSet` (task ID, generation, bindings, prefix, gold
      locators, and nothing else);
    - the per-arm exposure reads;
    - classification with `_locator_matches_gold`.

    The graph census composes the accepted-publication helpers the product
    readback already uses (`postgres_accepted_run_cte_sql`,
    `postgres_expected_publication_sql` and the SQLite Local
    `node_location_queries` pin) over `canonical_nodes`,
    `canonical_node_evidence` and `canonical_evidence`. It reads only.
  - Unit and integration tests:
    `retrieval_evaluation_w2_reachability.unit.test.py` and
    `src/test/int/python/repomap_kg/retrieval/w2_reachability.int.test.py`
    (disposable PostgreSQL and SQLite Local).
- **Tests.**
  - **No search.** A spy store and adapter record every call. No
    `navigation_search`, lexical search, `execute` or native `git grep` call
    occurs.
  - **Locator-only input.** The API rejects any input that is not a
    `GoldLocatorSet`, and that type has no text field.
  - **Generated stores, one case per class:**
    - `path_absent`;
    - `match_overlap` on a partial overlap that containment would reject;
    - `match_null_lines`;
    - `path_no_overlap`;
    - a non-file node's location at the gold path. It counts as `match_*`
      under `reach()` (exposure). Under `reach_route` it counts as `match_*`
      only if its evidence is returnable on that route, and as
      `not_returnable` otherwise (W2-RERUN-2A amendment, ruling (e));
    - FTS and projection, present and absent;
    - a location outside the selected bindings or prefix, which is not
      counted.
  - **Publication pin.** A publication-pin mismatch gives `lookup_refused`.
  - **Witness unchanged.** The existing `w2_view_witness` tests pass
    unchanged.
- **Acceptance.** If the graph or FTS census needs a `src/main` change, a
  search API, or a table outside the named ones, the phase stops and returns
  to design. W2-RERUN-2A adds two named tables: `raw_observations` (ruling
  (c)) and `runs`, which is read only for `snapshot_vector_json`, the input
  of navigation's admission check (ruling (d)).

### W2-RERUN-2A Per-route returnability (correction to W2-RERUN-2)

- **Files.**
  - `tools/retrieval_evaluation_w2_query_paths.py`: the `RouteDescriptor`
    and `query_path`.
  - `tools/retrieval_evaluation_w2_route_sql.py`: the read-only graph route
    and observation censuses.
  - `tools/retrieval_evaluation_w2_route_reach.py`: `reach_route` and the
    per-path returnable filters.
  - `not_returnable` is appended to `CLASSES` in
    `tools/retrieval_evaluation_w2_reachability.py`.
  - The three modules are appended to `W2_ENTRIES` and the retention
    inventory.
  - Unit tests: `retrieval_evaluation_w2_query_paths.unit.test.py` and
    `retrieval_evaluation_w2_route_reach.unit.test.py`. Integration cases go
    in the existing `w2_reachability.int.test.py`.
- **Rule.** The rule is in "Returnability per (arm, query path)" above.
- **Tests.**
  - **Adapter agreement.** The query path agrees with each real adapter's
    dispatch for every arm, W2 mode, W2 surface, workflow flag and binding
    set.
  - **Text gold on graph routes.** On generated destinations, a `.txt` gold
    is `not_returnable` on both graph arms, under navigation, handoff and
    `not_applicable`. It is reachable on native, FTS and both projection
    arms.
  - **Markdown heading.** A Markdown heading gold is reachable under
    navigation, including the single-binding admission case, and under
    handoff.
  - **Observation census.** It is locator-only.
  - **No search.** No search call occurs for any route.
  - **Unit-only cases.** These cases are tested only over fake rows:
    - empty files on projection, FTS and native, because generated setup
      rejects empty sources;
    - rejected observation rows;
    - failed admission.
  - **Amended tests.** Two `reachability` unit tests are amended under
    ruling (e):
    - the `CLASSES` order assertion now expects `not_returnable` last;
    - the column ban no longer lists `kind`.
- **Unchanged API.** `reach()`, `classify()`, `GoldLocatorSet` and `Reach`
  are unchanged.

### W2-RERUN-3 Feasibility record, attribution, exclusions and selection v2

- **Files.**
  - `tools/retrieval_evaluation_w2_cell_feasibility.py` (new `W2_ENTRIES`
    entry): it assembles the record from steps 1 and 2, computes contributors
    and attribution, and reads and writes the exclusions.
  - `tools/retrieval_evaluation_w2_reselect.py` (new `W2_ENTRIES` entry): it
    implements selection v2 by delegating to `select` when exclusions are
    empty. It also holds the canonical empty exclusions constant.
  - `tools/retrieval_evaluation_w2_selection.py`: the one permitted edit
    makes the projection reader accept v2 (see "Selection v2"). If that would
    take the module past 400 lines, the projection half (`_directories`,
    `_selected_documents`, `_receipt`, `projection_receipt` and `project`)
    moves to a new `tools/retrieval_evaluation_w2_projection.py` (new
    `W2_ENTRIES` entry). Existing callers and the existing
    `retrieval_evaluation_w2_selection*.unit.test.py` files must then pass
    unchanged.
  - Their unit tests.
- **Tests.**
  - **Attribution, native surface.**
    - The own candidate supplies a `captured_text` file in a scope that
      other candidates also fill, with metadata only. The own candidate is
      excluded, and no set is recorded.
    - Another candidate supplies the `captured_text` file. The pair
      `{own, that candidate}` is recorded, and no one is excluded.
    - Two other candidates each supply one. Two pairs are recorded.
    - A metadata-only contributor is never in a pair.
  - **Attribution, other failures.** A failure with the own candidate as
    sole contributor excludes it. One with several contributors records one
    `unattributed` set.
  - **Gold.** Unreachable planned gold on a baseline arm excludes the own
    candidate. On a non-baseline arm it excludes no one, leaves the verdict
    unchanged and counts `nonbaseline_unreachable_gold`.
  - **Projection v2.** `projection_receipt` and `project` accept a v2
    selection. They refuse v2 with a missing or non-digest
    `cell_exclusions_sha256`. Their v1 output is unchanged.
  - **Stickiness.** An exclusions document is sticky, and its chain digest is
    checked. `no_progress` refuses.
  - **Selection v2.**
    - It skips an excluded candidate and fills the slot with the next one in
      descriptor order.
    - It avoids completing an incompatible set.
    - An unfilled slot refuses, and so does an eligible census below 12.
  - **Byte identity.** Empty exclusions produce output byte-identical to
    `select`, compared as exact bytes on a generated inventory.
  - **Iteration cap.** A fifth iteration is refused.
  - **No content.** The record and the exclusions contain none of the
    generated sentinel strings planted in questions, queries, paths and
    bodies.
- **Outcome (W2-RERUN-3).**
  - **The edit to `retrieval_evaluation_w2_selection.py`.** It is 400 lines,
    up from 398, so no projection split was needed.
    - `SELECTION_V2_SCHEMA` shares the `SELECTION_SCHEMA` assignment line.
    - `_selected_documents` parses once, then picks v2's key set when the
      schema is v2.
    - v1 input takes the same path with the same refusal codes.
    - Common acceptance says modules stay "under 400 lines", while this
      phase says "past 400". `MAX_PHYSICAL_LINES` rejects only counts above
      400. This phase read 400 as allowed, as
      `retrieval_evaluation_w2_setup.py` already is.
  - **`cell_feasibility.assess` covers steps 3 to 6.** It checks the
    iteration and the selection, runs `cell_probe.probe_routes`, and calls
    `assemble`.
    - Its `documents` are `setup.read_projected_sources` output, with string
      paths.
    - Steps 1, 2 and 7 (approvals, `open_setup`, the live destination
      recompute and the printed line) stay with W2-RERUN-5.
    - Checking that the selection's `cell_exclusions_sha256` names the
      consumed document is left to `cohort.chain` (W2-RERUN-4) and the
      approvals (W2-RERUN-5).
  - **Own candidate.** It is `selected[i]` for catalog task `i`, because
    `catalog_bytes` emits slot `i + 1` from `selected[i]`.

### W2-RERUN-4 Binding v3, custody record v2, seal refusals and scorecard

- **Files.**
  - **Tools.** `tools/retrieval_evaluation_matched_binding.py`,
    `tools/retrieval_evaluation_w2_seal_records.py`,
    `tools/retrieval_evaluation_w2_seal_inputs.py`,
    `tools/retrieval_evaluation_w2_cohort.py`,
    `tools/retrieval_evaluation_matched_acceptance.py` and
    `tools/retrieval_evaluation_matched_grade.py`.
  - **Test support.**
    `src/test/support/python/common_lore_index_test_support/retrieval_matched_fixture.py`.
  - **Tests.** Their unit tests, plus
    `src/test/int/python/repomap_kg/retrieval/w2_matched_successor.int.test.py`.
  - **Size.** Split a module rather than exceed 400 lines.
- **Tests.**
  - **Feasibility refusals.** `w2_seal:cell_feasibility` refuses each of
    these:
    - an `infeasible` verdict;
    - a census short of the bound allocation's census;
    - an unplanned floor hit;
    - a record that binds another selection, catalog, destinations or
      exposure digest.
  - **Other seal refusals.**
    - `w2_seal:gold_reachability` refuses unreachable planned gold on a
      baseline arm. A record whose only unreachable gold is on a non-baseline
      arm seals.
    - `w2_seal:binding_version` refuses binding v2 at seal.
  - **Chain.** `cohort.chain` takes `cell_exclusions`. It recomputes a v2
    selection at k > 1 and the byte-identical v1 selection with the
    canonical empty document. It refuses an exclusions document whose digest
    the selection does not name.
  - **Custody record v2.** Its sections' shapes and census arithmetic are
    checked.
  - **Scorecard.** It reprints `prior_attempts`, `outcome_exposure`,
    `excluded_by_arm`, `nonbaseline_unreachable_gold` and `cell_drift`.
  - **Golden equality.** On one generated rank and grade, every floor's
    status and fixed-denominator diagnostic equals the binding v2 result.
- **Acceptance.** The floor statuses and the diagnostic computation are
  unchanged.
- **Outcome (W2-RERUN-4).**
  - **New modules (new `W2_ENTRIES` entries).**
    - `retrieval_evaluation_w2_cell_record.py`: binding v3's light record
      reader and cross-binds. The binding is shared with the rank admission
      and the request projection, so this module imports none of step 4b's
      modules. Its constants are copies, and a unit test pins each one to its
      source.
    - `retrieval_evaluation_w2_seal_cells.py`: the seal's final-record, prior
      chain, outcome-party and prior-attempt checks.
    - The reader was first drafted as `retrieval_evaluation_matched_cells`.
      It was renamed because the closure test requires new entries to use the
      `retrieval_evaluation_w2_` prefix.
  - **Files beyond the list.**
    - `retrieval_evaluation_matched_custody.py` reads custody record v2.
    - `retrieval_evaluation_w2_cell_feasibility.py` implements rulings 1
      and 2 and records `query_path` and `attribution`.
    - `retrieval_evaluation_w2_route_sql.py` implements ruling 5.
    - `retrieval_evaluation_w2_closure.py` registers the new entries.
    - `retrieval_evaluation_w2_custody_build.py` has a one-line bridge (see
      the handoff below).
    - Test support: `w2_cell_record_fixture.py` (new) and
      `w2_cohort_world.py`.
    - Tests: the `w2_view_witness`, `w2_reachability` and
      `w2_matched_successor` integration tests.
  - **Ruling 1.** `route_gold` derives
    `query_path(setup, route_descriptor(task, arm))` and classifies with
    `reach_route` on that path. Any class other than `match_*` is
    unreachable. `reach()` is no longer called by step 4b; a unit stub makes
    it raise.
  - **Ruling 2.** The pair is recorded as described under "Cell exclusions
    v1", with reason `native_surface`.
  - **Ruling 3.** `excluded_by_arm` is computed as described under "Custody
    record v2".
  - **Ruling 4.** The private `reachability._prefix` stays, pinned by
    `test_the_adapter_prefix_filters_are_pinned`. No W2-RERUN-2 module is
    edited.
  - **Ruling 5.** Both graph route statements now place the `gold` CTE before
    `node_runs`. They keep only nodes with some evidence at a gold pair: an
    `EXISTS` filter on the node, which on PostgreSQL also requires the
    repository. The per-node run is unchanged, and so is `touched`. On SQLite
    the gold rows now bind before the run ID. `w2_reachability.int.test.py`
    verifies this on both backends.
  - **Binding versions.**
    - The seal writes `cohort.SEAL_BINDING_SCHEMA` and refuses
      `w2_seal:binding_version` before reading anything unless that is v3.
    - Readers accept v2 (eight documents) and v3 (ten). v2 output, including
      the scorecard keys, is unchanged.
    - `matched_quality` adds `cell_drift` only under v3. It counts planned
      rank slots whose observed cell key differs from the record's.
  - **Seal inputs.** The custodian adds `prior_cells` (optional, one per
    earlier iteration), `prior_binding`, `prior_scorecard` and
    `outcome_runs`. The CLI options are `--prior-cells`, `--prior-binding`,
    `--prior-scorecard` and `--outcome-run ROLE PATH`.
  - **Handoff to W2-RERUN-5.**
    - `custody_build.select` passes the canonical empty document as
      `cell_exclusions`, so k = 1 select, setup and witness keep working. This
      is a bridge, not the W2-RERUN-5 rule.
    - `seal_step` and `read_custody_root` still use eight documents. The
      custody rehearsal passes intake, select, setup and witness, then fails
      at `seal` because the custody CLI does not supply the new seal inputs.
      W2-RERUN-5 wires `cells`, the ten-document root and these inputs.
    - Approvals do not yet pin the earlier records that `prior_cells`
      supplies.

### W2-RERUN-5 CLI step 4b, iteration and runbook

- **Files.**
  - `tools/retrieval_evaluation_w2_custody_main.py` and
    `tools/retrieval_evaluation_w2_custody_approvals.py`.
  - `tools/retrieval_evaluation_w2_custody_cells.py` (new; it keeps
    `retrieval_evaluation_w2_custody_build.py` under 400 lines).
  - `tools/retrieval_evaluation_w2_custody_build.py`: `select` takes the
    consumed exclusions as an input. At k = 1 it uses the canonical empty
    document. At k > 1 the input's digest must equal the previous `cells`
    approval's `cell_exclusions_sha256`. `select` calls selection v2 and
    passes `cell_exclusions` to the chain. `seal` passes the consumed
    exclusions to the seal.
  - `tools/retrieval_evaluation_w2_custody_io.py`, if its root and database
    checks need iteration-suffixed names.
  - `docs/ops/w2-successor-heldout.md`: an attempt-2 section, step 4b, the
    iteration recovery and the `cells` approval row.
  - The custody unit test and the rehearsal
    `src/test/int/python/tools/retrieval_evaluation_w2_custody_main.int.test.py`.
- **Tests.**
  - **Approval table.** The `cells` step consumes `select`, `setup` and
    `witness`. `select` at iteration k > 1 consumes `intake` and the previous
    `cells`. `seal` consumes `cells`.
  - **Rehearsal.** It is extended with these cases:
    - a generated iteration 1 that is infeasible by a co-selected
      captured-text file, followed by retirement, iteration 2, a feasible
      verdict and steps 5 to 9;
    - a generated unfilled-slot stop;
    - the iteration cap.
  - **Teardown census.** It still prints nothing after the retired
    iterations' databases are dropped.
- **Outcome (W2-RERUN-5).**
  - **New module.** `retrieval_evaluation_w2_custody_cells.py` (new
    `W2_ENTRIES` entry) holds `cells`. It checks every consumed document
    against the `select`, `setup` and `witness` approvals, and the criteria
    and allocation against the binding pins, before `open_setup` or
    `probe_routes` (the W2-RERUN-1 carry).
  - **Approvals.** `APPROVAL_FIELDS` and `PREREQUISITES` gain `cells`. The
    seal also consumes `cells`. `ITERATED_PREREQUISITES` gives `select` at
    k > 1 the prerequisites `intake` and `cells`. `diagnose` stays out of all
    three tables.
  - **Deviations.**
    - `select` also refuses `w2_cell_feasibility:iteration` when
      `--iteration` does not follow the consumed document or is above 4.
    - `--cell-exclusions` is optional on `select`, `cells` and `seal`. When
      absent it means the canonical empty document, so an omitted document at
      k > 1 refuses `w2_approval:digests`.
    - The refusal-code table's `w2_selection:exclusions` row covers only a
      malformed document. At k > 1, `select` checks the consumed document
      against the previous `cells` approval first, so a document whose
      digest is not approved refuses `w2_approval:digests`.
    - `cells` maps only `open_setup`'s `w2_setup:reopen_destinations`, and
      the recompute check, to `w2_cell_feasibility:setup`. Other reopen
      refusals keep their codes, as in `witness`. A criteria or allocation
      pin mismatch refuses `w2_approval:digests`. A consumed document that
      the selection does not name refuses `w2_selection:exclusions`.
    - `cells` prints `iteration` as well as the digests, verdict and census.
    - **Pinning earlier records.** The seal takes a new repeatable option,
      `--prior-cells-approval`, one per `--prior-cells` and in the same
      order. Approval j must name record j's digest and the exclusions
      document record j handed on. This closes the W2-RERUN-4 handoff gap.
    - Outcome runs use the custody CLI's `--outcome-run ROLE=PATH` form,
      like `--dispatch-run`, not `ROLE PATH`.
    - **Approval paths.** The runbook keeps every iteration's approvals as
      `approvals/iter-k/<step>.json`, not one `approvals/cells.json`. Each
      iteration has its own setup databases, `w2_i<k>_setup_*`.
    - **RD placement.** The prompter's assignment placed RD "before attempt
      2's step 1". The runbook keeps this spec's order (after R4.1, before
      R4b.1), because `diagnose` needs iteration 1's approvals and live
      setup. The runbook records the discrepancy.
  - **Generated feasible world.** The W2-BUILD-12 rehearsal rows cannot be
    feasible. The native floors of slots 1 and 10 see captured text, and the
    `.txt` gold of the navigation floors of slots 4, 6 and 7 is not
    returnable. The new test-support module `w2_feasible_world.py` changes
    generated data only:
    - `companion` files are unrendered `.dat`;
    - body gold moves to `core` text files;
    - slot 1 and slot 10's candidate B select only `companion` and `feeds`;
    - slot 10's candidate A sees only co-selected `core` text.
    The witness's per-generation `core` probe and the 825 body-screen pairs
    still hold. Iteration 1 is infeasible only on A's native route, with
    eleven `native_surface` pairs and no exclusion. Selection v2 picks B, and
    iteration 2 is feasible. `w2_cell_feasibility.int.test.py` asserts both
    verdicts.
  - **Files beyond the list.**
    - `retrieval_evaluation_w2_closure.py` and its unit test register the new
      entry.
    - Test support: `w2_feasible_world.py` and `w2_custody_rehearsal.py`
      (new).
    - Tests: `retrieval_evaluation_w2_custody_cells.unit.test.py` and
      `w2_cell_feasibility.int.test.py` (new).
    - `tools/ci/python_retention_inventory.json`.

### W2-RERUN-6 Diagnosis subcommand

- **Files.**
  - `tools/retrieval_evaluation_w2_reach_diagnosis.py` (new `W2_ENTRIES`
    entry) and its CLI wiring.
  - The runbook's RD section.
  - `retrieval_evaluation_w2_reach_diagnosis.unit.test.py` and an
    integration test on a generated rebuilt setup.
- **Tests.**
  - **Classes.** On a generated setup, a gold with no covering location
    reports `path_absent` on both graph arms, and one with a covering
    location reports `match_*`. The file-node field is reported separately.
  - **Refusals.** A selection, projection-receipt or catalog digest unequal
    to the expected attempt digests refuses `w2_diagnose:cohort`. An unknown
    task refuses `w2_diagnose:task`.
  - **Output.** The printed line holds no paths, tasks or texts, and the
    report is written mode 0600.
  - **No search.** The spy test from W2-RERUN-2 covers this subcommand too.

**Order.** W2-RERUN-1 and W2-RERUN-2 can run in parallel. Then 3, 4, 5 and 6
run in that order.

## Run order (attempt 2)

The custodian (the prompter) runs every step from a clean checkout of the new
frozen candidate. The maintainer approves each step by digest (ADR 0240
decision 3). Every refusal keeps its evidence.

| Step | Action | Approver |
|---|---|---|
| R0 | W2-RERUN-1 to 6 reviewed and committed. W4 and W5 re-pinned. The new frozen candidate is named once for W2, W4 and W5. | Maintainer |
| R0b | Generated rehearsal of steps 1 to 9, including step 4b, one exclusion iteration, an unfilled-slot stop and `diagnose` | Maintainer |
| R1 | `intake` with the same inputs. Its aggregates, `pair_ledger_sha256` and `source_attestation_sha256` must equal attempt 1's, or W2 stops. | Maintainer approves the aggregate |
| R2.k | `select`. At k = 1 it consumes the canonical empty exclusions, and `selection_sha256`, the projection receipt and `catalog_sha256` must equal attempt 1's, or W2 stops. At k > 1 it consumes the exclusions that the previous `cells` approval names. | Maintainer approves the selection digest |
| R3.k | `setup` into iteration-k roots and databases | Maintainer |
| R4.k | `witness` | Maintainer |
| RD | k = 1 only: `diagnose --task …` for the attempt-1 held graph task or tasks, named by the custodian. The output stays with the custodian. | Maintainer approves the run by the R2.1 digests. The disposition category is reported, with no task ID. |
| R4b.k | `cells`. If the verdict is `feasible`, go to R5. If it is `infeasible` and k < 4, the maintainer approves the exclusions, the custodian retires iteration k (see "Iteration recovery"), and the run continues at R2.k+1. If it is `infeasible` at k = 4, or R2 refuses, W2 stops before the seal. | Maintainer |
| R5 | `seal --attempt-id rc010-w2-heldout-2`, binding v3, custody record v2. The custodian attests `outcome_exposure` first. | Maintainer pins the binding digest |
| R6 | `admit`: admission, setup-cost receipt and stale controls | Maintainer |
| R7 | The custodian states the anchor guard's digest. Then `grant` and `rank`, with the guard run before and after. | Maintainer issues the grant |
| R8 | Teardown and `release`. Every retired iteration's databases are already gone, and the `w2\_%` census prints nothing. | Maintainer approves the release digest |
| R9 | `grade`, with the guard run before and after | A separate docs phase records the result and RD's disposition. The maintainer accepts the outcome. |

Case exposure closes at R5. After the seal, an exposure, or any change to a
tool or document, stops W2 (ADR 0240).

## Iteration recovery

An infeasible iteration k is recovered in this order, after the maintainer has
written `approvals/cells.json` for it:

1. Record the printed line.
2. Keep iteration k's output documents (they hold no stores) under
   `$W/iter-k/out` as evidence.
3. Remove iteration k's work root and source root, and drop its four setup
   databases.
4. Check the census for the removed names.
5. Run R2.k+1 with new source, work and output paths and four new empty
   databases.

No iteration's stores may survive into step 8. The release takes exactly the
final iteration's roots and databases, as before.

## Re-pins after the build

- **W2.** `matched_closure` is taken at the new frozen candidate. Attempt 1's
  binding stays pinned to `b267ceb2` and is read only for `prior_attempts`.
- **W4.** Setup rebind V5 on `b267ceb2` is stale, because W2-RERUN changes
  `tools/*.py`, which `context_candidate_source_files` covers. Recompute it,
  and every W4 admission, freeze, capsule and plan, at the new frozen
  candidate.
- **W5.** Re-render and review the exact review's `host_source_sha256s`, the
  operational caller's reviewed envelope (commit and tree) and the activation
  records at the new frozen candidate.
  - **Expected to stay valid:** the host census, the source map, the CI176
    wheel and the PRIOR-REFRESH1 set. No phase touches `src/main`,
    `pyproject.toml` or a W5-pinned file.
  - **Verify, don't assume.** Run the census and source-map checks without
    `--write`. Regenerate only if a check fails, and record why.
- **Rehearsal and guard.** Rerun the R0b rehearsal and the W2 closure guard
  at the frozen candidate.
- **Hosted.** CI176 is not rebound.
- **Stop.** If any W4 or W5 one-use step was spent on `b267ceb2`, stop for a
  maintainer decision. Do not split the candidate.

## Discrepancies recorded

- **Exposure statement versus prompt content.** The phase brief says attempt-1
  results were seen only by the custodian. The same brief gave this design
  dispatch the held rows' identifiers, statuses, counts, one mean and the
  mechanisms. That is outcome material without case text. `outcome_exposure`
  must list the custodian and every party of the design dispatch: its
  planner, plan reviewer, producer, work reviewer and closeout.
- **The witness's floor check is narrower than its name.** W2-BUILD-7
  describes check 4 as "floor cells are checked". `floor_cells` compares five
  of the nine cell fields. This spec leaves the witness unchanged and adds
  step 4b.
- **Two uses of "feasibility".** ADR 0240 decision 8's step F is a
  "feasibility gate" over intake. Step 4b is named `cells`, and its codes are
  `w2_cell_feasibility:*`, so the two do not collide.
- **Route-scope prefix (W2-RERUN-3).** The prefix ambiguity that W2-RERUN-2
  recorded is resolved by the "Prefix ruling" under Definitions: each arm
  adapter's own filter governs.
- **Single contributor other than `o` (W2-RERUN-3; resolved in W2-RERUN-4).**
  W2-RERUN-3 left this open and refused `w2_cell_exclusions:shape`. Prompter
  ruling 2 records the pair `{c, o}`; W2-RERUN-4 gives it the reason
  `native_surface`, pending ratification. See "Cell exclusions v1".
- **`excluded_by_arm` (resolved in W2-RERUN-4).**
  - Custody record v2 asks for a per-arm count of exclusions and
    incompatible sets by reason.
  - An exclusions row carries no arm, and one exclusion or set can come from
    routes on several arms.
  - This spec said the per-arm attribution is derivable from the records.
    That is not exact. The records keep no native causality, so a re-derived
    attribution can over-count a native route whose own candidate was not
    causal.
  - W2-RERUN-4 therefore records each route's derived rows on the route
    (`attribution`). It counts from the records of every earlier iteration,
    once per arm that derived the row in the iteration that added it. See
    "Custody record v2".
- **Scanner gate at the W2-RERUN-3 base (W2-RERUN-3).**
  - `tools/ci/scanner_suppressions.py`, whose baseline is unchanged since
    `4b752d84`, already reports `added=7` at the base commit `5db3d778`.
  - The seven directives are in W2-RERUN-1 and W2-RERUN-2 files:
    `retrieval_evaluation_w2_cell_probe.py:143`,
    `retrieval_evaluation_w2_reach_sql.py:165,208`,
    `retrieval_evaluation_w2_reachability.py:142,209` and
    `retrieval_evaluation_w2_reachability.unit.test.py:115,119`.
  - W2-RERUN-3 adds none. Its closeout removed the inert
    `# noqa: BLE001` at `retrieval_evaluation_w2_cell_probe.py:143`: no ruff
    configuration selects `BLE`, and retention runs ruff with
    `--ignore-noqa`. The explanation stays as a plain comment, as `5db3d778`
    did for the same directive elsewhere. The gate then reports `added=6`.
  - The remaining six are in the reachability files that W2-RERUN-2A owns in
    parallel, which this phase does not edit. They must be removed by
    narrowing (ADR 0117) in W2-RERUN-2A or a follow-up before the gate
    reaches `added=0`.
  - At W2-RERUN-4 (base `b65e0923` plus this phase), the gate reports
    `added=0` and `broadened=0`.

## This spec would be wrong if

- **The nonce probe misses how a cell is set.** This fails if any of these
  hold:
  - an arm's cell (effective mode, surface, fallback, style or completion)
    depends on query text or hit count in a way the nonce probe does not
    reproduce;
  - a path other than native `failed_stdout_overflow` or `failed_timeout`
    sets the match surface to `none`, or the execution state to failed, only
    for real queries;
  - a zero-hit nonce result lands in a different state from a real query
    that has hits.
- **Destination digests do not pin the native cell.** For example, the
  destinations digest does not bind native `path_to_surface` or the scoped
  set, so the step 6 re-materialized view reports a different cell from step
  4b.
- **Cells are unstable.** Cells vary by repetition or by run order.
- **Reachability needs more than a read.** For example:
  - the graph or FTS census needs a search API, a `src/main` change, or
    tables other than the named ones;
  - the graph census misses a location that navigation search can return;
  - the census counts a location that navigation search can never return.
- **Representation is assumed to mean searchability.** If a reader takes
  "represented" to mean "searchable", the spec is misread. A represented gold
  that navigation search cannot match by any query is a genuine baseline
  retrieval miss, and this spec does not exclude it. *W2-RERUN-2A amendment:*
  the census also misleads when the arm's query path can never return the
  gold's evidence kind. `reach_route` classifies that case `not_returnable`.
- **Returnable is taken as retrievable** (W2-RERUN-2A). `reach_route` gives
  a necessary condition, not a sufficient one. It is wrong to read
  "returnable" as "retrievable for this task" if any of these matters:
  - **Query-dependent bounds.** Navigation's scan and page limits, the
    lexical and grep bounds, and the canonical-key ordering depend on query
    text, so they are not modelled.
  - **Handoff locators.** The graph handoff reads one canonical key from the
    plan, with a limit of 5. The native handoff returns only the plan's own
    locator. Both are modelled as kind-returnable.
  - **Binary files.** A text-surface native file that `git grep -I` treats as
    binary is not detected.
  - **One malformed observation.** It fails the whole observations read for
    any query that matches it, not just its own row.
  - **Observation type checks.** The PostgreSQL observation reader's `kind`
    and `source_id` type checks are not reproduced, because the census does
    not select those columns.
  - **Adapter drift.** The query-path derivation disagrees with an adapter's
    dispatch. The agreement unit test exists to catch this.
- **Attribution is wrong.** This fails if either holds:
  - a route's cell or reachability depends on candidates outside its scope's
    contributors, for example graph node merging across bindings;
  - adding a candidate's sources removes a location covering another
    candidate's gold;
  - the native surface changes for a reason other than a scoped
    non-metadata file, so the native surface attribution misses a culprit.
- **The split reachability rule misleads.** A reader takes a passing baseline
  floor as evidence about ranking over unconditioned cases, or takes the
  product-versus-baseline gap as unbiased. Both are conditioned on baseline
  representation, so the gap is understated.
- **The selection readers diverge.** Any reader of a selection (projection,
  chain, seal, catalog receipt) still accepts only v1, or recomputes the
  selection without the consumed exclusions.
- **Attempt 1 is not reproduced.** Iteration 1 does not reproduce attempt 1's
  selection, projection receipt and catalog digests, or a rebuild of
  identical sources does not give the graph the same locations.
- **The iteration loop does not end.** The loop does not end within four
  iterations on inputs where some feasible cohort exists. If this happens,
  the cap is the stop rule; it is not a defect to engineer around.
- **A phase touches pinned files.** A phase must touch `src/main`,
  `pyproject.toml`, a W5-pinned file or the witness modules to fit in four
  hours.
- **A one-use step was spent.** A W4 or W5 one-use step was spent on
  `b267ceb2`.
- **The record leaks.** The feasibility record, the exclusions, or the
  diagnosis line reveals anything about how the real queries rank.
