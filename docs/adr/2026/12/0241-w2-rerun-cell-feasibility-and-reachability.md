# ADR 0241 W2 rerun: cell feasibility and gold reachability

## Status

Accepted on 2026-12-13 by the CLOE v0.1.0 prompter, who holds the maintainer's
delegated gate authority, as the decision of approved phase
CLOE-RC010-W2-RERUN-DESIGN1, subject to that phase's final review. The
maintainer chose to fix W2 and rerun it. Amended by
[ADR 0242](0242-w2-supplement-authoring-and-attempt-3.md) for attempt 3
(custody record, prior attempts, outcome exposure and approvals). Amended by
[ADR 0243](0243-w2-allocation-v2-slot-1-4-family-swap.md) for attempt 3.
Allocation v2 changes seven targets' `planned_distinct_positives` and so
their fixed denominators: the -01 targets on projection (both backends) and
native rise from 5 to 6, `FTS-01` from 3 to 4, and graph-04 (both backends)
and NATIVE-05 fall from 2 to 1. Each GRAPH-05 stays at 3. Decision 2's
statement that the denominator never shrinks holds within an attempt only:
across attempts 1 and 3 it does not, and attempt 3's scorecard discloses
both allocation digests.

This ADR amends [ADR 0240](0240-w2-successor-build-custody-and-binding.md) as
follows:

- it adds custody step 4b;
- it adds binding v3 and custody record v2;
- it amends the eligibility used by selection, which ADR 0238 rule 4,
  [ADR 0239](0239-w2-council-overlap-review.md) rule 6 and ADR 0240
  decision 6 define.

It leaves unchanged the criteria, allocation, floors, schedule, scorecard rules
and fixed-denominator diagnostic of
[ADR 0237](0237-w2-matched-successor-study-binding.md). The build is specified
in [the W2 rerun spec](../../../specs/cloe-w2-rerun-v1.md).

## Context

Attempt `rc010-w2-heldout-1` ran steps 1 to 9 of
[the custodian runbook](../../../ops/w2-successor-heldout.md) on `b267ceb2`.
All seven costs, delivery and the five invariants passed. Twelve of the 15
quality floors passed. Three rows hold the gate. The custodian reported them
by row identifier, status, count and mechanism, with no case text.

**`QUAL-V2-NATIVE_TOOLS_BASELINE-05` was unmeasured, and this is an instrument
defect.** None of its 2 planned cases was graded. Source inspection confirms
the mechanism:

- **The pinned cell.** The allocation cell is `current_literal_enumeration` on
  `stored_metadata`, with a null fallback.
- **What the adapter derives.** `tools/retrieval_evaluation_native.py`
  (lines 123 to 139) builds the scoped paths from every view path in the
  task's selected bindings under its prefix. It reports `stored_metadata`
  only when all of them are extracted-metadata files. Otherwise it reports
  `literal_captured_text` on `captured_text`, with a caller-selected fallback.
- **What the grader then sees.** `matched_quality`
  (`tools/retrieval_evaluation_matched_grade.py`) finds no membership in the
  pinned cell.
- **What the witness missed.** `floor_cells`
  (`tools/retrieval_evaluation_w2_view_witness.py`) compares only backend,
  exposure, requested mode, stratum and style. It never compares
  `effective_mode`, `match_surface` or `fallback`, which come from the
  envelope (`CELL_FIELDS` in `tools/retrieval_evaluation_matched_binding.py`).
- **The result.** Nothing before the seal compared the full cell an arm will
  report with the pinned cell.

**`QUAL-V2-CURRENT_GRAPH_BASELINE-{POSTGRESQL,SQLITE}-05` failed.** Three
planned cases were graded, with a recall@5 mean of 0.666667 against a floor of
1.0. On one `ranked_discovery` metadata task, both graph backends completed
with zero hits. The generation databases were dropped at step 8, so nobody can
tell an exposure gap from a ranking miss.

Source facts that constrain this decision:

