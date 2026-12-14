# W2 supplement: replacement candidates and attempt 3

Status: accepted under
[ADR 0242](../adr/2026/12/0242-w2-supplement-authoring-and-attempt-3.md) and
amended by
[ADR 0243](../adr/2026/12/0243-w2-allocation-v2-slot-1-4-family-swap.md).
ADR 0243 brings in allocation v2, in which slots 1 and 4 swap families.
W2-SUPP-DESIGN3 adds the build-phase rulings that W2-SUPP-1 needs (see
"Build-phase rulings (W2-SUPP-DESIGN3)"), and status notes in both ADRs.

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
| 8. Lint information flow | Accepted. The per-binding cleanliness flags are computed once, before authoring, and given to both sides. They name no candidate. `lint` requires clean bindings, so no incompatible pair with a retained candidate can arise. Superseded by W2-SUPP-DESIGN3 R4: every binding was always clean. |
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

**W2-SUPP-DESIGN3.** The planner's proposal (rulings R1 to R11) was
**amended**.

- **Kept:**
  - its evidence on feeds and mailbox, the council intake, the history,
    echo, ledger order and approvals;
  - R3, R5, R8, R10 and R11 as proposed;
  - the shape of R1, R2, R4, R6, R7 and R9.
- **Changed:**
  - **R4.** The feeds-only rule is generalized: every record a draft adds
    lies in one of its selected bindings (`binding_scope`).
  - **R6.** `cross_source` keeps "defines" and checks it with static
    definition patterns, instead of relaxing the brief to "occurs in".
  - **R7.** `ledger` now consumes probe receipts. Commit and tree are
    recorded in the pin commits and the run record.
  - **R1.** It now states how the historical index is derived, and why a
    wrong index cannot change eligibility.
  - **New.** The supplement council pairs file is defined.

Each plan-review finding was dispositioned as follows.

| Finding | Disposition |
|---|---|
| 1. G0 timing | Accepted. G0 item 2 is answered from the cited source at G0. The unit test `feeds_metadata_route` is an S1 check. G0 runs at the W2-SUPP-DESIGN3 commit, because this phase changes G0. |
| 2. Ambiguous catalog | Accepted. The catalog is `src/test/fixtures/retrieval_evaluation/mixed-v1/tasks/catalog-v1.json`, named by path, with both of its digests (G0 item 7). |
| 3. `judged_pairs` a and b | Accepted. They are labels, as in disposition rows, in ledger orientation. `council-cases` takes the base pending ledger bytes, authenticated by `BASE_PENDING_LEDGER_SHA256`. |
| 4. Probe pass not bound to the ledger | Accepted. `probe` writes a receipt for each round, `ledger` requires the final A and B receipts, and custody record v3 binds them. |
| 5. Source of the historical index | Accepted. The custodian derives the index from the base label map and the base case file, by question text, which is unique in the catalog. The mechanical checks are stated, and so is their limit: 22 of the 36 tasks share their gold set with another task. A wrong index cannot change any eligibility or count. |
| 6. `cross_source` weakens the template | Accepted in the other direction. "Defines" is kept, and lint checks it with per-suffix definition patterns that include cal-11's own form. |
| 7. Overlay of a draft alone | Accepted. `shape` applies the casefold and parent predicates to each draft alone. `overlay` pairs a draft only with rows of other slots, and counts only collisions that involve the draft. |
| 8. Gating of R9 | Accepted. The repository records no answer to open question 10. W2-SUPP-1 waits for it at closeout, not at build (R9). Status (W2-SUPP-0B): answered yes; the maintainer ratified allocation v2 on 2026-12-13, and the prompter recorded the answer outside the repository (G0 item 6). |
| 9. P1 pin text | Accepted. The P1 row, the P1 paragraph and the test-support copies all list `APPROVED_SCREEN_INPUTS_SHA256`. |
| 10. Supplement pairs file, and `unplanned_clear` | Accepted. `cloe-w2-supplement-council-pairs-v1` is defined under "Supplement council", for W2-SUPP-3 to read. For slot 10, `unplanned_clear` on the projection and FTS routes is stated as a probe requirement. |

The work review's six findings were all accepted at closeout:

1. **R9 against ADR 0243's hold.** ADR 0243's status note now narrows its
   hold explicitly, under the same delegated authority. W2-SUPP-1 to 4 may
   be built and reviewed before open question 10 is answered. Each of them
   closes out only on top of W2-SUPP-0, and W2-SUPP-0 itself waits for the
   answer (R9, the G0 row).
2. **Probe receipt.** The receipt now has a file name, a rule for which
   receipt is final, a check on `allocation_sha256` and on `cohort`, and a
   recipe for `probe_tool_sha256` that W2-SUPP-1 can build before the probe
   exists ("Probe", Receipt).
3. **Base attestation.** `compose` reads attempt 2's attestation and does
   not rebuild it. It authenticates the attestation by a new
   `BASE_SOURCE_ATTESTATION_SHA256`, pinned at P1 from attempt 2's intake
   approval record. The base screen inputs are not needed ("Compose").
4. **Echo against brief rule 5.** Brief rule 5 governs: `echo` passes when
   p = 0 and q ≤ 1. Every threshold-setting template has q = 1 and p = 0.
   The slot 4 brief now says that cal-02's and cal-03's question forms are
   not allowed.
5. **Historical questions.** G0 item 7 now asks the custodian to confirm
   that each historical question in the base case file equals its catalog
   `question` exactly. "This spec would be wrong if" lists the case where
   it does not.
6. **Pre-open wording.** G0 item 2 now cites the real order of the refusal
   tests. The slot 1 and slot 4 gold rules name the directory and suffix
   predicates that also refuse `core` and `companion` files.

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
- **Metadata record.** A `feeds` record that yields non-empty extracted
  metadata. Under the mixed-v1 policy no `feeds` record is
  body-materializable, and `feeds` is `public-dev` (G0 item 2). A `mailbox`
  record is never a metadata record, because `mailbox` has
  `private-memory` binding privacy.
- **Clean binding** (removed in W2-SUPP-DESIGN3). No `feeds` or `mailbox`
  record is ever body-materializable, whichever candidate adds it (G0 item
  2). So every such binding was always clean, and the flag carried no
  information.
- **Historical index.** The custodian's `cloe-w2-council-historical-index-v1`
  map from each of the 36 historical commitments to its catalog task
  ("Supplement council").
- **Case view.** What the supplement council sees of one case. It is the
  same for candidates and historical cases ("Supplement council").
