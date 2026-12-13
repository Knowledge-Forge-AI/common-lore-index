# W2 supplement: replacement candidates and attempt 3

Status: accepted under
[ADR 0242](../adr/2026/12/0242-w2-supplement-authoring-and-attempt-3.md) and
amended by
[ADR 0243](../adr/2026/12/0243-w2-allocation-v2-slot-1-4-family-swap.md).
ADR 0243 brings in allocation v2, in which slots 1 and 4 swap families.

This spec extends two earlier specs, and everything in them still holds
unless this spec says otherwise:

- [the W2 successor build spec](cloe-w2-successor-build-v1.md);
- [the W2 rerun spec](cloe-w2-rerun-v1.md).

Building these tools authorizes no custody step. Each custody step needs the
approval listed under "Run order (attempt 3)".

## Scope

**In scope:**

- the authoring brief, `lint` and `probe`;
- the in-tree producers for the new inventory, ledger, screen inputs,
  council cases and label map;
- the supplement council and `compose`;
- custody record v3;
- the P1 and P2 pin commits;
- the attempt-3 run order, stop rules and re-pins;
- allocation v2 and its consumers (W2-SUPP-0).

**Out of scope:**

- the criteria, floors, cells, schedule, cost rules, invariants and the
  definition of the fixed-denominator diagnostic;
- any allocation change other than allocation v2;
- `SLOTS`, selection v2, step 4b, `reach_route`, attribution and the
  four-iteration cap;
- `CANDIDATES`, `CALIBRATION`, `EXPOSED_HELDOUT`, `HISTORICAL`, `PAIRS` and
  the history;
- `src/main`, `pyproject.toml`, and any file pinned by
  `tools/w5_native_qualification_host_closure.json` or
  `tools/w5_role_sources/source-map-v1.json`. That includes
  `retrieval_supplement_primitives.py`, `retrieval_evaluation_native.py`,
  `retrieval_evaluation_views.py`, `retrieval_evaluation_grading.py`,
  `retrieval_evaluation_scope.py` and `retrieval_evaluation_matching.py`.
  New code may import these files but never edit them, and new helpers go
  in new modules;
- any case text, inventory row, journal, custody root or result. Build and
  review dispatches use generated fixtures only.

## Plan disposition

The design plan was **amended**. Its core choices are kept:

- replace in place, 6 for 6, with 18 rows byte-identical;
- the 801/339 split;
- custody record v3 with two prior attempts;
- attempt 1's cases stay candidates;
- the custodian runs `lint` and `probe`.

Each plan-review finding was dispositioned as follows.

| Finding | Disposition |
|---|---|
| 1. Exposure contradiction | Accepted. Authors are isolated from the repository and stay out of `outcome_exposure`. A run that is not isolated is outcome-exposed, and its drafts are withdrawn. `repository_public` covers every other repository reader. |
| 2. Pin ordering | Accepted. P1, which pins the ledger and the body-screen census, comes before attestation. P2, which pins the disposition, council cases and supplement council, comes after `compose`. The steps before R0 run on named build commits. |
| 3. Missing producers | Accepted. `screen-inputs`, `council-cases` and `label-map` are in-tree subcommands. |
| 4. Verdicts "verbatim" | Accepted. "Compose" lists what is preserved byte-for-byte and what is re-derived. The base council stays bound in custody `council` unchanged. The supplement council has its own section. `COUNCIL_COUNTS` is unchanged. |
| 5. Probe seam | Accepted. "Probe" names the entry points, the bypassed gates and a code-identity test. Using real unsealed data is open question 6 for ratification. |
| 6. W5 pins | Accepted. The scope above forbids editing them. The module family is renamed `retrieval_evaluation_w2_replacement*`. |
| 7. Approver change | Accepted as a decision. ADR 0242 decision 6 amends ADR 0240 decision 3 as well as ADR 0241, and the retained maintainer approval is open question 3. |
| 8. Lint information flow | Accepted. The per-binding cleanliness flags are computed once, before authoring, and given to both sides. They name no candidate. `lint` requires clean bindings, so no incompatible pair with a retained candidate can arise. |
| 9. Native wording | Accepted. The rule is "body-materializable" (`_can_materialize_raw_body`), not a suffix list. |
| 10. Post-outcome design | Accepted. It is stated in ADR 0242 Consequences. |

The work review's five findings were all accepted at closeout:

1. `basis` values for the maintainer and referral routes, the pairs index,
   and seal counts taken from the base disposition ("Compose").
2. ADR 0239 rule 2's settle rule, restated in full.
3. The graph-04 requirement for slots 1 and 10 (G0 and the brief).
4. The argument for keeping attempt 1's cases rests only on the frozen
   product.
5. The reason `tunes_retrieval: false` holds for the maintainer referee.

The task suggested a probe that uses generated data. "Probe" explains why
real, unsealed custodian data is used instead. Nothing sealed is ever read.

**W2-SUPP-DESIGN2.** The planner's proposal was **amended**.

- **Kept:**
  - its evidence on the census, the graph routes and cal-11;
  - the allocation-document approach;
  - the code and pin specification;
  - the W4 and W5 analysis.