1. **The native adapter and its view are W5-pinned.**
   `retrieval_evaluation_native.py`, `retrieval_evaluation_views.py` and
   `retrieval_evaluation_grading.py` are pinned by
   `tools/w5_native_qualification_host_closure.json`. The adapter's cell logic
   cannot be factored out, so any check must call the adapter itself.
2. **A floor cell is the criterion's own cell.** `_allocation` requires the
   target cell to equal the criterion row's cell. The criteria are
   digest-pinned and bound to calibration provenance.
3. **Unplanned routes can hold a floor too.** `matched_quality` marks a floor
   unmeasured when an unplanned (task, arm) route lands in its cell. A check
   must therefore cover all 72 routes, not just the 45 planned memberships.
4. **Feasibility depends on the cohort.**
   - **One merged tree.** `_documents` in
     `tools/retrieval_evaluation_w2_selection.py` merges every selected
     candidate's source records into one tree per generation, and generation
     2 overlays generation 1.
   - **Native.** Its scoped set therefore includes other candidates' files.
   - **Which arms.** A route's native surface depends on the whole cohort,
     not only on the task's own candidate. So, in principle, may a store
     arm's exposure.
5. **Navigation search can return any node.** It returns any node whose
   locations fall at a path in the task's selected bindings and prefix
   (`_execute_navigation_or_locations_mode`,
   `tools/retrieval_evaluation_graph.py`). A hit is not limited to the file
   node.

   *Amendment (W2-RERUN-2A, 2026-12-13):* this fact was overstated.
   Navigation search returns only evidence whose role is `direct`. The SQL
   computes that role with `_EVIDENCE_ROLE_SQL` (`node_location_queries`). In
   practice it is the Python and Markdown producers' evidence on their own
   node kind, so a node of any other kind, for example a plain text file node,
   is never returned. The adapter reads only the location source's binding
   and path, with no prefixed-path fallback. With exactly one selected
   binding, the node must also pass the single-binding source-admission check
   (`source_scope_admission` and `_Admission`). The graph arm's other query
   paths differ: a direct handoff uses `node_locations` with
   `evidence_role="direct"`, and the `current_literal_enumeration` and
   `exact_identity` modes read the fenced current observations.
6. **The grader credits overlap.** It credits a hit when binding and path
   match and either side has null lines or the spans overlap
   (`_locator_matches_gold`). The witness's `covering` instead uses ruling (a)
   containment.
7. **The store has no path enumeration API.** The product exposes only
   `navigation_search` and `node_locations` (by canonical key). No `src/main`
   read lists lexical documents.
8. **The selector picks one candidate per slot.** It takes the first eligible
   candidate per slot in descriptor order and stops on an unfilled slot. Its
   output bytes are `cloe-w2-matched-selection-v1`.
9. **The name "feasibility" is taken.** ADR 0240 decision 8 already uses
   "feasibility gate" for step F.

## Decision

