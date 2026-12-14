# ADR 0242: W2 supplement: replacement candidates and attempt 3

## Status

Accepted on 2026-12-13 by the CLOE v0.1.0 prompter, who holds the
maintainer's delegated gate authority, as the decision of approved phase
CLOE-RC010-W2-SUPPLEMENT-DESIGN1, subject to that phase's final review. It
implements the maintainer's decision of 2026-12-13: "Author new W2 cases".

For the supplement and attempt `rc010-w2-heldout-3` only, this ADR amends:

- [ADR 0239](0239-w2-council-overlap-review.md) rule 4: who reviews
  second-round pairs that involve a retained candidate;
- [ADR 0240](0240-w2-successor-build-custody-and-binding.md) decision 3: who
  approves custody steps;
- [ADR 0241](0241-w2-rerun-cell-feasibility-and-reachability.md) decision 5:
  custody record, `prior_attempts`, `outcome_exposure` and the one-use rule.

The following are unchanged:

- from [ADR 0237](0237-w2-matched-successor-study-binding.md): the criteria,
  allocation, floors, schedule, scorecard rules and fixed-denominator
  diagnostic;
- from ADRs 0238 and 0239: the eligibility rules and the council thresholds;
- from ADR 0241: step 4b, attribution, reachability, selection v2 and the
  iteration cap.

The build and run are specified in
[the W2 supplement spec](../../../specs/cloe-w2-supplement-v1.md).

**Amended by [ADR 0243](0243-w2-allocation-v2-slot-1-4-family-swap.md).**
Attempt 3 uses allocation v2, in which slots 1 and 4 swap families:

- **Slot 1** is now `cross_source_shell_nix_investigation` on
  `body_literal`.
- **Slot 4** is now `exact_symbol_and_partial_name` on
  `metadata_navigation`.

ADR 0243 therefore supersedes, for attempt 3, the following parts of this
ADR:

- the allocation entry in the "unchanged" list above;
- Context fact 3's open point;
- decision 2's slot 1 and slot 4 constraints, so that slot 1 has
  shell or nix golds and slot 4's direct-role constraint now matches its
  family;
- the allocation reused in decision 5;
- the rejected alternative on changing the allocation;
- the "would be wrong if" item on slot templates.

**Amended by the W2-SUPP-DESIGN3 build-phase rulings** (the supplement spec,
"Build-phase rulings (W2-SUPP-DESIGN3)"). They were accepted by the prompter
under the same delegated authority, as the decision of approved phase
CLOE-RC010-W2-SUPPLEMENT-DESIGN3, subject to that phase's final review. For
attempt 3 they change this ADR as follows:

- **Context fact 1.** Its last bullet, that one body-materializable file in a
  selected binding flips the route, holds for `core` and `companion` only.
  - `evaluate_artifact_pre_open` refuses every `feeds` and `mailbox` body by
    alias, so no record in either binding is ever body-materializable.
  - `mailbox` resolves to `private-memory`, so a `mailbox` entry is never
    `stored_metadata`.
- **Context fact 4.** The missing producers of the case file and label map
  are now specified: `council-cases`, the verifier `label-map`, and the
  supplement pairs file that `compose` reads.
- **Decision 2.**
  - Authors no longer receive binding-cleanliness flags. They carried no
    information, because every binding was always clean.
  - Slot 10's scope is exactly `feeds`, following cal-16/17. Slot 1's
    constraint was already superseded by ADR 0243.
  - "No body-materializable record in `feeds` or `mailbox`" becomes a scope
    rule: every record a draft adds lies in one of its selected bindings, so
    no draft adds a `mailbox` record.
  - `echo` is defined as a number, with a threshold of 1 for every slot.
- **Decision 6.** For the steps before R0, there are no new
  `cloe-w2-custody-approval-v1` records. The approvals are these:
  - the probe receipts, which `ledger` requires;
  - the P1 and P2 pin commits, whose messages name the step, the build commit
    and tree, and every digest.

  "Every approval record names its commit and tree" is met in those commit
  messages and in the custodian's run record. The v1 record has no field
  for them, and it is unchanged.
- **Decision 3 (carried statuses).** `compose` checks the carried pairs
  against attempt 2's attestation, read as a file and not rebuilt. It is
  authenticated by `BASE_SOURCE_ATTESTATION_SHA256`, pinned at P1 from
  attempt 2's `intake` approval record.
