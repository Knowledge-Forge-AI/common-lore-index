# ADR 0244: W5 primary attempt recovery

## Status

Accepted for design and generated-data implementation on 2026-12-14. This
ADR records the decision of operator-approved phase
CLOE-RC010-W5-PRIMARY-RECOVERY-DESIGN1, revised by
CLOE-RC010-W5-PRIMARY-RECOVERY-DESIGN2. The CLOE v0.1.0 prompter took both
under the maintainer's delegated authority over sealed studies. DESIGN2's
second independent review passed with 22 non-blocking findings. The
operator-approved, docs-only phase CLOE-RC010-W5REC-R0 then amended this
ADR and the spec to write each finding's fix point into the design before
implementation. Spec Appendix C lists where each one is resolved.

Implementation phase R1 then stopped before changing anything, because the
spec could not be implemented as written. The prompter ruled on its two
blockers and four non-blocking points on 2026-12-15. The operator-approved,
docs-only phase CLOE-RC010-W5REC-R0B amended this ADR and the spec to
apply those rulings. Spec Appendix D records the stop, each ruling, and
where it is applied.

R0B kept the spec's `T6` condition, because the B1 ruling did not name it,
and held R1 on that point. On 2026-12-15 the prompter ruled that `T6` is
also removed from the run-time classifier: a zero-entry file that fusion
measures is a diagnostic disclosure count, not a floor or technical
condition. Operator-approved phase CLOE-RC010-W5REC-R1B applied that
ruling to this ADR and the spec, which lifted the R1 hold, and then
implemented R1 (spec Appendix D, T6).

On the checkout where R1, R2 and R4b were implemented, and where phases
INV2 to INV4 under
[ADR 0245](0245-retention-inventory-rationale-allowance.md) were merged,
the operator-approved, docs-only phase CLOE-RC010-W5REC-R0C amended this
ADR and the spec for three open items:

- it shaped the O6 terminal disposition, the O8 review and the O9
  disposition, and added phase R4c to implement them;
- it confirmed R4b's transcription of the attempt 1 record, and corrected
  R4b's comparison `head` flag so that the decision's head can be
  enforced;
- it allowed the INV2 to INV4 changes in the carry-forward check exactly
  as ADR 0245 records them, with a check that none enters a W2, W4 or W5
  closure.

Spec Appendix E records where each item is resolved.

R3a, which persisted the rank journal, found a gap in spec section 3.3: it
did not say what happens to an event chain whose guest stopped before
writing the journal. On the checkout `7aa573bd` the prompter ruled that
such a chain is copied, with the journal recorded as absent, and that it
supports only `incomplete_technical` or `inadmissible`. Implementation
phase CLOE-RC010-W5REC-R3b (operator-approved) amended this ADR and the
spec for that ruling and for three smaller items:

- it named the extra owner keys R3a needed;
- it corrected two line references;
- it recorded R5b's write-time refusal of a diagnostic written after the
  decision.

R3b then implemented the host rank-terminal witness. Spec Appendix F
records each item and the readings R3b applied.
Implementation phase R5b stopped without changes on two blockers. First,
R5a ruling 1 required attempt 1's `publication_inputs` pin to equal H's,
but two members of the publication closure have changed since
`43d6659c`. Second, the worker's admission packet needs P's identities,
and the controller may not parse the requests. On 2026-12-17 the
prompter ruled on both:

- R5a ruling 1 is withdrawn. The section 8.1 item 7 checker decides
  which publication-closure members may differ. The diagnostic record
  discloses and binds attempt 1's pin, H's recomputed pin and the
  checker's result digest, and compares them with nothing.
- P emits a closed, digest-only `admission-identities.json`. The
  controller validates it against the hashes of the opaque requests.

Phase R5b2 amended this ADR and spec sections 5.1 to 5.4, 5.6 and 9 for
those rulings. It implemented the diagnostic record, the ledger rules
and the identities file. It stopped before container orchestration,
because the amended spec still contradicts itself on the publication
program's `grade.tar` and on P's network. Spec Appendix G records the
rulings, what R5b2 implemented, and the questions left for the prompter.

On 2026-12-17 the prompter ruled on R5b2's two contradictions and its
open items. The diagnostic uses a diagnostic-only composition of the
frozen publication functions with no grade staging, bounded by AST
against `publish_catalog` (S1). P's only network is the disposable
diagnostic database's namespace (S2). The plan carries attempt 1's
`publication_inputs` pin and the item 7 checker's digest. A one-use init
container sets each response volume's owner. W_x is rendered as the model
role's profile with exactly one `/response` volume. A killed controller
leaves its evidence, and a name-only census refuses the next run until
the operator cleans up. Phase R5b3 recorded those rulings and implemented
the rest of R5b. Spec Appendix G.9 names where each item is resolved, and
G.10 records the readings R5b3 adopted for the reviewer.

On 2026-12-17 the prompter also accepted R3b's Appendix F readings R1 to
R8 as written. Two of them bind later phases:

- **R7.** A floor that the host lowers after it parsed a possibly
  rank-bearing journal, whose census, shape or row-state checks failed,
  records `ranks_produced_unopened`.
- **R8.** An attempt with no witness still gets an observation and a
  terminal. Its status is one of the five, it supports only
  `incomplete_technical` or `inadmissible`, and its exposure comes from the
  copied census.

The prompter's R4a rulings, the same day, require that every attempt get
exactly one outbox observation and that no path exit without one. When
the supervisor raised and the copies hold a terminal, the host witnesses
the copied terminal and journal, read from the evidence root after
verified teardown, and parses only what the witness already parses. When
the witness refuses, or there is no terminal, the host writes an R8
observation with the witness's refusal code.

The first R6 attempt stopped before any code on blockers H1 to H7 and
review findings F5 and F7, and the prompter ruled on all of them. The
rulings are these:

- the copy writes the terminal as evidence member `terminal.json`, and an
  observation built from a copied terminal never keeps a floor or a
  complete ranking (H1);
- observation v1 gains a `refusal` field in place (H2);
- an attempt is a spent slot, and a record's digests may be null under
  strict joint rules (H3);
- O8 refuses an attempt 2 terminal with no evidence manifest, and that
  attempt goes to the maintainer (H4);