1. **Pre-seal cell feasibility (decision A).**
   - **Where it runs.** New custody step 4b, subcommand `cells`. It runs after
     step 4 (witness) and before step 5 (seal), on the live setup reopened
     with `open_setup`. It requires the `select`, `setup` and `witness`
     approvals. Its approval record `cells` names
     `cell_feasibility_sha256` and `cell_exclusions_sha256`.
   - **Which routes it probes.** Every one of the 72 (task, arm) routes is
     probed once, through the same live route seam the witness and the rank
     use: `MixedStoreRoute.execute` for store arms and
     `execute_native_baseline_task` over the setup's native view. Step 4b
     calls the unwrapped seam `_execute` in
     `tools/retrieval_evaluation_w2_view_probes.py` inside its own guard. It
     does not call `run`, which refuses with the witness's code
     `w2_witness:probe`. That module is not edited.
   - **How each request is built.** The request comes from the task through
     the same request builder the rank inputs use. Only the plan's text
     fields (`query`, `graph_query`, `patterns`) are replaced, by a
     deterministic nonce. The nonce is `w2cell` followed by 24 hex
     characters of SHA-256 over the catalog and destinations digests. The
     step refuses `w2_cell_feasibility:nonce` if the nonce occurs in any
     projected byte.
   - **Direct-handoff routes.** These run their own locator request, because
     a nonce locator would land in a different state. Only the cell fields
     and the execution state are kept. Hits are discarded before any other
     reading. This adds nothing the witness's graph-key evidence and the
     catalog's handoff recheck do not already establish.
   - **The observed cell.** It is computed through `upgrade_slot_to_v2` and
     `cell_key`, as the grader does. No grade exists before the rank, so the
     slot dict is exactly `{"comparability_stratum":
     task.comparability_stratum}`, the one cell field that the grader takes
     from the grade rather than from the envelope or the arguments. `backend`
     is derived as in `matched_quality`, and `comparator_exposure` is the
     route's label in the approved exposure document.
   - **Bounded refusals.**
     - `w2_cell_feasibility:probe`: a nonce probe returns any hit, or an
       adapter raises.
     - `w2_cell_feasibility:setup`: the live destinations differ from the
       approved ones.

     These are instrument failures and are never turned into exclusions.
   - **Findings that are not refusals.** These are recorded, attributed under
     decision 2, and turn the verdict `infeasible`:
     - `pinned_mismatch`: a planned membership's observed cell is not its
       pinned cell;
     - `not_completed`: the probe's execution state is not `completed`;
     - `unplanned_floor_hit`: an unplanned route lands in any of the 15
       floor cells;
     - unreachable planned gold on a baseline arm (decision 3).

     Unreachable planned gold on a non-baseline arm is counted but never
     changes the verdict.
   - **Record.** The step always writes the canonical ASCII
     `cloe-w2-matched-cell-feasibility-v1` record. It holds task IDs, arms,
     generations, observed cells, execution states, reachability classes,
     candidate commitments and digests. It holds no text, query or path. The
     step prints only digests and counts.
   - **Seal.** Binding v3 binds two more documents: the record as
     `cell_feasibility`, and the exclusions document that the final selection
     consumed as `cell_exclusions` (decision 2). The seal refuses
     `w2_seal:cell_feasibility` unless all of the following hold:
     - the record's verdict is `feasible`;
     - all 45 planned memberships match their pinned cells, and there are 0
       unplanned floor hits;
     - the record binds the same selection, catalog, destinations, exposure
       and consumed-exclusions digests as the seal's other inputs.

     It refuses `w2_seal:gold_reachability` unless every planned gold on a
     baseline arm is reachable (decision 3).
   - **Diagnostic at grade.** The scorecard reprints a `cell_drift` count of
     planned rank slots whose cell differs from the record's. It is
     diagnostic only. The floor statuses are computed exactly as before.