- **Echo.** How much of a case's query and gold location its question
  quotes ("Lint", `echo`).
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
  - `retrieval_evaluation_w2_cell_record.PLANNED` (removed at W2-SUPP-0B:
    the census now comes from `allocation_census(allocation_raw)`, below);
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
- **Verified at W2-SUPP-0B:**
  - **Pins are one to one.** `matched_document_pins` accepts the v2 pin only
    for a binding-v3 document and `LEGACY_ALLOCATION_SHA256` only for a
    binding-v2 document. So a binding v2 pinning allocation v2 refuses too.
    The only binding v2 is attempt 1's, over v1, so nothing needs the wider
    reading.
  - **The cell record's census binds to the allocation.**
    `retrieval_evaluation_w2_cell_record.read_cell_feasibility` takes the
    allocation bytes and requires their digest to be the v2 pin
    (`ALLOCATION_SHA256`, a unit-tested copy of the binding's).
    Its `planned` must hold exactly that allocation's census, the sum of its
    targets' `planned_distinct_positives`. A feasible record must plan and
    pin that many memberships. Before this, the census was compared with
    `planned`, which the record's own rows already follow, so the check
    was tautological. `bind_record`, `seal_cells.final_record` and
    `seal_cells.prior_chain` pass the bound or sealed allocation bytes.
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
   question 11. **Status (W2-SUPP-12): ratified.** The maintainer ratified
   open question 11 as a whole on 2026-12-13. Slot 10 must also reach `CURRENT_GRAPH_BASELINE-*-04`
   (`observation_substring_search`, `stored_metadata`) with only `feeds`
   selected, as cal-16/17 do, and its golds on metadata records.
2. **Feeds route.** The custodian confirms these facts from source at the
   G0 commit:
   - `evaluate_artifact_pre_open` refuses every `feeds` and every `mailbox`
     artifact, as its first two tests
     (`src/main/python/common_lore_index/retrieval/projection_policy.py:316-330`).
     Each test refuses on the email or feed suffix
     (`EMAIL_EXTENSIONS`, `FEED_EXTENSIONS`) or on
     `_is_email_role_or_path` or `_is_feed_role_or_path`
     (`projection_policy.py:237-260`). Those predicates match the binding
     alias. So the refusal comes before the binding, privacy and
     `SUPPORTED_TEXT_FORMATS` tests, and no record in either binding is
     body-materializable.
   - The same two tests also refuse a `core` or `companion` file in these
     cases:
     - its suffix is `.eml`, `.mbox`, `.msg`, `.rss`, `.atom` or `.opml`;
     - a parent directory component is `mailbox`, `email`, `emails`,
       `feed`, `feeds`, `rss` or `atom`, compared case-insensitively.

     Such a file is not body-materializable either.
   - `build_mixed_v1_projection_policy` resolves `feeds` to `public-dev`,
     and `mailbox` binding privacy to `private-memory`
     (`tools/retrieval_evaluation_mixed_policy.py:62-85`).
   - The native view gives `stored_metadata` only to a `feeds` or `mailbox`
     entry that is `public-dev` on both privacy fields
     (`tools/retrieval_evaluation_views.py:239-242`).

   W2-SUPP-1's unit test `feeds_metadata_route` asserts the same facts, and
   S1 requires it to pass.
3. **Kit.** The calibration-family kit holds no retained, withdrawn or
   attempt-1 case text.
4. **Council.** All three ADR 0239 council models are available at the same
   effort.
5. **One-use steps.** No W4 or W5 one-use step was spent on `cc81f406`.
6. **Allocation v2.** The prompter's ratification under open question 10 is
   recorded.

   **Status (W2-SUPP-0B): yes.** The maintainer ratified allocation v2 on
   2026-12-13, and the prompter recorded the answer outside the repository.
7. **Historical catalog.** The history's `catalog_sha256` is one of the two
   digests of `src/test/fixtures/retrieval_evaluation/mixed-v1/tasks/catalog-v1.json`:
   - the canonical ASCII digest,
     `sha256:8da52c1a477a78ba5f467892690e2f59045326d18ba371d693dda157736a80a1`,
     which is criteria v2's `catalog_sha256`;
   - or the raw-bytes digest,
     `sha256:10a34e261ee625dbfffb31e30d450bca270878291890f165e6031a86b3bf6d38`.

   The custodian also holds the historical index. The custodian reads only
   the `catalog_sha256` field of the history.

   The custodian also confirms that each of the 36 historical questions in
   the base case file equals its catalog task's `question` string exactly,
   byte for byte. Only then can the index be derived by question text
   ("Supplement council", Deriving the index). If the custodian cannot
   confirm this, item 7 is "no".

## Authoring brief

**Inputs given to authors:**

- this section;
- allocation v2 rows 1, 4 and 10;
- the criteria cells of their required floors;
- the calibration-family kit, which holds each slot's G0 item 1 cases from
  the calibration split only: cal-11 for slot 1, cal-01/02/03 for slot 4,
  and cal-23 with cal-16/17 for slot 10.

Authors no longer receive clean flags (W2-SUPP-DESIGN3, R4). Nothing else is
given. In particular, authors never receive an attempt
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
4. **Scope.** Every record the draft adds lies in one of its selected
   bindings. Slots 1 and 4 select only `core` and/or `companion`. Slot 10
   selects exactly `feeds`. So no draft adds a `mailbox` record.
5. **No echo.** The question quotes each of its queries at most once and
   names no gold path or gold file name. In `echo` terms, q ≤ 1 and p = 0
   ("Lint", `echo`). Every template that sets a slot's threshold has
   q = 1 and p = 0. This rule governs where a template's own question form
   differs.
6. **No refused location (slots 1 and 4).** No positive gold of slot 1 or
   slot 4 lies in a file with an email or feed suffix, or under a
   `mailbox`, `email`, `emails`, `feed`, `feeds`, `rss` or `atom`
   directory (G0 item 2). Such a file is never body-materializable. Slot
   10's golds are `feeds` metadata records, and this rule does not apply
   to them.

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
  body-materializable. So no parent directory component of the gold path
  is one of the refused names in brief rule 6.
- **Query.** The four pinned arms share one literal query. It occurs on the
  gold line and names an artifact that the draft defines in another file
  (`cross_source`). That is cal-11's cross-source form, with symbols
  disjoint from cal-11's.
- **Scope.** `selected_bindings` includes the gold's binding and lies within
  `core` and `companion`. The template's scope is `core` plus `companion`.
- **No graph rule.** No direct-role, graph-returnability or single-binding
  rule applies. The graph routes land on the unfloored graph-01 cell.

**Slot 10 (`NATIVE_TOOLS_BASELINE-05` and
`CURRENT_GRAPH_BASELINE-*-04`):**

- `selected_bindings` is exactly `["feeds"]`, as in cal-16/17.
- Every record the draft adds is a `feeds` metadata record.
- **Gold (`feeds_gold`).** There is exactly one positive gold, and it is a
  whole record (null lines), as in cal-16/17. Every gold lies on a `feeds`
  record that the draft adds. The draft's generation-2 record at that path
  is either new or changed from its generation-1 record (open question 11).
- **Graph-04.** Each selected binding is in the accepted snapshot vector.
  Every positive gold is a `raw_observations` row of the accepted run that
  passes `_validate_metadata`, so it is returnable on `graph_observations`
  (rerun spec, "Returnable locations"). `lint` cannot check this, so the
  probe does: a failure is `gold_reachability:graph_observations`.
- The gold exists in the generation-2 tree after the overlay.
- **Template references.** These are the W2-SUPP-DESIGN3 references, and
  open question 11 asks for their ratification. **Status (W2-SUPP-12):
  ratified** with open question 11 on 2026-12-13:
  - **Route:** cal-16, cal-17 and cal-23. All three use
    `current_literal_enumeration` on stratum `metadata`, and all three are
    graph-04 members. cal-23 is slot 10's only same-family case on the
    route.
  - **Scope:** cal-16/17. cal-23's scope is `core` plus `companion`, so it
    cannot be slot 10's scope template.
  - **Brief rule 2** (positive-gold count and line granularity): cal-16/17.
  - **Brief rule 5** (`echo`): the lowest echo of cal-16, cal-17 and
    cal-23, which is 1, with q = 1 and p = 0 in all three.

**Slot 4: ES, `metadata_navigation`, generation 1.** Its required floors are
`CURRENT_GRAPH_BASELINE-*-05`, `NATIVE_TOOLS_BASELINE-07`,
`CAPTURED_PROJECTION_REFERENCE-*-07` and
`POSTGRES_NATIVE_FTS-POSTGRESQL-08`. Its template is cal-01/02/03.

- Every positive gold lies in a body-materializable file in `core` or
  `companion`. Its path avoids the refused suffixes and directories of
  brief rule 6.
- **Question form.** The question follows cal-01's form, which has echo
  q = 1 and p = 0. cal-02's form names its gold file (p = 1), and cal-03's
  form repeats the query inside a longer identifier (q = 2). Both fail
  brief rule 5, so neither may be copied. A partial-name question must not
  contain the query string anywhere else, including inside the full
  symbol name. cal-02 and cal-03 stay templates for route, gold kind and
  line granularity.
- Its span overlaps a direct-role node: a Python definition, or a Markdown
  document or heading. Its line granularity follows the template.
- The scope includes the gold's binding and lies within `core` and
  `companion`, so the native route lands in `captured_text`.
- With exactly one selected binding, the gold node must pass single-binding
  source admission.
- Shell, nix and other files without direct-role evidence may appear as
  context or distractors. They are never a positive gold.

## Lint

`lint` is static. The custodian runs it over these inputs:

- a draft set, in the probe's `cloe-w2-replacement-draft-set-v1` format
  (prompter ruling (d), W2-SUPP-3; see "Draft-set format" under "Probe");
- the retained rows, the history, the withdrawn rows and the other set;
- the allocation, read through `selection.read_allocation` against
  `selection.APPROVED_ALLOCATION_SHA256` at call time (R9);
- the echo catalog, `src/test/fixtures/retrieval_evaluation/mixed-v1/tasks/catalog-v1.json`;
- the base ledger's history and the catalog the history names
  (`--history`, `--catalog`; W2-SUPP-6). `lint` reads the base as `ledger`
  does, so it recomputes every base pair value ("Inventory, ledger and
  census", Base pair values). In attempt 3, `--catalog` and
  `--echo-catalog` are the same public mixed-v1 catalog file.

It refuses with `w2_replacement:lint`, and its output lists the failing
check names for each draft. A catalog whose canonical ASCII digest is not
`ECHO_CATALOG_SHA256` refuses with `w2_replacement:echo_calibration`.
`ECHO_CATALOG_SHA256` is a literal in the replacement module:
`sha256:8da52c1a477a78ba5f467892690e2f59045326d18ba371d693dda157736a80a1`.

| Check | Rule |
|---|---|
| `shape` | Brief rule 1. It also runs `_documents`'s `casefold_collision` and `parent_collision` predicates over the draft's own records alone, with the generation-1 carry. `row_documents` does not check these. |
| `identity` | Exact and normalized content digest, `(binding, path)` and gold locator, compared against retained, historical, withdrawn and other drafts. Because `(binding, path)` may not be shared in either generation, no draft can trigger `conflicting_source` or silently override another row's generation-1 carry. |
| `binding_scope` | Brief rule 4. Slot 10's `selected_bindings` is exactly `["feeds"]`. Slots 1 and 4 have `selected_bindings` within `core` and `companion`. Every source record's binding is in the draft's `selected_bindings`. |
| `metadata_binding` | A guard only. `_can_materialize_raw_body` (imported, not copied) is false for every `feeds` and `mailbox` record of the draft. Under the current policy it cannot fail (G0 item 2). It is kept so that a policy change fails loudly. |
| `overlay` | See "`overlay`" below |
| `shell_nix_gold` | Slot 1: each gold is a single-line span in a body-materializable file in `core` or `companion`, with a shell or nix suffix taken from the imported `SUPPORTED_TEXT_FORMATS`. The literal query occurs on the gold line, and the gold's binding is selected. |
| `cross_source` | Slot 1. See "`cross_source`" below. |
| `direct_role_gold` | Slot 4: the gold's file suffix and binding can carry a direct-role node, and the file is body-materializable. Returnability itself is the probe's check. |
| `feeds_gold` | Slot 10. See "`feeds_gold`" below. |
| `allocation_row` | The draft's `route_profile`, family and generation equal its allocation v2 row, and `check_arms` passes against that row |
| `echo` | Brief rule 5. See "`echo`" below. |

Brief rule 6 needs no check of its own. `shell_nix_gold` and
`direct_role_gold` both require the gold file to be body-materializable,
through the imported `_can_materialize_raw_body`. That function runs
`evaluate_artifact_pre_open`, which refuses the suffixes and directories
that rule 6 names.

Lint does not repeat two checks that `map_task` already enforces through
`gold_target` and `_span`: that the gold exists in the task's generation
tree, and that the gold's binding is selected.

**`overlay`.** It pairs each draft d with every row r of a different slot.
The rows are the retained rows and the other drafts that lint holds.

- For each pair, lint takes the union of the `_source_entry` keys of d and
  r, applies the generation-1 to generation-2 carry as `_documents` does,
  and evaluates `_documents`'s `conflicting_source`, `casefold_collision`
  and `parent_collision` predicates.
- A collision counts only if at least one of the colliding keys comes from
  d.
- Rows of the same slot are never in one cohort, so they are not paired.
- All three predicates are pairwise. So when every pair passes, no cohort
  drawn from these rows triggers them.
- The 2 MiB `source_bytes` limit depends on the whole cohort. It stays with
  the probe and R2.
- W2-SUPP-1 has a unit test that requires `overlay` to agree with
  `_documents` on a generated 12-row cohort.

**`cross_source` (slot 1).**

1. The four pinned arms (both projection backends, native and FTS) carry
   one query string Q.
2. T is the last maximal run of `[A-Za-z0-9_]` in Q that is at least 3
   characters long. If there is none, the check fails.
3. T must be defined in a generation-1 `core` or `companion` record of the
   same draft, whose path is not a gold path.

"Defined" means one of the following multi-line regular expressions
matches. T is regex-escaped, and each pattern applies only to the record
suffixes listed:

| Suffix | Definition patterns |
|---|---|
| `.py` | `^[ \t]*(?:async[ \t]+)?(?:def\|class)[ \t]+T\b`, or the module-level assignment `^T[ \t]*(?::[^\n=]*)?=(?!=)` |
| `.sh`, `.bash`, `.zsh` | `^[ \t]*(?:function[ \t]+)?T[ \t]*\(\)`, or `^[ \t]*(?:export[ \t]+\|readonly[ \t]+\|declare(?:[ \t]+-[A-Za-z]+)*[ \t]+)?T=` |
| `.nix` | `^[ \t]*T[ \t]*=(?!=)` |

No other suffix qualifies. cal-11's defining form is the Python `class
RetrievalExecutionPipeline`, the gold of cal-01. It matches the `.py` row.

**`feeds_gold` (slot 10).**

- Exactly one gold has a positive `relevance_grade`.
- Every gold has binding `feeds`, generation 2 and null `start_line` and
  `end_line`.
- Every gold's path P is the path of a generation-2 `feeds` record of the
  draft. The draft either has no generation-1 `feeds` record at P, or that
  record's `content` differs.
- The generation clause is open question 11's recommendation. Open question
  11 is ratified or rejected as a whole, and a rejection is a G0 "no".
  **Status (W2-SUPP-12):** the maintainer ratified open question 11 as a
  whole on 2026-12-13, so the generation clause stands.
- Two things stay probe checks: non-empty extracted metadata, and graph-04
  returnability.

**`echo`.**

- **Inputs:**
  - the case's `question`;
  - its query set Qs. For a draft, Qs is the distinct, non-empty `query`
    strings of its six `query_plan` arms. For a catalog task, it is
    `{permitted_query_plan.query}`;
  - its gold paths. For a draft, these are every gold's `relative_path`.
    For a catalog task, they are every `gold_targets[].locator.source_relative_path`.
- **Computation:**
  - Let s be `question.casefold()`.
  - q is the largest `s.count(Q.casefold())` over Q in Qs, or 0 if Qs is
    empty. This is Python's non-overlapping `str.count`.
  - p is the number of distinct gold paths P for which `P.casefold()` or
    `PurePosixPath(P).name.casefold()` is a substring of s.
  - `echo = q + p`.
- **Threshold.** A slot's threshold is the lowest echo among its templates:
  - slot 1: cal-11;
  - slot 4: cal-01, cal-02 and cal-03;
  - slot 10: cal-16, cal-17 and cal-23.

  The template echoes are 1 for cal-01, cal-11, cal-16, cal-17 and cal-23,
  each with q = 1 and p = 0. They are 2 for cal-02, whose question names
  `pkg/tokens.py` (q = 1, p = 1), and for cal-03, whose question contains
  `DispatchTable` twice once case-folded, one of them inside
  `RouteDispatchTable` (q = 2, p = 0). So every threshold is 1, set by
  templates with q = 1 and p = 0. A W2-SUPP-1 unit test asserts these seven
  (q, p) pairs and the three thresholds against the pinned catalog.
- **Pass.** A draft passes when p = 0 and q ≤ 1. That is brief rule 5, and
  it is never looser than the slot's threshold. So q = 0 and p = 1, which
  has echo 1, fails. The output names the failing part: `echo:query` when
  q > 1, `echo:gold_path` when p > 0.
- Lint can pass: cal-01's question form scores q = 1 and p = 0.

## Probe

`probe` checks a draft set live, before handoff.

**Cohort.** It uses attempt 2's final selection for the nine other slots,
compared by commitment. The A set (or, separately, the B set) fills slots 1,
4 and 10.

**Allocation.** The probe reads allocation v2 and requires `planned` to be
the bound allocation's census (46 under v2). Status (W2-SUPP-2B): the census
is derived from the allocation bytes (`cell_record.allocation_census`), not
fixed. The allocation's digest must equal both the binding's and the
selection's pin, and slot 1's and slot 10's plans (found by `slot`) are
pinned as stated below.

- **Slot 1:** its four -01 routes must be `pinned_match`, and its graph
  routes must be `unplanned_clear`.
- **Slot 10:** its native route and both graph-04 routes must be
  `pinned_match`, and its projection and FTS routes must be
  `unplanned_clear`.

These are probe requirements, checked by `cell_status`. They do not follow
from the scope alone.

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

**Receipt.** Each round, `probe` writes a receipt exclusively (mode 0600)
under the probe root: `cloe-w2-replacement-probe-receipt-v1`, as canonical
ASCII JSON, at `probe-receipt-<set>-<round>.json`.

- Its keys are `schema`, `set` (`A` or `B`), `round` (1 to 3),
  `probe_tool_sha256`, `allocation_sha256`, `census`, `verdict`, `cohort`
  and `drafts`. The file name must match `set` and `round`.
- `cohort` lists the nine other commitments, in slot order.
- `drafts` lists `{slot, commitment, verdict, routes}` for slots 1, 4 and
  10, in that order. `commitment` is the draft row's `descriptor_commitment`.
  The three commitments are distinct and none is in `cohort`.
- **Route ownership (prompter ruling (b), W2-SUPP-3).** `routes` lists
  `{index, arm, planned_floor}` for every step 4b record route whose `own`
  is the draft's commitment, in record order. The probe cohort puts the
  draft of slot s at task s, so `classify` requires the draft to own exactly
  routes 6(s − 1) to 6s − 1, and otherwise refuses `w2_replacement:record`
  before any receipt is written, so no round is used. The reader checks only
  the shape: `index` an integer from 0 to 71, `arm` one of the scope's
  `W3_DEFAULT_ARMS` (a literal copy, `ARMS`, bound by a unit test),
  `planned_floor` a non-empty string or null, indices strictly increasing
  within a draft and disjoint across drafts. The exact rule is `ledger`'s
  (below). The schema name stays `-v1`: no receipt has been written yet (S2
  has not run), as for F3. The probe's printed `drafts` carry `routes` for
  the custodian; `authors_view` is unchanged.
- `census` and `verdict` are the step 4b record's (prompter ruling F3,
  W2-SUPP-12). `census` has exactly the record's census fields, each a
  non-negative integer, and `routes` is 72. `verdict` is `feasible` exactly
  when `planned_feasible` equals `planned` and `not_completed`,
  `unplanned_floor_hits` and `baseline_unreachable_gold` are all 0, which is
  step 4b's rule once `planned` is the allocation's census. Otherwise it is
  `infeasible`. A `feasible` record makes every draft `feasible`. An
  `infeasible` record whose three drafts are all `feasible` is a round that
  failed only on retained rows. It is a valid receipt and uses its round,
  but it can never be final (see "What `ledger` requires").
- The schema name stays `cloe-w2-replacement-probe-receipt-v1`. No receipt
  had been written when F3 added the two keys (S2 had not run), so no older
  receipt shape exists.
- `allocation_sha256` is the digest of the allocation the probe read. It
  is `selection.APPROVED_ALLOCATION_SHA256` at the probe's commit.
- The probe refuses to write round 4, and it refuses a round whose file
  already exists.
- Status (W2-SUPP-2B): the probe root is one persistent mode-0700 root per
  set, holding only that set's receipts as regular files; anything else
  refuses `w2_custody:roots`. The writer also refuses a gap: round n runs
  only when exactly rounds 1 to n - 1 are present
  (`w2_replacement:receipt_round`), matching `ledger`'s contiguity rule. The
  receipt is written only after a clean teardown and a classified record, so
  a refused run uses no round. Teardown keeps the earlier receipts and
  removes only `sources` and `work`. Each earlier receipt must also read as
  a receipt of its own set and round before the database census
  (`w2_replacement:probe_receipt`). The receipt is written and synced under
  `.probe-receipt-<set>-<round>.json.partial`, then hard-linked to its name,
  which never replaces an existing file. The partial name is then removed,
  so a crash cannot leave partial bytes under a receipt name. A leftover
  partial name refuses the next round as `w2_custody:roots`.

**Draft-set format (prompter ruling (d), W2-SUPP-3).** There is one
draft-set format, `cloe-w2-replacement-draft-set-v1`: `{schema, set,
drafts}`, where `drafts` is three inventory rows in slot order 1, 4 and 10.
`probe`, `lint` and `ledger` all read it through
`retrieval_evaluation_w2_replacement_probe_inputs`, under the set label of
the option that names the file; any other shape refuses
`w2_replacement:drafts` (with `check_keys`' suffix on a key-set mismatch).
`lint` uses the lenient `draft_set_rows`, which checks the envelope, the
label and the slot order but not the row contract, so a row that fails the
contract is still reported as `shape` for its draft. `probe` and `ledger`
use `read_draft_set`, which adds the row contract and distinct commitments.
The inventory-envelope reader and its `w2_replacement:draft_set` code are
removed.

**`probe_tool_sha256`.** W2-SUPP-1 was to define it, so that the receipt
reader could be built before the probe exists. W2-SUPP-1 and W2-SUPP-2B were
built in parallel, and each defined it beside its own receipt code.
Status (W2-SUPP-12): one module, `retrieval_evaluation_w2_replacement_receipt`,
owns the whole receipt API: `probe_tool_files`, `probe_tool_sha256`,
`receipt_name`, `receipt_bytes`, `read_receipt`, `final_receipt`,
`final_receipts` and `check_finals`. `probe` writes with `receipt_bytes`
and reads its earlier rounds with `read_receipt`. `ledger` reads with
`final_receipts` and `check_finals`. Neither defines a copy. The module
imports no other replacement module. Its vocabularies (sets, slots, draft
classes and query paths) are literal copies, and a unit test binds each
copy to its source. The recipe is unchanged:

- `probe_tool_files()` returns, sorted by file name, every
  `retrieval_evaluation_w2_replacement*.py` module in the directory of the
  replacement module, plus `retrieval_evaluation_w2_bounded_cli.py` and
  `retrieval_supplement_primitives.py`.
- `probe_tool_sha256()` is the existing
  `source_set_sha256(*probe_tool_files())`.
- The receipt writer and the reader share one module, so neither defines a
  copy.
- The set covers `lint`, `probe` and `ledger` together. So `probe` and
  `ledger` must run at the same commit, which S2 and S3 do (W2-SUPP-4).
- The set does not cover `retrieval_evaluation_w2_supplement_compose`
  (W2-SUPP-3), which holds the P1 pin `BASE_SOURCE_ATTESTATION_SHA256`. A
  pin commit therefore leaves `probe_tool_sha256` unchanged. No step after
  S3 compares a receipt with the live digest.
- The set does not cover `retrieval_evaluation_w2_cell_record`, although
  `read_receipt` and `check_finals` use its `CENSUS_FIELDS`, `ROUTES` and
  `allocation_census`. A change to it between S2 and S3 does not change
  `probe_tool_sha256`. The same-commit rule above is what covers it; the
  digest is a check on that rule for the replacement modules only
  (W2-SUPP-12 work review).

**What `ledger` requires.** `ledger` is given every receipt of each set.

- **Final receipt.** For each set, the rounds present must be exactly
  1 to n for some n from 1 to 3, with each `set` field matching. The
  receipt with round n is the final one. A gap, a duplicate, a round above
  3, or a missing set refuses `w2_replacement:probe_receipt`.
- **Verdicts.** All three verdicts of the final receipt are `feasible`.
- **Record verdict (F3).** The final receipt's record `verdict` is
  `feasible`, and its `census.planned` is the allocation's census
  (`cell_record.allocation_census` of the allocation bytes `ledger` holds).
  A round that is infeasible only on retained rows therefore blocks the
  final set, even when all three drafts are `feasible`.
- **Drafts.** The final receipt's three commitments, by slot, equal the
  `descriptor_commitment`s of the drafts `ledger` is given for that set.
- **Routes (prompter ruling (b), W2-SUPP-3).** Each final draft of slot s
  owns exactly its slot's six planned routes: `routes` equals
  `[{index: 6(s − 1) + k, arm: ARMS[k], planned_floor: f(ARMS[k])}]` for k
  from 0 to 5. `f(arm)` is the floor among the slot's `required_floors`
  whose allocation target cell has that `arm_id`, or null. The slot's
  allocation row is found by its `slot` field, and the allocation is parsed
  only after its digest check. So a final set is refused unless, for every
  draft, the record held exactly that draft's planned routes attributed to
  its commitment.
- **Allocation.** `allocation_sha256` equals
  `selection.APPROVED_ALLOCATION_SHA256` at the running commit, and so do
  the allocation bytes `ledger` is given.
- **Tool.** `probe_tool_sha256` equals `probe_tool_sha256()` at the
  running commit.
- **Cohort.** The A and B final receipts carry the same `cohort`. It holds
  nine distinct commitments, each the descriptor commitment of a retained
  row of the base inventory, and their slots are 2, 3, 5, 6, 7, 8, 9, 11
  and 12 in that order. `ledger` does not hold attempt 2's selection.
  The probe's own derivation of the cohort from that selection is a probe
  check (W2-SUPP-2), and the custodian records the selection digest in the
  run record.
- Any other failure here also refuses `w2_replacement:probe_receipt`.
- Custody record v3 binds both final receipts (`probe_receipts_sha256`).

**Why real data.** In attempt 2's slot 1 and slot 10 failure, a
body-materializable file in a selected binding of the merged tree, from any
selected candidate, flipped the native route to `captured_text` (ADR 0242
Context fact 1). That cannot happen to slot 10's feeds-only
scope, because no `feeds` record is body-materializable, whoever adds it
(G0 item 2). Real data is still needed for three things that generated
filler cannot show:

- whether the draft's feeds records yield non-empty extracted metadata;
- whether its gold is returnable on `graph_observations`;
- whether any unplanned route lands on a floor cell in the real merged tree.

No product text is printed, no ranking query runs, and nothing sealed
exists.

## Inventory, ledger and census

These subcommands run at a named build commit, in this order: `ledger`, then
`screen-inputs`, then `census`. The census needs the screen inputs.

**`ledger`.**

- **Inputs:**
  - the base inventory;
  - the base pending ledger, authenticated by `BASE_PENDING_LEDGER_SHA256`,
    a literal in the replacement module equal to today's
    `APPROVED_PENDING_LEDGER_SHA256` (`sha256:dcf19d0e…`);
  - the withdrawn commitments;
  - the six passing drafts, as the A and B draft sets in the probe's
    `cloe-w2-replacement-draft-set-v1` format, the same files `lint` and
    `probe` read (prompter ruling (d), W2-SUPP-3);
  - every probe receipt of sets A and B, from which it picks the final
    ones ("Probe", What `ledger` requires);
  - the base ledger's history and the catalog it names (`--history`,
    `--catalog`, W2-SUPP-6), which give the historical questions;
  - lint's other inputs.
- **Checks.** It re-runs `lint` on the full input set and refuses on any
  failure. It requires the receipts as "Probe" states.
- **Inventory order (I4).** Withdrawn rows are replaced in place. Slot s's
  two withdrawn positions, in base order, take A_s and then B_s. Every
  other index must keep the base row's descriptor commitment, or `ledger`
  refuses with `w2_replacement:inventory_order`.
  - A retained row's identity is its descriptor commitment, which is the
    canonical ASCII row.
  - The new inventory is written as canonical ASCII `{schema, candidates}`.
  - Selection uses descriptor order, so row order changes only the
    inventory digest.
  - **Read-back (W2-SUPP-1 review finding 3, W2-SUPP-12).** After the new
    inventory is serialized, `ledger` re-derives the expected order a second
    time from the raw base inventory, the withdrawn set and the raw A and B
    draft sets. It does not use the placement or order-check code. It then
    compares that order with the written bytes' commitments. It parses the
    draft sets' `drafts` lists directly, not through the draft-set reader. A
    wrong
    inventory therefore refuses `w2_replacement:inventory_order` even if the
    placement and its first check were both wrong.
- **Pending ledger.** It writes `cloe-w2-local-pending-overlap-ledger-v1`
  as canonical ASCII. Its `protocol_sha256` and `history_sha256` equal the
  base ledger's. `read_pending_ledger` sorts candidates and historical
  cases, and its pairs are keyed by commitment, so the ledger has no order
  choice. The earlier "base ledger order … A before B" wording was wrong.
  - **Carried values (W2-SUPP-6).** A pair whose candidates are all
    retained, retained x historical or retained x retained, keeps its base
    value byte for byte.
  - **New values (W2-SUPP-6).** Every pair with a new candidate, new x
    historical, new x retained or new x new, takes `pair_value` over its
    two questions (Base pair values, below).
  - **Read-back.** The written ledger's values are checked as the base's
    are, against the new inventory's questions, and a difference refuses
    `w2_replacement:ledger_values`.
- **Base pair values (W2-SUPP-6).** The real base values are not uniform.
  Each is a dict with exactly four keys:
  - `normalized_intent_exact`, a boolean;
  - `token_similarity_per_mille`, an integer that varies by pair;
  - `paraphrase` and `equivalent_gold`, both the string `"pending"`.

  The host tool that wrote the base ledger computed each value as
  `comparison(tokens(left), tokens(right))` over the two questions.
  `retrieval_evaluation_w2_replacement_comparison` reproduces `tokens` and
  `comparison` verbatim:
  - `tokens` takes the `[^\W_]+` runs of the NFKC-normalized, casefolded
    question;
  - `comparison` sets `normalized_intent_exact` to token-tuple equality and
    `token_similarity_per_mille` to `1000 * |A ∩ B| // |A ∪ B|` over the two
    token sets, or 0 for an empty union.

  A historic pair compares the candidate row's question with the historical
  catalog task's question. An internal pair compares the two candidate
  questions.

  `read_base` checks the values only after the ledger, the base inventory
  and the history are authenticated, so a foreign inventory or history
  still refuses with its own digest code. Then:
  - **Historical questions.** The history's `catalog_sha256` must be the
    catalog's raw-bytes digest or its canonical ASCII digest. The catalog
    must read as a `TaskCatalog`. Each historical commitment must match,
    by hex part, one task's case pin,
    `digest_bytes(canonical_bytes(task.to_dict(), ascii_only=True))`.
    Anything else, including any catalog validation error, refuses
    `w2_replacement:ledger_catalog`.
  - **Every value.** Each value must have exactly the four keys, with both
    judgements `"pending"`. Its canonical ASCII bytes must equal those of
    `pair_value` over the two questions, so `1` for `true` or a float
    similarity also refuses. Any difference refuses
    `w2_replacement:ledger_values`.

  The catalog has no pin of its own. It is bound through the pinned base
  ledger's `history_sha256` and the history's `catalog_sha256`. In attempt 3
  it is the public mixed-v1 catalog, the same file as `--echo-catalog`, so
  a custodian who supplies a different file sees
  `w2_replacement:ledger_catalog`, not an echo mismatch.

**`screen-inputs`.** It writes `cloe-w2-body-screen-inputs-v1`, bound to the
new ledger.

**`census`.** It classifies every pair with the attestation's own
`classify`. It prints only these values:

- the basis counts, with the body-screen count among them;
- `pending_ledger_sha256`, `inventory_sha256` and `screen_inputs_sha256`.

**Screen-inputs pin (review finding 4).**

- **W2-SUPP-1 adds:**
  - `AttestationInputs.expected_screen_inputs_sha256`;
  - a check in `attest` that refuses with
    `w2_attestation:screen_inputs_digest` on a mismatch;
  - `APPROVED_SCREEN_INPUTS_SHA256 = None` in the attestation and custody
    modules.
- **While the pin is `None`**, `inputs_from` refuses with
  `w2_attestation:screen_inputs_unpinned`. Tests pass the fixture digest.
- **The council intake and custody build** pass the pin through.
- **W2-SUPP-4.** The custody v3 authenticator requires
  `screen.screen_inputs_sha256` to equal the pin.

**P1** then pins three values in both the attestation and custody modules,
and in their test-support copies:

- `APPROVED_PENDING_LEDGER_SHA256`;
- `BODY_SCREEN_PAIRS`;
- `APPROVED_SCREEN_INPUTS_SHA256`.

P1 also pins `BASE_SOURCE_ATTESTATION_SHA256` in the module that holds
`compose`, `retrieval_evaluation_w2_supplement_compose`, and updates the
unit test that asserts it is `None`. There is no test-support copy of this
pin ("Compose", Base attestation).

The P1 commit message names the step, the build commit and tree that
`ledger`, `screen-inputs` and `census` ran on, and every input and output
digest (R7).

## Supplement council

- **`council-cases`** writes the council case file for all 60 cases, with
  fresh opaque labels. The 60 are the 6 new drafts and the 54 carried cases
  (18 retained and 36 historical). It writes the label map in the same run.
- **`label-map`** verifies a written label map and case file.
- **Judging.**
  - The three ADR 0239 members, at high effort, judge the 339 new pairs from
    the same instructions text. Its digest is recorded.
  - A pair settles only when all three members judge it distinct on both
    questions with confidence of at least 0.95 (ADR 0239 rule 2). Its
    `basis` is `round1_unanimous_ge_0.95`.
  - Otherwise the pair goes to a second, deliberative round.
- **Second-round review (prompter ruling, W2-SUPP-3).**
  - **The prompter referees every second-round pair**, including pairs
    that involve a retained candidate, and may consult the product source.
    Its `basis` is `round2+prompter`.
  - **Referral.** Only a pair whose residual uncertainty is 5 % or more is
    referred to the maintainer. The packet holds the two cases, the votes
    and the reasons, and no marker of cohort membership or outcome. Its
    `basis` is `referred+maintainer`.
  - So a maintainer basis occurs only on referral. `round2+maintainer`
    stays one of the four values the intake reads, as ADR 0242 decision 3
    records it, but under this ruling no pair is expected to carry it.
  - This ruling replaces the earlier rule here, which sent every
    second-round pair that involves a retained candidate to the maintainer.
    That rule is ADR 0242 decision 3's review rule; the ADR is not edited in
    W2-SUPP-3 ("Discrepancies recorded", Second-round referee).

The supplement council writes its own pairs file. Its digest becomes
`SUPPLEMENT_COUNCIL_PAIRS_SHA256`.

**`council-cases` inputs.** It runs at P1.

- the new pending ledger, at `APPROVED_PENDING_LEDGER_SHA256`;
- the base pending ledger, at `BASE_PENDING_LEDGER_SHA256`;
- the new inventory and the history, each bound by the new ledger;
- the screen inputs, at `APPROVED_SCREEN_INPUTS_SHA256`, and the body root;
- the catalog file `src/test/fixtures/retrieval_evaluation/mixed-v1/tasks/catalog-v1.json`.
  The history's `catalog_sha256` must equal its canonical ASCII digest or
  its raw-bytes digest (G0 item 7). Otherwise the tool refuses with
  `w2_replacement:council_cases_catalog`;
- the historical index.

**Historical index.** `cloe-w2-council-historical-index-v1` is
`{schema, history_sha256, catalog_sha256, entries}`. Each entry is
`{commitment, task_id}`. `council-cases` refuses with
`w2_replacement:historical_index` unless all of these hold:

- `history_sha256` and `catalog_sha256` equal the inputs' digests;
- the entries are injective over exactly the history's 36 commitments,
  spelled as the history spells them, and onto exactly the catalog's 36
  task IDs;
- each `calibration` commitment maps to a `calibration` task, and each
  `exposed_heldout` commitment maps to a `held_out` task.

**Deriving the index.** The custodian derives it by hand from material the
custodian already holds, because the base case file's schema is not in the
repository:

- the base label map gives each historical label its commitment;
- the base case file gives that label's question;
- the question names exactly one catalog task, because all 36 catalog
  questions are distinct.

The custodian records the method in the run record. Its digest goes into
custody record v3 (`supplement.historical_index_sha256`).

**Mechanical check.** Where a historical commitment's screen-input gold list
is complete, its `(binding, path)` set must equal the indexed task's.
Otherwise the tool refuses with `w2_replacement:historical_index_gold`.

This check cannot tell apart tasks that share a gold set. 22 of the 36 do,
including the four absent-answer tasks, which have none. A wrong index still
cannot change any candidate's eligibility or any count:

- every candidate is paired with all 36 historical texts either way;
- semantic eligibility is per candidate;
- `exact` and `near_source` come from the attestation, which never reads
  the index.

A wrong index only attaches a historical verdict to the wrong `pair_id`
("This spec would be wrong if").

**Case file.** `cloe-w2-supplement-council-cases-v1` is canonical ASCII JSON
with these keys:

- `schema`;
- `pending_ledger_sha256`, `inventory_sha256`, `history_sha256`,
  `screen_inputs_sha256`, `catalog_sha256` (as the history spells it) and
  `historical_index_sha256`;
- `cases`: `[{label, case}]`, sorted by label bytes. There are 24 `N`
  labels and 36 `H` labels;
- `judged_pairs`: see below.

Every list inside a case is sorted by the canonical ASCII bytes of its
entries.

**Case view.** Each `case` has exactly these keys, for both classes:

- `family`, `generation`, `requested_mode`, `comparability_stratum` and
  `question`;
- `queries`;
- `selected_bindings`;
- `gold`: `[{binding, path, start_line, end_line, relevance_grade, note}]`;
- `sources`: `[{binding, path, generation, eligible, text}]`.

Bindings are mixed-v1 aliases. A case carries no slot, route profile,
safety block, task ID, split, commitment or attempt marker.

| Field | Candidate (`N`), from its new inventory row | Historical (`H`), from its indexed catalog task |
|---|---|---|
| `queries` | The distinct, non-empty `query` strings of its six `query_plan` arms | `[permitted_query_plan.query]` |
| `gold` | `gold_targets`, with `relative_path` as `path` and `evidence` as `note` | `gold_targets`. The binding is the alias whose `binding_id_for_alias` equals `locator.binding_id`, or the tool refuses. `rationale` is `note`. Lines may be null. |
| `sources` | Every `source_records` entry. `text` is `content`. `eligible` is the screen-inputs rule: role `eligible`, binding `core` or `companion`, and the binding selected in `selected_bindings`. Both tools call one predicate, `retrieval_evaluation_w2_replacement_screen.body_eligible` (W2-SUPP-1 review finding 4, W2-SUPP-12). | The commitment's screen-input records, with `generation` null. `text` is `screen_text(read_body(body_root, body))`, or null. |

**Labels.** `council-cases` draws each label with `secrets`: `N` or `H`,
then 12 lowercase hex characters. Labels are unique across all 60, and a
collision is redrawn.

**`judged_pairs`.** These are the pairs of the new ledger that involve an
added commitment, which is a new candidate absent from the base ledger.

- There are 339: 216 against historical cases, 108 against retained
  candidates and 15 among new candidates. Any other count refuses with
  `w2_replacement:council_cases_census`.
- Each row is `{pair_id, kind, a, b}`, sorted by `pair_id`.
  - `a` and `b` are the labels of the ledger-ordered commitments: the
    candidate before the historical case, and two candidates in sorted
    order.
  - `pair_id` is `pair_id(new ledger digest, kind, left, right)`.

**Outputs.** `council-cases` writes the case file, then the label map
`cloe-w2-council-label-map-v1`. The label map's contract is unchanged:
`pending_ledger_sha256` is the new ledger, `council_cases_sha256` is the
case file's digest, and the entries are sorted by label. Both files are
written exclusively (mode 0600). The tool prints `council_cases_sha256`,
`label_map_sha256` and counts only.

**`label-map` (verifier).** It works in four steps:

1. It reads the label map with the existing `read_label_map`, against the
   new ledger and the map's own declared case-file digest.
2. It re-renders the case file from `council-cases`'s inputs and the map's
   labels.
3. It requires byte equality with the given case file and its digest.
4. It prints `label_map_sha256` and `council_cases_sha256`.

**Reuse.** These tools reuse `screen_text`, `read_body`,
`read_screen_inputs`, `binding_id_for_alias`, `canonical_bytes`,
`descriptor_commitment`, `pair_id` and `read_history`. The base case file is
hashed, never parsed.

**Supplement pairs file (W2-SUPP-3 reads it).**
`cloe-w2-supplement-council-pairs-v1` has these keys:

- `schema`;
- `pending_ledger_sha256`, `council_cases_sha256`, `label_map_sha256` and
  `instructions_sha256`;
- `council`: three entries, each a member name mapped to its model and
  effort, the same as the base disposition's;
- `rows`: `[{pair_id, a, b, kind, final, basis}]`, sorted by `pair_id`.

The custodian assembles it from the members' journals, as the base council's
exporter did. The rows' `(pair_id, kind, a, b)` must equal `judged_pairs`.
`final` is `distinct` or `overlap`, and `basis` is one of the four judged
values ("Compose"). `instructions_sha256` is checked for digest form only,
because `compose` holds no instructions file; custody record v3 binds it
(`supplement.instructions_sha256`, W2-SUPP-4).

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

**Base attestation (review finding 3).** `compose` reads attempt 2's
attestation (`cloe-w2-source-overlap-attestation-v2`) as a given file. It
does not rebuild it.

- **Why not rebuild.** After P1, `attest` enforces the new
  `BODY_SCREEN_PAIRS`, and `inputs_from` uses the new pins. The
  attestation also embeds its own `tool_sha256`, which W2-SUPP-1 changes.
  So the base bytes cannot be reproduced through the existing readers.
- **Pin.** `BASE_SOURCE_ATTESTATION_SHA256` is a literal in the module
  that holds `compose`. It is `None` until P1, and while it is `None`,
  `compose` and the S4 precheck refuse with
  `w2_replacement:base_attestation_unpinned`. At P1 it is set to the
  `source_attestation_sha256` of attempt 2's `intake` approval record.
  Attempt 2's R1 required that value to equal attempt 1's. The P1 commit
  message names that record and its digest.
- **Reader.** W2-SUPP-3 adds a reader that checks, in order:
  - the file's digest equals `BASE_SOURCE_ATTESTATION_SHA256`;
  - `schema` is `cloe-w2-source-overlap-attestation-v2`;
  - `ledger` equals `BASE_PENDING_LEDGER_SHA256`;
  - the keys of `pairs` are exactly the 1,140 pair IDs of the base ledger;
  - each status has the shape of `PairStatus.to_dict()`.

  A failure refuses `w2_replacement:base_attestation`. The reader then
  looks up each carried pair by its base `pair_id`.
- **Not needed.** The base screen inputs are neither read nor
  authenticated. The new attestation classifies the carried pairs from
  the new screen inputs, at `APPROVED_SCREEN_INPUTS_SHA256`, and the
  carried check compares the two results.
- Custody record v3 records the pin as
  `supplement.base_source_attestation_sha256`.

**Re-derived.**

- `pair_id` under the new ledger;
- labels, translated from the base label space to the new one through
  commitments:
  - `compose` authenticates the base label map with `read_label_map`
    against the base ledger and `BASE_COUNCIL_CASES_SHA256`;
  - it authenticates the base disposition with `read_disposition` at the
    `BASE_*` pins;
  - it reads the new labels from the new label map;
- the judged rows, which are the supplement pairs file's rows. Their
  `(pair_id, kind, a, b)` set must equal the case file's `judged_pairs`;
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
the 1,140-pair census. Each also carries `by_basis` (a count per basis value)
and `pairs` (801 and 339).

**As built (W2-SUPP-3).**

- **Module.** `compose`, its readers and the precheck live in
  `retrieval_evaluation_w2_supplement_compose`. The module is deliberately
  outside the probe tool set (`retrieval_evaluation_w2_replacement*.py`), so
  P1's edit of `BASE_SOURCE_ATTESTATION_SHA256` does not change
  `probe_tool_sha256` after S2 and S3 (W2-SUPP-3 plan-review finding 1). The
  CLI is `retrieval_evaluation_w2_replacement`'s `precheck` and `compose`
  subcommands; neither adds a `W2_ENTRIES` entry, because the CLI already
  reaches the module.
- **Pins.** `BASE_DISPOSITION_SHA256` (`sha256:5c29069f…`) and
  `BASE_COUNCIL_CASES_SHA256` (`sha256:3a80ed95…`) are literals in that
  module, equal to today's intake values. P2 moves the intake's `APPROVED_*`
  pins, never these. The functions take every pin from their caller
  (`PrecheckInputs`, `ComposeInputs`); the CLI reads them, and
  `pool.BASE_PENDING_LEDGER_SHA256`, at call time.
- **`precheck` (S4).** Its inputs are the attestation inputs
  (`pending-ledger`, `inventory`, `history`, `screen-inputs`, `body-root`),
  the new `attestation`, `base-pending-ledger` and `base-attestation`, and no
  council input, because S4 runs before the council. It checks the
  `BASE_SOURCE_ATTESTATION_SHA256` pin, then the screen-inputs pin
  (`w2_replacement:screen_inputs_unpinned`), before it reads any input. It
  verifies the new attestation by rebuilding it (`verify_attestation`, under
  the attestation module's pins). The new ledger must keep the base
  history, historical cases and exactly 18 base candidates
  (`w2_replacement:compose_census`), and then the carried check runs. It
  prints `carried`, `added` and the two ledger and two attestation digests.
- **`compose` (S5)** takes `precheck`'s inputs and `base-disposition`,
  `base-label-map`, `council-cases`, `label-map` and `supplement-pairs`, and
  writes `disposition-output` and `pairs-index-output` exclusively (mode
  0600). Outputs must not exist before the pins are checked. It runs in this
  order: the base ledger, base label map and base disposition, through the
  intake's own readers at the `BASE_*` pins; the precheck; the new label map,
  against the new ledger and the given case file's digest; the case file;
  the supplement pairs file.
- **Case file.** Its keys must be exactly the case-file keys, its schema
  `cloe-w2-supplement-council-cases-v1`, and its ledger, inventory, history
  and screen-inputs digests the new ones that `compose` already holds;
  `catalog_sha256` and `historical_index_sha256` must be digests
  (`w2_replacement:council_cases`). Its `judged_pairs` must equal the list
  that `compose` re-derives from the two ledgers and the new labels
  (`w2_replacement:judged_pairs`). Re-rendering the cases stays the
  `label-map` verifier's job.
- **Supplement pairs.** Exact keys, schema, the three bound digests, an
  `instructions_sha256` of digest form, exact row keys, `final` and `basis`
  in their vocabularies, and rows strictly sorted by `pair_id`
  (`w2_replacement:supplement_pairs`); then members
  (`w2_replacement:members`); then the judged rows
  (`w2_replacement:judged_pairs`).
- **Rows.** One row per new-ledger pair, in ledger orientation (the
  candidate before the historical case; two candidates in sorted order),
  labelled with the new labels, sorted by `pair_id`. `eligible` and
  `ineligible` are sorted label lists. The disposition is canonical ASCII.
- **Pairs index.** `cloe-w2-council-pairs-index-v1` is canonical ASCII
  `{schema, pending_ledger_sha256, pairs_files}`, where `pairs_files` is
  `[base pairs-file digest, supplement pairs-file digest]`. The base digest
  is the base disposition's `pairs_sha256`. W2-SUPP-4 adds its reader.
- **Read-back.** Before it returns, `compose` reads its own output with the
  intake's `read_disposition` against the new ledger, labels and case file,
  and requires every carried verdict and basis to be the base's
  (`w2_replacement:compose_readback`).
- **Intake.** `Disposition` gains `bases` (each pair's `basis`) and
  `council` (the member map), so that `compose` can carry `basis` and
  compare members. Otherwise the intake reads the composed disposition
  unchanged (S6), and a unit test runs it end to end.
- **Printed.** Digests and counts only: the two ledgers, both attestations,
  the base disposition and label map, the case file, the new label map, the
  supplement pairs file, the pairs index and the disposition; `carried`,
  `judged`, `pairs` and `semantic_eligible`.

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
| `supplement` (new) | `base_pending_ledger_sha256`, `base_disposition_sha256`, `withdrawn` (6 commitments), `added` (6), `carried` and `judged` counts, the supplement members' `journal_sha256`, `council_pairs_sha256`, `council_cases_sha256`, `instructions_sha256`, `prompter_review_sha256` (a different document from `council.prompter_review_sha256`; W2-SUPP-5, prompter ruling (a)), `maintainer_review_sha256` (or null), `probe_rounds` (A and B), `probe_lines_sha256`, `probe_receipts_sha256` (the final A and B receipts), `historical_index_sha256`, `base_source_attestation_sha256`, `brief_sha256`, `reranked_from_attempt_1`, `base_allocation_sha256` (allocation v1), `reranked_by_target` (per floor id) |
| `case_exposure` | Adds the roles `supplement-author`, `supplement-author-review`, `supplement-direct-author` and `supplement-direct-author-review`, each required, with the two sides disjoint. Adds `maintainer` (kind `referee`), required exactly when `maintainer_review_sha256` is not null, which holds exactly when the composed disposition's `round2+maintainer` or `referred+maintainer` count, carried or judged, is above 0 (W2-SUPP-5, prompter ruling (d)). |
| `prior_attempts` | Two rows, in order. **`rc010-w2-heldout-1`:** `binding_sha256`, `scorecard_sha256` and `terminal_not_accepted_superseded`, as in v2. **`rc010-w2-heldout-2`:** `result_sha256`, `cells_record_sha256`, `exclusions_sha256`, `iterations: 2`, `binding_sha256: null`, `scorecard_sha256: null`, `terminal_stopped_pre_seal`, `stop_code: w2_selection:unfilled_slot` and `stop_step: R2.3 (select, iteration 3)` (W2-SUPP-5, prompter ruling (b)). The sealer hashes these files but never parses them. |
| `outcome_exposure` | Adds the roles `supplement-design-planner`, `-plan-reviewer`, `-producer`, `-work-reviewer` and `-closeout`, and `repository_public: true`. No identifier of a `case_exposure` author role may appear in it. |

The authenticator also checks these conditions:

- the carried and judged arithmetic;
- `withdrawn` and `added` are disjoint, and `added` lies inside the
  inventory;
- `reranked_from_attempt_1` lies between 0 and 12. The sealer computes it
  from the selection and the pinned attempt-1 selection document.
- `screen.screen_inputs_sha256` equals `APPROVED_SCREEN_INPUTS_SHA256`.
- `supplement.base_source_attestation_sha256` equals
  `BASE_SOURCE_ATTESTATION_SHA256`.

Binding v3 is unchanged in shape. New seals write custody record v3 and
refuse v2 (`w2_seal:custody_version`). The scorecard reprints
`supplement`'s counts and `reranked_from_attempt_1`.

**As built (W2-SUPP-4).**

- **Modules.** The v3 reader is `retrieval_evaluation_matched_custody`, with
  its section checks in `retrieval_evaluation_matched_custody_supplement`
  (which imports only the primitives). The sealer's v3 inputs are built in
  `retrieval_evaluation_w2_seal_supplement`. Neither adds a `W2_ENTRIES`
  entry; the cohort and binding modules reach them.
- **Base pins created early.** `BASE_PENDING_LEDGER_SHA256`,
  `BASE_DISPOSITION_SHA256`, `BASE_COUNCIL_PAIRS_SHA256`,
  `BASE_COUNCIL_CASES_SHA256` and `BASE_BODY_SCREEN_PAIRS` (825) exist in the
  custody module now, with today's values, instead of being created by P2.
  Attempt 1's custody record v1 (binding v2) and the v3 `council` section are
  read against them, so P1 and P2 only change values and never break the
  attempt-1 reprint. `ALLOCATION_SHA256` (v2) and `BASE_ALLOCATION_SHA256`
  (v1) equal the binding's two allocation pins.
- **Binding v3 reads custody v3 only.** No binding v3 was ever sealed
  (attempt 2 stopped before R5), so binding v3 refuses custody v1 and v2
  (`matched_custody:encoding`); binding v2 keeps reading v1.
- **`supplement` shapes.** `members` is `{name: {journal_sha256}}`, naming
  exactly the base council's members, with journals distinct and disjoint
  from the base journals. `withdrawn` and `added` are 6 sorted commitments
  each. `carried` and `judged` are `compose`'s count objects
  (`round1_settled`, `round2_settled`, `referred`, `overlap_pairs`,
  `by_basis`, `pairs`), 801 and 339 pairs, and together they must equal the
  P2 pin `SUPPLEMENT_COUNCIL_COUNTS`. `probe_rounds` is `{A, B}`, each 1 to
  3. `probe_receipts_sha256` digests the canonical `{"A": <final A receipt
  digest>, "B": <final B receipt digest>}`. `reranked_by_target` has exactly
  the allocation's target ids as keys, each at most that target's membership
  count (checked in the binding, `matched_study:reranked_by_target`).
  `maintainer_review_sha256` is null exactly when no judged pair has a
  maintainer basis. W2-SUPP-5 widens this to every pair of the composed
  disposition, carried or judged ("As built (W2-SUPP-5)").
- **`prior_attempts` row 2.** It also carries `stop_code:
  w2_selection:unfilled_slot`, the code attempt 2 stopped on, and its five
  digests across both rows must be distinct. W2-SUPP-5 adds `stop_step`.
- **Unpinned.** While a P1 or P2 pin is `None`, the reader refuses
  `matched_custody:<field>_unpinned` (`screen_inputs`,
  `base_source_attestation`, `council_pairs`, `supplement_counts`) and the
  sealer refuses `w2_seal:<pin>_unpinned` before it reads any input. The two
  copies of `BASE_SOURCE_ATTESTATION_SHA256` (custody, compose) must agree
  (`w2_seal:base_attestation_pin`).
- **Sealer inputs.** The base pending ledger, base disposition, pairs index,
  supplement pairs file and attempt 1's selection are seal documents; the
  supplement journals, supplement review, optional maintainer review and
  referee, historical index, brief, probe lines, every probe receipt and
  attempt 2's three files are custodian files. The sealer reuses `compose`'s
  readers (`read_pairs_index`, `read_supplement_pairs`, `judged_rows`, the
  census rule that yields `added`, `counts`) and requires every judged row's
  verdict and basis to equal the composed disposition's. The final probe
  receipts must pin allocation v2, be feasible, share a retained cohort and
  one `probe_tool_sha256`, and have the added candidates as their A and B
  drafts. The sealer does not re-run `ledger`'s `check_finals` (planned
  census, per-slot routes, live probe tool digest); the P1 commit message is
  what binds S3's `ledger` run to the sealed receipts.
- **Pairs-index reader.** `compose.read_pairs_index` checks the caller's
  digest, canonical ASCII, exact keys, schema, ledger and two distinct
  digests (`w2_replacement:pairs_index`).
- **Receipt hardening.** `read_receipt` now requires each draft of slot s to
  own only indices in `[6(s - 1), 6s)` with the matching arm. This edits a
  probe tool file, so `probe_tool_sha256` changes once, at W2-SUPP-4, before
  any receipt exists; S2 and S3 run at the W2-SUPP-4 commit. (Superseded by
  W2-SUPP-6, which changes the probe tool set again: S2 and S3 run at the
  W2-SUPP-6 commit or later, and a receipt from an earlier commit is
  refused.)
- **Pin state.** One unit test,
  `retrieval_evaluation_w2_supplement_pins.unit.test.py`, asserts every P1
  and P2 value; it is the only test a pin commit edits. Generated worlds set
  their own pins and census, so every other test is unaffected by P1 and P2
  (checked at W2-SUPP-4 by applying generated P1 and P2 values to the W2
  unit and integration selectors). The runbook lists each pin commit's exact
  constants.

**As built (W2-SUPP-5).** The prompter ruled on W2-SUPP-4's open items.

- **Two prompter reviews (ruling (a)).** The supplement prompter review is
  a new document. The reader refuses
  `matched_custody:prompter_review_reused` when
  `supplement.prompter_review_sha256` equals
  `council.prompter_review_sha256`. The sealer refuses
  `w2_seal:prompter_review_reused` when `--supplement-review` and
  `--prompter-review` hash to the same digest
  (`retrieval_evaluation_w2_seal_supplement.council_review`). The sealer
  runs the check where it already hashed the council review, after the
  `supplement` section is built, so no other refusal changes order. The
  reader runs its check in `read_supplement` after the digest-shape checks
  and before the pin checks, so a record that is both reused and unpinned
  (or off-pin) refuses `matched_custody:prompter_review_reused` first.
- **Attempt 2's row (ruling (b)).** The row keeps `terminal_stopped_pre_seal`
  and `stop_code: w2_selection:unfilled_slot`, and gains the fixed
  `stop_step: R2.3 (select, iteration 3)`. The reader refuses a missing or
  different value (`matched_custody:prior_attempts`). These match the
  retained attempt-2 result record (`stop_code`
  `w2_selection:unfilled_slot`, `outcome` `stopped_before_seal`,
  `stop_step` `R2.3 (select, iteration 3)`). The row's
  `terminal_stopped_pre_seal` is the custody vocabulary. The result
  record's `outcome` is the custodian's prose label for the same stop.
- **Retained result files (ruling (c)).** The custodian supplies
  attempt 1's disposition `RC010-W2-HELDOUT-1-DISPOSITION.json` and attempt
  2's result `RC010-W2-HELDOUT-2-RESULT.json` at R5. The runbook gives both
  full digests. Row 2 already binds the attempt-2 result through
  `result_sha256` (`--attempt2-result`). This spec gives row 1 no slot for a
  disposition-file digest, so none is added. Attempt 1's disposition is
  confirmed by digest before R5 and recorded in the R5 run record, not in
  custody.
- **Maintainer exposure (ruling (d)).** Custody v3 records a `maintainer`
  exposure role, and a `maintainer_review_sha256`, if and only if the
  composed disposition's `round2+maintainer` or `referred+maintainer` count
  is above 0. The counts are `carried` plus `judged`. Both the sealer
  (`w2_seal:maintainer`) and the reader (`matched_custody:maintainer_review`,
  `matched_custody:maintainer`) enforce this. Open question 2 is resolved.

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
| W2-SUPP-1 | `ledger`, `census`, `screen-inputs`, `council-cases`, `label-map` and `lint`; `ledger` consumes the probe receipts through `retrieval_evaluation_w2_replacement_receipt` (`final_receipts`, `check_finals`); the screen-inputs pin with `APPROVED_SCREEN_INPUTS_SHA256 = None`; the `feeds_metadata_route`, echo-template and `overlay`-agreement unit tests |
| W2-SUPP-2 | `probe`, with the call-identity test, teardown census and receipt writer; W2-SUPP-2B adds `retrieval_evaluation_w2_replacement_receipt` (`probe_tool_files()`, `probe_tool_sha256()`, writer bytes and reader), the single receipt owner after W2-SUPP-12 |
| W2-SUPP-12 | Reconciles W2-SUPP-1 with W2-SUPP-2 and W2-SUPP-2B: one receipt module used by `probe` and `ledger`, both test suites' coverage, and the registries with every entry of both sides. Also: the receipt binds the step 4b record's census and verdict, and `check_finals` requires `feasible` (F3); D1 and open question 11 are marked ratified; `ledger` reads back the inventory order independently (W2-SUPP-1 review finding 3); council and screen-inputs share one eligibility predicate (W2-SUPP-1 review finding 4) |
| W2-SUPP-3 | `compose`, the supplement pairs-file reader, the base-attestation reader with `BASE_SOURCE_ATTESTATION_SHA256 = None`, the pairs index, the four-value `COUNCIL_BASES`, and intake of the composed disposition. Also prompter rulings (b), each draft owning its six planned routes in the receipt and in `check_finals`, and (d), the single draft-set format; and the prompter's second-round referee ruling ("Supplement council") |
| W2-SUPP-4 | Custody record v3, the base disposition as seal input, `referred` counted by `basis`, seal inputs for both prior attempts, scorecard reprint and the runbook's attempt-3 section. That section must note that a refused `screen-inputs` run can leave a partial `--body-root-output` root, which the custodian removes before rerunning (W2-SUPP-1 review finding 5, assigned here by W2-SUPP-12). Built: see "As built (W2-SUPP-4)" under "Custody record v3" |
| W2-SUPP-5 | Prompter rulings (a) to (d) on W2-SUPP-4's open items. See "As built (W2-SUPP-5)" under "Custody record v3" |
| W2-SUPP-P1 | Ledger, `BODY_SCREEN_PAIRS` and `APPROVED_SCREEN_INPUTS_SHA256` pins, from the `ledger`, `screen-inputs` and `census` output; `BASE_SOURCE_ATTESTATION_SHA256`, from attempt 2's `intake` approval record; and their test-support copies |
| W2-SUPP-P2 | Composed-disposition, council-case, supplement-council and prior-selection pins |

## Build-phase rulings (W2-SUPP-DESIGN3)

W2-SUPP-1 stopped on the gaps it reported as concerns (a) to (k). Each ruling
below answers one or more of them. The detail lives in the section it names.

| Ruling | Answers | Decision |
|---|---|---|
| R1 | (c) H1 | Council case file `cloe-w2-supplement-council-cases-v1`, with one case view for both classes. Candidate text comes from the new inventory row. Historical text comes from the in-tree mixed-v1 catalog, through the custodian's historical index. That index is checked by bijection, split and gold set, and a wrong index cannot change eligibility. ("Supplement council") |
| R2 | (d) H2 | `council-cases` draws the labels and writes the case file, then the unchanged `cloe-w2-council-label-map-v1`. `label-map` verifies both by re-rendering. `judged_pairs` (339 rows, labels in ledger orientation) is part of the case file, and the base ledger is an input at `BASE_PENDING_LEDGER_SHA256`. `compose` translates labels through commitments and reads `cloe-w2-supplement-council-pairs-v1`. ("Supplement council", "Compose") |
| R3 | (e) H3 | `echo = q + p`, with the threshold equal to the lowest template echo of the slot. The calibration input is the catalog at `ECHO_CATALOG_SHA256`. Every threshold is 1, set by templates with q = 1 and p = 0. A draft passes when p = 0 and q ≤ 1 (brief rule 5), so lint can pass. Slot 4 may not copy cal-02's or cal-03's question form. ("Lint", "Authoring brief") |
| R4 | (g) F1/F2 | Slot 10 selects exactly `feeds` (cal-16/17), and slots 1 and 4 select within `core` and `companion`. Every added record lies in a selected binding, so no `mailbox` record is added. Clean flags and `clean_scope` are removed. G0 item 2 is now "Feeds route". Consequence for native and graph-04: `NATIVE-05` and graph-04 (both backends) rest on one feeds-metadata case, slot 10. That is the same kind of case as both `NATIVE-05` calibration members and two of graph-04's three. No `mailbox` evidence enters any W2 floor. Attempt 2's route flip cannot recur in slot 10. ("Definitions", "Preconditions", "Authoring brief", "Probe") |
| R5 | (f) I4 | Withdrawn positions take A_s and then B_s in base order, and every other index keeps its commitment (`w2_replacement:inventory_order`). The inventory is canonical ASCII. The pending ledger has no order choice. S3 runs `ledger`, then `screen-inputs`, then `census`. ("Inventory, ledger and census") |
| R6 | (h) F4 | All three statically unchecked properties become lint checks: `overlay` (cross-candidate), `cross_source` (slot 1, "defines" by pattern) and `feeds_gold` (slot 10). Gold in generation 2 and `selected_bindings` stay with `map_task`. Extraction and graph-04 returnability stay probe checks. ("Lint") |
| R7 | (j) F5 | No new `cloe-w2-custody-approval-v1` step and no `PREREQUISITES` entry for `lint`, `probe`, `ledger`, `screen-inputs`, `census`, `council-cases`, `label-map` or `compose`. The reasons and the substitute chain are given below. |
| R8 | (i) finding 4 | The screen-inputs digest is pinned at P1 as `APPROVED_SCREEN_INPUTS_SHA256`. Until then it is `None` and the CLI refuses. Custody record v3 checks the pin. The base side is bound by `BASE_SOURCE_ATTESTATION_SHA256`, also pinned at P1, so `compose` needs no base screen inputs. ("Inventory, ledger and census", "Compose") |
| R9 | (k) | `lint` and `ledger` read `selection.APPROVED_ALLOCATION_SHA256` at call time. W2-SUPP-1 does not edit it, and its unit tests pass a generated v2 allocation and its digest explicitly. Gating, which narrows ADR 0243's Status hold (see its DESIGN3 note): W2-SUPP-1 to 4 may be built and reviewed before open question 10 is answered. Each closes out only after W2-SUPP-0 has landed, rebased onto it. W2-SUPP-0, build included, waits for G0 item 6. The repository records no answer to open question 10, so that wait is real. Status (W2-SUPP-0B): the wait has ended; the maintainer ratified allocation v2 on 2026-12-13, and the prompter recorded the answer outside the repository, so W2-SUPP-0 is built and verified. If the answer is "no", no W2-SUPP-1 to 4 work is committed, and the next design phase decides what to keep. |
| R10 | (b) | W2-SUPP-1 does not edit `tools/ci/pre_review_baseline.json`. The scanner's `added=1` comes from a pre-existing directive outside the phase. It goes to a separate fix phase, either a baseline update or a removal of the directive. It does not block W2-SUPP-1, provided the closeout shows, with `git diff --name-only`, that the finding's file is outside W2-SUPP-1's diff. |
| R11 | (a) | W2-SUPP-1's closeout requires the seven scoped unit selectors and the retention-inventory unit test to pass once host maintenance clears. Its commit records the exact selectors and results. |

**R7: why there are no new approval records.**

1. **Nothing would consume them.**
   - `ledger` re-runs `lint` on its full input set and refuses on any
     failure.
   - `ledger` consumes the probe receipts.
   - Every later step consumes the outputs only through the P1 and P2 code
     pins.
2. **The pin commits are the approvals for S3 and S5.** Each P1 or P2 commit
   message names the step, the build commit and tree it ran on, and every
   input and output digest. That commit, with its tree, is the ADR 0242
   decision 6 approval.
3. **Extending the tables would be wasted.** Adding to `APPROVAL_FIELDS`
   would change the contract that R1 to R9 use, and nothing would read the
   new entries. The read-only `diagnose` subcommand already sits outside
   those tables, so there is precedent.
4. **No separation of duties is lost.** Under ADR 0242 decision 6 the
   custodian is also the approver, so a separate record would add none.

**Commit and tree.** ADR 0242 decision 6 says every approval record names its
commit and tree. The v1 record has no field for them, and its contract stays
unchanged. So the commit and tree are recorded like this:

- **S3 and S5:** in the P1 and P2 commit messages;
- **S2, S4 and S6:** in the custodian's run record, next to the printed
  digests;
- **every R step:** in the run record, next to each v1 approval record.

W2-SUPP-4's runbook section states this.

## Run order (attempt 3)

The custodian (the prompter) runs every step from a clean checkout of the
commit the step names. The prompter approves each step by digest under
delegation (ADR 0242 decision 6). Before R0, the approvals are the probe
receipts and the P1 and P2 pin commits (R7). Every refusal keeps its
evidence.

| Step | Action | Commit |
|---|---|---|
| G0 | Preconditions. W2-SUPP-0 does not start, even as a build, before item 6 is "yes" (it is: the maintainer ratified allocation v2 on 2026-12-13, W2-SUPP-0B). W2-SUPP-1 to 4 may be built and reviewed before then, but each closes out only on top of W2-SUPP-0 (R9, ADR 0243's DESIGN3 note). No custody step runs before G0 passes. | the W2-SUPP-DESIGN3 commit |
| S1 | W2-SUPP-0 to 6 are reviewed and committed. The binding and selection allocation pins equal the v2 digest. `feeds_metadata_route` passes. | build |
| S2 | Authoring, then `lint` and `probe` rounds (at most 3 per set), each writing a receipt | W2-SUPP-6 |
| S3 | `ledger`, then `screen-inputs`, then `census`, then P1 | W2-SUPP-6, then P1 |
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
  allocation. **Resolved (W2-SUPP-0B):** the modules take the census from
  the bound allocation, the cell record reader binds it to allocation v2's
  pinned digest, and the rerun spec's "Planned", `census`, `verdict` and
  feasibility-refusal texts now name the bound allocation's census.
- **Clean binding versus the code (W2-SUPP-DESIGN3).** These spec texts
  assumed that a `feeds` or `mailbox` record could be body-materializable,
  and that a `mailbox` record could be a `public-dev` metadata record:
  - DESIGN1's "Clean binding";
  - brief rule 4;
  - G0 item 2;
  - `clean_scope`;
  - ADR 0242 decision 2's "binding-cleanliness flags".

  The code refuses every `feeds` and `mailbox` body by alias, and resolves
  `mailbox` to `private-memory` (G0 item 2). A slot-10 draft that added a
  `mailbox` record could never pass `clean_scope`.
- **cal-23's scope.** The DESIGN2 brief made cal-23 slot 10's scope template.
  Its scope is `core` plus `companion`, which is not a metadata scope. The
  scope template is now cal-16/17.
- **Ledger order.** "Inventory, ledger and census" said "base ledger order
  … A before B". `read_pending_ledger` sorts, and the ledger is keyed by
  commitment, so there is no order to choose.
- **The base case file.** The schema of the first council's case file is not
  in the repository. Only its digest, `BASE_COUNCIL_CASES_SHA256`
  (`sha256:3a80ed95…`), is. The supplement case file therefore has its own
  schema, and the base file is hashed, never parsed.
- **Approval commit and tree.** ADR 0242 decision 6 says every approval
  record names its commit and tree. `cloe-w2-custody-approval-v1` has no
  such field. R7 records them in the pin commits and the run record.
- **G0 item 6 and W2-SUPP-1.** ADR 0243's Status and the DESIGN2 run
  order held every W2-SUPP build phase until G0 item 6 is "yes". The
  repository records no answer, yet W2-SUPP-1 has been dispatched. R9 and
  ADR 0243's DESIGN3 note narrow the hold, under the prompter's delegated
  authority: W2-SUPP-1 to 4 may build, and only their closeouts wait,
  behind W2-SUPP-0. Open question 10 itself is unchanged.
  **Status (W2-SUPP-0B):** G0 item 6 is now "yes"; the maintainer ratified allocation v2 on 2026-12-13, and the prompter recorded the answer outside the repository.
- **Base attestation.** DESIGN1's carried check needed attempt 2's
  attestation statuses, but named no pin for them. `BASE_SOURCE_ATTESTATION_SHA256`
  now fills that gap ("Compose").
- **Probe-receipt ownership (W2-SUPP-2B; resolved in W2-SUPP-12, see "Two
  receipt implementations").** The build table gave
  `probe_tool_files()`, `probe_tool_sha256()` and the receipt reader to
  W2-SUPP-1, and the writer to W2-SUPP-2. W2-SUPP-1 had not landed when
  W2-SUPP-2B finished the probe, so one module,
  `retrieval_evaluation_w2_replacement_receipt`, now owns the format, the
  writer's bytes, the reader and the tool digest. If W2-SUPP-1 has added its
  own `probe_tool_files()` by merge time, keep exactly one owner and delete
  the other; the recipe is identical, so the digest does not change.
- **Probe catalog order and drift sentinel (W2-SUPP-2B).** `probe.catalog`
  now calls `consumed_exclusions` before `projection_receipt`, as
  `cohort.chain` does. A unit test pins `chain`'s calls and check codes in
  evaluation order and requires the probe's copy to repeat the kept ones
  event for event. Its one named normalization is `cohort._json` to
  `strict_json` (the same call at the same bound).
- **Echo and cal-02/03.** The DESIGN2 brief gave cal-01/02/03 as slot 4's
  template without narrowing their question forms. Brief rule 5 rejects
  cal-02's and cal-03's forms. The slot 4 brief now says so.
- **Whole-record gold versus the row contract (W2-SUPP-1B).** Slot 10's
  brief and `feeds_gold` require a gold whose `start_line` and `end_line`
  are null. The confirmed row contract
  (`retrieval_evaluation_w2_cohort_rows._gold`) required integer lines, so
  no slot-10 draft could pass `lint`'s `shape` check. `_span`, the rerun
  spec's gold matching and `GoldTarget` already accept null lines.
  **Ratified (prompter ruling D1, W2-SUPP-12).** No DESIGN3 ruling covered
  this, so W2-SUPP-1B implemented it pending ratification, and ruling D1
  now ratifies it. The row contract also accepts the lines as a null pair,
  never half null (`w2_catalog:row_type`). This widens the
  prompter-confirmed row contract, which is also the R2 catalog's: a
  slot-10 row with a whole-record gold passes `map_task` and
  `catalog_bytes`. Integer-line rows read exactly as before. A
  `native_direct_handoff` row with a null-line gold is refused with
  `w2_catalog:handoff_locator`.
- **Two receipt implementations (W2-SUPP-12).** W2-SUPP-1 and W2-SUPP-2B
  were built in parallel from W2-SUPP-0B. Each created
  `retrieval_evaluation_w2_replacement_receipt` and its unit test.
  W2-SUPP-1's version was a reader only (`read_probe_receipts`), with a
  file-name binding, a closed query-path vocabulary and a slot-order check
  on retained cohort rows. W2-SUPP-2B's held the writer, the `final_receipt`
  and `check_finals` API, the parameterized tool digest and checks that
  the three draft commitments are distinct and outside the cohort.
  W2-SUPP-12 keeps W2-SUPP-2B's API and folds in W2-SUPP-1's stronger checks
  (`read_receipt` now takes the file name). It removes
  `read_probe_receipts`, and both test suites' cases run against the one
  module. The module and its test belong to the W2-SUPP-2B closure and
  retention entries, the only registry place each path appears. The
  W2-SUPP-1 retention groups keep their other members.
- **Second-round referee (W2-SUPP-3).** ADR 0242 decision 3's review rule
  (which amends ADR 0239 rule 4) sends every second-round pair that involves
  a retained candidate to the maintainer. Its reason is that the prompter
  can link the nine retained attempt-1 cohort cases to their outcomes, and
  an internal overlap would make such a case ineligible. The prompter's
  ruling for W2-SUPP-3 has the prompter referee every second-round pair and
  refer only pairs with a residual of 5 % or more to the maintainer. This
  spec now follows the ruling ("Supplement council"). The ADR is not edited
  here, because W2-SUPP-3's scope is the tools, tests, runbook and W2 specs.
  **Status (W2-SUPP-4):** ADR 0242 now carries that status note. A docs phase
  must still settle
  open question 2 and custody record v3's `maintainer` exposure role (now
  needed only when a pair is referred). The code does not enforce routing:
  the intake reads all four bases either way. The ADR's reason is recorded
  under "This spec would be wrong if". **Status (W2-SUPP-5):** settled by
  prompter ruling (d). The `maintainer` role is recorded if and only if the
  composed disposition has a maintainer basis, and ADR 0242 records the
  ruling.
- **Two draft-set file formats (W2-SUPP-12; resolved in W2-SUPP-3 by
  prompter ruling (d)).** `lint` and `ledger`
  read a draft set as the inventory schema
  (`cloe-w2-matched-author-candidates-v1`, `{schema, candidates}`), and
  `probe` reads `cloe-w2-replacement-draft-set-v1` (`{schema, set, drafts}`,
  which also binds the set label in the document). The custodian therefore
  writes the same three rows in two envelopes. Any mismatch is caught at
  `ledger`, because the final receipt's commitments must equal the
  commitments of the set `ledger` is given. W2-SUPP-12 leaves both formats
  unchanged, because unifying them would change the runbook's probe input
  and drop or move the in-document set binding. That is a prompter
  decision. **Resolved (W2-SUPP-3):** the prompter chose the probe's format.
  `lint` and `ledger` now read `cloe-w2-replacement-draft-set-v1` under the
  set label of the option that names the file, and the inventory-envelope
  reader is removed ("Probe", Draft-set format).

- **Test-support copies of the P1 and P2 pins (W2-SUPP-4).** "Inventory,
  ledger and census", "Compose" and the P1 build row say the pin commits also
  set "their test-support copies". No such literals exist: test support
  reads the pins from the tool modules or sets generated values. W2-SUPP-4
  instead adds one pin-state unit test, the only test a pin commit edits
  (runbook, P1 and P2).
- **S4 cannot run `intake` (W2-SUPP-4).** The run-order row for S4 says
  "intake and attestation on the real inputs". The council intake needs a
  council disposition, which exists only after S5's `compose`. S4 is
  therefore the attestation CLI and `precheck`; the intake runs at S6 on the
  composed disposition.
- **"`added` lies inside the inventory" (W2-SUPP-4).** Custody record v3's
  reader receives digests only, so it cannot check this. The sealer checks it
  instead: `added` comes from the new pending ledger, whose inventory digest
  the construction section binds.
- **Attempt 2's stop literal (W2-SUPP-4).** The W2-SUPP-4 phase prompt calls
  attempt 2 "stopped_before_seal, w2_selection:unfilled_slot". This spec and
  ADR 0242 decision 4 name the disposition `terminal_stopped_pre_seal`. The
  build keeps that literal and adds the stop code as `stop_code`. The record
  shape becomes irreversible at R5, so the prompter should confirm both
  before then. **Resolved (W2-SUPP-5, prompter ruling (b)):** the literal
  and the stop code stay. The row's `terminal_stopped_pre_seal` is the
  custody vocabulary, and the result record's `outcome: stopped_before_seal`
  is the custodian's prose label. The row adds `stop_step`.
- **Two prompter reviews, one file (W2-SUPP-4 closeout; resolved in
  W2-SUPP-5 by prompter ruling (a)).** Neither
  the sealer nor the v3 reader requires `supplement.prompter_review_sha256`
  to differ from `council.prompter_review_sha256`, so one file is accepted
  for both. This spec does not say whether they must be separate documents.
  The prompter should rule before R0. If they must differ, a distinctness
  check in the sealer and the reader is a small code change that must land
  before the freeze. **Resolved (W2-SUPP-5):** they must differ. Both now
  refuse a reused review (`*:prompter_review_reused`).

- **Uniform pair value (W2-SUPP-6).** W2-SUPP-1 to W2-SUPP-5 required
  every value in the base pending ledger's `historic_pairs` and
  `internal_pairs` to be the same value (`w2_replacement:ledger_values`),
  and `ledger` gave every new pair that one value. The custodian found at S2
  that the real attempt-2 base ledger does not meet this. Aggregate facts
  only: 1,140 pair values, all with the same four keys; `paraphrase` and
  `equivalent_gold` are all `"pending"`; `normalized_intent_exact` is all
  false; `token_similarity_per_mille` varies by pair. The generated test
  world used one constant value, so the tests never caught the defect. It
  blocked `lint` and `ledger`, which both read the base. **Resolved
  (W2-SUPP-6, prompter ruling):** `read_base` recomputes every base value
  from the base inventory and the history's catalog questions. `ledger`
  keeps carried values byte for byte and computes every new value. The
  generated world now writes varying values with an independent copy of the
  host comparison. `lint` and `ledger` gain `--history` and `--catalog`.

## This spec would be wrong if

- **Something leaks to authors.**
  - The kit, brief or check names let an author infer case text, an
    outcome, or which retained case sits in which slot.
  - A draft passes `echo` while still being easier than its calibration
    case. For example, its question gives away the gold location without
    quoting a query or a gold path.
- **The checks miss real failures.**
  - The probe and the custody chain diverge in any function listed under
    "Probe".
  - The `w2probe_*` teardown leaves a database or root behind.
  - A mixed A/B cohort fails at R4b where both sets passed the probe. That
    includes a cohort that exceeds the 2 MiB `source_bytes` limit, which
    `overlay` does not check.
  - `lint`'s `metadata_binding` disagrees with the setup's view, or
    `overlay` disagrees with `_documents`.
  - `cross_source`'s patterns accept something that is not a definition, or
    miss the template's own form.
  - `ledger` accepts a draft whose final probe receipt is not `feasible`.
  - `ledger` accepts a final probe receipt whose step 4b record is
    `infeasible`, or whose census is not the allocation's (ruling F3).
  - The receipt's `census` and `verdict` disagree with the step 4b record
    the probe classified.
  - `ledger` writes an inventory whose order is not I4's, because the
    placement and both order checks share one mistake.
  - A council case view marks a source `eligible` differently from the
    screen inputs for the same record. `body_eligible` has no
    generated-path term. `_new_case` marks a generated-path record
    ineligible before it calls the predicate, and `candidate_view` calls
    the predicate directly. The two therefore agree only while no
    inventory row carries a generated path: `ledger` refuses such drafts
    (`w2_replacement:generated`), and the `candidate_bodies` read-back
    holds retained rows to the attestation's rule (W2-SUPP-12 work review).
- **The historical index is wrong.**
  - It maps a commitment to the wrong task while the gold sets still agree,
    and the pair-level record is relied on beyond eligibility and counts.
  - A historical question in the base case file differs from its catalog
    `question` string, even by whitespace, while the custodian confirms G0
    item 7. Then the derivation by question text can pick the wrong task or
    none. For the 22 tasks that share a gold set, the gold check cannot
    catch this.
- **The base attestation is wrong.** `BASE_SOURCE_ATTESTATION_SHA256` is
  not the digest that attempt 2's `intake` approved, or that attestation's
  carried statuses differ from what attempt 2's council saw.
- **Slot 10 is not covered.** A feeds-only slot-10 draft passes the probe
  but misses `NATIVE-05` or graph-04 at R4b.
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
  Or the composed disposition passes `compose`'s read-back but not the
  intake at S6.
- **A draft's routes are misattributed.** `ledger` accepts a final set
  where some draft's record routes are not exactly its slot's six planned
  routes, or the probe's task order stops matching slot order, so that
  `classify`'s ownership rule refuses a sound record.
- **The second-round ruling is unsafe.** The prompter's refereeing of
  pairs that involve a retained candidate lets knowledge of attempt-1
  outcomes change an eligibility, which is the risk ADR 0242 decision 3's
  review rule was written to prevent.
- **The council record misstates a route.**
  - A maintainer or referral decision is recorded under
    `round2+prompter`.
  - Custody `council` differs from the base council's pinned values.
- **Graph-04 is not reached.** A slot 10 draft passes `lint` and the
  probe's native check but fails graph-04 at R4b.
- **The base pair values are not what the repository recomputes
  (W2-SUPP-6).** The base ledger's historical keys are not the case pins of
  the history's catalog tasks, or the host tool's comparison differs from
  the copy in `retrieval_evaluation_w2_replacement_comparison`. The first
  refuses `w2_replacement:ledger_catalog` at S2 `lint`, and the second
  refuses `w2_replacement:ledger_values`. Neither is checked on real data
  in the repository; S2 `lint` is the first check. `tokens` also depends
  on the interpreter's Unicode tables (NFKC and casefold), so a
  `ledger_values` refusal can come from a Unicode-version difference
  between the host tool's Python and the repository's, not only from a
  different comparison.
- **The council shows a different historical question (W2-SUPP-6, open).**
  The pool maps a historical commitment to its catalog task by case pin.
  `council-cases` maps it through the custodian's historical index. Nothing
  requires the two to agree on real data; only the generated world tests
  that they do. If they disagree, the council would judge a historical
  question other than the one that produced the pair value. This is
  deferred to the prompter; it is not checked in the repository.
- **A W5 pin was touched.** A W2-SUPP phase must edit a W5-pinned file,
  `src/main` or `pyproject.toml`.
- **Re-ranking is misread.** A reader treats re-ranked attempt-1 cases as
  fresh evidence. `reranked_from_attempt_1` exists to prevent this.
- **The two prompter reviews are one review (W2-SUPP-5).** The supplement
  prompter review repeats the base council's review in different bytes, so
  the digest check passes while the supplement pairs were never reviewed on
  their own. The check proves different files, not different reviews.
- **Maintainer exposure is misstated (W2-SUPP-5).** The maintainer saw a case
  view while the composed disposition has no maintainer basis, for example
  a consulted but unrecorded referral. Or a maintainer basis is recorded on
  a pair the maintainer never reviewed. Custody v3 then omits a real
  exposure or records a false one.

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

   **Resolved (W2-SUPP-5, prompter ruling (d)).** Custody v3 records a
   `maintainer` exposure role if and only if the composed disposition's
   `round2+maintainer` or `referred+maintainer` count, carried plus judged,
   is above 0. The sealer and the reader both enforce the "if and only if".
   Since W2-SUPP-3 the prompter referees second-round pairs, so the role
   appears only when a pair goes to the maintainer.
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

    **Answered (W2-SUPP-0B): yes.** The maintainer ratified allocation v2 on
    2026-12-13, and the prompter recorded the answer outside the repository
    (G0 item 6).
11. **Slot 10 template exception.** AB has no positive-gold calibration
    case, so slot 10 fails G0 item 1 (c). This has been so since allocation
    v1. Should G0 accept slot 10 on (a) and (b) alone? The recommendation is
    yes, and also to add to slot 10's brief that its gold record must be
    added or changed by the generation-2 overlay, which is AB's own
    property. That addition is a brief change, and it needs the same
    ratification. Under W2-SUPP-DESIGN3, lint checks it as part of
    `feeds_gold`.

    Ratify also the brief's template references for slot 10, as W2-SUPP-DESIGN3
    corrected them:
    - cal-16, cal-17 and cal-23 for the route;
    - cal-16/17 for the scope (`feeds` only) and for brief rule 2;
    - the lowest echo of the three, which is 1, for `echo`.

    **Answered (W2-SUPP-12): ratified.** The maintainer ratified open
    question 11 as a whole on 2026-12-13: G0 accepts slot 10 on (a) and (b),
    the generation clause stays in slot 10's brief and in `feeds_gold`, and
    the template references above stand.