- the plan builders take the expected measurement digest as one optional
  keyword argument (H5);
- the complete attempt 2 terminal is written after observer admission,
  and that order is disclosed (H6);
- module splits are allowed (H7);
- attempt 1's commitment is the digest pinned in the reviewed diagnostic
  envelope (F5);
- a failed terminal write fails closed, and a written terminal stands
  (F7).

Implementation phase CLOE-RC010-W5REC-R6b (operator-approved) recorded
these rulings in this ADR and the spec, then implemented R6 and the R4a
rulings as amended. Spec Appendix H records the stop, the rulings, where
each is applied, and the readings R6b adopted. The prompter's R6b rulings
confirmed reading H.4.6 on H4: an attempt with no evidence manifest gets
no O8, O9 or other ledger record, the decision is recorded in the rulings
file and the retained evidence folder, and no later O-step treats that
attempt as reviewed (decision 4).

Phase R7 added generated qualification support, and the prompter ruled on
its closeout findings. R6m merged R6b onto the R7 line and landed R7
ruling F5: both operational callers refuse the floor-qualification cohort
by digest (`w5_heldout_floor_qualification_cohort`), as they refuse the
native qualification cohort (decision 5). Implementation phase
CLOE-RC010-W5REC-R8 (operator-approved) implemented the carry-forward
check and wrote the remaining rulings into this ADR and the spec:

- a `floor_qualified` generated-qualification record may name a same-H
  successor, for generated qualification only (R7 F1);
- NATIVE10-C proves the diagnostic's mechanics, not the comparison's
  power to discriminate (R7 F3, a disclosure);
- the prompter compares NATIVE10-C's output with the expected output by
  hand at O3, as an O3 evidence member (R7 F4);
- spec section 8.1 item 6 names R7's twelve owner-only keys (R7 F7).

Spec Appendix I records these rulings, R8's plan disposition, the
readings R8 adopted for the prompter, and the check's report on the
recovery head.

The O2 independent review failed head `9662dcc5` on one blocker: the
diagnostic ran its PostgreSQL 16 database and its Python guests from one
image, and no pinned image holds both. Fix phase CLOE-RC010-W5REC-R9
(operator-approved) split the diagnostic into a database image and a guest
image (decision 3), stated each pin's digest form, added pre-spend checks
of the database arguments and the on-disk worker sources, gave every
returned non-witness rank result one observation, and wrote the O1
sequencing rulings into decision 5: the generated legs run under the v1
offers rendered at O3, the launcher rehearsal runs after the H
prior-refresh record and before O7, and the H runtime envelope follows
NATIVE10. R9 makes a new head, so O1 and O2 restart on it. Spec Appendix J
records the findings, R9's readings, the open points for the prompter and
the re-pins. Phase CLOE-RC010-W5REC-R9B ran R9's gates and recorded the
prompter's rulings on those readings and open points in Appendix J.6.

The native NATIVE10-C run on H `7a2beb95` (2026-12-18) refused at
publication and could never have completed. The frozen held-out publisher
child always calls the held-out publication entry, and that entry refuses
the generated native-qualification cohort the diagnostic runs on by
design. The R5b tests faked the publisher, so they never reached that
guard. Fix phase CLOE-RC010-W5REC-R11 (operator-approved by the prompter
under delegated authority) gave the diagnostic its own scoped publication
entry and child in new diagnostic modules. Kind `native10c` accepts only
that cohort, kind `operational` keeps the frozen guard, and a closed plan
schema selects the kind. The frozen publication program and the
operational path are byte-identical. R11 also names a host-observed stage
failure's closed refusal code in a sibling of the diagnostic record, and
leaves the record and ledger unchanged. R11 makes a new head, so O1 to O3
restart on it. Spec Appendix K records the finding, R11's readings, its
plan disposition and its re-pins.

NATIVE10-C diagnostic 1 on H `b9caf7d9` (2026-12-18) published, which
confirms R11's fix, and then ended incomplete with cause
`measurement_guest_requests`. The diagnostic entry runs as euid 0, so the
three publication members it writes (`sqlite-local`, `sqlite-attempts`,
`postgres-attempts`) are root-owned 0700 and 0600. Both primary flows give
those members to the guest before any guest reads them. The diagnostic's
`publish` never did, so P-requests, which runs as uid 1000 with every
capability dropped, could not read `/publications/sqlite-local/state`. A
host reproduction with those trees owned by 1000:1000 got past that
stage. Fix phase CLOE-RC010-W5REC-R12 (operator-approved by the prompter
under delegated authority) makes the same handoff call in the diagnostic's
`publish`, after the published-files check and before the publisher is
retired. R12 audited every other tree a diagnostic guest mounts and every
relation P's login reads, and found no other gap. W5REC-R12 makes a new
head, so O1 to O3 restart on it. Spec Appendix K (K.7 to K.10) records the
finding, the audit, the re-pins and the verification.

NATIVE10-C diagnostic 1 on H `11cb31e6` (2026-12-19) passed publication,
which confirms R12's fix, then P-requests, admission, W_x and V_x for both
modes. P-measure then exited nonzero. P runs its two stages in separate
one-use containers, and each stage built its private marker scope with
`PrivateMarkerScope.create`, which mints a fresh random scope id on every
call. The id enters each descriptor, so also each document record id and
the representation report identity. P-measure's rebuilt R_D and R_Q
therefore differed from the bytes the controller hashed, and the stage
refused with `w5_diagnostic_measurement_requests`. The integration tests
built both stages in one process from one scope, so they never saw it. Fix
phase CLOE-RC010-W5REC-R13 (operator-approved by the prompter under
delegated authority) has the controller mint one privacy scope id per run
and write it into both stage inputs. P builds its scope under that id, and
`tools/retrieval_public_text_contracts.py` is unchanged. The id stays
fresh, random and free of marker data, it is never used as authority, and
it never reaches the record, the ledger, W_x or V_x. R13 audited P's other
inputs to the two stages for per-process nondeterminism and found none. A
new integration test runs both stages of the guest's real entry as
separate processes. W5REC-R13 makes a new head, so O1 to O3 restart on it.
Spec Appendix K (K.11 to K.14) records the finding, the privacy reasoning,
the audit, the re-pins and the verification.

