# ADR 0243: W2 allocation v2: swap the families of slots 1 and 4

## Status

Accepted. The maintainer ratified allocation v2 on 2026-12-13, answering
open question 10 of [the W2 supplement spec](../../../specs/cloe-w2-supplement-v1.md)
"yes" (recorded by the prompter outside the repository, W2-SUPP-0B; this
status line, W2-SUPP-4). The conditional hold below is discharged, and its
text is kept as history.

Accepted on 2026-12-13 by the CLOE v0.1.0 prompter, who holds the
maintainer's delegated gate authority, as the decision of approved phase
CLOE-RC010-W2-SUPPLEMENT-DESIGN2. It is subject to two things: that phase's
final review, and the ratification asked for in open question 10 of
[the W2 supplement spec](../../../specs/cloe-w2-supplement-v1.md). It
implements the maintainer's decision of 2026-12-13: "Change slot 4's plan".

*(Discharged on 2026-12-13.)* Until open question 10 is answered "yes", this ADR authorizes nothing
beyond its own record: W2-SUPP-0 and every later W2-SUPP step wait for that
answer (G0 item 6). If the answer is "no", W2 stops at G0 and this ADR is
superseded by whatever design phase the maintainer then approves.

For attempt `rc010-w2-heldout-3` only, this ADR amends:

- [ADR 0237](0237-w2-matched-successor-study-binding.md): the allocation is
  now [allocation v2](../../../specs/cloe-v010-w2-matched-allocation-v2.json);
- [ADR 0241](0241-w2-rerun-cell-feasibility-and-reachability.md) decision
  2: the fixed denominators of all seven changed targets (Decision 2 below),
  including 1 for NATIVE-05 and still 3 for each GRAPH-05, and its "never
  shrinks" statement, which now holds within an attempt only;
- [ADR 0242](0242-w2-supplement-authoring-and-attempt-3.md):
  - its "unchanged" list (the allocation);
  - Context fact 3's open point;
  - decision 2's slot 1 and slot 4 constraints;
  - decision 5's "what is reused" (allocation v2);
  - the rejected alternative "Changing the cell, floor or allocation for
    slots 1, 4 or 10";
  - the "would be wrong if" item "A slot's template contradicts the brief".

**Note (W2-SUPP-DESIGN3).** The build-phase rulings in the supplement spec
narrow slot 10 to a `feeds`-only scope, following cal-16/17. So
`NATIVE-05` and both -04 targets rest on one `feeds` metadata case. That is
the same kind of case as both `NATIVE-05` calibration members and two of
graph-04's three. No `mailbox` evidence enters any W2 floor.

The rulings also narrow this ADR's Status hold. The prompter made this
change under the same delegated authority that accepted this ADR, as the
decision of approved phase CLOE-RC010-W2-SUPPLEMENT-DESIGN3 (ruling R9):

- **May proceed.** W2-SUPP-1 to W2-SUPP-4 may be built and reviewed on
  generated fixtures before open question 10 is answered. Building
  authorizes no custody step, and none of these phases edits an allocation
  pin.
- **Still waits.** Each of those phases closes out only on top of
  W2-SUPP-0. W2-SUPP-0, build included, G0 and every custody step still
  wait for the answer (G0 item 6).
- **If the answer is "no".** No W2-SUPP-1 to 4 work is committed, and the
  design phase that follows decides what to keep.

Open question 10 and the decisions of this ADR are unchanged.

The following are unchanged:

- the criteria, cells and floors;
- the schedule and the scorecard rules;
- the definition of the fixed-denominator diagnostic;
- step 4b, selection v2, the iteration cap and the pool shape.

## Context

The prompter's G0 check found that slot 4 can never be filled:

- **Its golds are all shell or nix.** Slot 4's family is
  `cross_source_shell_nix_investigation` (XS). Its calibration golds are
  cal-09 (`module.nix`, `flake.nix`), cal-10 (`deploy.sh`), cal-11
  (`scripts/bootstrap.sh` line 7) and hold-04 (`scripts/bootstrap.sh`).
- **The graph cell can't return them.** Slot 4 plans
  `CURRENT_GRAPH_BASELINE-*-05` (`ranked_discovery`). On that path a shell or
  nix gold is never returnable (ADR 0242 fact 2).