2. **A membership that fails feasibility (decision B): ineligibility, not
   re-derivation.** The ADR 0237 criteria, allocation, floors, required
   floors and cells are unchanged, and no floor is lowered.
   - **Attribution.** For each failing route, its contributors are the
     selected candidates that have at least one projected source record in
     the route's scope: the task's generation tree after the overlay, its
     selected bindings, and its prefix. Let `o` be the task's own candidate.
     Attribution uses the narrowest cause the record can establish, per
     failure kind:
     - **Native surface failure.** A planned native membership whose pinned
       `match_surface` is `stored_metadata` lands elsewhere. Its causal
       contributors are the contributors that supply at least one scoped
       file that is not an extracted-metadata file. One such file is enough
       to change the adapter's surface. If `o` is causal, the failure is
       intrinsic and `o` is excluded. Otherwise, each causal contributor `c`
       records the pair `{o, c}` as incompatible.
     - **Unreachable planned gold on a baseline arm.** Intrinsic: `o` is
       excluded.
     - **Every other failure.** This covers any other cell mismatch,
       `not_completed` and `unplanned_floor_hit`. The record cannot isolate
       a cause. If `o` is the only contributor (or there are none), `o` is
       excluded. Otherwise the whole contributor set is recorded as one
       incompatible set with reason `unattributed`.
   - **The exclusions document.** `cloe-w2-matched-cell-exclusions-v1` is
     cumulative and sticky. It chains to its predecessor's digest.
     Iteration 1 consumes the canonical empty document: `previous_sha256`
     null, no rows, `iterations` 0. A feasible step 4b writes no new
     document. The document a selection consumed is the one bound at the
     seal and named by custody record v2.
   - **Eligibility, amended.** Selection eligibility is now the attestation
     eligibility of ADRs 0238 to 0240 minus the excluded candidates. The
     overlap receipt's `eligible` set stays attestation-only, and its
     existing check is unchanged. Exclusions apply after it.
   - **Selection v2.** Slots are filled in order. In each slot, the first
     candidate in descriptor order is chosen that is eligible and that would
     not complete any recorded incompatible set with the candidates already
     chosen. An unfilled slot still refuses `w2_selection:unfilled_slot`.
   - **Selection bytes.** With an empty exclusions document, selection emits
     byte-identical `cloe-w2-matched-selection-v1`. Otherwise it emits
     `cloe-w2-matched-selection-v2`, which adds `cell_exclusions_sha256`.
   - **Every selection reader accepts v2.** Today `_selected_documents`
     (`tools/retrieval_evaluation_w2_selection.py`) admits only v1's schema
     and key set. `projection_receipt` and `project` go through it, and they
     are called by `custody_build.select`, by `cohort.chain` and so by the
     seal. `cohort.chain` also recomputes `selection.select` and requires
     byte equality. The build therefore does the following:
     - extends the projection reader to accept v2, with v1 behaviour
       byte-identical;
     - makes `cohort.chain` take the consumed exclusions document and
       recompute the selection with the v2 rule;
     - makes the exclusions document a `select` input and a seal input.
   - **Iteration.** The loop is select, setup, witness, cells. Each
     infeasible iteration forbids the cohort it tested, so no cohort repeats.
     At most four iterations run. A fifth would be needed, an unfilled slot,
     or fewer than 12 eligible candidates stops W2 before the seal. The rank
     stays unspent, and the next step needs a new maintainer decision.
   - **Fixed-denominator diagnostic.** Its definition and denominators are
     unchanged: the allocation's `planned_distinct_positives` (2 for
     NATIVE-05, 3 for each GRAPH-05). A replacement candidate fills the same
     slot and inherits its `required_floors`, so the denominator never
     shrinks. After this decision, "unmeasured" can arise only from
     instability, non-completion at rank, or cell drift at rank, and never
     from a cell that was infeasible before the seal.

