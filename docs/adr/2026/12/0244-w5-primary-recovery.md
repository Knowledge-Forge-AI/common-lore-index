# ADR 0244: W5 primary attempt recovery

## Status

Accepted for design and generated-data implementation on 2026-12-14. This
is the decision of operator-approved phase
CLOE-RC010-W5-PRIMARY-RECOVERY-DESIGN1, taken by the CLOE v0.1.0 prompter
under the maintainer's delegated authority over sealed studies, and it is
subject to that phase's final review.

The ADR authorizes implementation phases R1 to R8 of
[the recovery spec](../../../specs/cloe-w5-primary-recovery-v1.md), and
those phases use generated data only. It does not authorize any run on the
sealed cohort. The residual-custody check, the preflight diagnostic, each
requalification and any successor attempt each need their own operator
approval.

## Date

2026-12-14

## Context

[ADR 0218](../11/0218-w5-prospective-matched-heldout-design.md) and
[the matched held-out protocol](../../../specs/cloe-w5-matched-heldout-v1.md)
define the W5 study. [ADR 0233](../11/0233-w5-heldout-separate-postgres-authority.md)
defines its split rank and grade authority.

The single primary attempt was spent on frozen candidate `43d6659c`. The
prompter states the following facts; no case material was used.

- **Guest terminal.** The rank guest wrote terminal schema
  `cloe-w5-matched-ranking-terminal-v1`:
  - mode `held_out`, stage `cleanup`;
  - status `inconclusive_floor`;
  - 72 slots planned, 0 ranked, 0 refused;
  - cleanup `proven`;
  - a journal digest and journal owner.
- **Host refusal.** The host rank-exit witness refused with
  `w5_native_rank_report`, and grade never ran. The witness accepts only
  `ranking_complete` with 72/64/8
  (`tools/w5_native_rank_exit_witness.py:53-57`). The grading handoff
  applies the same gate (`tools/retrieval_w5_matched_grading_handoff.py:46`).
- **Lost journal.** The rank journal did not survive teardown. Only its
  digest and owner remain, in the terminal.
- **Review.** An independent review classified the attempt
  `incomplete_technical`.
- **No exposure.** No score, rank or metric was produced.
- **Sealed results.** The sealed W2 result (accepted, 15/15) and the W4
  result (accepted) are bound to `43d6659c`.

Reading the source at `43d6659c` establishes these points:

1. **The terminal implies an all-unstarted ledger.** `inconclusive_floor`
   at stage `cleanup` is reachable only through preflight `below_floor`
   (`tools/retrieval_w5_matched_launch.py:271-280`). With that preflight,
   `_plan_next` issues no slot (`tools/retrieval_w5_matched_attempt.py:223`).
   The seal then writes 72 `unstarted` rows (`:382`), and the guest
   re-reads the published journal under its digest before writing the
   terminal (`:396`). That code therefore produced a sealed 72-slot,
   all-unstarted ledger whose event chain holds only `prepared` and
   `closed`.
2. **The terminal leaves postflight open.** The launch mapping does not
   check postflight. Postflight could have been `technical_failure` if
   `close` hit an `OSError` (`attempt.py:369`). The design assessor applies
   postflight before the floor (`tools/retrieval_w5_matched_design.py:325-335`),
   so the launch mapping and the assessor disagree.
3. **One verdict for ten causes.** `classify_preflight` returns
   `below_floor` for ten different conditions (`attempt.py:72-78`). Line
   75 requires *exactly one* lexical entry per file. The protocol requires
   *at most one* (spec lines 28-33). Line 73 requires every public binding
   to hold an eligible file. The protocol requires eligible files across
   *at least two* selected bindings (spec lines 90-91). The protocol also
   says that technical
   failures take precedence and that operational preparation failures are
   technical (spec lines 160-166 and 244-256).