- **G0 item 1 has a citation error.** It cites cal-01, 02, 03 and 13 as slot
  4's "family calibration", but those cases are `exact_symbol_and_partial_name`
  (ES) and `relevant_tests_for_behavior`.

All evidence below is public: calibration data, committed code, or attempt
2's pre-seal structural facts as recorded in ADR 0242. Attempt 1's graded
results are not used.

| # | Fact | Source |
|---|---|---|
| E1 | **Slot 4's cells.** Their calibration memberships are only cal-01/02/03 (ES) and cal-13. The cells are `-05` on both graph backends, `-07` on both projection backends, `NATIVE-07` and `FTS-08`. No XS case is a member of any of them. | criteria v2 `task_ids` |
| E2 | **The family census.** `_tasks` requires the 12 cases to have the held-out family counts of `TASK_FAMILIES` (one ES, one XS, two `absent_ambiguous_changed_deleted_stale` (AB), and so on), split 6/6 across generations. `TASK_FAMILIES` is W5-pinned. | `retrieval_evaluation_matched_binding.py:101`, `retrieval_evaluation_schema.py:18`, `w5_native_qualification_host_closure.json:556` |
| E3 | **Free slots.** The 18 retained rows fix slots 2, 3, 5–9, 11 and 12, with their families. So slots 1, 4 and 10 hold exactly {ES, XS, AB}. Slot 10 (AB, generation 2) is outside the maintainer's decision. That leaves {ES, XS} for slots 1 and 4, both generation 1. | ADR 0242, row contract |
| E4 | **Graph routes.** A `ranked_discovery` + `metadata` task's graph route lands on the GRAPH-05 cell. If that route is unplanned, step 4b marks it `unplanned_floor_hit`, and at grade it makes the floor `unmeasured`. | `w2_cell_probe.py:168-176`, `matched_grade.py:60-86` |
| E5 | **XS's calibrated routes.** cal-09, cal-10 and hold-04 are `graph_investigation`/`graph_topology`, and every `graph_topology` criteria row has a null floor. cal-11 is `literal_captured_text`/`body` over core+companion, with a single-line `.sh` gold. It is a member of projection-01 (both backends), `NATIVE-01` and `FTS-01`, and of graph-01, which has a null floor and an `unsupported` style. `.sh`, `.bash`, `.zsh` and `.nix` are in `SUPPORTED_TEXT_FORMATS`. | catalog, criteria, `projection_policy.py:28` |
| E6 | **ES's calibrated route.** cal-01, cal-02 and cal-03 are `ranked_discovery`/`metadata` over core+companion, and each gold is a Python definition. Each is a member of all six slot-4 floors. | catalog, criteria |
| E7 | **Secondary per-task evidence.** This comes from `w3-calibration-attempt-1` and `-2`, which have the same catalog digest as the criteria. The accepted baseline attempt itself is not in the repository. cal-01/02/03 scored recall 1.0 on both graph backends and on FTS. On projection and native, cal-01 and cal-02 scored 1.0 and cal-03 scored 0.0. cal-11 scored 1.0 on projection, native and FTS, and 0.0 on graph (surface `none`, unfloored). This shows that the cells can be reached, not how hard a case is. | `mixed-v1/baseline/w3/*/report.json` |
| E8 | **Attempt 2's pre-seal check.** Step 4b failed only slots 1, 4 and 10. The `body_literal` slots 2, 5 and 8 were feasible in both iterations. Slots 1, 4 and 10 hold no retained candidate. | ADR 0242 Context |

## Decision

1. **Option (a): swap families between slots 1 and 4.**
   - **Slot 4** becomes ES: generation 1, `metadata_navigation`. Its six
     required floors are unchanged. Its template is cal-01/02/03.
   - **Slot 1** becomes XS: generation 1, `body_literal`. Its required floors
     are projection-01 on both backends, `NATIVE-01` and `FTS-01`, the same
     set as slots 2, 5 and 8. Its template is cal-11. Its graph routes land
     on the unfloored graph-01 cell.
   - **Slot 10** is unchanged.

   **Why.** Option (a) asks for a family whose calibration golds are
   direct-role Python or Markdown and reach every slot-4 cell. ES (E6) and
   `relevant_tests_for_behavior` (cal-13) qualify. `relevant_tests_for_behavior`
   is the retained slot 5, so ES is the only one that can move. Under E2 and
   E3, moving ES into slot 4 forces XS into slot 1. XS can then sit only on
   its own calibrated `body_literal` route (E4, E5).

   After the swap, both re-planned slots match a calibration case of their
   own family on all three tests: route, gold kind and cell membership.
   Neither the slot-4-only re-plan nor the planner's option (c) achieves
   that (see "Rejected alternatives").