- **"Would be wrong if", slot template item.** For slot 10 it reads: "cannot
  reach graph-04 with `feeds` metadata golds alone".

**Status note (W2-SUPP-4).** Recorded by the prompter under the same
delegated authority, for attempt 3:

- **Decision 3's review rule is superseded.** The rule that the maintainer
  judges every second-round pair that involves a retained candidate (which
  amended ADR 0239 rule 4) no longer applies. Under the prompter's
  W2-SUPP-3 ruling, the prompter referees every second-round pair
  (`round2+prompter`). Only a pair whose residual uncertainty is 5 % or more
  goes to the maintainer (`referred+maintainer`), with no marker of cohort
  membership or outcome. `round2+maintainer` stays one of the four bases the
  intake reads, but no pair is expected to carry it. Custody record v3
  counts both maintainer bases by `basis`, and its `maintainer` referee
  party, with the maintainer's review digest, is required exactly when a
  judged pair carries one (superseded by the W2-SUPP-5 note: any pair of the
  composed disposition, carried or judged). The reason decision 3 gave (the
  prompter can link the nine retained attempt-1 cohort cases to their
  outcomes) is kept under the spec's "This spec would be wrong if".
- **Allocation v2 replaced v1.** [ADR 0243](0243-w2-allocation-v2-slot-1-4-family-swap.md)
  replaced allocation v1 with allocation v2 for attempt 3. ADR 0243 is
  Accepted: the maintainer ratified allocation v2 on 2026-12-13.
- **As built.** Decision 4's attempt-2 `prior_attempts` row also carries
  `stop_code: w2_selection:unfilled_slot`, the code attempt 2 stopped on
  (W2 supplement spec, "As built (W2-SUPP-4)").

**Status note (W2-SUPP-5).** Recorded by the prompter under the same
delegated authority, ruling on W2-SUPP-4's open items:

- **Open question 2 is resolved.** Custody record v3 records the
  `maintainer` exposure role (kind `referee`), and the maintainer's review
  digest, if and only if the composed disposition's `round2+maintainer` or
  `referred+maintainer` count is above 0. The count covers carried and
  judged pairs. The sealer (`w2_seal:maintainer`) and the custody reader
  (`matched_custody:maintainer_review`, `matched_custody:maintainer`) both
  enforce the "if and only if". This replaces the W2-SUPP-4 note's "judged
  pair" wording and settles decision 4's "if any pair went to the
  maintainer".
- **Two prompter reviews.** The supplement prompter review is a new
  document. It may not have the base council's prompter review digest
  (`w2_seal:prompter_review_reused`, `matched_custody:prompter_review_reused`).