4. **The truncation path is legitimate.** A partial generation means at
   least one model record was truncated
   (`tools/retrieval_public_text_response.py:198`). The record census stays
   complete, because the zip at `tools/retrieval_w5_matched_exact.py:239`
   is strict. That path is bound as a shortfall (`exact.py:207-219` and
   `:256-257`) and skips `require_ranking_ready` (`attempt.py:199-205`). It
   implements the operator-approved rule that a verified over-limit fit is
   an inconclusive attempt before ranking. The code does not check that
   the over-limit condition holds. The measurement implies it, though:
   truncation means a pre-limit token count above `MODEL_MAX_TOKENS`
   (`retrieval_public_text_response.py:159`), that limit is 512
   (`tools/retrieval_semantic_generator_kernel_contracts.py:24`), and the
   fit records pre-limit counts (`exact.py:242-244`).
5. **Only complete terminals are readable.** No host reader accepts a rank
   terminal that did not complete, and the journal is read only after the
   status gate (`tools/w5_native_sequential_supervisor.py:112-138`).
6. **Closure constraints on the fix.**
   - W2's `matched_closure` contains six W5-owned modules:
     `retrieval_w5_matched_{inputs,archive,design}.py`,
     `w5_static_import_closure.py`, `retrieval_w5_publication_readback.py`
     and `w5_study_publication_reader_core.py`. It also globs
     `tools/retrieval_evaluation*.py`.
   - W4's `context_candidate_source_files` includes every `tools/**/*.py`
     file (`tools/retrieval_evaluation_context_custody.py:39-80`).
   - W4's held-out modules form a static closure that contains no W5 module.

The repository disagrees with the prompter in three places:

- **Release ledger.** The release-readiness W5 row still records NATIVE9 as
  pending and says "Operator activation is not granted". The W2 and W4 rows
  still say their sealed studies have not been run. The NATIVE9 pass, the
  activation, the primary's spend and the W2 and W4 acceptances are
  recorded outside this checkout. This ADR relies on the prompter's
  statement of them.
- **Where the journal lived.** The prompt places the journal on guest
  tmpfs. Source binds the rank guest's `/attempt` from a supervisor root
  (`tools/w5_native_role_inspection.py:12-15`), and the supervisor's
  `/work` is tmpfs (`tools/w5_generated_supervisor_envelope.py:21-26`).
  Either way, the attempt root went with teardown. This ADR does not depend
  on which of the two it was.
- **Floor and partial path.** The floor-count and partial-path
  disagreements are listed above.

## Decision

1. **Host terminal handling.** The host accepts a closed set of rank
   terminal statuses. Only `ranking_complete` yields rank-exit evidence, so
   grade stays complete-only.
   - Every other status yields separate terminal evidence that no grade
     binder accepts.
   - An `inconclusive_floor` terminal is accepted only after host-side
     verification of the 72-slot all-unstarted ledger. That verification
     needs the journal. The supervisor therefore copies the journal and
     its event chain, before any teardown, through one new reviewed
     writable envelope member (`rank-evidence`). That member is bound to a
     custodian directory under the operational ledger root, because the
     outer supervisor container's `/work` is tmpfs and all its other binds
     are read-only. The host re-reads the copies after outer teardown and
     then parses them. The `ranking_complete` grade path is unchanged.
   - Grading stays closed: no observer login, no grade authorization and
     no grade input staging.
   - The guest terminal moves to v2, which carries preflight, postflight
     and the names of the conditions that held. Launch evaluates the floor
     module directly on the attempt's inputs to obtain the names.
   - The launch mapping follows protocol precedence: `inadmissible` comes
     before `cleanup_unverified`, and the terminal's `cleanup` field still
     records the cleanup result.
   - The outcome becomes a *reviewed* terminal outcome only after
     independent review.