- **Replaced: the decision.** The planner chose option (c): keep XS in slot 4
  and re-plan slot 4 to `body_literal`. That choice is replaced by option
  (a), realized as a swap of families between slots 1 and 4 (ADR 0243).
  Under option (c), slot 1 stays ES on `feeds` and/or `mailbox` metadata,
  which fails the same template standard that failed slot 4. Option (c)
  also cuts six targets from 3 to 2.

Each plan-review finding was dispositioned as follows.

| Finding | Disposition |
|---|---|
| 1. Favorable direction (GRAPH-05) | Accepted. Option (a) keeps all three GRAPH-05 memberships, one of them a fresh slot-4 case. ADR 0243 records the option-(c) direction as a disclosure. The scorecard reprints `reranked_by_target`. |
| 2. List every change | Accepted. ADR 0243 lists all seven changed targets and analyzes misses against trials. |
| 3. Uneven template test | Accepted. G0 item 1 now applies one three-part test to every replacement slot. Slots 1 and 4 pass all three parts. Slot 10's family gold-kind gap is recorded as a pre-existing exception (open question 11). |
| 4. `graph_topology` alternative | Accepted. It is rejected in ADR 0243 because its route has no floor. |
| 5. E7 overstated | Accepted. The per-task evidence from the w3 calibration attempts is cited as secondary evidence (ADR 0243 E7). |
| 6. Incomplete consumers | Accepted. See "Allocation v2". |
| 7. Authority for the denominators | Accepted. Open question 10 asks for ratification of the change to slot 1 and the seven denominators, and G0 item 6 records it. |

The work review's five findings were all accepted at closeout:

1. Slot 10's template references for brief rules 2 and 5 are defined
   (brief, slot 10) and included in open question 11.
2. ADR 0241's status note lists all seven changed denominators and limits
   "never shrinks" to within an attempt.
3. "Allocation v2" names every pin reader, and says which acceptance tests
   keep v1 under `LEGACY_ALLOCATION_SHA256`.
4. ADR 0243's status and the run order hold W2-SUPP-0 until open question
   10 is answered.
5. Option (c) is described as `feeds` and/or `mailbox`, and the second
   `shape` lint check is renamed `allocation_row`.

## Definitions

- **Retained.** The 18 inventory rows of attempt 2 that are kept
  byte-identical. Nine of them were in attempt 1's ranked cohort.
- **Withdrawn.** The six candidates of slots 1, 4 and 10, which are exactly
  attempt 2's cumulative exclusions.
- **Draft.** An authored replacement before intake. Set A comes from the
  dispatch and set B from the direct run. Each set holds one draft for each
  of slots 1, 4 and 10.
- **Body-materializable.** `_can_materialize_raw_body` holds under the
  setup's projection policy. That is a pre-open policy pass (oversize is
  allowed) and a suffix in `SUPPORTED_TEXT_FORMATS`.
- **Metadata record.** A `feeds` or `mailbox` record that is not
  body-materializable, is `public-dev` and yields non-empty extracted
  metadata.
- **Clean binding.** `feeds` or `mailbox` in which no retained candidate
  supplies a body-materializable record, in either generation's merged
  tree.
- **XS, ES, AB.** The families `cross_source_shell_nix_investigation`,
  `exact_symbol_and_partial_name` and
  `absent_ambiguous_changed_deleted_stale`.

## Allocation v2

[Allocation v2](cloe-v010-w2-matched-allocation-v2.json) has digest
`sha256:1047e6a5c7968909e0ffa668da8bedc0a217acea5d5cb71a6f3fb000958743ff`.
It replaces v1
(`sha256:6e0213b780b232069c763aa06ce6ed24da14af412e3078585f653fabb5e48a93`)
for attempt 3 (ADR 0243).

| Slot | Family | Generation | Route profile | Required floors |
|---|---|---|---|---|
| 1 | XS | 1 | `body_literal` | projection-01 (both backends), `NATIVE-01`, `FTS-01` |
| 4 | ES | 1 | `metadata_navigation` | Unchanged: graph-05 (both backends), projection-07 (both backends), `NATIVE-07`, `FTS-08` |
| 10 | AB | 2 | `metadata_substring` | Unchanged |

Its census is 46 memberships. For attempt 3, this overrides the census of 45
in the rerun spec ("Planned" and the `census` and `verdict` rows) and ADR
0241 decision 2's denominators.

**W2-SUPP-0 (build).** It changes no W5-pinned file. It makes these changes:

- **`retrieval_evaluation_matched_binding.py`:**
  - `APPROVED_ALLOCATION_SHA256` becomes the v2 digest.
  - A new `LEGACY_ALLOCATION_SHA256` holds the v1 digest. It is accepted by
    `matched_document_pins` only for a binding-v2 document (attempt 1). No
    binding v3 has ever been sealed.
  - `_allocation` requires the membership census to equal the sum of
    `planned_distinct_positives` (45 under v1, 46 under v2), not the
    literal 45.