2. **Allocation v2.** `docs/specs/cloe-v010-w2-matched-allocation-v2.json`,
   digest
   `sha256:1047e6a5c7968909e0ffa668da8bedc0a217acea5d5cb71a6f3fb000958743ff`.

   It is v1 except for rows 1 and 4 and seven `planned_distinct_positives`
   values:

   | Target | v1 | v2 |
   |---|---|---|
   | `CAPTURED_PROJECTION_REFERENCE-{POSTGRESQL,SQLITE}-01`, `NATIVE_TOOLS_BASELINE-01` | 5 | 6 |
   | `POSTGRES_NATIVE_FTS-POSTGRESQL-01` | 3 | 4 |
   | `CURRENT_GRAPH_BASELINE-{POSTGRESQL,SQLITE}-04`, `NATIVE_TOOLS_BASELINE-05` | 2 | 1 |

   - **Census.** The membership census goes from 45 to 46.
   - **Per-arm planned counts.**

     | Arm | v1 | v2 |
     |---|---|---|
     | Projection, each backend | 8 | 9 |
     | Native | 11 | 11 |
     | FTS | 8 | 9 |
     | Graph, each backend | 5 | 4 |

   - **Unchanged.** The header, `schema` (`cloe-w2-matched-cohort-design-v1`,
     which `_allocation` and selection both require), every floor and cell,
     the family census, the 6/6 generation census and the safety
     denominator.
   - **No target is dropped.** Every target keeps at least one planned
     positive.
   - **Checked.** The real `_allocation` accepts v2 once its census is taken
     from the targets rather than the literal 45.

3. **Candidates.** No retained candidate is in slot 1, 4 or 10. The other
   nine allocation rows are byte-identical, and each row check reads only its
   own slot's row.
   - Selection reads only the slot list.
   - Attestation, council and intake do not read the allocation.

   So no retained candidate's slot, row checks or eligibility changes. The
   new drafts are authored as follows:

   | Slot | A and B drafts | Template |
   |---|---|---|
   | 1 | XS, `body_literal` | cal-11 |
   | 4 | ES, `metadata_navigation` | cal-01/02/03 |
   | 10 | AB, as before | as before |

   The six-for-six pool shape and the 801/339 pair split are unchanged.

4. **Code moves to a new build phase, W2-SUPP-0.** It is specified in the
   supplement spec under "Allocation v2", and it is not done here.

5. **W4 and W5.**
   - **The candidate moves anyway.** W2-SUPP-0 changes `tools/*.py`, like
     every other W2-SUPP phase (ADR 0242 decisions 1 and 5).
   - **Nothing W5-pinned changes.** That covers `src/main`, `pyproject.toml`
     and `TASK_FAMILIES`. No W4 or W5 tool reads the allocation.
   - **W4.** The setup rebind and every admission, freeze, capsule and plan
     are recomputed at the frozen candidate.
   - **W5.**
     - Re-render the review pins.
     - Verify the census and source map without `--write`.
     - Confirm with `git diff` that no `src/main`, `pyproject.toml` or
       W5-pinned path changed since `b267ceb2`.
   - **CI176** is not re-bound.
   - **One-use steps.** If a W4 or W5 one-use step was spent on `cc81f406`,
     W2 stops. This phase and W2-SUPP-0 spend none.

## Why the matched comparison stays valid

- **Every case still runs on every arm.** All 12 cases run on all six arms,
  and all 72 routes are bound. Every target keeps its cell and its floor.
- **Fewer or more cases, but the same tolerance for misses.** With per-case
  recall of 0 or 1, the number of misses a floor allows is the same at the
  old and new counts:

  | Targets | Floor | Old count | New count | Misses allowed |
  |---|---|---|---|---|
  | -01 targets | 0.7727 | 5 | 6 | 1 at both |
  | `FTS-01` | 0.7778 | 3 | 4 | 0 at both |
  | -04 targets and `NATIVE-05` | 1.0 | 2 | 1 | 0 at both |

  What changes is the number of trials. More trials make a floor harder to
  pass and fewer make it easier. A case with several golds can score a
  fractional recall, which moves these thresholds slightly.