2. **Floor classification.**
   - **The rule.** A condition can be an `inconclusive_floor` shortfall
     only if the protocol names it as an eligibility requirement. These
     are:
     - the 22-file universe and its binding spread;
     - native reachability of the frozen plan;
     - exact lexical plan admission;
     - the at-most-one lexical entry floor;
     - the fusion fit ceilings.
   - **Technical conditions.** Every other condition is technical and takes
     precedence over the floor. That covers correspondence gaps,
     unobservable baselines, zero-token records, impossible censuses, and
     a zero-entry file that fusion can see but the lexical projection
     cannot.
   - **At most one.** The ruling is *at most one*, because the protocol
     states it and because "naturally single-chunk file scope" excludes
     only multi-chunk files. The code's "exactly one" is an implementation
     defect.
   - **Binding spread.** For the same reason, the protocol's "at least two
     selected source bindings" governs. The code's "every public binding"
     is an implementation defect. A binding with no eligible file is
     disclosed as a count.
   - **Partial generation.** A partial generation stays a valid floor path
     only when a measured record exceeds 512 tokens. With the 512-token
     model limit, every verified partial generation meets that condition.
     The technical condition `fusion_component_unready` is kept as an
     invariant, so that a future divergence between the model limit and
     the protocol ceiling cannot surface as a floor.
   - **Launch mapping.** `below_floor` maps to `inconclusive_floor` only
     with postflight `verified` and all 72 rows unstarted.
3. **Sanitized diagnostic.**
   - **Who and what.** Only the custodian may run it. It re-runs
     publication and the fit measurement on the sealed cohort, with no
     ranking, no golds and no scores.
   - **What it emits.** Booleans and counts per named condition. It also
     re-evaluates the condition at `43d6659c` against its own measurements
     as a reproduction check.
   - **No attempt slot.** It has its own ledger names and plan schema, so
     it neither consumes nor creates an attempt slot.
   - **Not exposure.** The protocol defines exposure as score, rank or
     metric exposure. The diagnostic produces none of those. It is still
     recorded as a structural disclosure.
   - **Before it touches the sealed cohort.** It needs a generated
     rehearsal, a reviewed envelope and operator approval.
4. **Successor protocol.**
   - **Residual-custody check.** It runs first, rank-blind and digest-gated,
     to see whether any copy of the primary's journal survived.
   - **Review.** An independent reviewer who never sees case material
     applies the spec's decision tree to the diagnostic. If the diagnostic
     reproduces the primary's `below_floor`, two branches follow:
     - **Code defect only.** If the corrected classification finds no
       condition, the operator may authorize exactly one successor,
       `successor-1`, on the exact same cohort, with the same commitment,
       treatment closure and grading rules.
     - **Genuine shortfall.** If it finds only floor conditions, an
       appended disposition records the primary's reviewed outcome as
       `inconclusive_floor`, and there is no successor. This rests on
       Context point 1. The primary's postflight is unwitnessed, and this
       ADR rules that gap an explicit, limited exception to precedence
       item 2. The exception holds only while that postflight is not
       witnessed as technical. A same-cohort rerun would reach the same
       floor in any case.
   - **Technical condition present.** The primary stays
     `incomplete_technical`, and any successor needs a new design decision.
   - **Ledger.** Every attempt, diagnostic, review and disposition is
     appended to the operational ledger and never overwritten. The spent
     primary keeps its original classification and its exposure state,
     `none`.
5. **Release consequences.**
   - **W2 and W4 carry forward.** Both stay bound to `43d6659c` and carry
     forward to the new head without rebinding, provided the exact
     carry-forward check in the spec passes. That check requires:
     - ancestry;
     - an unchanged product (`src/main`, `src/test/support`, lockfiles);
     - an identical W2 `matched_closure`;
     - for W4, an identical static closure of its 26 fixed entry modules
       and an identical non-`tools` candidate closure, with every changed
       path on the W5 allow-list. The allow-list admits only added entries
       in the CI retention inventory, which must list every new Python
       file;
     - an identical W5 treatment closure, apart from the stated classifier
       change. It is checked both as the host tree runs it and as the rank
       guest runs it, with the role-source overlays substituted, and it
       includes the overlays and the worker sources.
   - **W4 exception.** W4's whole-`tools` digest necessarily changes. This
     ADR accepts that difference explicitly and bounds it by the checks
     above.
   - **If the check fails.** Neither result carries forward, and the
     maintainer decides what follows.
   - **Requalification.** Before any successor, NATIVE10 qualifies the new
     head through the supervisor launcher with three legs:
     - a generated below-floor run;
     - a generated complete run;
     - a generated diagnostic run.
     The census, source map, reviewed envelopes and activation are then
     reissued for that head.