3. **Gold reachability (decision C): a locator-only witness inside step 4b.**
   - **What it proves.** For each planned membership and each positive gold
     target, it proves that the gold locator is represented in that arm's
     exposure. Matching uses the grader's own rule (`_locator_matches_gold`):
     the same binding and path, and either side's lines null or the spans
     overlapping.
   - **What each arm reads.** Every read applies the arm's own
     selected-binding and prefix filters:
     - **Graph.** A read-only census of every location of every node in the
       accepted publication at the gold `(binding, path)`. It is pinned to
       the live destination's publication, not to the file node alone.
     - **Captured projection.** The projection's file rows and their captured
       line ranges.
     - **FTS.** A read-only census of the published lexical generation's
       document and chunk rows.
     - **Native.** The gold path is in the adapter's scoped set.
   - **Classes.** The classes are `match_null_lines`, `match_overlap`,
     `path_no_overlap`, `path_absent` and `lookup_refused`. Only the first two
     are reachable.

     *Amendment (W2-RERUN-2A, 2026-12-13):* being represented in an arm's
     exposure is not enough for eligibility. A gold the arm's query path can
     never return must not count as reachable, or a baseline arm is graded on
     a gold it structurally cannot return.
     - **The new class.** `not_returnable` is appended to the classes and is
       not reachable. It means the gold is present in the exposure, but no
       location the route's query path can return matches it.
     - **The new function.** `reach_route(setup, arm, query_path, golds)`
       classifies against the locations each (arm, query path) can return.
       It derives that set from the adapters' own code and constants.
     - **The query path.** It is derived from catalog descriptors only, by
       the adapter's own dispatch order, never from query text.
     - **`reach()`.** It stays exposure-only and unchanged.
     - **The switch.** W2-RERUN-4 switches the eligibility caller to
       `reach_route`.

     The rule and its limits are in the spec's "Returnability per (arm, query
     path)".
   - **How it avoids becoming a dry run.**
     - The reachability API accepts only a locator-only type (task ID,
       generation, bindings, prefix, gold locators), so it cannot receive a
       question, query or plan.
     - It calls no search or ranking entry point, which a spy test enforces.
     - It reports classes and counts only.
     - It can only exclude candidates. It never edits a plan, gold or query.
     - Being represented is a necessary condition, not a sufficient one. It
       says nothing about whether a ranking would return the locator.
   - **The rule depends on the arm's class.** Baseline arms are those whose
     ID contains `_baseline`: `native_tools_baseline` and both
     `current_graph_baseline:*`. Non-baseline arms are
     `captured_projection_reference:*` and `postgres_native_fts:postgresql`.
     - **Baseline arm.** Unreachable planned gold makes the task's candidate
       ineligible through decision 2.
     - **Non-baseline arm.** The case is kept, and step 4b's verdict does not
       change. The record counts it as `nonbaseline_unreachable`. The rank
       then measures the row as it is, so it is expected to fail its floor.
       This is an exposure defect in the arm under test, which the
       acceptance gate exists to catch. Excluding the case would hide it.
     - **Unplanned routes.** Their reachability is recorded as counts only.
   - **Recommendation and bias.**
     - **Why baselines are excluded.** The alternative was to keep a
       baseline-unreachable case and report the row failed. That ties a 1.0
       baseline floor to corpus authoring, not to retrieval. It biases the
       comparison against narrow-exposure baselines for a construction
       reason, and it makes "failed" uninterpretable.
     - **What excluding baselines costs.**
       - W2's baseline rows then measure ranking given representation.
       - It raises the baseline floors' pass probability, chiefly for the
         two graph baselines. That makes the acceptance gate easier to pass
         on baseline rows.
       - It removes cases that a non-baseline arm would win only through its
         wider coverage. The product-versus-baseline comparison is then
         understated. That direction is conservative for any product claim,
         not favourable to one.
     - **Why non-baselines are not excluded.** Applying the same exclusion to
       non-baseline arms would be anti-conservative. It would remove exactly
       the evidence of a product exposure defect and raise the non-baseline
       rows' pass probability. A uniform rule was therefore rejected.

     The scorecard reprints per-arm exclusion counts by reason and the
     `nonbaseline_unreachable` count. These disclose the conditioning but do
     not neutralize it.

4. **The custodian diagnosis tool (decision D).**
   - **The command.** `diagnose` is a read-only subcommand. It requires the
     `select`, `setup` and `witness` approvals and reuses the decision 3
     core.
   - **What it reports.** For each `--task` named, and for each arm and
     positive gold, it gives the reachability class. For graph arms it adds
     the file-node lookup (`node_locations` on `graph_file_key`, with
     `evidence_role="all"`) and the count of covering locations.
   - **What it never does.** It never seals, admits, ranks or writes outside
     its own report path.
   - **Where it runs.** It runs on iteration 1 of attempt 2. That iteration
     rebuilds the attempt-1 cohort from a fresh root at steps 3 and 4. Before
     `diagnose` may run, iteration 1's selection, projection receipt and
     catalog digests must equal attempt 1's retained digests
     (`w2_diagnose:cohort`).
   - **Who sees the output.** The private report
     `cloe-w2-reach-diagnosis-v1` and its one printed line of digest and class
     counts go to the custodian only. Only the categorical disposition
     (`exposure_gap`, `retrieval_miss` or `indeterminate`), with no task ID,
     leaves the custodian. It is recorded by the later results docs phase.
   - **If iteration 1 does not reproduce attempt 1.** Then no diagnosis is
     run, and attempt 1's graph rows are recorded `indeterminate`.