The ADR authorizes implementation phases R1, R2, R3a, R3b, R4a, R4b, R4c,
R5a, R5b and R6 to R9 of
[the recovery spec](../../../specs/cloe-w5-primary-recovery-v1.md), and the
fix phases R10 to R13, each operator-approved by the prompter under
delegated authority (spec Appendices J and K). Those phases use generated
data only. The ADR does not authorize any run on the
sealed cohort. Each custodian or operator step O0 to O9 needs its own
operator approval. That includes the custodian records, each
requalification, each diagnostic and any successor attempt. O0 runs after
R4b, because its records are written through R4b's validators, and before
O4.

## Date

2026-12-14

## Context

[ADR 0218](../11/0218-w5-prospective-matched-heldout-design.md) and
[the matched held-out protocol](../../../specs/cloe-w5-matched-heldout-v1.md)
define the W5 study. [ADR 0233](../11/0233-w5-heldout-separate-postgres-authority.md)
defines its split rank and grade authority.

**Recorded custodian evidence, held privately.** The prompter reports the
following. These records are not in this checkout, and no case material
was used.

- **Attempt 1.** The one primary reservation was activated and spent on
  frozen candidate `43d6659c`, after a NATIVE9 pass and an operator
  activation.
- **Deployment.** Attempt 1 did not run the in-tree operational path on
  host directories. It ran inside the custodian's out-of-tree Linux
  supervisor launcher, sha256 `904bd828…`. The generated rehearsals used
  the same launcher at `064cd612…`, with a 60 s wait timeout.
  - The launcher mounts the entry point's `roles_root` and `work_root` as
    private tmpfs inside a privileged supervisor container. It does so
    because guest UID ownership changes do not work on the macOS file
    share.
  - After the entry point exited, the launcher exported only
    `shared-rank-authority/terminal-<plan>.json`, then removed the
    supervisor.
  - Its run record lists that one terminal as `exported_terminals`, and the
    supervisor as removed.
  - No copy of the journal survives.
- **Guest terminal.** The rank guest wrote terminal schema
  `cloe-w5-matched-ranking-terminal-v1`:
  - mode `held_out` and stage `cleanup`;
  - status `inconclusive_floor`;
  - 72 slots planned, 0 ranked and 0 refused;
  - cleanup `proven`;
  - a journal digest and journal owner.
- **Host refusal.** The host rank-exit witness refused with
  `w5_native_rank_report`, and grade never ran.
- **Review.** An independent review classified the attempt
  `incomplete_technical`. No score, rank or metric was produced.
- **W2 and W4.** W2 attempt 3 was accepted on `43d6659c` on 2026-12-14,
  meeting 15 of 15 quality targets. W4 `rc010-w4-heldout-1` was accepted on
  `43d6659c` on 2026-12-14.

**What the witness verified before refusing**
(`tools/w5_native_rank_exit_witness.py`):

- `:31-33`: the approved container, exit 0, no OOM and no interrupt.
- `:34-35`: plan identity with a split runtime.
- `:37-42`: rank and worker cleanup, and rank-authority backing.
- `:44-50`: canonical v1 terminal bytes, the plan's mode, and stage
  `cleanup`.

`w5_native_rank_report` then comes from either of two checks:

- the report key-set check at `:51-52`;
- the gate at `:53-57`, which tests plan digest, status `ranking_complete`,
  cleanup and the 72/64/8 counts together.

So the refusal alone does not show that `report.plan_sha256` matched. The
grading handoff applies the same complete-only gate
(`tools/retrieval_w5_matched_grading_handoff.py:45-51`).

**Reading the source at `43d6659c` establishes these points.**

1. **Two deployments, one entry point.**
   - **D1, the in-tree operational path,** passes no outer supervisor
     (`tools/w5_heldout_native_owner.py:142,153,192`). The rank guest's
     `/attempt` is `<roles_root>/shared-attempt`, a host directory
     (`tools/w5_generated_role_roots.py:31-35`, called from
     `tools/w5_heldout_operational_provisioner.py:220`). The supervisor
     reads the journal from it (`tools/w5_native_sequential_supervisor.py:112-118`).
     Nothing in `tools/` clears it.
   - **D2, the custodian launcher,** holds the same roots on tmpfs.
   - **G, in-tree generated qualification,** keeps its outer `/work` on
     tmpfs behind read-only binds
     (`tools/w5_generated_supervisor_envelope.py:8-29`).

   Under D2, only what the launcher exports survives.
2. **The terminal implies an all-unstarted ledger.**
   - `inconclusive_floor` at stage `cleanup` is reachable only through
     preflight `below_floor` (`tools/retrieval_w5_matched_launch.py:271-280`).
   - With that preflight, `_plan_next` issues no slot
     (`tools/retrieval_w5_matched_attempt.py:223`).
   - The seal writes 72 `unstarted` rows (`:382`).
   - The guest re-reads the published journal under its digest (`:396`).
3. **The terminal leaves postflight open.** The launch mapping does not
   check postflight. `close` makes it `technical_failure` on an `OSError`
   (`attempt.py:369-371`). The design assessor applies postflight before the
   floor (`tools/retrieval_w5_matched_design.py:325-335`).
4. **One verdict for ten causes.** `classify_preflight` returns
   `below_floor` for ten conditions (`attempt.py:72-78`).
   - Line 75 requires *exactly one* lexical entry per file, where the
     protocol requires *at most one* (protocol lines 28-33).
   - Line 73 requires every public binding to hold an eligible file. The
     held-out path admits exactly two public bindings
     (`tools/w5_heldout_study_inputs.py:57,101`), so line 73 is the
     protocol's "at least two selected source bindings" (lines 90-91) for
     this cohort.
   - The protocol makes technical failures take precedence and treats
     operational preparation failures as technical (lines 160-166 and
     244-256).
5. **The truncation path is legitimate.**
   - A partial generation means at least one record was truncated
     (`tools/retrieval_public_text_response.py:198`).
   - The census stays complete, because the zip at
     `tools/retrieval_w5_matched_exact.py:239` is strict.
   - Truncation means a pre-limit count above `MODEL_MAX_TOKENS`, which is
     512 (`retrieval_public_text_response.py:157-159`;
     `tools/retrieval_semantic_generator_kernel_contracts.py:24`).
   - A second `classify_preflight` caller,
     `tools/w5_native_rank_worker.py:109`, requires `BELOW_FLOOR` on that
     path before the attempt exists.