- **Hard-coded 45 becomes the bound allocation's census** in:
  - `retrieval_evaluation_w2_cell_record.PLANNED`;
  - `retrieval_evaluation_w2_cell_feasibility.py:259`;
  - `retrieval_evaluation_w2_cell_probe.py:212`.

  A cells record is read only with its own attempt's allocation. Attempt
  2's record is hashed into `prior_attempts` and never parsed.
- **`retrieval_evaluation_w2_selection.py`:** the copied pin, and its
  equality unit test.
- **Tests and test support:**
  - the allocation path in `retrieval_matched_fixture.py:185` and
    `w2_selection_world.py:29`;
  - `retrieval_evaluation_matched_acceptance.unit.test.py:29`: the
    binding-v3 cases use v2, and the binding-v2 (attempt 1) cases keep v1
    and must pass only through `LEGACY_ALLOCATION_SHA256`. One new case
    requires a binding-v3 document pinned to v1 to refuse;
  - the 45 assertions in the matched-binding, cell-probe, cell-record and
    view-witness unit tests, the cell-probe and view-witness integration
    tests, and `w2_cell_record_fixture.py:81`;
  - generated catalogs, which put an XS `body_literal` task in slot 1 and an
    ES `metadata_navigation` task in slot 4.
- **W2-SUPP-4 additions:**
  - The runbook's attempt-3 section uses the v2 path.
  - Custody record v3 adds `supplement.base_allocation_sha256` (the v1
    digest) and `supplement.reranked_by_target`. For each floor id, that
    field counts the planned memberships whose case attempt 1 ranked.
  - `construction.allocation_sha256` must equal the v2 pin.
  - The scorecard reprints both.

These read the pin through `matched_binding` (`matched_document_pins` or
`_allocation`) and need no other change: the cohort, custody build, custody
cells, view witness, matched acceptance, matched grade, held-out grade and
grade release. The grade paths also read attempt 1's binding v2, which
`LEGACY_ALLOCATION_SHA256` keeps valid. `w2_reselect` reads the allocation
through `selection.read_allocation` and follows the selection pin.

The successor build spec's pin table, at line 37, records attempt 1 and stays
unchanged.

## Preconditions (G0)

The custodian answers each of the following yes or no, records the answer in
the approval record, and stops W2 on any "no":

1. **Slot templates.** Each replacement slot is tested on three counts, all
   against calibration-split cases only:
   - **(a) Route.** A calibration case of the slot's family has the slot's
     requested mode and stratum.
   - **(b) Cells.** A calibration case with the slot's gold kind is in the
     criteria `task_ids` of every required floor.
   - **(c) Family.** That case belongs to the slot's own family.

   | Slot | (a) Route | (b) Cells | (c) Family |
   |---|---|---|---|
   | 1, XS `body_literal` | cal-11 | cal-11, a single-line `.sh` gold, is in projection-01 (both backends), `NATIVE-01` and `FTS-01` | Yes |
   | 4, ES `metadata_navigation` | cal-01/02/03 | cal-01/02/03, Python-definition golds, are in graph-05 (both backends), projection-07 (both backends), `NATIVE-07` and `FTS-08` | Yes |
   | 10, AB `metadata_substring`, generation 2 | cal-23 (absent answer, in graph-04) | cal-16/17, `feeds` metadata golds, are in `NATIVE-05` and graph-04 (both backends) | **No.** cal-16/17 are `independent_document_email_feed_retrieval`, and AB has no positive-gold calibration case. |

   Slots 1 and 4 must pass all three. Slot 10's "no" on (c) predates
   allocation v1. It passes only if the prompter has ratified it under open
   question 11. Slot 10 must also reach `CURRENT_GRAPH_BASELINE-*-04`
   (`observation_substring_search`, `stored_metadata`) with only `feeds`
   and/or `mailbox` selected and its golds on metadata records.
2. **Clean binding.** At least one of `feeds` and `mailbox` is clean.
3. **Kit.** The calibration-family kit holds no retained, withdrawn or
   attempt-1 case text.
4. **Council.** All three ADR 0239 council models are available at the same
   effort.
5. **One-use steps.** No W4 or W5 one-use step was spent on `cc81f406`.
6. **Allocation v2.** The prompter's ratification under open question 10 is
   recorded.

## Authoring brief

**Inputs given to authors:**

- this section;
- allocation v2 rows 1, 4 and 10;
- the criteria cells of their required floors;
- the calibration-family kit, which holds each slot's G0 item 1 cases from
  the calibration split only: cal-11 for slot 1, cal-01/02/03 for slot 4,
  and cal-23 with cal-16/17 for slot 10;
- the clean flag for `feeds` and for `mailbox`.

Nothing else is given. In particular, authors never receive an attempt
number, an outcome, or a reason why these slots need new cases.

**Isolation.**

- Each side works only in its own directory of a new supplement dossier.
  That dossier is separate from the original one, and there is no
  repository checkout.
- The run record must show the working directory and the prompt digest.
- The prompt carries the brief and the kit only.

**Every draft must meet all of the following:**

1. **Shape.** It uses the inventory row shape and schema. Its source records
   follow the `_source_entry` path and size rules. No path component is
   named `generated`.