5. **Rerun protocol (decision E).**
   - **Attempt 1.** `rc010-w2-heldout-1` is terminal (its rank and grade are
     spent) and not accepted. It is superseded for the v0.1.0 W2 gate.
     - **Retained read-only:** its whole private root. That covers the
       approvals, printed lines, custody root, rank and grade exits and the
       scorecard.
     - **Not an input to attempt 2:** none of it is, except the digests
       compared at R2 and RD.
     - **Never combined with attempt 2:** it is never pooled or averaged
       with attempt 2.
   - **Attempt 2.** `rc010-w2-heldout-2` uses fresh roots and fresh
     databases, with the same council disposition, ledgers, label map,
     inventory, history and attestation. Selection is rerun under
     decision 2's amended rule. Iteration 1 must reproduce attempt 1's
     selection, projection receipt and catalog digests exactly, or W2 stops.
   - **Custody record v2.** It adds these sections:
     - `cell_feasibility`: record and exclusions digests, iteration count,
       counts, and per-arm exclusions by reason;
     - `prior_attempts`: attempt ID, binding and scorecard digests, and the
       disposition `terminal_not_accepted_superseded`;
     - `outcome_exposure`: the parties that saw any attempt-1 outcome.

     `case_exposure` is unchanged. Binding v3 pins the eight v2 documents
     plus `cell_feasibility` and `cell_exclusions`. New seals refuse binding
     v2. `SOURCE_MEMBER`
     and the rank admission semantics are unchanged.
   - **Exposure.**
     - **Who saw outcomes.** The custodian saw attempt-1 per-row outcomes.
       The held rows' identifiers, statuses, counts, one mean and the
       mechanisms (no case text) reached this design dispatch, its reviewers
       and its closeout through the phase prompt.
     - **How it is recorded.** `outcome_exposure` lists every such party with
       `tunes_retrieval: false`. The custodian attests to the list before
       the seal.
     - **What makes the claim checkable.** No product or criteria change
       exists to be tuned. Between `b267ceb2` and the frozen candidate,
       `git diff` shows no `src/main` or `pyproject.toml` path, and the
       criteria and allocation digests are unchanged.
   - **Anchor guard.** Its semantics are unchanged: it runs before and after
     rank and before and after grade. The custodian's anchors cover the
     attempt-2 roots and the unchanged attempt-1 retained root. The custodian
     states the guard's digest to the maintainer before R7.
   - **One use.** Attempt 2's result stands whatever it is. A genuine graph
     ranking miss may hold the gate again. There is no third attempt without
     a new maintainer decision.
   - **Approvals.** The custodian runs every step, and the maintainer approves
     each one by digest (ADR 0240 decision 3). The step list is in the spec.

6. **Downstream (decision F).**
   - **W4.** Every W2-RERUN phase changes `tools/*.py`, so W4 setup rebind
     V5 on `b267ceb2` is stale. It is recomputed at the new frozen candidate,
     with every W4 admission, freeze, capsule and plan.
   - **W5.** Its review pins are re-rendered at the new frozen candidate. No
     phase touches `src/main`, `pyproject.toml` or a W5-pinned file, so the
     W5 census, source map, CI176 wheel and PRIOR-REFRESH1 stay valid. That
     is verified, not assumed.
   - **The candidate.** One new frozen candidate is named once for W2, W4 and
     W5. If any W4 or W5 one-use step was already spent on `b267ceb2`, W2
     stops for a maintainer decision rather than splitting the candidate.

## Consequences

- **The slot conflict is now caught before the seal.** The attempt-1 native
  conflict is a cohort-level slot conflict. If every alternate of an affected
  slot is excluded or incompatible, W2 stops before the seal, with
  `w2_selection:unfilled_slot` or a fifth-iteration stop. That is not grounds
  for any change to a floor, allocation or cell. A new maintainer decision is
  required.