- **One positive on a floor is already accepted.** v1 has `NATIVE-03` at 1.
- **New cases reach more floors.** Under v2, 13 of 15 floors include a
  replacement slot. That compares with 9 under ADR 0242's plan and 7 under
  option (c). This matters because retained cases may be re-ranked attempt-1
  cases (ADR 0242 Consequences).
- **This is not ADR 0241's rejected "drop the infeasible membership".** No
  case keeps its family and plan while losing a membership. Two slots that
  hold no candidate are re-planned, onto their families' calibrated routes,
  before any draft exists. No route lands on a floor cell unplanned.

## Consequences

- **Seven denominators change.** `NATIVE-05` and both -04 targets now rest on
  slot 10 alone. ADR 0241 decision 2's denominators change for all seven
  targets, and its "never shrinks" holds within an attempt only. Each
  GRAPH-05 stays at 3. The scorecard discloses both
  allocation digests and the re-ranked count per target (spec).
- **The change reaches a second slot.** The maintainer named slot 4. Option
  (a) also changes slot 1's family and plan, because of the census. Open
  question 10 asks for this to be ratified, and G0 records the ratification.
- **Slot 10's template is not fully on its family.** AB has no calibration
  case with a positive gold. Its metadata route has one calibration case,
  cal-23, which is an absent answer and a member of graph-04. So slot 10
  passes the route and cell tests but not the family gold-kind test. This
  predates allocation v1, and this phase does not change it. G0 records
  slot 10 as the one exception (open question 11).
- **Disclosure: outcomes were in view.** This design followed attempt 2's
  pre-seal exclusions, and attempt-1 outcomes are repository-public (ADR
  0242 fact 5). The decision rests on E1–E8 alone.
- **A further build phase.** W2-SUPP-0 changes `tools/*.py` modules that are
  not W5-pinned, together with their tests.

## Rejected alternatives

- **Keep XS in slot 4 and re-plan it to `body_literal` (the planner's option
  (c)).**
  - It leaves slot 1 as ES on `feeds` and/or `mailbox` metadata. ES's
    calibration golds are Python definitions in body bindings, so slot 1
    would fail the same G0 standard that failed slot 4.
  - It cuts six targets from 3 to 2.
  - It leaves the six metadata-navigation targets with no replacement slot.
  - It also removes the slot-4 GRAPH-05 membership that a reader can tie to
    attempt 1's public GRAPH-05 Context in ADR 0241. That is recorded here as
    a disclosure only, not as the reason.
- **Move or re-plan only the GRAPH-05 target (option (b)).** Only
  `ranked_discovery` + `metadata` tasks can hold GRAPH-05, and slots 6 and 7
  already hold it. A membership is unique per (task, arm). Dropping slot 4's
  graph memberships alone leaves its graph route on GRAPH-05 (E4).
- **Put XS on `graph_topology`.** That route has no floor, so a positive case
  there fails `matched_allocation:grading_rule` (E5).
- **Put `relevant_tests_for_behavior` in slot 4, or change the census.** The
  first changes a retained row. The second edits a W5-pinned file.
- **Re-plan slot 10 as well.** That is outside the maintainer's decision.
- **Keep ADR 0242's brief, with XS on Python or Markdown golds.** That is
  off-template, which is the prompter's G0 finding.

## This decision would be wrong if

- **The census does not force the swap.** That is, some census-valid
  arrangement keeps both slot 1's plan and an on-template slot 4.
- **XS fails its new route.** A body-materializable, single-line shell or nix
  gold in core or companion misses projection-01, `NATIVE-01` or `FTS-01`,
  or slot 1's graph route lands on a floor cell.
- **ES fails its route.** An ES Python-definition gold that passes
  single-binding admission is not returnable on graph `ranked_discovery`.
- **One positive cannot measure these floors.** That is, one positive is
  uninterpretable for `NATIVE-05` or graph-04 but acceptable for
  `NATIVE-03`.
- **The denominators are misread.** A reader compares attempt 3's floors
  against attempt 1's denominators without the two allocation digests.
- **The maintainer did not intend it.** The maintainer's decision did not
  cover the census-forced change to slot 1.