2. **Template.** It follows the slot family's template, with symbols, files
   and gold regions disjoint from the calibration case (ADR 0239 rule 5).
   The positive-gold count follows the template.
3. **Identity.** No `(binding, path)` of the draft is used by any other
   candidate, historical case or draft. Within one draft, a path may appear
   in both generations only where the template changes or deletes it.
4. **No body in metadata bindings.** No record in `feeds` or `mailbox` is
   body-materializable, in either generation.
5. **No echo.** The question names no gold identifier or literal more often
   than the family's calibration case does.

**Slot 1: XS, `body_literal`, generation 1.** Its required floors are
`CAPTURED_PROJECTION_REFERENCE-*-01`, `NATIVE_TOOLS_BASELINE-01` and
`POSTGRES_NATIVE_FTS-POSTGRESQL-01`. Its template is cal-11.

- **Route.**
  - `requested_mode` is `literal_captured_text`, with stratum `body`,
    surface `captured_text` and generation 1.
  - The pinned arms equal their allocation cells, with no fallback.
  - The graph arms are author proposals.
- **Gold.** Every positive gold is a single-line span in a new `.sh`,
  `.bash`, `.zsh` or `.nix` file in `core` or `companion`, and the file is
  body-materializable.
- **Query.** The literal query occurs on the gold line and names an artifact
  that the draft defines in another file. That is cal-11's cross-source form,
  with symbols disjoint from cal-11's.
- **Scope.** `selected_bindings` includes the gold's binding. The template's
  scope is `core` plus `companion`.
- **No graph rule.** No direct-role, graph-returnability or single-binding
  rule applies. The graph routes land on the unfloored graph-01 cell.

**Slot 10 (`NATIVE_TOOLS_BASELINE-05` and
`CURRENT_GRAPH_BASELINE-*-04`):**

- `selected_bindings` is a non-empty subset of the clean bindings among
  `feeds` and `mailbox`.
- Every record the draft adds to a selected binding is a metadata record.
- Every positive gold lies on a metadata record that the draft adds. Its
  line granularity follows the template.
- **Graph-04.** Each selected binding is in the accepted snapshot vector.
  Every positive gold is a `raw_observations` row of the accepted run that
  passes `_validate_metadata`, so it is returnable on `graph_observations`
  (rerun spec, "Returnable locations"). `lint` cannot check this, so the
  probe does: a failure is `gold_reachability:graph_observations`.
- The gold exists in the generation-2 tree after the overlay.
- **Template references.** cal-23, slot 10's only same-family case on its
  route, has no gold, so it governs the route and scope only. Brief rule 2
  (positive-gold count and line granularity) follows cal-16/17. Brief rule 5
  (`echo`) uses the lower of cal-23's and cal-16/17's counts. Open question
  11 asks for ratification.

**Slot 4: ES, `metadata_navigation`, generation 1.** Its required floors are
`CURRENT_GRAPH_BASELINE-*-05`, `NATIVE_TOOLS_BASELINE-07`,
`CAPTURED_PROJECTION_REFERENCE-*-07` and
`POSTGRES_NATIVE_FTS-POSTGRESQL-08`. Its template is cal-01/02/03.

- Every positive gold lies in a body-materializable file in `core` or
  `companion`.
- Its span overlaps a direct-role node: a Python definition, or a Markdown
  document or heading. Its line granularity follows the template.
- The scope includes the gold's binding, so the native route lands in
  `captured_text`.
- With exactly one selected binding, the gold node must pass single-binding
  source admission.
- Shell, nix and other files without direct-role evidence may appear as
  context or distractors. They are never a positive gold.

## Lint

`lint` is static. The custodian runs it over a draft set, the retained rows,
the history, the withdrawn rows and the other set. It refuses with
`w2_replacement:lint`, and its output lists failing check names per draft.

| Check | Rule |
|---|---|
| `shape` | Brief rule 1 |
| `identity` | Exact and normalized content digest, `(binding, path)` and gold locator, compared against retained, historical, withdrawn and other drafts |
| `metadata_binding` | Brief rule 4, using the views module's own `_can_materialize_raw_body` (imported, not copied) |
| `clean_scope` | Slot 10: every selected binding is clean and every added record there is a metadata record |
| `shell_nix_gold` | Slot 1: each gold is a single-line span in a body-materializable file in `core` or `companion`, with a shell or nix suffix taken from the imported `SUPPORTED_TEXT_FORMATS`. The literal query occurs on the gold line, and the gold's binding is selected. |
| `direct_role_gold` | Slot 4: the gold's file suffix and binding can carry a direct-role node. Returnability itself is the probe's check. |
| `allocation_row` | The draft's `route_profile`, family and generation equal its allocation v2 row, and `check_arms` passes against that row |
| `echo` | Brief rule 5, against the family's calibration case (slot 10: the brief's template references) |

## Probe

`probe` checks a draft set live, before handoff.

**Cohort.** It uses attempt 2's final selection for the nine other slots,
compared by commitment. The A set (or, separately, the B set) fills slots 1,
4 and 10.

**Allocation.** The probe reads allocation v2 and requires `planned` = 46.
Slot 1's four -01 routes must be `pinned_match`, and its graph routes must
be `unplanned_clear`.