6. **Only complete terminals reach grade, and no reader accepts a floor.**
   Five host readers check the v1 schema:
   - `grading_handoff.py:42`;
   - `w5_generated_grade_predecessor.py:46`;
   - `w5_generated_rank_interrupt_probe.py:93`;
   - `w5_heldout_qualification_owner.py:211`;
   - `w5_native_rank_exit_witness.py:48`.

   Only a `ranking_complete` terminal yields rank-exit evidence or reaches
   grade: the witness gate (`:53-57`), the grading handoff (`:45-51`) and
   the grade predecessor. Two qualification readers do accept failure
   statuses. `w5_heldout_qualification_owner.py:202,218` accepts
   `technical_failure` and `cleanup_unverified`, and
   `w5_generated_rank_interrupt_probe.py:99` accepts `cleanup_unverified`.
   Both serve generated qualification only. No reader accepts
   `inconclusive_floor`.
7. **The worker cannot tokenize alone, and its text names files.**
   - The worker exposes only `generate`
     (`tools/retrieval_semantic_generator_kernel.py:70`).
   - Document model text embeds `source_relative_path`
     (`tools/retrieval_public_text_excerpt.py:198-202`).
   - So any process that parses a combined worker response holds query
     vectors, document vectors and file paths at once.
8. **Role closures.**
   - `attempt.py` and `launch.py` are keys of the `rank`, `grade` and
     `owner` role-source maps. The rank guest runs an overlay of
     `retrieval_w5_matched_postgres.py` (`tools/w5_role_sources/source-map-v1.json:12627`).
   - W2's `matched_closure` contains six W5-owned modules and globs
     `tools/retrieval_evaluation*.py`.
   - W4's `context_candidate_source_files` includes every `tools/**/*.py`
     file (`tools/retrieval_evaluation_context_custody.py:35-80`).

**Where the repository disagrees with the recorded custodian evidence.**

- The release-readiness ledger records no NATIVE9 pass, activation, or
  W2 or W4 acceptance. The DESIGN2 revision of that ledger records them as
  recorded custodian evidence held privately.
- The floor-count and partial-path disagreements are those listed above.

## Decision

1. **Host terminal handling and persistence.**
   - **Closed status set.** The host accepts a closed set of rank terminal
     statuses.
   - **Complete path.** A `ranking_complete` terminal stays schema v1 and
     alone yields rank-exit evidence. Every grade-side reader therefore
     stays byte-identical.
   - **Other statuses.** Every other status writes terminal v2. V2 carries
     preflight, postflight, the detailed verdict, the condition names and
     a measurement digest. It yields separate terminal evidence that no
     grade binder accepts.
   - **Journal persistence.** It is required in D1, D2 and G.
     - The owner-side supervisor copies the journal and its event chain
       into a dedicated evidence root before any teardown, with a digest
       manifest. The rank guest gets no new mount.
     - In D1 the evidence root is a host directory.
     - In D2 the custodian launcher must export the evidence root, with
       digests, before it removes the supervisor. R8 reads this contract
       strictly, as flagged readings for the prompter (spec section 3.3 and
       Appendix I.4): the export runs on every exit path; a failed export
       leaves the supervisor in place, under "No destruction" below; and the
       run record also carries the evidence manifest's digest (or `null`)
       and whether the supervisor was removed.
     - In G it is the one writable `rank-evidence` bind.
     - If the guest stopped before it wrote the journal, the supervisor
       still copies every existing event-chain member. The manifest records
       the journal as absent. Such evidence supports only
       `incomplete_technical` or `inadmissible` (prompter ruling, spec
       Appendix F).
     - The copy also writes the terminal bytes as member `terminal.json`,
       listed as the manifest's last row under the terminal digest. The
       census accepts the member exactly when that digest is non-null
       (ruling H1, spec Appendix H).
   - **Every spent attempt is observed** (R4a rulings; rulings H1 to H3).
     After the verified teardown, the operational caller writes exactly one
     outbox observation for each spent attempt that did not enter the grade
     path:
     - from the witness, if it accepts;
     - from the copied terminal, if the owner raised. That observation
       never keeps a floor or a complete ranking, and its refusal is
       `w5_rank_terminal_copied`, or `w5_rank_terminal_complete_unwitnessed`
       for a copied complete terminal;
     - with no witness (reading R8) otherwise, carrying the refusal code.
     The observation's `refusal` field is null or a bounded `w5_` code, and
     unclassifiable error text records `w5_rank_refusal_unclassified`.
     Exposure only rises with host readings: reading R7 for a lowered floor
     whose rows fail, and `ranks_produced_unopened` for copies that are
     empty or unreadable after rank approval.
   - **Floor acceptance.** An `inconclusive_floor` terminal is accepted
     only after the host verifies the persisted 72-slot all-unstarted
     ledger and its event chain.
   - **No destruction.** Copies are retained. None is destroyed without a
     maintainer decision that cites protocol lines 136-137 and 222.
   - **Precedence.** The launch mapping follows protocol precedence:
     `inadmissible` comes before `cleanup_unverified`. A gate before slot 1
     refuses ranking unless the detailed verdict is `ready` and any
     expected measurement digest matches.
   - **Launch bound.** The gate is exactly one guarded `run_next` loop: the
     unchanged `while` becomes the body of one `if` with no `else`.
     Statements inserted into `run_matched_ranking` bind only a closed set
     of new names, call only the floor module, and assign no attribute or
     subscript. None rebinds `rank`, `current`, `attempt` or the launch
     state. `T10` is evaluated whenever the detailed evaluation runs and
     the approved plan carries an expected digest, whatever the preflight.
     The v2 fields are initialized by one statement before the outer
     `try`, so the terminal writer has them at every stage. The replaced
     cleanup override in the `finally` also applies the `inadmissible`
     precedence from the journal, so an `inadmissible` postflight is kept
     when `run_next` raises. Spec section 3.1 states the allowance, and the
     carry-forward check pins it.
   - **Floor-journal checks.** The host checks the persisted event chain
     without whole-payload matching, then each event field by field. The
     journal's publication-pair digest can be checked only against its own
     `prepared` event, because no commitment carries one. That residual is
     disclosed.