- **Attempt 2's row.** Decision 4's `terminal_stopped_pre_seal` and
  `stop_code: w2_selection:unfilled_slot` stay. The row adds
  `stop_step: R2.3 (select, iteration 3)`. `terminal_stopped_pre_seal` is
  the custody vocabulary. The retained result record's `outcome:
  stopped_before_seal` is the custodian's prose label for the same stop.
- **Retained result files.** The runbook's R5 step names the attempt-1
  disposition and attempt-2 result files the custodian supplies, with their
  digests (W2 supplement spec, "As built (W2-SUPP-5)").

## Context

Attempt `rc010-w2-heldout-2` ran on frozen candidate `cc81f406`.

- **R1 and R2.1 reproduced attempt 1.** That covers 23 eligible of 24
  candidates and 1,140 pairs. The only difference was the attestation tool
  digest, which changed because of a comment-only edit in `5db3d778`, and
  it was ruled explained.
- **Iterations 1 and 2 were both `infeasible`, with the same census:**

  | Field | Count |
  |---|---|
  | planned | 45 |
  | planned_feasible | 43 |
  | routes | 72 |
  | baseline_unreachable_gold | 4 |
  | nonbaseline | 0 |
  | unplanned_unreachable | 13 |
  | unattributed | 0 |

- **Cumulative exclusions are 6:** `pinned_mismatch` 4 and
  `gold_reachability` 2.
- **R2.3 refused** with `w2_selection:unfilled_slot`. Nothing was sealed,
  ranked or graded.
- **The failing positions.** The same three catalog positions failed in both
  iterations, so both candidates of three allocation slots failed in the
  same way:

  | Slot | Generation | Floor | Failure |
  |---|---|---|---|
  | 1 | 1 | `QUAL-V2-NATIVE_TOOLS_BASELINE-05` | Native reports `captured_text`, not the pinned `stored_metadata` |
  | 10 | 2 | `QUAL-V2-NATIVE_TOOLS_BASELINE-05` | Same as slot 1 |
  | 4 | 1 | `QUAL-V2-CURRENT_GRAPH_BASELINE-{SQLITE,POSTGRESQL}-05` (`ranked_discovery`) | Every gold is `not_returnable` on both graph backends |

  The six excluded candidates are exactly the A and B candidates of these
  three slots. Slots 1 and 10 also plan
  `QUAL-V2-CURRENT_GRAPH_BASELINE-{SQLITE,POSTGRESQL}-04`
  (`observation_substring_search`, `stored_metadata`). A replacement must
  reach that cell too, and moving golds onto `feeds` or `mailbox` metadata
  records changes how it is reached.

Source inspection at `cc81f406` gives the following facts.

1. **Native surface.** A real catalog task has a null prefix
   (`retrieval_evaluation_w2_cohort_tasks.py`). Its native scope is
   therefore every merged-tree file in its selected bindings. The view in
   `retrieval_evaluation_views.py` treats entries as follows:
   - a body-materializable entry (`_can_materialize_raw_body`) is
     `captured_text`;
   - a `feeds` or `mailbox` entry that is not body-materializable is
     `stored_metadata`, but only if it is `public-dev` with non-empty
     extracted metadata;
   - any other entry is skipped.

   The adapter in `retrieval_evaluation_native.py` reports
   `stored_metadata` only if every scoped view path is `stored_metadata`.
   One body-materializable file in a selected binding, from any selected
   candidate, flips the route.
2. **Graph navigation.** It returns only direct-role evidence: Python
   definitions, and Markdown document, heading, ADR and skill nodes. With
   one selected binding, single-binding admission also applies. This is in
   the rerun spec, "Returnability per (arm, query path)". A gold in a shell
   or nix file is never returnable on `ranked_discovery`. Slot 4 also plans
   `NATIVE_TOOLS_BASELINE-07`, `CAPTURED_PROJECTION_REFERENCE-*-07` and
   `POSTGRES_NATIVE_FTS-POSTGRESQL-08`, all of which are `captured_text`.
3. **Calibration shows that the cells can be reached.** The committed
   criteria bind `NATIVE_TOOLS_BASELINE-05` to `cal-16` and `cal-17`, and
   `CURRENT_GRAPH_BASELINE-*-05` to `cal-01`, `cal-02`, `cal-03` and
   `cal-13`. Each of these reached its cell at recall 1.0. Whether each
   slot's family template is one of those cases is held by the custodian,
   not by this design.
4. **The pool's identity is code.** These values are constants:
   - the pending ledger, disposition and council digests;
   - `COUNCIL_COUNTS`;
   - `BODY_SCREEN_PAIRS = 825`, a census that depends on the data.

   They live in `retrieval_evaluation_w2_source_attestation.py`,
   `retrieval_evaluation_matched_custody.py` and
   `retrieval_evaluation_w2_council_intake.py`, with copies in test support.
   Three more limits follow from the code:
   - `pair_id` hashes the ledger digest, so every pair ID changes with a
     new ledger;
   - custody record v2 admits exactly one `prior_attempts` row;
   - the exclusions reader refuses commitments that are not in the
     inventory.

   No in-tree tool produces the pending ledger, the body-screen inputs, the
   council case file or the label map.
5. **Outcome exposure is public.** The committed Context of ADR 0241 states
   attempt-1 row identifiers, statuses, counts and one mean. Every reader of
   the repository is therefore outcome-exposed at row level. That includes
   this design's own roles.

## Decision

1. **Pool shape: replace in place.**
   - **The swap.** Withdraw the six excluded candidates and author exactly
     six new ones, an A and a B for each of slots 1, 4 and 10.
   - **Everything else stays.** The 18 retained inventory rows stay
     byte-identical. That includes the one candidate that is
     overlap-ineligible, because its slot is feasible.
   - **Unchanged tool shape.** `CANDIDATES`, `CALIBRATION`,
     `EXPOSED_HELDOUT`, `PAIRS`, `HISTORICAL`, the history, protocol,
     allocation, criteria, `SLOTS`, selection v2, step 4b and binding v3's
     document set.
   - **Code must still change**, because of Context fact 4:
     - **New modules.** New `tools/retrieval_evaluation_w2_replacement*.py`
       modules hold the in-tree producers and checks: `ledger`, `census`,
       `screen-inputs`, `council-cases`, `label-map`, `compose`, `lint` and
       `probe`.
     - **Intake and seal.** `retrieval_evaluation_w2_council_intake.py`
       accepts two new `basis` values. `retrieval_evaluation_w2_seal_records.py`
       takes the base disposition as an input and counts `referred`.
       Decision 3 has the details.
     - **Custody record v3.** It adds a `supplement` section, two
       `prior_attempts` rows and extended exposure. New seals refuse v2.
     - **Two pin commits.** P1 pins the ledger and `BODY_SCREEN_PAIRS`. P2
       pins the composed disposition, the council cases and the supplement
       council values.
     - **Runbook.** An attempt-3 section.
   - **Files that stay untouched:**
     - `src/main` and `pyproject.toml`;
     - every file pinned by `tools/w5_native_qualification_host_closure.json`
       or `tools/w5_role_sources/source-map-v1.json`, including
       `retrieval_supplement_primitives.py`, `retrieval_evaluation_native.py`
       and `retrieval_evaluation_views.py`.
   - **The frozen candidate moves past `cc81f406`** (decision 5).

2. **Authoring.**
   - **Who authors.**
     - An APGR dispatch, `cloe-rc010-w2-supplement-author`, writes the A
       drafts.
     - A separate direct-author run writes the B drafts.
     - Each side has its own work review, and the two sides share no party.

     Splitting the A and B sides stops one shared misreading from sinking a
     slot again.
   - **Isolation.** Authors work in a new supplement dossier with no
     repository checkout. They receive only these inputs:
     - the brief;
     - the slot rows;
     - the criteria cells;
     - the custodian's calibration-family kit;
     - the binding-cleanliness flags (spec).

     They never see an inventory row, any retained or withdrawn case text,
     council material, or any attempt result. A run that cannot be shown to
     be isolated is outcome-exposed, and its drafts are withdrawn before
     lint.
   - **Constraints.** These are structural only (spec, "Authoring brief"):
     - **Slots 1 and 10.** A scope of only `feeds` and/or `mailbox`, with no
       body-materializable record, and golds on metadata records that are
       also returnable on the graph `observation_substring_search` path
       (graph-04).
     - **Slot 4.** Golds on direct-role Python or Markdown nodes in body
       bindings.
     - **Every draft.** The family template with disjoint symbols, files and
       gold regions (ADR 0239 rule 5). No body-materializable record in
       `feeds` or `mailbox`, and no echo of a gold beyond what the template
       does.
   - **Feasibility before handoff.** The custodian runs both checks, and
     authors never touch data:
     - `lint` is static;
     - `probe` runs the step 4b core on unsealed custodian data. It covers
       each draft set together with the retained candidates that attempt 2
       selected for the other nine slots.

     Authors get each draft's verdict and its failing check names only. Each
     set gets at most three rounds.

3. **Screening and council.**
   - **Attestation.** The in-tree attestation recomputes all 1,140 pairs.
     `compose` requires each of the 801 retained pairs to keep its attempt-2
     `exact`, `near_source` and `basis`. The 801 are 648 retained against
     historical and 153 retained against retained.
   - **Council.** It judges only the 339 new pairs:

     | Pairs | Count |
     |---|---|
     | New against historical | 216 |
     | New against retained | 108 |
     | New against new | 15 |

     It uses ADR 0239's members, effort, instructions and thresholds. A pair
     settles only when all three members judge it distinct on both
     questions with confidence of at least 0.95 (ADR 0239 rule 2). Every
     other pair goes to a second round, and a residual of 5 % or more is
     referred. The 801 carried verdicts keep `kind`, commitments, `final`
     and `basis`. Their `pair_id` and labels are re-derived under the new
     ledger.
   - **Recording.** Each new route has its own `basis` value:
     - `round2+maintainer` for a second-round pair the maintainer decides;
     - `referred+maintainer` for a referral.

     The intake reader accepts both. The base disposition becomes a seal
     input, so custody `council` keeps the base counts. The supplement
     counts come from the composed disposition's judged rows, and `referred`
     is counted, not fixed at 0 (spec, "Compose").
   - **Attempt 1's twelve ranked cases stay candidates.** They do not become
     historical or exposed. In ADRs 0237 and 0238, exposure means a party
     that tunes retrieval saw a case. Row-level outcomes are public (Context
     fact 5), but no party tunes retrieval:
     - `git diff` shows no `src/main` or `pyproject.toml` change since
       `b267ceb2`, and R0 re-checks that;
     - the product stays frozen through R9.

     Making them historical would change `EXPOSED_HELDOUT`, `HISTORICAL` and
     `PAIRS`, and would need 15 new cases instead of 6. That adds exposure
     without removing a tuning risk. The three withdrawn ones get `lint`
     identity checks only.
   - **Review rule (amends ADR 0239 rule 4).** Every second-round pair that
     involves a retained candidate goes to the maintainer. The maintainer is
     given no marker of cohort membership or outcome. The prompter can link
     the nine retained attempt-1 cohort cases to their outcomes, and an
     internal overlap would make such a case ineligible. Routing every
     retained pair, rather than only the nine, reveals no cohort membership.
     Other second-round pairs stay with the prompter.
   - **Eligibility.** At least 12 eligible candidates, and at least one per
     slot, or W2 stops.

4. **Exposure (custody record v3).**
   - **`case_exposure`** adds:
     - the supplement A and B author runs and their reviews, which must be
       disjoint across sides;
     - the supplement council journals under the existing members;
     - `maintainer` (kind `referee`), if any pair went to the maintainer
       (made exact by the W2-SUPP-5 status note).
   - **`outcome_exposure`** keeps the custodian and the design roles of
     ADR 0241, and adds:
     - every run of this phase's design roles;
     - `repository_public: true`, which records Context fact 5.

     Every party has `tunes_retrieval: false`, and no author party may
     appear there. The flag holds for the maintainer referee as well. The
     maintainer can direct product changes, but none may land before R9.
     The maintainer's case view closes at R5 with all other case exposure
     (open question 2, resolved by the W2-SUPP-5 status note).
   - **`prior_attempts`** has two rows:
     - **Attempt 1:** `terminal_not_accepted_superseded`, with its binding
       and scorecard digests.
     - **Attempt 2:** `terminal_stopped_pre_seal`. It holds the digests of
       its result, its final cells record and its consumed exclusions, plus
       `iterations: 2`. It has no binding and no scorecard.
   - **`supplement`** records:
     - the base and new ledger and disposition digests;
     - the withdrawn and new commitments;
     - the carried and judged counts;
     - the council evidence;
     - the probe rounds;
     - the brief digest;
     - `reranked_from_attempt_1`: how many attempt-3 selected candidates
       attempt 1 also ranked.

     The scorecard reprints these counts.

5. **Attempt 3 (`rc010-w2-heldout-3`).**
   - **Order.**
     1. Preconditions G0.
     2. Build W2-SUPP-1 to 4.
     3. Author, `lint` and `probe`.
     4. P1 pins.
     5. Gate F intake.
     6. Supplement council and `compose`.
     7. P2 pins.
     8. R0 names one frozen candidate for W2, W4 and W5.
     9. R0b rehearsal.
     10. R1 to R9 as in attempt 2, with these differences:
         - R2.1 consumes the canonical empty exclusions. All six attempt-2
           exclusions were withdrawn.
         - There is no RD step and no attempt-1 digest equality check.
         - R5 seals custody record v3 in binding v3.
   - **What is reused.** The tools, protocol, allocation, criteria, history,
     the 18 rows with their statuses and verdicts, and the iteration and
     recovery rules.
   - **What is not reused.** Attempt 2's exclusions, roots and databases.
   - **W4 and W5.** Every W2-SUPP phase changes `tools/*.py`, so the W4
     setup rebind at `cc81f406` is stale and is recomputed at the new
     candidate. The W5 review pins are re-rendered there, and the census and
     source map are verified without `--write`. CI176 is not re-bound. If a
     W4 or W5 one-use step was spent on `cc81f406`, W2 stops rather than
     split the candidate.
   - **Stops.** Any stop rule in the spec ends W2 for a maintainer decision.
     Attempt 3 is one use: its result stands. An infeasible or unfilled
     attempt 3 allows none of the following under delegation:
     - an attempt 4;
     - further authoring;
     - any change to a floor, cell or allocation.

6. **Approvals (amends ADR 0240 decision 3 and ADR 0241 decision 5).**
   - **The prompter.** As custodian, the prompter approves every attempt-3
     step by digest, under the maintainer's delegation, as the phase scope
     directs.
   - **The maintainer keeps:**
     - council referrals (decision 3);
     - any decision after a stop.
   - **Recorded cost.** The custodian approves the custodian's own steps.
     Every approval record names its commit and tree.

## Consequences

- **The pool stays the same size, but the code moves.** Two pin commits
  and four build phases come before R0. The custody steps before R0 run on
  named build commits, not on the frozen candidate.
- **Attempt 3 re-ranks known cases.** It is expected to re-rank up to nine
  cases whose attempt-1 outcomes the custodian knows. The product is frozen,
  so those results should replicate. The gate's movement therefore rests
  mostly on the replacement slots. `reranked_from_attempt_1` discloses this
  but does not neutralize it.
- **The brief was designed with outcomes in view.** This design's roles had
  read ADR 0241's outcome material. The slot-4 constraint front-loads ADR
  0241 decision 3's baseline-reachability exclusion. It conditions GRAPH-05
  on returnable golds, in the conservative direction for product claims
  that ADR 0241 describes. It is stated in cells and evidence kinds, never
  in rankings.
- **Exposure grows.** It grows by two author sides, a second council pass
  over 339 pairs, and possibly the maintainer as referee.
- **The probe pre-runs much of the cohort.** It runs the pre-seal cell check
  on 9 of the 12 eventual cohort slots, with nonce queries only. It adds no
  ranking exposure.
- **Separation of duties weakens** for attempt 3 (decision 6).

## Rejected alternatives

- **Treat attempt 1's twelve cases as historical.** This changes
  `EXPOSED_HELDOUT`, `HISTORICAL` and `PAIRS` and needs at least 15 new
  cases, yet the product is frozen and so there is no tuning risk
  (decision 3).
- **Shrink the pool to 18 or let slots run with one candidate.** This
  changes `CANDIDATES` and `PAIRS` and leaves each slot one failure from
  `unfilled_slot`.
- **Re-judge all 1,140 pairs.** This puts 801 settled verdicts at risk of
  drift and adds exposure, for no benefit while the retained text is
  byte-identical.
- **A probe on generated data only.** It cannot reproduce how retained
  candidates' files change another task's scope, which is the slot 1 and
  10 mechanism. `lint` gives the static half.
- **Binding v4.** Binding v3's ten documents are unchanged, so only the
  custody record version moves.
- **Changing the cell, floor or allocation for slots 1, 4 or 10.** That is
  rejected for the same reasons as in ADR 0241.

## This decision would be wrong if

- **Something leaks to authors.** The brief, kit, lint or probe feedback
  carries an attempt outcome or any retained or withdrawn case text, or lets
  an author infer which slots or cases passed.
- **The wrong party authors or decides.** An outcome-exposed party authors
  or edits a draft, or the prompter decides a second-round pair that
  involves a retained candidate.
- **The constraints make cases easy.** They can be met only by cases easier
  than the family's calibration case, for example a question that names its
  gold.
- **A slot's template contradicts the brief.** This applies if either holds:
  - slot 4's family template has its positive golds outside direct-role
    Python or Markdown nodes;
  - slot 1's or slot 10's family template needs body bindings;
  - slot 1's or slot 10's family template cannot reach graph-04 with
    `feeds` or `mailbox` metadata golds alone.
- **The native surface has another cause.** Something other than body
  materializability, privacy or empty metadata decides a native surface.
- **The probe misses failures.** This applies if either holds:
  - the probe's code path differs from step 4b's;
  - a mixed A/B cohort fails where both probed sets passed and `lint` did
    not catch it.
- **A carried record changes.** A retained row, attestation status or
  carried verdict differs.
- **The council record misstates a route.** A maintainer or referral
  decision is recorded under a prompter `basis`, or custody `council` no
  longer equals the base council.
- **The frozen product is not frozen.** `src/main` or `pyproject.toml`
  changed since `b267ceb2`, or a party that tunes retrieval saw an attempt-1
  case. Then those cases must become historical.
- **Re-ranking known cases decides the gate.** A reader takes attempt 3's
  pass as independent of the nine re-ranked cases.
- **A one-use step was spent.** A W4 or W5 one-use step was spent on
  `cc81f406`.
- **A floor is relaxed.** A third infeasible result is used to relax a floor
  under delegation.