**What it runs.** It runs the custody chain's own functions, in this order:

1. the projection merge (`_documents`, as `project` reaches it);
2. the catalog;
3. `setup`;
4. the witness;
5. the step 4b core: the nonce route probe, `cell_key`, attribution and
   `reach_route`.

A unit test requires that the probe's call graph into these functions is
the same as the custody CLI's. Only the following are bypassed:

- the gates on the pending-ledger, disposition and attestation digests;
- approval records;
- selection, which is replaced by the fixed cohort above.

**Where it runs and what it leaves.**

- It uses scratch roots under the custodian's private probe root and four
  `w2probe_*` databases.
- It refuses the custody root, and it writes no approval or custody record.
- It tears everything down. The `w2probe_%` census must print nothing.

**What it reports.**

- **To the custodian:** the census, and for each draft one of `feasible`,
  `pinned_mismatch`, `gold_reachability:<query_path>`, `not_completed` or
  `unplanned_floor_hit`.
- **To authors:** each draft's verdict and class only. Nothing is reported
  about any other candidate.

**Rounds and pass condition.**

- Each set gets at most three `lint` and `probe` rounds, and every printed
  line is retained.
- A slot passes when both its A and B drafts pass both checks.

**Why real data.** Attempt 2's slot 1 and slot 10 failure depends on files
that other candidates contribute to the merged tree. Under allocation v2,
that failure mode applies to slot 10. Generated filler cannot reproduce
that. No product text is printed, no ranking query runs, and nothing sealed
exists.

## Inventory, ledger and census

These subcommands run at a named build commit:

- **`ledger`** takes the base inventory, the withdrawn commitments and the
  passing drafts. It requires the 18 retained rows to be byte-identical,
  with no other change. It writes the new inventory and the pending ledger
  `cloe-w2-local-pending-overlap-ledger-v1`, in the base ledger order with
  the new rows in slot order, A before B.
- **`census`** classifies every pair with the attestation's own `classify`.
  It prints only the basis counts, the body-screen count among them.
- **`screen-inputs`** writes `cloe-w2-body-screen-inputs-v1` bound to the
  new ledger.

P1 then pins `APPROVED_PENDING_LEDGER_SHA256` and `BODY_SCREEN_PAIRS` in both
the attestation and custody modules, and in their test-support copies.

## Supplement council

- **`council-cases`** writes the council case file for all 60 cases (24
  candidates and 36 historical), with fresh opaque labels.
- **`label-map`** writes `cloe-w2-council-label-map-v1`, bound to the new
  ledger and the new case-file digest.
- **Judging.**
  - The three ADR 0239 members, at high effort, judge the 339 new pairs from
    the same instructions text. Its digest is recorded.
  - A pair settles only when all three members judge it distinct on both
    questions with confidence of at least 0.95 (ADR 0239 rule 2). Its
    `basis` is `round1_unanimous_ge_0.95`.
  - Otherwise the pair goes to a second, deliberative round.
- **Second-round review.**
  - **A pair that involves a retained candidate** goes to the maintainer.
    The packet holds the two cases, the votes and the reasons, and no marker
    of cohort membership or outcome. Its `basis` is `round2+maintainer`.
  - **Every other pair** goes to the prompter, who may consult the product
    source. Its `basis` is `round2+prompter`.
  - **Referral.** A residual uncertainty of 5 % or more is referred to the
    maintainer. Its `basis` is `referred+maintainer`.

The supplement council writes its own pairs file. Its digest becomes
`SUPPLEMENT_COUNCIL_PAIRS_SHA256`.

## Compose

`compose` writes one `cloe-w2-council-overlap-disposition-v1` over the new
ledger.

**Preserved byte-for-byte.** For the 801 carried pairs, keyed by
`(kind, left commitment, right commitment)`:

- `kind`, the commitments, `final` and `basis`, taken from the base
  disposition;
- the pair's attempt-2 attestation `exact`, `near_source` and `basis`, which
  must equal the new attestation's.

Any difference refuses `w2_replacement:carried`.

**Re-derived.**

- `pair_id` under the new ledger;
- labels, translated from the base label space to the new one;
- `cases_sha256`, which is the new case file;
- `pairs`, which must equal 1,140;
- `overlap_pairs`, the carried overlaps plus the new ones;
- `pairs_sha256`, the digest of a `cloe-w2-council-pairs-index-v1` document
  that `compose` writes. The document names the base pairs-file digest and
  then the supplement pairs-file digest, in that order.

**Basis values.** A carried row keeps its base `basis`. A judged row has one
of `round1_unanimous_ge_0.95`, `round2+prompter`, `round2+maintainer` or
`referred+maintainer`. W2-SUPP-3 extends the intake's `COUNCIL_BASES` to
these four values. A maintainer or referral decision may not be recorded
under a prompter value.

**Members.** The council field names the same three members as the base.
Different members refuse `w2_replacement:members`.