2. **Floor classification.**
   - **The rule.** A condition can be an `inconclusive_floor` shortfall
     only if the protocol names it as an eligibility requirement. These
     are:
     - the 22-file universe and its binding spread;
     - native reachability of the frozen plan;
     - exact lexical plan admission. Its plan rules are enforced when the
       evaluator archive is loaded, so a plan that breaks them ends the run
       at stage `evaluator` as a `technical_failure`. No floor name
       carries it, and every immediate admission refusal is technical
       (spec section 4.1);
     - the at-most-one lexical entry floor;
     - the fusion fit ceilings.
   - **Technical conditions.** Every other condition is technical and takes
     precedence over the floor.
   - **Fusion projection gaps.** A file with lexical entries but no fit
     document record raises no condition, because the run cannot tell it
     from a declared preparation exclusion, and no new rule that the
     protocol does not back may change the outcome. It is not fit-eligible,
     as at `43d6659c`. The diagnostic discloses these files, with the count
     that declared exclusions cover.
   - **At most one.** The ruling is *at most one*. The code's "exactly one"
     is an implementation defect.
   - **Zero-entry files.** A file with no lexical entry raises no condition,
     whether or not the fit measures it. The protocol allows zero entries,
     and it requires captured-text equality and fusion-component readiness,
     not per-file lexical coverage. The diagnostic discloses both
     zero-entry populations. The rank-blind review attributes any outcome
     difference they cause to this ruling.
   - **Binding spread.** At two public bindings, the code's clause is the
     protocol's rule, so it is not a defect.
   - **Unreachable baselines.** They are split into floor and technical
     names by a reachability detail. The detail is recomputed from the same
     inputs, and disagreement with the frozen booleans is technical.
   - **Invariants.** Zero-token records, an over-full query census and a
     partial fit without an over-limit record stay technical invariants.
3. **Sanitized diagnostic.**
   - **Who and what.** Only the custodian may run it. It re-runs
     publication and the fit measurement on the sealed cohort, with no
     ranking, no golds and no scores.
   - **Full embedding.** Tokenizer-only measurement is unavailable, so the
     diagnostic embeds in full. It sends documents and queries as two
     separate single-mode worker runs, each verified in its own one-use
     container. No process holds query and document vectors together, so
     no fusion rank can be formed.
   - **Who decodes cases.** The host-side controller never decodes a case
     row. A one-use measurement guest decodes the cases, as the rank guest
     does. It has read-only publications and a read-only PostgreSQL login,
     and it never sees a worker response. That guest can still form a
     native or lexical rank. The diagnostic envelope review discloses and
     bounds that residual capability: the guest holds no gold. Its only
     outputs are the two split requests, the validated diagnostic record,
     and a closed file that holds only digests,
     `admission-identities.json` (spec Appendix G). Its only network is
     the disposable diagnostic database container's namespace, as for the
     rank role, and the database itself has no network (R5b2 ruling S2).
     Its login is a fresh diagnostic login with `SELECT` on the
     publication schemas and no role membership; it reads no study
     catalog (spec Appendix G.10, reading R2).
   - **Controller and responses.** The host controller never opens,
     mounts, lists, copies, exports or inspects a response directory. Each
     response is a one-use volume attached only to its init container, then
     its worker, then its verifier. The controller relays only the two split requests and the
     verifier outputs. It also reads `admission-identities.json`: it checks
     the file's closed shape, and checks each `request_sha256` against the
     SHA-256 of the opaque request bytes. Hashing is not parsing. It then
     builds each admission packet from those values. A wrong value fails
     closed at the frozen worker's equality check. Because the controller holds engine authority, this
     is behavioural. O2 therefore reviews the controller's engine calls,
     not only the rendered bindings. The closed call set has one more
     operation: a one-use init container per volume, from the pinned
     guest image with no network and a read-only root, which sets the
     volume's owner to the worker's uid:gid. W_x is the model role's exact profile
     with one `/response` volume in place of the bind, proven by an
     argument-level bound and a `check_owned_role` variant; no frozen
     role-host code changes. Each verifier runs as the worker's uid:gid.
   - **The measurement guest's reads.** Lexical admission reads only
     configuration. The guest's one lexical-projection read is the capture
     readback, which reads document bodies, not only counts. Its login is
     a read-only, non-limited lexical role, and it reads no vector value.
   - **A closed output channel.** The two split requests each carry their
     own input identity. Every value the guest outputs has a closed range
     taken from public constants. `measurement_sha256` stays a residual
     256-bit channel. Misuse of it is detected after the fact, by attempt
     2's gate, and prevention rests on the O2 review of its computation.
   - **Request caps.** The rank guest refuses `F6`, `F7` and most of `F9`
     before any journal exists. A diagnostic that reports `F6` or `F7`, or
     a failed request-cap check, therefore does not reproduce attempt 1.
   - **Query encoding.** It is disclosed.
   - **Shared state.** The diagnostic shares no catalog, retirement scope,
     worker attempt or response with any attempt.
   - **Pins.** It uses attempt 1's runtime pins byte for byte, except
     `publication_inputs`, and a custody directory that holds only
     `evaluator.tar`. The section 8.1 item 7 checker bounds which
     publication-closure members may differ. The record discloses and
     binds attempt 1's pin, H's recomputed pin and the checker's result
     digest, and compares none of them with attempt 1 (R5b ruling 1, spec
     section 5.2). The plan carries attempt 1's pin and the checker's
     digest, and the envelope pins H's. Before any engine call the
     controller binds attempt 1's envelope and pin to the plan and
     recomputes H's pin against the envelope; the record's triple is built
     from those bound values, and the final check that the record carries
     them guards only the record builder. The publications come from a
     diagnostic-only composition of the frozen publication functions,
     with no grade staging: `grade.tar` never enters diagnostic custody,
     and no grade configuration or credential file is written. An AST
     bound against `publish_catalog` states exactly what differs (R5b2
     ruling S1). The envelope also pins the private-marker list P's
     scope uses, which attempt 1 took from its rank auxiliary (spec
     Appendix G.10, reading R10).
   - **Two images (R9, O2 finding B1).** The diagnostic database runs
     from a database image and every guest (the measurement guest, the
     workers, the verifiers and the init containers) from a guest image,
     as the operational code does; no pinned image holds both PostgreSQL
     16 and Python. The envelope (v2) pins both and the engine's image
     store, and each pin is the identity that store reports: the config
     digest under the classic store, the index digest under containerd
     (O2 finding m18). Before the run root the controller checks the
     database arguments against the database image and the on-disk worker
     sources and model root against their pins (O2 finding M6); the
     custodian checks both images on the engine at the O4 gate. The closed
     engine call set is unchanged.
   - **Ledger.** It has its own ledger names, a state machine and a cap. It
     neither consumes nor creates an attempt slot.
   - **Not exposure.** It is recorded as a structural disclosure.