- **The rule was designed after the outcome was seen.** Decisions 2 and 3
  were chosen after the custodian had seen attempt 1's outcomes.
  - **If RD finds an exposure gap,** decision 3 mechanically excludes
    attempt 1's failing graph case at iteration 1, and its slot is refilled.
    That can turn GRAPH-05 from failed to passed.
  - **If RD finds a retrieval miss,** the case stays (if it is still
    selected), and GRAPH-05 is expected to fail again.

  The rules are not fitted to the observed result for these reasons:
  - they are stated in terms of exposure and cells, not ranking;
  - they apply to all 15 floors and all six arms;
  - they are computed mechanically before the seal;
  - they change no product code, criterion, floor or query.

  Even so, a reader should know that the exclusion rule was adopted with the
  attempt-1 outcome in view. The scorecard's per-arm exclusion counts and
  `prior_attempts` make this visible.
- **Replacement cases have not been run.** The replacement candidates come
  from the same council-reviewed pool of 23. Their outcomes are unseen,
  because attempt 1 ranked only the selected 12.
- **The greedy rule can stop early.** Selection v2 does not backtrack, so it
  can stop even where some other cohort would be feasible. That keeps the
  frozen protocol's first-eligible character and its determinism. An
  `unattributed` incompatible set is avoided by dropping whichever member is
  chosen last, which need not be the cause. Repeated `unattributed` failures
  can therefore exhaust the four iterations. The record's reason counts show
  this to the maintainer.
- **Custodian workload.** Each iteration adds a setup, a witness, step 4b,
  and the retirement of its roots and databases.
- **Grading.** The rank, grade, criteria and denominators are unchanged. The
  scorecard gains reprinted fields only.

## Rejected alternatives

- **Re-deriving the allocation cell from the arm's behaviour (B option (i)).**
  The cell is the criterion row's own cell, which the criteria digest and the
  calibration provenance pin. Re-deriving it changes the frozen ADR 0237
  criteria and the allocation digest, and it fits the instrument to observed
  behaviour.
- **Dropping the infeasible membership from the allocation.** That changes
  `planned_distinct_positives` and so the fixed denominator.
- **Excluding the task's candidate on every failure.** Failures can be caused
  by co-selected candidates (Context fact 4). Blaming the task's own
  candidate would exclude feasible cases and make the outcome depend on
  iteration order.
- **Counting every in-scope candidate as a cause.** For the native surface,
  the cause is known exactly: a non-metadata scoped file. Treating every
  contributor as a cause would miss an own-candidate culprit and record
  near-cohort-sized sets that greedy selection cannot resolve.
- **One reachability rule for every arm.** It would exclude the cases that
  show a non-baseline exposure defect (decision 3).
- **Factoring the native cell logic out of the adapter.** It is W5-pinned. A
  copy could drift from the code the rank actually runs.
- **Containment (`covering`) as the reachability test.** It is stricter than
  the grader, so it would exclude golds the grader can credit.
- **A separate diagnosis root with its own databases.** Iteration 1 of
  attempt 2 already rebuilds the attempt-1 cohort. A second build would add
  databases and teardown with no added information.
- **Keeping attempt-1 stores for diagnosis.** They were dropped at step 8, as
  the runbook required, and the teardown census proved it.

## This decision would be wrong if

- an arm's cell depends on the query text or the hit count in a way the nonce
  probe cannot reproduce, beyond the known native
  `failed_stdout_overflow`/`failed_timeout` path, which sets `match_surface`
  to `none`;
- the step 6 native view re-materialization can report a cell different from
  step 4b's under an equal destinations digest;
- a covering graph location exists that navigation search can never return
  at that locator, or a location navigation search can return is missed by
  the census;
- adding another candidate's sources can remove a location covering a gold;
- the native surface can change for a reason other than a scoped
  non-metadata file, so that the causal attribution misses a culprit;
- excluding baseline-unreachable cases removes enough baseline difficulty
  that a baseline floor passing says nothing about ranking, or a reader
  takes the understated product-versus-baseline gap as the true gap;
- the reachability reads need a search API or a `src/main` change;
- iteration 1 does not reproduce attempt 1's selection, projection receipt
  and catalog digests;
- a party that saw attempt-1 outcomes is missing from `outcome_exposure`;
- a W4 or W5 one-use step was spent on `b267ceb2`.