**Counts.** These are reported as `carried` and `judged`, each with
`round1_settled`, `round2_settled`, `referred` and `overlap_pairs`. They are
counted by `basis`: `round2_settled` covers both `round2+` values, and
`referred` counts `referred+maintainer`. `carried` plus `judged` must equal
the 1,140-pair census.

P2 then pins:

- `APPROVED_DISPOSITION_SHA256` and `APPROVED_COUNCIL_CASES_SHA256` in the
  intake and custody modules, set to the composed disposition and the new
  case file;
- `APPROVED_COUNCIL_PAIRS_SHA256` in the custody module, which the cohort
  module reads, set to the pairs-index digest;
- new `SUPPLEMENT_COUNCIL_PAIRS_SHA256` and `SUPPLEMENT_COUNCIL_COUNTS`;
- `PRIOR_SELECTION_SHA256`, attempt 1's selection document;
- the test-support copies of all of these.

The base council's values move, unchanged, to `BASE_*` names that the custody
`council` section checks. These are the disposition, pairs-file and
case-file digests. `COUNCIL_COUNTS` stays 1096/44/0/2.

**Seal (W2-SUPP-4).**

- The base disposition becomes a seal input, and its bytes must hash to
  `BASE_DISPOSITION_SHA256`.
- Custody `council` counts come from the base disposition, so they still
  equal `COUNCIL_COUNTS`.
- `supplement` counts come from the composed disposition's carried and
  judged rows.
- `council_counts` counts `referred` by `basis`, instead of fixing it at 0.

## Custody record v3

`cloe-w2-matched-custody-record-v3` is custody record v2 with the following
changes.

| Section | Change |
|---|---|
| `construction`, `screen` | Same fields. They bind the new inventory, ledger, composed disposition, label map and attestation, and the P1 census. |
| `council` | The base council, unchanged: its members, journals, thresholds and counts, checked against `BASE_*` |
| `supplement` (new) | `base_pending_ledger_sha256`, `base_disposition_sha256`, `withdrawn` (6 commitments), `added` (6), `carried` and `judged` counts, the supplement members' `journal_sha256`, `council_pairs_sha256`, `council_cases_sha256`, `instructions_sha256`, `prompter_review_sha256`, `maintainer_review_sha256` (or null), `probe_rounds` (A and B), `probe_lines_sha256`, `brief_sha256`, `reranked_from_attempt_1`, `base_allocation_sha256` (allocation v1), `reranked_by_target` (per floor id) |
| `case_exposure` | Adds the roles `supplement-author`, `supplement-author-review`, `supplement-direct-author` and `supplement-direct-author-review`, each required, with the two sides disjoint. Adds `maintainer` (kind `referee`), required exactly when `maintainer_review_sha256` is not null. |
| `prior_attempts` | Two rows, in order. **`rc010-w2-heldout-1`:** `binding_sha256`, `scorecard_sha256` and `terminal_not_accepted_superseded`, as in v2. **`rc010-w2-heldout-2`:** `result_sha256`, `cells_record_sha256`, `exclusions_sha256`, `iterations: 2`, `binding_sha256: null`, `scorecard_sha256: null` and `terminal_stopped_pre_seal`. The sealer hashes these files but never parses them. |
| `outcome_exposure` | Adds the roles `supplement-design-planner`, `-plan-reviewer`, `-producer`, `-work-reviewer` and `-closeout`, and `repository_public: true`. No identifier of a `case_exposure` author role may appear in it. |

The authenticator also checks these conditions:

- the carried and judged arithmetic;
- `withdrawn` and `added` are disjoint, and `added` lies inside the
  inventory;
- `reranked_from_attempt_1` lies between 0 and 12. The sealer computes it
  from the selection and the pinned attempt-1 selection document.

Binding v3 is unchanged in shape. New seals write custody record v3 and
refuse v2 (`w2_seal:custody_version`). The scorecard reprints
`supplement`'s counts and `reranked_from_attempt_1`.

## Build phases

Every phase meets the following:

- it changes only `tools/*.py` modules that are not W5-pinned, unit tests,
  test support and the runbook (W2-SUPP-0 also changes the integration
  tests named under "Allocation v2");
- it uses generated fixtures only;
- it has scoped unit selectors, plus scoped integration selectors for
  W2-SUPP-0;
- its common acceptance and retention are as in the rerun spec.

| Phase | Content |
|---|---|
| W2-SUPP-0 | Allocation v2 pins, census taken from the allocation, and the test and fixture updates ("Allocation v2") |
| W2-SUPP-1 | `ledger`, `census`, `screen-inputs`, `council-cases`, `label-map` and `lint` |
| W2-SUPP-2 | `probe`, with the call-identity test and teardown census |
| W2-SUPP-3 | `compose`, the pairs index, the four-value `COUNCIL_BASES`, and intake of the composed disposition |
| W2-SUPP-4 | Custody record v3, the base disposition as seal input, `referred` counted by `basis`, seal inputs for both prior attempts, scorecard reprint and the runbook's attempt-3 section |
| W2-SUPP-P1 | Ledger and `BODY_SCREEN_PAIRS` pins, from the approved `ledger` and `census` output |
| W2-SUPP-P2 | Composed-disposition, council-case, supplement-council and prior-selection pins |