6. **Implementation plan.** The plan is the spec's phases R1 to R8. Each
   is one dispatch with generated data and tests. Together they include a
   generated below-floor run through the host path, end to end.

## Scope and Non-Scope

In scope: W5 terminal handling, floor classification, the diagnostic, the
recovery records, the successor-1 launcher, generated qualification support
and the carry-forward check.

Out of scope:

- `src/**`;
- the W2-closure modules and any new `tools/retrieval_evaluation*.py` file;
- the W5 treatment modules (`retrieval_w5_matched_{baselines,postgres,exact,publications,worker_queries,vector_read,observer}.py`), their rank-guest overlays under `tools/w5_role_sources/rank/` and the overlays' imports, and the worker closure;
- grading rules and the cases;
- every sealed or private input.

This ADR changes no protocol threshold. It corrects the implementation to
the protocol's own wording.

## Rejected alternatives

- **Re-witness the primary's terminal under the new host path.** Its
  terminal is v1, it has no condition fields, and its journal is gone.
  Re-witnessing would claim evidence that does not exist.
- **Successor without a diagnostic.** A technical retry has no automatic
  authority (spec lines 129-137). The floor cause also cannot be known
  without measurement.
- **Diagnostic through the rank guest in a preflight-only mode.** This puts
  a ranking-capable process and its credentials next to the sealed cohort,
  and it makes the exposure argument depend on mode flags rather than on
  absent code.
- **Rebind W2 and W4 to the new head.** Their sealed cohorts are spent, so
  rebinding would mean rerunning sealed studies. The carry-forward check
  proves their rank and grade closures unchanged instead.

## Consequences

- The host can close any rank terminal without inventing grade evidence.
  The below-floor path is exercised on generated data before the successor.
- `classify_preflight` keeps one verdict enum. Condition names now travel
  in terminal v2, and the diagnostic carries the counts.
- Spending the primary does not by itself permit a rerun. A successor
  exists only on a reviewed code-defect finding, and only one.
- The successor's W5 result will be bound to the new head, while W2 and W4
  remain bound to `43d6659c` with a recorded carry-forward.
- If the diagnostic shows a genuine shortfall, W5's reviewed outcome is
  `inconclusive_floor`, and the v0.1.0 W5 row records that, not a signal.

## This decision would be wrong if

- **"Exactly one" or "every binding" was the reviewed floor.** The runtime
  review receipt and review result that the operational caller pins, or
  the cohort's sealing and custody records, adopted "exactly one lexical
  entry" or "every public binding holds an eligible file" as the floor, or
  case authors selected files relying on it. Correcting it would then be a
  post-hoc protocol change. The rank-blind reviewer must check those
  records.
- **Measurements are not deterministic.** Lexical-entry, record or token
  measurements are not a function of the sealed cohort and the unchanged
  treatment closure. Two diagnostics would then disagree, or a diagnostic
  would not reproduce the primary's `below_floor` under the `43d6659c`
  rule.
- **The diagnostic leaks.** Its aggregate counts allow inference of golds
  or case content, or any vector or text escapes its destroyed response
  directory.
- **The primary exposed something.** A score, rank or metric reached logs,
  the outbox or retained files.
- **The terminal came from other code.** The primary's terminal was not
  produced by the `43d6659c` launch and attempt code. Context point 1 then
  fails, and the integrity path (`inadmissible`) applies.
- **A residual journal shows a technical postflight.** Branch (b)'s
  exception then does not hold, and the outcome stays
  `incomplete_technical`.
- **W2 or W4 reach code outside their checked closures.** W4 loads code
  outside the static closure of its 26 entry modules, or W2 depends on a
  file outside `matched_closure`, and the recovery changed that code.
- **The successor's preflight drifts.** A successor's preflight
  measurements differ from the diagnostic for a reason other than the
  corrected defect.
