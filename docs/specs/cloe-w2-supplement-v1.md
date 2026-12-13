# W2 supplement: replacement candidates and attempt 3

Status: accepted under
[ADR 0242](../adr/2026/12/0242-w2-supplement-authoring-and-attempt-3.md).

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
- the attempt-3 run order, stop rules and re-pins.

**Out of scope:**

- the criteria, allocation, floors, cells, required floors, schedule, cost
  rules, invariants and fixed-denominator diagnostic;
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

## Preconditions (G0)

The custodian answers each of the following yes or no, records the answer in
the approval record, and stops W2 on any "no":

1. **Slot templates.**
   - The family calibration case of slots 1 and 10 reaches
     `NATIVE_TOOLS_BASELINE-05` with only `feeds` and/or `mailbox` selected.
     The criteria name `cal-16` and `cal-17`.
   - The same family reaches `CURRENT_GRAPH_BASELINE-*-04`
     (`observation_substring_search`, `stored_metadata`) with only `feeds`
     and/or `mailbox` selected and its golds on metadata records.
   - The family calibration case of slot 4 has every positive gold on a
     direct-role Python or Markdown node. The criteria name `cal-01`,
     `cal-02`, `cal-03` and `cal-13`.
2. **Clean binding.** At least one of `feeds` and `mailbox` is clean.
3. **Kit.** The calibration-family kit holds no retained, withdrawn or
   attempt-1 case text.
4. **Council.** All three ADR 0239 council models are available at the same
   effort.
5. **One-use steps.** No W4 or W5 one-use step was spent on `cc81f406`.

## Authoring brief

**Inputs given to authors:**

- this section;
- allocation rows 1, 4 and 10;
- the criteria cells of their required floors;
- the calibration-family kit;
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

**Slots 1 and 10 (`NATIVE_TOOLS_BASELINE-05` and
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
- For slot 10, the gold exists in the generation-2 tree after the overlay.

**Slot 4 (`CURRENT_GRAPH_BASELINE-*-05`, `NATIVE_TOOLS_BASELINE-07`,
`CAPTURED_PROJECTION_REFERENCE-*-07` and
`POSTGRES_NATIVE_FTS-POSTGRESQL-08`):**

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
| `clean_scope` | Slots 1 and 10: every selected binding is clean and every added record there is a metadata record |
| `direct_role_gold` | Slot 4: the gold's file suffix and binding can carry a direct-role node. Returnability itself is the probe's check. |
| `echo` | Brief rule 5, against the family's calibration case |

## Probe

`probe` checks a draft set live, before handoff.

**Cohort.** It uses attempt 2's final selection for the nine other slots,
compared by commitment. The A set (or, separately, the B set) fills slots 1,
4 and 10.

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

**Why real data.** The slot 1 and 10 failure depends on files that other
candidates contribute to the merged tree. Generated filler cannot reproduce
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
| `supplement` (new) | `base_pending_ledger_sha256`, `base_disposition_sha256`, `withdrawn` (6 commitments), `added` (6), `carried` and `judged` counts, the supplement members' `journal_sha256`, `council_pairs_sha256`, `council_cases_sha256`, `instructions_sha256`, `prompter_review_sha256`, `maintainer_review_sha256` (or null), `probe_rounds` (A and B), `probe_lines_sha256`, `brief_sha256`, `reranked_from_attempt_1` |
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
  test support and the runbook;
- it uses generated fixtures only;
- it has scoped unit selectors;
- its common acceptance and retention are as in the rerun spec.

| Phase | Content |
|---|---|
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
| G0 | Preconditions | `cc81f406` |
| S1 | W2-SUPP-1 to 4 are reviewed and committed | build |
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
- **Compose changes something it should not.** It changes a carried `final`
  or `basis`, or the re-derived `pair_id` set differs from the new ledger's.
- **The council record misstates a route.**
  - A maintainer or referral decision is recorded under
    `round2+prompter`.
  - Custody `council` differs from the base council's pinned values.
- **Graph-04 is not reached.** A slot 1 or 10 draft passes `lint` and the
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
10. **Slot 4 template.** Slot 4's family is
    `cross_source_shell_nix_investigation`. If its calibration case's golds
    are not direct-role Python or Markdown nodes, G0 stops W2, and slot 4
    needs a maintainer decision.