## Run order (attempt 3)

The custodian (the prompter) runs every step from a clean checkout of the
commit the step names. The prompter approves each step by digest under
delegation (ADR 0242 decision 6). Every refusal keeps its evidence.

| Step | Action | Commit |
|---|---|---|
| G0 | Preconditions. No W2-SUPP build phase, W2-SUPP-0 included, starts before item 6 is "yes". | the W2-SUPP-DESIGN2 commit |
| S1 | W2-SUPP-0 to 4 are reviewed and committed. The binding and selection allocation pins equal the v2 digest. | build |
| S2 | Authoring, then `lint` and `probe` rounds (at most 3 per set) | W2-SUPP-4 |
| S3 | `ledger`, `census` and `screen-inputs`, then P1 | W2-SUPP-4, then P1 |
| S4 | Gate F (ADR 0240 decision 8): intake and attestation on the real inputs, with the carried-status precheck of `compose`. Aggregates only. | P1 |
| S5 | `council-cases`, `label-map`, the council, second-round review, then `compose`, then P2 | P1, then P2 |
| S6 | `intake` on the composed disposition. Aggregates and eligibility. | P2 |
| R0 | Name the frozen candidate once for W2, W4 and W5, then re-pin (see "Re-pins") | frozen |
| R0b | Generated rehearsal, including custody record v3 and two prior attempts | frozen |
| R1 | `intake`. Its aggregates, `pair_ledger_sha256` and `source_attestation_sha256` must equal S6's. | frozen |
| R2.k to R4b.k | As in attempt 2. k = 1 consumes the canonical empty exclusions, and there is no RD step. | frozen |
| R5 | `seal --attempt-id rc010-w2-heldout-3`. The custodian attests `outcome_exposure` first. | frozen |
| R6 to R9 | As in attempt 2. A separate docs phase records the result. | frozen |

Case exposure closes at R5, as before.

## Stop rules

Each of the following stops W2 for a maintainer decision.

- **Before authoring:** any G0 answer is "no".
- **During authoring:**
  - after three rounds, a slot lacks a passing A or B draft;
  - an author run is not isolated and no replacement run is approved.
- **Carried records:** a retained row, attestation status or carried verdict
  differs.
- **Council:**
  - the members differ from ADR 0239's;
  - fewer than 12 candidates are eligible, or a slot has none.
- **Reproduction:** R1 does not reproduce S6.
- **Cells:** R2 refuses, or R4b.4 is `infeasible`.
- **W4 and W5:** a W4 or W5 one-use step was spent on `cc81f406`.

After an infeasible or unfilled attempt 3, none of the following may happen
under delegation:

- an attempt 4;
- more authoring;
- any change to a criterion, floor, cell, allocation or the iteration cap.

## Re-pins

- **W2.** `matched_closure` is taken at the frozen candidate. Attempt 1's
  binding stays pinned to `b267ceb2`, and attempt 2's files are hashed for
  `prior_attempts`.
- **W4.** Setup rebind at `cc81f406` is stale. Recompute it, and every W4
  admission, freeze, capsule and plan, at the frozen candidate.
- **W5.** Re-render the review pins at the frozen candidate.
  - Run the census and source-map checks without `--write`. Regenerate only
    on failure, and record why.
  - Confirm with `git diff` that no `src/main`, `pyproject.toml` or
    W5-pinned path changed since `b267ceb2`.
- **Hosted.** CI176 is not re-bound.
- **Allocation v2 (ADR 0243).**
  - W2-SUPP-0 joins the build phases that move the frozen candidate. It adds
    no re-pin beyond those above.
  - No W4 tool, W5 tool or W5-pinned file reads the allocation.
    `TASK_FAMILIES` in `retrieval_evaluation_schema.py`, which is W5-pinned,
    is unchanged.
  - The W5 `git diff` check above also covers W2-SUPP-0.
  - This phase and W2-SUPP-0 spend no one-use step.

## Discrepancies recorded

- **Outcome exposure scope.** ADR 0241 and the rerun spec record outcome
  exposure for the design roles only. Yet ADR 0241's committed Context
  exposes every later repository reader to row-level outcomes. That
  includes the W2-RERUN implementation and review dispatches. Custody
  record v3 records this with `repository_public: true`.
- **Pool size.** The phase prompt says the pool is fixed at 24 by the
  attestation tool. `retrieval_evaluation_matched_custody.py` fixes it too
  (`CANDIDATES`, `HISTORICAL`). Replace in place changes neither.
- **Approvers.** ADR 0240 decision 3, ADR 0241 decision 5 and the rerun
  spec make the maintainer the approver of each custody step. For attempt 3,
  ADR 0242 decision 6 moves approval to the prompter under delegation.
- **G0 citations (W2-SUPP-DESIGN1).** G0 item 1 cited cases from other
  families as "family calibration":
  - for slot 4, it cited cal-01, 02, 03 and 13, which are ES and
    `relevant_tests_for_behavior`;
  - for slots 1 and 10, it cited cal-16 and cal-17, which are
    `independent_document_email_feed_retrieval`.

  ADR 0242 fact 3 left the templates to the custodian, but the public
  catalog already answers that question. G0 item 1 now separates family
  cases from cell cases.