4. **Recovery protocol.**
   - **Attempt 1's status.** It stays `incomplete_technical` in every
     branch.
   - **The common defect.** Every branch shares one diagnosed technical
     defect: the host could not witness and record a protocol-sanctioned
     rank terminal, and it did not persist the journal.
   - **Records.** The custodian first records, from the launcher run
     record, that only the terminal was exported and the supervisor was
     removed. The custodian also records a recomputed plan provenance and a
     mechanical exposure scan. The operator then writes disposition-1.
     - Every record is validated against its spec section 6 shape before it
       is written, through R4b's validating writer. So O0 runs after R4b.
     - An error found before disposition-1 is corrected by an append-only
       superseding record, at most three per kind. An O0 error found after
       disposition-1 goes to the maintainer at once.
     - The exposure scan takes its patterns only from evaluator-side public
       relative paths, which also cover every gold path. O0 reads no gold.
     - A non-zero exposure class means that no disposition-1 is written
       under this ADR, and the maintainer decides.
   - **Review.** An independent rank-blind reviewer compares two agreeing
     diagnostics and applies the spec's decision tree.
     - **(a) Implementation defect only.** The corrected classification
       finds no condition. The operator may authorize exactly one
       `successor-1` on the exact same cohort, with the corrected code.
     - **(b) Genuine floor.** Only floor conditions are found, and none of
       them is `F6` or `F7`. The operator
       may authorize the same single `successor-1`. Its expected witnessed
       outcome is `inconclusive_floor`, which, once reviewed, becomes the
       W5 outcome.
     - **(c) Technical condition.** A new design decision is needed.
     - **(d) Residual integrity.** A matching journal copy fails the floor
       checks. The integrity path and restoration apply (protocol lines
       135-136).
     - **(e) Indeterminate.** This includes a diagnostic that does not
       reproduce attempt 1. Below the cap, a further diagnostic or review may
       run. At the cap, the maintainer decides. An O0 error found after
       disposition-1 goes to the maintainer at once, below the cap too.
   - **Attribution.** The review attributes every correction in the new
     head to a defect code, so that the recovery "corrects only the
     diagnosed technical defect" (protocol lines 133-134). The
     `inadmissible`-first reorder falls under the terminal-witness defect.
     In branch (a), each misfired floor rule gets its own code. In branch
     (b), only the common codes apply, and the review shows that no other
     rule change moves the outcome.
   - **The decision binds the head.** The decision names the frozen
     recovery head's commit and tree, which must equal the head both
     diagnostics ran on. The successor precheck requires the same head in
     the reviewed envelope and the running checkout.
     - The review records that head too. The decision's head must equal
       the latest review's, and the review's head must equal the head of
       its diagnostics and of the latest diagnostic.
     - Two diagnostics on different heads are not a disagreement. They are
       fewer than two complete diagnostics, as a restart already implies.
     - A code change forced before the decision is written restarts the
       sequence at O1. Diagnostics already run count toward the cap.
     - After the decision, nothing restarts, and a code change goes to the
       maintainer.
   - **Disclosure.** The F names are disclosed in (b) and (c). Branch (a)
     requires that no condition be found.
   - **Labels.** A complete admissible `successor-1` is the protocol's
     primary (line 129). The spent attempt is recorded as attempt 1.
     - A reviewed `inconclusive_floor` is recorded as attempt 2, and it is
       W5's outcome.
     - Any other outcome is recorded as attempt 2, and the maintainer
       decides.
     - So does an O0 error found after the decision, in which case no
       label is assigned.
   - **Later records.** The spec defines three of them:
     - the O6 terminal disposition, for (c), (d), and (e) at the cap or
       from an O0 error. In (e) it carries the digest of the maintainer's
       decision;
     - the O8 review of attempt 2. It ties the kept outcome to the
       decision's branch, and the exposure to what was observed;
     - the O9 disposition, which records the label.

     After O6 or O9, nothing more is written under this ADR.
   - **The attempt 2 terminal** (R6; rulings H3, H4, H6 and F7). The
     successor writes `w5r-attempt-2-terminal.json` once for every status.
     - A witnessed complete rank's terminal is written at the
       grade-approval callback. That is after the owner's observer
       admission and before grade authorization is requested, and the
       record discloses it as `written_at` `grade_approval`. Every other
       status is written after teardown.
     - If that write fails, no grade step follows. The raise path writes
       the no-witness observation and tries the ledger once more. A
       terminal that was written stands and is never rewritten, and later
       failures belong to the grade path.
     - O8 must match the terminal's status and manifest, and its exposure
       must be at least the terminal's. A terminal with no evidence
       manifest refuses O8, and that attempt goes to the maintainer outside
       the O8 and O9 records (spec Appendix H, reading 6). The prompter
       confirmed this reading: no O8, O9 or other ledger record is written
       for such an attempt; the prompter's decision is recorded in the
       rulings file and the retained evidence folder; and no later O-step
       may treat the attempt as reviewed. This supersedes "routed to an O9
       prompter decision" in the R6 rulings (spec section 7.4.3).
     - The successor's precheck takes attempt 1's commitment from the
       reviewed diagnostic envelope's pin. That pin must equal the
       dossier's digest and H's runtime pin (ruling F5).
   - **Ledger.** Recovery records go to a separate append-only recovery
     ledger. The reservation ledger holds only reservation slots.