- **Census 45.** The rerun spec and four modules fix the planned census at
  45. Allocation v2 has 46, and W2-SUPP-0 derives the census from the
  allocation.

## This spec would be wrong if

- **Something leaks to authors.**
  - The kit, brief, clean flags or check names let an author infer case
    text, an outcome, or which retained case sits in which slot.
  - A draft passes `echo` while still being easier than its calibration
    case.
- **The checks miss real failures.**
  - The probe and the custody chain diverge in any function listed under
    "Probe".
  - The `w2probe_*` teardown leaves a database or root behind.
  - A mixed A/B cohort fails at R4b where both sets passed the probe.
  - `lint`'s `metadata_binding` disagrees with the setup's view.
- **The native rule is incomplete.** Something other than body
  materializability, privacy or empty metadata changes a scoped entry's
  surface.
- **Slot 4's constraint is too narrow.** A direct-role node exists that is
  neither a Python definition nor a Markdown document or heading, or
  single-binding admission rejects a gold that the brief allows.
- **The family swap is wrong (ADR 0243).**
  - A census-valid arrangement keeps slot 1's plan with an on-template
    slot 4.
  - A slot-1 shell or nix gold that passes `shell_nix_gold` misses a
    pinned -01 cell, or slot 1's graph route lands on a floor cell.
  - An ES slot-4 gold that passes the probe fails graph-05 at R4b.
- **The template standard is uneven.** A slot other than slot 10 passes G0
  item 1 without a "yes" on all three of (a), (b) and (c).
- **The denominators are misread.** The scorecard omits
  `base_allocation_sha256` or `reranked_by_target`, or a reader compares
  attempt 3's floor counts with attempt 1's.
- **Compose changes something it should not.** It changes a carried `final`
  or `basis`, or the re-derived `pair_id` set differs from the new ledger's.
- **The council record misstates a route.**
  - A maintainer or referral decision is recorded under
    `round2+prompter`.
  - Custody `council` differs from the base council's pinned values.
- **Graph-04 is not reached.** A slot 10 draft passes `lint` and the
  probe's native check but fails graph-04 at R4b.
- **A W5 pin was touched.** A W2-SUPP phase must edit a W5-pinned file,
  `src/main` or `pyproject.toml`.
- **Re-ranking is misread.** A reader treats re-ranked attempt-1 cases as
  fresh evidence. `reranked_from_attempt_1` exists to prevent this.

## Open questions for the prompter

1. **Author isolation.** Can the A-side dispatch run with no repository
   checkout? If not, choose one:
   - two direct runs;
   - accept authors in `outcome_exposure`, which removes ADR 0242's isolation
     claim and its first "would be wrong if" item.
2. **Maintainer as referee.** Does the maintainer accept reviewing every
   second-round pair that involves a retained candidate, and the resulting
   `case_exposure` entry? The entry records `tunes_retrieval: false`. That
   holds only if the maintainer directs no product change before R9, and the
   maintainer's case view closes at R5.
3. **Retained maintainer approval.** Should the maintainer keep one approval
   in attempt 3? The recommendation is the R7 grant, because the rank is
   one use.
4. **Council model substitution.** If a council model is unavailable, is a
   substitution allowed, and who records it? Today this is a stop.
5. **Exposure ratification.** Ratify `repository_public` and the
   outcome-exposure discrepancy.
6. **Real data in the probe.** Ratify the probe's use of real unsealed
   custodian data. It is a nonce-only pre-run of step 4b on 9 of the 12
   eventual slots.
7. **Probe limits.** Is three rounds per set right? May authors see class
   names, or only pass/fail? The recommendation is class names.
8. **After a failed attempt 3.** If attempt 3 is infeasible or unfilled,
   how is the v0.1.0 W2 gate disposed of: deferral, or a criteria and
   allocation redesign in a new phase?
9. **The overlap-ineligible candidate.** Keep the retained candidate that is
   overlap-ineligible? The recommendation is yes.
10. **Authority for allocation v2.** The maintainer's "Change slot 4's
    plan" names slot 4 only. Under the census, option (a) also changes slot
    1's family and plan, and seven `planned_distinct_positives`:
    - `NATIVE-05` and graph-04 go from 2 to 1;
    - the -01 targets go up by one.

    Does the decision cover this? The recommendation is to confirm with the
    maintainer in one question before G0. If the answer is no, W2 stops at
    G0. The fallback is option (c) (ADR 0243 "Rejected alternatives"), which
    would need its own design phase.
11. **Slot 10 template exception.** AB has no positive-gold calibration
    case, so slot 10 fails G0 item 1 (c). This has been so since allocation
    v1. Should G0 accept slot 10 on (a) and (b) alone? The recommendation is
    yes, and also to add to slot 10's brief that its gold record must be
    added or changed by the generation-2 overlay, which is AB's own
    property. That addition is a brief change, and it needs the same
    ratification. Ratify also the brief's template references for slot 10:
    cal-23 for route and scope, cal-16/17 for brief rule 2, and the lower of
    the two for `echo`.