5. **Release consequences.**
   - **W2 and W4.** Both stay bound to `43d6659c`, where they were accepted.
     They carry forward to the new head only if the spec's carry-forward
     check passes. That check requires:
     - ancestry and an unchanged product;
     - an identical W2 `matched_closure`;
     - for W4, an identical static closure of every
       `retrieval_evaluation*` module, an identical non-`tools` candidate
       closure, a custodian attestation of W4's executed entries, a
       dynamic-reach scan, and an allow-list. The allow-list keeps the
       protocol file byte-identical. It lets the Python retention
       inventory gain only `files` entries and cohort records for new
       allow-listed files. Every existing entry and record, and every other
       top-level field, stays identical;
     - one recorded exception: the changes of phases INV2 to INV4 under
       ADR 0245. They are allowed as an enumerated table of 29 paths, each
       with its recorded status and frozen at its INV4 contents. Those
       paths are `tools/ci` retention tooling, its tests, and W2 test files
       that were split or had their spies rewritten. The inventory's one
       exception is the single recorded member that INV2 added to an
       existing cohort. The `files` entries and cohort records that INV2
       and INV3 added also stay frozen at their INV4 contents. The check
       also proves that none of those paths is
       in a W2, W4 or W5 closure, the role-source map, the host census or
       the publication program. The `tools/ci` paths are in W4's
       whole-`tools` difference only, which is accepted below;
     - an identical W5 treatment closure, in both the host view and the
       rank-effective view, apart from the bounded `attempt.py` change and
       the new floor module that it imports;
     - `roles.rank` and `roles.grade` identical to `43d6659c`, apart from an
       enumerated path list, bounded statement by statement inside each
       changed function;
     - the publication program and its non-map data files byte-identical;
     - an O2 reviewer who recomputes the checker's digest and reproduces
       the deciding items without the checker.

     R8 implemented the check as `tools/w5_recovery_carry_forward_check.py`
     and eleven helpers whose digests it pins, so the one digest O2
     recomputes covers all checker code. Frozen functions run only from an
     extracted, blob-verified tree in an isolated subprocess. Every item is
     evaluated, each failure says whether it comes from the spec or from an
     R8 reading, and only a run from a clean checkout of H with the W4
     attestation can exit 0. The ops doc gives the invocation and the O2
     reproduction.
   - **Pin changes.** The rank, grade, owner and `publication_inputs` pins
     change on the new head, and the spec states each one.
   - **W4 exception.** W4's whole-`tools` digest necessarily changes. This
     ADR accepts that difference, bounded by those checks.
   - **If the check fails.** Neither result carries forward, and the
     maintainer decides.
   - **Publication program.** The `publication_inputs` program gains the
     successor entry point, so its pin covers the code attempt 2 runs. The
     check bounds that change to the one added entry.
   - **Requalification.** Before any successor, NATIVE10 qualifies the new
     head with three legs, in this order:
     - a generated below-floor run through the in-tree requalification
       entry point, under G;
     - a generated diagnostic run on a cohort with no conditions;
     - a generated complete run on that cohort, gated on the diagnostic's
       digest.

     A `floor_qualified` generated-qualification record may name a
     successor on the same head (the complete leg after the below-floor
     leg), because a floor outcome spends no ranks and opens no grade
     (R7 ruling F1). This applies only to generated qualification records.
     The sealed-cohort successor stays governed by this ADR's own rule:
     exactly one `successor-1`, after the decision (decision 4). The
     diagnostic leg proves the diagnostic's mechanics on a real engine,
     not the comparison's power to discriminate, which rests on the unit
     refusals; on a generated attempt-1 envelope derived from the same head,
     the attempt-1 pin comparison is tautological (R7 ruling F3, a
     disclosure). The prompter, as custodian, compares that leg's output
     with the expected output by hand at O3 and records the comparison as
     an O3 evidence member (R7 ruling F4).
   - **Successor caller.** It never runs natively before attempt 2. That is
     a disclosed residual, covered by an end-to-end fake-engine test, the
     O2 diff review and the O8 review. Like the primary caller, it refuses
     both generated qualification cohorts by digest: the native
     qualification cohort (`w5_heldout_non_operational_cohort`) and, since
     R6m, the floor-qualification cohort
     (`w5_heldout_floor_qualification_cohort`; R7 ruling F5), and any root
     inside a qualification home. So no generated qualification can run
     either operational caller.
     The generated legs run under the v1 runtime offers that the
     operator-side mailbox helper renders at O3 and the operator reviews;
     O2 reviews only the renderer, and the rendered offers are retained and
     checked before O7 (O1 sequencing ruling; R9, O2 finding M5).
   - **Launcher rehearsal (D2).** The custodian launcher's export contract
     is proven by a rehearsal on a synthetic below-floor cohort through the
     operational path O7 uses, not by a qualification leg. It needs the H
     prior-refresh record, which needs NATIVE10's records, so it runs after
     O3 and before O7 (R9, O2 finding M3). The host must record
     `inconclusive_floor` and the export must be complete and equal to the
     manifest. Its record is never called floor-qualified.
   - **Census, role map and launcher.** The host import census and the
     role-source map are committed in the R phases and never rewritten.
     At O1 the custodian re-derives both from the frozen head and compares
     them, generates the diagnostic envelope, and produces the launcher
     revision. At O2 an independent reviewer re-derives both again and
     reviews them with the diagnostic envelope, that revision and the
     offer renderer. The H runtime envelope (v2) is generated after O3 from
     NATIVE10's records, and is reviewed with the launcher rehearsal before
     O7 activation.
6. **Implementation plan.** The plan is the spec's phases R1, R2, R3a, R3b,
   R4a, R4b, R4c, R5a, R5b and R6 to R8, and the fix phase R9 after the
   O2 review. Each is one dispatch with generated data and tests.
   - R4a is the operational caller.
   - R4b holds the recovery-record validators, moved ahead of O0 and the
     diagnostic.
   - R4c, added by R0C, holds the later records and the review's head. It
     runs before R5b and R6, which write through it.
   - The diagnostic is split into R5a (measurement) and R5b
     (orchestration).

## Scope and Non-Scope

In scope:

- W5 terminal handling and journal persistence;
- floor classification;
- the diagnostic;
- the recovery records and recovery ledger;
- the successor-1 launcher;
- generated qualification support;
- the carry-forward check;
- the launcher export contract.

Out of scope:

- `src/**`, except `w5` test modules under `src/test/unit/python/tools/`
  and `src/test/int/python/tools/`, and the test files that ADR 0245
  recorded, which stay frozen at their INV4 contents (spec section 8.1,
  item 4(c)). `src/test/support` and `src/test/fixtures` stay unchanged;
- the W2-closure modules and any new `tools/retrieval_evaluation*.py` file;
- the W5 treatment modules, their rank-guest overlays and the overlays'
  imports;
- the worker closure;
- the 11 publication-program files;
- the grading handoff and grade predecessor;
- grading rules and the cases;
- every sealed or private input.

The custodian launcher is out-of-tree. This ADR states its export
contract, and O2 reviews the revision that meets it.

This ADR changes no protocol threshold. It corrects the implementation to
the protocol's own wording.

## Rejected alternatives

- **Re-witness attempt 1's terminal under the new host path.** Its
  terminal is v1 and has no condition fields. The launcher run record
  shows that its journal was never exported and that the supervisor was
  removed. Re-witnessing would claim evidence that does not exist.
- **Record (b) as `inconclusive_floor` for attempt 1 by a precedence
  exception.** Precedence item 3 needs an observed shortfall and a complete
  ledger, and attempt 1 has neither as witnessed evidence. The protocol
  grants no exception.
- **Fold (b) into (c), with no successor.** This is rejected under the
  prompter's ruling. The shared defect is technical. A same-cohort
  successor with the corrected host path is the only way to witness the
  floor that the protocol requires.
- **Successor without a diagnostic.** A technical retry has no automatic
  authority (protocol lines 129-137), and the floor cause cannot be known
  without measurement.
- **A diagnostic in one process, or a parent/child split over one combined
  worker response.** Either way, one process holds query vectors, document
  vectors and file paths, which is a ranking capability.
- **A separate tokenizer for the diagnostic.** It would be a new model
  program with no proven equality to the worker's counts.
- **Diagnostic through the rank guest in a preflight-only mode.** This would
  put the rank login, the vector read path and, after a combined
  generation, both vector kinds in one process next to the sealed cohort.
  That is a fusion-ranking capability, in addition to the native and
  lexical capability that the measurement guest keeps and discloses.
- **Rebind W2 and W4 to the new head.** Their sealed cohorts are spent. The
  carry-forward check proves their closures unchanged instead.

## Consequences

- The host can close any rank terminal without inventing grade evidence,
  and no journal is lost to teardown in any deployment.
- The grade side stays byte-identical. Only the shared `attempt.py`,
  `launch.py` and the new floor module enter the grade role's closure.
- `classify_preflight` keeps one verdict enum. Condition names travel in
  terminal v2, and the diagnostic carries the counts.
- Spending attempt 1 does not by itself permit a rerun. Exactly one
  successor exists, and only on a reviewed (a) or (b) finding.
- Attempt 2's W5 result will be bound to the new head, while W2 and W4
  remain bound to `43d6659c` with a recorded carry-forward.
- In branch (b), W5's reviewed outcome is a witnessed `inconclusive_floor`,
  not a signal.
- The custodian launcher becomes part of the reviewed runtime surface for
  W5, because its export behavior decides what evidence survives.
- Once the recovery decision is written, the recovery head is final. A
  later code change cannot restart the sequence. It goes to the
  maintainer.

## This decision would be wrong if

Each item says how it would be detected. Spec section 10 assigns an owner
to each.

- **"Exactly one" or "every binding" was the reviewed floor.** The pinned
  runtime review receipt and result, or the cohort's custody records,
  adopted it, or case authors relied on it. Correcting it would then be a
  post-hoc protocol change. Detection: the rank-blind reviewer reads those
  records, and the result is branch (e).
- **Measurements are not deterministic, or the split differs from the
  guest.** Two diagnostics would then disagree on a clause, count or
  digest, or NATIVE10-B's gate or attempt 2's gate would refuse.
  Detection: the clause-by-clause comparison and the gate.
- **The diagnostic can rank by fusion, uses its native or lexical
  capability, or leaks.** Detection: the envelope review of the rendered
  container mounts and the measurement guest's privileges, the static, AST
  and output scans, and the host's validation of the guest's only output.
- **Attempt 1 exposed something.** Detection: the custodian's mechanical
  exposure scan finds a non-zero class.
- **Attempt 1's terminal came from other code.** Detection: the
  recomputed plan identity differs from `report.plan_sha256` or the
  approval pin. The integrity path then applies.
- **A journal copy survived after all.** Detection: the launcher run
  record or a later finding. Branch (d) or a new decision then applies.
- **W2 or W4 reach changed code dynamically.** Detection: the
  carry-forward dynamic-reach scan and the W4 entry attestation.
- **A new T rule, not the diagnosed defect, changes the result.**
  Detection: the reviewer's attribution of every `P_old` and `C`
  difference to a named ruling, and of every correction to a defect code.
- **The measurement guest smuggles information through its digest.**
  Detection, after the fact: attempt 2's gate recomputes the digest.
  Prevention rests on the O2 review of the guest's digest computation.
- **A lexical plan that the comparator refuses reaches preflight.**
  Detection: the generated stage-`evaluator` test, and the carry-forward
  check, which keeps the input loader and comparator byte-identical.
- **A fusion projection gap, or a zero-entry file that fusion measures, is
  a protocol technical fault.** Detection: the diagnostic's gap and
  zero-entry disclosures, which the rank-blind review records. Treating
  either as technical would need a new ruling.
- **The inventory allowance admits more than new `files` entries and
  cohort records,** apart from the one recorded ADR 0245 member, or lets
  an entry or record that INV2 or INV3 added change after INV4.
  Detection: the carry-forward check's failing cases and the O2
  reviewer's own reproduction.
- **An ADR 0245 path is in a W2, W4 or W5 closure, or the allowance admits
  more than ADR 0245 records.** That would include W4's sealed readback
  recomputing its whole-`tools` candidate set. Detection: the
  carry-forward check's ADR 0245 table and closure-exclusion items, the
  custodian's W4 attestation, and the O2 reproduction.
- **The decision binds a head other than the one its diagnostics ran on.**
  Detection: the review's recorded head, and the checks that tie it to the
  decision and to the diagnostics.
