# W5 primary attempt recovery (v1)

Status: selected by [ADR 0244](../adr/2026/12/0244-w5-primary-recovery.md),
as revised by phase CLOE-RC010-W5-PRIMARY-RECOVERY-DESIGN2, amended by
phase CLOE-RC010-W5REC-R0, amended again by phase
CLOE-RC010-W5REC-R0B after implementation phase R1 stopped, and amended by
phase CLOE-RC010-W5REC-R1B for the prompter's `T6` ruling. This spec
carries the mechanics of that ADR. It
amends the implementation of
[the matched held-out protocol](cloe-w5-matched-heldout-v1.md) ("the
protocol"); it changes none of the protocol's thresholds, cases, treatments
or grading rules. Every implementation phase below uses generated data
only. Each operator or custodian step on the sealed cohort (section 9)
needs its own operator approval. Appendix A records how the DESIGN2
revision disposes of each finding of the independent review of DESIGN1.
Appendix B records the dispositions of the DESIGN2 work review. Appendix C
records where the R0 amendment resolves each finding of the second
independent review, which passed with non-blocking findings. Appendix D
records why R1 stopped, the prompter's rulings on its findings, and where
the R0B amendment applies each ruling. R1 was held until the prompter
ruled on `T6`. The 2026-12-15 ruling removes `T6`, and phase
CLOE-RC010-W5REC-R1B applied it and lifted the hold (Appendix D, T6).
The operator-approved, docs-only phase CLOE-RC010-W5REC-R0C then amended
this spec and the ADR for three open items:

- the shapes of the O6 terminal disposition, the O8 review and the O9
  disposition;
- R4b's encoding of section 1, and of the comparison's `head` flag;
- the commits of phases INV2 to INV4 under
  [ADR 0245](../adr/2026/12/0245-retention-inventory-rationale-allowance.md)
  in the carry-forward check.

It adds implementation phase R4c. Appendix E records where each item is
resolved. Phase R5b stopped on two blockers. Phase CLOE-RC010-W5REC-R5b2
applied the prompter's two R5b rulings to sections 5.1 and 5.2 and to
the ADR, and implemented the diagnostic records and the ledger state
machine. It stopped again before container orchestration. Appendix G
records the rulings, what R5b2 implemented and why it stopped.

Implementation phase CLOE-RC010-W5REC-R3b (operator-approved by the
prompter) amended this spec and the ADR before it implemented R3b. The
amendment covers four items:

- the prompter's ruling on the section 3.3 gap that R3a raised: a
  journal-less partial event chain is copied;
- the extra owner keys that R3a needed, now named in section 8.1, item 6,
  and section 9;
- two line references to `ATTEMPT_1_RECORD`, corrected;
- R5b's write-time refusal of a diagnostic written after the decision.

Appendix F records each item and the readings R3b applied.

Implementation phase CLOE-RC010-W5REC-R6b (operator-approved by the
prompter) amended this spec and the ADR for the prompter's R6 rulings,
then implemented R6. The first R6 attempt stopped before any code on
blockers H1 to H7 and review findings F5 and F7. The rulings cover:

- the copied terminal as evidence member `terminal.json` (section 3.3);
- one observation for every spent attempt, with a `refusal` field and
  nullable digests (sections 3.3 and 3.4);
- the attempt 2 terminal's write point and failure rules (section 3.4);
- the O8 refusal when no evidence manifest exists (section 7.4.3);
- attempt 1's commitment source and the expected measurement digest
  (section 7.6).

Appendix H records the stop, the rulings, where each is applied and the
readings R6b adopted.

Implementation phase CLOE-RC010-W5REC-R8 (operator-approved by the
prompter) implemented the section 8.1 carry-forward check and closed the
docs obligations of the R7 and R6b rulings: the same-H successor for a
floor-qualified generated record, the NATIVE10-C disclosure and O3 hand
comparison, R7's owner keys in section 8.1 item 6, the confirmed H4
reading, and the R6m floor-cohort refusal wherever callers' refusals are
listed. Appendix I records the rulings, where each is applied, R8's plan
disposition, the readings R8 adopted (each a question for the prompter)
and the check's report on the recovery head.

Fix phase CLOE-RC010-W5REC-R9 (operator-approved by the prompter) follows
the failed O2 review of H `9662dcc5`. It splits the diagnostic runtime into
a database image and a guest image (envelope v2), states each image pin's
digest form, adds pre-spend checks of the database arguments and of the
on-disk worker sources and model root, gives every returned non-witness
rank result exactly one observation, and writes the O1 sequencing rulings
into sections 8.3 and 9. Appendix J records each finding, the readings R9
adopted, the open points for the prompter, and the re-pins. R9 makes a new
H, so O1 and O2 restart on it (section 9, restarts). R9B ran R9's gates and
records the prompter's rulings on R9's readings and open points in
Appendix J.6.

Fix phase CLOE-RC010-W5REC-R11 (operator-approved by the prompter under
delegated authority) follows the native NATIVE10-C run on H `7a2beb95`,
whose publication refused (section 8.3, finding). It gives the diagnostic
its own scoped PostgreSQL publication entry and child (section 5.2), and
names a host-observed stage failure's closed refusal code in a sibling of
the record (section 5.3). Appendix K records the finding, R11's readings,
its plan disposition and its re-pins. R11 makes a new H, so O1 to O3
restart on it (section 9, restarts).

Fix phase CLOE-RC010-W5REC-R12 (operator-approved by the prompter under
delegated authority) follows NATIVE10-C diagnostic 1 on H `b9caf7d9`,
which published and then ended `measurement_guest_requests` (section 8.3,
finding). The diagnostic's publication now gives its root-written
publication members to the guest, as both primary flows do (section 5.2).
Appendix K (K.7 to K.10) records the finding, R12's audit of every tree a
diagnostic guest mounts and of P's PostgreSQL grants, its plan disposition
and its re-pins. W5REC-R12 makes a new H, so O1 to O3 restart on it
(section 9, restarts).

Fix phase CLOE-RC010-W5REC-R13 (operator-approved by the prompter under
delegated authority) follows NATIVE10-C diagnostic 1 on H `11cb31e6`,
which passed publication, P-requests, admission and both modes, and then
ended `measurement_guest_measure` (section 8.3, finding). The controller
now mints one privacy scope id per run and writes it into both of P's
stage inputs, and P builds its private marker scope under it (section
5.1, Appendix G.10 readings R1 and R10). Appendix K (K.11 to K.14) records
the finding, the privacy reasoning, R13's audit of P's two-process path,
its plan disposition and its re-pins. W5REC-R13 makes a new H, so O1 to O3
restart on it (section 9, restarts).

## 0. Terms

- **Attempt 1** is the spent reservation `primary-<P>.json` on frozen
  candidate `43d6659c`. **Attempt 2** is `successor-1-<S1>.json` on the new
  head **H**. Protocol line 129 makes "the first complete admissible
  attempt" the primary, so the word *primary* is a protocol label, not a
  slot name (section 7.5).
- **Deployments.** The same in-tree entry point runs in three contexts.
  - **D1** is the in-tree operational path with a host `roles_root`.
    `w5_heldout_native_owner.py:192` calls `run_docker_native_study` with
    no outer supervisor (`verify_outer_authority` is `None`, `:142,153`).
    The rank guest's `/attempt` is `<roles_root>/shared-attempt`, created by
    `w5_generated_role_roots.py:31-35` from
    `w5_heldout_operational_provisioner.py:220`, and the sequential
    supervisor reads the journal from that host directory
    (`w5_native_sequential_supervisor.py:112-118`).
  - **D2** is the custodian's out-of-tree Linux supervisor launcher. It
    mounts the entry point's `roles_root` and `work_root` as private tmpfs
    inside a privileged supervisor container, because guest UID ownership
    changes do not work on the macOS file share. After the entry point
    exits it exports named members and removes the supervisor. Attempt 1
    ran under D2.
  - **G** is in-tree generated qualification
    (`run_w5_generated_qualification.py`), whose outer supervisor container
    has a tmpfs `/work` and a closed list of read-only host binds
    (`w5_generated_supervisor_envelope.py:8-29`).
- **Ledgers.**
  - The **reservation ledger** is the existing operational ledger root. It
    holds reservation slots only: `primary-<P>.json` and, later,
    `successor-1-<S1>.json`. Nothing else in this spec writes there.
  - The **recovery ledger** is a new custodian-owned root. It is
    append-only, members are exclusive-create, mode 0600 and never
    rewritten, and it shares no backing with the reservation ledger,
    authorization root, outboxes, evidence roots, cohort inputs or role
    roots. Every recovery record is named `w5r-*` and lives there. No
    in-tree census lists either ledger by prefix except
    `w5_heldout_qualification_owner.py:245-246` (generated qualification
    home only) and the stage probe at
    `w5_heldout_qualification_diagnostic.py:103-104`. Neither is affected,
    because no `w5r-*` record is written into a qualification home.

## 1. Attempt 1 record

| Field | Value |
|---|---|
| Candidate | `43d6659c` |
| Label | attempt 1 |
| Slot | `primary-<P>.json`, P = `sha256("cloe-w5-matched-heldout-v1\n<cohort>\n")` (`tools/w5_heldout_primary_reservation.py:10-30`) |
| Deployment | D2: custodian launcher sha256 `904bd828…`. The generated rehearsals used the same launcher at `064cd612…` with a 60 s wait timeout. |
| Guest terminal | v1; mode `held_out`; stage `cleanup`; status `inconclusive_floor`; 72 planned, 0 ranked, 0 refused; cleanup `proven`; journal digest and owner present |
| Host witness | Refused with `w5_native_rank_report` after passing the checks listed below; journal digest never observed; grade not run |
| Implied by `43d6659c` code | preflight `below_floor`; 72 `unstarted` rows in schedule order; event chain `prepared` then `closed`; guest-side journal readback passed. Postflight is `verified` or `technical_failure`; which one is unwitnessed. |
| Journal | Not exported: the launcher exported only `shared-rank-authority/terminal-<plan>.json` and then removed the supervisor, so no copy survives. This is recorded custodian evidence held privately; O0 verifies it from the launcher run record (section 6). |
| Initial classification | `incomplete_technical` (independent review) |
| Exposure | `none`: no score, rank or metric |

**What the witness verified before refusing**
(`tools/w5_native_rank_exit_witness.py`):

- `:31-33`: the approved container identity, exit code 0, no OOM and no
  interrupt;
- `:34-35`: the plan's identity equals the approved plan digest, and the
  plan has a split runtime;
- `:37-42`: rank and worker cleanup, and the host backing of the rank
  authority;
- `:44-50`: the terminal's canonical bytes, schema
  `cloe-w5-matched-ranking-terminal-v1`, the plan's mode, and stage
  `cleanup`.

The code `w5_native_rank_report` has two sources: the report key-set check
at `:51-52`, and the gate at `:53-57`, which tests the plan digest, status
`ranking_complete`, cleanup and the 72/64/8 counts in one predicate. The
refusal alone therefore does not show that `report.plan_sha256` matched.
O0's provenance record settles that by recomputation (section 6).

**Why the "implied" row holds** (`43d6659c` code):

- `inconclusive_floor` at stage `cleanup` requires journal preflight
  `below_floor` (`tools/retrieval_w5_matched_launch.py:271-280`).
- With that preflight, `_plan_next` never issues a slot
  (`tools/retrieval_w5_matched_attempt.py:223`).
- `_seal_ranking` fills every slot with `unstarted` (`:382`).
- `ClosedRanking.revalidate` re-reads the published bytes under the digest
  before the terminal is written (`:396`).
- `close` turns postflight into `technical_failure` on an `OSError`
  (`:369-371`). A postflight of `inadmissible` would have produced status
  `inadmissible` (`launch.py:277-278`), so it is excluded.

The recovery ledger never rewrites this record. Section 7 appends
dispositions after it.

**Ledger transcription (confirmed by R0C).** Disposition-1 (section 6)
carries this record in two places. Candidate, slot, initial
classification and exposure are its top-level fields `candidate_commit`
(the full `43d6659c2cf4843b4bc9f41ed69999ef3203efbe`),
`reservation_slot`, `classification` and `exposure`. Every other row is in
its `attempt_record` field, which must equal this object exactly as
canonical JSON (`ATTEMPT_1_RECORD`, `tools/w5_recovery_records.py:53-64`):

```json
{"deployment":"D2","guest_terminal":{"cleanup":"proven","journal_digest":"present","journal_owner":"present","mode":"held_out","planned":72,"ranked":0,"refused":0,"stage":"cleanup","status":"inconclusive_floor","version":1},"host_witness":{"grade":"not_run","journal_digest":"not_observed","refusal":"w5_native_rank_report"},"implied":{"events":["prepared","closed"],"journal_readback":"passed","postflight":"verified_or_technical_failure_unwitnessed","preflight":"below_floor","rows":{"count":72,"order":"schedule","state":"unstarted"}},"journal":"not_exported","label":"attempt 1"}
```

Its canonical bytes are 583 bytes long, with SHA-256
`d231c73c165808fd4a80237612c5336f30089a8e14ba68c518584edca5b330f6`.

Three things in the table are deliberately not transcribed:

- **The launcher digest.** This section gives it only as the prefix
  `904bd828…`. Its full value is in the O0 launcher record
  (`launcher_sha256`), which disposition-1 names by digest. No validator
  compares that value with the prefix, because the section 6 shapes are
  frozen. The section 7.1 reviewer checks it instead.
- **The rehearsal launcher** (`064cd612…`, 60 s timeout). It describes the
  generated rehearsals, not attempt 1.
- **The witness's passed checks.** They are code citations, not observed
  values, and the section 7.1 reviewer reads them here.

No transcribed value contradicts the table. This shape is final. Changing
it would also invalidate any disposition-1 that O0 has already written, so
no later phase changes `ATTEMPT_1_RECORD`. R4c adds a test that the JSON
above equals it (section 9).

## 2. Exposure states

The recovery ledger records each attempt with one state from this closed
set:

- `none`;
- `ranks_produced_unopened`: a journal holding ranked rows was retained by
  digest and never parsed;
- `ranks_opened`;
- `scores_exposed`.

Each diagnostic adds a cohort-level `structural_floor_disclosure` entry.
It is not an attempt exposure state. Section 5.4 records the query
encoding that each diagnostic performs.

## 3. Host terminal handling

### 3.1 Guest terminal and launch mapping

**Schemas.** A `ranking_complete` terminal keeps schema
`cloe-w5-matched-ranking-terminal-v1` and its exact v1 key set. Every other
status writes `cloe-w5-matched-ranking-terminal-v2`. Keeping complete
terminals at v1 keeps every grade-side reader byte-identical (section 8.1,
item 6). V2 keeps the v1 keys `schema`, `mode`, `stage` and `report`, and
`MatchedRankingTerminal` does not change. It adds these top-level keys:

- `preflight` and `postflight`: the journal's enum values, or `null` if no
  journal was opened;
- `detailed_preflight`: the verdict of the detailed evaluation below, or
  `null`;
- `floor_conditions` and `technical_conditions`: sorted lists of condition
  names from section 4. They hold names only, never counts;
- `measurement_sha256`: the section 4.4 digest, or `null`.

**Detailed evaluation.** After it constructs `MatchedAttempt`, and before
the `run_next` loop, launch calls the floor module's detailed evaluation
on the same `pair`, `runtime.fit`, `runtime.baselines` and
`runtime.postgres` that it already holds
(`retrieval_w5_matched_launch.py:231-260`). The evaluation returns the
verdict, the condition names, the reachability detail (section 4.3) and
the measurement digest. `MatchedAttempt` gains no attribute, property or
method for this purpose (section 8.1, item 6).

**Gate before slot 1.** Launch calls `run_next` only if all of these hold:

- the journal preflight is `ready`;
- the detailed verdict is `ready`;
- the approved plan's `expected_measurement_sha256` (section 7.6) is absent
  or equals the evaluated digest.

Otherwise launch issues no slot. The unchanged `attempt.close(postflight=Postflight.VERIFIED)`
at `launch.py:269` closes the attempt; `close` may still lower that
postflight as at `43d6659c` (`attempt.py:361-371`). The journal then holds
72 `unstarted` rows, as it does for any non-ready preflight.

**`T10` is evaluated whenever the detailed evaluation runs and the approved
plan carries an expected digest,** whatever the journal preflight and the
detailed verdict. It holds if the evaluated digest differs from the
expected one or is `null` (no fit). It is added to `technical_conditions`.
With no expected digest, `T10` is never evaluated. The detailed evaluation
runs only after `MatchedAttempt` is constructed. A failure before that (at
stage `evaluator` or `runtime`, or while constructing the attempt) leaves
`technical_conditions` empty and `measurement_sha256` `null` even when an
expected digest is present. Gating is unaffected, because no slot can be
issued on that path, and the status is `technical_failure` (or a more
severe status under the mapping below).

**Launch allowance.** The gate is built inside the item 6 bound of section
8.1 as follows. Line numbers are `43d6659c` lines of
`tools/retrieval_w5_matched_launch.py`.

1. **Initializer.** Exactly one statement is inserted immediately before
   the outer `try` at `:224`. It binds the v2 locals (the detailed verdict,
   `floor_conditions`, `technical_conditions` and `measurement_sha256`) to
   `None` or `()`. The terminal writer in the `finally` at `:281-300` can
   therefore read them even when the failure comes at stage `evaluator` or
   `runtime`. The initializer at `:221` is not replaced.
2. **Detailed evaluation and gate.** Inserted statements inside the inner
   `try` at `:262`, before the loop, compute the detailed evaluation, bind
   the v2 locals from its result, and bind one gate name. An exception
   there reaches the unchanged `except BaseException` at `:266-268`, which
   closes the journal with postflight `technical_failure`.
3. **One guarded loop.** The `while` at `:263-264` is replaced by exactly
   one `if <gate name>:` with no `else`. Its body is the `while` statement,
   `ast.dump`-identical to `:263-264`. No other `run_next` call exists in
   the module.
4. **Replaced statements.** Only these are replaced: the status mapping at
   `:271-280`; the cleanup override at `:287-288`; and the publish at
   `:298-300`, which writes v1 for `ranking_complete` and v2 otherwise.
5. **Exception path.** The mapping at `:271-280` runs only when the `with`
   block exits normally. When `run_next` raises (for example on a
   forbidden-work latch), `:266-268` closes the journal and re-raises, and
   `close` may lower the postflight to `inadmissible`
   (`attempt.py:361-362,366-368`). The mapping is then skipped, and `status` keeps
   `technical_failure` from `:221`. The replaced cleanup override at
   `:287-288`, which runs in the `finally` on every path once the runtime
   was entered, therefore applies mapping steps 1 and 2 itself whenever
   `journal` is not `None`: postflight or preflight `inadmissible` gives
   `inadmissible`; otherwise an unproven cleanup gives
   `cleanup_unverified`. When `journal` is `None`, it applies step 2 only.
   An integrity finding is therefore never reported as
   `technical_failure` on the exception path.

Every other statement of `run_matched_ranking` stays `ast.dump`-identical
and in order. That includes `:221`, `:265`, `:266-268`, `:269`, `:289-297`
and the nested `rank()` and `current()`.

The inserted statements are bounded by an allow-list, not only by
prohibitions:

- each is an assignment whose targets are names from a closed set that R2
  fixes: the v2 locals and the gate name. No inserted statement binds any
  other name. In particular, none rebinds `rank`, `current`, `attempt`,
  `journal`, `pair`, `runtime`, `status`, `stage`, `cleanup`,
  `runtime_entered` or `start`;
- the only calls they contain are calls to names imported from
  `retrieval_w5_matched_floor`. None calls `rank`, `runtime.baselines.rank`,
  any `execute_matched_*` function, `runtime.read_exact` or any method of
  `attempt`;
- they assign to no attribute or subscript of any object;
- they read only `pair`, `runtime.fit`, `runtime.baselines`,
  `runtime.postgres`, `plan.expected_measurement_sha256`,
  `expected_plan_sha256` (the detailed `T7` test, section 4.2),
  `attempt.preflight` (a read-only property, `attempt.py:215-217`), the
  `Preflight` enum, the `FitObservation` class (which `launch.py:19`
  already imports, and which the floor module takes as a parameter;
  section 8.1, item 6), the v2 locals and the evaluation's result.

The replaced mapping and cleanup override assign only `status` and call
nothing except the builtins `all`, `any` and `sum`. Step 5's count of 64
`ranked` plus 8 `control_checked` events is checked with `sum` over
`journal.events`, as the terminal writer at `:289-297` already does; it is
not inferred from slot order. The replaced publish calls
nothing that `:298-300` does not already call, apart from the builtins
`sorted` and `list`. R8 pins these allowances as checker constants
(section 8.1, item 6).

**What R2 fixed (phase CLOE-RC010-W5REC-R2).**

- The closed name set is `detailed_verdict`, `floor_conditions`,
  `technical_conditions`, `measurement_sha256` and the gate name
  `ranking_gate`.
- The one floor name that launch imports and calls is `launch_preflight`.
  It is added to the module body as one `from retrieval_w5_matched_floor
  import launch_preflight` statement, the import that the allow-list above
  presupposes. It runs the detailed evaluation and returns the verdict, the
  floor names, the technical names and the digest. It adds `T10` to the
  technical names exactly as stated above, and does not fold it into the
  verdict. Launch is its only caller, so `T10` is still evaluated only for
  launch (section 4.1).
- The initializer binds all four v2 locals to `None`, and the publish writes
  `sorted(... or ())`. A `()` initializer is typed as an empty tuple by
  mypy, so the later binding would not type-check.
- Step 4 is read literally: both preflights must be `below_floor`. A journal
  `ready` with a detailed `below_floor` cannot occur, because a detailed
  `F3` needs a `False` boolean, which makes the journal `below_floor` too.
  An `F3` code against a `True` boolean is `T9`. If the case were forced, it
  would map to `technical_failure` under step 6, with no slot issued.
- The pinned statement paths, by `43d6659c` index, are in
  `retrieval_w5_matched_launch_allowance.unit.test.py`:
  - inserted: the initializer, and the two statements before the guarded
    loop;
  - replaced: the `while`, the mapping, the cleanup override and the
    publish.
- **Rank-plan wire.** `asdict(MatchedLaunchPlan)` now carries
  `"expected_measurement_sha256": null`. The unchanged
  `retrieval_w5_matched_rank_plan` decoder requires the dataclass's exact
  field set, so a rank-plan wire written before R2 is refused with
  `rank_plan:missing_fields`. No in-tree path decodes attempt 1's plan
  with H code. O0 recomputes that identity at `43d6659c` (section 6), and
  attempt 2's plan is issued on H.

**Status mapping** (`retrieval_w5_matched_launch.py`) applies the protocol's
precedence (protocol lines 244-256) in this order:

1. Postflight `inadmissible` or preflight `inadmissible` gives
   `inadmissible`, whatever the cleanup result. The terminal's `cleanup`
   field still records an unverified cleanup, so an integrity or
   forbidden-work finding is never masked. This reverses the `43d6659c`
   order, in which `cleanup_unverified` overwrites every status
   (`launch.py:287-288`).
2. Otherwise, if cleanup is not proven, the status is
   `cleanup_unverified`. Like `technical_failure`, it is a protocol
   `incomplete_technical` outcome.
3. Otherwise, the status is `technical_failure` if any of these is
   `technical_failure`: the journal preflight, the journal postflight, or
   the detailed verdict. `T10` gives the same status.
4. Otherwise, journal and detailed preflight both `below_floor` give
   `inconclusive_floor`, but only if every event is `unstarted`,
   `floor_conditions` is non-empty and `technical_conditions` is empty.
   Otherwise the status is `technical_failure`.
5. Otherwise, the status is `ranking_complete` if all of these hold:
   journal and detailed preflight both `ready`, postflight `verified`, and
   64 `ranked` plus 8 `control_checked` events.
6. Anything else gives `technical_failure`.

The detailed verdict is never less severe than the journal preflight.
Both evaluate the same `pair` and `fit`. The detailed evaluation only
splits an unreachable baseline into F or T names, and it adds `T9` and
`T10`. The two evaluations apply the same `T7` test, except that only the
detailed one also requires the shortfall binding's plan digest to equal
`expected_plan_sha256`. The one case where they could differ, a fit bound
to another plan digest, is refused while `MatchedAttempt` is constructed
and never reaches either evaluation in launch (section 4.2). If the
detailed verdict is more severe, steps 3 and 4 take the more severe one.

The journal schema `cloe-w5-matched-ranking-v1` does not change.

**Second `classify_preflight` caller.** On the partial-generation path,
`w5_native_rank_worker.py:109` requires `classify_preflight` to return
`BELOW_FLOOR` before `MatchedAttempt` exists. R1 changes that predicate to
"not `READY`".

- A partial fit with any T condition then reaches launch, which constructs
  the attempt.
- That attempt's journal records preflight `technical_failure`, so no slot
  is issued.
- The rank guest closes at stage `cleanup` with status `technical_failure`
  and a terminal v2 that carries the condition names.
- The `__init__` check (`attempt.py:205`) becomes "a shortfall-bound fit is
  not `READY`". Under the section 4 rules this is an invariant, because a
  partial fit always carries `F8` or `T7`.
- A partial fit with `T7` (no `F8`) is one such technical fit. The floor
  module evaluates it among the technical conditions, so it classifies
  `technical_failure`. It passes the worker predicate, reaches launch, and
  closes as a `technical_failure` terminal v2 that names `T7`. No place
  refuses it before the attempt exists.
- The tests are split by phase (Appendix D, N4). R1 tests this path up to
  the journal close with 72 `unstarted` rows, because the terminal v2 does
  not exist before R2. R2 tests that the terminal v2 names `T7`.

### 3.2 Host acceptance

The host accepts exactly these statuses: `ranking_complete`,
`inconclusive_floor`, `technical_failure`, `inadmissible` and
`cleanup_unverified`.

- `issue_rank_exit_evidence` is unchanged. It accepts only a v1
  `ranking_complete` terminal and produces `RankExitEvidence`.
- A new `issue_rank_terminal_evidence`, in the same module, accepts only a
  v2 terminal with any other status and produces `RankTerminalEvidence`.
  No grade binder, grade plan or grading handoff accepts that type.
- `retrieval_w5_matched_grading_handoff.py` and
  `w5_generated_grade_predecessor.py` stay byte-identical. Both accept only
  v1 `ranking_complete`. R2 adds tests that both refuse every v2 terminal.

### 3.3 Journal persistence before teardown

The journal-persistence requirement holds in every deployment. The rank
guest has no evidence mount and does not change. The copy is made on the
owner side, by the sequential supervisor (an `owner`-role module).

**Evidence root.** It is a fresh, empty, custodian-owned directory for one
attempt, distinct from, and sharing no backing with, `roles_root`,
`work_root`, cohort inputs, both ledgers, the outbox and the authorization
root.

- **D1:** a host directory named by a new provisioning field
  `evidence_root` (provisioning record v5). The provisioning parser
  refuses it unless it is empty and non-overlapping, as it already does for
  `work_root`.
- **D2:** the same field names a directory inside the supervisor container.
  The custodian launcher **must** export every member of that directory
  together with the terminal, before it removes the supervisor. Its run
  record lists each exported member with its SHA-256 digest. A launcher
  revision that does this is reviewed at O2 (section 9).
  R8 readings, flagged for the prompter (Appendix I.4), which the ops doc
  "Custodian launcher export contract (D2)" restates:
  - the export runs on every exit path of the entry point, including a
    raise, an interrupt and a non-zero exit, not only after a clean exit;
  - a failed or incomplete export leaves the supervisor in place, under
    ADR 0244's "No destruction" rule, and the run record says so;
  - the run record also carries the evidence manifest's digest (or `null`
    when no manifest exists) and whether the supervisor was removed.

  Ruling P4 (Appendix J.6): the out-of-tree custodian launcher
  (`eccca0a7…`) keeps the supervisor whenever the ledger shows a spend and
  no export manifest exists (O2 finding M4, `ledger_spend`). This section
  cites that behaviour; it states no residual. J.5 supersedes launcher v2,
  so the launcher revision the custodian produces at O1 for the new H must
  keep that behaviour, and the O2 review of that revision checks it.
- **G:** the outer supervisor envelope gains exactly one writable member,
  `rank-evidence`. It is bound read-write to a fresh, empty host directory
  at one fixed container path outside `/inputs`, set by R3a. No role guest
  mounts it, and it is the outer container's only writable host bind. The
  rendered create command and the realized-mount verifier expect it
  exactly.

**Copy.** After the rank guest exits, and before any role root, scratch
space or supervisor tmpfs is removed, the sequential supervisor copies
these from `roots.attempt` into the evidence root:

- `ranking/matched-ranking.json`;
- every member under `ranking/events/`, which `MatchedJournal` writes as
  `.lock` and `NNNNN.json` (`retrieval_w5_matched_journal.py:19-37`).

It also writes `evidence-manifest.json`, which lists each copied member
with its digest. Since R6b it also copies the terminal (ruling H1,
Appendix H):

- the terminal bytes become member `terminal.json`, exclusive-create,
  mode 0600, read back and digest-checked;
- the manifest lists it as its last row, `{path: "terminal.json",
  sha256: terminal_sha256}`, under the digest it already records;
- the row exists exactly when `terminal_sha256` is non-null, and
  `parse_manifest` and the census refuse any other combination.

- Copies are exclusive-create and mode 0600. Each is read back and
  digest-checked.
- The journal copy must match the terminal's `journal_sha256`.
- If no journal exists, the manifest records the journal as absent
  (`journal_sha256` is `null`). It still lists every existing event-chain
  member, which the supervisor still copies (prompter ruling, Appendix F,
  F1):
  - `ranking/events/.lock` and the contiguous `NNNNN.json` chain from
    `00000.json`, when the guest was interrupted after `MatchedJournal`
    started the chain and before the journal was written;
  - nothing, when no chain was started (the guest stopped before
    `MatchedAttempt`).

  Such evidence supports no outcome other than `incomplete_technical` or
  `inadmissible`. A directory that `MatchedJournal` could not have written
  still refuses the copy, and the evidence root stays empty. That covers a
  gap in the chain, an unknown or non-regular member, a symlink, and rows
  without `.lock`. So does a terminal that names a journal that is absent.
  An empty root supports the same two outcomes only.

**Re-read.** After the copy, the host reads only the evidence-root copies.

- D1 and G re-read them after teardown. In G that is after the outer
  container is gone. They re-check each digest against the manifest.
- In D2, the custodian compares the exported members' digests with the
  manifest and the launcher run record at O8 (section 9).
- NATIVE10-A proves that the copies survive teardown in G and through the
  launcher's export (section 8.3).

**What happens next depends on the terminal:**

- **`ranking_complete`:** the grade path does not change. It still reads
  the journal from `roots.attempt`, as the `43d6659c` supervisor does
  (`:112-118` and `:120-138`). The evidence copy is retained by digest.
  - The exposure state is `ranks_produced_unopened` at rank exit.
  - It becomes `ranks_opened` when the grade authorization is issued and
    the grade guest receives the journal.
  - It becomes `scores_exposed` when any assessment value or metric is
    emitted.
- **Any other status except `inconclusive_floor`:** the host keeps the
  copy by digest and does not parse it. The exposure state is
  `ranks_produced_unopened` if the terminal reports `ranked_slots > 0`,
  and `none` otherwise. One more case raises it (Appendix F, reading R2):
  - when no journal was persisted, the terminal's `ranked_slots` is counted
    from a journal that does not exist, so it reads 0;
  - the copied chain can still hold `observed` events with ranks;
  - so a journal-less chain with more than two events is
    `ranks_produced_unopened`. Two events (`prepared`, then `admitted` or
    `closed`) hold no rank.
- **`inconclusive_floor`:** the host parses the copy and requires all of
  the following:
  - schema `cloe-w5-matched-ranking-v1`;
  - `evaluation_sha256`, `cases_sha256` and `grading_sha256` equal to the
    launch plan's `InputCommitment` (`retrieval_w5_matched_inputs.py:50-57`).
    The commitment has no publication-pair digest, so the journal's
    `publication_pair_sha256` is checked against the `prepared` event's
    `publication_pair_sha256` instead (see the residual below);
  - preflight `below_floor` and postflight `verified`;
  - exactly 72 rows, in the schedule order recomputed from ordinals 1-24
    and the design module's fixed permutation order;
  - every row `unstarted`, with empty hits, null coverage, effective mode
    and observed publication, `refusal_correct` null and `fallback` false;
  - an event chain that `revalidate_event_seal`
    (`retrieval_w5_matched_journal.py:73`) accepts against the journal's
    `event_seal`, called **without** `expected_events`. With
    `expected_events`, the module compares whole canonical payloads
    (`:62-67`), and the host does not hold the run-dependent pin objects
    that those payloads carry. The host then reads the two events and
    checks them field by field:
    - exactly two events, `prepared` then `closed`;
    - `prepared` has exactly the key set that `_prepared_event` writes with
      a launch plan (`retrieval_w5_matched_attempt.py:165-179`):
      `evaluation_sha256` equal to the commitment, `publication_pair_sha256`
      equal to the journal's, `sqlite_preflight`, `postgres_preflight`,
      preflight `below_floor`, `planned_slots` 72, and
      `launch_plan_sha256` equal to the approved plan digest;
    - `closed` has exactly the key set of `_closed_event` (`:182-189`):
      postflight `verified`, `observed_slots` 0, `pending_slot` false, and
      `sqlite_postflight` and `postgres_postflight` equal to the
      `prepared` event's `sqlite_preflight` and `postgres_preflight`.

  The schedule recomputation is case-free. It is a new helper outside
  `retrieval_w5_matched_design.py`, and a test proves it equal to
  `plan_slots` on generated cases.

  **Residual: the pair digest is internally consistent, not externally
  anchored.** Neither `InputCommitment` nor `MatchedLaunchPlan` carries a
  publication-pair digest, so the host checks only that the journal and
  its `prepared` event agree. The pair binding stays guest-attested, as it
  is on the `43d6659c` complete path. This residual is disclosed (section
  10). It does not decide a floor, because the floor names come from the
  detailed evaluation, and on attempt 2 the `T10` gate binds the
  run-independent measurement digest.

For an `inconclusive_floor` terminal, the host also verifies these before
accepting it:

- the guest exited 0, with no OOM and no interrupt;
- the terminal is v2, at stage `cleanup`, with cleanup `proven`, counts
  72/0/0, journal and detailed preflight `below_floor`, postflight
  `verified`, a non-empty `floor_conditions` and an empty
  `technical_conditions`;
- the rank authority holds exactly `reservation-<plan>.json`,
  `native-custody-<plan>.json` (the rank custody envelope that
  `execute_rank` publishes before ranking, which the grade path reads)
  and `terminal-<plan>.json`; nothing else is tolerated (ruling N10-1,
  Appendix J.7);
- the grade authority and assessment roots are empty;
- rank-container and worker cleanup is verified.

Any failure in these checks makes the host record a `technical_failure`
observation, not a floor observation.

A lowered floor keeps the terminal-count exposure rule, with one
exception (Appendix F, reading R7):

- The host has parsed the floor journal, and its census, journal shape or
  row-state checks fail. That is more than two events, or a row that is
  not `unstarted`.
- The copies may then hold ranks that the terminal's 72/0/0 counts
  denied, so the observation records `ranks_produced_unopened`.
- A floor lowered by a pre-teardown fact, or by a binding, schedule or
  chain check after all 72 rows were verified `unstarted`, records `none`
  unless the terminal reports ranked slots.

**Retention.** Each evidence copy is held under custodian custody by
digest.

- A journal with ranked rows is never opened outside the grade path, and
  neither is a journal-less event chain.
- A floor journal, whose rows are all `unstarted` and hold no ranks, is
  opened only for the checks above.
- No copy is destroyed under this ADR. Protocol line 222 retains original
  ranks for any graded attempt, and lines 136-137 require all earlier
  attempts and exposure states to be recorded.
- Any later destruction needs a recorded maintainer decision that cites
  those lines and is appended to the recovery ledger.

**What R3b fixed (phase CLOE-RC010-W5REC-R3b).**

- **Two stages.** The floor checks run in two stages (Appendix F, reading
  R1).
  - Before teardown, the owner-side `issue_rank_terminal_evidence` checks
    the exit, the terminal shape, the authority roots and the cleanup. It
    records the first failure as `floor_precheck`.
  - After teardown, the host parses the copies (`w5_rank_floor_journal`).
  - The split exists because `revalidate_event_seal` requires the copies
    to be owned by the reading user. In G that user is the host user, not
    the root-run supervisor.
- **Witness record.** It is canonical JSON with schema
  `cloe-w5-rank-terminal-witness-v1`, and it holds digests only:
  - the plan, terminal, manifest and commitment digests;
  - the terminal's status, stage, cleanup, counts, journal digest, three
    flights, condition names and measurement digest;
  - the exit code, the OOM and interrupt flags,
    `process_cleanup_verified` and `floor_precheck`.

  The witness records the exit and cleanup facts for every status rather
  than raising on them (reading R3). Any of these facts still lowers a
  floor.
- **Refusal codes.** Each failed floor check lowers the observation to
  `technical_failure` with its own `w5_rank_floor_*` code: `exit`,
  `terminal`, `journal_absent`, `process_cleanup`, `roots_unreadable`,
  `rank_authority`, `grade_authority`, `assessment`, `event_census`,
  `journal_shape`, `journal_binding`, `journal_flight`, `rows`,
  `schedule`, `event_seal`, `event_kinds`, `event_keys`,
  `prepared_binding`, `prepared`, `launch_plan`, `closed` and
  `postflight_pins`.
- **Schedule helper.** `matched_schedule()` in `w5_rank_floor_journal`
  imports only `Arm` from the design module.
- **Supervisor branch.** A v2 terminal with persisted evidence goes to
  the new witness. Every other terminal still goes to the unchanged
  `issue_rank_exit_evidence`, including a v2 terminal without an evidence
  root (the synthetic rehearsal).
- **Grade stays closed.** `run_separate_roles` returns the witness record
  with no transition, observer admission, grade authorization or grade
  plan (section 3.4).

**What R6b adds: every spent attempt is observed (R4a rulings; R6 rulings
H1 and H3).** An attempt is a spent slot. After the verified teardown the
caller writes exactly one outbox observation for each spent attempt, unless
the run entered the grade path (section 3.4). It takes the first of these
that applies:

- **A returned witness.** `accept_rank_terminal` binds it to the copies,
  as R3b does. If it refuses, the host records a no-witness observation
  (below) with the witness's refusal code (R4a ruling 2).
- **The owner raised and the copies hold a terminal** (R4a ruling 1,
  ruling H1). The host reads `terminal.json` from the evidence root under
  its manifest digest, never the guest's live return. It parses only what
  the witness already parses: the v2 shape rules, or the v1 complete shape
  that `issue_rank_exit_evidence` accepts. The pre-teardown facts (exit
  code, OOM, interrupt, process cleanup, authority roots) are unknown, so
  the observation never keeps a floor or a complete ranking:

  | Copied terminal | Observed status | Counts | Refusal |
  |---|---|---|---|
  | v2 `inconclusive_floor` | `technical_failure` | the terminal's | `w5_rank_terminal_copied` |
  | v2 `technical_failure`, `inadmissible`, `cleanup_unverified` | kept | the terminal's | `w5_rank_terminal_copied` |
  | v1 `ranking_complete` | `technical_failure` | none (no witness) | `w5_rank_terminal_complete_unwitnessed` |

  Exposure on this path follows the terminal-count rule and reading R2.
  A lowered floor's journal still goes through `verify_floor_rows`, which
  the witness already runs; if it fails, reading R7 gives
  `ranks_produced_unopened` (plan-review finding F3). Host readings here
  only raise the exposure.
- **No witness** (reading R8; R4a ruling 2; ruling H3). The witness
  refused, the copies hold no terminal, or the copied terminal does not
  parse. The observation counts nothing (`technical_failure`, null
  counts, no condition names, null measurement) and carries the refusal
  code. Its exposure comes from the copied census without parsing: a
  journal, or a journal-less chain of more than two events, gives
  `ranks_produced_unopened`. After rank approval, copies that are empty,
  unreadable or bound to another plan also give `ranks_produced_unopened`,
  with a null manifest digest. They show nothing, which is not evidence
  that nothing was ranked (Appendix H, reading H.4.4).
- **No rank approval yet.** A failure after the spend and before the rank
  pins were approved gives a no-witness observation with null plan,
  manifest and rank-observation digests, and exposure `none`.

A failure before the slot is spent is a refusal and gets no observation.
The `describe_rank_evidence` note is always added to the raised error.

**The writable bind in G.** That bind goes into a `--privileged` outer
container. The risk is accepted and bounded:

- the bind is the only writable host member;
- after teardown, the host requires the directory's exact member census,
  by path relative to the evidence root, and nothing else:
  - `evidence-manifest.json`;
  - `terminal.json`, exactly when the manifest's `terminal_sha256` is
    non-null (ruling H1);
  - if the manifest lists any chain member: the directories `ranking/` and
    `ranking/events/`, the journal `ranking/matched-ranking.json` if the
    manifest names one, the lock `ranking/events/.lock`, and exactly the
    `ranking/events/NNNNN.json` members that the manifest lists. For an
    `inconclusive_floor` terminal those are exactly `00000.json` and
    `00001.json`. A manifest that lists only the terminal (a guest that
    stopped before `MatchedAttempt`) has neither directory;
  - the floor census in `verify_floor_rows` is therefore the journal, the
    lock, `00000.json`, `00001.json` and `terminal.json`;
- the two directories are custodian-owned with mode 0700; every other
  member is a regular file owned by the custodian, with mode 0600.

D1 applies the same census to its evidence root.

### 3.4 Grade stays closed

On every non-complete terminal:

- No grade observation, approval request or grade authorization is issued.
- The observer login is never enabled, and `grade.tar` is never staged for
  grading.
- The administrator still removes the observer login, if present, and the
  study catalog (ADR 0233). `close_scope` runs unchanged.

The operational caller writes the outbox record
`rank-terminal-observation.json` (`cloe-w5-heldout-rank-terminal-observation-v1`).
It holds only digests, status, counts, condition names, the measurement
digest, the evidence manifest digest and the exposure state, plus, since
R6b, a `refusal` field (ruling H2):

- `refusal` is null, or a code matching `w5_[a-z0-9_]{1,60}`. An error
  whose text is not such a code (an `OSError`, a `JournalRefusal`, a parse
  error) records `w5_rank_refusal_unclassified` (plan-review finding F4).
  The field was added to v1 in place: no sealed run wrote this record.
- `rank_observation_sha256`, `plan_sha256` and `evidence_manifest_sha256`
  are nullable, under the joint rules J1 to J7 of Appendix H.4.3
  (ruling H3). The record never names `ranking_complete` (J7).

**Which attempts are observed (ruling H3).** An attempt is a spent slot.
Every spent attempt gets exactly one outbox observation (section 3.3), with
one exception: a run that entered the grade path. Both callers mark that
with the same signal, set when the grade-approval callback is entered
(plan-review finding F2 of R6b; Appendix H.4.5). The successor sets it only
after its attempt 2 terminal was written. Later failures belong to the
grade path. A failure before the slot is spent is a refusal.

- Every attempt uses a fresh, empty outbox. The existing refusal at
  `w5_heldout_operational_caller.py:154` stays.
- The successor caller (section 7.6) also appends
  `w5r-attempt-2-terminal.json` to the recovery ledger. Unlike the outbox
  record, it does this for **every** attempt 2 status, including
  `ranking_complete`. The O8 review (section 7.4.3) names it.
  - **Schema** `cloe-w5-heldout-attempt-2-terminal-v1`: the observation
    record's fields under this schema, plus `written_at`.
  - **When (ruling H6).** For a witnessed complete rank, it is written at
    the grade-approval callback, `written_at` `grade_approval`. That is
    after the owner's observer admission (`prepare_grade_database`, which
    runs before `await_grade_authorization`,
    `w5_separated_owner_handoff.py:49-51`) and before the grade observation
    is published or grade authorization is requested. It records counts
    72/64/8, every digest, a null refusal and exposure
    `ranks_produced_unopened`. Every other status is written after
    teardown, beside the outbox record, `written_at` `after_teardown`.
    The earlier text said "at rank exit, before any grade step"; observer
    admission is an owner-side grade-database step that precedes it, and
    this order is disclosed here and in the record.
  - **Failure rules (ruling F7).** The fixed member name and the exclusive
    create keep it exactly-once. If the callback's write fails, the run
    requests no grade authorization and raises; the raise path writes the
    no-witness observation (refusal
    `w5_rank_terminal_complete_unwitnessed`) and tries the ledger write
    once more with that observation. If that write also fails, or the
    first create succeeded and a later step failed, the outbox record
    stands and the raised error carries the note
    `w5_recovery_attempt_2_terminal_unwritten:<code>`. A terminal that was
    written stands and is never rewritten; a later raise is recorded by
    the grade path.
- The primary caller writes no ledger record. It never runs generated
  qualification: it refuses both generated qualification cohorts by digest
  (`refuse_generated_cohort` in `w5_heldout_operational_caller.py`, codes
  `w5_heldout_non_operational_cohort` for the native qualification cohort
  and, since R6m, `w5_heldout_floor_qualification_cohort` for the floor
  cohort; R7 ruling F5) and any authorization, ledger or outbox inside a
  qualification home (`_refuse_qualification_home`). It now also refuses
  this cohort, because `primary-<P>.json` exists. (R8 replaced the earlier
  line citations here with function names, because R6m moved them.)
  Generated qualification runs through `run_w5_generated_qualification.py`
  (G), which writes no `w5r-*` record either. The qualification home census
  at `w5_heldout_qualification_owner.py:245-246` is therefore unchanged.
  R4a tests that it still holds after a G floor run.

The caller then exits with a dedicated non-zero status, fixed in R4a, that
is distinct from refusal, and prints the code
`w5_heldout_operational_rank_terminal`.

This record is an *observed* terminal. It becomes the *reviewed* terminal
outcome only through a disposition record (section 7).

## 4. Floor classification

`classify_preflight` keeps its signature and its `Preflight` result. Its
rules move to the new module `tools/retrieval_w5_matched_floor.py`.

- **The boolean-level evaluation**, `classify_preflight`, uses `(pair, fit)`
  only. Any `False` reachability boolean counts as a baseline shortfall
  there, so it yields `below_floor`, exactly as at `43d6659c`.
- **The detailed evaluation** (section 4.3) adds the reachability detail.
  It attributes each unreachable slot to `F3`, `T1` or `T3`.

In both, technical conditions are evaluated first, and any technical
condition gives `technical_failure`.

### 4.1 Conditions

Only conditions that the protocol names as eligibility requirements are
floor conditions (protocol lines 28-33, 79-91 and 160-166). Every other
condition is technical.

| Name | Condition | Class | `43d6659c` predicate it came from |
|---|---|---|---|
| `F1_eligible_files` | fewer than 22 fit-eligible files | floor | `len(eligible) < 22` |
| `F2_binding_spread` | fewer than two public bindings hold an eligible file | floor | eligible binding set ≠ public bindings (equivalent; section 4.2) |
| `F3_native_plan_empty` | a required native slot's frozen plan has no patterns | floor | unreachable baseline |
| `F5_multi_entry_file` | a scoped file has more than one lexical projection entry | floor | `lexical_entries != 1` |
| `F6_document_records` | more than 80 document records | floor | `> 80` |
| `F7_combined_records` | more than 500 combined records | floor | `> 500` |
| `F8_record_tokens` | a record has more than 512 tokens | floor | `max > 512` |
| `F9_model_text` | model text over 8 MiB | floor | `> 8 MiB` |
| `T0_census_shape` | no fit exists, or the fit's document, query or baseline keys do not match the inputs | technical | already technical (`attempt.py:48-49`, `:60-63`) |
| `T1_native_binding_missing` | a selected binding is absent from the native capture | technical | unreachable baseline |
| `T2_baseline_unobservable` | native reachability is `None` (no git identity) | technical | already technical |
| `T3_lexical_scope` | lexical admission shows pre-omissions, admitted bindings ≠ selected, or any immediate refusal envelope | technical | unreachable baseline |
| `T4_zero_token_record` | a record has 0 tokens (invariant; section 4.2) | technical | `min == 0` |
| `T5_query_census` | more than 24 queries (invariant; section 4.2) | technical | `> 24` |
| `T7_fusion_component_unready` | the fit is bound as a partial-generation shortfall and `F8` does not hold (invariant; section 4.2) | technical | none |
| `T9_reachability_disagreement` | the reachability detail disagrees with a frozen reachability boolean | technical | none |
| `T10_measurement_drift` | the approved plan carries an expected measurement digest, and the evaluated digest differs from it or is `null` | technical | none |

The R0B amendment retired `F4_lexical_plan_refused` and
`T8_fusion_projection_gap` (Appendix D, N1 and B1). The R1B amendment
retired `T6_zero_entry_projection_gap` (Appendix D, T6). No retired name
is reused. Their numbers stay unassigned, so `F5` to `F9`, `T7` and `T9`
to `T10` keep their meaning.

`T9` is evaluated only in the detailed evaluation. `T10` is evaluated only
in launch, through the floor module's `launch_preflight`, which only launch
calls (section 3.1, "What R2 fixed"). It is evaluated whenever the detailed
evaluation runs there and the approved plan carries an expected digest,
whatever the preflight (section 3.1). A failure before the detailed
evaluation runs leaves no `T10`. With no fit, both evaluations give
`technical_failure` with `T0_census_shape`, and the measurement digest is
`null`; with an expected digest present, launch adds `T10`.

**Evaluation order** (fixed by R1).
- Both evaluations raise exactly where `43d6659c` raises: the fit-binding
  check, then the baseline, document, query and measurement shape checks,
  with the same `matched_input:` codes and in the same order.
- A fit whose document, query or baseline keys do not match the inputs is
  `T0` and nothing else. The detailed evaluation then computes no
  reachability detail, and the measurement digest is `null`, as with no
  fit.
- The boolean-level evaluation returns `technical_failure` at the first
  `T0` or `T2` finding, exactly where `43d6659c` returns. The detailed
  evaluation records `T2` and continues, so it names every other condition
  as well. Its baseline shape check therefore accepts `None`, and it
  applies the later shape checks that `43d6659c` skipped after a `None`.
  A malformed fit can raise there instead of returning. In launch that is
  an exception in the detailed evaluation, so the outcome is technical
  either way (section 3.1).
- An empty token list raises neither `T4` nor `F8`. `43d6659c` never
  evaluates `min` or `max` on one, because fewer than 22 eligible files
  short-circuits its predicate first.

**Floors the rank guest cannot witness.** `F6`, `F7` and part of `F9` are
protocol floors, but the rank guest refuses them before any fit or
journal exists. `build_matched_worker_request` requires
`0 < documents <= 80` (`retrieval_w5_matched_exact.py:133`) and then calls
`check_request_caps` (`:151`). That enforces at most `MAX_BATCH_SIZE`
(500) records and at most `MAX_TOTAL_TEXT_BYTES` (8 MiB) of record text
(`retrieval_public_text_request.py:171,178-181`;
`retrieval_semantic_generator_kernel_contracts.py:26-28`). Such a cohort
therefore ends in a pre-journal refusal, never in `inconclusive_floor`.

- `F6` and `F7` are never witnessable in the guest.
- `F9` is witnessable only in a narrow window: record text of at most
  8 MiB whose model text exceeds 8 MiB. Model text adds `QUERY_PREFIX` to
  each query record (`retrieval_public_text_response.py:165-167`).
- Attempt 1 reached preflight, so its request passed both checks. For this
  cohort, `F6`, `F7` and the request-cap check were therefore all false.
- The diagnostic runs the same census and cap checks on the combined record
  tuple without sending it, and reports `request_caps_passed` (section
  5.3). A diagnostic that reports `F6` or `F7`, or a failed
  `request_caps_passed`, has failed to reproduce attempt 1. That is branch
  (e) (section 7.2).
- Branch (b) never rests on `F6` or `F7`.

**Where a lexical plan that breaks the protocol's plan rules surfaces**
(Appendix D, N1). The protocol requires each question shape to be
printable ASCII, at most 256 UTF-8 bytes, with at least one distinct
eligible content term "under the actual comparator", and all executable
lexical text to obey its byte and style rules (protocol lines 84-87). The
actual comparator is `plan_lexical_comparator`
(`tools/retrieval_lexical_comparator.py:58-80`). It raises `ValueError` for
a style mismatch (`:67-68`), an empty or over-long query or an invalid
encoding (`:31-41`), a request that fails service validation (`:72-75`),
a question that is not printable ASCII (`:45-46`) and a question with no
distinct eligible term (`:53-54`), as well as for its other contract
checks (`:64-70`, `:76-77`).

- **When it runs.** `load_matched_input` (`retrieval_w5_matched_inputs.py:268`)
  calls `_check_lexical`, which calls `_lexical_for`, which plans every
  frozen lexical plan through the comparator and requires the archived plan
  to equal the result (`:158-190`).
- **What a violation gives.** In the rank guest, `load_matched_input` runs at
  `retrieval_w5_matched_launch.py:227`, while `stage` is still `evaluator`.
  The stage is set at `:221` and becomes `runtime` only at `:229`. The
  `ValueError` therefore ends the run before `open_runtime`, any fit or any
  journal exists. Its terminal is a v2 `technical_failure` at stage
  `evaluator`, with empty `technical_conditions` (section 3.1). That is the
  existing technical rule for a failure at that stage, so no condition
  name is needed.
- **In the diagnostic.** P decodes the cases through the same input loader,
  so the same violation stops P. The diagnostic is then not complete
  (section 5.4).
- **Admission cannot produce a plan-rule refusal.**
  `resolve_lexical_query_scope`
  (`src/main/python/common_lore_index/retrieval/lexical_envelopes.py:108-187`)
  re-runs `request.validate()` at `:117`. Its immediate envelopes carry
  only three kinds of code:
  - graph privacy (`:133-138`);
  - a binding exclusion reason, or `unresolved_inherit_policy` (`:145-164`);
  - `projection_absent` (`:165-182`). This one is unreachable here, because
    `validate()` requires a non-empty binding list (`:69-72`).

  None of these is a plan rule. Every immediate refusal envelope is
  therefore `T3`, and R1 fixes `T3`'s closed code list from those lines.
  The binding-exclusion code at `:147-148` is a value of
  `lexical_policy.excluded_binding_reasons`. Those values are set from
  `ExclusionReason` (`lexical_policy.py:233-241`, including
  `BINDING_NOT_SELECTED` at `:238`), and that enum
  (`src/main/python/common_lore_index/retrieval/projection_policy.py:47-64`)
  is the source of the list's binding-exclusion members.
- **`empty_lexical_tsquery` is outside preflight.** It comes only from
  `build_lexical_query_envelope`, after the database query has run
  (`:249-253`), so admission never sees it.
- **Residual.** A question whose terms the comparator accepts but whose
  text configuration drops all of them (for example, PostgreSQL stop words
  outside the comparator's function-word list) passes the comparator. It
  surfaces only at execution, as an `empty_lexical_tsquery` refusal
  envelope. That path exists at `43d6659c` and does not change. This spec
  treats the comparator as the authority for protocol lines 84-87, and
  discloses this residual (section 10).
- **Attempt 1.** It reached preflight, so every frozen lexical plan of
  this cohort passed the comparator.

No reachable path yields a floor-class lexical plan refusal at preflight,
so `F4` is retired.

### 4.2 Rulings

- **At most one.** The protocol states "at most one eligible lexical
  projection entry per file" (lines 28-33). "Naturally single-chunk file
  scope" excludes only multi-chunk files. The `43d6659c` clause
  `lexical_entries != 1` (`attempt.py:75`) also rejects zero-entry files;
  that is an implementation defect.
  - **A file with 0 lexical entries raises no condition in either
    evaluation, whether or not the fit holds document records for it**
    (Appendix D, T6). Protocol lines 28-33 allow "at most one" entry, so
    zero is allowed. Lines 145-152 require captured-text equality between
    native and PostgreSQL, and fusion-component readiness. They do not
    require per-file lexical coverage. The file is fit-eligible exactly
    when the fit holds document records for it, as at `43d6659c`.
  - Both zero-entry populations are disclosure counts (section 5.3): the
    files that the fit measures, and those it does not.
  - A file with more than one lexical entry is `F5`.
  - **A file with at least one lexical entry and no fit document record
    raises no condition in either evaluation** (Appendix D, B1). The
    run-time classifier cannot tell such a file from a declared preparation
    exclusion. `FitObservation` carries no exclusion field
    (`retrieval_w5_matched_attempt.py:33-43`). `matched_worker_fit` gives
    every input file an empty token list (`retrieval_w5_matched_exact.py:235-237`)
    and fills it only from the strict zip of prepared documents
    (`:238-242`), so an excluded file and a projection gap look the same.
    Item 6 of section 8.1 freezes `FitObservation`, and `exact.py` stays
    byte-identical. No new technical rule that the protocol does not back
    may change the outcome. Such a file therefore has no token counts, is
    not fit-eligible, and counts toward `F1` and `F2` exactly as at
    `43d6659c`. If it has more than one lexical entry, it is `F5` as
    before. The diagnostic discloses these files (section 5.3).
- **Binding spread is not a defect.** The held-out path admits exactly two
  public bindings: `w5_heldout_study_inputs.py:57` and `:101` refuse any
  other count. With two public bindings, the `43d6659c` clause "the
  eligible binding set equals the public bindings" (`attempt.py:73`) holds
  exactly when both bindings hold an eligible file. The protocol rule is
  "at least 22 … across at least two selected source bindings" (lines
  90-91). The two are therefore the same rule for this cohort. `F2` keeps
  the protocol's wording, and the `43d6659c` clause stays in the predicate
  replica. A binding whose files reach the lexical projection but not the
  fit gains no eligible file from them. If it holds no other eligible
  file, it counts toward `F2`. It raises no technical condition, and the
  section 5.3 disclosure reports those files.
- **Partial generation.** On the partial-generation path every record is
  counted, because `exact.py:239` zips strictly, so F1-F9 are all measured
  validly there.
  - The fit records each record's `token_count_before_limit`
    (`exact.py:242`). A record is truncated exactly when that count
    exceeds `MODEL_MAX_TOKENS` (`retrieval_public_text_response.py:157-159`).
  - `MODEL_MAX_TOKENS` is 512
    (`retrieval_semantic_generator_kernel_contracts.py:24`), which is the
    protocol's per-record ceiling (protocol lines 80-83).
  - Every verified partial generation therefore has `F8`. The
    operator-approved over-limit rule is the protocol's own statement that
    truncation invalidates the fixed input.
  - `T7` is an invariant, not a reachable class. If the model limit and
    the 512 ceiling ever diverge, a shortfall-bound fit without `F8` is
    technical and can never surface as a floor.
  - `exact.py` does not change.
  - **What "shortfall-bound" means in each evaluation** (Appendix D, N2).
    `matched_worker_fit` binds `_shortfall_binding` to
    `(id(fit), launch_plan_sha256)` only when the capture has no vector
    generation (`exact.py:206-207,256-257`).
    - The boolean-level evaluation has no plan digest, so it treats a fit
      as shortfall-bound when `_shortfall_binding` is set and its first
      element is `id(fit)`.
    - The detailed evaluation also requires the second element to equal
      `expected_plan_sha256`.
    - The boolean-level test is therefore stricter, but the difference is
      harmless. `MatchedAttempt.__init__` treats a fit as shortfall-bound
      only on the full pair (`attempt.py:199`). For any other fit it calls
      `require_ranking_ready` (`:200-201`). That call refuses when no
      vector generation exists (`retrieval_w5_matched_publications.py:198-200`),
      which is the only state in which a binding is set. So a fit bound to
      another plan digest is refused inside the `MatchedAttempt`
      construction at `retrieval_w5_matched_launch.py:260`, at launch stage
      `runtime` (`stage` becomes `ranking` only at `:261`). That gives a
      `technical_failure` terminal v2 with empty `technical_conditions`
      and no journal (section 3.1). In the rank guest the worker binds the
      fit to the approved plan digest (`w5_native_rank_worker.py:107-108`),
      and launch passes that same digest (`launch.py:260`), so the case
      arises only in a forced test.
- **Invariants.**
  - `T4`: `check_embedding` requires `before > 0` for every verified record
    (`retrieval_public_text_response.py:157-158`).
  - `T5`: once `T0` passes, the query census equals the inputs' fusion
    slots, which number 24 or fewer.
  - These rules stay as invariants so that a future change cannot surface
    them as floors.
- **No collateral effect.** The rank-blind review (section 7.1) must show
  that, on this cohort's diagnostics, every difference between the
  `43d6659c` verdict `P_old` and the classification `C` is attributable to
  a named ruling in this section. It must also show that the T rules, which
  are new, can move the outcome only toward branch (c), never toward a
  successor.
  - The at-most-one ruling, as the `T6` ruling completes it, is the one
    ruling here that can move the outcome toward a successor. A zero-entry
    file that makes `P_old` `below_floor` raises no condition in `C`. The
    review attributes each such difference to those two rulings by name,
    and reads it against the section 5.3 zero-entry disclosure.

### 4.3 Reachability detail

For each required baseline slot, the floor module recomputes a detail
code from the same inputs that `attest_matched_baselines` used
(`retrieval_w5_matched_baselines.py:175-185`).

- **Binding.** The floor module first calls the readiness object's public
  `observations(pair)` (`retrieval_w5_matched_baselines.py:139-141`), which
  refuses a readiness object that was not issued for this publications
  object.
- **Native:** `T2` if the readiness object's `_git_identity` field
  (`retrieval_w5_matched_baselines.py:135`; the class has no public
  accessor) is `None`;
  otherwise `T1` if the selected binding ids are not a subset of the
  native capture's bindings (`pair.sqlite_capture`); otherwise `F3` if the
  task has no native patterns; otherwise `reachable`.
- **Lexical:** the floor module calls `resolve_lexical_query_scope` with
  the same three inputs that `MatchedPostgres.admits_lexical` uses: graph
  resolution from the reader's configuration, the graph's lexical
  generation policy, and the request with the selected binding ids. Those
  are tracked `retrieval_w5_matched_postgres.py:132-143` and the
  rank-guest overlay `tools/w5_role_sources/rank/retrieval_w5_matched_postgres.py:93-104`.
  - The result is `T3` for pre-omissions or admitted bindings ≠ selected.
  - Any immediate refusal envelope gives `T3` with its code (section 4.1).
    The code is the envelope's `refusal_code` when its capability state is
    `refused`, and its `unavailable_reason` when the state is
    `unavailable`, which is how `projection_absent` arrives
    (`query_contracts.py:297-298,374-390`).
  - The module fails closed. An immediate envelope in any other state, or
    a code outside `T3`'s closed list, raises `ValueError`. The detailed
    evaluation then fails, and launch treats that as an exception in the
    detailed evaluation (section 3.1). It never yields a condition name.
  - Otherwise the result is `reachable`.

  The floor module calls the public `admits_lexical` before and after
  this, which also applies its configuration guard. Both results must
  equal the frozen boolean.

Neither postgres file changes. The detail must agree with
`fit.reachable_baselines`: `reachable` exactly where the boolean is `True`,
and `T2` exactly where it is `None`. Any disagreement is `T9`.

### 4.4 Measurement digest

`measurement_sha256(pair, fit, detail)` in the floor module is the SHA-256
of these canonical bytes:

```text
{"schema": "cloe-w5-preflight-measurement-v1",
 "evaluation_sha256": <commitment>,
 "documents": [[alias, relative_path, [token counts in fit order]], ...],
 "queries": [[ordinal, token count], ...],
 "model_text_bytes": <int>,
 "lexical_entries": [[alias, relative_path, <count>], ...],
 "reachability": [[ordinal, arm, <detail code>], ...]}
```

Lists are sorted by their leading fields. Each `<detail code>` is the
slot's section 4.3 result: `reachable`, or the full condition name
`F3_native_plan_empty`, `T1_native_binding_missing`,
`T2_baseline_unobservable` or `T3_lexical_scope`. A `T3` entry carries no
refusal code; the per-code counts are the diagnostic's (section 5.3). The
digest is bare lowercase hex. It is `null` with no fit, or with a `T0`
key mismatch (section 4.1). The digest excludes every
run-dependent value: publication, snapshot, run and binding ids, worker
attempt ids and timings. It is therefore a function of the sealed cohort,
the publication program and the model alone.

- The rank guest computes it in launch.
- The diagnostic computes it with the same function (section 5).
- The digest is rank-free. It is computed before any request executes and
  depends on no gold.

## 5. Preflight diagnostic

### 5.1 Processes and what each holds

The diagnostic runs `tools/run_w5_heldout_preflight_diagnostic.py`. Only
the custodian (ADR 0233 role) runs it, under a reviewed diagnostic
envelope and an operator approval.

The worker has no tokenizer-only mode. It exposes only `generate`
(`retrieval_semantic_generator_kernel.py:70`), and the fit's token counts
are the worker's own `token_count_before_limit` values. A separate
tokenizer would be a new model program, with no proven equality to the
worker's counts. The diagnostic therefore runs full embedding. It splits
the request by mode, so that **no process ever holds query vectors and
document vectors together**.

- **Host controller.** The entry point is host-side and never decodes a
  case row, so the owner-side invariant at `w5_heldout_study_inputs.py:92`
  ("never decoded on the owner side") holds. It does four things:
  - it runs the diagnostic-only composition of H's frozen publication
    functions (section 5.2; R5b2 ruling S1), which publishes fresh,
    disposable SQLite and PostgreSQL publications of the sealed cohort
    without any grade staging;
  - it launches the one-use containers below;
  - it relays only three kinds of bytes, each as opaque bytes: R_D and R_Q
    from P to the worker and verifier that use them, and each verifier's
    output to P. **It never opens, mounts, lists, copies, exports or
    inspects a response directory**, and it never receives a worker
    response. Besides those relays it writes only closed inputs that it
    computes itself (R5b3, Appendix G.10): P's measurement input (the plan
    digest, the two attempt ids, the artifact-profile pin, the input
    commitment, P's configuration and publication-control digests, the
    pinned private markers, the run's one privacy scope id (W5REC-R13)
    and, for the measure stage, the two request digests it hashed;
    readings R1 and R10), the publication
    control files that the composition returned, P's PostgreSQL
    configuration, and each verifier's closed expectations;
  - it builds each worker's admission packet without parsing R_D or R_Q
    (R5b ruling 2, Appendix G). The packet must repeat the request digest
    and four worker identities
    (`retrieval_semantic_generator_worker_protocol.py:240-253`). P
    therefore writes `admission-identities.json`, which is closed and
    digest-only. It holds, under `document` and `query`, exactly
    `request_sha256`, `input_identity`, `representation_report_identity`,
    `publication_identity` and `artifact_profile_identity`, each as 64
    lowercase hex. The controller validates the file's shape and checks
    that each `request_sha256` equals the SHA-256 of the opaque R_x
    bytes (hashing is not parsing). It then builds the packet from those
    values, adding the worker protocol's `sha256:` prefix. A wrong value
    fails closed at the frozen worker's equality check;
  - it validates the measurement guest's output against the section 5.3
    schema, value types and ranges before writing it.

  **Response directories.** Each worker run W_x writes to a fresh,
  empty, one-use container volume, not a host directory. The controller
  creates it, attaches it to W_x and then to V_x and to no other container,
  and deletes it after V_x has exited and reported the response removed.
  Those four engine operations, and the one init container below, are the
  only ones that name a response volume. The controller holds Docker
  engine authority, so this is a behavioural guarantee, not a missing
  permission. It rests on R5b's static test that the controller's
  engine-call sites are a closed set and on O2's review of the
  controller's engine calls (section 5.6).

  **Volume ownership (R5b2 open item; R5b3).** A fresh volume's root is
  owned by root. The closed engine call set therefore gains exactly one
  operation: a one-use **init container** per volume, from the pinned
  guest image (R9, reading J.R1; see "Runtime images" below), with
  `--network none`, a read-only root filesystem,
  `--user 0:0`, `--cap-drop ALL --cap-add CHOWN`, no new privileges, and
  only that volume mounted at `/response`. It runs a fixed program, pinned
  in the diagnostic envelope by digest, that requires `/response` to be
  empty, sets its mode to `0700`, sets its owner to the worker's uid:gid,
  verifies both and exits. It is removed before W_x is created. Every
  attachment of a response volume (init, W_x, V_x) sets
  `volume-nocopy=true`, so the engine never copies image content into it.

  **W_x rendering (R5b2 open item; R5b3).** W_x is rendered by a
  diagnostic-only renderer: the exact `role_create_arguments("model", …)`
  argv of the frozen role host, rendered with an empty placeholder
  directory at `/response`, in which exactly that one `--mount` element is
  replaced by the response volume's `type=volume` element. A unit test
  bounds the argv at argument level. On the created container, a
  `check_owned_role` variant first verifies the volume rows of
  `HostConfig.Mounts` and `Mounts` exactly (type `volume`, the exact
  volume name, read-write, the `local` driver, no-copy), then rewrites
  only those two rows into the bind shape of the placeholder and calls
  the frozen `check_owned_role` unchanged. The `/response` mount is
  therefore the only difference from the model role's profile. Frozen
  role-host code is not edited.

  **Runtime images (R9; O2 finding B1).** The diagnostic runs two
  images, as the operational code does
  (`w5_heldout_role_provision.py:61`,
  `w5_generated_rehearsal_owner.py:70`). No pinned image holds both
  PostgreSQL 16 and Python: attempt 1's PostgreSQL image has no
  `python3`, and the SDK image has PostgreSQL 17 only. The envelope's
  runtime block (schema
  `cloe-w5-heldout-preflight-diagnostic-envelope-v2`; v1 is refused)
  therefore carries:

  - `database_image`: the disposable diagnostic database only. The host
    starts it through the frozen `run_owned_database`, which requires the
    inspected `Image` to equal it and requires it as the third-from-last
    database argument;
  - `guest_image`: P, every W_x, every V_x and every init container.
    Each guest check (`check_diagnostic_guest`, the `check_owned_role`
    variant) compares the inspected `Image` with this pin;
  - `image_store`: `classic` or `containerd`, the image store of the
    engine the diagnostic runs against.

  The reader refuses a block in which the two images are equal, or the
  store is neither value.

  **Digest form of each pin (R9; O2 finding m18).** Each image pin is the
  identity that the declared store reports: the value of
  `docker image inspect --format '{{.Id}}'` and of a created container's
  `Image` field. Under the `classic` store that is the image **config**
  digest; under the `containerd` store it is the image **index** (or
  manifest) digest. One OCI archive therefore has two possible pin
  values, and only the one matching the declared store can pass. Every
  `Image ==` check compares against the pin as written, so a pin in the
  wrong form fails closed. The engine itself is not queried before the
  run root, because the closed engine call set is unchanged (reading
  J.R3). The custodian's O4 gate (section 9) checks both pins on the
  engine instead, before approval; that gate is mandatory (ruling
  J.R3/F2, Appendix J.6).

  **Engine authority and a killed controller (R5b2 open item; R5b3).**
  Before any start, the controller lists, by name only, every container
  and volume whose name starts with `cloe-w5-diag-`, and refuses while any
  exists. That census is not a volume operation in the sense above: it
  names no volume and reads no volume content. Section 5.4 covers what
  a killed controller leaves behind.
- **Measurement guest P** is a one-use container under the diagnostic
  envelope. It decodes the cases, as the rank guest does.
  - **Access.** P gets read-only publication access, and no publication
    write, catalog or retirement authority.
    - **Lexical admission reads no database.** `admits_lexical` and
      `resolve_lexical_query_scope` use only configuration: graph
      resolution, the lexical generation policy and the request
      (`retrieval_w5_matched_postgres.py:132-143`).
    - **P's only lexical-projection read is the capture readback**
      (`retrieval_w5_matched_postgres.py:254-315`, query at `:39-53`),
      which builds the per-file `lexical_entries` counts
      (`retrieval_w5_matched_publications.py:41,257-266`). That read
      returns each projected document's normalized body (up to 4096 bytes)
      so that its digest can be checked, its chunk count and a chunk
      census. It therefore reads bodies, not only counts. It refuses a
      limited lexical role (`:266`), so P's login is a read-only,
      non-limited lexical role.
    - **P's login and binding (R5b3, Appendix G.10 reading R2).** P's
      login is a fresh diagnostic login, never the rank login. It has
      `LOGIN`, no other role attribute and no role membership, so it
      cannot `SET ROLE` to the catalog owner. It has `CONNECT` on the
      study database, `USAGE` on the `public` and `cloe_lexical` schemas,
      `SELECT` on their tables and nothing else: no write, `TEMPORARY`,
      `CREATE` or catalog-schema privilege. P binds its
      `MatchedPostgres` without the study catalog, with a vector-generation
      reader that returns none, because the diagnostic provisions no
      vector batch. P therefore makes no catalog batch read. The frozen
      catalog path cannot serve P: without an observer role it issues
      `SET LOCAL ROLE` to the catalog owner (`:337-338`), which is catalog
      authority, and the frozen observer check (`verify_catalog_observer`)
      refuses any `SELECT` beyond the nine capture and catalog relations,
      while P's canonical rank-text read needs more. P's canonical reads
      use the tracked `RankPublicationObserver`, bound to P's login and
      configuration digest, which issues no `SET ROLE`.
    - **What P never does:** call `MatchedPostgres.query`, read a vector
      value, or read the study catalog.

    The bodies P reads are the cohort's projected public files, which P
    already holds through the preparation, so the read adds no new kind of
    content. It does make P's residual lexical capability concrete: P can
    query the projection's chunks. The envelope review (section 5.6)
    records the exact grants and this residual.
  - **Network (R5b2 ruling S2).** P has no network except joining the
    disposable diagnostic database container's network namespace
    (`--network container:<diagnostic database>`), as the rank role does.
    It has no bridge, host or external network. The diagnostic database
    container itself runs with `--network none`. The envelope records P's
    network literal, and the controller's check of P's created container
    verifies `HostConfig.NetworkMode` against it.
  - **No responses.** P has no response-volume mount. It never parses a
    worker response, and never imports
    `retrieval_semantic_generator_output_parser` or
    `retrieval_semantic_generator_output_receipt`.
  - **Two one-use containers (R5b3, Appendix G.10 reading R1).** P runs as
    P-requests and then P-measure, from one profile and one source capsule.
    P-requests writes R_D, R_Q and `admission-identities.json`. P-measure
    rebuilds R_D and R_Q deterministically from the same publications and
    inputs, requires their SHA-256 digests to equal the two digests the
    controller hashed and passed in its measurement input, and writes the
    section 5.3 measurement. Neither stage holds a worker response.
  - **What it holds:** the publications, the preparation and the
    document-to-file map.

  P does the following:
  - It runs `attest_matched_baselines` and the section 4.3 detail.
  - It builds the record tuple with the reused
    `matched_document_records(preparation)` and
    `matched_worker_queries(publications)`
    (`retrieval_w5_matched_worker_queries.py:19,85`). That tuple has the
    same record ids, texts and order as the guest's combined request
    (`retrieval_w5_matched_exact.py:132-140`).
  - It runs the `0 < documents <= 80` census and `check_request_caps` on
    the combined tuple without sending it, and records
    `request_caps_passed` (section 4.1).
  - It partitions the tuple into a document-only request **R_D** and a
    query-only request **R_Q**. They cannot carry one shared input
    identity, because `build_matched_worker_request` digests the request
    records into `input_identity` (`retrieval_w5_matched_exact.py:143-147`).
    So:
    - R_D and R_Q carry the same representation, publication and
      artifact-profile identities as `build_matched_worker_request`;
    - each carries its own `input_identity`, computed by the
      `exact.py:143-147` formula over its own records, with the diagnostic
      plan digest where that function takes a launch-plan digest;
    - each uses the worker attempt id that the controller chose and passed
      to P.
- **Worker runs W_D and W_Q** are two separate, one-use worker containers
  under the diagnostic envelope. Each has its own attempt id and response
  volume. P's container never mounts either response volume.
  - The frozen worker admits a request of 1 to 500 records of either mode,
    with no mode-mix requirement
    (`retrieval_semantic_generator_worker_protocol.py:151-177`).
  - R5a proves on generated data that both single-mode requests succeed.
    If they do not, R5a stops and returns for a design decision: the
    worker closure cannot change.
- **Verifier children V_D and V_Q** are separate one-use containers, one
  per response. P has no access to either.
  - **Inputs:** one attached response volume, the exact request bytes
    (relayed by the controller), and the expected request, controller-admission and artifact-profile pins.
    The controller derives the expected controller-admission digest from
    the admission packet it built for that worker, and the expected source
    closure is the worker source closure the diagnostic envelope pins
    (R5b2 open item; R5b3). V_x runs as the worker's uid:gid, with
    `--network none`, a read-only root and no capability, so it can read
    and remove what W_x wrote and nothing else.
  - **Reused code:** `parse_verified_worker_response`
    (`retrieval_semantic_generator_output_parser.py:30`), then
    `check_embedding` per record and `check_generation_cost`
    (`retrieval_public_text_response.py:144,178`).
  - **Output:** only the ordered `(record_id, mode, token_count_before_limit,
    truncated)` tuples, `cost.model_input_bytes`, `partial`, and the
    response's identity digests and counts.
  - **Cleanup:** the child removes the response from its volume, verifies
    the removal, reports it, and exits. The controller then deletes the
    volume.
  - **What each child holds:**
    - V_D holds document vectors and document texts. Those texts include
      relative paths (`retrieval_public_text_excerpt.py:198-202`). V_D
      never receives R_Q, the query response or any slot plan.
    - V_Q holds query vectors and clue texts. It never receives R_D, the
      document response, the preparation or any file map.
- **P then measures.** The host controller passes P only each child's
  output tuple.
  - It requires each child's record-id sequence to equal its partition.
  - It requires the document response's representation identity to equal
    `digest_json(preparation.comparable_state())`, which is the check
    `retrieval_w5_matched_worker_queries.py:117-118` makes.
  - It builds a `FitObservation` exactly as `matched_worker_fit` does
    (`exact.py:234-257`):
    - per-`(alias, path)` token tuples, from a strict zip of
      `preparation.documents` with the document records;
    - query counts by ordinal;
    - `model_text_bytes` as the sum of the two children's
      `model_input_bytes`;
    - `reachable_baselines` from `readiness.observations(publications)`.
  - It then evaluates section 4 and `P_old`, and computes the section 4.4
    digest.

**Why the split measures what the guest measures.**

- `token_count_before_limit` is a per-record tokenizer output.
- `model_input_bytes` is the sum of per-record `_model_bytes`, and
  `check_generation_cost` enforces that sum
  (`retrieval_public_text_response.py:165-167,184-186`).
- Neither depends on how records are batched.
- R5a proves equality with `matched_worker_fit`, over a combined request,
  on generated cohorts. NATIVE10-C and NATIVE10-B prove it on the native
  worker (section 8.3).

**Ranking capability, arm by arm.**

- **Fusion: none.** No process holds query vectors and document vectors
  together, so no vector or fusion rank can be formed. This guarantee
  rests on the container split. The static-import and AST test that no
  diagnostic code computes a similarity is supporting evidence only.
- **Native and lexical: present, bounded and disclosed.** P holds the
  cohort files, the decoded cases (clues, native patterns and lexical
  requests) and the publications. It imports the native and lexical
  execution paths through `retrieval_w5_matched_baselines.py:12,24`. A
  native or lexical rank is therefore one call away in P, as it is in the
  rank guest. The diagnostic does not remove that capability. It bounds
  it in four ways:
  - P holds no gold: `grade.tar` is absent (section 5.2), so no rank could
    be scored.
  - P's only outputs are R_D and R_Q, which the controller relays as
    opaque bytes, the digest-only `admission-identities.json` (R5b ruling
    2), and the section 5.3 measurement. The host controller validates the
    identities file by its closed shape and the request digests, and the
    measurement by schema, value type and the closed value ranges of
    section 5.3. P has no network except the diagnostic database's
    namespace (R5b2 ruling S2), and no other writable mount.
  - The static and AST tests of R5a show that P never calls the native or
    lexical executors. They are supporting evidence, not proof.
  - The diagnostic envelope review (section 5.6) records this residual
    native and lexical capability explicitly, and the operator approves
    the envelope with that disclosure.

**What never runs:**

- the rank or grade guest;
- `provision_matched_worker_batch`;
- `verify_matched_worker_generation`, `bind_matched_query_vectors` and
  `matched_worker_fit`;
- `MatchedAttempt`, `run_matched_ranking` or `run_next`;
- `execute_matched_*`;
- `MatchedPostgres.query`;
- any grade, grading or assessment module.

### 5.2 Pins and inputs

**Byte-identical to attempt 1's approved envelope:**

- `oci_archive` and `release_wheel`;
- the model bootstrap, the model source manifest and requirements, and the
  artifact profile;
- the worker source closure (`roles.model`);
- the 11 `PUBLICATION_PROGRAM` files
  (`w5_heldout_publication_inputs.py:44-56`) and the projection limits.

**May differ:** the `publication_inputs` pin. It hashes two things
(`w5_heldout_publication_inputs.py:58-70,92-104`):

- the static closure of the entries in `PROGRAM_ENTRIES` (`:59`), which at
  `43d6659c` are `run_w5_heldout_primary` and `w5_heldout_publisher_child`;
- the `OPERATIONAL_DATA` members.

`PROGRAM_ENTRIES` omits the successor caller. R6 therefore adds
`run_w5_heldout_successor` to it, so that the pin covers the code attempt 2
launches. `w5_heldout_publication_inputs.py` is not one of the 11
`PUBLICATION_PROGRAM` files, so that edit is on the 4(c) allow-list. Section
8.1, item 7 bounds the resulting differences.

That closure includes modules that R2 to R4a change, such as
`run_w5_heldout_primary.py`, the operational provisioning, provisioner and
caller, the sequential supervisor and the rank-exit witness. Section 8.1,
item 7 states the exact set of members that may differ. The 11
`PUBLICATION_PROGRAM` files and every `OPERATIONAL_DATA` member other than
the role-source map stay byte-identical, and the checker enforces that.

**Publication inputs (R5b ruling 1, option (b); Appendix G).** This
replaces the earlier custodian check, which compared the diagnostic's
publications with "attempt 1's approved rank plan". That plan has no
counterpart identity, so the comparison is removed. The section 8.1 item
7 checker is the authority for which publication-closure members may
differ between `43d6659c` and H. The diagnostic never compares attempt
1's pin with H's. Every diagnostic record, complete or not, discloses and
binds three bare-hex digests in its `publication_inputs` field (section
5.3):

- `attempt_1_sha256`: the `publication_inputs` pin of attempt 1's
  reviewed runtime envelope (`e3d1a711…`). That envelope file's own
  SHA-256 (`ba59405e…`) is a different value, the diagnostic envelope's
  `attempt_1_envelope_sha256` (R9; O2 finding m1). `bind_attempt_1`
  checks both, each against its own value;
- `head_sha256`: `publication_inputs_sha256` recomputed on H;
- `item_7_check_sha256`: the section 8.1 item 7 checker's result digest.

**Where each digest comes from, and what it is checked against (R5b2
open item; R5b3).** None of the three is compared with another of the
three. Each is bound to the reviewed inputs of the run instead:

- `attempt_1_sha256` is carried by the diagnostic plan. The custodian
  writes it from attempt 1's reviewed runtime envelope. The controller
  reads that envelope from the path the host configuration names
  (`records.attempt_1_envelope`; the plan has no path field), requires
  its digest to equal the diagnostic envelope's
  `attempt_1_envelope_sha256` field, and
  requires its `publication_inputs` pin to equal the plan's value.
- `item_7_check_sha256` is carried by the diagnostic plan. The custodian
  computes it when writing the plan, as the SHA-256 of the exact bytes of
  the section 8.1 item 7 checker's JSON output on (`43d6659c`, H). The
  controller cannot recompute it.
- `head_sha256` is pinned in the diagnostic envelope. The controller
  recomputes `publication_inputs_sha256` over the commitment and its own
  checkout's `read_publication_program`, and refuses before any engine
  call if the two differ.

The binding checks are the three above, and all of them run before any
engine call: `bind_attempt_1` binds attempt 1's envelope and its pin to
the plan, and `verify_computed` binds H's recomputed value to the
envelope. The controller then builds the record's `publication_inputs`
triple from those bound values, and `record_matches_plan` requires the
triple to equal them again before writing. That last check guards the
record builder only. It is not an independent comparison, because both
sides come from the same bound authority (R5b3 closeout, review finding
F5). The earlier sentence that the record "compares no
`publication_inputs` value" meant no comparison with attempt 1; that
remains true.

The P-computed publication digests in the measurement (`policy_sha256`,
`universe_sha256` and `projection_sha256`) are disclosed and bound in the
same record. They are compared with nothing from attempt 1, because
per-run publication output identities (job, snapshot and generation ids)
differ from run to run. No O1 step is added.

**The diagnostic-only composition (R5b2 ruling S1).** The diagnostic does
not run `publish_catalog` (`w5_heldout_catalog_publisher.py:85-151`). It
runs a diagnostic-only composition of the same frozen publication
functions, `tools/w5_preflight_diagnostic_composition.py`, with **no grade
staging**: `grade.tar` never enters diagnostic custody, and no grade role
configuration or grade credential file is written. The composition is
pinned in the diagnostic envelope through the digests of the diagnostic
program. Its unit test states, as an AST bound against `publish_catalog`,
exactly what differs. Each function's `ast.unparse` text, with its
docstring dropped, must equal the frozen function's text after only the
pinned source-text substitutions and line removals that the list below
describes; every other statement is identical and in the same order:

- the study-inputs statement calls `stage_diagnostic_study_inputs` in
  place of `stage_heldout_study_inputs`, with the same keyword arguments.
  That function is bounded against `stage_heldout_study_inputs` statement
  by statement: it omits the grade branch (the `/grader` root, the
  `grade.tar` read and its copy) and nothing else, and it keeps the
  root-isolation checks of `w5_heldout_study_inputs.py:119-124` under the
  G.10 reading R3;
- the role-configuration statement calls `prepare_rank_role_configuration`
  in place of `prepare_generated_role_configurations`, without the
  `grade_root` keyword. That function is bounded against
  `prepare_generated_role_configurations`: it omits the grade
  configuration and credential write and the grade root, and nothing
  else.

The enclosing binder takes a `DiagnosticProvisioning` record, with exactly
the seven fields the body reads, in place of `OperationalProvisioning`;
the AST test bounds the binder too. The rank configuration that the
unchanged body still writes goes to a scratch root that no container
mounts, and the rank login is never given `LOGIN`. The database-side
roles that the frozen bootstrap creates, including the `NOLOGIN` grade
role with a random secret, are not a written grade credential (G.10
reading R8).

**The diagnostic's publication entry (W5REC-R11; section 8.3 finding).**
At H `7a2beb95` the composition sealed the operational plan and started
the frozen child `w5_heldout_publisher_child`, which always calls
`prepare_heldout_postgres_publication`. That entry refuses the generated
native-qualification cohort by design
(`w5_generated_postgres_publication.py:82-84`), so NATIVE10-C could never
publish. The frozen child and `w5_generated_postgres_publication.py` are
`PUBLICATION_PROGRAM` files and stay byte-identical, so the fix is in two
new diagnostic modules, `w5_preflight_diagnostic_publisher.py` and
`w5_preflight_diagnostic_refusal.py`. The envelope's `diagnostic_program`
pins both, and neither is in a frozen closure, the census or the role map.
The composition gains these substitutions, each in its AST bound:

- in `publish_catalog` and the binder, the sealed plan's
  `'schema': SCHEMA` becomes
  `'schema': DIAGNOSTIC_SCHEMA, 'kind': diagnostic_publication_kind(bodies.commitment)`,
  and `publisher_command(` becomes `diagnostic_publisher_command(`;
- `diagnostic_publisher_command` is bounded against `publisher_command`:
  it differs only in starting `DIAGNOSTIC_BOOTSTRAP`.

The child, `w5_preflight_diagnostic_publisher`, has its own text bounds:

- `run_diagnostic_publisher_child` equals `run_heldout_publisher_child`
  except for three things: the field tuple (`DIAGNOSTIC_PLAN_FIELDS`, the
  frozen fields plus `kind`), the schema
  (`cloe-w5-preflight-diagnostic-postgres-publisher-v1`), and the prepare
  call, which is `prepare_diagnostic_postgres_publication(..., kind=plan['kind'], ...)`;
- its `main` equals the frozen `main` except for the run call;
- `DIAGNOSTIC_BOOTSTRAP` equals the frozen `BOOTSTRAP` except for the
  module and entry it starts (`relay_main`).

`prepare_diagnostic_postgres_publication` takes a closed `kind`:

- `native10c` accepts only a commitment whose digest equals
  `NATIVE_QUALIFICATION_COHORT`, then runs the shared
  `_prepare_generated_publication` recipe that every wrapper uses;
- `operational` returns the frozen `prepare_heldout_postgres_publication`
  unchanged, guard included;
- any other value refuses with `w5_diagnostic_pg_publication_kind`.

The composition derives the kind from the commitment, and the child
re-checks it against the commitment, so a plan cannot name a wider
scope. Each child refuses the other's plan. The operational plan has no
`kind` and the v1 schema, and the frozen child refuses the diagnostic
schema and the extra field. The operational binder, its child and
`prepare_heldout_postgres_publication` are unchanged and still refuse the
native-qualification and dry cohorts. Appendix K records what this does
not check (readings K.R3 to K.R5).

**The publication members belong to the guest (W5REC-R12; section 8.3
finding).** The diagnostic entry runs as euid 0. The composition writes
`sqlite-local` and `sqlite-attempts`, and the publisher child writes
`postgres-attempts`, under the guest-owned `/publications` root as root,
0700 and 0600. After the published-files check and before the publisher
is retired, `bind_host.publish` calls
`give_generated_publications_to_guest` on that root with the guest uid and
gid, as `w5_heldout_role_provision.py:64` and
`w5_generated_rehearsal_owner.py:79` do. That function validates the whole
tree first (exactly the three members; directories, or single-link regular
files; one device; each owned by euid or the guest). It then makes every
member the guest's, 0700 or 0600. A refusal there is a `publication`
failure, and `refusal.json` names its code. Nothing later writes under
`/publications`, and P mounts it read-only. Appendix K.8 lists every other
tree a diagnostic guest mounts.

**Input.** A fresh custodian directory that holds only `evaluator.tar`,
digest-checked against the commitment.

- The custodian copies it out of custody with a documented single-member
  extraction that never opens `grade.tar`.
- The diagnostic refuses if `grade.tar`, or any member other than
  `evaluator.tar`, is present, if the directory is a symbolic link or not
  private to the custodian, or if `evaluator.tar` is not a single-link
  regular file whose digest equals the commitment's `evaluation_sha256`.

**`grade.tar` on the rank side.** In-tree staging puts `evaluator.tar` and
`grade.tar` in one `cohort_inputs` directory
(`w5_heldout_operational_provisioning.py:85,179`).

- `stage_heldout_study_inputs` (`w5_heldout_study_inputs.py:117-131`) is
  host-side. It reads both files, digest-checks `grade.tar`, and copies it
  as opaque bytes into the grade-only `/grader`.
- It refuses if any rank mount aliases `/grader` (`:119-124`). The rank
  guest therefore cannot read `grade.tar`. The host-side provisioner can.
- Attempt 2 keeps that staging unchanged, because it is a grade-side
  input path that the recovery must not alter. The diagnostic, which needs
  no grade input, uses the separate custody directory above.

**Catalog and retirement scope.** The diagnostic shares none with any
attempt:

- it publishes under its own catalog identity;
- its retirement scope is its own;
- its worker attempt ids differ from every attempt's.

Attempt 2 never reuses a diagnostic vector, response or publication.

### 5.3 Output

The output schema is `cloe-w5-heldout-preflight-diagnostic-v1`. It
contains:

- **Digests:** the cohort and commitment digests, the publication content
  identities, the diagnostic plan and envelope digests, the H commit and
  tree, and `measurement_sha256`.
- **Every condition in section 4:** a held/failed boolean and a count of
  offending files, slots, bindings or records.
  - `F9` is a boolean only.
  - `T3` adds a count per immediate-refusal code, from the closed code list
    that R1 fixes (section 4.1). It also adds one count of slots with
    pre-omissions or admitted bindings ≠ selected and no immediate
    envelope.
- **Disclosure counts:**
  - the eligible-file count;
  - the count of public bindings, and the count of those with no eligible
    file;
  - a 3×2 table: files with 0, 1 or more than 1 lexical entries, crossed
    with files with or without fit document records;
  - the count of declared preparation exclusions per closed reason
    category;
  - **the fusion-projection-gap disclosure** (Appendix D, B1). It reports
    two counts:
    - `gap`: files with at least one lexical entry and no fit document
      record;
    - `gap_covered`: those `gap` files that at least one declared
      preparation exclusion covers.

    An exclusion is a `PairExclusion(canonical_key, source_binding_id, reason)`
    (`tools/retrieval_public_text_contracts.py:207-217`), held on
    `PublicTextPreparation.exclusions`
    (`tools/retrieval_public_text_descriptors.py:160`). It names a graph
    canonical key and a binding, not a file. An exclusion covers the file
    `(alias, relative_path)` when its `source_binding_id` is the binding
    id of `alias` in the publication pair, and the admitted pair that it
    was recorded for (`retrieval_public_text_descriptors.py:357,375`) has
    that `source_relative_path`. The same function also records
    exclusions with no admitted pair, when `admit_document_pair` refuses a
    verified representation (`retrieval_public_text_descriptors.py:317-325`;
    `tools/retrieval_public_text_admission.py:144-199`). Its first four
    gates refuse before a path is selected (`:165-178`), and none of its
    exclusions records the path (`:161-163`), so such an
    exclusion carries no file. R5a must map each of these to a file
    deterministically, or stop and return for a design decision. It must not treat one as covering no file merely
    because it has no admitted pair. R5a fixes this join from inputs P
    already holds. An exclusion that maps to no file of the universe covers none,
    and one that maps to several files covers each. If R5a cannot make the
    join deterministic without new access or a change to a frozen module,
    it stops and returns for a design decision.

    R5a ruling 2 (Appendix G.2) settles this: an exclusion that maps to
    no file is accepted as a disclosure-only undercount of `gap_covered`,
    and the record discloses their count as `g4_fileless` (see "Fields
    added by R5b2" below).

    The disclosure is not a condition, and it is not part of `C`
    (section 7.1);
  - **the zero-entry disclosure** (Appendix D, T6). It reports two counts:
    - `zero_entry_measured`: files with 0 lexical entries and at least one
      fit document record. This is the population of the retired `T6`;
    - `zero_entry_unmeasured`: files with 0 lexical entries and no fit
      document record.

    Neither count is a condition, and neither is part of `C` (section
    7.1);
  - whether any record was truncated.
- **Request caps:** `request_caps_passed`, the result of the
  `0 < documents <= 80` census and `check_request_caps` on the combined
  tuple (section 4.1).
- **The `43d6659c` predicate:** the ten original clauses of
  `classify_preflight`, each as a boolean, and the verdict they give
  (`P_old`).
- **Query encoding:** the count of query records encoded, and the W_Q
  attempt id digest. The controller chose that attempt id, so it writes
  this digest into the record itself. It is not taken from P's output.
- **Fields added by R5b2 (Appendix G).** The record carries its `index`,
  the `publication_inputs` triple (section 5.2), and a `status` of
  `complete` or `incomplete`. An incomplete record names one
  `incomplete_cause` from a closed set of controller-observed stages, and
  its measurement is null. The disclosures add `g4_fileless`, the count of
  `public_text_selected_evidence_missing` exclusions that the exclusion
  join maps to no file (R5a ruling 2). That count is a disclosed
  undercount of `gap_covered`, and at most that category's exclusion
  count.

It never contains paths, binding aliases, terms, texts, per-task or
per-ordinal values, token values or vectors.

**Closed value ranges.** P's output is validated as a closed channel, not
only by type:

- every integer has a closed range taken from public constants. R5a fixes
  the bound table, and O2 reviews it. For example, slot counts are at most
  72, public-binding counts at most 2, and query-record counts at most 25;
- a count whose condition is a cap saturates at one above that cap. For
  example, document records saturate at 81 (cap 80) and combined records
  at 501 (cap 500), so a count cannot carry an arbitrary value;
- booleans must be strict JSON booleans;
- the per-refusal-code keys of `T3` must come from its closed code list;
- cross-sums must be consistent. The 3×2 table sums to the file census,
  each condition's boolean agrees with its count, and `P_old` agrees with
  its ten clauses. In the fusion-projection-gap disclosure,
  `gap_covered` ≤ `gap`, and `gap` equals the sum of the table's two
  cells for 1 and more than 1 lexical entries without fit document
  records. In the zero-entry disclosure, `zero_entry_measured` and
  `zero_entry_unmeasured` equal the table's two cells for 0 lexical
  entries, with and without fit document records.

**Residual channel: `measurement_sha256`.** The digest is 256 bits that
the host cannot recompute, because it decodes no case. A P that encoded
other information in it deterministically would also agree across two
diagnostics and pass NATIVE10-B. Such encoding would be **detected after
the fact, not prevented**: attempt 2's `T10` gate recomputes the digest
inside the rank guest, and any mismatch refuses ranking. Prevention rests
on the O2 review of P's digest computation, which must be the section 4.4
function called on the `FitObservation` and detail that P built. The
channel is disclosed in section 5.6 and section 10.

**Residual channel: incomplete causes and publication digests (R5b2).**
An incomplete record's `incomplete_cause` names a stage that the
controller observes failing, but P chooses whether its own stages fail
and which one: `measurement_guest_requests`, `admission_identities`,
`measurement_guest_measure` or `measurement_refused`. P can also make a
worker or verifier refuse by emitting a wrong identity. That is a few
bits per diagnostic, over at most four diagnostics, that P controls and
the ledger keeps permanently. The P-computed publication digests
(`policy_sha256`, `universe_sha256` and `projection_sha256`) are likewise
not recomputed by the host. Like `measurement_sha256`, these channels are
**disclosed, not prevented**; prevention rests on the O2 review of P's
code, and section 5.6 records them.

**The refusal sibling (W5REC-R11).** NATIVE10-C's record at H `7a2beb95`
said only `publication`: the publisher child's stderr is discarded, so its
refusal code was lost. The record and its ledger member keep the R5b2
field set (Appendix K, reading K.R1). Instead, the controller writes
`refusal.json` beside `record.json` in the run root, with schema
`cloe-w5-heldout-preflight-diagnostic-refusal-v1`. It is closed, and
holds exactly four keys:

- `schema`;
- `record_sha256`: the SHA-256 of the record's canonical bytes;
- `incomplete_cause`;
- `refusals`: the failed stages, in order, each as `{stage, code}`.

Its rules:

- **When it is written.** Only when the cause is `publication` or
  `cleanup_unverified`, the two host-observed causes whose code P cannot
  choose (reading K.R2).
- **Stages.** Each stage is one of those two, at most once, and in that
  order. The last stage is the record's cause. A publication failure
  followed by a failed database removal keeps both codes.
- **Codes.** A publication code is the `matched_input:` refusal
  (lowercase, at most 128 characters after the prefix), else the
  exception class name, else `Exception`. A `cleanup_unverified` stage
  always has the one constant code `matched_input:w5_diagnostic_cleanup`,
  whatever the removal or census raised, because a removal can follow
  P's stages (reading K.R2). A code is never a message, a path or a
  traceback.
- **The relayed child code.** The publisher child writes its own code to
  `diagnostic-publisher-refusal.json` in its verified work root,
  exclusively and without following links, before it exits nonzero. The
  entry point relays that code unchanged into the publication stage. An
  unreadable or malformed member becomes
  `matched_input:w5_diagnostic_publisher_refusal`.
- **Best effort.** A sibling that cannot be written never blocks the
  record or the ledger write.

The sibling is not a ledger member, so no ledger validator reads it.

The diagnostic reports measurements, not a verdict. The reviewer applies
section 4.

### 5.4 Ledger state machine

Diagnostic `n` is recorded in the recovery ledger as
`w5r-diagnostic-<n>-<Dn>.json`, where
Dn = `sha256("cloe-w5-matched-heldout-v1\ndiagnostic-<n>\n<cohort>\n")`.

**Preconditions**, checked by the entry point:

- the reservation ledger holds `primary-<P>.json` and no `successor-`
  slot;
- the recovery ledger holds the three O0 records (section 6) and
  `w5r-attempt-1-disposition-1.json`. "The O0 records" means the latest
  record of each kind, after any superseding records. Disposition-1 must
  name exactly those three digests, and each must pass the R4b
  validators;
- it holds no `w5r-decision-*` record, and no disposition later than
  `disposition-1`;
- every `w5r-diagnostic-<m>` for m < n exists;
- n ≤ 4.

**Generated diagnostics.** NATIVE10-C and the R5b tests meet these same
preconditions in generated form. Each uses a fresh generated reservation
ledger and a fresh generated recovery ledger, outside any qualification
home and sharing no backing with any operational root. The generated
reservation ledger holds a generated `primary-<Pg>.json`, where Pg is P's
formula over the generated cohort. The generated recovery ledger holds
three generated O0 records and a generated disposition-1. All of them are
written through the R4b validating writer, by the R4b fixture builder in
`tools/w5_generated_*.py`, which R7 wires into generated qualification.
The preconditions apply unchanged; there is no test-only bypass.

**Dispositions.** Under this ADR the recovery ledger holds dispositions
only at these points:

- `disposition-1` (O0);
- exactly one **terminal disposition**, `w5r-attempt-1-disposition-2.json`
  (section 7.4.2), written at O6, which records one of these:
  - a branch (c) result;
  - a branch (d) result;
  - a branch (e) result once the cap is reached, which records the
    maintainer's decision;
  - a branch (e) result whose cause is an O0 error found after
    disposition-1 (section 6), written at once, below the cap too, which
    records the maintainer's decision. The review it rests on names the
    (e) cause `o0_error_after_disposition_1` (section 7.1);
- after a successor decision, the O9 disposition
  `w5r-attempt-2-disposition-1.json` (section 7.4.4), which records
  attempt 2's reviewed outcome. It rests on the O8 review
  `w5r-attempt-2-review.json` (section 7.4.3).

Any other branch (e) result below the cap writes no disposition. The
review records it, and a further diagnostic or review may follow within the cap.
So "a disposition later than `disposition-1`" and "a terminal
disposition" mean the same thing before any decision. Either one ends the
diagnostic and review sequence under this ADR.

The diagnostic never writes to the reservation ledger. Its plan schema is
`cloe-w5-heldout-preflight-diagnostic-plan-v1`. `MatchedLaunchPlan`, both
operational callers and every grade binder refuse that schema.

A **complete diagnostic** is one that finished with every field present.
If diagnostic n fails, diagnostic n+1 may run under a fresh approval,
within the cap. A failed diagnostic is recorded too, as an incomplete
record with its cause, and it counts toward the cap (R5a ruling 3;
Appendix G). A review that compares two diagnostics with a true `head`
flag must cite two complete diagnostics on the same H. They must agree on
all ten `P_old` clauses, every condition boolean and
count, every disclosure count, `request_caps_passed` and
`measurement_sha256`.

**Approval, run root and a killed controller (R5b2 open item; R5b3).**

- **Approval.** Each run needs an operator approval
  (`cloe-w5-heldout-preflight-diagnostic-approval-v1`) bound to the
  diagnostic plan's digest and to index n. The plan names n, and the
  controller requires it to equal the n that the preconditions return.
- **Run root.** The controller creates the run's private root
  `diagnostic-<n>-<first 12 hex of the approval digest>` exclusively
  under the custodian's diagnostic runs directory. An existing root
  refuses, so one approval drives at most one run.
- **The publisher's work root** is `publisher-work` inside the run root,
  created fresh by each run; the host configuration names no work root.
  The captured public working copy, the publisher home, the publisher
  plan and its report therefore stay with the run's evidence and are
  never reused by a later run (R5b3 closeout, review finding F2).
- **Before the run root.** Every refusal the controller can make without
  an engine runs before the run root exists, so a refusal never uses up
  an approval: the four records and attempt 1's envelope, every
  recomputed envelope value (including both capsule manifest pins), the
  worker source closure and the model bootstrap against their envelope
  pins, and the custody directory (R5b3 closeout, review findings F1 and
  F3).
- **Pre-spend source checks (R9; O2 findings M6 and B1).** In the same
  step, before the custody directory, the engine census and the run root,
  `prepare_run` runs `tools/w5_preflight_diagnostic_prespend.py`:
  - `check_database_image`: the host's database arguments hash to
    `database_args_sha256`, name `database_image` as the third-from-last
    argument followed by `-c` (the shape `run_owned_database` later
    requires), and never name `guest_image`
    (`w5_diagnostic_database_args`, `w5_diagnostic_database_image`);
  - `check_worker_sources`: the on-disk files, not only the host
    configuration dict. The model source manifest is read under its
    `model_source_manifest` pin; `verify_capsule` requires the model
    root's `source` directory to hold exactly the manifest's members with
    equal digests; every worker-closure entry equals its manifest entry,
    and `closure_identity("worker", …)` equals `worker_closure`
    (`w5_diagnostic_worker_sources`). The model root's `artifacts`
    directory passes `verify_artifact_directory`, its profile identity
    equals the `model` pin, and the derived requirements equal
    `model_requirements` (`w5_diagnostic_model_root`).

  A failure therefore refuses before any run root, publication or index
  spend. `stage_worker` still checks the same bytes again after the run
  root, and the frozen worker's equality check still runs last.
- **Before any start.** The controller lists, by name only, every
  container and volume whose name starts with `cloe-w5-diag-`, and
  refuses while any exists.
- **A killed controller** writes no record. Its run root, with the
  evidence it holds, is retained. Its containers and volumes may remain,
  and the next run is then refused by the census above. A new diagnostic
  needs a fresh approval bound to the next index n. Because no record was
  written, that is the same n.
- **Disclosed consequence.** An aborted run is not counted by the ledger
  toward the cap of four. It is never invisible: each needs its own
  operator approval, leaves its run root, and blocks the next run until
  the operator's manual cleanup. The O5 reviewer lists every run root in
  the runs directory, and cites any aborted run in the review.

**Manual cleanup after a killed controller.** The operator, not the
controller, does this, and records it in the run root's `cleanup.md`:

1. List the leftovers: `docker ps -a --filter name=cloe-w5-diag- --format '{{.ID}} {{.Names}}'`
   and `docker volume ls --filter name=cloe-w5-diag- --format '{{.Name}}'`.
2. Remove each container by its full id: `docker rm -f <id>`.
3. Remove each volume by its exact name: `docker volume rm <name>`. Never
   mount, copy, export or inspect the volume's content first; a response
   may still be in it.
4. Repeat step 1 and require both lists to be empty.
5. Leave the run root and its evidence in place.

**The same H.** Every diagnostic record, complete or not, carries the H
commit and tree that it ran on (section 5.3; R5b). The controller knows
them before it starts. Two diagnostics whose recorded H differ are not two
complete diagnostics on the same H, whatever else they agree on. Neither
is a disagreement: a review that cites such a pair has cause
`fewer_than_two_complete_diagnostics`, not `diagnostics_disagree`
(section 7.1). This matches the restart rule of section 9, under which
diagnostics run on a superseded H do not count toward the two.

**Reviews** are `w5r-review-<k>.json`, with k = 1, 2 or 3, in order.

- The latest review supersedes earlier ones.
- No review may be written after a `w5r-decision-*` record or after any
  disposition later than `disposition-1`.
- Reaching the cap on diagnostics or reviews without a branch (a) or (b)
  result is branch (e).

### 5.5 Why it is not exposure, and what it discloses

The protocol defines exposure as score, rank or metric exposure (lines
129-137). The diagnostic produces none of these:

- no treatment executes a request;
- no process can form a fusion rank, and the measurement guest's residual
  native and lexical capability is bounded, disclosed and never exercised
  (section 5.1);
- golds are absent;
- no metric is computable.

Its outputs are the structural, pre-query facts the protocol requires to
be verified "independent of terms, scores or golds" (lines 30-31), and
the tokenizer fit it requires to be confirmed (line 88). Recovery forbids
changing cases or treatments, so the counts cannot feed tuning. The
recovery ledger records each diagnostic as `structural_floor_disclosure`.

**Query encoding is disclosed.** W_Q encodes the clues of the frozen
fusion queries outside any attempt. Protocol line 182 forbids hidden
warm-up within an attempt. The diagnostic's encoding is disclosed in its
record, and it shares no process, container, cache, response, catalog or
publication with any attempt. It is therefore neither hidden nor a
warm-up of an attempt. Protocol lines 82-83 ("extra model exchanges
invalidate the fixed input") govern exchanges within an attempt. Attempt 2
still makes exactly its own single exchange.

### 5.6 Review of the diagnostic run itself

Before the diagnostic touches the sealed cohort:

- NATIVE10-C (section 8.3) runs it on a generated cohort;
- an independent reviewer reviews its envelope, which covers the worker,
  artifact closure, publication lifecycle, the measurement guest, both
  one-use worker commands and the two verifier children (protocol lines
  215-217). The review records the measurement guest's residual native and
  lexical capability (section 5.1) and its PostgreSQL grants, including
  the privilege kinds the grant verification does not cover (Appendix
  G.10, reading R12);
- that review also checks the host controller, not only the rendered
  container bindings. It reads the controller's complete list of engine
  calls and their source, and requires that no call copies from, exports,
  inspects or mounts a response volume other than the create, the three
  attachments (the init container, then W_x, then V_x) and the delete of
  section 5.1 (Appendix G.10, reading R4), and that the
  controller relays only R_D, R_Q and the verifier outputs. It also checks
  that the controller only validates `admission-identities.json` and
  hashes R_D and R_Q, never parsing them, and it reviews the admission
  packet fields that the diagnostic plan pins (R5b ruling 2);
- it reviews P's output bound table (section 5.3) and P's
  `measurement_sha256` computation, and it records the residual 256-bit
  channel of section 5.3. It also records the residual channels of the
  P-computed publication digests and of P's choice of incomplete cause
  (section 5.3);
- it reviews what R5b3 added (Appendix G.10): the diagnostic-only
  composition and its AST bound (section 5.2); the init container's
  profile and pinned program; P's network literal and its PostgreSQL
  grants; the P and V source capsules and their manifests; the W_x
  renderer and its `check_owned_role` variant; the admission-packet
  constants; the private-marker list P's scope uses
  (`private_markers_sha256`, reading R10); and the closed inputs the
  controller writes for P and for each verifier;
- it reviews the runtime block's two images and declared store (R9,
  section 5.1): the database image runs PostgreSQL 16 with the pinned
  database arguments, the guest image holds the Python the guests exec,
  each pin is in the digest form its store reports, and the guest image's
  provenance is stated: the guest image is the `sdk_image` of attempt 1's
  operational database plan, and the envelope records that equality
  check (ruling P1, Appendix J.6);
- the operator approves that exact envelope.

## 6. Custodian records for attempt 1 (O0)

The record shapes are defined here. R4b's validators accept exactly these
shapes, and no later phase may change them; H's validators re-check every
O0 record at the section 5.4 and section 7.6 prechecks. Every record is
canonical JSON, written exclusive-create into the recovery ledger. The
custodian writes them, and none contains case material.

**O0 runs after R4b and before O4.** Each O0 record and disposition-1 is
written only through R4b's validating writer, which validates the record
against its shape below before the exclusive-create write. A record that
fails validation is never written.

**Superseding records.** An O0 record is never rewritten. If the custodian
finds an error in one before disposition-1 is written, they append a
superseding record of the same kind, `w5r-o0-<kind>-<P>-s<k>.json` with
k = 1, 2 or 3 in order. Each names the digest of the record it supersedes
(the original for k = 1, otherwise `-s<k-1>`) and a reason, and it passes
the same validation. "The O0 records" then means the latest record of each
kind, and disposition-1 names those three digests.

- If a fourth correction of one kind would be needed, no disposition-1 is
  written under this ADR, and the maintainer decides.
- No superseding record may be written after disposition-1. An O0 error
  found after disposition-1 is branch (e), and because nothing under this
  ADR can correct it, the maintainer decides at once: O6 records that
  decision as the terminal disposition without waiting for the cap
  (section 7.2).
- An O0 error found after the decision is written (O7 to O9) cannot be
  corrected under this ADR either, and the section 7.6 precheck, which
  re-validates only record shapes, would not catch it. If `successor-1`
  has not launched, the operator does not launch it, writes no further
  record under this ADR, and the maintainer decides. If attempt 2 has
  already run, the O8 review records the error, the O9 disposition rests
  on that review, and the maintainer decides attempt 2's label
  (section 7.5).

1. **`w5r-o0-launcher-<P>.json`** (`cloe-w5-recovery-launcher-record-v1`).
   The custodian reads attempt 1's launcher run record and records:
   - `launcher_sha256` (`904bd828…`, full value) and
     `run_record_sha256`;
   - `exported_members`, as listed by the run record. It must be exactly
     `["shared-rank-authority/terminal-<plan>.json"]`, with that member's
     digest;
   - `supervisor_removed: true`;
   - `residual_journal: "none"`.

   If the run record lists any other export, or no removal, the record
   says so, and the review treats it as branch (e) until the custodian
   resolves it.
2. **`w5r-o0-provenance-<P>.json`** (`cloe-w5-recovery-provenance-v1`). The
   custodian recomputes `MatchedLaunchPlan.identity()` at `43d6659c` from
   attempt 1's approved plan record. It requires that value to equal three
   things: the approval pin, the terminal file name `terminal-<plan>.json`,
   and `report.plan_sha256`. It records the three digests and whether they
   matched. It also records that the run record names the approved image
   and wheel digests.
3. **`w5r-o0-exposure-<P>.json`** (`cloe-w5-recovery-exposure-scan-v1`). The
   custodian mechanically scans attempt 1's retained logs, the outbox and
   the exported terminal for these pattern classes:
   - any public relative path of the cohort's file universe;
   - metric names (`ndcg`, `mrr`, `recall`) with numeric values;
   - journal row keys (`hits`, `"ranked"` states);
   - float arrays of the model dimension.

   **Pattern source.** The path patterns come only from evaluator-side
   public relative paths: the file universe that `evaluator.tar` and the
   publication inputs name. A gold is a binding identity plus a public
   relative path, so the public-path class already covers every gold path,
   and there is no separate gold class. O0 reads no gold and never opens
   `grade.tar`.

   It records only the scanned members' digests and a zero or non-zero
   count per class. The reviewer sees only this record.

   **A non-zero class** means attempt 1 may have exposed case material or a
   rank. No disposition-1 is written under this ADR, no diagnostic can
   run (section 5.4), and the maintainer decides.

Then the operator writes **`w5r-attempt-1-disposition-1.json`**
(`cloe-w5-heldout-attempt-disposition-v1`), through the same validating
writer, and only if every exposure class is zero. It records section 1
with the initial classification `incomplete_technical`, the exposure state
`none`, and the digests of the latest O0 record of each kind.

No residual journal exists, so no section 3.3 floor check can run on
attempt 1. Branch (d) (section 7.2) remains defined in case a copy is ever
found.

## 7. Rank-blind review, decision and successor

### 7.1 Review

The reviewer is independent and has had no case, gold or treatment-output
access. They read only these:

- the attempt 1 record (section 1) and the three O0 records;
- disposition-1;
- the diagnostic records;
- this spec and ADR 0244;
- the source diff from `43d6659c` to H, with the item 6 table;
- the runtime review receipt and review result that the operational
  caller pinned for attempt 1, and the cohort's custody and approval
  records, limited to one question: whether "exactly one lexical entry" or
  "every public binding holds an eligible file" was adopted as the
  reviewed floor.

They issue `cloe-w5-heldout-recovery-review-v1` as `w5r-review-<k>.json`.
It names:

- the two diagnostics it relies on, and their clause-by-clause comparison;
- `P_old`;
- `C`, the section 4 classification, as sets of F and T names. The
  section 5.3 fusion-projection-gap and zero-entry disclosures are
  recorded in the review but are not part of `C`;
- the attribution of every `P_old`/`C` difference to a section 4.2 ruling.
  A difference that a zero-entry file causes is attributed to the
  at-most-one and `T6` rulings by name (section 4.2, "No collateral
  effect");
- the branch it reaches;
- for branch (e), its cause, from a closed set that R4b fixes. The set
  includes `o0_error_after_disposition_1`, the only (e) cause that permits
  a terminal disposition below the cap (section 5.4);
- the defect codes;
- the expected `measurement_sha256`;
- **`head`**: the H commit and tree that both compared diagnostics
  record, as `{commit, tree}`. It is non-null exactly when the comparison
  is present and its `head` flag is true. Otherwise it is `null`.

**The comparison's `head` flag (corrected by R0C).** The flag records
whether the two diagnostics ran on the same H (section 5.4). It is not an
agreement field like the others. A false flag means the pair does not
count, so the causes rest on it as follows:

- `diagnostics_disagree` requires two cited diagnostics, a comparison, a
  true `head` flag, and at least one other compared field that disagrees;
- `fewer_than_two_complete_diagnostics` requires either fewer than two
  cited diagnostics, or two with a comparison whose `head` flag is false.

R4b's validator treats a false flag as a disagreement and accepts it only
under `diagnostics_disagree` (`tools/w5_recovery_review.py:119-128` and
`:154-158`, pinned by
`src/test/unit/python/tools/w5_recovery_review.unit.test.py:100`), and it
records no H. R4c corrects both (section 9). No review exists yet, because
reviews are written at O5, after O1. The v1 review shape is therefore
corrected in place, and its schema name does not change.

**One more reviewer check.** The reviewer checks that the O0 launcher
record's `launcher_sha256` begins with the section 1 prefix `904bd828`.
If it does not, the result is branch (e), with cause
`o0_record_unresolved` before disposition-1, or
`o0_error_after_disposition_1` after it.

### 7.2 Decision tree

In every branch, attempt 1 stays `incomplete_technical`. Every branch
shares one diagnosed technical defect: the host could not witness and
record a protocol-sanctioned rank terminal, and it did not persist the
journal. The common defect codes are `host_rank_terminal_unwitnessed` and
`rank_journal_not_persisted`.

| Branch | Condition | Result |
|---|---|---|
| (e) indeterminate | any of: fewer than two complete diagnostics; diagnostics that disagree on any compared field; attempt 1 does not reproduce, because `P_old` is not `below_floor`, or `F6` or `F7` holds, or `request_caps_passed` is false (section 4.1); an O0 record that is inconsistent or unresolved; the cap reached | No decision. Below the cap no disposition is written, and a further diagnostic or review may follow (section 5.4). At the cap, the maintainer decides, and O6 records that decision as the terminal disposition. An O0 error found after disposition-1 cannot be corrected under this ADR (section 6), so the maintainer decides at once, below the cap too, and O6 records it the same way. No successor under this ADR. |
| (a) implementation defect only | `P_old` is `below_floor` and `C` is empty | The operator may issue `w5r-decision-1-<S1>.json` (`cloe-w5-heldout-recovery-decision-v1`), authorizing `successor-1` on the exact same cohort with the corrected code. The defect codes are the common codes plus each `43d6659c` rule that misfired, for example `R_lexical_entries_exactly_one`. The expected witnessed outcome is a complete ranking. |
| (b) genuine floor | `P_old` is `below_floor`, `request_caps_passed` is true, and `C` has F names, no T names, and neither `F6` nor `F7` | The operator may issue the same decision for `successor-1` on the exact same cohort with the corrected code. The defect codes are the common codes. The F names are disclosed in the review and the decision. The expected witnessed outcome is `inconclusive_floor`. Once it is witnessed and reviewed (O8), it becomes the reviewed W5 outcome. |
| (c) technical condition | `C` has any T name, with or without F names | No successor under this ADR. The F and T names are disclosed. O6 writes the terminal disposition. Correcting a T condition needs a new design decision, which defines its own diagnostics and records. Nothing more is recorded under this ADR's state machine. |
| (d) residual integrity | a journal copy of attempt 1 is found whose digest matches the terminal but which fails a section 3.3 floor check | The integrity path. The finding is recorded, and integrity, ownership and cleanup must be independently restored (protocol lines 135-136). A new design decision is needed. No successor under this ADR. |

Branch (a) has one further check. The review may find that "exactly one
lexical entry", or "every public binding holds an eligible file", was the
reviewed floor (ADR 0244, first item under "This decision would be wrong
if"). If the `43d6659c` clause concerned is one that fails over the
diagnostics, the result is (e), and the maintainer decides.

**Attribution of each correction to the diagnosed defect.** Protocol
lines 133-134 allow a recovery to correct "only the diagnosed technical
defect". The review attributes every correction in H that can affect
attempt 2 to a defect code:

- the terminal v2 schema, the closed host acceptance set, the status
  mapping and the gate fall under `host_rank_terminal_unwitnessed`. That
  includes reordering the mapping so that `inadmissible` comes ahead of
  `cleanup_unverified`, which applies protocol precedence items 1 and 2
  (protocol lines 246-249). Without it, the host would record a
  protocol-sanctioned `inadmissible` terminal as `cleanup_unverified`;
- the evidence root, the copy, the manifest and the launcher export fall
  under `rank_journal_not_persisted`;
- in branch (a) only, each `43d6659c` floor rule that misfired on this
  cohort's diagnostics gets its own `R_*` code, for example
  `R_lexical_entries_exactly_one`;
- in branch (b), only the two common codes apply. The section 4.2
  attribution must show that no other rule change moves this cohort's
  outcome: every F name in `C` corresponds to a `43d6659c` clause that
  also fails in `P_old`, so the outcome is `below_floor` with or without
  the corrections.

A correction that the review cannot attribute in this way makes the result
branch (e).

### 7.3 Decision

The decision record names:

- the reservation slot `primary-<P>.json` and disposition-1;
- the branch, (a) or (b);
- the latest review and its digest, and the two diagnostics' digests;
- the defect codes;
- the F names (branch (b));
- the expected `measurement_sha256`;
- **H**: the commit and tree identities of the frozen recovery head, as
  `head`. They must equal the H that both diagnostics record (section
  5.3). The decision's `head` equals the latest review's `head`, and R4c's
  writer and loader enforce that. Section 7.4.5 says how the review's
  `head` is tied to the diagnostics;
- index 1.

S1 = `sha256("cloe-w5-matched-heldout-v1\nsuccessor-1\n<cohort>\n")`.
Because the decision and the slot name are deterministic, a second decision
cannot spend the successor twice. Index 2 or higher needs a new ADR.

### 7.4 Records

All recovery records are exclusive-create members of the recovery ledger.
None is ever rewritten.

- Each disposition after disposition-1 names three things: the digest of
  the disposition before it, the review it rests on, and the new reviewed
  outcome. Earlier classifications stay readable.
- The new host path never re-witnesses attempt 1.

Sections 7.4.1 to 7.4.5 were added by R0C. They define the records that
R4b's ledger refuses until a spec names them
(`tools/w5_recovery_records.py:8-11`, `tools/w5_recovery_ledger.py:10-11`).

Each record below follows R4b's conventions:

- it is canonical JSON with exactly the listed keys plus `schema`;
- booleans are strict, and digests are bare lowercase SHA-256 hex;
- a **reference** is `{name, sha256}`, naming a present ledger member by
  its exact bytes;
- it holds no case material, score, rank or metric.

#### 7.4.1 Chain rules

- **One ending before attempt 2.** At most one of the decision and the
  terminal disposition exists.
- **Every later disposition refers back to disposition-1.** Its
  `previous` is a reference to disposition-1. Before the terminal
  disposition (O6) or the O9 disposition, no disposition later than
  disposition-1 exists, and the two never coexist, because O9 needs a
  decision.
- **Order.** The attempt 2 terminal needs the decision. The O8 review
  needs the attempt 2 terminal. The O9 disposition needs the O8 review.
  Each of these three has one fixed name, so each is written at most once.
- **Closed after the end.** No diagnostic, review or decision is written
  after the terminal disposition. No diagnostic or review is written after
  the decision.
- **Nothing after O6 or O9.** Once the terminal disposition or the O9
  disposition is written, R4c's writer refuses every kind that this spec
  defines. A later maintainer decision that needs a ledger record, such as
  the section 3.3 destruction decision, needs its own member name and
  shape, defined by the decision that authorizes it.
- **No record for a manifest-absent attempt.** An attempt 2 whose terminal
  records no evidence manifest gets no O8, no O9 and no other ledger record;
  the prompter's decision on it lives in the rulings file and the retained
  evidence folder, and no later O-step treats that attempt as reviewed
  (section 7.4.3, R6b ruling F3).

#### 7.4.2 Terminal disposition (O6)

The terminal disposition is `w5r-attempt-1-disposition-2.json`, with
schema `cloe-w5-heldout-attempt-terminal-disposition-v1`.

| Field | Rule |
|---|---|
| `reservation_slot` | `primary-<P>.json` |
| `previous` | reference to disposition-1 |
| `review` | reference to the latest review |
| `diagnostics` | references to every diagnostic present, in index order; zero to four |
| `branch` | `c`, `d` or `e`, equal to the review's |
| `cause` | equal to the review's: an (e) cause, or `null` |
| `classification` | equal to the review's (`{floor, technical}` or `null`) |
| `defect_codes` | equal to the review's |
| `reviewed_outcome` | `"incomplete_technical"` |
| `exposure` | `"none"` |
| `maintainer_decision_sha256` | hex for (e); `null` for (c) and (d) |

**When (e) is allowed.** A branch (e) terminal disposition is allowed only
if one of these holds:

- the review's cause is `o0_error_after_disposition_1`;
- its cause is `cap_reached`. R4b's writer already refuses that cause
  before the cap (`tools/w5_recovery_ledger.py:256-258`);
- the review's index is 3, so no further review can follow.

So a review written before the last diagnostic cannot end the sequence
while a further review could still use that diagnostic.

**The maintainer's decision.** `maintainer_decision_sha256` is the SHA-256
of the exact bytes of the maintainer's recorded decision document. The
custodian holds that document outside the ledger. Like an O0 `reason`, it
must hold no case material, and the operator who writes the disposition
attests to this.

**Diagnostics and review stay fixed.** The loader requires `diagnostics`
to equal the present diagnostics, and `review` to name the highest-index
review present. No diagnostic or review can follow this record (section
5.4), so both rules hold for the life of the ledger, and a review written
after O6 is refused at load as well as at write.

#### 7.4.3 Attempt 2 review (O8)

The O8 review is `w5r-attempt-2-review.json`, with schema
`cloe-w5-heldout-attempt-2-review-v1`. It is new. Section 7.4 requires
every later disposition to name the review it rests on, and O8 had no
record.

The reviewer is independent. They read the decision, the attempt 2
terminal, the evidence manifest and copies (section 3.3), and, in D2, the
launcher's export record. They also read any O0 error found after the
decision (section 6).

| Field | Rule |
|---|---|
| `decision` | reference to the decision |
| `attempt_2_terminal` | reference to `w5r-attempt-2-terminal.json` |
| `observed_status` | one of the five section 3.2 statuses |
| `deployment` | `D1` or `D2` |
| `evidence_manifest_sha256` | hex: the attempt 2 terminal's manifest digest. When the terminal records none, O8 cannot be written (below) |
| `launcher_export_record_sha256` | hex exactly when `deployment` is `D2`; otherwise `null` |
| `evidence_checks_passed` | boolean: the section 3.3 digest re-checks and, in D2, the export comparison |
| `reviewed_outcome` | `ranking_complete`, `inconclusive_floor`, `incomplete_technical` or `inadmissible` |
| `exposure` | one of the four section 2 states |
| `o0_error_after_decision` | boolean |

**No manifest (ruling H4).** A manifest exists whenever the copy ran,
even with no journal (section 3.3). It does not exist when the attempt
failed after the spend but before rank approval, or when the copies were
empty or unreadable (section 3.3, "What R6b adds"). The attempt 2 terminal
then records a null `evidence_manifest_sha256`, and the O8 shape is
unchanged, so the O8 writer refuses with
`w5_recovery_attempt_2_review_manifest_absent`. That attempt goes to a
maintainer decision, which the prompter makes under delegation.

**Confirmed by the prompter (R6b ruling F3, reading H.4.6; written by
R8).** No O8, no O9 and no other ledger record is written for an attempt
with no evidence manifest. The ledger stays as it is, with the attempt 2
terminal as its last member. The prompter's decision on such an attempt is
recorded outside the ledger: in the prompter's rulings file and in the
retained evidence folder for that attempt. No later O-step may treat that
attempt as reviewed. This supersedes the phrase "routed to an O9 prompter
decision" in the R6 rulings (Appendix H.2, H4). If a future design needs a
ledger record for such a decision, it needs its own name and shape
(section 7.4.1, last bullet) and a new ruling.

**Outcome rules.**

- Observed `inadmissible` gives reviewed `inadmissible`.
- Observed `technical_failure` or `cleanup_unverified` gives reviewed
  `incomplete_technical` or `inadmissible`.
- Observed `inconclusive_floor` or `ranking_complete` either keeps its own
  value or is lowered to `incomplete_technical` or `inadmissible`.
- Neither is kept when the attempt 2 terminal's evidence records no
  journal. Such evidence supports only `incomplete_technical` or
  `inadmissible` (section 3.3; Appendix F, F1).
- A kept `inconclusive_floor` requires all of these:
  - `evidence_checks_passed`;
  - `exposure` `none`;
  - the decision's branch is (b);
  - the attempt 2 terminal's `floor_conditions` equal the decision's
    `floor_conditions`.
- A kept `ranking_complete` requires `evidence_checks_passed` and the
  decision's branch (a).
- Neither branch expects the other outcome. Under (a) the review found no
  condition, and under (b) the gate refuses ranking on the bound
  measurement. A floor under (a), or a complete ranking under (b), is
  therefore lowered and goes to the maintainer (section 7.4.4).

**Exposure rules.** Exposure depends on the observed status, because it
records what happened, whatever the reviewed label:

- observed `ranking_complete`: `ranks_produced_unopened`, `ranks_opened`
  or `scores_exposed` (section 3.3), even if the outcome is lowered;
- observed `inconclusive_floor`: at least `none`. The host records a
  floor observation only after the section 3.3 checks: 72 `unstarted`
  rows, `observed_slots` 0, and empty grade authority and assessment
  roots. So `none` is expected. If the reviewer nevertheless finds a
  higher state, it is recorded, and the floor is not kept (above);
- any other observed status: at least the section 3.3 state, which is
  the exposure the host observation records. That is
  `ranks_produced_unopened` if the terminal reports ranked slots, if no
  journal was persisted and the copied chain holds more than two events,
  or if the host lowered a floor after its census, shape or row-state
  checks failed (Appendix F, reading R7); otherwise it is `none`. A higher
  state is recorded if the reviewer finds one. An attempt with no witness
  (Appendix F, reading R8) takes the exposure that section 3.3 ("What R6b
  adds") derives for it, and the O8 writer enforces the attempt 2
  terminal's exposure as the lower bound for every status (section 7.4.5).

#### 7.4.4 O9 disposition

The O9 disposition is `w5r-attempt-2-disposition-1.json`, with schema
`cloe-w5-heldout-attempt-2-disposition-v1`.

| Field | Rule |
|---|---|
| `reservation_slot` | `successor-1-<S1>.json` |
| `previous` | reference to disposition-1 |
| `review` | reference to the O8 review |
| `decision` | reference to the decision |
| `head` | equal to the decision's `head` |
| `reviewed_outcome` | equal to the O8 review's |
| `exposure` | equal to the O8 review's |
| `label` | `"primary"`, `"attempt 2"` or `null` |
| `w5_outcome` | `"attempt_2_graded_outcome"`, `"inconclusive_floor"` or `null` |
| `maintainer_decides` | boolean |

**Label rules,** applied in this order (section 7.5):

1. If the O8 review's `o0_error_after_decision` is true, `label` and
   `w5_outcome` are `null`, and `maintainer_decides` is true. The
   maintainer decides attempt 2's label (section 6).
2. Otherwise, reviewed `ranking_complete` gives `label` `"primary"`,
   `w5_outcome` `"attempt_2_graded_outcome"`, and `maintainer_decides`
   false. The protocol's primary is the first complete admissible
   attempt (protocol line 129). Its graded outcome is W5's outcome, and it
   is recorded by the grade path, not in this record.
3. Otherwise, reviewed `inconclusive_floor` gives `label` `"attempt 2"`,
   `w5_outcome` `"inconclusive_floor"`, and `maintainer_decides` false.
4. Otherwise, `label` is `"attempt 2"`, `w5_outcome` is `null`, and
   `maintainer_decides` is true.

#### 7.4.5 Validator obligations

- **R4c.** It owns the member names, schemas and shapes of sections 7.4.2
  to 7.4.4, and `successor_slot()`. It also owns:
  - the closed census and every chain rule of section 7.4.1;
  - every rule above that the ledger alone can check. That covers the
    (e) rule of 7.4.2; the outcome-to-branch rules of 7.4.3, apart from
    the floor names; and the exposure membership and label rules;
  - the review's `head` field and the cause rules of section 7.1;
  - the rule that the decision's `head` equals the latest review's.
- **R5b.** It writes O6 through R4c's writer. It makes diagnostic records
  parseable, each carrying its H (section 5.4). The writer then checks
  three things:
  - every cited diagnostic's H equals the review's non-null `head`;
  - a non-null `head` equals the H of the highest-index diagnostic present
    when the review is written. A review cannot rest on a pair from a
    superseded H after a restart;
  - a review whose comparison `head` flag is false cites two diagnostics
    whose H differ.

  R5b's diagnostic writer also refuses, at write time, any diagnostic once
  the decision, O6 or O9 exists (section 7.4.1). The loader cannot tell
  whether a present diagnostic was written before or after the decision,
  so this rule is enforced only at write (R4c note F1; Appendix F, F4).
- **R6.** It writes `w5r-attempt-2-terminal.json` for every status and
  makes it parseable. The O8 writer then checks these against that
  terminal:
  - `observed_status` equals its status;
  - `evidence_manifest_sha256` equals its manifest digest;
  - for any other observed status, the exposure lower bound of section
    7.4.3, which is the exposure recorded in the host observation;
  - for a kept `inconclusive_floor`, its `floor_conditions`;
  - for a kept `inconclusive_floor` or `ranking_complete`, a non-null
    journal digest in the terminal record. R4c's ledger cannot see the
    evidence manifest, so R6 enforces this rule.

  R6 also writes the terminal record when no witness was produced: the
  supervisor raised after copying, or the copy holds no terminal
  (Appendix F, reading R8). O8 and O9 are written through R4c's writer.

  R6b fixes the rest (Appendix H):
  - the terminal's schema is `cloe-w5-heldout-attempt-2-terminal-v1`
    (section 3.4), parsed by the loader and the writer;
  - the writer accepts it only once a decision exists, before any O8 or O6,
    and by exclusive create;
  - O8 refuses with `w5_recovery_attempt_2_review_manifest_absent` when the
    terminal records no manifest (ruling H4), checked first;
  - O8's exposure must be at least the terminal's for every status, not
    only for the non-kept ones;
  - the branch rule is checked before the terminal rules, so a kept outcome
    against the decision's branch is refused by its own code.

  Every terminal check lives in `tools/w5_recovery_attempt_2_terminal.py`
  (`validate_attempt_2_terminal`, `review_terminal_rules`); the ledger only
  dispatches to it (plan-review finding F8).

### 7.5 Labels

- Attempt 1 is recorded as attempt 1, with outcome `incomplete_technical`
  and exposure `none`.
- If attempt 2 reaches a reviewed `ranking_complete` that is admissible,
  it is the protocol's primary (line 129). Its graded outcome is W5's
  outcome.
- If attempt 2's reviewed outcome is `inconclusive_floor`, it is recorded
  as attempt 2 with that outcome. That outcome is W5's reviewed outcome.
- Any other attempt 2 outcome is recorded as such, and the maintainer
  decides.
- If an O0 error is found after the decision and attempt 2 has run, no
  label is assigned, and the maintainer decides (section 6).
- The O9 disposition records the label by the rules of section 7.4.4.

### 7.6 Successor

Attempt 2 launches through `tools/run_w5_heldout_successor.py`.

- The primary caller keeps refusing successor keys.
- The successor caller pins extra members, outside the inherited members
  that `refuse_non_operational` scans:
  - the recovery decision's digest (`--recovery-decision-sha256`);
  - the recovery ledger root and its identity (`--recovery-ledger`,
    `--recovery-ledger-identity DEV:INO`);
  - the reviewed diagnostic envelope (`--diagnostic-envelope`) and attempt
    1's whole-commitment digest (`--attempt-1-commitment-sha256`), for the
    commitment check below (ruling F5).
- The successor slot is `successor-1-<S1>.json`, written by exclusive
  create in the same reservation ledger as `primary-<P>.json`, with schema
  `cloe-w5-successor-reservation-v1`: the primary reservation's fields
  (`protocol`, `cohort_sha256`, `decision_sha256`, `runtime_sha256`) plus
  `index` 1 and `recovery_decision_sha256`.

**Precheck:**

- the cohort is neither generated qualification cohort: the native one
  (`w5_heldout_non_operational_cohort`) or the floor one
  (`w5_heldout_floor_qualification_cohort`, R7 ruling F5; Appendix H.6);
- the reservation ledger holds `primary-<P>.json` and no `successor-` slot;
- the recovery ledger holds disposition-1, the latest O0 record of each
  kind (each re-validated by H's validators) and a decision;
- the decision names the latest review;
- that review reaches branch (a) or (b);
- no disposition later than disposition-1 exists, and no attempt 2
  record;
- the decision's H equals both the source identity of the reviewed H
  runtime envelope and the commit and tree of the running checkout;
- the decision carries a 64-hex `expected_measurement_sha256`;
- **attempt 1's commitment (ruling F5).** The reference value is the
  `input_commitment` pin of the reviewed diagnostic envelope, which must
  equal the commitment digest recorded in the primary result review
  dossier. The precheck requires all of these:
  - the envelope bytes are canonical, bound to this cohort, and hash to
    the `envelope_sha256` of every diagnostic the decision cites;
  - `--attempt-1-commitment-sha256`, copied by the operator from the
    dossier, equals that pin;
  - H's runtime envelope `input_commitment` pin equals it.

  These are whole-commitment digests (`digest_json` over the full
  `InputCommitment`), so they cover the evaluation, cases and grading
  digests together. After the spend, the provisioner binds the published
  commitment to H's pin, as for the primary. A diagnostic record's
  evaluation-only `commitment_sha256` is not used.

The precheck runs before any Docker work, and every refusal is
`w5_heldout_successor_*` (or the cohort refusal's, the loader's or the
binder's own code). The primary caller refuses both generated cohorts too,
when it loads its inputs and again in `verify_operational_authority`.

**After the decision, H is final.** A code change forced at O1 to O5, or at
O6 before the decision is written, restarts the sequence at O1 (section
9). Once the decision is written, nothing restarts: the precheck refuses
any other H, and a code change needed after that point goes to the
maintainer.

**Binding.**

- Attempt 2 binds the identical commitment: evaluation, cases and grading
  digests. Its runtime envelope, review receipt, review result and
  activation decision are reissued for H.
- Its approved `MatchedLaunchPlan` sets
  `expected_measurement_sha256` to the decision's value. The issuer
  (`issue_rank_controls`), the role staging (`stage_heldout_rank`,
  `stage_rank`), the provisioner and the maintainer's `compute_rank_plan`,
  `compute_rank_approval` and grade-plan computations each take it as one
  optional keyword argument, `None` for the primary (ruling H5). The
  maintainer CLIs take `--expected-measurement-sha256`.
- That optional plan field selects plan schema
  `cloe-w5-matched-launch-v5`, which requires a split runtime and mode
  `held_out`. The field is part of the plan identity, so the operator
  approves the exact expected digest.

**Why the drift gate is within the protocol.** It changes no case,
treatment, threshold or grading rule. It refuses to start ranking unless
attempt 2's measured inputs are exactly the inputs the review classified.
That enforces "corrects only the diagnosed technical defect" (protocol
lines 133-134). A refusal is `technical_failure`, issued before any slot,
under precedence item 2 (a required preflight failure). It is never a
floor.

Attempt 2's terminal is handled by section 3. Whatever its status, it is
recorded as `w5r-attempt-2-terminal.json` (section 3.4). O8 reviews it
(section 7.4.3), and O9 appends the disposition (section 7.4.4).

## 8. Release consequences

### 8.1 Carry-forward check

The check is `tools/w5_recovery_carry_forward_check.py <H>`, added in R8.
The custodian runs it from a clean checkout of H. It extracts `43d6659c`
and H with `git archive` into two scratch trees. It passes only if every
item below holds. Its JSON output includes its own SHA-256.

**Independent reproduction at O2.** The checker is new code in H that
certifies H, so the O2 reviewer does not rely on it for the items that
decide the carry-forward.

- **Checker digest.** The reviewer computes the SHA-256 of
  `git show H:tools/w5_recovery_carry_forward_check.py` and requires it to
  equal the digest in the JSON output. The digest goes into the O2 review
  record.
- **Items reproduced without the checker:** 1, 2, 3, 4(c), 6 and 7. The
  reviewer uses plain `git`, `jq`, `ast.dump`, and the `43d6659c` copies of
  `matched_closure`, `source_digests` and `read_publication_program`. That
  includes the ADR 0245 allowance of 4(c): its path table, statuses and
  pinned contents with `git`, and its inventory exception with `jq`. Of
  4(e), the reviewer reproduces four checks:
  - the W2 `matched_closure` membership, with the `43d6659c` copy;
  - the role-source map and host import census membership, with `jq`;
  - the item 7 member-map membership, with the `43d6659c` copy of
    `read_publication_program`;
  - the restricted 4(b) set, with `git ls-tree` and that function's file
    filters.
- **Items that rest on the checker:** 4(a), 4(b), 4(d), the 4(a) and
  item 5 membership parts of 4(e), and 5. The reason is
  that 4(a) and 5 call `static_closure` from
  `tools/w5_static_import_closure.py`, which 4(c) keeps byte-identical, and
  4(b) calls each tree's own frozen function. For those items the checker
  adds only the map comparison, and R8's synthetic-failure tests exercise
  that comparison. The 4(d) hit list is emitted in full, and the reviewer
  reads it.

1. **Ancestry:** `git merge-base --is-ancestor 43d6659c H` succeeds.
2. **Product unchanged:** `git diff --name-only 43d6659c H -- src/main src/test/support src/test/fixtures pyproject.toml requirements.txt requirements-dev.txt uv.lock poetry.lock Pipfile.lock tools/ci/pre_review_python.in tools/ci/pre_review_python.lock`
   prints nothing. This also keeps the CI176 wheel and the PRIOR-REFRESH1
   inputs valid.
3. **W2:** `source_digests(matched_closure(tree))` is identical for both
   trees.
   - `matched_closure` is `tools/retrieval_evaluation_w2_closure.py:107`.
   - `source_digests` is the one at
     `tools/retrieval_evaluation_source_closure.py:90`. The checker imports
     it explicitly from that module, because a different function of the
     same name exists at `tools/ci/qualification_rust_shape.py:29`.
   - This catches any new `tools/retrieval_evaluation*.py` file.
4. **W4:** all three of the following hold.
   - **(a)** `static_closure(tree, ("tools", "src/main/python", "src/test/support/python"), W4_ENTRIES)`
     (`tools/w5_static_import_closure.py:76`) gives identical
     path-to-digest maps for both trees. `W4_ENTRIES` is every
     `tools/retrieval_evaluation*.py` module at `43d6659c` (149 modules).
     W4's held-out entry points are not in this checkout: no
     `retrieval_evaluation_context*` module has a `__main__`. The custodian
     therefore attests, from W4's private run record, that every module
     W4's sealed run executed from `tools/` is in that set. The attestation
     digest is recorded in the output.
   - **(b)** `context_candidate_source_files()`
     (`tools/retrieval_evaluation_context_custody.py:35`), run from each
     tree's own copy and restricted to paths that do not match
     `tools/**/*.py`, is identical for both trees. Its only in-tree caller
     is the public calibration (`tools/retrieval_evaluation_context.py:218`).
     No in-tree W4 held-out readback recomputes it. The custodian attests,
     with the same run-record attestation, whether W4's sealed readback
     recomputes it. If it does, the whole-`tools` difference below is
     reviewed at O2 as a W4 change, not merely accepted.
   - **(c)** Every path in `git diff --name-only 43d6659c H` is on this
     allow-list:
     - `tools/retrieval_w5_matched_{attempt,launch,floor}.py`;
     - `tools/w5_*.py` and `tools/run_w5_*.py`, except
       `w5_static_import_closure.py`,
       `w5_study_publication_reader_core.py` and the 11
       `PUBLICATION_PROGRAM` files (item 7);
     - `tools/w5_role_sources/source-map-v1.json` and
       `tools/w5_role_templates/**`;
     - `tools/w5_native_qualification_host_closure.json`;
     - `tools/ci/python_retention_inventory.json`, under a constraint
       (Appendix D, B2). Two validators force it to change.
       `tools/ci/python_retention_inventory.py:151-164` requires every
       tracked Python file to have a `files` entry.
       `validate_cohorts` (`tools/ci/python_retention_cohorts.py`) builds
       the set of eligible current files (`:99-106`) and refuses any that
       no cohort record lists (`:199-203`). It also requires cohort ids to
       be unique and sorted (`:194-197`), so a new record may sit between
       existing ones. Between the two trees, only `files` and `cohorts`
       may change, and only by addition:
       - every `43d6659c` `files` entry is present and unchanged;
       - every added `files` entry has a path that is new in H and on this
         allow-list;
       - every `43d6659c` cohort record is present, identical as canonical
         JSON, and in the same relative order;
       - every added cohort record has an id that no `43d6659c` record
         has, and every member is the path of an added `files` entry;
       - every other top-level field (`cohort_schema`, `decompositions`,
         `dynamic_boundaries`, `dynamic_schema`,
         `historical_revise10_counts`, `metadata`, `schema` and `version`)
         is identical.

       W2-SUPP-6 (`a2fe9199`) changed this file in the same way. It added
       two `files` entries and two cohort records, and every other
       top-level field stayed identical. If a phase needs any other change
       to this file, such as a new member in an existing cohort record, it
       stops and returns for a design decision.

       **The one recorded exception (ADR 0245; added by R0C).** Phase INV2
       added `tools/ci/python_retention_rationale_allowance.py` as a member
       of the existing cohort record `tools-ci.python_retention`
       (`python_retention_inventory.json:18657`, member at `:18676`). That
       record is exempt from "identical as canonical JSON" in exactly this
       way:
       - its H `members` equal its `43d6659c` `members` plus exactly that
         one path, in sorted position;
       - every other field (`admission`, `governing_profile`, `id`,
         `rationale` and `root`) is identical, and the record keeps its
         relative order.

       No other existing record may change. The `files` entries and cohort
       records that INV2 and INV3 added obey the addition rules above,
       with the ADR 0245 table below as their allow-list. They are also
       frozen: at H, each of them is identical, as canonical JSON, to its
       content at `54694268` (INV4). Those are the 15 `files` entries for
       the added table paths, and four cohort records: the three per-file
       `src-test-unit-python-tools-ci.python_retention_*_allowance.unit.test`
       records and `zzzzzzzzzzzz.cloe_rc010_w5rec_inv3.test_owners`. A
       later phase may not add a member to them or change them; its new
       files go in new records. The `tools-ci.python_retention` record is
       likewise identical to its INV4 content. INV4 changed no inventory
       entry;
     - test modules directly under `src/test/unit/python/tools/` or
       `src/test/int/python/tools/` whose file name contains `w5`,
       excluding any file whose name starts with
       `retrieval_evaluation_context`, `test_retrieval_evaluation_context`
       or `context_evaluation`. Item 2 still keeps `src/test/support` and
       `src/test/fixtures` byte-identical (section 8.2);
     - `docs/**`, except `docs/specs/cloe-w5-matched-heldout-v1.md`,
       which must be byte-identical. Its digest is the launch `protocol`
       pin (`w5_heldout_pre_guest_bindings.py:42`). The custodian checks
       that digest against the envelope's `protocol` pin;
     - **the ADR 0245 allowance** (added by R0C), set out after this list.

     **The ADR 0245 allowance.** Phases INV2 to INV4 (commits `00bab638`,
     `aeeafa42` and `54694268`) changed the 29 paths in the table below,
     under [ADR 0245](../adr/2026/12/0245-retention-inventory-rationale-allowance.md).
     They are allowed exactly and only as recorded there. Each path:
     - has exactly the stated status in `git diff --name-status 43d6659c H`:
       `A` (added) or `M` (modified). None is deleted or renamed;
     - has, at H, exactly its blob at
       `5469426878d37d787c66446d112478eb86ddcd6f` (INV4, the last INV
       commit), which must be an ancestor of H. No later commit may change
       an ADR 0245 path. A phase that needs to stops and returns for a
       design decision.

     The table was enumerated from `git show --name-status` of the three
     commits and checked against `git diff --name-status 43d6659c
     dce0577a`. Every path outside the other allow-list entries in that
     diff is in the table, and every table path is in that diff. Paths
     under `src/test/unit/python/` are shortened to `unit/`, and
     `src/test/int/python/` to `int/`.

     | Class | Status | Paths | Phase |
     |---|---|---|---|
     | CI tooling | M | `tools/ci/python_retention_cohorts.py`, `tools/ci/python_retention_history.py` | INV2, INV3 |
     | CI tooling | M | `tools/ci/python_retention_inventory.py` | INV3 |
     | CI tooling | A | `tools/ci/python_retention_rationale_allowance.py` | INV2, changed in INV3 |
     | CI tests | A | `unit/tools/ci/python_retention_{rationale,move,ratchet}_allowance.unit.test.py` (3 files) | INV2 (rationale), INV3 |
     | W2 split originals | M | `unit/tools/retrieval_evaluation_w2_{cohort_rows,council_intake,replacement_lint,replacement_probe,replacement_probe_static,replacement_receipt,route_reach,supplement_compose}.unit.test.py` (8 files) | INV3; `route_reach` also INV4 |
     | W2 split files | A | `unit/tools/retrieval_evaluation_w2_{cohort_rows_mapping,council_intake_cli,replacement_lint_gold,replacement_probe_classes,replacement_probe_cli_receipts,replacement_probe_cli_rounds,replacement_probe_cli_teardown,replacement_probe_static_allocation,replacement_receipt_finals,route_reach_sql,supplement_compose_inputs}.unit.test.py` (11 files) | INV3 |
     | W2 spy rewrite | M | `unit/tools/retrieval_evaluation_w2_reachability.unit.test.py`; `int/repomap_kg/retrieval/w2_reach_diagnosis.int.test.py`; `int/repomap_kg/retrieval/w2_reachability.int.test.py` | INV4 |

     The three INV commits also changed
     `tools/ci/python_retention_inventory.json`, under the exception
     above, and ADR 0245 itself, under `docs/**`. Nothing else.

     The allowance holds only under these constraints:
     - test files are allowed only as the W2 splits and spy rewrites
       recorded in ADR 0245's Consequences, and as the three ADR 0245 test
       owners;
     - `tools/` paths are allowed only under `tools/ci/`, and only because
       4(e) proves them in no sealed-study closure;
     - no `tools/retrieval_evaluation*.py` file, no
       `src/test/support/**` or `src/test/fixtures/**` path, and no item 2
       path is in the table, and none may be;
     - in particular, `tools/retrieval_evaluation_w2_cohort.py`, which ADR
       0245 decision 8 excuses rather than edits, stays byte-identical
       (item 3).

     **Artifacts that name a changed path.** The check searches the
     tracked files outside `*.py` and `docs/**` on H for any that name a
     changed path. Only files that are new in H, or whose bytes differ from
     `43d6659c`, are candidates. If such a file is outside the allow-list
     and names a changed path, 4(c) fails. Files unchanged since
     `43d6659c` are not failures, and the check does not compare the
     search result with a fixed set. That baseline is larger than the
     inventory and the source map, which an earlier revision of this spec
     named as the only ones. A `git grep` on `43d6659c` (R0C closeout)
     found W5 tool modules named in five more files:
     `tools/ci/semgrep.yml`, `tools/ci/cloe-w5-body1-source-freeze-v1.json`,
     `tools/ci/cloe-test-support-namespace-lineage.json`,
     `tools/w5_native_qualification_host_closure.json` and
     `src/test/fixtures/w5_role_sources/owner-ci175-fixes3-executed-rows.json`.
     It found ADR 0245 paths named in ten `tools/ci` exit, remediation and
     selector records (such as `tools/ci/cloe-retrieval1-exit.md` and
     `tools/ci/nav40-ci57-repair-selectors.json`) and in the inventory.
     All ten are byte-identical at `dce0577a`. The rank overlays under
     `tools/w5_role_sources/rank/` are not on the allow-list.
   - **(d) Dynamic reach.** The checker scans every member of the W2
     closure and the 4(a) closure on H for three things: `importlib`,
     `__import__`, `runpy`, `exec(` and `eval(`; string literals naming any
     changed module; and `sys.path` mutation. Each hit fails 4(d) unless it
     is identical at `43d6659c` and names no changed module. At `43d6659c`,
     `git grep` finds no `importlib`, `__import__` or `runpy` in
     `tools/retrieval_evaluation*.py`. The changed modules include every
     ADR 0245 path. A literal names one if it contains its path, its file
     name without `.py`, or, for a `tools/ci` module, `ci.<that name>`.
   - **(e) ADR 0245 closure exclusion** (added by R0C). On each tree, no
     ADR 0245 path that exists in that tree is in any of these:
     - the W2 `matched_closure` (item 3);
     - the 4(a) closure;
     - the 4(b) set restricted to paths that do not match `tools/**/*.py`;
     - the item 5 host view or rank-effective view;
     - any `roles.rank`, `roles.grade`, `owner` or `roles.model` key, or
       any `tracked_origin`, of that tree's role-source map;
     - the host import census `tools/w5_native_qualification_host_closure.json`
       (`members`);
     - either item 7 member map, from the `43d6659c` copy of
       `read_publication_program` and from H's own copy.

     The check runs on `43d6659c` as well as H, because a modified path
     that was in a closure at `43d6659c` would already break that
     closure's identity.

     **The one accepted reading.** Read literally, W4's candidate set
     `context_candidate_source_files()` holds every `tools/**/*.py`
     (`tools/retrieval_evaluation_context_custody.py:65-67`). That includes
     the four `tools/ci` paths of the table, as it does every other R-phase
     `tools/` change. This spec already compares that set only outside
     `tools/**/*.py` (4(b)), and ADR 0244 accepts the difference across
     `tools` (the paragraph after item 7). ADR 0245 decision 9 adopts the
     same reading. The `tools/ci` paths are therefore part of that accepted
     difference, and of nothing more. The 4(b) attestation still governs:
     if W4's sealed readback recomputes that function, the whole
     difference, these paths included, is reviewed at O2 as a W4 change.

     The test paths of the table are outside every set above:
     - no static-closure root is under `src/test/unit` or `src/test/int`;
     - 4(b) takes only `retrieval_evaluation_context*` and
       `context_evaluation*` files from `src/test/unit/python/tools` and
       `src/test/int/python/repomap_kg/retrieval` (`:53-63`).

     **Recorded on `dce0577a`, by a read-only run.** That run used
     `static_closure` and `matched_closure` on the working tree, with the
     149 `43d6659c` W4 entries and T. It found no table path, and no
     `tools/ci` path at all, in these:
     - W2 `matched_closure` (770 members);
     - the 4(a) closure (756);
     - the item 5 host view (619);
     - the publication program closure (774).

     It found no table path, and no `python_retention` string, in the
     role-source map or the host import census. A literal scan of the W2
     and 4(a) closures found none of the 4(d) names above. The two support
     modules that import `ci.python_retention_*`,
     `src/test/support/python/common_lore_index_test_support/retention_evidence_fixture.py`
     and `retention_pipeline_fixture.py`, are byte-identical under item 2,
     and neither is in those closures. R8 repeats every check on the final
     H. These figures are evidence, not pins.

     **Recorded by R8 on `1c18df9a`** (the R8 branch point; the checker's
     run on the R8 commit itself is reported in Appendix I.5). Every item
     passed. W2 `matched_closure`: 770 members. The 4(a) closure: 149
     entries, 756 members. The restricted 4(b) set: 1376 members; the
     whole-`tools` difference that ADR 0244 accepts is 74 paths. 4(d)
     scanned 774 members for 364 changed-module names; every hit is in a
     member byte-identical at `43d6659c` and is a dynamic-call token, not a
     literal naming a changed module. 4(e): of the 29 table paths, 14 exist
     at `43d6659c` and 29 at H, and none is in any listed set on either
     tree. These figures are evidence, not pins.
5. **W5 treatment closure.** T is the seven modules
   `retrieval_w5_matched_{baselines,postgres,exact,publications,worker_queries,vector_read,observer}`.
   Every comparison below runs on each tree. Every map must be identical
   for both trees except for two paths:
   - `tools/retrieval_w5_matched_attempt.py`, which T reaches statically,
     and whose diff item 6 bounds;
   - the new `tools/retrieval_w5_matched_floor.py`, which T reaches through
     `attempt.py`.

   At `43d6659c`, the host-view closure has 90 `tools/` files, including
   `attempt.py`, `retrieval_w5_matched_journal.py` and
   `retrieval_w5_matched_design.py`. A read-only `static_closure` run done
   for this revision established that.
   - **(a) Host view.** `static_closure(tree, ("tools", "src/main/python"), T)`.
     The diagnostic and host-side publication run this code.
   - **(b) Rank-effective view.** The rank guest does not run the tracked
     `tools/retrieval_w5_matched_postgres.py`. Its role-source map maps
     that path to the overlay
     `tools/w5_role_sources/rank/retrieval_w5_matched_postgres.py`
     (`source-map-v1.json:12627`). That overlay imports
     `w5_matched_vector_batch` and `w5_rank_existing_study_role_read`.
     - For each tree, build a view from that tree's own
       `tools/w5_role_sources/source-map-v1.json`. For every `roles.rank`
       key under `tools/`, place the bytes of its `tracked_origin` at the
       key; otherwise use the tree.
     - Then take `static_closure(view, ("tools", "src/main/python"), T)`,
       mapped to each member's `tracked_origin` and its digest.
     - At `43d6659c`, this closure has 92 `tools/` files, two more than
       (a): `w5_matched_vector_batch.py` and
       `w5_rank_existing_study_role_read.py`. The postgres member resolves
       to the overlay.
     - In both trees, every closure member must be a `roles.rank` key, and
       the map's `sha256` must equal the bytes placed.
   - **(c) Rank overlays.** Every file under `tools/w5_role_sources/rank/`
     is byte-identical in both trees.
   - **(d) Worker sources.** Every `roles.model` entry has an identical key
     set, `sha256` and `tracked_origin` bytes in both trees.
6. **Rank and grade role-source closures.** For `roles.rank` and
   `roles.grade` separately, the key sets, each entry's `sha256`, and each
   entry's `tracked_origin` bytes are identical for both trees, except for
   the paths in this table. Each listed path's diff must stay within its
   stated AST bound.

   **How the bound is checked: statement by statement.**
   - The module body and every class body are compared statement by
     statement. Every statement that the row does not name is
     `ast.dump`-identical and in the same order.
   - Some functions are allowed to change: `classify_preflight`,
     `MatchedAttempt.__init__`, `MatchedLaunchPlan.identity`,
     `run_matched_ranking` and `bind_worker_ranking_runtime`.
   - Inside each of those, the body is compared statement by statement, and
     the comparison recurses into compound statements (`if`, `for`,
     `while`, `with` and `try`).
   - Every statement must be `ast.dump`-identical, except the exact
     statements in that function's pinned allowance. An allowance lists
     the statements replaced (by their index path at `43d6659c`) and the
     statements inserted (by their index path in H).
   - Nested function definitions, such as `rank()` and `current()` inside
     `run_matched_ranking`, are compared whole, and no allowance may name
     them or any statement inside them.
   - The allowances are constants in the checker, printed in its JSON
     output and reviewed at O2. R8 sets them, and nothing derives them from
     the diff.

   | Path | Roles | Allowed change |
   |---|---|---|
   | `tools/retrieval_w5_matched_attempt.py` | rank, grade | One added import from `retrieval_w5_matched_floor`. The body of `classify_preflight` becomes a delegation that passes the `FitObservation` class to the floor module, with an `ast.dump`-identical signature and return annotation. In `MatchedAttempt.__init__`, only the shortfall-check statement changes, and it becomes "not `READY`". No definition is added, removed or reordered, and `MatchedAttempt` gains no method, property, attribute declaration or decorator. |
   | `tools/retrieval_w5_matched_floor.py` | rank, grade | Added. The bound covers every `Import` and `ImportFrom` node in the module, wherever it appears, because `static_closure` follows every import node that `ast.walk` finds (`tools/w5_static_import_closure.py:22-32`), including imports inside functions and under `typing.TYPE_CHECKING`. **`tools/` imports** must already be in all five of these sets at `43d6659c`: the `roles.rank`, `roles.grade` and `owner` key sets, and the item 5 host-view and rank-effective closures of T. That is the intersection that items 5 and 6 together allow. **`src/main/python` imports** must already be in both item 5 closures of T at `43d6659c`; the role key sets are not consulted for them, because the role-source map has no `src/main/python` keys. `resolve_lexical_query_scope` (`src/main/python/common_lore_index/retrieval/lexical_envelopes.py:108`) qualifies, because both the tracked postgres module and its rank overlay import it (`:14` in each). **Standard-library imports** are not bounded. **`TYPE_CHECKING` imports get no exemption.** They count as imports under the rules above, so the module imports neither the readiness nor the postgres types, even for annotations; those parameters are unannotated or typed `object`. It imports no module that imports `retrieval_w5_matched_attempt` directly or transitively, so not `baselines`, `postgres` or `launch`, at any level. `retrieval_w5_matched_baselines.py:21` imports `attempt` at module level, so such an import would form a cycle through `attempt.py`'s new import. For the same reason it does not import `retrieval_w5_matched_attempt` itself. It takes the readiness and postgres objects, and the `FitObservation` class, as parameters (Appendix D, N3). |
   | `tools/retrieval_w5_matched_launch.py` | rank, grade | One added import from `retrieval_w5_matched_floor` (`launch_preflight`, recorded by R2; section 3.1). In `MatchedLaunchPlan`, one optional field `expected_measurement_sha256`, plus the matching inserted branch in `identity()`. In `run_matched_ranking`, exactly the section 3.1 launch allowance: one initializer inserted immediately before the outer `try` at `:224`; the inserted detailed-evaluation and gate statements inside the inner `try` at `:262`, before the loop; the `while` at `:263-264` replaced by one `if <gate name>:` with no `else` whose body is that `while`, `ast.dump`-identical; and the replaced status mapping (`:271-280`), cleanup override (`:287-288`) and publish (`:298-300`). Inserted statements obey the section 3.1 allow-list: assignments to the closed name set only, calls only to names imported from `retrieval_w5_matched_floor`, no attribute or subscript assignment, and reads only of the listed names. No `run_next` call exists outside the guarded `while`. The nested `rank()` and `current()` definitions, the initializer at `:221`, every statement of the runtime-opening block up to the `MatchedAttempt` construction, `:265-270`, `:289-297`, and every other top-level definition stay `ast.dump`-identical. |
   | `tools/w5_native_rank_worker.py` | rank | In `bind_worker_ranking_runtime`, only the `require_match` statement at `:109`, and only its comparison against `Preflight.BELOW_FLOOR`. Every other statement of that function and of the module stays `ast.dump`-identical. |
   | `tools/w5_role_sources/source-map-v1.json` | (the map) | `base_head`, `manifest_sha256`, and the entries for the paths above. |

   Everything else is byte-identical. That includes the grading modules,
   `retrieval_w5_matched_grading_handoff.py`, `retrieval_w5_matched_journal.py`,
   `retrieval_w5_matched_design.py`, `w5_guest_mount_policy.py`,
   `w5_rank_custody_envelope.py`, `w5_role_command_envelope.py` and the
   rendered role entries.

   **Pins that change on H, stated explicitly.**
   - The rank, grade and owner role-source manifest pins all change,
     because `attempt.py` and `launch.py` are keys of all three roles.
     `floor.py` becomes a key of all three.
   - The `owner` role also changes in the modules R2 to R4a touch:
     - R2's `w5_heldout_qualification_owner.py` and
       `w5_generated_rank_interrupt_probe.py`;
     - R3a's `w5_heldout_native_owner.py`, `w5_docker_native_study.py`,
       `w5_native_qualification_owner.py` and
       `w5_native_qualification_inner.py`. These carry the evidence root to
       the supervisor;
     - R3a's `w5_native_sequential_supervisor.py` and the new
       `w5_rank_evidence_custody.py`, which copy the evidence;
     - R3b's `w5_native_rank_exit_witness.py` and
       `w5_separated_owner_handoff.py`, which witness a non-complete
       terminal and return it with no grade step;
     - R6b's `w5_native_control_issuer.py` and
       `w5_heldout_role_staging.py`, which take the successor's expected
       measurement digest as one optional keyword argument (ruling H5).
       R6b also re-pins `w5_rank_evidence_custody.py`, which now copies the
       terminal as `terminal.json` (ruling H1);
     - R7's twelve owner-only keys (generated qualification support; R7
       ruling F7, applied by R8): `w5_generated_rehearsal_fixture.py`,
       `w5_generated_role_staging.py`, `w5_generated_study_inputs.py`, the
       new `w5_generated_floor_cohort.py`, `w5_heldout_role_staging.py`,
       `w5_native_control_issuer.py`, and
       `w5_native_qualification_{authority,inner,live_stages,owner,provision,stage_frames}.py`.
       Four of them (`w5_heldout_role_staging.py`,
       `w5_native_control_issuer.py`, `w5_native_qualification_inner.py`
       and `w5_native_qualification_owner.py`) are already named above.

     The union is twenty paths, all owner-only keys. R4a and later phases
     add any owner key they touch to this list. Line numbers are not cited,
     because each re-pin moves them. The `owner` diff is listed path by path
     for the O2 review, but it is not AST-bounded, because owner code is
     host custody, not rank or grade behavior. R8 reading (Appendix I.4):
     the checker also refuses any owner-key change outside these twenty
     paths and the three paths shared with rank and grade (`attempt.py`,
     `launch.py`, `floor.py`), so a later phase that touches another owner
     key must name it here first. R3b's
     `w5_rank_floor_journal.py` is not in the owner closure: only the D1
     caller imports it. It enters the `publication_inputs` program, as
     R3a's custody module does, within item 7.
   - The `publication_inputs` pin changes, within item 7.
   - The `model` role and its pin do not change.
7. **Publication program and `publication_inputs`.** The checker runs the
   `43d6659c` copy of `read_publication_program`
   (`tools/w5_heldout_publication_inputs.py:92-104`) on both trees, so H's
   own copy cannot redefine the program. It then requires three things.
   - Every `PUBLICATION_PROGRAM` file (`:44-56`) is byte-identical in both
     trees.
   - Every `OPERATIONAL_DATA` member (`:62-70`) except
     `tools/w5_role_sources/source-map-v1.json` is byte-identical.
   - Every member whose digest differs between the two maps, or that is in
     only one map, is either the role-source map or a `tools/` path on the
     4(c) allow-list. No such path may be a `PUBLICATION_PROGRAM` file.

   The checker then also runs H's own `read_publication_program`, whose
   `PROGRAM_ENTRIES` adds `run_w5_heldout_successor` (section 5.2), and
   requires:
   - H's `PROGRAM_ENTRIES` equals the `43d6659c` tuple plus exactly that
     one entry, and `PROGRAM_ROOTS`, `PUBLICATION_PROGRAM` and
     `OPERATIONAL_DATA` are unchanged;
   - its member map is a superset of the map that the `43d6659c` copy
     computes on H;
   - every extra member is a `tools/` path on the 4(c) allow-list and is
     not a `PUBLICATION_PROGRAM` file.

   The output lists each differing member and each extra member, for the
   O2 review. This is the complete set of changes allowed in the
   `publication_inputs` pin. It enforces mechanically the freeze that
   section 8.2 states.

   R8 compares `PROGRAM_ENTRIES` as an ordered tuple: H's must be exactly
   the `43d6659c` tuple with `run_w5_heldout_successor` appended. On
   `1c18df9a` the `43d6659c` copy computes 777 members on `43d6659c` and
   783 on H; 26 members differ, every one an allow-listed `tools/w5_*`
   path or the role-source map. H's own copy computes 791 members, the 8
   extras being the successor caller and owner,
   `run_w5_heldout_successor.py`, `w5_preflight_diagnostic_output.py` and
   `w5_recovery_{attempt_2_terminal,ledger,records,review}.py`. These
   figures are evidence, not pins.

W4's recorded whole-closure digest differs only in `tools/**/*.py` paths
outside 4(a). ADR 0244 accepts that difference explicitly, subject to the
4(b) attestation.

If any item fails, neither W2 nor W4 carries forward, and the maintainer
decides. The check's JSON output is retained with attempt 2's activation
record.

### 8.2 Forbidden during R1 to R8

- `src/**`, except new or changed test modules directly under
  `src/test/unit/python/tools/` or `src/test/int/python/tools/` that are
  on the 4(c) allow-list. Existing W5 tests live there; 53 unit and 4
  integration modules have `w5` in their names at `43d6659c`.
  - `src/test/support/**` and `src/test/fixtures/**` stay byte-identical
    (item 2).
  - New fixtures are of two kinds. Test-only helpers are built by
    generators inside those test modules, or in new `w5`-named helper
    modules beside them. Fixtures that qualification code needs live in
    `tools/w5_generated_*.py`, which is on the allow-list. R4b's generated
    recovery-ledger builder and R7's generated below-floor cohort are of
    this kind.
  - R4a's fake-engine runs use the existing, unchanged test support. If a
    phase would need a change to `src/test/support`, it stops and returns
    for a design decision;
  - the one other exception is the test paths of the ADR 0245 allowance
    (section 8.1, item 4(c)). Phases INV2 to INV4 changed them under ADR
    0245, outside the R phases. They are frozen at their INV4 contents,
    and no R phase changes them;
- `tools/ci/**`, except changes to `tools/ci/python_retention_inventory.json`
  within item 4(c). The ADR 0245 `tools/ci` paths keep their INV4
  contents;
- the six W2-closure W5 modules;
- any new or changed `tools/retrieval_evaluation*.py`;
- the W5 treatment closure in both views of item 5, outside that item's
  two paths. That covers the rank overlays under `tools/w5_role_sources/rank/`,
  `tools/w5_matched_vector_batch.py` and
  `tools/w5_rank_existing_study_role_read.py`;
- the worker closure, meaning the `roles.model` sources;
- the 11 `PUBLICATION_PROGRAM` files. If R3a's provisioning change would
  require editing one of them, R3a stops and returns for a design decision;
- any rank or grade role path outside the item 6 table;
- cases and grading rules.

### 8.3 Requalification on H (NATIVE10)

Each leg uses generated data, and each needs an operator approval.

**Which envelopes each leg runs under (O1 envelope-sequencing ruling,
corrected by R9 for O2 findings M3 and M5).**

- **G legs (NATIVE10-A G, NATIVE10-C, NATIVE10-B)** run under the v1
  generated runtime offers. Generated qualification renders and requires
  v1 offers, and refuses the operational v2 runtime envelope. The offers
  are rendered at O3, not before: the operator-side mailbox helper
  (`tools/w5_native_qualification_mailbox.py:77`) calls
  `render_runtime_offer` (`tools/w5_native_qualification_runtime_offer.py`)
  on the live publication observation, and each offer needs an operator
  runtime review (`cloe-w5-generated-runtime-review-v1`).
  `run_w5_generated_qualification.py` does not call the renderer. O2
  therefore reviewed the renderer and its H-only pins only, not the
  offers. Every offer O3 renders, with its review record, is retained
  with the NATIVE10 records and is checked against H's renderer in the
  pre-O7 review (section 9).
- **NATIVE10-C's diagnostic** runs under a generated-cohort diagnostic
  envelope (v2, section 5.1). It cannot be the sealed diagnostic
  envelope, whose cohort and attempt-1 pins are the held-out values. That
  envelope binds `bind_attempt_1` on a generated cohort; the custodian
  builds it on H during O1, and O2 review 2 reviews it before O3 (O2
  finding M1; ruling P3, Appendix J.6).
- **The D2 launcher rehearsal** runs under an H v2 runtime envelope that
  the H builder produces from the H prior-refresh record. That envelope
  can exist only after NATIVE10's records on H do, so D2 runs after O3
  and before O7 (section 9, step O3b). This is an explicit exception to
  "exactly the envelopes O2 reviewed": the rehearsal runs a synthetic
  cohort, activates nothing, and its envelope, export record and the
  launcher revision are reviewed together before O7.

- **NATIVE10-A (below floor).**
  - **Cohort:** a generated cohort with one file that naturally projects
    two lexical entries (`F5`).
  - **Entry point:** `run_w5_generated_qualification.py`, the in-tree
    requalification entry point, in both runs. The operational callers
    cannot run a generated qualification: they refuse both generated
    qualification cohorts by digest (`refuse_generated_cohort` in
    `w5_heldout_operational_caller.py`; the floor cohort since R6m, R7
    ruling F5) and any root inside a qualification home
    (`_refuse_qualification_home`).
  - **Runs:** once, through G.
  - **Expected result:** `inconclusive_floor` through the section 3 host
    path.
  - **Record:** it produces the `FLOOR-QUALIFIED` record that NATIVE10-B
    succeeds. The host re-reads the persisted journal and event chain from
    the `rank-evidence` host directory after the outer container is gone.
- **D2 (launcher rehearsal; NATIVE10-A D2 ruling, placed by R9 for O2
  finding M3).** Its purpose is to prove the custodian launcher's export
  contract (R8) on a real engine, through the operational path O7 uses.
  It is not a generated-qualification leg, and its record is never called
  `FLOOR-QUALIFIED`.
  - **Cohort:** the launcher's synthetic below-floor rehearsal cohort
    (`rehearse --floor`), recomputed from H. It is not either generated
    qualification cohort, so the operational callers' refusals do not
    apply; this is acceptable only because the rehearsal produces no
    qualification record.
  - **Entry point:** the reviewed launcher revision, through the
    operational caller. `qualify` and `qualify-probe` are removed from the
    launcher.
  - **When:** after the custodian writes the H prior-refresh record and
    the `prior_pins` file from NATIVE10's records on H, and before O7. It
    cannot run earlier: the launcher's `prepare` runs the H builder, which
    refuses a prior record that attests another commit's role-source map.
  - **Required result:** the host records the guest terminal
    `inconclusive_floor` (not a refusal), and the run record's
    `evidence_export` is complete with `exported_equals_manifest` true.
    The verdict is taken from the run record alone (`check_export_record`).
- **NATIVE10-C (diagnostic).**
  - **Cohort:** a generated cohort whose expected condition set is
    **empty**, so that NATIVE10-B can complete on it. Coverage of each F
    and T condition stays in R5a's generated tests, one cohort per
    condition.
  - **Ledgers:** fresh generated reservation and recovery ledgers, built
    as section 5.4 describes for generated diagnostics.
  - **Expected result:** its output must equal the expected booleans and
    counts, all conditions false.
  - **Purpose:** it exercises the two single-mode worker runs and both
    verifier children on the native worker.
- **NATIVE10-B (complete).**
  - **Cohort:** a generated complete run on the NATIVE10-C cohort, whose
    approved plan sets `expected_measurement_sha256` to NATIVE10-C's
    digest.
  - **Expected result:** a passed RESULT and TERMINAL, as NATIVE9 produced.
  - **Purpose:** passing proves, on the native worker, that the guest's
    combined-request measurement equals the diagnostic's split
    measurement, and that the drift gate passes on equal inputs.

The order is A, then C, then B.

**Same-H successor for a floor-qualified generated record (R7 ruling F1,
written by R8).** A `floor_qualified` generated-qualification record may
name a successor on the same H: NATIVE10-B after NATIVE10-A. A floor
outcome spends no ranks and opens no grade, so nothing the successor could
learn from the predecessor is exposed. This applies only to generated
qualification records. The successor of a sealed-cohort attempt stays
governed by ADR 0244's own successor rule (section 7.6), which this
paragraph does not change.

**What NATIVE10-C proves (R7 ruling F3, a disclosure).** NATIVE10-C proves
the diagnostic's mechanics on a real engine: the two single-mode worker
runs, both verifier children, the relay and the record. It does not prove
the comparison's power to discriminate, because its expected condition set
is empty and every condition is false. That power rests on R5a's and R5b's
unit refusals, one generated cohort per condition. Likewise, the generated
attempt-1 envelope that NATIVE10-C uses is derived from the same H, so its
`attempt_1_sha256` comparison is tautological there; only the real attempt
1 pin makes that comparison meaningful at O4.

**Hand comparison at O3 (R7 ruling F4).** The prompter, as custodian,
compares NATIVE10-C's output with the expected output (all booleans false
and the expected counts) by hand at O3, and records that comparison as an
O3 evidence member, retained with the NATIVE10 records.

**The successor caller never runs natively before attempt 2.** It keeps
the primary caller's refusals of both generated qualification cohorts by
digest (the native qualification cohort, and the floor-qualification
cohort with code `w5_heldout_floor_qualification_cohort` since R6m, R7
ruling F5) and of qualification homes, so no generated qualification can
run it. This is a
disclosed residual, covered three ways: R6 tests it end to end through its
`main` with the fake engine and a generated recovery ledger; O2 reviews its
diff against the primary caller; and O8 reviews its first native run.

**Census and role map: committed in R, re-derived at O1, never
rewritten.** The host import census and the role-source map are committed
in each R phase that changes a member (section 9). Neither is rewritten
after O1.

- **O1:** the custodian re-derives both from frozen H into scratch and
  compares them byte for byte with the committed files. At the same step,
  the custodian generates the diagnostic envelope (v2) from H.
- **O2:** the independent reviewer re-derives both again, independently,
  and reviews them together with the diagnostic envelope and the
  launcher revision recorded at O1, and the runtime-offer renderer.
- **O3:** runs the G legs under the v1 offers rendered there (above).
- **After O3, before O7:** the custodian generates the H runtime envelope
  (v2 or later, with the `rank-evidence` member) from NATIVE10's records
  on H, and it is reviewed independently before activation (section 9).
- Any mismatch at O1 or O2 is a code change, and the sequence restarts at
  O1.

R4a covers the partial-generation floor path end to end with the fake
engine. The earlier generated over-limit response covered it on the
native path before H.

**Finding: NATIVE10-C refused at H `7a2beb95` (2026-12-18; W5REC-R11).**
The native NATIVE10-C run could not complete at that H, and never could
have. The chain:

1. The generated diagnostic runs on the native-qualification cohort,
   whose commitment digest is `NATIVE_QUALIFICATION_COHORT`
   (`tools/w5_heldout_cohort_markers.py:9`).
2. `bind_diagnostic_catalog_publisher` sealed the operational plan and
   started the frozen held-out child
   (`tools/w5_heldout_publisher_child.py:70`).
3. That child always calls `prepare_heldout_postgres_publication`, which
   refuses this cohort on purpose
   (`tools/w5_generated_postgres_publication.py:82-84`,
   `matched_input:w5_heldout_pg_publication_scope`).
4. The child exited nonzero, and its stderr is discarded
   (`w5_generated_postgres_launch.py:42-43`).
   `run_generated_postgres_publisher` raised
   `w5_generated_pg_publisher_failed`, and the controller recorded the
   cause `publication` with no code.

The R5b tests did not catch it because every diagnostic test replaced the
whole publisher child with a fake, so the held-out guard was never reached
on the NATIVE10-C cohort. R11 gives the diagnostic its own scoped entry
(section 5.2) and a closed refusal code (section 5.3). It adds a unit test
that runs NATIVE10-C's own commitment through the real composition, the
real diagnostic child and the real prepare entry, up to the first psql
call. That run's record was written into its fresh generated ledgers. It
stays a refused record and is not rewritten. Appendix K has the details.

**Finding: NATIVE10-C incomplete at H `b9caf7d9` (2026-12-18;
W5REC-R12).** Diagnostic 1 published, which confirms R11's fix, then ended
incomplete with cause `measurement_guest_requests`. The chain:

1. The diagnostic entry runs as euid 0. The composition writes
   `publications/sqlite-local` and `publications/sqlite-attempts`
   (`tools/w5_preflight_diagnostic_composition.py:187-190`), and the
   publisher child writes `publications/postgres-attempts` (`:221`). All
   three are root-owned, 0700 and 0600.
2. `bind_host.publish` never gave them to the guest. Both primary flows
   do, through `give_generated_publications_to_guest`.
3. P-requests runs as uid 1000 with `--cap-drop ALL`. Its first SQLite
   read, `sqlite_accepted`
   (`tools/w5_retained_publication_runtime.py:49`,
   `resolve(strict=True)`), raised `PermissionError` on
   `/publications/sqlite-local/state`. P exited nonzero, and the
   controller recorded `measurement_guest_requests`.

A host reproduction with those trees owned by 1000:1000 got past the
SQLite stage. The tests missed it for two reasons. Every diagnostic test
faked the publisher child and the whole of `publish`, so no test wrote the
members and then read them as the guest. And the unit suite does not run
as euid 0, so a root-written member is readable by the test's own user.
R12 makes the handoff in `publish` (section 5.2). It adds a behavioural
unit test of `publish`'s step order, a structural one, and an integration
test that runs as euid 0 in the sandbox and reads the members as uid 1000
before and after the handoff. NATIVE10-C diagnostic 1's record stays in
its fresh generated ledgers and is not rewritten. Appendix K (K.7 to K.10)
has the details.

**Finding: NATIVE10-C incomplete at H `11cb31e6` (2026-12-19;
W5REC-R13).** Diagnostic 1 passed publication, which confirms R12's fix,
then P-requests, the identities file, admission, and W_x and V_x for both
modes. P-measure then exited nonzero, and the controller recorded
`measurement_guest_measure`. The chain:

1. P runs its two stages in two one-use containers, and each built its
   scope with `PrivateMarkerScope.create`
   (`tools/w5_preflight_diagnostic_guest.py:98` at `11cb31e6`). `create`
   mints `"ptscope1:" + secrets.token_hex(32)` on every call
   (`tools/retrieval_public_text_contracts.py:166`), by design.
2. The id enters each descriptor's `privacy_scope_id`
   (`tools/retrieval_public_text_descriptors.py:258`), so it also enters
   `descriptor.identity`, each document record id `document:<identity>`
   (`tools/retrieval_w5_matched_worker_queries.py:100`) and the
   preparation's `comparable_state`, whose digest is the representation
   report identity (`tools/w5_preflight_diagnostic_requests.py:138`).
3. P-measure's rebuilt R_D and R_Q, and both `input_identity` values,
   therefore differed from the bytes P-requests wrote and the controller
   hashed. P-measure refused with `w5_diagnostic_measurement_requests`
   (`tools/w5_preflight_diagnostic_guest.py:141` at `11cb31e6`) before it
   read a verifier output.

A host reproduction against a real PostgreSQL, with the two stages in two
processes and one scope id pinned across both, got through the rest of
P-measure: `read_verifier_output`, `attest_matched_baselines`,
`fit_from_outputs` and `measure`. The tests missed it because the
integration tests built both stages in one process from one scope, and the
orchestration tests fake P. R13 has the controller mint one id per run and
write it into both stage inputs, and P builds its scope under it (reading
R10). It adds a unit test that builds the scope twice from one stage input
and gets the same request bytes, and an integration test that runs both
stages of the guest's real entry as separate processes. NATIVE10-C
diagnostic 1's record stays in its fresh generated ledgers and is not
rewritten. Appendix K (K.11 to K.14) has the details.

## 9. Implementation phases and operator sequence

Each phase is one dispatch. Each uses generated data only and records
exact scoped unit selectors. A phase that edits a host-census or
role-source-map member regenerates both in the same change.

1. **R1. Floor classifier.**
   - **Code:**
     - `retrieval_w5_matched_floor.py`, holding the boolean-level and
       detailed evaluations, the reachability detail and the measurement
       digest. Its imports meet the section 8.1, item 6 bound: `tools/`
       imports in the five-set intersection, `src/main/python` imports in
       both T closures, and no `TYPE_CHECKING` exemption. It does not
       import `retrieval_w5_matched_attempt`, and it takes the
       `FitObservation` class as a parameter (Appendix D, N3);
     - `classify_preflight` delegates to it;
     - the `MatchedAttempt.__init__` shortfall rule;
     - the predicate at `w5_native_rank_worker.py:109`;
     - the retention inventory's added `files` entries and cohort records
       for the new floor module and its tests, within section 8.1, item
       4(c) (Appendix D, B2).
   - **Tests:**
     - a generated `FitObservation` and reachability detail for each F and
       T condition;
     - precedence;
     - at-most-one: a zero-entry file that has fit document records and
       one that lacks them raise no condition in either evaluation
       (section 4.2; Appendix D, T6), and a file with two entries is
       `F5`;
     - a file with lexical entries and no fit document record, with and
       without a covering exclusion: no condition in either evaluation,
       and the file is not fit-eligible (section 4.2, Appendix D, B1);
     - binding spread, with both bindings eligible and with one;
     - partial generation with `F8`; and a forced shortfall-bound fit
       without `F8` (`T7`). It classifies `technical_failure`, passes the
       worker predicate and constructs `MatchedAttempt`. The journal
       preflight is `technical_failure`, no slot is issued, and the journal
       closes with 72 `unstarted` rows. The terminal v2 that names `T7`
       is tested in R2 (section 3.1; Appendix D, N4);
     - the `T7` test in each evaluation (section 4.2; Appendix D, N2): the
       boolean-level evaluation finds `T7` whatever plan digest the fit is
       bound to; the detailed evaluation finds it only when the digest
       equals `expected_plan_sha256`; and a fit bound to another digest is
       refused by `require_ranking_ready` inside the `MatchedAttempt`
       construction, before any journal exists;
     - every immediate-refusal code that `resolve_lexical_query_scope` can
       produce gives `T3`, and its code is on `T3`'s closed list (section
       4.1; Appendix D, N1);
     - a partial fit with a T condition, accepted by the worker predicate;
     - `T9` for each disagreement kind;
     - digest stability under reordering, and exclusion of run-dependent
       ids;
     - equality of the `43d6659c` predicate replica.
2. **R2. Terminal v2 and launch mapping.**
   - **Code:**
     - the section 3.1 gate and mapping, including the plan field and
       schema v5, built exactly within the section 3.1 launch allowance;
       R2 fixes the closed name set of the inserted statements;
     - terminal v2 for non-complete statuses;
     - v2 readers in `w5_generated_rank_interrupt_probe.py:93` and
       `w5_heldout_qualification_owner.py:211`.
   - **Unchanged by design:** `w5_native_rank_exit_witness.py:48`
     (`issue_rank_exit_evidence` stays v1-complete-only),
     `retrieval_w5_matched_grading_handoff.py:42` and
     `w5_generated_grade_predecessor.py:46`.
   - **Tests:**
     - each status, including `below_floor` with postflight
       `technical_failure` (which maps to `technical_failure`), and
       `inadmissible` with unverified cleanup (which stays `inadmissible`
       with cleanup `unverified`), on the normal path and on the exception
       path where `run_next` raises and `close` lowers the postflight to
       `inadmissible` (section 3.1, launch allowance item 5);
     - step 5's 64 plus 8 event counts checked with `sum`;
     - the gate: detailed-verdict escalation with no slot issued, and
       `T10` with no slot issued;
     - `T10` evaluated with an expected digest under a `below_floor`
       preflight, and under a missing fit (a `null` digest);
     - an exception in the detailed evaluation, closed with postflight
       `technical_failure`;
     - a failure at stage `evaluator` and at stage `runtime`, each writing
       a v2 terminal from the initialized v2 locals;
     - a generated evaluator archive with a frozen lexical plan that the
       comparator refuses. It ends at stage `evaluator` with status
       `technical_failure`, a v2 terminal and empty `technical_conditions`
       (section 4.1; Appendix D, N1);
     - the forced `T7` fit from R1 closing as a `technical_failure` terminal
       v2 that names `T7` (moved from R1; Appendix D, N4);
     - a fit whose shortfall binding names another plan digest, ending at
       stage `runtime` with status `technical_failure`, a v2 terminal,
       empty `technical_conditions` and no journal (section 4.2; Appendix
       D, N2);
     - a complete run with a matching expected digest;
     - the three unchanged readers refusing v2.
3. **R3a. Persistence.**
   - **Code:**
     - provisioning record v5 with `evidence_root`. Its reader census is
       `w5_heldout_operational_provisioning.py` (parser),
       `w5_heldout_operational_provisioner.py`,
       `w5_heldout_operational_caller.py`, `run_w5_heldout_primary.py`,
       `w5_heldout_catalog_publisher.py` and `w5_heldout_role_programs.py`.
       None is a role-source key. The last two must not need edits
       (section 8.2);
     - the owner-key edits that carry the evidence root to the supervisor,
       in `w5_heldout_native_owner.py` and `w5_docker_native_study.py`,
       and, for G, in `w5_native_qualification_owner.py` and
       `w5_native_qualification_inner.py`. The copy is in the new owner key
       `w5_rank_evidence_custody.py`. All are owner-only keys of the
       role-source map, listed in the O2 `owner` diff (section 8.1, item 6;
       Appendix F, F2);
     - the G envelope member `rank-evidence` and its realized-mount
       verifier;
     - the supervisor's copy and `evidence-manifest.json`;
     - the post-teardown re-read;
     - the census of the evidence directory, with the two directories
       (section 3.3).
   - **Tests:**
     - the rendered and realized mounts with the one writable member, and
       refusal of any second writable bind;
     - copies re-read from the host directory after a simulated outer
       teardown;
     - a missing journal recorded as such;
     - persistence attempted after teardown, refused;
     - an extra member or directory in the evidence directory, refused,
       and a directory or file with the wrong mode or owner, refused;
     - a non-empty or overlapping `evidence_root`, refused.
4. **R3b. Host rank-terminal witness.**
   - **Code:**
     - `issue_rank_terminal_evidence`;
     - the `inconclusive_floor` journal checks and the field-by-field
       event checks of section 3.3;
     - the case-free schedule helper;
     - the supervisor's branch with no grade step.
     - Owner keys: `w5_native_rank_exit_witness.py`,
       `w5_native_sequential_supervisor.py`,
       `w5_separated_owner_handoff.py`, `w5_docker_native_study.py`
       (which passes the assessment root) and `w5_rank_evidence_custody.py`.
       The host-side checks are in the new `w5_rank_floor_journal.py`,
       which is outside the owner closure.
     - Ruling (a) in `w5_rank_evidence_custody.py` (Appendix F, F1).
     - The D1 seam (Appendix F, reading R5). The operational caller accepts
       a returned witness on the copies after the verified teardown. It
       then refuses with `w5_heldout_operational_rank_terminal`, with the
       observation in a note. R4a replaces that refusal with the outbox
       record and the dedicated exit status. G is unchanged until R7: its
       unchanged result writer records no TERMINAL without all five stage
       approvals.
   - **Tests:**
     - a generated floor journal, and forged variants: a ranked row; a
       pending slot; reordered rows; a digest mismatch; a technical
       postflight; an extra event; an extra or missing event key; a
       `launch_plan_sha256` that differs from the approved plan; postflight
       pins that differ from the preflight pins; a journal pair digest that
       differs from the `prepared` event's; a non-empty grade authority; a
       v1 terminal;
     - ruling (a): an interrupted guest with events and no journal has its
       members copied and the journal recorded absent. That holds through
       the supervisor's raise path and through the witness, and the
       outcome can be neither complete nor floor.
5. **R4a. Operational caller** (R4 before the R0 amendment).
   - **Code:** the rank-terminal observation in a fresh outbox, and the exit
     status.
   - **Tests:**
     - a generated below-floor end-to-end run through
       `run_w5_heldout_primary.main` with the fake engine, on the `F5` path
       and the partial-generation `F8` path;
     - a generated `technical_failure` run, including a partial fit with a
       T condition;
     - the complete path shown unchanged;
     - the qualification home census at
       `w5_heldout_qualification_owner.py:245-246` still holding after a G
       floor run;
     - the primary caller refusing the qualification cohort, a
       qualification home and an existing primary slot; since R6m it also
       refuses the floor-qualification cohort
       (`w5_heldout_floor_qualification_cohort`, R7 ruling F5; Appendix
       H.6), tested there;
     - a non-empty outbox, refused;
     - an observation for an attempt with no witness, where the supervisor
       raised after copying or the copy holds no terminal (Appendix F,
       reading R8): a journal-less chain of two and of three events, and a
       persisted journal with no terminal.
6. **R4b. Recovery-record validators** (moved from R6, so that O0, R5b and
   R6 can use them).
   - **Code:**
     - validators for the section 6 shapes, including the superseding
       records, and for the disposition, review and decision schemas. The
       decision schema includes H (section 7.3). The review schema
       includes the closed set of branch (e) causes (section 7.1);
     - the recovery ledger root checks;
     - the validating writer that O0 and the operator use: it validates a
       record against its shape before the exclusive-create write;
     - a generated recovery-ledger fixture builder in
       `tools/w5_generated_*.py` (section 5.4).
   - **Tests:**
     - acceptance of exactly the section 6 shapes;
     - an invalid record refused before any write;
     - the superseding chain: order, predecessor digests, the cap of three,
       and refusal after disposition-1;
     - disposition-1 refused when an exposure class is non-zero or when it
       does not name the latest O0 record of each kind;
     - the fixture builder producing ledgers that the validators accept.
7. **R4c. Later recovery records** (added by R0C; it runs after R4b and
   before R5b). It changes no O0 or disposition-1 shape and no
   `ATTEMPT_1_RECORD` (section 1), so any O0 record already written stays
   valid.
   - **Code:**
     - `w5_recovery_records.py`:
       - the member names `w5r-attempt-1-disposition-2.json`,
         `w5r-attempt-2-review.json` and `w5r-attempt-2-disposition-1.json`;
       - their three schemas and validators (sections 7.4.2 to 7.4.4);
       - `successor_slot()`;
       - a docstring that no longer says later dispositions are unnamed;
     - `w5_recovery_review.py`:
       - the review's `head` field, which is `{commit, tree}` or `null` and
         non-null exactly when the comparison is present with a true
         `head` flag;
       - the cause rules of section 7.1: `diagnostics_disagree` requires a
         true `head` flag, and `fewer_than_two_complete_diagnostics` also
         accepts two cited diagnostics with a false flag;
       - `validate_record` dispatching the three new kinds;
     - `w5_recovery_ledger.py`:
       - write rules for O6, O8 and O9 (section 7.4);
       - the decision's `head` equal to the latest review's, in both
         `_write_rules` and `_check_chains`;
       - no review, diagnostic or decision after O6, and nothing after O6
         or O9;
       - loader rules: O6's `diagnostics` equal the present diagnostics,
         and its `review` names the highest-index review present; O9
         requires O8, which requires the attempt 2 terminal, which
         requires the decision; at most one of the decision and O6;
       - a docstring that no longer says later dispositions cannot be
         loaded;
     - the generated recovery-ledger builder in `tools/w5_generated_*.py`,
       extended to build each new kind;
     - the retention inventory's added `files` entries and cohort records
       for any new test module, within section 8.1, item 4(c).
   - **Tests:**
     - acceptance of exactly the section 7.4.2 to 7.4.4 shapes, and
       refusal of each field outside its rule;
     - the (e) rule for O6: accepted for `o0_error_after_disposition_1`,
       for `cap_reached` and at review index 3; refused for any other (e)
       cause below the cap;
     - O6 refused when `branch`, `cause`, `classification` or
       `defect_codes` differs from the latest review, or when
       `maintainer_decision_sha256` is null for (e) or set for (c) or (d);
     - every outcome, branch and exposure rule of section 7.4.3, including
       a kept floor under branch (a) and a kept complete ranking under
       branch (b), both refused, and a lowered `ranking_complete` with
       exposure `none`, refused;
     - each label rule of section 7.4.4, including the O0-error rule;
     - the replacement of the pinned case at
       `w5_recovery_review.unit.test.py:100`: a false `head` flag is
       accepted under `fewer_than_two_complete_diagnostics` and refused
       under `diagnostics_disagree`;
     - a review `head` that is null with a true flag, or set with a false
       flag, refused;
     - a decision whose `head` differs from the latest review's, refused
       at write and at load;
     - every chain rule of section 7.4.1, including a ledger with a
       review or diagnostic after O6, refused at load;
     - the section 1 JSON block of this spec, read from the file, equal as
       canonical bytes to `ATTEMPT_1_RECORD`, so that the text and the
       constant cannot drift;
     - the builder producing ledgers with each new kind that the validators
       accept.
8. **R5a. Diagnostic measurement.**
   - **Code:**
     - the R_D and R_Q split, each with its own `input_identity`;
     - the `FitObservation` built from the verifier outputs, the section 4
       evaluation and `P_old` in P, and the section 4.4 digest;
     - `request_caps_passed`;
     - the output schema with its closed value ranges (section 5.3), and
       its host-side validation.
   - **Tests:**
     - equality with `matched_worker_fit` over a combined request, on
       partial and complete generated cohorts;
     - the frozen worker accepting both single-mode requests. If it does
       not, R5a stops and returns for a design decision;
     - one generated cohort per condition, including cohorts that fail
       `request_caps_passed` through `F6` and `F7`;
     - static and AST exclusions in P: no parser import, no call to a
       native or lexical executor, no `MatchedPostgres.query`, and no
       similarity code;
     - the fusion-projection-gap disclosure on generated cohorts with a gap
       file that an exclusion covers and one that none covers: both
       counted, no condition raised, and `C` unchanged (section 5.3;
       Appendix D, B1). The covering exclusion is exercised once as one
       recorded for an admitted pair and once as one recorded before
       admission;
     - the zero-entry disclosure on generated cohorts with a zero-entry
       file that the fit measures and one that it does not: both counted,
       no condition raised, and `C` unchanged (section 5.3; Appendix D,
       T6);
     - output values outside their ranges, non-strict booleans, unknown
       refusal-code keys and inconsistent cross-sums, each refused. These
       include `gap_covered` above `gap`, a `gap` that differs from the
       3×2 table's cells, and a zero-entry count that differs from its
       table cell;
     - a scan proving no path, term or vector bytes appear in the output.
9. **R5b. Diagnostic orchestration.**
   - **Code:**
     - the host controller entry point, which decodes no case row;
     - the one-use containers P, W_D, W_Q, V_D and V_Q, and the one-use
       response volumes (section 5.1);
     - the plan schema;
     - the input-directory refusal;
     - the section 5.4 state machine, including terminal dispositions,
       built on R4b's and R4c's validators. O6 is written as
       `w5r-attempt-1-disposition-2.json` (section 7.4.2);
     - parseable diagnostic records, each carrying the H it ran on, and the
       section 7.4.5 checks of a review's `head` against them;
     - the diagnostic writer's refusal, at write time, of any diagnostic
       once the decision, O6 or O9 exists (sections 7.4.1 and 7.4.5; R4c
       note F1);
     - the diagnostic envelope inputs, including P's PostgreSQL grants
       (section 5.1).
   - **Tests:**
     - no case decoding in the host controller;
     - the controller's engine-call sites form a closed set, and only the
       create, the three attachments (init container, W_x, V_x) and the
       delete name a response volume;
     - no response-volume mount in P's rendered container, and each
       response volume attached only to its init container, its W_x and
       its V_x;
     - the input-directory refusal;
     - every state-machine precondition and cap, on generated ledgers from
       R4b's builder, including a refusal after a terminal disposition,
       no disposition for (e) below the cap, and the one exception: a
       terminal disposition below the cap for a review whose (e) cause is
       `o0_error_after_disposition_1`, refused for any other (e) cause;
     - O6 written for (c), for (d), for (e) with `cap_reached` and for (e)
       at review index 3, each through R4c's writer;
     - a review whose `head` differs from a cited diagnostic's H, or from
       the H of the highest-index diagnostic present, refused. That
       includes a review that, after a restart, cites a pair from a
       superseded H;
     - a pair of diagnostics on different H giving
       `fewer_than_two_complete_diagnostics`;
     - a diagnostic written after the decision, refused at write.
     - for R5b ruling 2 (Appendix G): an identities file with an extra
       field, a non-hex value or a mismatched `request_sha256`, each
       refused; a scan showing no path, term or vector bytes in it; and a
       packet built from it that passes the frozen worker's admission
       check, while a wrong `input_identity` fails there.
   - **Added by R5b3 (Appendix G.9 and G.10).**
     - **Code:** the engine module with its closed call set, including the
       init container; the P, W_x, V_x, init and database renderers and
       the `check_owned_role` variant; the plan, envelope, envelope review
       and approval schemas and `record_matches_plan`; the diagnostic-only
       composition; P's login and grants; the P and V source capsules; the
       P (requests and measure) and V guest entry modules; and the
       controller, with its stale-resource census and exclusive run root.
     - **Tests:** the composition's AST bound against `publish_catalog`
       and both helper bounds, and that `grade.tar` is never opened and no
       grade file is written; W_x's argument-level bound and the variant's
       refusals; P's `container:` network and no volume; each verifier
       running as the worker's uid:gid; the engine call set through a
       scripted `docker` CLI; the plan, envelope and approval refusals,
       including a record whose `publication_inputs` differ from the
       plan's or the envelope's; the controller end to end on a fake
       engine with generated ledgers, every incomplete cause, the
       input-directory refusals, the stale-resource refusal, an approval
       replay and a killed controller; the closure exclusions of every new
       module; P's grants against a real PostgreSQL with the frozen
       capture readback under P's login; and an opt-in real-engine smoke
       test of the volume, init container and inspection shapes.
     - **Test files:** `src/test/unit/python/tools/w5_preflight_diagnostic_{plan,orchestration,composition,engine,closure,inputs,docker}.unit.test.py`
       and `src/test/int/python/tools/w5_preflight_diagnostic_orchestration.int.test.py`.
10. **R6. Successor launcher.**
    - **Code:**
      - `run_w5_heldout_successor.py`, with the section 7.6 precheck,
        including H;
      - successor-1 naming;
      - `w5r-attempt-2-terminal.json` for every status (section 3.4), made
        parseable;
      - the O8 and O9 checks against that terminal (section 7.4.5);
      - `run_w5_heldout_successor` added to `PROGRAM_ENTRIES` (section
        5.2).
    - **Tests:**
      - refusals for a missing decision, index 2, a superseded review, a
        review of branch (c), (d) or (e), an existing slot, a changed
        commitment, a missing O0 record, a decision that lacks the
        expected digest, and a decision whose H differs from the envelope
        source or the running checkout;
      - an end-to-end run through `main` with the fake engine and a
        generated recovery ledger from R4b's builder;
      - the attempt 2 terminal written for each of the five statuses,
        including `ranking_complete` at the grade-approval callback (ruling
        H6), and for an attempt with no witness (Appendix F, reading R8);
      - O8 and O9 written for each observed status and each label rule,
        including the O0-error rule;
      - O8 refused when `observed_status` or `evidence_manifest_sha256`
        differs from the terminal, when the exposure is below the section
        3.3 state, or when a kept floor's names differ from the decision's
        `floor_conditions`.
    - **R6b additions (R4a rulings as amended by the R6 rulings; Appendix
      H).**
      - Code: `terminal.json` in the evidence copy, manifest and census
        (`w5_rank_evidence_custody.py`, `w5_rank_floor_journal.py`); the
        observation record with `refusal` and the joint rules in the new
        `tools/w5_rank_terminal_observation.py`; every spent attempt's
        observation, for both callers, in the new
        `tools/w5_rank_terminal_copied.py`; the attempt 2 terminal schema
        and the O8 checks in the new
        `tools/w5_recovery_attempt_2_terminal.py`; the successor caller and
        owner in the new `tools/w5_heldout_successor_caller.py` and
        `tools/w5_heldout_successor_owner.py`; the optional expected digest
        in the issuer, role staging, provisioner and maintainer plan tools.
        The new modules are splits forced by the 400-line limit, recorded in
        the inventory as additions (ruling H7).
      - Tests: the copied terminal for each status, a floor whose rows fail
        (exposure raised), a refused witness, empty, unreadable and
        other-plan copies, a failure before the spend (no observation),
        after the spend and before rank approval (null digests), and in the
        grade path (no observation); the record's fields, refusal pattern,
        fallback code and joint rules; the attempt 2 terminal for each
        status, a callback write that fails (no grade step, the raise path
        writes the no-witness terminal once), a raise after the terminal
        was written (it stands), and an unwritable ledger (a note); O8
        refused for a terminal with no manifest; the precheck's
        disposition-1-absent and later-record refusals and the three
        changed-commitment refusals; the expected digest carried by the
        issued plan and recomputed by the maintainer.
    - **R6m addition (R7 ruling F5; Appendix H.6).** Both operational
      callers refuse the floor-qualification cohort by digest with
      `w5_heldout_floor_qualification_cohort`, as they refuse the native
      qualification cohort with `w5_heldout_non_operational_cohort`
      (`refuse_generated_cohort`). Tests: each caller's refusal of each
      generated cohort.
11. **R7. Generated qualification support.**
    - **Code:**
      - the expected-floor outcome in `run_w5_generated_qualification.py`;
      - the runner-written `FLOOR-QUALIFIED` record;
      - a `floor_qualified` predecessor kind in the attempt binding and
        successor boundary;
      - a generated below-floor cohort fixture;
      - diagnostic qualification wiring, which builds the generated
        reservation and recovery ledgers of section 5.4 with R4b's
        builder;
      - a generated plan field for the expected digest;
      - G's host acceptance of a returned witness after teardown through
        `accept_rank_terminal`, with the plan's commitment digest (a
        required argument since R3b's closeout).
    - **Tests:** one for each of these pieces, plus a G run with a
      non-complete v2 terminal carried end to end through the owner, the
      inner module and the mailbox to the runner. R3b traced this path but
      tested `write_result` only with a hand-built record (Appendix F,
      closeout finding F4).
12. **R8. Carry-forward check and closeout.**
    - **Code:**
      - `tools/w5_recovery_carry_forward_check.py`;
      - updates to `docs/ops/w5-native-qualification-host.md`, including
        the launcher export contract.
    - **Tests:** synthetic Git repositories that pass and that fail each item
      of section 8.1. These include:
      - a changed rank overlay;
      - a changed `w5_matched_vector_batch.py`;
      - a role-source map pointing a treatment key at a different origin;
      - a new `MatchedAttempt` method;
      - a change in `MatchedAttempt.__init__` outside the shortfall check;
      - a launch change outside the item 6 bound;
      - inserted launch statements that break the section 3.1 allow-list:
        a call to `rank`, a rebinding of `status`, an attribute
        assignment on `attempt`, a second `run_next` call, and an `else`
        on the guard;
      - a change inside the nested `rank()` in `run_matched_ranking`, and
        one inside its runtime-opening block, each of which must fail;
      - a change to any statement of `bind_worker_ranking_runtime` other
        than the `:109` predicate;
      - a floor module that imports `retrieval_w5_matched_baselines` or
        `retrieval_w5_matched_attempt` at any level, a `tools/` module
        outside the item 6 intersection, a
        `src/main/python` module outside the T closures, and a postgres
        type imported under `TYPE_CHECKING`;
      - a changed `PUBLICATION_PROGRAM` file, and a changed non-map
        `OPERATIONAL_DATA` member (item 7);
      - a `PROGRAM_ENTRIES` change other than the one addition (item 7);
      - a changed grading handoff;
      - for the retention inventory (item 4(c); Appendix D, B2): an
        existing `files` entry changed or removed; an added `files` entry
        whose path is outside the allow-list or not new; an existing
        cohort record changed, removed or reordered; an added cohort record
        with a reused id, or with a member whose path has a `43d6659c`
        `files` entry or is not the path of an added `files` entry; and a change
        to any other top-level field. A passing case adds cohort records
        between existing ones in sorted id order;
      - a changed protocol file;
      - a dynamic import added to a W4 closure member;
      - for the ADR 0245 allowance and item 4(e) (added by R0C). A passing
        case reproduces the 29-path table with its statuses and INV4
        contents, the one recorded member addition, and the unchanged
        `43d6659c` artifacts that already name table paths. Each of these
        fails:
        - an extra `tools/ci` path, or an extra W2 test path, outside the
          table;
        - a table path deleted, renamed or given the other status;
        - a table path whose H blob differs from its INV4 blob;
        - a second member added to `tools-ci.python_retention`, the one
          recorded member out of sorted position, or any other field of
          that record changed;
        - a member added to, or a field changed in, one of the four cohort
          records that INV2 and INV3 added, or one of their 15 `files`
          entries changed, so that it differs from its INV4 content;
        - a new tracked artifact outside `*.py`, `docs/**` and the
          allow-list that names a table path;
        - a `ci.python_retention_*` import made reachable from a W4 entry
          or from T;
        - a `roles.*` key or `tracked_origin` that names a table path;
        - a table path in the host import census or an item 7 member map;
        - a string literal naming a table path, its file stem or
          `ci.<stem>` inside the W2 closure.
    - R8 runs last, because it guards the final tree.
    - **What R8 implemented** (Appendix I.3). The check is split, under the
      400-line limit, into `tools/w5_recovery_carry_forward_check.py` (the
      CLI and report, which pins the SHA-256 of every helper so that its
      own digest covers all checker code) and eleven helpers,
      `tools/w5_recovery_carry_forward_{git,frozen,profile,context,paths,inventory,closures,reach,ast,allowances,bound}.py`.
      Frozen code (`matched_closure`, `source_digests`, `static_closure`,
      `context_candidate_source_files`, `read_publication_program`) runs
      only in a subprocess (`python -I -B`) from an extracted tree, never
      in-process from the checkout. The tests are
      `src/test/unit/python/tools/w5_recovery_carry_forward_{paths,inventory,closures,program,bound,cli}.unit.test.py`,
      with the generated-repository helpers
      `w5_recovery_carry_forward_{fixtures,repo}.py` beside them. Every
      case above has a test, as does every ADR 0245 case. One CLI test runs
      the production profile on the clone's own `HEAD`, and fails (does not
      skip) when `43d6659c` or INV4 is missing.
    - **R8 docs obligations.** R7 ruling F1 (section 8.3, ADR 0244
      decision 5), F3 and F4 (section 8.3, the O3 step below), F7 (section
      8.1 item 6), and the R6b H4 confirmation (sections 7.4.1 and 7.4.3,
      Appendix H.4.6). R8 also checked that the spec and ADR 0244 describe
      the R6m F5 refusal, and added it to sections 3.4 and 8.3 and to items
      5 and 10 above.

**Operator and custodian sequence.** Each sealed step needs its own
approval.

1. **R1 to R4b.**
2. **O0.** Custodian records (section 6), through R4b's validating writer,
   then the operator writes disposition-1. O0 runs after R4b and before
   O4. It may run while R4c and R5a to R8 proceed.
3. **R4c, then R5a to R8.** R4c precedes R5b and R6, which write
   through it.
4. **O1.** Freeze H. The custodian then:
   - runs the carry-forward check;
   - re-derives the host import census and the role-source map from H
     into scratch and compares them byte for byte with the committed
     files (section 8.3);
   - generates the diagnostic envelope (v2, section 5.1) from H. The H
     runtime envelope is not generated here; it needs NATIVE10's records
     on H (step 6, O3b);
   - produces the custodian launcher revision that implements the export
     contract R8 documents, and records its SHA-256.
5. **O2.** Independent review of:
   - the diagnostic envelope generated at O1, and the reviewer's own
     independent re-derivation of the census and the role-source map;
   - the runtime-offer renderer and its H-only pins (the offers
     themselves exist only at O3; section 8.3);
   - the `owner` diff, and the successor caller's diff against the primary
     caller;
   - the custodian launcher revision recorded at O1;
   - the checker's digest, computed independently from H, and the
     reviewer's own reproduction of items 1, 2, 3, 4(c), 6 and 7 (section
     8.1), including the ADR 0245 allowance and the parts of 4(e) listed
     there;
   - the checker's pinned item 6 allowances and item 7 differing-member
     and extra-member lists;
   - the diagnostic controller's engine calls, P's output bound table and
     `measurement_sha256` computation, and the measurement guest's
     residual native and lexical capability and PostgreSQL grants
     (sections 5.1, 5.3 and 5.6).
6. **O3.** NATIVE10-A (G), then NATIVE10-C, then NATIVE10-B, each G leg
   under the v1 runtime offers that the mailbox helper renders at O3 and
   the operator reviews (section 8.3), and NATIVE10-C under its reviewed
   generated-cohort diagnostic envelope. Every rendered offer and its
   review record is retained. The prompter, as custodian, compares
   NATIVE10-C's output with the expected output by hand and records that
   comparison as an O3 evidence member (R7 ruling F4; section 8.3).

   At O3 the custodian also configures the D2 inner engine with the
   containerd snapshotter disabled (classic store) and verifies that both
   pinned images report their pinned config digests there (database
   `4b8c5fb1…`). If a classic-store inner engine cannot be produced, O4
   stops until a new ruling re-pins the database arguments in
   index-digest form (ruling P2, Appendix J.6).

   **O3b (after O3, before O7; R9, O2 findings M3 and M5).** In this
   order:
   1. the custodian writes the H prior-refresh record and the
      `prior_pins` file from NATIVE10's records on H;
   2. the D2 launcher rehearsal runs on the synthetic below-floor cohort
      (section 8.3) and must meet its required result;
   3. the custodian generates the H v2 runtime envelope with the H builder
      revision;
   4. one independent review covers the H v2 runtime envelope, the
      launcher revision, the D2 run record and export, and the O3 offers
      and review records checked against H's renderer. O7 activation
      requires this review.

   O3b may run while O4 to O6 proceed; only O7 waits for it.
7. **O4.** Diagnostics 1 and 2 on the sealed cohort.

   **O4 gate (R9; O2 finding M6).** Before approving the O4 diagnostic
   plan, the custodian:
   - runs the section 5.4 pre-spend source checks against the envelope
     on the custodian's model root (the source capsule against
     `model_source_manifest`, the worker-closure files against
     `worker_closure`, the artifacts against `model` and
     `model_requirements`);
   - on the engine the diagnostic will use, records the declared image
     store and `docker image inspect --format '{{.Id}}'` of both image
     pins, and requires each to equal its pin as written (section 5.1).

   Both results are recorded in the O4 plan. O4 does not start without
   them. The controller repeats the source checks before the run root,
   and the container `Image` checks after it.
8. **O5.** Rank-blind review.
9. **O6.** The operator does one of three things:
   - writes the decision, which binds H, for branches (a) and (b);
   - writes the terminal disposition `w5r-attempt-1-disposition-2.json`
     (sections 5.4 and 7.4.2), for branches (c) and (d), for (e) at the
     cap, and for (e) from an O0 error found after disposition-1;
   - writes nothing, for any other (e) below the cap, and O4 or O5
     continues within the cap.
10. **O7.** Branches (a) and (b) only, and only after the O3b review:
    fresh activation for H under the reviewed H v2 runtime envelope, then
    `successor-1`. The successor caller appends
    `w5r-attempt-2-terminal.json` (section 3.4).
11. **O8.** Independent review of attempt 2's terminal observation and
    evidence. In D2, this includes the launcher's export record. The
    reviewer issues `w5r-attempt-2-review.json` (section 7.4.3), except for
    an attempt with no evidence manifest, which gets no ledger record
    (section 7.4.3, R6b ruling F3).
12. **O9.** The operator appends `w5r-attempt-2-disposition-1.json`,
    recording attempt 2's reviewed outcome and label (sections 7.4.4 and
    7.5).

**Restarts.** A code change forced at O1 to O5, or at O6 before the
decision is written, restarts the sequence at O1 on a new H. Diagnostics
already run on a superseded H do not count toward the two the review
needs, but they do count toward the cap of four. So a restart after two
diagnostics leaves room for exactly one more complete pair, and a second
such restart leaves none: the result is then branch (e) at the cap, and
the maintainer decides. Once the decision is written, nothing restarts
(section 7.6). A code change needed at O7 or later goes to the
maintainer, and so does an O0 error found at O7 or later (section 6).

**Restart after W5REC-R11.** R11 is a code change forced at O3, by the
section 8.3 NATIVE10-C finding, so O1 to O3 restart on R11's new H:

- **O1** is regenerated, with these artifacts:
  - the carry-forward report and its `item_7_check_sha256`;
  - the census and role-map re-derive report;
  - the diagnostic envelope;
  - the NATIVE10-C generated-cohort envelope, whose `diagnostic_program`
    changes (Appendix K);
  - the launcher revision that pins COMMIT and TREE.
- **O2** reviews the new H.
- **O3** runs its legs again in the order A, C, B on the new H, because
  every NATIVE10 record must be on H.

The refused NATIVE10-C run does not count toward the cap of four. That
cap counts diagnostic records in the sealed cohort's recovery ledger
(section 5.4). NATIVE10-C records only in fresh generated ledgers, and the
rerun uses new fresh generated ledgers. The ledgers of the refused run are
retained as evidence and not reused.

**Restart after W5REC-R12.** R12 is a code change at O3, forced by the
section 8.3 finding on H `b9caf7d9`, so O1 to O3 restart on W5REC-R12's
new H:

- **O1** is regenerated on the new H, with the same artifacts as after R11: the
  carry-forward report and its `item_7_check_sha256`, the census and
  role-map re-derive report, the diagnostic envelope, the NATIVE10-C
  generated-cohort envelope (its `diagnostic_program` changes, Appendix
  K.9) and the launcher revision that pins COMMIT and TREE.
- **O2** reviews the new H.
- **O3** runs its legs again in the order A, C, B on the new H.

The incomplete NATIVE10-C run on `b9caf7d9` does not count toward the cap
of four, for the reason given after R11. Its ledgers are retained as
evidence and not reused.

**Restart after W5REC-R13.** R13 is a code change at O3, forced by the
section 8.3 finding on H `11cb31e6`, so O1 to O3 restart on W5REC-R13's
new H:

- **O1** is regenerated on the new H, with the same artifacts as after R12:
  the carry-forward report and its `item_7_check_sha256`, the census and
  role-map re-derive report, the diagnostic envelope, the NATIVE10-C
  generated-cohort envelope (its `diagnostic_program` and both capsule
  manifests change, Appendix K.13) and the launcher revision that pins
  COMMIT and TREE.
- **O2** reviews the new H.
- **O3** runs its legs again in the order A, C, B on the new H.

The incomplete NATIVE10-C run on `11cb31e6` does not count toward the cap
of four, for the reason given after R11. Its ledgers are retained as
evidence and not reused.

## 10. Falsifiers

This spec is wrong if any of the following holds. Each item says how it is
detected and who detects it.

- **"Exactly one" or "every public binding" was the reviewed floor.** The
  pinned runtime review or the cohort custody records adopted it.
  Detection: the section 7.1 reviewer reads those records, and the result
  is branch (e).
- **Attempt 1's terminal was not produced by the frozen code.**
  Detection: the custodian's O0 provenance record. The recomputed plan
  identity differs from `report.plan_sha256`, the file name or the
  approval pin, or the run record names other image or wheel digests. The
  integrity path applies.
- **A journal copy of attempt 1 survives.** The O0 launcher record is then
  wrong. Detection: the custodian's run-record check, and any later
  finding, which leads to branch (d) or a re-witness decision.
- **Attempt 1 exposed a score, rank or metric.** Detection: the
  custodian's mechanical exposure scan; the reviewer sees only the
  sanitized counts.
- **Measurements are not deterministic.** Detection: the two diagnostics
  disagree on any `P_old` clause, condition count, disclosure count,
  `request_caps_passed` or `measurement_sha256`, which is branch (e).
- **Split measurement differs from the guest's.** Detection: the R5a
  equality test, NATIVE10-B's drift gate, or attempt 2's gate (`T10`).
- **The diagnostic can rank by fusion or leaks.** A process holds both
  vector kinds, or the output reveals golds or case content. Detection:
  the rendered container mounts, which the envelope review checks against
  section 5.1; O2's review of the controller's engine calls (section
  5.6); the R5a static, AST and output scans; and the NATIVE10-C review.
- **The measurement guest exercises its native or lexical capability, or
  holds more than section 5.1 allows.** Examples are a gold, a writable
  publication or a lexical query privilege that the envelope did not
  disclose. Detection: the envelope review of P's grants (section 5.1);
  and the host's schema, type and range validation of P's only output.
- **P uses `measurement_sha256` as a covert channel.** It is the one
  output field that the host cannot recompute. Detection, after the fact:
  attempt 2's `T10` gate, which recomputes the digest in the rank guest.
  Prevention rests on the O2 review of P's digest computation (sections
  5.3 and 5.6).
- **The floor journal's pair binding is wrong.** The host checks only that
  the journal and its `prepared` event agree, because no commitment
  carries a pair digest (section 3.3). Detection: none on the host;
  the residual is disclosed, and the floor names rest on the detailed
  evaluation and, for attempt 2, the `T10` gate.
- **An inserted launch statement does more than the allowance permits.**
  Detection: the checker's item 6 allow-list (section 3.1), R8's failing
  cases, and the O2 reproduction of item 6.
- **The rank guest runs treatment code outside item 5's views**, for
  example code loaded dynamically. Detection: the H census and the
  role-source map review at O2.
- **W4 or W2 reach changed code dynamically.** Detection: the checker's
  item 4(d) scan, and the custodian's W4 entry attestation.
- **A rule change other than the diagnosed one alters this cohort's
  result.** Detection: the reviewer's ruling attribution and the
  attribution of each correction to a defect code (sections 4.2, 7.1 and
  7.2).
- **A frozen lexical plan that the comparator refuses reaches
  preflight.** Section 4.1 would then be wrong to retire `F4`. Detection:
  R2's stage-`evaluator` test, and the item 5 carry-forward check. That
  check keeps `retrieval_w5_matched_inputs.py` and
  `retrieval_lexical_comparator.py` byte-identical, because T reaches them
  (`retrieval_w5_matched_baselines.py:23`;
  `retrieval_w5_matched_inputs.py:13`).
  A plan that the comparator accepts but whose terms the PostgreSQL text
  configuration drops is a disclosed residual. It surfaces only at
  execution, as `empty_lexical_tsquery`, on a path that this spec does not
  change (section 4.1).
- **A fusion projection gap is a protocol technical fault, not an
  ineligible file.** Under the B1 ruling it raises no condition, so it
  cannot enter `C` (section 4.2). Detection: the section 5.3 disclosure,
  which the rank-blind review records. Treating such files as technical
  would need a new ruling and a new design decision, not a change made in
  an R phase.
- **A zero-entry file that fusion measures is a protocol technical
  fault.** Under the `T6` ruling it raises no condition, so it cannot enter
  `C`, and a zero-entry file can move `P_old` toward a successor (section
  4.2). Detection: the section 5.3 zero-entry disclosure, which the
  rank-blind review records and reads against every `P_old`/`C`
  difference. Treating such files as technical would need a new ruling,
  not a change made in an R phase.
- **The inventory amendment admits a change outside the added `files`
  entries and cohort records,** apart from the one recorded ADR 0245
  member of `tools-ci.python_retention`, or lets an entry or record that
  INV2 or INV3 added differ from its INV4 content. Detection: R8's
  failing cases, and the O2 reviewer's own `jq` reproduction of item 4(c).
- **An ADR 0245 path is in a W2, W4 or W5 closure,** or the allowance
  admits a path, status or content that ADR 0245 does not record.
  Detection: R8's item 4(c) table check and item 4(e), R8's failing cases,
  and the O2 reproduction. If W4's sealed readback recomputes
  `context_candidate_source_files()`, the 4(b) attestation shows it, and
  O2 reviews the `tools/ci` paths as W4 changes.
- **The decision binds an H other than the one both diagnostics ran on,**
  or a review rests on a pair from a superseded H. Detection: R4c's
  decision-to-review `head` rule, R5b's diagnostic-H checks (section
  7.4.5), and the section 7.6 precheck.
- **Attempt 2's label does not follow from its reviewed outcome,** or an
  outcome is kept against the decision's branch. Detection: R4c's O8 and
  O9 rules, and R6's checks against the parsed attempt 2 terminal
  (sections 7.4.3 to 7.4.5).

- **An observation built from a copied terminal keeps a floor or a
  complete ranking** (ruling H1). Detection: the R6b copied-terminal unit
  tests and the O8 writer, which compares O8 with the attempt 2 terminal;
  the custodian at O8.
- **A spent attempt exits outside the grade path without an observation**
  (R4a rulings). Detection: the R6b caller tests (every spent path raises
  `RankTerminalObserved` or carries a `w5_rank_terminal_unobserved` note
  naming the failed publication); the custodian finds an attempt with a
  spent slot and an empty outbox.

## Appendix A. Review dispositions

The independent review of DESIGN1 ("W5-RECOVERY-DESIGN FAIL", disposition
reject) raised 21 findings. Prompter rulings A to G of DESIGN2 settled the
disputed facts.

Phase names in Appendices A and B are those of the DESIGN2 revision. The
R0 amendment renamed R4 to R4a, moved R6's validators into a new R4b, and
split R5 into R5a (measurement) and R5b (orchestration). R1, R2, R3a, R3b
and R6 to R8 keep their names. Row 14 was corrected by the R0 amendment
(Appendix C, N3).

| # | Finding (short) | Disposition | Where |
|---|---|---|---|
| 1 | Journal "lost at teardown" does not hold on the operational path | Fixed per ruling A. D1 and D2 are described. Attempt 1 ran under D2, whose launcher exported only the terminal and removed the supervisor. Persistence is required in D1, D2 and G, and the launcher must export the evidence root. O0 verifies the launcher run record. The review's proposal to list `<roles_root>/shared-attempt/ranking/` applies only to D1, which attempt 1 did not use. | §0, §1, §3.3, §6; ADR Context and Decision 1 |
| 2 | Branch (b) precedence exception has no protocol basis | Fixed per ruling B. The exception is removed, and attempt 1 stays `incomplete_technical` in every branch. A common technical defect is named. (b) allows one same-cohort successor whose expected witnessed outcome is `inconclusive_floor`. The F names are disclosed. Folding (b) into (c) is rejected, per the ruling. | §7.2; ADR Decision 4 |
| 3 | Fingerprint check does not cover rank or grade wiring | Fixed per ruling C. Item 6 bounds `roles.rank` and `roles.grade` with an enumerated, AST-bounded path table. The grading handoff and grade modules stay byte-identical. The pin changes are stated. | §8.1 item 6; ADR Decision 5 |
| 4 | F3/F4/T1/T3 not computable from `(pair, fit)` | Fixed. A reachability detail is recomputed by the floor module. It must agree with the frozen booleans, and disagreement is `T9`. | §4.3 |
| 5 | Second `classify_preflight` caller at `w5_native_rank_worker.py:109` | Fixed. The predicate becomes "not `READY`". The technical partial path, including `T7`, is specified: it closes as a `technical_failure` terminal v2. | §3.1, §4.2, R1 |
| 6 | Successor drift check has no place to run | Fixed. A gate before slot 1 compares the measurement digest with the approved plan's `expected_measurement_sha256` (schema v5). | §3.1, §4.4, §7.6 |
| 7 | Diagnostic not pinned to attempt 1's runtime | Fixed. The byte-identical pins are listed, and the custodian checks run-independent identities. Superseded for `publication_inputs` by R5b ruling 1: the record discloses and binds the digests, and no custodian comparison remains (Appendix G). | §5.2 |
| 8 | Ledger state-machine gaps | Fixed. Preconditions on O0 and disposition-1, refusal after a decision, a cap of 4 diagnostics and 3 reviews, latest-review supersession, and a precheck naming the latest review. | §5.4, §7.6 |
| 9 | New ledger and outbox members collide with census checks | Fixed. A separate recovery ledger with `w5r-*` names. The reservation ledger holds slots only. The qualification census is unchanged and tested. Each attempt gets a fresh outbox. | §0, §3.4, R4 |
| 10 | No branch for a residual journal that fails the checks | Fixed. Branch (d), the integrity path, with restoration under protocol lines 135-136. | §7.2 |
| 11 | No-exposure argument overstated | Fixed per ruling D. Tokenizer-only measurement is unavailable, with the reason given. Full embedding is split into document-only and query-only worker runs and verifier containers, so no process holds both vector kinds and no fusion rank can be formed. The measurement guest's residual native and lexical capability is disclosed and bounded (Appendix B, F1). The query encoding is disclosed, and the diagnostic shares no catalog or retirement scope with any attempt. | §5.1, §5.2, §5.5 |
| 12 | Falsifiers not checkable | Fixed. Every falsifier has a detection method and an owner: plan-identity recomputation, a custodian scan, a dynamic-reach scan, and a clause-by-clause determinism comparison. | §6, §10 |
| 13 | Carry-forward gaps | Fixed. The protocol file is byte-identical, the checker's digest is recorded and independently recomputed, independent reproduction of items 1, 2, 3, 4(c), 6 and 7 is required, `W4_ENTRIES` is all `retrieval_evaluation*` modules plus a custodian attestation, the 4(b) readback is attested, and a 4(d) scan is added. | §8.1 items 3-4 |
| 14 | Phases and operator steps incomplete | Fixed per ruling E. R2 covers all five v1 readers: two change (`w5_generated_rank_interrupt_probe.py:93` and `w5_heldout_qualification_owner.py:211`), and three stay unchanged and tested (`w5_native_rank_exit_witness.py:48`, `retrieval_w5_matched_grading_handoff.py:42` and `w5_generated_grade_predecessor.py:46`). R3 is split into R3a and R3b. O0 has no R dependence. Disposition-1 is an operator step. A forced code change restarts at O1. | §9 |
| 15 | T6 cites the wrong lines; collateral rule changes | Fixed. T6 cites lines 151-152. The review must attribute every `P_old`/`C` difference to a ruling. | §4.2, §7.1 |
| 16 | W2 release row contradicts the split-head outcome | Fixed per ruling F. W2 and W4 are accepted on `43d6659c` and carried forward only if the check passes. | release readiness W2 and W4 rows |
| 17 | W5 release row omits branches and presents statements as evidence | Fixed per ruling F. Branches (a) to (e) are listed, and the prompter's statements are phrased as recorded custodian evidence held privately. | release readiness W5 row |
| 18 | Retained journal copy has no retention or opening policy; privileged writable bind | Fixed. A retention and opening policy, with no destruction absent a maintainer decision citing protocol lines 136-137 and 222. The G bind is accepted with an exact post-teardown census. | §3.3 |
| 19 | ADR should cite what the witness verified | Fixed. `:31-50` are listed, and the two sources of `w5_native_rank_report` are explained. | §1; ADR Context |
| 20 | Labeling and custody of `evaluator.tar` | Fixed per ruling G. Attempt 1 and attempt 2 labels; a complete admissible attempt 2 is the protocol primary. `grade.tar` is unreadable by the rank guest but co-located host-side, so the diagnostic uses a separate custody directory with single-member extraction. | §0, §5.2, §7.5 |
| 21 | Wrong `source_digests` citation | Fixed. The citation is `retrieval_evaluation_source_closure.py:90`, with an explicit import. | §8.1 item 3 |

## Appendix B. DESIGN2 work-review dispositions

The independent work review of the DESIGN2 revision raised nine advisory
findings. Each was checked against `tools/` at `43d6659c` and accepted.
The closeout amended the spec and ADR as shown. Phase names here are the
DESIGN2 names; Appendix A's note maps them to the R0 names. Row F8's
import bound was later made precise by the R0 amendment (Appendix C, M2).

| # | Finding (short) | Disposition | Where |
|---|---|---|---|
| F1 | The no-ranking claim was overstated for the native and lexical arms, and P decoded cases on the host | Amended. The claim is limited to the fusion arm. Case decoding moves into a one-use measurement guest P with read-only publications, a limited PostgreSQL login (made precise by the R0 amendment as a read-only, non-limited lexical role; Appendix C, L3), no network and no response mount. The host controller decodes no case row, so `w5_heldout_study_inputs.py:92` holds. P's residual native and lexical capability is stated, bounded and disclosed in the envelope review. | §5.1, §5.5, §5.6, §9 O2, §10; ADR Decision 3 |
| F2 | F6, F7 and part of F9 cannot be witnessed as floors in the rank guest | Amended. The request census and caps (`exact.py:133`, `check_request_caps`) refuse such a cohort before any journal exists. The diagnostic reports `request_caps_passed`. `F6`, `F7` or a failed cap check is a reproduction failure (branch (e)), and branch (b) never rests on `F6` or `F7`. | §4.1, §5.1, §5.3, §5.4, §7.2 |
| F3 | The item 6 AST bound did not reach inside the changed functions | Amended. The comparison is statement by statement inside each allowed function, recursing into compound statements, against pinned per-function allowances. Nested `rank()` and `current()` are compared whole. R8 adds failing cases for `rank()`, the runtime-opening block, `__init__` and `bind_worker_ranking_runtime`. | §8.1 item 6, R8 |
| F4 | The `publication_inputs` bound contradicted the phases, and the publication-program freeze was not enforced | Amended. New item 7 states the exact members allowed to differ. It requires the 11 `PUBLICATION_PROGRAM` files and the non-map `OPERATIONAL_DATA` members to be byte-identical, and it removes those files from the 4(c) allow-list. | §5.2, §8.1 items 4(c) and 7, R8 |
| F5 | The test-file scope contradicted itself | Amended. `w5` test modules under `src/test/unit/python/tools/` and `src/test/int/python/tools/` are allowed. `src/test/support` and `src/test/fixtures` stay byte-identical, and the spec says where new fixtures live. | §8.1 items 2 and 4(c), §8.2; ADR Scope |
| F6 | The ledger state machine conflicted with the decision tree | Amended. Terminal dispositions are defined. Branch (e) below the cap writes no disposition, and branch (c) ends this ADR's state machine. O6 is aligned. | §5.4, §7.2, §9 O6 |
| F7 | The R1 `T7` test text contradicted section 3.1 | Amended. A `T7` fit passes the worker predicate and closes as a `technical_failure` terminal v2. | §3.1, R1, Appendix A row 5 |
| F8 | The floor-module import bound was too narrow, with an import-cycle risk | Amended. The bound is the intersection of the rank, grade and owner key sets and both item 5 closures. The module imports nothing that reaches `attempt.py`, and it takes the readiness and postgres objects as parameters. | §8.1 item 6, R8 |
| F9 | Carry-forward self-certification was only partly mitigated | Amended. The O2 reviewer recomputes the checker digest from H and reproduces items 1, 2, 3, 4(c), 6 and 7 without the checker. The spec says why 4(a), 4(b), 4(d) and 5 rest on it. | §8.1, §9 O2 |

## Appendix C. Review-2 dispositions (R0 amendment)

The second independent review of ADR 0244 and this spec, at the DESIGN2
revision, passed ("W5-RECOVERY-DESIGN PASS"). It raised 22 non-blocking
findings, each with a fix point that had to be written into the design
before implementation. Phase CLOE-RC010-W5REC-R0 (docs only) wrote each
one as follows. Finding labels are the review's own; "F4" and "F5" here
are unrelated to Appendix B's F rows. The R0 plan review's advisory
findings are folded into the same places: the allow-list for inserted
launch statements, the restart boundary and cap arithmetic, the
superseding-record chain, census paths and the pair-digest residual, the
controller's engine calls, the Appendix B phase note, after-the-fact
detection of the digest channel, and the capture-readback answer.

| Finding | Fix | Where |
|---|---|---|
| M1 | The gate is one guarded `run_next` loop: the `while` becomes the body of one `if` with no `else`. Inserted statements bind only a closed name set, call only the floor module, assign no attribute or subscript, and never rebind `rank`, `current`, `attempt` or the launch state. `T10` is evaluated whenever the detailed evaluation runs and an expected digest is present. The unchanged `:269` closes a gated attempt. The replaced cleanup override in the `finally` applies the `inadmissible` precedence from the journal on the exception path. | §3.1 (launch allowance), §4.1, §8.1 item 6, R2, R8; ADR Decision 1 |
| M2 | The intersection applies to `tools/` imports only. A `src/main/python` import must already be in both T closures. Every import node counts, including function-level and `TYPE_CHECKING` imports, with no exemption. | §8.1 item 6, R1, R8; ADR Decision 5 |
| M3 | The controller never opens, mounts, lists, copies, exports or inspects a response directory. Each response is a one-use volume attached only to W_x and then V_x. The controller relays only R_D, R_Q and the V outputs. O2 checks the controller's engine calls. | §5.1, §5.6, R5b, §9 O2, §10; ADR Decision 3 |
| M4 | The census and role map are committed in R, re-derived from frozen H and compared at O1, re-derived again and reviewed at O2 with the envelopes, and never rewritten. O3 runs under exactly those envelopes. A mismatch restarts at O1. | §8.3, §9 O1-O3; ADR Decision 5 |
| M5 | R4 is renamed R4a. The validators move from R6 into a new R4b. R5 is split into R5a (measurement) and R5b (orchestration). Cross-references are renumbered, and Appendices A and B carry a mapping note. | §9, §3.4, §5, §8.2, §8.3, Appendices A and B; ADR Status and Decision 6; readiness W5 row |
| M6 | O0 runs after R4b and before O4. Each record is validated against its §6 shape before the exclusive-create write. Up to three append-only superseding records per kind are allowed before disposition-1. An O0 error after disposition-1 goes to the maintainer at once, and O6 records a terminal disposition below the cap for a review whose (e) cause is `o0_error_after_disposition_1`. An O0 error after the decision also goes to the maintainer, and `successor-1` is not launched if it has not yet run. | §6, §5.4, §7.1, §7.2, §9 O0 and restarts, R4b, R5b; ADR Decision 4 |
| M7 | The decision binds H's commit and tree, which must equal both diagnostics' H. The successor precheck requires the same H in the reviewed envelope and the running checkout. A code change at O1-O5, or at O6 before the decision, restarts at O1. After the decision, it goes to the maintainer. The cap arithmetic is stated. | §7.3, §7.6, §9 (restarts), R4b, R6; ADR Decision 4 and Consequences; readiness W5 row |
| N1 | The v2 locals are initialized by one statement inserted immediately before the outer `try` at `:224`. The initializer at `:221` is unchanged. | §3.1 (launch allowance), §8.1 item 6, R2 |
| N2 | A generated diagnostic uses fresh generated reservation and recovery ledgers, holding a generated `primary-<Pg>`, O0 records and disposition-1, written through R4b's validating writer. There is no bypass of the preconditions. R7's wiring uses R4b's builder. | §5.4, §8.3, R4b, R5b, R7 |
| N3 | Appendix A row 14 now says R2 changes two readers and keeps three unchanged, and names them. | Appendix A row 14 |
| L1 | The primary caller refuses the qualification cohort, qualification homes and, now, this cohort, and it writes no ledger record. Generated qualification runs through G. R4a tests the census after a G floor run. | §3.4, R4a |
| L2 | Evaluation, cases and grading digests are checked against the commitment. The journal's pair digest must equal the `prepared` event's, disclosed as internally consistent only. The chain is checked without `expected_events`, and each event field by field. The census lists the two directories and every file by path. | §3.3, R3a, R3b, §10 |
| L3 | Admission reads only configuration. P's only lexical-projection read is the capture readback, which reads bodies, not only counts. P's login is therefore a read-only non-limited lexical role. P reads no vector value and never calls `MatchedPostgres.query`. | §5.1, §5.6, R5b; ADR Decision 3 |
| L4 | Scan patterns come only from evaluator-side public relative paths. The gold class is dropped, because the path class covers it. O0 reads no gold and never opens `grade.tar`. A non-zero class means no disposition-1, and the maintainer decides. | §6; ADR Decision 4 |
| L5 | R6 adds `run_w5_heldout_successor` to `PROGRAM_ENTRIES`. Item 7 also runs H's own `read_publication_program` and bounds the difference to that one entry and allow-listed extra members. | §5.2, §8.1 item 7, R6, R8 |
| L6 | NATIVE10-A runs `run_w5_generated_qualification.py` under G and D2. NATIVE10-C's cohort has an empty condition set. The successor caller's lack of a native run is a disclosed residual with three covers. O1 produces the launcher revision that O2 reviews. | §8.3, §9 O1-O3; ADR Decision 5 |
| L7 | Each correction in H is attributed to a defect code under protocol lines 133-134. That includes the `inadmissible`-first reorder (protocol lines 246-249) under `host_rank_terminal_unwitnessed`, and branch (b)'s inert-rule showing. | §7.2; ADR Decision 4 |
| L8 | ADR Context item 6 is corrected. Only `ranking_complete` yields rank-exit evidence or reaches grade. Two qualification readers accept failure statuses. No reader accepts `inconclusive_floor`. | ADR Context item 6 |
| L9 | R3a names the owner-key edits to `w5_heldout_native_owner.py` and `w5_docker_native_study.py`, and item 6's owner list includes them. | R3a, §8.1 item 6 |
| L10 | R_D and R_Q share representation, publication and profile identities, and each has its own `input_identity`. P's outputs have closed ranges, saturating counts, strict booleans, closed keys and consistent cross-sums. The controller writes the W_Q attempt-id digest. The `measurement_sha256` channel is disclosed as detected after the fact. | §5.1, §5.3, §5.6, R5a, §10; ADR Decision 3 |
| F4 | ADR Decision 4 now says the F names are disclosed in (b) and (c). | ADR Decision 4 |
| F5 | The readiness W5 row now says that, in (e), a further diagnostic or review may run below the cap, and the maintainer decides at the cap. | readiness W5 row |

**Closeout corrections.** The R0 work review raised five advisory findings
against the amendment itself. Each was accepted and written in at
closeout:

- §5.4's disposition list and R5b's tests now include the O0-error
  exception that §6, §7.2 and §9 O6 already stated. The review names the
  (e) cause (§7.1). An O0 error found after the decision has a stated
  route (§6, §9 restarts). Appendix B's F6 row is historical and predates
  the O0-error exception.
- On the exception path the replaced cleanup override applies mapping
  steps 1 and 2 from the journal, so an `inadmissible` postflight is no
  longer reported as `technical_failure` (§3.1 launch allowance item 5,
  R2 tests; ADR Decision 1).
- The replaced mapping may call `sum`, and step 5 checks the 64 plus 8
  counts with it (§3.1, R2).
- `T10` is evaluated whenever the detailed evaluation runs, not whenever
  an expected digest is present (§3.1, §4.1, row M1; ADR Decision 1).
- ADR Decision 4 (e) now says "a further diagnostic or review", matching
  §5.4, §7.2 and the readiness W5 row.

## Appendix D. R1 stop and prompter rulings (R0B amendment)

**The stop.** Implementation phase R1 (floor classifier) stopped before
it changed anything, because the spec could not be implemented as written.
It reported two blockers and four non-blocking points, and asked for
rulings instead of inventing a rule. The CLOE v0.1.0 prompter ruled on all
six on 2026-12-15. Phase CLOE-RC010-W5REC-R0B (docs only) wrote each ruling
into this spec and ADR 0244 as shown below. It changed nothing under
`tools/` or `src/`. R0B left one point open, `T6`, and held R1 on it. The
prompter ruled on that point on 2026-12-15 as well (row T6). Phase
CLOE-RC010-W5REC-R1B wrote that ruling in, lifted the hold, and then
implemented R1 in the same change.

The stop report cites spec line numbers from commit `bdaf703e`: line 422
for `T8` and lines 1150-1156 for the item 4(c) inventory bullet. Later
revisions moved that text, and both blockers still held on the text that
R0B amended. This appendix therefore cites sections, not line numbers.

| Item | R1 finding | Ruling | Applied |
|---|---|---|---|
| B1 | `T8` cannot be evaluated. Its exclusion test needs the declared preparation exclusions, but neither evaluation receives them. `FitObservation` has no field for them, and item 6 freezes it. `exact.py` gives every input file an empty token list, so an excluded file looks the same as a projection gap. | Verbatim: "option (iii). The protocol requires "at most one" eligible lexical entry per file, so a zero-entry file is permitted by the protocol and is neither a floor nor a technical condition in the rank run. T8 is removed from the run-time classifier (quick and detailed checks) and becomes a diagnostic-only disclosure in R5: the diagnostic reports the count of zero-entry files visible to fusion but absent from the lexical projection, alongside the count covered by declared preparation exclusions. Rationale: no new protocol-unbacked technical rule may change the outcome; FitObservation and exact.py stay frozen." R0B applies it to `T8`. It kept `T6` and held R1 on that point; row T6 settles it. | §4.1 (row removed, name retired), §4.2 (at-most-one and binding-spread bullets), §5.3 (disclosure, join, closed ranges), §7.1, R1 and R5a tests, §10; ADR Decision 2 and "would be wrong if" |
| B2 | The item 4(c) inventory rule contradicts `validate_cohorts`. Every new eligible file must be in a cohort record, but the rule kept `cohorts` identical. | The narrow amendment is accepted. The inventory may gain new cohort records whose members are all newly added, allow-listed paths. Every existing cohort record and every other top-level field stays byte-identical. The R8 carry-forward check enforces exactly this. | §8.1 item 4(c), R1 code, R8 tests, §10; ADR Decision 5 |
| N1 | `F4` cannot occur. An invalid query raises `ValueError` during validation, before `empty_lexical_tsquery` can be produced, so the spec's account of `F4` does not match the code. | Document the actual code path. Record the stage where an invalid lexical query surfaces, and classify it under that stage's existing technical rule. Keep `F4` only if a reachable path exists; otherwise remove it and say why. | §4.1 (the account of the code path; `F4` retired, and every immediate refusal is `T3`), §4.3, §5.3, R1 and R2 tests, §10; ADR Decision 2 |
| N2 | The boolean-level `T7` test matches `id(fit)` only, while the detailed test also matches the plan digest. | Accepted as stricter but harmless. Document it and test it. | §3.1 (never less severe), §4.2 (partial-generation bullet, with the stage), R1 and R2 tests |
| N3 | The floor module must take `FitObservation` as a parameter, because importing it would create a cycle. | Accepted. | §3.1 (read allow-list), §8.1 item 6 (`attempt.py` and floor rows), R1 code, R8 tests |
| N4 | The test that the terminal names `T7` depends on R2. | Accepted. R1 tests up to the journal close with 72 `unstarted` rows. | §3.1 (second-caller bullets), R1 and R2 tests |
| T6 | Raised by R0B: the B1 ruling calls a zero-entry file "neither a floor nor a technical condition", but `T6` is a technical condition on zero-entry files that fusion measures. R1 was held on it. | Verbatim: "T6 is also removed from the run-time classifier. Protocol lines 28-33 allow "at most one" eligible lexical entry per file, so zero is allowed; lines 145-152 require captured-text equality between native and PostgreSQL and fusion-component readiness, not per-file lexical coverage. A file that fusion measures but that has zero lexical entries is a diagnostic disclosure count (reported with the zero-entry/no-fit-record count), not a floor or technical condition. Same principle as B1: no protocol-unbacked rule may change the outcome." R1B applies it and lifts the R1 hold. | §4.1 (row removed, name retired), §4.2 (at-most-one and "No collateral effect" bullets), §5.3 (zero-entry disclosure and cross-sum), §7.1, R1 and R5a tests, §10; spec header; ADR Status, Decision 2 and "would be wrong if" |

**What N1 found in the code.** A frozen lexical plan that breaks the
protocol's plan rules raises inside `plan_lexical_comparator`, which
`load_matched_input` calls at `retrieval_w5_matched_launch.py:227` while
the launch stage is `evaluator`. The run ends as a `technical_failure`
terminal v2 with empty `technical_conditions`. That is the existing rule
for that stage, so no new name is needed. Admission's immediate envelopes
carry only privacy, binding-exclusion and unresolved-binding codes, none of
which is a plan rule. No reachable path therefore yields `F4`, and it is
retired. Section 4.1 gives the citations, and the residual for plans that
the comparator accepts but the text configuration empties.

**How B1's wording is read, and the open point (resolved by row T6).**
This paragraph and the next record R0B's reading as it stood before the
`T6` ruling. The ruling describes
the disclosed files as "zero-entry files visible to fusion but absent from
the lexical projection". B1 concerns `T8`, whose files have at least one
lexical entry and no fit document record, so they are visible to the
lexical projection and absent from fusion. The ruling's second count, the
files that declared preparation exclusions cover, makes sense only for
files absent from fusion, because a preparation exclusion removes a file
from the fit, not from the lexical projection. R0B therefore applies the
ruling to the `T8` population and reads "zero-entry" as zero fit document
records.

Read literally, the wording instead describes `T6`'s population: zero
lexical entries and at least one fit document record. The ruling's
rationale also says that "a zero-entry file ... is neither a floor nor a
technical condition in the rank run", which directly contradicts `T6`
(section 4.2, at-most-one bullet). The ruling neither names nor removes
`T6`, so R0B keeps it. That is a second interpretive choice that this
docs phase cannot settle. Either reading's count is disclosed. The literal
population is the 3×2 table's cell for 0 lexical entries with fit document
records, which is also `T6`'s count, and the `T8` population is the new
`gap` count (section 5.3).

**R1 resumption.** R0B held R1 until the prompter ruled on whether `T6`
stays. The `T6` ruling removes it, on the B1 principle that no
protocol-unbacked rule may change the outcome. Both readings of B1 now
agree: no zero-entry file and no gap file raises a condition, and each
population is disclosed. The literal population is
`zero_entry_measured`, and the `T8` population is `gap` (section 5.3).
Phase CLOE-RC010-W5REC-R1B removed `T6` first and then implemented R1 on
the amended text.

**R1B plan-review findings folded in.** The R1B plan review raised eight
advisory findings. The ones that touch this spec were accepted and written
in:

- the evaluation order, the `null` digest on a `T0` key mismatch, and the
  boolean-level early return at `T0` and `T2` are now normative (section
  4.1);
- the readiness binding through `observations(pair)`, the private
  `_git_identity` field that the native detail reads, the envelope field
  that carries each `T3` code, and the fail-closed rule for an unknown code
  (section 4.3);
- the reachability entry form and the digest encoding (section 4.4);
- the attribution of zero-entry `P_old`/`C` differences to the
  at-most-one and `T6` rulings (sections 4.2 and 7.1).

The others bound how R1 verifies its own change; they are recorded in the
R1B commit message.

**Closeout corrections.** The R0B work review raised three advisory
findings, each accepted: the B1 ruling is quoted verbatim above and R1 is
held on the `T6` point; the section 5.3 join now covers exclusions recorded
before admission, which carry no admitted pair; and section 4.1 cites the
`ExclusionReason` enum as the source of `T3`'s binding-exclusion codes.

**Plan-review findings folded in.** The R0B plan review raised five
advisory findings. Each was accepted and written in:

- the second B1 reading (`T6`) is flagged above, and its count is named;
- the join from an exclusion to a file, and its closed behaviour, are
  defined (section 5.3);
- the N1 falsifier is narrowed to plans that the comparator refuses, and
  the residual for plans that the comparator accepts but the text
  configuration empties is disclosed (sections 4.1 and 10);
- the historical note below names only the rows that use a retired
  condition name;
- the N2 account states the stage (`runtime`) at which a fit bound to
  another plan digest is refused, and the tests assert it (section 4.2,
  R2).

**Historical rows.** Appendix A row 4 is historical, and its `F4` is the
retired condition name. Appendix A row 15 is historical too, and its `T6`
is the condition name that the R1B amendment retired. In Appendices B and C, "F4" is a review-finding
label, not a condition name, and Appendix B row F7 concerns `T7`, which is
not retired. Those rows are unchanged.

## Appendix E. Open items resolved by R0C

Phase CLOE-RC010-W5REC-R0C (docs only, operator-approved by the CLOE
v0.1.0 prompter) amended this spec and ADR 0244 on the checkout at
`dce0577a`. At that checkout R1, R2 and R4b were implemented and INV2 to
INV4 were merged. The phase changed nothing under `tools/` or `src/`, and
it read no sealed or private path. One cross-reference outside the two
files was updated: the W5 row of
[the release readiness spec](cloe-v010-release-readiness.md), which now
lists R4c.

| Item | Finding | Disposition | Resolved in |
|---|---|---|---|
| E1 | The O6 terminal disposition and the O9 disposition had no member name, schema or fields, so R4b's ledger refuses them (`tools/w5_recovery_records.py:8-11`, `tools/w5_recovery_ledger.py:10-11`). The O9 disposition must name a review, and O8 had no record. | Shaped in full. The new records are `w5r-attempt-1-disposition-2.json`, the O8 review `w5r-attempt-2-review.json` and `w5r-attempt-2-disposition-1.json`. Each has fields, chain rules, outcome, exposure and label rules, and validator obligations. The new phase R4c implements them before R5b and R6 write them. The attempt 2 terminal is written for every status. | §3.4, §5.4, §7.4.1-7.4.5, §7.5, §7.6, §9 (R4c, R5b, R6, operator steps O6-O9), §10; ADR Status and Decisions 4 and 6 |
| E2a | R4b's transcription of section 1 (`ATTEMPT_1_RECORD`, `tools/w5_recovery_records.py:53-64`). | **Confirmed, unchanged.** Every table row maps to a disposition-1 value, either a top-level field or the `attempt_record` object. Three things are deliberately not transcribed: the launcher prefix (carried in full by the O0 launcher record), the rehearsal launcher, and the witness's passed checks. No value contradicts the table. The canonical object and its digest are now written in section 1. R4c adds a test that ties the text to the constant. The O5 reviewer checks the launcher prefix. | §1 (ledger transcription), §7.1, §9 (R4c tests) |
| E2b | R4b's comparison `head` flag (`tools/w5_recovery_review.py:46-48`). It has two defects. First, no H value is carried, so the section 7.3 rule that the decision's H equals the diagnostics' H cannot be enforced (`tools/w5_recovery_ledger.py:260-269`). Second, a false flag is accepted only as `diagnostics_disagree` (`w5_recovery_review.py:119-128` and `:154-158`; `w5_recovery_review.unit.test.py:100`), but section 9 says a pair on different H does not count. | **Corrected.** R4c must change four things: (1) add the review `head` field, `{commit, tree}` or `null`, non-null exactly when the comparison's flag is true; (2) require a true flag for `diagnostics_disagree`, and accept two cited diagnostics with a false flag for `fewer_than_two_complete_diagnostics`; (3) require the decision's `head` to equal the latest review's, at write and at load; (4) replace the pinned test at `:100`. R5b ties the review's `head` to the cited diagnostics and to the highest-index diagnostic. | §5.4 (the same H), §7.1, §7.3, §7.4.5, §9 (R4c, R5b), §10 |
| E3 | The 29 paths that INV2 to INV4 changed, and the one added member of `tools-ci.python_retention`, are outside the item 4(c) allow-list and the section 8.2 prohibitions. ADR 0245's last Consequences bullet says R8 fails until this is amended. | **Allowed exactly as ADR 0245 records them:** an enumerated table with each path's status, every path frozen at its INV4 blob, and the one recorded inventory member. A new item 4(e) states what R8 checks to prove that no table path enters a W2, W4 or W5 closure. **No table path is in a closure** under the closure definition that this spec and ADR 0244 already use (see below). So the phase did not stop. | §8.1 (reproduction list, 4(c) inventory exception, ADR 0245 allowance, 4(d), 4(e)), §8.2, §9 (R8 tests, O2), §10; ADR Decision 5, Scope, "would be wrong if" |

**E3: how the closure question was settled.** The paths were enumerated
with `git show --name-status` on `00bab638` (INV2), `aeeafa42` (INV3) and
`54694268` (INV4). Then `git diff --name-status 43d6659c dce0577a`, filtered
by the pre-R0C allow-list, was checked to leave exactly those 29 paths.
The inventory was compared with a JSON diff between `43d6659c` and
`dce0577a`, and per INV commit:

- no `files` entry changed or was removed;
- INV2 changed only `tools-ci.python_retention`, by the one member;
- INV3 only appended;
- INV4 did not touch the inventory.

The closures were computed read-only on the working tree, with the results
that section 8.1, item 4(e) records.

**The reading this rests on, stated for the prompter.** Read literally,
W4's candidate set `context_candidate_source_files()` contains every
`tools/**/*.py`, so it does contain the four `tools/ci` paths. Under that
reading the task's stop rule ("if any of them is in a closure, say so and
stop") would apply. It would equally apply to every R-phase change to
`tools/w5_*.py` and to `retrieval_w5_matched_floor.py`, which ADR 0244
already authorizes. This spec compares that set only outside
`tools/**/*.py` (item 4(b)). ADR 0244 Decision 5 accepts W4's whole-`tools`
difference, subject to the 4(b) attestation, and ADR 0245 decision 9
adopts the same reading for these exact paths. R0C applies that
established reading rather than a new one: under it, no ADR 0245 path is
in a sealed-study closure. If the custodian's 4(b) attestation shows that
W4's sealed readback recomputes that function, the reading no longer
suffices. The `tools/ci` paths are then reviewed at O2 as W4 changes,
with the rest of the whole-`tools` difference. If the prompter rejects
this reading, the INV commits cannot carry forward under this spec, and
the item 4(c) allowance must be withdrawn.

**A wording note on ADR 0245, recorded and not edited.** ADR 0245's
Consequences say that "the inventory changed only by appended `files`
entries and cohort records in INV3". That holds for INV3, as the per-commit
diff shows. The next bullet records the INV2 member addition to an
existing cohort, so the two do not conflict. Read without "in INV3",
though, the first sentence would contradict the second. ADR 0245 is
outside this phase's scope, so it is unchanged. This appendix resolves the
open Consequences bullet that says R8's item 4(c) check fails until ADR
0244 and this spec are amended.

**Plan-review findings folded in.** The R0C plan review raised eleven
advisory findings. Each was accepted:

- F1, the literal W4 reading, is stated above and in item 4(e).
- F2, the ADR 0245 wording, is recorded above.
- F3 limits an (e) terminal disposition to `o0_error_after_disposition_1`,
  `cap_reached`, or review index 3 (section 7.4.2).
- F4 requires O6's `branch` to equal the review's.
- F5 defines what `maintainer_decision_sha256` is a digest of, and bars
  case material.
- F6 makes O8's exposure depend on the observed status, so a lowered
  complete ranking keeps a ranks state.
- F7 ties a kept outcome to the decision's branch, and a kept floor's
  names to the decision's `floor_conditions`.
- F8 is R5b's rule that a review's `head` equals the highest-index
  diagnostic's H.
- F9 gives the launcher-prefix check to the section 7.1 reviewer, because
  the section 6 shapes are frozen.
- F10 is R4c's test that ties the text to `ATTEMPT_1_RECORD`.
- F11 is the readiness W5 row.

**Work-review findings folded in at closeout.** The R0C work review raised
four advisory findings. Each was accepted and amended:

- W1: the 15 `files` entries and four cohort records that INV2 and INV3
  added were bound only by the general addition rules, so a later phase
  could add members to them. They are now frozen at their INV4 contents,
  with an R8 failing case (section 8.1, item 4(c); section 9, R8; section
  10; ADR Decision 5 and "would be wrong if"). At `dce0577a` all of them
  equal their INV4 contents.
- W2: the item 4(c) baseline of artifacts naming a changed path was
  incomplete. It omitted five pre-existing files naming W5 tool modules
  and ten `tools/ci` records naming ADR 0245 paths. The search is now
  scoped to new or changed files, the baseline is recorded, and the check
  does not compare against a fixed set (section 8.1, item 4(c); section 9,
  R8).
- W3: the loader now requires O6's `review` to name the highest-index
  review present, so "no review after O6" is enforced at load too
  (section 7.4.2; section 9, R4c).
- W4: an observed `inconclusive_floor` now records exposure of at least
  `none`, like every other status, and a kept floor requires exposure
  `none` (section 7.4.3).

## Appendix F. R3a gap ruling and R3b amendment

Phase CLOE-RC010-W5REC-R3b (operator-approved by the CLOE v0.1.0
prompter) amended this spec and ADR 0244 on the checkout at `7aa573bd`.
At that checkout R1, R2, R3a, R4b and R4c, the R0C amendment and the ADR
0245 allowances were merged. R5a was being implemented on a sibling branch,
and this phase touched none of its files. The phase read no sealed or
private path.

| Item | Finding | Ruling or disposition | Applied in |
|---|---|---|---|
| F1 | R3a's gap in section 3.3. A guest interrupted after `MatchedJournal` started the event chain but before the journal was written left a partial chain. R3a copied nothing (`tools/w5_rank_evidence_custody.py`; ops doc, journal persistence). | **Prompter ruling (a): the chain is copied.** The supervisor copies every existing event-chain member into the evidence root. The manifest records the journal as absent. Such evidence supports no outcome other than `incomplete_technical` or `inadmissible`. | §3.3 (copy, census, retention, exposure), §7.4.3, §7.4.5 (R6), §9 (R3b); ADR Decision 1; `w5_rank_evidence_custody.py` |
| F2 | R3a needed owner keys that section 8.1, item 6, and section 9 did not name. Its commit `21a1502e` records them: `w5_native_qualification_inner.py` and `w5_native_qualification_owner.py`, which carry the evidence root in G, and the new custody module `w5_rank_evidence_custody.py`. | **Named.** Each is an owner-only key of the role-source map. The stale source-map line cites were dropped, because each re-pin moves them. | §8.1 item 6, §9 (R3a, R3b) |
| F3 | R4c note F2: section 1 and row E2a cited `tools/w5_recovery_records.py:52-63`, but `ATTEMPT_1_RECORD` spans lines 53-64. | **Corrected** to `:53-64`. | §1, Appendix E (E2a) |
| F4 | R4c note F1: the loader cannot tell whether a diagnostic present at load was written before or after the decision (section 7.4.1). | **R5b must refuse, at write time, any diagnostic once the decision, O6 or O9 exists**, and must test that refusal. | §7.4.5 (R5b), §9 (R5b) |

**Readings R3b applied, stated for the prompter.** If the prompter rejects
reading R1, R2, R7 or R8, R3b's floor acceptance or exposure rule must be
re-ruled before R6 relies on it.

- **R1. Floor acceptance happens in two stages.**
  - Before teardown, the owner-side witness checks the exit, terminal
    shape, authority roots, cleanup and the persisted journal digest. It
    records the first failure as `floor_precheck`.
  - After teardown, the host checks the journal and the event chain on
    the copies.
  - Why: `revalidate_event_seal` requires `.lock` to be owned by the
    reading user. In G the supervisor runs as root in a `--privileged`
    container, and the copies are handed to the host user.
  - D1 wires both stages now. Wiring G's acceptance is left to R7.
- **R2. Exposure for a journal-less chain.** The terminal's
  `ranked_slots` is counted from the journal, so it reads 0 when no
  journal exists, even though the chain may hold observed ranks. Without
  parsing the chain, a chain of more than two events raises the bound to
  `ranks_produced_unopened`.
  - This reading goes beyond ruling (a). It only raises the exposure.
  - Section 7.4.3 and R6 bind the exposure lower bound to the exposure
    the host observation records.
- **R3. Exit and cleanup facts are recorded, not raised.** The witness
  records them for every non-complete status. Raising would leave R6 with
  no attempt 2 terminal record. Any of these facts still lowers a floor.
- **R4. Two cases still refuse the copy and leave the root empty.**
  - The terminal names a journal that is absent, because the copy must
    match the terminal's `journal_sha256`.
  - The `events/` directory holds something `MatchedJournal` could not
    have written: a gap, an unknown or non-regular member, a symlink, or
    rows without `.lock`.

  An empty root supports only `incomplete_technical` or `inadmissible`
  (section 3.3), and R3b's tests show it supports neither a floor nor
  `ranking_complete`. If the prompter reads ruling (a) to cover these
  cases too, the custody module must copy such members as listed and let
  the witness lower the outcome.
- **R5. Interim D1 refusal until R4a.** The operational caller accepts a
  returned witness on the copies, then refuses with
  `matched_input:w5_heldout_operational_rank_terminal`. The note it adds
  is `w5_rank_terminal:<observed status>:<manifest digest>:<exposure>`,
  followed by the refusal code when the floor was lowered. A test pins the
  code, so R4a's replacement with the outbox observation and its dedicated
  exit status is a deliberate change.
- **R6. G is unchanged until R7.**
  - A G run with a non-complete v2 terminal now returns the witness record
    through the owner, the inner module and the mailbox, instead of
    raising.
  - The grade stage is never approved, so the unchanged
    `run_w5_generated_qualification.write_result` refuses with
    `terminal_stages`. No TERMINAL or FLOOR-QUALIFIED record is written.
  - The `before_observer` failure point raises from the drive, so it never
    reaches the witness branch.
- **R7. A floor lowered on a rank-bearing journal is exposed.** The host
  parses only a floor journal, and only to test its census and row states.
  If those checks fail, the copies may hold ranks the terminal's 72/0/0
  counts denied.
  - The observation then records `ranks_produced_unopened`, as it does for
    a journal-less chain under reading R2.
  - The host emits only the failing `w5_rank_floor_*` code and no row
    value, so this is not `ranks_opened`.
  - A floor lowered by a pre-teardown fact, or by a check that runs after
    all 72 rows were verified `unstarted`, keeps the terminal-count rule.
    R3b splits the floor checks into `verify_floor_rows` and
    `verify_floor_chain` so that this boundary does not depend on the
    check order.
- **R8. An attempt with no witness still needs an observation.** Under
  ruling (a), a guest interrupted before the journal, or a supervisor that
  raises after copying, leaves a copied chain and no witness. R3b's D1
  seam then only adds a `describe_rank_evidence` note, and reading R2
  never runs.
  - R4a's outbox observation and R6's attempt 2 terminal must still be
    written for such an attempt.
  - Its observed status must be one of the five, and it supports only
    `incomplete_technical` or `inadmissible` (ruling (a)).
  - Its exposure is derived from the copied census without parsing. A
    journal-less chain of more than two events, or a persisted journal
    with no terminal to count its rows, is `ranks_produced_unopened`.
    Otherwise it is `none`.
  - Section 9 records these as R4a and R6 obligations.

**Plan-review findings, dispositioned.**

- **F1 (exposure).** Adopted. Section 7.4.3 and R6 now bind the lower
  bound to the observation's recorded exposure, and reading R2 is put to
  the prompter.
- **F2 (refused copies).** Kept as reading R4 and tested.
- **F3 (supervisor raise path).** Tested.
  - A raising rank role that leaves `.lock` and `NNNNN.json` but no
    journal has its chain copied.
  - The original error is unchanged.
  - The custody readers accept the copy, and `require_persisted_journal`
    refuses it.
  - The forged floor terminal carries a null `journal_sha256`.
- **F4 (G behaviour).** Traced (reading R6) and tested.
  - `read_persisted_rank_evidence` accepts a floor copy and a chain-only
    copy, and refuses a chain-only copy under TERMINAL.
  - `write_result` refuses without the grade stage.
- **F5 (selectors).** Adopted; see R3b's verification record.
- **F6 (doc consistency).** Adopted: the stale cites were dropped, and the
  R5b rule appears in section 7.4.5 too.
- **F7 (D1 seam).** Adopted.
  - The witness is recognised by `strict_json` and its schema.
  - The commitment digest is cross-checked against the caller's offer.
  - The interim code is pinned.

**Work-review findings, dispositioned at closeout.**

- **F1 (exposure on a lowered floor).** Amended in code and spec (reading
  R7; sections 3.3 and 7.4.3). The forged `ranked-row` and `extra-event`
  floors now record `ranks_produced_unopened`. The other forged variants
  still record `none`.
- **F2 (raise path leaves no observation).** Recorded as reading R8 and as
  R4a and R6 obligations (section 7.4.5; section 9). R3b does not
  classify these attempts itself, because the outbox observation and the
  ledger terminal are R4a's and R6's.
- **F3 (optional commitment check).** Amended. `accept_rank_terminal` now
  requires `expected_commitment_sha256`, and a null offer is refused with
  `w5_rank_terminal_commitment`. R7's phase text names the argument.
- **F4 (G pass-through only traced).** Deferred to R7, whose tests now
  include the end-to-end G run (section 9).
- **F5 (verification record).** Accepted. R3b's verification record
  states that both scoped int runs exited non-zero: one on the aggregate
  coverage gate, and one with exit 2 from a sandbox container that
  predates this phase. Their 11 tests passed.

## Appendix G. R5b stop, prompter rulings and the R5b2 amendment

Implementation phase R5b stopped on the checkout at `bbe0867d` without
changing anything. Its closeout is `evidence/RC010-W5REC-R5b-STOP-CLOSEOUT.md`,
which is outside this checkout. On 2026-12-17 the prompter ruled on its
two blockers. Phase CLOE-RC010-W5REC-R5b2, operator-approved by the CLOE
v0.1.0 prompter, amended sections 5.1 to 5.4, 5.6, section 9 item 9 and
ADR 0244, and then implemented the parts of R5b that do not depend on
container orchestration. It used generated data only and read no sealed
or private path. It did not touch R3b's files, which a sibling branch
changes in parallel.

### G.1 The two blockers

1. **R5a ruling 1 could not hold.** It required attempt 1's
   `publication_inputs` pin (`e3d1a711…`; R5a wrote `ba59405e…`, which is
   the envelope file's own digest, see the note after G.2) to equal the
   value recomputed on H. That pin hashes the whole static closure of `PROGRAM_ENTRIES`
   (`tools/w5_heldout_publication_inputs.py:59,92-118`). Two members of
   that closure changed between `43d6659c` and `bbe0867d`:
   `tools/run_w5_heldout_primary.py` and
   `tools/w5_heldout_operational_provisioning.py`. R6 adds a further
   entry, and section 5.2 already said that the pin may differ. The
   custodian check also compared against "attempt 1's approved rank plan",
   which has no counterpart identity.
2. **No allowed path for `input_identity`.** The worker requires the
   admission packet to repeat the request digest and four identities
   (`retrieval_semantic_generator_worker_protocol.py:240-253`). P computes
   them, but the controller may only relay R_D and R_Q as opaque bytes, and
   P's only output was the section 5.3 record.

### G.2 The rulings, verbatim

> **R5b rulings (2026-12-17), after R5b stopped
> (evidence/RC010-W5REC-R5b-STOP-CLOSEOUT.md).**
>
> 1. R5a ruling 1 is WITHDRAWN as written. Literal equality of attempt 1's
>    publication_inputs pin with H's is impossible (two closure members
>    changed since 43d6659c, and R6 adds an entry), and spec 5.2 already
>    says the pin may differ. Replacement: option (b). The section 8.1 item
>    7 checker is the authority for which publication-closure members may
>    differ between 43d6659c and H. The diagnostic record discloses and
>    binds both digests (attempt 1's ba59405e... and H's recomputed value)
>    and the 8.1 item 7 checker's result digest. The 5.2 comparison against
>    "attempt 1's approved rank plan" is removed, since it has no
>    counterpart. Amend spec 5.2 and ADR 0244 accordingly in the same
>    phase. No new O1 step.
> 2. Admission identities: P emits a second output,
>    admission-identities.json, alongside the 5.3 record. Its schema is
>    closed and digest-only: request_sha256 and the four worker identities
>    (input_identity, representation_report_identity and the other two the
>    worker protocol requires), each 64 lowercase hex, no other field. The
>    controller still never parses R_D or R_Q: it validates the identities
>    file's shape and checks that request_sha256 equals sha256 of the
>    opaque R_x bytes (hashing is not parsing). It then builds the
>    admission packet from those values. A wrong value fails closed at the
>    frozen worker's equality check (worker_protocol.py:240-253). Amend
>    spec 5.1 (opaque relay and P's outputs) and add tests: the identities
>    file with an extra field, a non-hex value or a mismatched
>    request_sha256 is refused, and no path, term or vector bytes appear
>    in it.

**Naming note (R9; O2 finding m1).** The quote above is kept verbatim.
Where it says "attempt 1's ba59405e...", the value it means is attempt 1's
`publication_inputs` pin, which is `e3d1a711…`. `ba59405e…` is the SHA-256
of attempt 1's runtime-envelope file. The code follows that reading
(`bind_attempt_1` in `tools/w5_preflight_diagnostic_plan.py`): the
diagnostic envelope's `attempt_1_envelope_sha256` (`ba59405e…`) must equal
the digest of the envelope file the host configuration names
(`records.attempt_1_envelope`), and that file's
`publication_inputs` pin must equal the plan's `attempt_1_sha256`
(`e3d1a711…`), which the record discloses. A swap of the two refuses
before the run root.

The R5a rulings of the same day that R5b2 also applies are these:

- **R5a ruling 2:** "G4 exclusions with no file: accepted as a
  disclosure-only undercount of gap_covered; the diagnostic output must
  disclose the count of file-less G4 exclusions so the review sees it."
- **R5a ruling 3:** "T0 census / empty partition / R_D-R_Q cap failures
  making a diagnostic incomplete: accepted as the conservative path; the
  review cause fewer_than_two_complete_diagnostics applies."

### G.3 Where each ruling is applied

| Ruling | Spec and ADR | Code (R5b2) |
|---|---|---|
| R5b 1 | §5.2 "Publication inputs", which replaces the custodian check; §5.3 record fields; ADR Decision 3 ("Pins") | `w5_preflight_diagnostic_output`: the record's `publication_inputs` triple, never compared with attempt 1. R5b3 binds the triple to the plan and envelope (§5.2; G.9) |
| R5b 2 | §5.1 (the controller bullet and P's outputs); §5.6; §9 item 9; ADR Decision 3 | `w5_preflight_diagnostic_identities`: P's encoder, the controller's reader and `admission_packet` |
| R5a 2 | §5.3 (`g4_fileless`) | `w5_preflight_diagnostic_disclosure.disclosures` and the output bound |
| R5a 3 | §5.3, §5.4 | the record's `status` and `incomplete_cause`; the ledger and the state machine count incomplete records toward the cap |

### G.4 Readings R5b2 adopted

- **Identities file shape.** It is one file holding both requests, under
  exactly the keys `document` and `query`. Each key holds exactly the five
  fields that the ruling names. The file drops the worker protocol's
  `sha256:` prefix, and the packet adds it back, so the conversion is
  lossless. The controller also requires the three identities that R_D and
  R_Q share by construction (section 5.1) to be equal across the two
  modes. It requires `artifact_profile_identity` to equal the envelope's
  artifact profile pin, and the two request digests to differ.
- **`item_7_check_sha256`.** The section 8.1 checker is R8's and is not in
  the tree yet. R5b2 reads "the 8.1 item 7 checker's result digest" as the
  SHA-256 of the exact bytes of the checker's JSON output for H, which the
  custodian retains at O1. The controller cannot recompute it, so the
  diagnostic plan must pin it. Generated diagnostics use a generated value.
  How the plan carries it belongs to the orchestration (G.6).
- **The record changed in place.** The schema name
  `cloe-w5-heldout-preflight-diagnostic-v1` is kept, because no diagnostic
  exists before O4. That is the same argument R0C used for the review.
- **Incomplete causes.** Each cause is a stage that the controller
  observes failing, so P gains no new output field. P can still choose
  which of its own stages fails, a residual channel that section 5.3
  discloses:
  - `publication`;
  - `measurement_guest_requests`, which covers an empty partition and an
    R_D/R_Q cap or split refusal;
  - `admission_identities`;
  - `worker_document` and `worker_query`;
  - `verifier_document` and `verifier_query`;
  - `measurement_guest_measure`, which covers a T0 census failure;
  - `measurement_refused`: P's measure stage finished, but the
    controller's section 5.3 validation refused its output;
  - `cleanup_unverified`.

  An incomplete record has a null measurement and still carries its H,
  plan, envelope, W_Q attempt-id digest and `publication_inputs`.
- **Review rules.** The writer enforces the three section 7.4.5 checks.
  It adds one more, which section 5.4 states and the record now makes
  checkable: a comparison with a true `head` flag must cite two complete
  diagnostics. The loader re-checks every rule that rests only on the
  cited, never-rewritten diagnostics: rule 1, rule 3 and completeness. The
  "highest-index diagnostic" rule is write-time only, because later
  diagnostics may follow. A complete diagnostic and an incomplete one on
  the same H are reviewed by citing the complete one alone, under
  `fewer_than_two_complete_diagnostics`.
- **Not enforced, disclosed.** The ledger does not require a review's
  `expected_measurement_sha256` to equal the cited diagnostics'
  `measurement_sha256`. A wrong value fails closed at attempt 2's `T10`
  gate. Nor does it check a review's other comparison flags
  (`p_old_verdict`, `p_old_clauses`, `conditions`, `disclosures`,
  `request_caps_passed`) against the cited records. A review that asserts
  agreement on two disagreeing diagnostics is therefore not refused by the
  ledger. That rests on the rank-blind reviewer (section 7.1) and on the
  cited records, which the review binds by digest so that any later reader
  can recheck it. Only a `measurement_sha256` mismatch is caught
  mechanically, at `T10`.
- **`g4_fileless` and the review.** The review's `disclosures` object
  keeps its R0C shape and does not carry `g4_fileless`. The reviewer reads
  it from the cited diagnostics, which the review binds by digest. Its
  agreement across a counted pair falls under the review's `disclosures`
  comparison flag, which covers every disclosure count (section 5.4).
- **`publication_inputs` binding.** Every `publication_inputs` digest is
  only validated as 64 lowercase hex. Nothing in R5b2 ties
  `attempt_1_sha256` to attempt 1's envelope pin, because the full pin is
  not in the tree. Like `item_7_check_sha256`, the diagnostic plan must pin
  it, and the orchestration must check the record against the plan (G.6).
- **Diagnostic after the decision (R4c F1).** The writer refuses it with
  `w5_recovery_diagnostic_after_decision`, and so do the entry
  preconditions. The loader cannot see write order.
- **Entry preconditions.** "No `successor-` slot" refuses any
  reservation-ledger member whose name starts with `successor-`.
- **Docstrings.** `tools/w5_recovery_records.py:5` and
  `tools/w5_recovery_ledger.py:8-10` no longer say that diagnostics are
  only name-checked or unwritten.

### G.5 What R5b2 implemented

- the diagnostic record of section 5.3 with the G.4 fields, and its
  validation;
- parseable diagnostic records in the recovery ledger, bound to the
  ledger's cohort and to their name's index;
- the writer's diagnostic rules: disposition-1 present, nothing after the
  decision or after O6 or O9, and the next index;
- the section 7.4.5 review checks and the completeness rule;
- the section 5.4 entry preconditions and the diagnostic writer, in
  `w5_preflight_diagnostic_state`;
- the `g4_fileless` disclosure;
- the identities file and the admission packet of R5b ruling 2;
- generated diagnostics in R4b's builder. They are written through the
  section 5.4 entry point (`record_diagnostic`), so the reservation
  preconditions apply too. The writer-level refusals are tested by
  calling the validating writer directly.
  The builder's reviews take `head` from the diagnostics they cite. The
  R4b and R4c tests that placed opaque placeholder diagnostics now place
  parseable ones.

The section 9 item 9 state-machine tests run on builder ledgers. They
cover O6 written through R4c's writer for (c), (d), (e) with
`cap_reached` and (e) at review 3, and the refusal of every other (e)
cause below the cap.

### G.6 Why R5b2 stopped before orchestration

**Closed by R5b3.** The prompter ruled on S1, S2 and every open item
below on 2026-12-17. G.9 quotes the rulings and names where each item is
resolved; G.10 records the readings R5b3 adopted.

R5b2 did not implement any of these:

- the controller entry point and the one-use containers P, W_D, W_Q, V_D
  and V_Q;
- the response volumes and the engine module;
- the plan schema and the envelope;
- the input-directory refusal;
- the P and V guest entry modules;
- the end-to-end and Docker tests.

Two contradictions in the amended spec block that work. The rulings do
not settle either.

- **S1. The publication program needs `grade.tar`.** Section 5.1 requires
  "the unchanged publication program of H". Section 5.2 requires a custody
  directory that holds only `evaluator.tar` and refuses `grade.tar`. The
  unchanged program cannot run without `grade.tar`:
  - `publish_catalog` (`tools/w5_heldout_catalog_publisher.py:99-102`)
    calls `stage_heldout_study_inputs`;
  - that function reads `grade.tar`, checks it against the commitment's
    grading digest, and copies it to the grade role's `/grader`
    (`tools/w5_heldout_study_inputs.py:117-131`);
  - the program also writes the grade role's configuration, which holds
    the grade credential (`w5_heldout_catalog_publisher.py:124-127`).

  The program therefore either receives `grade.tar`, or a composition that
  is not one of the 11 pinned `PUBLICATION_PROGRAM` files produces the
  diagnostic's publications. The prompter must choose:
  - (a) authorize a diagnostic-only composition of the frozen functions
    without grade staging. It would be pinned in the diagnostic envelope,
    and an AST bound against `publish_catalog` would state exactly what
    may differ, keeping the root-isolation checks of
    `w5_heldout_study_inputs.py:119-124`;
  - (b) admit `grade.tar` to the controller's custody only, staged to an
    unmounted scratch `/grader` that cleanup removes. This conflicts with
    section 5.2's refusal;
  - (c) another design.
- **S2. P needs a database connection.** Section 5.1 says twice that "P
  has no network". P's capture readback and catalog batch read need a
  PostgreSQL connection, which the rank role gets through
  `--network container:<database>` (`tools/w5_native_role_host.py:58`).
  The prompter must rule whether "no network" means only the disposable
  database container's namespace, recorded in the envelope.

The open items that follow once S1 and S2 are settled:

- the diagnostic plan's source for `item_7_check_sha256` and
  `attempt_1_sha256`, and the check that binds the record's
  `publication_inputs` to the plan;
- the admission packet's phase, scope, operator authority, gate
  references and worker source closure, and V_x's expected
  controller-admission digest and closure;
- W_x's own rendering and inspection. `role_create_arguments` and
  `check_owned_role` accept bind mounts only, so W_x cannot be "exactly
  the model role's profile" with a volume at `/response`;
- whether a response volume can be made writable by the worker's
  uid:gid using only the four named operations;
- for a controller killed before it writes its record: an approval bound
  to index n, retained evidence of the aborted run, and a manual cleanup
  procedure for the stale resources it leaves.

### G.7 Plan-review findings

The earlier R5b closeout listed findings F3 to F9 for the rerun. R5b2
disposes of them as follows:

- **Implemented:** F8, the extra rule-3 check. Only the three section
  7.4.5 rules are enforced, plus the completeness rule that G.4
  discloses.
- **Deferred to the orchestration (G.6):**
  - F3, P's binding and grants;
  - F4, publisher retirement and grade writes, which is S1;
  - F5, the engine call set and W_x's mounts;
  - F6, volume ownership;
  - F7, the record after cleanup and the stale-resource check;
  - F9, the near-circular policy-digest check.

The R5b2 plan review raised seven advisory findings, P1 to P7:

- **P1:** the publication fork, which is S1.
- **P2:** P's network, which is S2.
- **P3:** what `item_7_check_sha256` is a digest of. Read in G.4; its
  source is deferred.
- **P4:** the admission packet's other fields. `admission_packet` takes
  them as parameters, and their sources are deferred.
- **P5:** W_x's profile and the V_x entry module. Deferred.
- **P6:** incomplete diagnostics in reviews. Implemented through the
  completeness rule, with a test for a complete and an incomplete
  diagnostic on the same H.
- **P7:** a killed controller. Deferred, in G.6.

### G.8 Work-review findings (R5b2 closeout)

The R5b2 work review raised seven advisory findings. The closeout
disposes of them as follows:

- **F1, residual channel of incomplete causes:** amended. Section 5.3 and
  section 5.6 disclose P's choice of incomplete cause and the P-computed
  publication digests as residual channels. G.4 no longer says that P
  gains no output channel, and it defines `measurement_refused`.
- **F2, generated precondition bypass:** fixed.
  `write_generated_diagnostic` now goes through `diagnostic_preconditions`
  and `record_diagnostic`, so generated diagnostics meet the reservation
  preconditions too (section 5.4). A test shows that it refuses with a
  `successor-` slot present or the primary slot missing.
- **F3, unbound `publication_inputs` pins:** disclosed in G.4 and deferred
  to the orchestration (G.6).
- **F4, unchecked comparison flags:** disclosed in G.4.
- **F5, `g4_fileless` absent from the review:** disclosed in G.4. The
  review's shape is unchanged.
- **F6, stale or inconsistent docs:** fixed. Appendix A row 7 notes the
  supersession, the section 5.3 exclusion-join paragraph cites R5a ruling
  2, and the repeated sentence in section 5.4 is merged.
- **F7, undelivered orchestration:** accepted as the stop of G.6. The v1
  record schema may need rework once S1 and S2 are ruled. No diagnostic
  exists before O4, so changing it in place stays possible (G.4).

### G.9 R5b2 rulings and where each is resolved

Phase CLOE-RC010-W5REC-R5b3, operator-approved by the CLOE v0.1.0
prompter, recorded these rulings and implemented the rest of R5b. It used
generated data only and read no sealed or private path. It did not touch
R3b's files, the frozen role-host modules or the publication program.

> **R5b2 rulings (2026-12-17), on spec Appendix G.6.**
>
> S1. Option (a). The diagnostic uses a diagnostic-only composition of the
> frozen publication functions with NO grade staging: grade.tar never
> enters diagnostic custody, and no grade role configuration or grade
> credential is written. The composition is pinned in the diagnostic
> envelope. An AST bound against publish_catalog states exactly what
> differs (the stage_heldout_study_inputs grade branch and the grade
> configuration write are omitted; nothing else), and the root-isolation
> checks of w5_heldout_study_inputs.py:119-124 are kept. Section 5.2's
> refusal of grade.tar stands.
>
> S2. "P has no network" means P has no network except joining the
> disposable diagnostic database container's namespace (--network
> container:<diag database>), as the rank role does. No bridge, host or
> external network. The envelope records it, and the rendered-container
> check verifies it.
>
> Open items:
> - Plan sources: the diagnostic plan carries attempt_1_sha256 = the
>   publication_inputs pin from attempt 1's reviewed runtime envelope, and
>   item_7_check_sha256 = the digest of the 8.1 item 7 checker's result on
>   (43d6659c, H), computed by the custodian when writing the plan. The
>   controller refuses a record whose publication_inputs digests or item 7
>   digest differ from the plan's.
> - Admission packet: mirror attempt 1's reviewed admission packet
>   structure field for field; the diagnostic values (phase, scope,
>   operator authority, gate references, worker source closure) are pinned
>   in the diagnostic envelope, and V_x's expected controller-admission
>   digest and closure are derived from it.
> - W_x rendering: a diagnostic-only renderer equal to the model role's
>   profile plus exactly one /response volume mount, with an
>   argument-level bound against role_create_arguments and a
>   check_owned_role variant proving that the /response mount is the only
>   difference. Frozen role-host code is not edited.
> - Response-volume ownership: the closed engine call set gains exactly
>   one operation, a one-use init container from the same pinned image, no
>   network, read-only root, that chowns and chmods /response to the
>   worker's uid:gid and exits; it is removed before W_x starts.
> - Killed controller: the aborted run's evidence is retained under the
>   run's private root; a new diagnostic needs a fresh approval bound to
>   the next index n; before any start, a precheck refuses while any
>   cloe-w5-diag-* container or volume exists, and cleanup of those is a
>   documented manual operator step.

| Item | Spec and ADR | Code (R5b3) |
|---|---|---|
| S1 | §5.1 controller bullet; §5.2 "The diagnostic-only composition"; §5.6; ADR Decision 3 ("Pins") | `w5_preflight_diagnostic_composition` (`bind_diagnostic_catalog_publisher`, `stage_diagnostic_study_inputs`, `prepare_rank_role_configuration`); its AST-bound unit test |
| S2 | §5.1 P "Network"; §5.6; ADR Decision 3 ("Who decodes cases") | `w5_preflight_diagnostic_render.measurement_arguments` and `check_diagnostic_guest`; the database renderer's `--network none` |
| Plan sources | §5.2 "Where each digest comes from" | `w5_preflight_diagnostic_plan` (`bind_diagnostic`, `bind_attempt_1`, `record_matches_plan`); the controller's `head_sha256` recomputation |
| Admission packet | §5.1 V_x inputs; §5.6; ADR Decision 3 ("Controller and responses") | `w5_preflight_diagnostic_plan.ADMISSION_PHASE` and `ADMISSION_SCOPE`; the controller's `admission_packet` call; the verifier expectations it writes |
| W_x rendering | §5.1 "W_x rendering" | `w5_preflight_diagnostic_render.worker_arguments` and `check_diagnostic_worker` |
| Response-volume ownership | §5.1 "Volume ownership" | `w5_preflight_diagnostic_render.init_arguments` and `INIT_PROGRAM`; `w5_preflight_diagnostic_engine` |
| Killed controller | §5.1 "Engine authority and a killed controller"; §5.4 "Approval, run root and a killed controller" and the manual cleanup | the controller's census precheck and exclusive run root; `w5_preflight_diagnostic_engine.census` |

G.6 is closed: every item it lists is resolved in the rows above.

### G.10 Readings R5b3 adopts

These are R5b3's interpretations. The O2 reviewer accepts or rejects each.

- **R1. P is two one-use containers** with one profile and one capsule:
  P-requests and P-measure. This matches the separate incomplete causes
  `measurement_guest_requests` and `measurement_guest_measure`. P-measure
  rebuilds R_D and R_Q and requires their digests to equal the ones the
  controller hashed and wrote into P-measure's input. That input is
  closed (`w5_preflight_diagnostic_inputs`): the stage, the plan digest,
  the two attempt ids, the artifact-profile pin, the input commitment,
  P's configuration digest, the four publication-control digests, the
  private markers and the run's privacy scope id (reading R10) and, for
  P-measure only, the two request digests as bare hex. The controller
  computes or pins every value in it, so it relays nothing new from P besides the two verifier outputs
  that section 5.1 already names.
- **R2. P's login is a fresh diagnostic login, not the rank login, and
  P does not use the catalog-observer mode.** The plan proposal read the
  observer mode as P's path; R5b3 found it unusable. The frozen
  `verify_catalog_observer` refuses any `SELECT` beyond the seven capture
  relations and the two catalog tables, and P's canonical rank-text read
  (`measured_public_text`) needs more; the non-observer catalog read
  issues `SET LOCAL ROLE` to the catalog owner. P's login therefore reads
  the `public` and `cloe_lexical` schemas only, and P binds without the
  study catalog, with a vector-generation reader that returns none
  (section 5.1). This is less access than the earlier text described, not
  more: P makes no catalog read at all.
- **R3. Root-isolation conjuncts.** `w5_heldout_study_inputs.py:119-124`
  has five conjuncts. Two name only rank roots and the captured root
  (`captured.resolve(strict=True) == captured`, and that `captured`
  overlaps no mount); they are kept verbatim. The emptiness conjunct is
  kept for `evaluator` and `captured`. The two conjuncts that name a
  grade mount (`mounts["grade"]["/evaluator"]` and `/grader`) check
  nothing once the grade branch is omitted. In their place
  `stage_diagnostic_study_inputs` requires the mount map to hold exactly
  the label `rank`, so no grade root can be present at all.
- **R4. What counts as a volume operation.** The name-only census and the
  inspection of a container are not volume operations. Volume operations
  are the create, the three attachments (the init container's, W_x's and
  V_x's) and the delete.
- **R5. Capsule pinning.** The P and V source capsules are pinned in the
  diagnostic envelope by manifest digest, not in the role-source map, so
  the map, the host import census and every role key are unchanged. Each
  capsule holds the static closure of its entry module over `tools` and
  `src/main/python` from H. Third-party packages come from the pinned
  image, as for the roles.
- **R6. The custody directory** holds exactly `evaluator.tar`.
- **R7. Tests and real engines.** The controller's end-to-end test runs on
  a fake engine and fake guests. Engine argv is tested through a scripted
  `docker` executable. An opt-in real-engine smoke test, skipped unless
  `CLOE_W5_DIAG_DOCKER_IMAGE` names a local image
  (`w5_preflight_diagnostic_docker.unit.test.py`), creates a response
  volume, runs the init container, writes to the volume as the worker's
  uid:gid, checks the real inspection shapes with the W_x variant's volume
  check, removes everything and requires the census empty. The
  composition calls `run_generated_postgres_publisher`, which needs
  `nsenter` and `/proc` on the Linux host, so on a macOS host the
  composition is proven by its AST bounds and by a run on generated
  archives with the real SQLite publication and the frozen publisher
  test's fake PostgreSQL child. The entry point's `bind_host` (database
  supervision through `/proc`, the publisher, P's grants and the model
  staging on the real engine) is exercised only by its parts:
  P's grants and P's reads run against a real PostgreSQL in
  `w5_preflight_diagnostic_orchestration.int.test.py`, and everything
  before the database in `prepare_run`'s tests. NATIVE10-C (section 8.3)
  is the first full run of the diagnostic on a real engine.
- **R8. Database-side roles.** The frozen bootstrap
  (`prepare_generated_postgres`) creates the grade role `NOLOGIN`, with a
  random secret, in the disposable database. That secret is never written
  to any file and is discarded with the database. R5b3 reads S1's "no
  grade credential is written" as covering credential files and role
  configuration, which the composition never writes, and does not replace
  the frozen bootstrap.
- **R9. Admission constants.** The packet has exactly the field set of
  attempt 1's `matched_worker_admission_bytes`. Its diagnostic values are
  pinned constants or envelope pins: phase
  `w5-matched-preflight-diagnostic`, scope `held_out`,
  `operator_authority_sha256` the approval digest, gate references
  `diagnostic_plan` (the plan digest) and `matched_protocol` (the
  envelope's `protocol` pin), and the worker source closure staged for
  W_x, whose `closure_identity` must equal the envelope's `worker_closure`
  pin.
- **R10. Private markers.** P's private-marker scope needs the markers
  that attempt 1's rank auxiliary carried. The custodian supplies them in
  the host configuration, the envelope pins their canonical list as
  `private_markers_sha256`, the controller recomputes that digest before
  any container, and writes the list into P's stage input. They are never
  written anywhere else. W5REC-R13: the controller also mints the run's
  privacy scope id, `ptscope1:` and 64 lowercase hex characters from
  `secrets`, once per run, and writes it into both stage inputs. Both
  stages build their scope from the markers under that id, so the
  descriptor identities, and with them R_D and R_Q, are the same in both
  containers (Appendix K.11).
- **R11. A failed response stage removes its volume unread.** When the
  init container, W_x or V_x fails, the controller still removes that
  mode's volume without reading it, so the cause stays `worker_x` or
  `verifier_x`. A volume that cannot be removed stays for the final
  census, and the run is `cleanup_unverified`. A measurement whose
  `commitment_sha256` is not the plan's evaluation digest is
  `measurement_refused`.
- **R12. P's grants fail closed on PUBLIC's privileges.** The
  verification query refuses if any database, schema, relation, column or
  sequence privilege reaches P's login beyond the pinned ones, including
  through PUBLIC. It does not check the other privilege kinds: `EXECUTE`
  on functions and procedures (which PUBLIC holds by default), `USAGE` on
  types, domains, languages, foreign-data wrappers and foreign servers,
  large-object privileges, and parameter privileges. These are disclosed,
  not refused. No product schema or migration defines a `SECURITY
  DEFINER` function (one int-test fixture creates one and drops it), so
  none of them gives P a write path today; the section 5.6 review records
  this residual (R5b3 closeout, review finding F7). The frozen bootstrap revokes
  `CONNECT` and `TEMPORARY` on the study database from PUBLIC, and a
  PostgreSQL 15+ database from `template0` gives PUBLIC no `CREATE` on
  `public`, so the pinned grants verify there. The int test shows the
  refusal (and the rollback of the whole grant transaction) on the
  harness database first, then reproduces that state and passes.
- **R13. The database owner's census.** The frozen `run_owned_database`
  reads `engine["census"]` as the container-id census that
  `run_owned_role` expects. The entry point hands it the closed engine
  with that key bound to the `ids` operation; no operation is added, and
  the name-only `census` stays the controller's.
- **R14. Closeout corrections (R5b3 closeout).** The independent work
  review's findings were applied as follows. F1: both capsule manifest
  pins are recomputed and checked with the other envelope values before
  any container, and each capsule archive is stored (`ZIP_STORED`), not
  deflated, so the pin does not depend on a host's zlib build. F2: the
  publisher's work root is `publisher-work` inside the run root (section
  5.4), not a host-configuration path. F3: the worker source closure and
  the model bootstrap are checked against their pins before the run root
  exists. F4: sections 5.6 and 9 item 9 name the init container's
  attachment (reading R4). F5: section 5.2 and the ADR describe
  `record_matches_plan` as a check of the record builder, not as the
  binding check. F6: the engine refuses, for every kind but the
  database, any option outside the renderers' closed set, every
  `--flag=value` form, any `--cap-add` other than `CHOWN` on an init
  container, and any `--cap-drop` or `--security-opt` other than `ALL`
  and `no-new-privileges=true`. The database's options are the
  envelope-pinned `database_args_sha256`, and the frozen database owner
  inspects the created database (`verify_database_container`). F7:
  reading R12 lists the privilege kinds the grant verification does not
  cover.

## Appendix H. R6 stop, prompter rulings and the R6b amendment

Phase CLOE-RC010-W5REC-R6b (operator-approved by the prompter). The first
R6 attempt on `d87b6e9a` stopped before any code. The prompter ruled on
its blockers, and R6b amended this spec and ADR 0244 before implementing
R6 and the R4a rulings as amended.

### H.1 The stop items

- **H1.** The supervisor's copy held no terminal bytes, only the
  terminal's digest, so the host could not witness a copied terminal after
  a supervisor raise.
- **H2.** The outbox observation had no field for a refusal code.
- **H3.** "Every attempt gets an observation" needed a definition of an
  attempt, and an observation for attempts with no rank approval or no
  readable copies, whose digests do not exist.
- **H4.** Section 7.4.3 said a manifest always exists; it does not when
  the attempt failed before rank approval or its copies were unreadable.
- **H5.** No plan builder set `expected_measurement_sha256`.
- **H6.** Section 3.4 said the complete attempt 2 terminal is written "at
  rank exit, before any grade step", but observer admission runs first.
- **H7.** `w5_heldout_operational_caller.py` was at the 400-line limit.
- **F5.** No record carried attempt 1's commitment for the section 7.6
  check.
- **F7.** The attempt 2 terminal write had no failure rules.

### H.2 The rulings, verbatim

R4a rulings (2026-12-17). Every attempt gets exactly one outbox
observation; no path exits without one.

1. Supervisor raised, copies hold a journal and a non-complete v2
   terminal: the host runs the R3b witness on the COPIED terminal and
   journal (read from the evidence root after verified teardown, never the
   guest's live return), and writes the observation from that witness. The
   host parses only what the witness already parses; no grade path is
   entered.
2. Witness refused (accept_rank_terminal refuses), or no terminal at all:
   the host writes an R8 no-witness observation: observed status from the
   five, supporting only incomplete_technical or inadmissible, exposure
   from the copied census without parsing, plus the witness's refusal
   code. The describe_rank_evidence note is always added.

R6 rulings (2026-12-17).

- H1. Accepted. The copy also writes the terminal bytes as evidence member
  terminal.json (exclusive create, 0600), listed in the manifest under the
  digest it already records; parse_manifest and the read_rank_evidence
  census accept it exactly when terminal_sha256 is non-null. Pre-teardown
  facts (exit code, OOM, interrupt, process cleanup, authority roots) that
  a supervisor raise leaves unknown are recorded as unknown. An
  observation built from a copied terminal after a raise (refusal
  w5_rank_terminal_copied) may never keep a floor or a complete ranking: it
  supports only incomplete_technical or inadmissible.
- H2. Accepted: add field `refusal` to observation v1 in place (no sealed
  run wrote it), null or a code matching w5_[a-z0-9_]{1,60}. A refusal
  message whose code does not fit the pattern records
  w5_rank_refusal_unclassified.
- H3. Accepted as proposed (an attempt is a spent slot; null
  rank-observation/plan/manifest digests under strict joint rules; an
  unreadable census gives ranks_produced_unopened; a witnessed complete
  rank goes to the grade path and the attempt 2 terminal; v1 terminal after
  a raise before grade approval gets w5_rank_terminal_complete_unwitnessed).
- H4. Accepted: O8 shape unchanged; the O8 writer refuses with
  w5_recovery_attempt_2_review_manifest_absent, and that attempt goes to an
  O9 maintainer-decision path (the prompter decides under delegation).
- H5. Accepted, including adding w5_native_control_issuer.py and
  w5_heldout_role_staging.py to the section 8.1 item 6 owner list with
  re-pinning. Keep it to one optional keyword argument.
- H6. Accepted, with the order disclosed in the spec and the attempt 2
  terminal.
- H7. Accepted as proposed.
- F5. Authoritative source for attempt 1's commitment: the commitment
  digest pinned in the reviewed diagnostic envelope, which must equal the
  commitment digest recorded in the primary result review dossier. The
  successor reads the full commitment file and compares its whole-file
  digest with that pin (this covers the evaluation, cases and grading
  digests together); a diagnostic record's evaluation-only digest is not
  used.
- F7. If writing the attempt 2 terminal fails, the run stops before any
  grade step (fail closed) and the attempt gets an R8 observation. If the
  run raises after the terminal is written, the terminal stands and is
  never rewritten; later failures are recorded by the grade path.

Plan-review conditions F3, F4, F7 and F8 of the first R6 plan review stay
binding. Module splits forced by the 400-line limit are allowed (new
modules only; the split is recorded in the inventory as additions).

### H.3 Where each ruling is applied

| Ruling | Spec | Code |
|---|---|---|
| R4a 1, H1 | 3.3 (copy, census, "What R6b adds") | `w5_rank_evidence_custody.py`, `w5_rank_terminal_copied.py` |
| R4a 2, H3 | 3.3, 3.4 | `w5_rank_terminal_copied.py`, `w5_rank_terminal_observation.py` |
| H2 | 3.4 | `w5_rank_terminal_observation.py` |
| H4 | 7.4.3, 7.4.5 | `w5_recovery_attempt_2_terminal.py`, `w5_recovery_ledger.py` |
| H5 | 7.6, 8.1 item 6 | issuer, role staging, provisioner, rank and grade plan tools |
| H6, F7 | 3.4 | `w5_heldout_successor_caller.py` |
| H7 | 9 item 10 | new modules, inventory cohorts `zzzzzzzzzzzz.cloe_rc010_w5rec_r6b.*` |
| F5 | 7.6 | `w5_heldout_successor_caller.py` |

### H.4 Readings R6b adopts

1. **H1, the manifest row.** "Listed in the manifest under the digest it
   already records" is read as the manifest's last `members` row,
   `{path: "terminal.json", sha256: terminal_sha256}`. The chain rules
   apply to the rows before it.
2. **H7.** The ruling accepts the stop file's proposal, which states only
   that the operational caller is at the limit and that new hooks force a
   split. R6b reads it as: new modules only, the caller's net change kept
   within the limit, and `_bind_evidence_root` moved to
   `w5_rank_terminal_copied.py` (plan-review finding F6).
3. **H3, the joint rules** of the observation record (and the attempt 2
   terminal):
   - J1: a null `rank_observation_sha256` means a null plan;
   - J2: a null plan means a null manifest, no counts and exposure `none`;
   - J3: a null manifest means a null terminal and journal digest and no
     counts; after rank approval the exposure is `ranks_produced_unopened`;
   - J4: counts mean all four digests, 72 planned, ranked plus refused at
     most 72, and ranked slots imply `ranks_produced_unopened`;
   - J5: no counts mean `technical_failure`, no condition names, a null
     measurement and a non-null refusal; a journal then implies
     `ranks_produced_unopened`;
   - J6: a kept `inconclusive_floor` means counts 72/0/0, a journal,
     floor names, no technical names, exposure `none` and a null refusal;
   - J7: the outbox record never names `ranking_complete`.
4. **Exposure the host derives** (first R6 plan-review F3; R6b plan-review
   F4). A copied terminal follows the terminal-count rule and reading R2;
   a lowered floor whose `verify_floor_rows` fails gives
   `ranks_produced_unopened` (reading R7). After rank approval, empty,
   unreadable or other-plan copies give `ranks_produced_unopened`, because
   `close_rank` may have failed to persist copies of a guest that ranked
   (`w5_supervisor_rank_evidence_unpersisted`). The ruling names only the
   unreadable census; R6b extends it to empty and other-plan copies under
   the R7 principle that host readings only raise exposure.
5. **One grade-path signal** (R6b plan-review F2). Both callers set the
   same state flag on entering the grade-approval callback; reaching it
   already implies the owner-side witness and observer admission passed.
   The successor sets it only after its terminal was written. A failure
   after the flag gets no outbox observation. The R6b plan had proposed
   the maintainer's `grade-approval.json` reply as the primary's signal;
   the caller does not read a maintainer-written file to decide its own
   outcome. One consequence: a failure in the owner's transition before
   the callback (for example, the fresh retirement read) is now observed,
   exit 3, with the copied v1 terminal recorded as
   `w5_rank_terminal_complete_unwitnessed`.
6. **H4.** The ruling sends a manifest-less attempt to "an O9
   maintainer-decision path". O9 references O8 (section 7.4.4), and O8's
   shape is unchanged, so neither can be written. R6b reads the ruling as:
   the O8 writer refuses, no O8 or O9 is written, and the maintainer (the
   prompter, under delegation) decides outside these records. A ledger
   record of that decision needs its own name and shape (section 7.4.1).
   **Confirmed** by the prompter's R6b rulings (F3 / H4 reading H.4.6;
   Appendix I.1): no O8, O9 or other ledger record is written, the decision
   is recorded in the rulings file and the retained evidence folder, and no
   later O-step treats the attempt as reviewed. R8 wrote this into sections
   7.4.1 and 7.4.3.
7. **F7 retry** (R6b plan-review F1). The raise path's single retry writes
   the no-witness observation: `technical_failure`, null counts, refusal
   `w5_rank_terminal_complete_unwitnessed`, the copies' manifest. If the
   first create had succeeded before a later step failed, the retry
   refuses on the existing name and the complete terminal stands; the
   outbox then records the no-witness observation, and O8 compares with the
   ledger terminal. If the retry also fails, there is no ledger terminal
   and O8 cannot be written; the attempt goes to the maintainer as under
   reading 6. Each case raises with the note
   `w5_recovery_attempt_2_terminal_unwritten:<code>`.
8. **Section 8.1 item 7 closure test.** Adding `run_w5_heldout_successor`
   to `PROGRAM_ENTRIES` brings the recovery ledger into the publication
   program, and through `w5_recovery_review` also
   `tools/w5_preflight_diagnostic_output.py`. That module imports only the
   standard library, is a `tools/w5_*` path on the item 4(c) allow-list and
   is no `PUBLICATION_PROGRAM` file, so item 7 allows it. R5b3's closure
   test was stricter than the spec; R6b amends it to allow exactly that
   module, reached only through `w5_recovery_review`, and computes the
   item 7 additions instead of asserting them (R6b plan-review F3).
9. **Merging with R7** (R6b plan-review F8). R7 runs on a sibling branch
   from `d87b6e9a`. The host census, the role-source map and the
   retention inventory are generated: when R6b and R7 are combined they are
   regenerated, not text-merged, and each phase's cohort records stay
   additive.
10. **The successor precheck.** Disposition-1 absent and a later record
    (O6, the attempt 2 terminal, O8 or O9) each have their own refusal. An
    O0 record that disposition-1 names cannot be absent: the loader
    refuses such a ledger first. For ruling F5's whole-file comparison, the
    full commitment is the provisioning record's `input_commitment`.
    `require_available`, before the spend, requires its digest to equal H's
    runtime envelope pin (`w5_heldout_operational_provisioning.py:241`),
    and the precheck requires that pin to equal the envelope pin and the
    dossier digest. The chain therefore compares the full commitment with
    the envelope pin.
11. **The grade plan.** The maintainer's grade-plan computation recomputes
    the rank plan, so it takes the same optional keyword.
12. **Closeout corrections** (R6b work review F1 and F2).
    - *Census bound.* A complete ranking writes 146 events (prepared, an
      admitted and an observed event for each of the 72 slots, closed).
      With `terminal.json`, the evidence census is then 152 entries:
      the manifest, the terminal, `ranking/`, the journal,
      `ranking/events/`, the lock and 146 events. The custody bound is
      therefore `6 + MAX_EVENTS`. Without the fix, `read_rank_evidence`
      would refuse every complete ranking, and the successor would record
      a successful attempt 2 as a no-witness failure. The pre-R6b bound
      (`4 + MAX_EVENTS`) already refused a full 146-event chain without a
      terminal (151 entries). That was a latent defect: no test built a
      full chain. Tests now cover a full chain with and without the
      terminal, and `complete_observation` on one. The custody row,
      owner manifest, map and host census are re-pinned in the same change.
    - *Unrecordable observation.* A terminal can pass the witness's shape
      rules and still break a record rule; for example, `_require_v2_shape`
      bounds each count but not J4's ranked-plus-refused sum. Before any
      ledger write or outbox create, the host validates the chosen
      observation. If the record would be refused, the host records a
      no-witness observation instead (reading R8): `technical_failure`,
      null counts, the failed rule's code as the refusal (for example
      `w5_rank_terminal_observation_j4`), the copies' digests and
      `ranks_produced_unopened` after rank approval. Every spent attempt
      therefore still gets exactly one observation (R4a), on both the
      witness path and the copied path.

### H.5 Plan disposition and review findings

The R6b plan proposal was **amended**: its structure was kept, and every
finding of its independent plan review was adopted.

| Finding | Disposition |
|---|---|
| R6 plan F3 (copied-path exposure) | reading 4; copied-terminal tests |
| R6 plan F4 (refusal fallback, v1 in place) | section 3.4; ruling H2; observation tests |
| R6 plan F7 (terminal write failure) | section 3.4; reading 7; successor run tests |
| R6 plan F8 (ledger line budget) | terminal checks in `w5_recovery_attempt_2_terminal.py`; the ledger stays within 400 lines |
| R6b plan F1 (retry semantics) | reading 7 |
| R6b plan F2 (one grade-path signal) | reading 5 |
| R6b plan F3 (import direction) | `w5_rank_terminal_observation.py` imports no witness, custody or recovery module; the floor module re-exports only from it; reading 8 |
| R6b plan F4 (empty copies after rank approval) | reading 4 |
| R6b plan F5 (H4 wording) | reading 6, flagged for confirmation |
| R6b plan F6 (caller line budget) | reading 2 |
| R6b plan F7 (precheck coverage) | section 7.6; reading 10; precheck tests |
| R6b plan F8 (R7 merge) | reading 9 |
| R6b work review F1 (census bound) | reading 12; full-chain census and grade-approval tests; re-pin |
| R6b work review F2 (record-rule fallback) | reading 12; witness-path and copied-path tests |
| R6b work review F3 (H4 reading) | reading 6, confirmed by the R6b rulings (Appendix I.1); nothing writes O8 or O9 for a manifest-less attempt |

**Re-pin (section 8.1 item 6).** Owner rows re-hashed:
`w5_rank_evidence_custody.py` (`f6b2e3ea…` to `26d15bd5…`),
`w5_native_control_issuer.py` (`1cd45ca8…` to `0b61d279…`) and
`w5_heldout_role_staging.py` (`a23b56d8…` to `9c7eefe7…`). Owner manifest
`f8d39a5f…` to
`fbd8838c34ab966634bc1a79dbe0d4d13f552bd57ee3e647215cc98613b4636e`;
role-source map `4cf95c64…` to
`ddd3cebda5ed6d64046f03dc32d9b705e37e6efb6bde7a4eff84fae146353c51`; host
census `b35f626a…` to
`a6cd9995d85ed2ba210782981f2d6b674e11be35ec6564be55643171a39ca5d3` (only
the custody row changed). The rank, grade and model sections are
unchanged. These were R6b's branch values; R6m regenerated every one of
them from the merged bytes (Appendix H.6).

### H.6 R6m: the R6b and R7 merge, and R7 ruling F5

R6b and R7 both branch from `d87b6e9a`. R6m merges R6b into the recovery
line, which already holds R7, and lands R7 ruling F5 (binding): "The
operational callers (successor launcher and held-out caller) must refuse a
cohort whose digest equals the floor-qualification cohort's."

**Merge.** The two owner modules that both sides touched add the same
optional keyword with the same plumbing, so no behaviour had to be chosen.
R6b's `str | None` annotations are kept, and the issuer's docstring names
both uses. The retention inventory is the keyed union of both sides'
additive cohort and file records. No existing record and no other top-level
field changed, and cohort ids stay sorted (section 8.1 item 4(c), ruling
B2). The ops doc keeps both phases' sections.

**R7 code under R6b's custody.** Two R6b changes reach R7's generated
`FLOOR-QUALIFIED` record without any edit to R7's code:

- The evidence copy writes `terminal.json` (ruling H1). The record's
  `evidence_members` therefore lists that member, and
  `verify_floor_qualified_record` re-derives the manifest through
  `parse_manifest`, which accepts it exactly when `terminal_sha256` is
  non-null.
- The embedded observation is the v1 record with the `refusal` field
  (ruling H2), which is null on the accepted floor path.

**F5.** `w5_heldout_operational_caller.py` pins
`FLOOR_QUALIFICATION_COHORT_SHA256`, which equals
`digest_json(asdict(floor_qualification_commitment()))`, R7's floor cohort
digest as `qualification_archives` keys it. A unit test keeps it current.
The pin lives in the caller, not in `w5_heldout_cohort_markers.py`, so no
owner row and no section 8.1 item 6 key changes for F5.
`refuse_generated_cohort` refuses the native cohort with the existing
`w5_heldout_non_operational_cohort` and the floor cohort with
`w5_heldout_floor_qualification_cohort`. It runs at three points, each
before any path, member or ledger read:

- in `load_operational_inputs`, which both entry points call first;
- in `verify_operational_authority`;
- first in `verify_successor_authority`.

Directly built inputs are therefore refused as well (plan-review F4). The
generated qualification paths keep accepting both cohorts.

**Re-pin (section 8.1 item 6).** Every derived pin was regenerated from the
merged bytes, never taken from either branch:

| Pin | R7 branch | R6b branch | R6m |
|---|---|---|---|
| owner manifest | `65a09ef5…` | `fbd8838c…` | `71fc542d867e94bf2616e1b4132a66c32014f2454b0ea0be2c2b484fd70ff34d` |
| role-source map | `3ac1c58e…` | `ddd3cebd…` | `46e7b755557e394681d8d18f4468fb240f18321cb142aadccf9f5e464c88ce16` |
| host census | `0d6c4746…` | `a6cd9995…` | `08ef1e33c9753f747975c1815728763caae32070989565e54db4f02a338bb497` |

- Owner rows against R7:
  - `w5_heldout_role_staging.py`: `8ab5225a…` to `0bb6b07f…`;
  - `w5_native_control_issuer.py`: `f3e1b124…` to `d8d090bd…`;
  - `w5_rank_evidence_custody.py`: `f6b2e3ea…` to `26d15bd5…` (R6b's
    value).
- The owner section keeps 239 tracked members, and the markers module is
  unchanged. The rank, grade and model sections are unchanged.
- The host census has 657 members (R7 656). Against R7 it re-hashes the
  custody and `w5_rank_floor_journal.py` rows and gains
  `w5_rank_terminal_observation.py`, which the floor journal re-exports
  from since R6b.
- The publication program (section 8.1 item 7) has 791 members: 780 at
  `d87b6e9a`, 781 on R7 and 790 on R6b. Against the two branches, R6m
  changes only the two callers (F5), the two merged owner modules and the
  map. R8's item 7 checker remains the authority on which members may
  differ from `43d6659c`.

## Appendix I. R8: carry-forward check and closeout

Implementation phase CLOE-RC010-W5REC-R8 implemented section 9 item 12
against section 8.1 and the ADR 0244 and ADR 0245 allowances, and closed
the docs obligations of the R7 and R6b rulings.

### I.1 The rulings R8 applies, verbatim

R7 rulings (prompter, 2026-12-17):

> - F1: accepted, scoped. A `floor_qualified` generated-qualification record may name a same-H successor (NATIVE10-B after NATIVE10-A), because a floor outcome spends no ranks and opens no grade. This applies only to generated qualification records; the sealed-cohort successor stays governed by ADR 0244's own successor rule. R8 writes this into spec section 8 and ADR 0244.
> - F3: accepted as a disclosure. NATIVE10-C proves the diagnostic mechanics on a real engine, not the comparison's power to discriminate; that power rests on the unit refusals. R8 records it.
> - F4: accepted. The prompter, as custodian, compares NATIVE10-C's output with the expected output by hand at O3 and records the comparison as an O3 evidence member.
> - F5: binding. The operational callers (successor launcher and held-out caller) must refuse a cohort whose digest equals the floor-qualification cohort's. If R6b does not land it, R8 implements it with a refusal test.
> - F7: R8's docs pass names R7's 12 owner-only keys in spec 8.1 item 6.

R6b rulings (prompter, 2026-12-17):

> - F3 / H4 reading H.4.6: confirmed. For an attempt with no evidence manifest the O8 writer refuses with `w5_recovery_attempt_2_review_manifest_absent`; no O8 or O9 ledger record is written. The prompter's decision on such an attempt is recorded outside the ledger, in this rulings file and the retained evidence folder, and no later O-step may treat that attempt as reviewed. This supersedes the phrase "routed to an O9 prompter decision" in the R6 rulings.
> - F1 (census limit 6 + MAX_EVENTS) and F2 (no-witness fallback before any ledger or outbox write): accepted as implemented.
> - R6b and R7 both branch from d87b6e9a and conflict on derived pins (host census, source map, owner manifests, capsule pins), the inventory, two owner modules and the ops doc. Pins are regenerated after the merge, never hand-picked from either side.

### I.2 Where each ruling is applied

| Ruling | Spec | ADR 0244 | Ops doc |
|---|---|---|---|
| R7 F1 | 8.3 | Status; decision 5 | R7 closeout list |
| R7 F3 | 8.3 | decision 5 | R7 closeout list |
| R7 F4 | 8.3; section 9, O3 | decision 5 | R7 closeout list |
| R7 F5 | 3.4, 7.6, 8.3; section 9 items 5 and 10 | decision 5 | (R6m, unchanged) |
| R7 F7 | 8.1 item 6 | — | — |
| R6b F3 (H4) | 7.4.1, 7.4.3, H.4.6, H.5; section 9, O8 | Status; decision 4 | — |
| R6b F1, F2 | (applied by R6b; Appendix H.4 reading 12) | — | — |

R7 F5 was already implemented by R6m (Appendix H.6), so R8 implements no
new refusal; it checked that the spec and ADR 0244 describe it, and added
it where the spec lists caller refusals but had named only the native
qualification cohort (sections 3.4 and 8.3, section 9 items 5 and 10).

### I.3 Plan disposition

The R8 plan proposal was **amended**: its structure was kept and every
finding of its independent plan review was adopted.

| Finding | Disposition |
|---|---|
| F1 (non-`.py` closure members) | 4(d) also runs the raw literal scan over non-`.py` members; their hits are emitted with kind `raw_literal` |
| F2 (checker provenance) | every frozen function runs in a `python -I -B` subprocess from an extracted, blob-verified tree, never in-process; exit 0 also needs the checkout's HEAD to equal H and every checker file to equal its H blob |
| F3 (spec versus reading) | every failure carries `source`, `spec` or `reading`, so a stop caused only by an R8 reading is reported as such |
| F4 (8.3 refusal paragraph) | section 8.3 now names both generated cohorts |
| F5 (export readings in the ADR) | section 3.3, ADR 0244 decision 1 and the ops doc carry the same three flagged readings (I.4, reading 16) |
| F6 (rank view `src/main/python`) | adopted: a `src/main/python/<rel>` member of the rank-effective view must be the `installed/<rel>` key of `roles.rank` (code `rank_view_installed_member`, a reading); it holds on both trees |
| F7 (production test) | the CLI test on the clone's HEAD fails, not skips, when `43d6659c` or INV4 is missing; it takes about 30 s under `tools/run_tests.py` |
| F8 (allow-list, entries order) | the whole allow-list is a profile constant; `PROGRAM_ENTRIES` is compared as an exact ordered append |

### I.4 Readings R8 adopted (questions for the prompter)

Each is the stricter reading. Each failure it adds carries
`source: "reading"` in the report.

1. **Exit 0.** A custodian pass needs every item to pass, the W4
   attestation (`--w4-attestation-sha256` and `--w4-readback-recomputes`),
   the checker and every helper equal to their H blobs, a clean checkout
   and the checkout's HEAD equal to H. Otherwise a passing run exits 3.
2. **Checker digest.** The CLI module pins each helper's SHA-256 and
   refuses (exit 2) on a mismatch, so the one digest O2 recomputes from
   `git show H:tools/w5_recovery_carry_forward_check.py` covers all checker
   code.
3. **`item_7_check_sha256`** (section 5.2) is the SHA-256 of the exact
   report bytes the run writes. The report also carries item 7's own
   digest (`item_7_sha256`), which cannot be the whole-report digest.
4. **Owner keys.** An owner-key change outside the twenty named paths and
   the three shared paths fails item 6 (`owner_key_not_named`), and so does
   a removed owner key. The spec says only that the owner diff is listed.
5. **Allowances.** Each pinned allowance fixes the exact replacement or
   inserted statement text wherever the spec states what the change is;
   an allowance that matches nothing fails (`allowance_unused`).
6. **Diff and extraction.** Renames count as a delete plus an add
   (`--no-renames`), and each extracted file is checked against its
   `ls-tree` blob id, mode and symlink target.
7. **Test allow-list.** Only `*.py` test files directly under the two test
   directories are admitted.
8. **4(d) raw scans.** Besides the AST scan, a raw-token scan finds
   `importlib`, `__import__`, `runpy`, `exec(`, `eval(` and `sys.path` text
   that the AST might not show, and the raw literal scan covers non-`.py`
   members (F1). Both are readings.
9. **W4 entries.** The 4(a) entry count is pinned at 149
   (`w4_entry_count`).
10. **Item 3** runs the `43d6659c` copies of `matched_closure` and
    `source_digests` on both trees.
11. **Item 5(b) `installed/` keys** (F6), above.
12. **Role entries.** A rank or grade entry is compared whole, as
    canonical JSON, plus its origin bytes; this covers `artifact_source`
    as well as `sha256`. A bounded path's H entry must name itself as its
    `tracked_origin` (`bounded_entry_origin`), and its `sha256` must equal
    the SHA-256 of H's bytes at that path (`bounded_entry_digest`, added at
    closeout, I.6).
13. **Grading modules.** "The grading modules" in item 6 are read as
    `retrieval_w5_matched_grade_plan.py`, `_grade_process.py` and
    `_grading.py`, kept byte-identical with the six named files.
14. **Inventory.** Added `files` entries keep the `43d6659c` entries as an
    unchanged prefix (`inv_files_order`); duplicate paths are refused
    (`inv_files_duplicate`); cohort ids stay sorted
    (`inv_cohort_ids_unsorted`).
15. **INV commits.** Any path changed between `43d6659c` and INV4 outside
    the 29-path table, the inventory and `docs/**` fails 4(c)
    (`inv4_diff_outside_table`), re-proving the table's enumeration.
16. **Launcher export contract (D2).** The export runs on every exit path;
    a failed export leaves the supervisor in place under "No destruction";
    the run record also carries the evidence manifest digest (or `null`)
    and whether the supervisor was removed (section 3.3; ADR 0244
    decision 1; ops doc).
17. **Publication program pin.** The 11 `PUBLICATION_PROGRAM` paths are
    also a checker constant, and item 7 fails if the `43d6659c` copy's
    tuple differs from it (`publication_program_pin`).

### I.5 Report on the recovery head

The checker ran on `1c18df9a` (tree `cf72ee3d`), the R8 branch point,
from this phase's working tree. Every item passed. The run exited 3, as
expected: no W4 attestation was given, the checker was not yet in H, and
the checkout held R8's uncommitted files. The figures are in section 8.1
(items 4(e) and 7). The protocol file's digest is
`c77bd639833615cc911121cb16482fddf0555752d419323f69ed2cb6732a787f`.
Item 6's owner diff lists 23 paths: the twenty named owner keys and the
three shared paths.

**One existing test amended.** R2's
`test_only_launch_calls_launch_preflight`
(`retrieval_w5_matched_launch_allowance.unit.test.py`) required that no
`tools/` module other than the floor and launch modules contain the text
`launch_preflight`. The R8 allowance module pins launch's inserted import as
statement text, so R8 admits that one module and asserts that it holds the
name only inside string constants, never as an import, name or attribute.

The custodian run at O1 is on the committed H, from a clean checkout of
it, with the attestation. Only that run can exit 0, and its report bytes
give `item_7_check_sha256`.

### I.6 Closeout corrections

The R8 closeout accepted the independent work review's five advisory
findings and changed the checker as follows. None changes a result on
`1c18df9a`; every item still passes there.

| Finding | Correction |
|---|---|
| F1 (exit codes) | any exception raised outside an item (for example an archive member the extraction filter rejects, a Git timeout while the context is built) is a refusal, exit 2, not a traceback with exit 1; a report that cannot be written is also exit 2 and leaves no partial file |
| F2 (vacuous pass) | a frozen result that is neither an error nor a map now fails its item (`frozen_result_shape`) instead of being skipped silently |
| F3 (map digests) | each bounded rank and grade entry (launch, attempt, floor, and the rank worker) must carry the SHA-256 of H's bytes at its path (`bounded_entry_digest`, a reading; I.4 reading 12) |
| F4 (report determinism) | the ops doc now says only a passing report is byte-deterministic and free of scratch paths; a failing report's error text may embed the scratch path |
| F5 (comment) | the profile's comment names the three grading modules the constant pins (I.4 reading 13), not a `grad*` glob |

The helper digests pinned in the CLI were updated for the three changed
helpers, so the checker and report digests of the I.5 development run are
superseded; the closeout rerun on `1c18df9a` passed every item again, and
the O1 custodian run on the committed H gives the binding digests.

## Appendix J. R9: fixes after the O2 review of `9662dcc5`

The O2 independent review (`evidence/RC010-W5REC-O2-REVIEW-1.md`,
outside the repository) failed H `9662dcc5` on one blocker (B1). R9 fixes
B1, M2, M6, m1, m6, m7 and m18 in source with tests, writes the O1
sequencing rulings into sections 8.3 and 9 (M3, M5), and lists the rest as
disclosures or open points. R9 makes a new H. Every O1 and O2 artifact
bound to `9662dcc5` is superseded (J.5).

### J.1 Findings and where each is fixed

| Finding | Fix |
|---|---|
| B1 (one image for PG16 and the Python guests) | Envelope v2 runtime block with `database_image`, `guest_image` and `image_store` (`tools/w5_preflight_diagnostic_plan.py`); the database starts from `database_image` (`tools/run_w5_heldout_preflight_diagnostic.py` `bind_host`); P, W_x, V_x and init run from `guest_image` (`tools/w5_preflight_diagnostic_controller.py`); the successor caller's envelope schema literal moves to v2 (`tools/w5_heldout_successor_caller.py`), pinned to the plan's constant by a unit test; pre-spend database-argument check (`tools/w5_preflight_diagnostic_prespend.py`); section 5.1 |
| m18 (digest form) | Section 5.1 rule: each pin is the declared store's `.Id`; `image_store` is a closed field; the engine check is the O4 gate (section 9) |
| M2 (oversize witness, zero observations) | `observe_returned` (`tools/w5_rank_terminal_copied.py`) gives a returned non-witness outside the grade path one no-witness observation (reading J.R2); tests for the primary and the successor callers |
| M6 (no pre-spend check of the on-disk worker sources) | `check_worker_sources` in `prepare_run`, before the custody read, the census and the run root (section 5.4); the O4 gate (section 9) |
| m1 (`ba59405e` / `e3d1a711` naming) | Sections 5.2 and G.1, and a note after the G.2 quote |
| m6 (8192-byte terminal read) | `_TERMINAL_LIMIT = 16 * 1024` in `tools/w5_heldout_qualification_owner.py` |
| m7 (cleanup raise recorded as False) | Recorded as `None`; the floor is still not kept (reading J.R4) |
| M3 (D2 cannot run where ruled) | Section 8.3 (D2) and section 9 step O3b: D2 runs after the H prior-refresh record, before O7 |
| M5 (offers re-render at O2; wrong caller named) | Section 8.3 and section 9: the mailbox helper renders the offers at O3; O2 reviewed only the renderer; the offers are checked in the O3b review |
| M1 (no NATIVE10-C diagnostic envelope) | Not fixed in source; ruled P3 (J.6): the custodian builds the envelope on H during O1, and O2 review 2 reviews it before O3 |
| M4 (empty "complete" export allows teardown) | Not fixed in the repository (launcher, outside it); ruled P4 (J.6): closed by the launcher's `ledger_spend` behaviour, cited in section 3.3 |

### J.2 Plan disposition and plan-review findings

R9's plan was **amended**, not accepted as written:

- **F1:** section 8.3 says O2 reviewed the renderer and its H-only pins
  only, names the mailbox helper, and requires the O3 offers and their
  review records to be retained and checked in the O3b review.
- **F2:** the plan's two new engine operations (store and image
  identity) were dropped. The closed engine call set stays as the R5b2
  ruling fixed it; the engine-side image check is the custodian's O4 gate
  (reading J.R3).
- **F3:** R9 does not choose the guest image. Open point P1.
- **F4:** J.5 lists every superseded artifact.
- **F5:** the orchestration test was split; its fixtures moved to
  `w5_preflight_diagnostic_orchestration_fixtures.py`. The plan test's
  `prepare_run` cases moved to `w5_preflight_diagnostic_prepare.unit.test.py`
  with `w5_preflight_diagnostic_plan_fixtures.py`.
- **F6:** the primary operational caller has its own oversize test, and
  the new no-witness branch reads the copies under the same failure
  handling as the refused branch (`_no_witness`).
- **F7:** `check_worker_sources` takes the artifact verifier and the
  requirements deriver as keyword seams; the default is the frozen
  `verify_artifact_directory`, and one test runs that real verifier and
  requires its refusal of a generated directory to map to
  `w5_diagnostic_model_root`. `verify_capsule`'s bare codes map to
  `w5_diagnostic_worker_sources` or `w5_diagnostic_model_root`.
- **F8:** m7 is a reading (J.R4), not a schema change.
- **F9:** the v1 and single-image refusals are tested in the plan reader,
  the successor precheck and the generated diagnostic's `main`.
- **F10:** section 9's O3 step is corrected with section 8.3.
- **F11:** the three new test files and the new tool module are recorded
  only in two new cohort records,
  `zzzzzzzzzzzz.cloe_rc010_w5rec_r9.test_owners` and
  `zzzzzzzzzzzz.cloe_rc010_w5rec_r9.tools`; every existing record is
  byte-identical (B2 ruling), and the carry-forward check passes item
  4(c).

### J.3 Readings R9 adopted (questions for the prompter)

- **J.R1.** The init container runs from the guest image. The R5b2 open
  item said "from the same pinned image", when there was one image. The
  init program is Python, so it must use the guest image.
- **J.R2.** A returned owner result that `is_rank_terminal_witness` does
  not accept gets one no-witness observation (reading R8 of Appendix F),
  unless the run has already entered the grade path, which owns the
  attempt. The refusal is `w5_rank_terminal_witness_oversize` for bytes
  over the 16 KiB parse limit, otherwise
  `w5_rank_terminal_unwitnessed_return`. If the copies cannot be read, the
  copy failure's code is recorded instead, as for a refused witness.
- **J.R3.** No engine operation was added. Before the run root the
  controller checks only what it can check without an engine (database
  arguments, pins, on-disk sources). The image identity in the declared
  store is checked by the custodian at the O4 gate, and by the existing
  `Image ==` checks on created containers after the run root. A wrong
  store or pin form therefore still fails closed, but after the spend,
  unless the O4 gate catches it. (Superseded by ruling J.R3/F2, J.6: the
  O4 gate is mandatory, so the mismatch is refused before the spend.)
- **J.R4.** A raise in the rank and worker cleanup check is recorded as
  `process_cleanup_verified: null` (unknown), not `false`. The witness
  parser accepts null for this one field; the floor precheck requires
  `true`, so an unknown result still lowers the floor. The witness schema
  name is unchanged, as with ruling H2: no sealed run wrote a witness.
- **J.R5.** O3b may run while O4 to O6 proceed. Only O7 waits for its
  review.
- **J.R6.** A v1 diagnostic envelope is refused, not migrated. No sealed
  diagnostic ran under v1.

### J.4 Open points for the prompter

- **P1 (guest image pin).** O1 ruled the database image (attempt 1's
  PostgreSQL image). The guest image has no ruling. The candidate with
  provenance is the `sdk_image` of attempt 1's operational database plan
  (`tools/w5_heldout_operational_caller.py`), which attempt 1's runtime
  envelope pins as its owner plan. R9 does not bind the guest pin to that
  plan in code; the custodian's choice, and the check that it equals that
  plan's `sdk_image`, belong in the rebuilt O1 envelope and its review.
  Ruled: J.6, P1.
- **P2 (O4 engine store).** O1 ruled the database arguments byte for byte
  with attempt 1's. They embed `4b8c5fb1…`, which is a config digest, so
  O4 must declare `image_store: classic` and pin both images as config
  digests, on an engine using the classic store. The qualify probe showed
  the containerd store on the host engine, where both images report index
  digests. Running O4 there needs either a classic-store engine or a
  ruling to re-pin the database arguments in index-digest form.
  Ruled: J.6, P2.
- **P3 (M1).** NATIVE10-C needs a generated-cohort diagnostic envelope
  (v2) that binds `bind_attempt_1` on a generated cohort. It must be
  specified and reviewed before O3. Ruled: J.6, P3.
- **P4 (M4).** Whether the launcher keeps the supervisor whenever the
  ledger shows a spend and no manifest exists, or spec 3.3 states the
  residual. The launcher is outside the repository. Closed: J.6, P4.

**Other O2 minors, disclosed and not changed by R9.** m3 (grant
verification does not cover function `EXECUTE` and other privilege
kinds); m4 (P-chosen residual channels not listed in 5.3 and 5.6); m5
(attempt 1's own `cohort_sha256` not compared); m8 (two custody refusals
the spec does not list); m9 (an outbox publish failure and a
`BaseException` after the spend get no observation); m10 (no
qualification-home refusal on the successor's diagnostic-envelope path);
m11 to m13 and the launcher part of m16 (launcher, outside the
repository); m14 and m15 (values and digests for the re-review to pin);
m17 (the W4 attestation's closure is short of five unchanged `src/main`
modules). These stay disclosed for O2 review 2 (J.6).

### J.5 Re-pins and superseded artifacts

Every derived pin was regenerated, not hand-edited: the census with
`tools/w5_native_qualification_host_closure.py --write` then `--check`,
the role-source map's owner rows by the ops doc's re-render procedure.

| Pin | Before (`9662dcc5`) | After (R9) |
|---|---|---|
| Host import census file | `08ef1e33…` (657 members) | `8f366a6e…` (657 members) |
| `tools/w5_native_rank_exit_witness.py` row (census and owner) | `1a14ecff…` | `dadfbb62…` |
| `tools/w5_heldout_qualification_owner.py` owner row | `95cfe3b9…` | `ff0a0df2…` |
| Owner manifest | `71fc542d…` | `28082ec4…` |
| Role-source map file | `46e7b755…` | `f43bf9f2…` |
| Rank, grade, model manifests | `66461233…`, `7e939051…`, `98c44973…` | unchanged |
| Publication program members (H's own reader) | 791 | 791 |
| Retention inventory files, cohorts | 4682, 1967 | 4686, 1969 |

The diagnostic envelope's H-determined values (`diagnostic_program`,
`engine_call_set_sha256` and the rest) are recomputed by the custodian
from the new H, not pinned here.

Superseded by the new H, each needing a fresh O1 and O2: the frozen H
itself; the O1 diagnostic envelope `ae12fb62…` (and the custodian's
envelope builder, which must emit v2); the custodian carry-forward report
`e780c97e…` used as `item_7_check_sha256`; the census and map re-derive
report; launcher v2 and the H builder, which pin COMMIT and TREE and the
role-source map `46e7b755…` (`grade_source` `7e939051…` is unchanged);
and the W4 attestation's
intersection with the changed paths, which must be recomputed against the
new B..H path list.

### J.6 Prompter rulings on R9

Phase CLOE-RC010-W5REC-R9B (operator-approved by the CLOE v0.1.0
prompter) ran R9's gates on `5da2f893` and records these rulings. The
prompter's text, verbatim (prompter, 2026-12-18):

> ## R9 open points (prompter, 2026-12-18)
>
> R9 work committed as produced at `5da2f893` (gates not yet run; R9B runs them).
>
> - **J.R1 accepted.** The init container runs from `guest_image`.
> - **J.R2 accepted.** A returned non-witness outside the grade path gets one no-witness observation (`w5_rank_terminal_witness_oversize` over 16 KiB, else `w5_rank_terminal_unwitnessed_return`).
> - **J.R3 / F2 accepted.** No new engine operation. The custodian's O4 gate must record, from the engine that will run O4, the declared store and each pinned image's `.Id`, and refuse O4 on any mismatch. This gate is mandatory, not advisory.
> - **J.R4 / F5 accepted.** `process_cleanup_verified: null` means unknown; the floor precheck still requires `true`. Witness schema name unchanged (no sealed run wrote a witness).
> - **J.R5 accepted.** O3b may overlap O4–O6; only O7 waits for its review.
> - **J.R6 accepted.** v1 diagnostic envelopes are refused, not migrated.
> - **P1 ruled.** `guest_image` = the `sdk_image` of attempt 1's operational database plan. The custodian's rebuilt O1 envelope pins it and records the equality check against that plan; O2 review 2 verifies it.
> - **P2 ruled.** O4 keeps the database arguments byte-identical with attempt 1, so O4 runs with `image_store: classic`. The custodian configures the D2 inner engine with the containerd snapshotter disabled (classic store) and, at O3, verifies that both pinned images report the pinned config digests there (database `4b8c5fb1…`). If a classic-store inner engine cannot be produced, O4 stops and a new ruling re-pinning the arguments in index-digest form is required before O4; it is not to be improvised.
> - **P3 ruled (reaffirms M1).** The custodian builds the NATIVE10-C generated-cohort diagnostic envelope (v2, binding `bind_attempt_1` on a generated cohort) on the new H during O1; O2 review 2 reviews it before O3.
> - **P4 closed.** The out-of-tree launcher (`eccca0a7…`) already keeps the supervisor whenever the ledger shows a spend and no export manifest (M4 `ledger_spend`); spec 3.3 should cite that behaviour rather than a residual.
> - **Other O2 minors** (m3, m4, m5, m8–m17) stay disclosed for O2 review 2; none blocks R9B.

Where each ruling applies:

| Ruling | Effect |
|---|---|
| J.R1 | Reading J.R1 (J.3) stands as adopted; no change. |
| J.R2 | Reading J.R2 (J.3) stands as adopted; no change. |
| J.R3 / F2 | Reading J.R3 stands, and the section 9 O4 gate is **mandatory**: from the engine that will run O4 it records the declared store and each pinned image's `.Id`, and O4 is refused on any mismatch. J.3's clause "unless the O4 gate catches it" is superseded: the gate always runs, so a wrong store or pin form is refused before the spend. Section 5.1 cites this ruling. |
| J.R4 / F5 | Reading J.R4 (J.3) stands as adopted: `null` means unknown and the floor precheck still requires `true`; the witness schema name is unchanged. |
| J.R5 | Reading J.R5 (J.3) and section 9 step O3b stand; no change. |
| J.R6 | Reading J.R6 (J.3) stands; v1 envelopes are refused. |
| P1 | `guest_image` is the `sdk_image` of attempt 1's operational database plan. The rebuilt O1 envelope pins it and records the equality check; O2 review 2 verifies it (section 5.6, J.4 P1). |
| P2 | O4 runs with `image_store: classic` and the database arguments byte-identical with attempt 1. The custodian configures the D2 inner engine with the containerd snapshotter disabled and checks at O3 that both pinned images report their pinned config digests there. If that engine cannot be produced, O4 stops until a new ruling re-pins the arguments in index-digest form (J.4 P2). Section 9 step O3 states this check. Open for O2 review 2: the D2 rehearsal itself runs at O3b, and the ruling does not say that O4 runs on that inner engine; the mandatory O4 gate (J.R3) checks whichever engine runs O4. |
| P3 | The custodian builds the NATIVE10-C generated-cohort diagnostic envelope on H during O1, and O2 review 2 reviews it before O3 (sections 8.3 and J.1 M1, J.4 P3). |
| P4 | Closed. Section 3.3 (D2) cites the launcher's `ledger_spend` behaviour; no residual is stated (J.1 M4, J.4 P4). |
| Other O2 minors | m3, m4, m5 and m8 to m17 stay disclosed for O2 review 2 (J.4); none blocks R9B. |

None of these rulings changes source, a frozen record shape (section 6),
the attempt 1 record (section 1), the witness schema name or the v2
envelope's field set.

### J.7 Prompter rulings on NATIVE10-A (R10)

NATIVE10-A refused, 2026-12-18. The O3 native leg NATIVE10-A (section 8.3)
ran once on H `89d50914`. The guest ended `inconclusive_floor`, with
cleanup proven and 72/0/0 slots, but the host refused the floor for two
reasons:

- **(a) Floor conditions.** They were `[F5_multi_entry_file,
  F8_record_tokens]`, not `F5` alone. R7's 96-line `oak/specimen_11.py`
  gave its whole-file `python.module` semantic record about 571 tokens,
  and F8 fires above 512 (`tools/retrieval_w5_matched_floor.py`). The R7
  tests fixed every token count at 8 and never tokenized the fixture.
- **(b) Rank-authority census.** The rank-terminal witness required the
  rank authority to hold exactly the reservation and the terminal. But
  `execute_rank` publishes `native-custody-<plan>.json` before ranking, so
  the census returned `w5_rank_floor_rank_authority`. The R3b floor tests
  never published that file. The same witness runs on the operational
  native path, so every genuine native floor would have been lowered to
  `technical_failure`.

Because the witness refused first, the host's row and chain checks
(`verify_floor_rows`, `verify_floor_chain`) and the grade-authority and
assessment emptiness checks never ran natively.

Phase CLOE-RC010-W5REC-R10 (operator-approved by the CLOE v0.1.0
prompter under maintainer delegation) records these rulings. The
prompter's text, verbatim:

> PROMPTER RULINGS (binding; record them in the spec's recovery rulings appendix alongside J.6, citing 'NATIVE10-A refused, 2026-12-18'):
>
> N10-1. Amend spec 3.3: at the floor precheck the rank authority holds exactly reservation-<plan>.json, native-custody-<plan>.json and terminal-<plan>.json; nothing else is tolerated. Change the witness check to that exact set. Search for every other place (code, spec, ops doc, ADR 0244, tests, the generated and operational paths, the grading handoff) that states or enforces a census of the rank authority and make them consistent; report each.
>
> N10-2. Fix the generated floor fixture only (F8 rule unchanged): oak/specimen_11.py must still project exactly two lexical entries under the production chunker (so floor conditions stay exactly F5_multi_entry_file), and every semantic record of every population file in the floor cohort must be provably at most 400 tokens. A suggested shape: keep 96 lines but make them nearly token-free (e.g. the short head, blank lines, then a few short comment lines); check build_file_chunks still gives [(1,80),(81,96)] with production limits. Re-pin everything that depends on the cohort (cohort/commitment digests, the floor commitment accepted by require_native_qualification_commitment, docs and README values, the docstring, tests). The native cohort must not change.
>
> Proof without a native run: add a unit test that, for every semantic record the floor cohort produces (use the product's own descriptor/admission path to build the records and encode_model_text for the text), asserts len(model_text) + 2 <= 400. Justify in the test docstring why that bounds the token count (BERT WordPiece: normalization does not lengthen ASCII text; each pre-token yields at least one character per sub-token, or one [UNK]; plus [CLS]/[SEP]); if the fixture text is not pure ASCII, make it so. If the test image used by tools/run_tests.py has the tokenizers package and the pinned model's tokenizer.json is available to tests without network, also add an exact-count test; otherwise say so.
>
> N10-3. Add a floor-witness test that publishes the custody file the way the real rank entry does (through execute_rank, or a fixture that calls publish_rank_custody) and drives issue_rank_terminal_evidence through the full floor path, so that the census, verify_floor_rows, verify_floor_chain and the grade-authority and assessment checks all run and pass on a genuine floor, and each refuses on a one-member perturbation (extra member, missing custody file, non-empty grade authority, non-empty assessment).
>
> Also: correct the stale '1200-second' publication deadline wording if present in docs (the publication pin is 240 s), and change nothing else.

Where each ruling applies:

| Ruling | Effect |
|---|---|
| N10-1 | `_floor_precheck` in `tools/w5_native_rank_exit_witness.py` requires exactly the three members; the refusal code is unchanged (`w5_rank_floor_rank_authority`). Section 3.3 states the three-member census, and the ops doc's "Rank-terminal witness (W5REC-R3b)" section gains the same clause. |
| N10-2 | `tools/w5_generated_floor_cohort.py`: `FLOOR_LINES = 81`, and the floor file is one short function, 79 blank lines and one comment, all ASCII. The docstring now gives the measured reason instead of the unchecked token claim. The F8 rule is unchanged, and so is the native cohort (`c595795d…`, byte-identical; a unit test rebuilds it). |
| N10-2 proof | `test_every_floor_cohort_semantic_record_is_provably_at_most_400_tokens` in `w5_generated_floor_cohort.unit.test.py` (details below). |
| N10-3 | `GeneratedRank.run` (`w5_rank_floor_fixtures.py`) publishes the custody envelope with the real `publish_rank_custody` before `run_matched_ranking`, as `execute_rank` does. `w5_rank_floor_journal.unit.test.py` adds a genuine-floor test, four one-member perturbations, a `missing-custody` forged variant, and a source check that `execute_rank` publishes custody to `RANK_AUTHORITY` before it ranks there. |
| 1200-second wording | Not present. The only "1,200-second" phrases are body-study lifetimes (`tools/runner_body_study.py`, `tools/runner_pgvector_study.py`, `docs/specs/cloe-w5-supplement-study-v1.md`), which are unrelated. The ops doc already states the 240-second publication wait. Nothing changed. |

**N10-1 census search.** Every place that states or enforces a census of
the rank authority, and what R10 did with it:

| Place | What it does | R10 |
|---|---|---|
| `w5_native_rank_exit_witness._floor_precheck` | Enforces the floor census | Changed to the three members |
| Section 3.3 (floor precheck list) | States the census | Amended |
| Ops doc, "Rank-terminal witness (W5REC-R3b)" | Listed the codes, stated no census | Census clause added |
| ADR 0244 | States no rank-authority census | Unchanged |
| `w5_native_sequential_supervisor` (before launch) | Requires an empty rank and grade authority | Consistent (the precondition before any member exists); unchanged |
| `w5_generated_role_config`, `w5_preflight_diagnostic_composition` | Require empty roots before a run | Consistent; unchanged |
| `retrieval_w5_matched_launch` | Publishes the reservation, then the terminal | Unchanged |
| `w5_native_rank_entry.execute_rank` / `w5_rank_custody_envelope` | Publishes, and reads by name, the custody file | Unchanged (frozen reader) |
| `w5_heldout_qualification_owner`, `w5_generated_rank_interrupt_probe` | Read the reservation and terminal by name | Unchanged |
| `w5_generated_grade_predecessor`, grading handoff (`retrieval_w5_matched_grading_handoff`) | Read the terminal, reservation and custody by name; no listing | Unchanged |
| `w5_rank_evidence_custody.copy_rank_evidence` | Copies only the terminal from the authority | Unchanged |
| Generated and operational native paths | Both reach the same witness through `run_native_supervisor` | No other change needed |
| Tests | The `rank-authority` forged variant (extra member) stays; `missing-custody` and the R10 tests are added; `w5_rank_terminal_witness.unit.test.py`'s floor cases stop at `journal_absent`, before the census | Unchanged apart from the R10 additions |

No other census of the rank authority's members was found.

**N10-2 shape: a recorded deviation from the suggested shape.** The
suggested 96-line shape cannot pass the required proof while keeping the
R7 head, and leaves almost no margin without it:

- The model text is a JSON object (`encode_model_text`). Its fixed part
  for this file (`v`, `canonical_key`, `kind`, `display_name`,
  `source_relative_path` and the keys) is about 186 characters.
- JSON writes each line break as the two characters `\n`, so 96 lines
  cost at least 192 more characters.
- That gives at least 378 characters before any content (`len + 2` about
  380), leaving about 20 characters for the file's content. The R7 head
  alone (66 characters) brings `len + 2` to about 446.

The binding rules are two lexical entries and the 400 bound, so R10 uses
81 lines instead, which keeps a short function and leaves a wide margin
(closeout correction of work-review finding F1: an earlier draft said the
96-line shape could not pass at all). The measured results:

| Check | Result |
|---|---|
| `build_file_chunks`, production limits | `[(1, 80), (81, 81)]` |
| Second chunk | One comment line. NATIVE10-A's second chunk was all comments and F5 fired, so a comment-only chunk counts. |
| Longest record: the whole-file module record (1..81) | 374 characters (`len + 2` = 376) |
| Other records | At most 270 characters |
| Records | 48: a module and a function record per population file |
| Exclusions | The 24 `file:` nodes (`public_text_span_invalid`), the same on every population file and backend |

**The proof test.**

- It publishes the 24 population files with SQLite (`write_body_home`,
  `publish_body_fixture`) and builds the records with
  `prepare_public_text_generation` and `matched_document_records`.
- It re-derives each text from its descriptor with `map_excerpt` and
  `encode_model_text`, as `_require_request_documents` does.
- It also bounds every fusion query (the task clues
  `matched_worker_queries` sends). F8 takes the maximum over documents
  and queries, so the expectation that F5 alone fires also rests on the
  queries; they are the native cohort's, unchanged.
- It asserts that every text is ASCII and that `len(text) + 2 <= 400`.

The docstring gives the bound and states its premise as an assumption.
The pinned `BAAI/bge-small-en-v1.5` tokenizer is taken to be BERT
WordPiece. Nothing in the repository shows this, because there is no
`tokenizer.json`; the tokenizer identity is pinned in the guest
retention records.

**No exact token-count test.** The `tokenizers` package is not installed
in the environment `tools/run_tests.py` uses: it is not in
`pyproject.toml`'s extras, and the uv-locked development venv lacks it.
No `tokenizer.json` is available to tests without network access.

**Plan disposition.** R10's plan was **amended**:

- **Shape.** The plan's 81-line shape was adopted, replacing the
  suggested 96-line shape, for the reason above.
- **"Nothing excluded".** The plan's assertion was wrong. The test
  asserts the exact 24 `file:` exclusions instead.
- **Review findings.**
  - **F1:** fusion queries are bounded too.
  - **F2:** the comment-only second chunk is cited above.
  - **F3:** the census prediction was confirmed: only the witness row,
    657 members.
  - **F4:** the tokenizer premise is stated as an assumption.
  - **F5:** every old floor value (evaluation `db02856c…`, frame
    `d13a7e22…`, grading `26699358…`, cohort `d870b4b2…`, file
    `d823df30…`) was searched for across the checkout. Only the
    operational caller pin held one.
  - **F6:** `ci/betterleaks_config.unit.test.py` was added to the gate.
  - **F7:** the custody file now appears in every `GeneratedRank` rank
    authority, including the complete-ranking, T7 and F8 runs of
    `w5_heldout_operational_*` and `w5_generated_floor_*`. Those modules
    are in the scoped gate.
  - **F8:** the `verify_floor_rows` and `verify_floor_chain` spies patch
    the `w5_rank_floor_journal` module globals, and
    `witness.floor_precheck` is asserted directly.
  - **F9:** the ops doc's "Below-floor cohort" bullet says the file
    replaces the native one, and names the proof test.

**Re-pins.** Every derived pin was regenerated, not hand-edited: the
census with `--write` then `--check`, and the role-source map's owner
rows by the ops doc's re-render procedure.

| Pin | Before (`89d50914`) | After (R10) |
|---|---|---|
| Floor commitment `evaluation_sha256` | `db02856c…` | `0e442e3b…` |
| Floor commitment `frame_sha256` | `d13a7e22…` | `a975031d…` |
| Floor commitment `grading_sha256` | `26699358…` | `28520b75…` |
| Floor commitment `cases_sha256` | `78f34627…` | unchanged |
| Floor cohort digest (`FLOOR_QUALIFICATION_COHORT_SHA256`; `require_native_qualification_commitment` derives the commitment at run time, with no literal pin) | `d870b4b2…` | `b61c5f59…` |
| Floor file `oak/specimen_11.py` | `d823df30…` (993 bytes) | `881765a0…` (107 bytes) |
| Native commitment | `c595795d…` | unchanged |
| `tools/w5_generated_floor_cohort.py` owner row | `6f2a0660…` | `5bc6fda0…` |
| `tools/w5_native_rank_exit_witness.py` row (census and owner) | `dadfbb62…` | `886e21c8…` |
| Owner manifest | `28082ec4…` | `6a1f71fc…` |
| Role-source map file | `f43bf9f2…` | `5cfa2d49…` |
| Host import census file | `8f366a6e…` (657 members) | `5c0e57b3…` (657 members) |
| Rank, grade, model manifests | `66461233…`, `7e939051…`, `98c44973…` | unchanged |

No README or other doc pinned the floor cohort digests.

**Superseded by R10's commit**, as in J.5: any O1 or O2 artifact bound to
H `89d50914` or to the values above. That includes envelopes or reviews
that pin COMMIT, TREE, the role-source map `f43bf9f2…` or the floor cohort
`d870b4b2…`. NATIVE10-A's record on `89d50914` stays a refused record and
is not rewritten.

**Not verified without a native run:**

- the exact token counts (no tokenizer is available to tests);
- that PostgreSQL yields the same model texts and descriptor spans as the
  SQLite publication the proof test uses. The test assumes extraction and
  model text do not depend on the database backend; NATIVE10-A ranks
  against PostgreSQL, so its rerun is the check for this premise
  (closeout addition, work-review finding F2);
- that a native run of the new cohort reports `F5_multi_entry_file`
  alone;
- that the production lexical generation counts the mostly blank first
  chunk as one entry. The chunker and NATIVE10-A's comment-only second
  chunk both support this.

None of these rulings changes the witness schema name, a frozen record
shape (section 6), the F8 rule, the native cohort or the attempt 1
record.

## Appendix K. R11: NATIVE10-C publication scope fix

Phase CLOE-RC010-W5REC-R11 (implementation and testing, operator-approved
by the CLOE v0.1.0 prompter under delegated authority) fixes the defect
that the native NATIVE10-C run found on H `7a2beb95` (2026-12-18). Section
8.3 records the finding. Section 5.2 describes the diagnostic's new
publication entry, and section 5.3 the refusal sibling.

### K.1 What R11 changed

| Path | Change |
|---|---|
| `tools/w5_preflight_diagnostic_publisher.py` (new) | `prepare_diagnostic_postgres_publication(kind=...)`, the diagnostic plan schema and `kind`, `run_diagnostic_publisher_child`, `main`, `DIAGNOSTIC_BOOTSTRAP`, `relay_main`, and the parent's `relay_publisher_refusal` |
| `tools/w5_preflight_diagnostic_refusal.py` (new) | `refusal_code`, `RelayedRefusal`, the child refusal member, and the closed `refusal.json` record and validator |
| `tools/w5_preflight_diagnostic_composition.py` | The plan schema and `kind` substitution, `diagnostic_publisher_command`, and the docstring |
| `tools/w5_preflight_diagnostic_controller.py` | Captures the closed code of each `publication` and `cleanup_unverified` failure, and writes `refusal.json` |
| `tools/run_w5_heldout_preflight_diagnostic.py` | `bind_host.publish` relays the child's code when the publisher run fails |
| `tools/ci/python_retention_inventory.json` | Four `files` entries and two cohort records (`zzzzzzzzzzzz.cloe_rc010_w5rec_r11.{test_owners,tools}`); additions only |
| Tests | Two new files (`w5_preflight_diagnostic_publisher.unit.test.py`, `w5_preflight_diagnostic_refusal.unit.test.py`). The composition test's bounds gain `_PLAN` and the `publisher_command` bound |

No `PUBLICATION_PROGRAM` file, census member, role-map member, operational
module, ledger schema or record shape changed.

### K.2 Plan disposition and plan-review findings

R11's plan was **amended**. The plan's approach stands: a scoped entry and
child in new diagnostic modules, a sibling member for the code, and the
listed tests, re-pins and docs. It was amended for every review finding
and in three smaller places.

| Finding | Disposition |
|---|---|
| F1 (the relay garbles the code) | Accepted. The parent re-raises the child's stored code unchanged as a `RelayedRefusal`, and `refusal_code` reads that first, so no code is wrapped twice. Tests keep `matched_input:w5_heldout_pg_publication_scope` and `OSError` through the relay. |
| F2 (a publication code can be lost) | Accepted. `refusal.json` keeps an ordered list of failed coded stages, so a publication code survives a later teardown failure. The last stage is the record's cause. A test covers publish failure followed by removal failure. |
| F3 (the held-out diagnostic no longer runs the frozen child) | Accepted as reading K.R5. The text bounds also cover the child's `main` and `DIAGNOSTIC_BOOTSTRAP`. |
| F4 (the restart note ignores the cap) | Accepted. Section 9 states that the refused NATIVE10-C run does not count toward the cap of four. |
| F5 (the child's refusal write needs guards) | Accepted. The child writes only after `verify_work_root`, through `publish_member` (exclusive, no symbolic link). The parent reads at most 1 KiB, requires canonical JSON with exactly `schema` and `code`, and relays only on `w5_generated_pg_publisher_failed`. |
| F6 (the new entry skips the factory check) | Accepted as a disclosure in readings K.R3 and K.R4. |
| F7 (name the integration tests) | Accepted. K.6 names each integration file R9B ran. None ran in R11. |

The three other amendments:

- `relay_main` wraps `main`, so that `main` stays text-bound to the frozen
  one.
- `diagnostic_publisher_command` lives in the composition, the parent
  side, so the child imports nothing from the catalog publisher.
- Plan item "commit, then run the carry-forward check on HEAD" is
  deferred. This stage's dispatcher owns Git publication, so R11 makes no
  commit. K.6 states what was run in its place.

### K.3 Readings R11 adopted (questions for the prompter)

- **K.R1: a sibling member, not a record field.** The record is the
  ledger member that `w5_recovery_records` and `w5_recovery_review`
  validate. The successor closure puts those modules in item 7's member
  map. A new record field would therefore change the ledger schema, add an
  item 7 differing member and move the `publication_inputs` `head_sha256`
  pin. `refusal.json` sits in the run root instead, and no ledger reader
  sees it. The task allowed this "closed sibling member" form.
- **K.R2: codes for host-observed causes only.** `refusal.json` is
  written only for `publication` and `cleanup_unverified`. P chooses
  whether and how its own stages fail. Naming the controller check that
  refused a P-influenced stage would widen the section 5.3 residual
  channel that P controls. The task's minimum ("at least publication") is
  met. Publication fails before P runs, so its code varies freely. A
  `cleanup_unverified` failure can follow P's stages: P shares the
  database's network namespace through its login, so it could make the
  frozen database owner's removal fail in different ways. Its code is
  therefore always the constant `matched_input:w5_diagnostic_cleanup`, and
  P gains no channel beyond the cause itself, which predates R11. This
  constant was the closeout's response to work-review finding 2.
- **K.R3: the kind is derived from the commitment, then re-checked.** The
  composition sets `kind` from the commitment digest. The child's
  `native10c` branch requires that digest to equal
  `NATIVE_QUALIFICATION_COHORT` exactly. That is narrower than
  `require_native_qualification_commitment`, which also accepts the floor
  cohort. The branch does not apply the factory-issued input check of
  `prepare_native_qualification_postgres_publication`
  (`fixture.inputs.is_factory_issued()`), because the child's fixture
  carries no inputs object. The frozen child has the same shape. The
  commitment is bound instead by three things: the plan digest the parent
  approves in argv, the composition's custody digest checks, and
  `read_heldout_bodies`.
- **K.R4: new modules, because the 11 files are frozen.**
  `w5_heldout_publisher_child.py` and `w5_generated_postgres_publication.py`
  are `PUBLICATION_PROGRAM` files that must stay byte-identical. The new
  module imports the private `_prepare_generated_publication` from
  `w5_generated_postgres_publication.py`; it reads that file and never
  changes it.
- **K.R5: every diagnostic now runs the diagnostic child.** This includes
  O4 on the sealed cohort. For a held-out commitment the kind is
  `operational`, so the prepare call is the frozen
  `prepare_heldout_postgres_publication`, guard included. But the process
  that calls it is `run_diagnostic_publisher_child` under
  `DIAGNOSTIC_BOOTSTRAP`, not the frozen child under `BOOTSTRAP`. That
  extends R5b2 ruling S1's bounded composition to the child. The child is
  the frozen child modulo the listed text bounds, not the frozen child
  itself.
- **K.R6: what the relay trusts.** The child's refusal member is written
  by host code that runs as the controller's own user in the
  controller's private work root, not by a guest. The parent reads it only
  after the child failed, and only as one closed code.

### K.4 Re-pins

Every value below was recomputed mechanically at `7a2beb95` (from `git
archive`, under that tree's own code) and on R11's working tree. The
census was checked with `--check`, and the role map's owner rows were
re-derived from `closure_members(repo, OWNER_ENTRIES)`.

| Pin | Before (`7a2beb95`) | After (R11) |
|---|---|---|
| `diagnostic_program`: `run_w5_heldout_preflight_diagnostic.py` | `c86d7202…` | `d1977ef0…` |
| `diagnostic_program`: `w5_preflight_diagnostic_composition.py` | `aa469eef…` | `8167de26…` |
| `diagnostic_program`: `w5_preflight_diagnostic_controller.py` | `e57045b1…` | `b1e836c3…` |
| `diagnostic_program`: `w5_preflight_diagnostic_publisher.py` | absent | `5cf99a61…` |
| `diagnostic_program`: `w5_preflight_diagnostic_refusal.py` | absent | `6c997b6e…` |
| `diagnostic_program`: the other 17 members (20 at `7a2beb95`, 22 after R11) | unchanged | unchanged |
| Capsule manifests (measurement, verifier) | `85bd2e0a…`, `4e1ddbcc…` | unchanged |
| `init_program_sha256`, `grants_sha256`, `engine_call_set_sha256` | `ca174238…`, `2388c200…`, `2c05123e…` | unchanged |
| Publication program members (H's own reader) | 791 | 791 |
| `publication_inputs_sha256` (native commitment) | `f7fa0e9d…` | unchanged |
| Host import census file | `5c0e57b3…` | unchanged (`--check` passes) |
| Role-source map file; owner rows (239 owner-closure members) | `5cfa2d49…` | unchanged; every owner row equals its recomputed digest |
| Owner manifest; rank, grade, model manifests | `6a1f71fc…`; `66461233…`, `7e939051…`, `98c44973…` | unchanged (the map is byte-identical) |
| Floor cohort (`FLOOR_QUALIFICATION_COHORT_SHA256`); native commitment | `b61c5f59…`; `c595795d…` | unchanged |
| Retention inventory file | `1a46bfc9…` | `c724bf1d…` |
| Retention inventory `files`, `cohorts` | 4686, 1969 | 4690, 1971 |

The diagnostic envelope pins `diagnostic_program`. The custodian
recomputes it from the new H, including NATIVE10-C's generated-cohort
envelope. The builder's other inputs (`generated_attempt_1_envelope`, the
attempt-1 pins and the generated ledgers) are unchanged.

**Superseded by R11's new H**, as in J.5 and J.7: any O1, O2 or O3
artifact bound to H `7a2beb95`. That covers:

- the O1 diagnostic envelopes, including NATIVE10-C's, whose
  `diagnostic_program` changes;
- the carry-forward report used as `item_7_check_sha256`;
- the census and map re-derive report;
- the launcher revision and the H builder pinning COMMIT and TREE;
- the O2 review;
- every NATIVE10 record on `7a2beb95`.

NATIVE10-C's record on `7a2beb95` stays a refused record in its own
generated ledgers and is not rewritten (section 9, restart after
W5REC-R11).

### K.5 What is not verified without a native run

- The diagnostic child beyond the first psql call: the identity query,
  the PostgreSQL publication, the lexical generation, the candidate schema
  and the study relations, run natively on NATIVE10-C's cohort.
- The child's refusal member under `nsenter` on the Linux host: its
  write in the child's working directory and the parent's relay after a
  real nonzero exit.
- That NATIVE10-C then completes with every condition false (section
  8.3); only its rerun at O3 shows that.

### K.6 Verification scope

- **Unit:** the scoped unit gate runs through `tools/run_tests.py` with
  `--no-coverage`. It covers every unit file under
  `src/test/unit/python/tools/` and `tools/ci/` whose name contains
  `w5`, `matched` or `retention`, the two new files included, plus
  `ci/betterleaks_config.unit.test.py`.
- **Integration: not run.** The phase forbids Docker, and
  `tools/run_tests.py --suite int` always runs in the Docker-backed
  sandbox. R9B's closeout names counts, not files: 2 W5 diagnostic files
  and 4 matched-ranking files. These are the six W5 integration files in
  this checkout that match those counts, and none of them ran here:
  - `src/test/int/python/tools/w5_preflight_diagnostic_fit.int.test.py`;
  - `src/test/int/python/tools/w5_preflight_diagnostic_orchestration.int.test.py`;
  - `src/test/int/python/tools/retrieval_w5_matched_adapter.int.test.py`;
  - `src/test/int/python/tools/retrieval_w5_matched_authority.int.test.py`;
  - `src/test/int/python/tools/retrieval_w5_matched_dry.int.test.py`;
  - `src/test/int/python/tools/retrieval_w5_matched_grading.int.test.py`.
- **Carry-forward.** The checker takes a commit, and R11 makes none, so
  it was run in two ways. The real checker ran on `7a2beb95` as the
  baseline. Then its item functions (`evaluate`) were evaluated with the
  head side replaced by an extraction of R11's working tree. That second
  run is a development result. The custodian's run on the committed H at
  O1 is the authority.
  - On `7a2beb95`, all 11 items pass. The run exits 3 because the
    checkout is not clean.
  - On the working tree, all 11 items pass. Items 1 and 2 still read H2
    through `git`, so item 2 was also checked directly:
    `git diff --name-only 43d6659c` over its pathspec, plus untracked
    files there, lists nothing.
  - Item 7's own digest, `fb8f1bd3…`, is identical on both trees. The
    whole report, and therefore `item_7_check_sha256`, still changes with
    H's commit and tree.

### K.7 W5REC-R12: the guest handoff of the diagnostic's publications

Phase CLOE-RC010-W5REC-R12 (implementation and testing, operator-approved
by the CLOE v0.1.0 prompter under delegated authority) fixes the defect
that NATIVE10-C diagnostic 1 found on H `b9caf7d9` (2026-12-18). Section
8.3 records the finding, and section 5.2 the handoff.

| Path | Change |
|---|---|
| `tools/run_w5_heldout_preflight_diagnostic.py` | `bind_host.publish` calls `give_generated_publications_to_guest(mounts['rank']['/publications'], **guest)` after `check_published_files` and before `retire_generated_publisher`; the import and the docstring |
| `src/test/unit/python/tools/w5_preflight_diagnostic_prepare.unit.test.py` | Two behavioural tests of `publish` (below) |
| `src/test/unit/python/tools/w5_preflight_diagnostic_publisher.unit.test.py` | One structural test of `publish`'s step order |
| `src/test/int/python/tools/w5_preflight_diagnostic_orchestration.int.test.py` | One euid-0 test of the handoff and the guest's reads |

No new file, no `src/main` change, no wheel input and no
retention-inventory change. The generated-qualification runner path, its
census and its closure are untouched.

The handoff's preconditions hold where it is called:

- The root is the one `guest_root` made: absolute, resolved, a directory,
  0700, owned by the guest uid and gid, under the resolved run root.
- Its only children are the three members: the composition's two writes
  and the child's one. The diagnostic's study inputs write only
  `/evaluator` and the work root, and the rank configuration goes to
  `rank-config-unmounted`.
- Each member is written by root on the run root's file system, by the
  same functions the primary flows run before their own handoff. They are
  therefore directories or single-link regular files owned by euid, on the
  root's device.
- Nothing later writes under `/publications`. The rest of `publish` writes
  the database, `measurement-config` and `controls`. `run_stages` writes
  only `*-source`, `measurement-*`, `mode-*` and `worker`. P mounts
  `/publications` read-only.

**Tests.** Each fails on `b9caf7d9`'s entry and passes on R12's (checked
by running them against `git show b9caf7d9:<entry>` and then the fix):

- `test_publish_hands_the_publications_to_the_guest_before_retiring_the_publisher`
  runs the real `bind_host` and `publish` through `own_database`, with
  fakes for the database owner, its supervision and the publisher child.
  The real `guest_root`, guest member publisher and handoff run. The fake
  child writes the three members 0755 and 0644. The test asserts the step
  order (publisher, check, handoff, retire, grant, configuration), the
  handoff's arguments, and that every member is the guest's, 0700 or
  0600, when the publisher is retired. Under euid 0 the guest is 1000:1000,
  so the owner really changes. Otherwise the guest is the test's own uid
  and gid, so only the modes change.
- `test_publish_refuses_a_stray_publication_member_before_retirement`: a
  fourth member refuses with `w5_generated_publication_guest_root`, and
  nothing is retired.
- `test_the_entry_hands_the_publications_to_the_guest_between_the_check_and_retirement`
  pins the call by structure: one call, with exactly those arguments,
  after `bind_publisher` and `check_published_files`, and before
  `retire_generated_publisher`, `grant_measurement_login`,
  `prepare_measurement_configuration` and `bind_guest_member_publisher`.
- `test_p_reads_the_publications_the_diagnostic_wrote_as_root_only_after_the_handoff`
  (integration) runs only under euid 0 on Linux, which is the integration
  sandbox. It writes the members as root with the composition's own
  writers (`write_body_home`, `publish_body_fixture`,
  `stage_generated_retained_publication`) plus one root-owned
  PostgreSQL-attempts file. A forked child then enters the root with
  `chroot`, drops to 1000:1000 (which clears every capability) and opens
  every member. Before the handoff the child gets `PermissionError`.
  After it, the child reads every member.

**Plan disposition.** R12's plan was **amended**. Its approach stands:
one call in `publish`, an audit, a static grant check, tests, docs and
gates. It was amended for every plan-review finding:

| Finding | Disposition |
|---|---|
| F1 (an integration test is possible) | Accepted. `--suite int` runs in the privileged sandbox, whose scratch is root-owned 0700. The integration test above runs there as euid 0. It is added to the existing orchestration file, so the inventory is unchanged. |
| F2 (no test calls the real handoff as root) | Accepted. The plan's claim that the role-provision tests cover ownership changes is dropped: they replace the handoff with a no-op. The unit test uses 1000:1000 under euid 0, and the integration test exercises the real change of owner. |
| F3 (harness gaps) | Accepted. The unit test picks its guest by euid, calls `publish` through `own_database` with a fake `run_owned_database`, and uses a hex `sqlite_route_sha256`. |
| F4 (pin the order by structure) | Accepted, as the structural test above. |
| F5 (tmpfs mounts) | Accepted. K.8 lists `/scratch` and `/dev/mqueue`. |
| F6 (what "no gap" rests on) | Accepted. K.8 states it. |

The stale comment on `CODED_CAUSES`
(`tools/w5_preflight_diagnostic_refusal.py:29`, "whose failing stage P
cannot influence", which reading K.R2 contradicts for
`cleanup_unverified`) is in a file R12 does not touch. The task fixes it
only in a touched file, so it is left and reported. The comment at the
`refusals` declaration in the controller is accurate.

### K.8 Audit: every tree a diagnostic guest mounts, and P's grants

Guests: P (both stages) and V_x run as the guest uid and gid with every
capability dropped; W_x runs the model role's profile; the init container
runs as `0:0` with only `CHOWN`. Paths are relative to the run root.
"Guest" means the envelope's guest uid and gid.

| Tree → guest target | Written by | Owner, mode | Primary-flow analogue |
|---|---|---|---|
| `publication/publications` → P `/publications` (read-only) | `guest_root` | guest, 0700 | rank `/publications` root (`allocate_generated_role_roots`) |
| its members `sqlite-local`, `sqlite-attempts`, `postgres-attempts`, recursively | composition and publisher child, as euid 0 | root, 0700 and 0600 at `b9caf7d9`; **guest, 0700 and 0600 after R12** | `give_generated_publications_to_guest` (`w5_heldout_role_provision.py:64`, `w5_generated_rehearsal_owner.py:79`) |
| `publication/evaluator` → P `/evaluator` (read-only) | `guest_root`, then `bind_guest_member_publisher` | guest, 0700 and 0600 | rank `/evaluator`, same publisher |
| `publication/measurement-config` → P `/postgres-config` (read-only) | `guest_root`, then `prepare_measurement_configuration` through the guest publisher | guest, 0700 and 0600 (`body.cloe.toml`, `pgpass.secret`) | rank `/postgres-config` (`prepare_generated_role_configurations`) |
| `publication/controls` → P `/controls` (read-only) | `guest_root`, then the guest publisher | guest, 0700 and 0600 | rank `/controls` |
| `publication/rank-config-unmounted` | `guest_root`, then the frozen body | guest, 0700 and 0600; never mounted | rank `/postgres-config` |
| `measurement-source`, `verifier-source` → P and V_x `/source` (read-only) | `guest_root`, then `stage_capsule` through the guest publisher | guest, 0700 and 0600 | rank and grade `/source` capsules |
| `measurement-*/input` → P `/input` (read-only) | `guest_root`, then `_publish` | guest, 0700 and 0600 | rank `/input` |
| `measurement-*/output` → P `/output` (writable) | `guest_root` | guest, 0700 | rank `/output` |
| `worker/{source,control,model}` → W_x (read-only) | `guest_root`, then `stage_generated_model` (guest publisher, `_own_file`, `_copy_artifact`) | guest, 0700 and 0600 | model role roots, same function |
| `mode-*/{request,admission}` → W_x (read-only) | `guest_root`, then `_publish` | guest, 0700 and 0600 | model `/request`, `/admission` |
| `mode-*/response-placeholder` | `guest_root` | guest, 0700; replaced in W_x's argv by the volume | model `/response` |
| response volume → init, W_x (writable), V_x (read-only) | the init container's `INIT_PROGRAM` | guest, 0700 (verified in the container) | model `/response` |
| `mode-*/verifier-request` → V_x `/request` (read-only); `mode-*/verifier-output` → V_x `/output` (writable) | `guest_root`, then `_publish` | guest, 0700 and 0600 | none (diagnostic only) |
| P `/scratch` tmpfs | Docker | root, 1777 (`rw,nosuid,nodev,noexec,size=512m`); P's `TemporaryDirectory` makes its own 0700 child | the model role's `/scratch` tmpfs (`MODEL_SCRATCH`); the rank role has none |
| P and V_x `/dev/mqueue` tmpfs | Docker | root, `ro,nosuid,nodev,noexec,size=4k` (`MESSAGE_QUEUE_MASK`); never written | every role's `/dev/mqueue` mask |
| Host-only: the run root, `publication/`, `publisher-work/**`, `measurement-*/`, `mode-*/`, `worker/`, `record.json`, `refusal.json` | `mkdir(0o700)` and `publish_member` as euid 0 | root, 0700 and 0600; never mounted | `roles_root` |

The publication members were the only gap. One difference is left as it
is: the primary flows run `measure_guest_owners` after their handoff, and
the diagnostic does not. That probe only measures ownership and grants
nothing, and adding it would add an engine operation to the closed call
set.

**P's PostgreSQL reads against `GRANTS`.** P connects as
`w5_diagnostic_measure` through `container:<database>` to
`127.0.0.1:5439` with SCRAM, from `/postgres-config/body.cloe.toml`.
`_render` sets its `password_file` to `/postgres-config/pgpass.secret`,
which is that mount's guest-owned 0600 member. P reads:

- `public`: `repositories`, `runs`, `graph_publication_authority`
  (`read_postgres_matched_accepted_publication`, through
  `context_postgres_identity`; `read_accepted_graph_publication`), and
  `canonical_nodes`, `canonical_node_evidence`, `canonical_evidence`
  (`postgres_text_query` in `measured_public_text`, and the lexical fence);
- `cloe_lexical`: `authority`, `generations`, `documents`, `chunks`
  (`_CAPTURE_SQL`, the lexical query) and `omissions` (the lexical fence);
- `pg_catalog`: built-in functions and the `simple` text-search
  configuration only.

`bind_matched_postgres` runs with no study catalog and no observer role,
so none of its `SET LOCAL ROLE` branches runs, and P's observer issues no
`SET ROLE`. The study catalog is never read. `GRANTS` gives `USAGE` on
`public` and `cloe_lexical` and `SELECT` on all their tables, so every
relation above is covered. Result: **no gap**, and `GRANTS`,
`grants_sha256` and the grants module are unchanged. That result rests on
three facts:

- The grant runs on the study route, whose login is the supervisor
  `postgres` (`prepare_generated_postgres` returns `StudyDatabase(...,
  BOOTSTRAP_ROUTE.supervisor, ...)`). A superuser's `GRANT` takes effect
  on tables the retired publisher owns. A non-owner's would only warn.
- No table is created after the grant. The grant follows the publisher
  child, the lexical build and the publisher's retirement, and P writes
  nothing. No relation in the repository enables row-level security.
- `verify_measurement_login` proves only what P cannot do, plus
  `CONNECT`. The positive proof that P can read is
  `w5_preflight_diagnostic_orchestration.int.test.py`, which runs P's real
  read path under the pinned grants.

This differs from the primary flow, where the rank role reads the
`canonical_*` tables by switching to the study owner, because those are
granted only to the owner. P reads them directly through the schema-wide
`SELECT`.

### K.9 Re-pins

Recomputed mechanically on `b9caf7d9` (from `git archive`, under that
tree's own code) and on R12's working tree:

| Pin | Before (`b9caf7d9`) | After (R12) |
|---|---|---|
| `diagnostic_program`: `run_w5_heldout_preflight_diagnostic.py` | `d1977ef0…` | `ea2312d2…` |
| `diagnostic_program`: the other 21 members (22 in all) | unchanged | unchanged |
| Capsule manifests (measurement, verifier) | `85bd2e0a…`, `4e1ddbcc…` | unchanged; the entry is in neither capsule |
| `init_program_sha256`, `grants_sha256`, `engine_call_set_sha256` | `ca174238…`, `2388c200…`, `2c05123e…` | unchanged |
| Publication program members (H's own reader) | 791 | 791; the entry is not a member |
| Host import census file | `5c0e57b3…` | unchanged (`--check` passes) |
| Role-source map, owner and role manifests, floor and native cohorts | as in K.4 | unchanged (no member changed) |
| Retention inventory file | `c724bf1d…` | unchanged |

**Superseded by W5REC-R12's new H**, as in K.4: every O1, O2 or O3 artifact bound to H
`b9caf7d9`. That covers the O1 diagnostic envelopes, including
NATIVE10-C's, whose `diagnostic_program` changes; the carry-forward report
used as `item_7_check_sha256`; the census and map re-derive report; the
launcher revision and the H builder pinning COMMIT and TREE; the O2
review; and every NATIVE10 record on `b9caf7d9`. NATIVE10-C diagnostic 1's
record stays in its own generated ledgers and is not rewritten (section 9,
restart after W5REC-R12).

### K.10 What is not verified without a native run, and verification scope

Not verified here:

- P-requests and P-measure on the native host with these members: the
  SQLite and PostgreSQL reads, the requests, W_x, V_x and the measurement.
  Only NATIVE10-C's rerun at O3 on the new H shows that the diagnostic completes,
  with every condition false (section 8.3).
- The handoff on the native host's file system under the real publisher
  child. The integration test runs the composition's SQLite writers and
  the real handoff as euid 0 in the sandbox, with a stand-in for the
  child's PostgreSQL attempts.

Verification:

- **Unit:** the scoped unit gate of K.6 (every unit file under
  `src/test/unit/python/tools/` and `tools/ci/` whose name contains `w5`,
  `matched` or `retention`, plus `ci/betterleaks_config.unit.test.py`),
  through `tools/run_tests.py --suite unit --no-coverage`: 150 files, 3985
  passed, 1 skipped (R11's 3982 plus R12's three). The three new unit tests
  were also run against `b9caf7d9`'s entry, where all three fail.
- **Lint and type:** Ruff and `compileall` are clean on the four changed
  Python files, and `git diff --check` is clean. Mypy is clean on three of
  them. In `w5_preflight_diagnostic_prepare.unit.test.py` it reports one
  error that predates R12 (`var-annotated` on `found` in the
  stale-resources test, the same error on `b9caf7d9`). The largest changed
  file has 387 lines.
- **Integration:** through `tools/run_tests.py --suite int --no-coverage`,
  in the Docker-backed sandbox, on the six W5 files K.6 names: 11 passed,
  including R12's euid-0 test. That test ran as euid 0 and was not skipped.
- **Re-pins:** recomputed as in K.9; the host census `--check` passes.

### K.11 W5REC-R13: one privacy scope id per diagnostic run

Phase CLOE-RC010-W5REC-R13 (implementation and testing, operator-approved
by the CLOE v0.1.0 prompter under delegated authority) fixes the defect
that NATIVE10-C diagnostic 1 found on H `11cb31e6` (2026-12-19). Section
8.3 records the finding, and Appendix G.10 readings R1 and R10 the
changed input.

| Path | Change |
|---|---|
| `tools/w5_preflight_diagnostic_inputs.py` | The closed stage input gains `privacy_scope_id`, required in both stages and matching `\Aptscope1:[0-9a-f]{64}\Z` (the pattern of `retrieval_public_text_contracts._SCOPE_ID`). `encode_measurement_input` takes it. `INPUT_SCHEMA` becomes `...-measurement-input-v2`, because the closed shape changed |
| `tools/w5_preflight_diagnostic_controller.py` | `_Run.__init__` mints `self.privacy_scope_id = "ptscope1:" + secrets.token_hex(32)` once per run. `measurement()` writes it into both stage inputs |
| `tools/w5_preflight_diagnostic_guest.py` | New `measurement_scope(stage_input)`, which returns `dataclasses.replace(PrivateMarkerScope.create(markers), scope_id=stage_input["privacy_scope_id"])`. `run_stage` uses it in place of a bare `create` |
| `src/test/unit/python/tools/w5_preflight_diagnostic_scope.unit.test.py` | New, three tests (below) |
| `src/test/unit/python/tools/w5_preflight_diagnostic_inputs.unit.test.py` | The field in the fixture, a missing-field case of the closed-input test, and a test of the field's rule in both stages |
| `src/test/unit/python/tools/w5_preflight_diagnostic_orchestration.unit.test.py` | Both fake P stages see the same valid id, it is in no other file of the run root, and a second run gets another id |
| `src/test/int/python/tools/w5_preflight_diagnostic_two_process.int.test.py` | New, one test (below) |
| `tools/ci/python_retention_inventory.json` | Additions only: the cohort `zzzzzzzzzzzz.cloe_rc010_w5rec_r13.test_owners` and one `files` entry for each new test file (reading K.R13-3) |

Not changed: `tools/retrieval_public_text_contracts.py`, every module in
the W5 host census, the role-source map, the W2 matched closure and the W4
closure, `src/main`, any wheel input, the generated-qualification runner
path, and `tools/w5_preflight_diagnostic_refusal.py`. That last file is
untouched, so its stale `CODED_CAUSES` comment (`:29`, "whose failing
stage P cannot influence", which reading K.R2 contradicts for
`cleanup_unverified`) is left and reported again.

**Why `replace` keeps the scope valid.** `PrivateMarkerScope` is a frozen
dataclass with `eq=False`, and all four of its fields (`scope_id`,
`_markers`, `_digest`, `_token`) are init fields. `replace` therefore calls
`__init__` again, and with it `__post_init__`, which checks the token and
the id pattern. The token, the sorted unique markers and their digest are
copied unchanged, so `is_valid()` and `require_scope` hold. A bad id is
refused with `public_text_private_marker_scope_invalid`. Nothing compares
or hashes scopes by value. The only checks on a scope object are the
`_scope is scope` identity checks (`w5_preflight_diagnostic_requests.py:123`,
`retrieval_w5_matched_exact.py:123`,
`retrieval_public_text_descriptors.py:393`,
`retrieval_public_text_fusion.py:82`). Within each stage the guest passes
the one replaced object to both `measured_public_text` and
`build_split_requests`, so those checks still bind.

**Privacy reasoning.** The rules are those of
`docs/specs/cloe-public-text-foundation-v1.md` (lines 305 to 324) and the
`PrivateMarkerScope` docstring ("only the random public scope ID is ever
exposed"). By design the scope id is public: it appears in every
descriptor. The property to preserve is therefore not secrecy from W_x or
V_x. It is these four:

1. **Fresh and random.** The foundation spec says the controller freezes a
   fresh random 256-bit id from its trusted run envelope. R13 mints it in
   the host controller, which holds that envelope and the markers, once
   per `_Run`, so once per diagnostic run. It is never reused, and a rerun
   mints a new one. On H4 the id was minted inside each guest stage
   instead.
2. **No marker data.** The id comes from `secrets` alone.
3. **Markers and digest stay private.** Unchanged. The id reaches only
   P's two `/input/measurement-input.json` members, which are
   controller-written, guest-owned and 0600, under the host-only 0700 run
   root. They already carry the markers. The id is never written to
   `record.json`, the ledger, `refusal.json` or a log. It now persists on
   the host in those retained members, where H4 kept it only in memory.
   That is harmless, because the same members already hold the markers.
   W_x and V_x see what they saw on H4: the descriptor identities inside
   `document:<sha256>` record ids, and the representation report identity,
   which is a digest. A fresh 256-bit id keeps those as unpredictable as
   before.
4. **Never authority.** The foundation spec requires a recomputation to
   use "the same frozen scope ID and private marker digest", and not to
   "recreate the scope or accept a serialized public ID as authority". The
   bindings that count are the fresh-owner check and the scope object's
   identity. P-measure is a recomputation in a second process, so it must
   build a scope there. H4 already did that. R13 makes it use the same id.
   The digest is recomputed from the same controller-written markers. The
   id comes from the controller's closed input, the markers' own trust
   source, and never from a request, worker output, verifier output or
   record. It gates no capability. Within each process the scope is still
   bound by object identity, and P does not use fusion. Across the two
   processes, what binds is the controller's own request digests, as
   before.

No stated privacy invariant weakens, so the phase did not stop. Reading
K.R13-1 records the one wording question.

**Tests.** The new unit and orchestration tests fail on `11cb31e6`'s
modules and pass on R13's. This was checked by running R13's three test
files in a `git archive 11cb31e6` tree through that tree's runner: 8
failed and 44 passed. On H4 the defect test fails because the input has no
`privacy_scope_id` field, not on the bytes. The H4 mechanism itself is
shown by the negative control, which passes on both trees.

- `test_two_scopes_from_one_stage_input_give_the_same_request_bytes` reads
  one encoded stage input twice and builds two scope objects with
  `measurement_scope`. It checks that each passes `require_scope`, keeps
  the markers and digest, and has the input's id. It prepares the public
  text under each, with the descriptor unit fixture over a factory-issued
  pin, and encodes R_D with the real `split_request_bytes`, the matched
  document records and the `comparable_state` digest. The two byte strings
  are equal, and neither carries the id or a marker. `split_request_bytes`
  reads only `publications.inputs.commitment.evaluation_sha256`, so a
  typed stub supplies it.
- `test_two_fresh_scopes_give_different_request_bytes` is the negative
  control: two plain `create` calls give different bytes.
- `test_the_measurement_scope_refuses_an_id_that_is_not_a_scope_id`:
  `replace` re-runs `__post_init__`, so a bad id or a foreign token is
  refused.
- `test_both_stages_carry_the_runs_privacy_scope_id` (inputs, both
  stages): uppercase hex, another prefix, 63 or 65 hex, no prefix, a
  trailing newline, `None` and an integer are refused. A missing field is
  refused by the closed-input test.
- `test_both_p_stages_get_the_runs_one_fresh_privacy_scope_id`
  (orchestration): the controller writes the same valid id into both of
  P's stage inputs. No other file in the run root, the record included,
  contains it. A second run gets a different id.
- `test_p_requests_and_measure_agree_across_two_processes` (integration).
  It publishes the generated cohort into one `publications` root, with
  SQLite and PostgreSQL publications, the lexical generation, the
  publisher result, the publication controls and the guest-path route
  digest. It grants P's login on a `temporary_postgres` database. The
  login is unique to the test (`w5_diagnostic_measure_<hex>`), because a
  role is cluster-wide and the orchestration integration test creates
  `w5_diagnostic_measure` in the same session. Each stage is then the
  guest's real `main([stage])` in its own subprocess, with its own
  `PYTHONHASHSEED`, scratch, `TMPDIR`, input and output roots. The driver
  rebinds only `guest.ROOTS` and `guest.MEASUREMENT_LOGIN`. The stage
  inputs come from `encode_measurement_input` with one id. Two requests
  processes (seeds 1 and 3) write byte-identical R_D, R_Q and identities,
  and leave every file under `publications` unchanged. A measure process
  (seed 2), given the verifier outputs of `synthetic_raw_component` and
  `verify_split_response`, exits 0. It writes only `measurement.json`,
  which passes `read_measurement`, with `commitment_sha256` equal to the
  evaluation digest. A measure process under another fresh id exits
  nonzero with `w5_diagnostic_measurement_requests` and writes nothing,
  which is H4's failure through the real entry. The test is adapted from
  the scratch reproduction harness without its debug patches.

**Plan disposition.** R13's plan was **amended**. Its approach stands: the
controller mints the id, the input carries it, the guest replaces the
scope id, plus the audit, the tests, the docs and the gates. It was
amended for every plan-review finding:

| Finding | Disposition |
|---|---|
| F1 (the inventory entry is outside the task's path limit) | Accepted. The two new test files need additions-only entries in `tools/ci/python_retention_inventory.json`, which is outside "`tools/w5_preflight_diagnostic_*`, their tests and docs". Section 8.2 permits retention-inventory additions, and R11 set the precedent. The closeout reports it as a deviation from the task's path limit (reading K.R13-3). |
| F2 (why the defect test fails on H4; where it lives) | Accepted. The defect test is in a new file, `w5_preflight_diagnostic_scope.unit.test.py`, so the stdlib-only inputs test file does not take on the descriptor fixture. The tests above state that on H4 it fails on the missing field, and that only the negative control shows the mechanism. The `MatchedPublications` argument is a typed stub with a `cast`, and mypy is clean. |
| F3 (doc anchors) | Accepted. Reading R10 and the closed-input enumeration are in Appendix G.10 (reading R1), and both gain the id, as does the section 5.1 list. Section 5.2 is not touched. |
| F4 (privacy framing) | Accepted. The privacy reasoning above names the four properties, says the id is public by design, and records that it now persists in the retained input members. |
| F5 (audit completeness) | Accepted. K.12 adds `matched_repo`'s `ORDER BY repo.id DESC LIMIT 1`, the accepted run's `ORDER BY r.id DESC LIMIT 1`, the lexical capture's `LIMIT 25`, and the fact that the measurement is computed only in P-measure. |

Readings adopted (questions for the prompter):

- **K.R13-1.** The foundation spec's "do not recreate the scope or accept
  a serialized public ID as authority" is read as forbidding a public or
  serialized id as *authority*. P-measure already recreated the scope on
  H4, and must, because P's two stages are separate containers
  (reading R1). R13 supplies the same frozen id from the controller's
  closed input, the markers' own trust source, and keeps the
  object-identity binding inside each process. If the prompter reads the
  clause literally, P's split design cannot satisfy it, and that is a
  maintainer question.
- **K.R13-2.** `INPUT_SCHEMA` is bumped to `-v2`, because the closed shape
  changed. Its writer (the controller) and its reader (the guest) ship in
  the same H, and no other module or record names the schema string.
- **K.R13-3.** A new test file needs an additions-only retention-inventory
  entry. The inventory is bookkeeping, not a closure module, and is
  outside the task's stated path limit; R11 did the same. The fallback, if
  this is rejected, is to fold both new tests into existing files: the
  orchestration integration file would then be about 410 lines, which the
  file-length profile warns on but does not fail.

### K.12 Audit: per-process nondeterminism on P's two-process path

Every value that P-requests and P-measure each compute and that is
compared across the two stages, or relayed to W_x and V_x, was traced. The
compared bytes are R_D, R_Q and `admission-identities.json`. The
integration test of K.11 varies the hash seed, scratch root and `TMPDIR`,
and gets identical bytes.

| Source | Verdict | Evidence |
|---|---|---|
| Scope id (`secrets.token_hex`) per stage | **Fixed** | K.11 |
| `TemporaryDirectory` under `/scratch`, the SQLite and PostgreSQL spools, the native view path | Stable | No path enters the request bytes. Descriptor fields are database and manifest values and content digests (`retrieval_public_text_descriptors.py:253-268`), and `source_relative_path` is relative. `VerifiedPublicationPin.to_dict` holds no path. The SQLite configuration path is the fixed `/controls` mount in both stages. The integration test varies the scratch roots |
| Atomic write names (`retrieval_body_study_files.py:279`, `secrets.token_hex(12)`) | Stable | A temporary name only, renamed onto the fixed member name. It never enters member bytes |
| Hash seed and set iteration | Stable | `to_dict` sorts `admitted_public_bindings` and `denied_bindings`. Representations are ordered by `sorted` (`retrieval_semantic_representation.py:159,210`). Admitted pairs and descriptor groups follow that order (dict insertion order). Exclusions are stably sorted by key and binding over a deterministic input order (`retrieval_public_text_descriptors.py:336`). Span selection is `min` over a total key (`retrieval_public_text_admission.py:140`). Queries follow the evaluator input's slot tuple. Every digest and JSON encoder uses `sort_keys`. The integration test varies `PYTHONHASHSEED` |
| Time | Stable | No clock read on the request path. Neither the requests nor the measurement carry a timestamp. The preparation's `measurements` counters are in `to_dict` only, not in `comparable_state` or the requests |
| PostgreSQL rank text (`w5_rank_public_text_readback.py:29-57`) | Stable: total `ORDER BY` | `matched_repo`: `ORDER BY repo.id DESC LIMIT 1` over the primary key. Accepted run: `ORDER BY r.id DESC LIMIT 1` over the primary key, with `r.id = max(id)` of the complete runs (`context_postgres_identity.py:66-111`). Nodes: `ORDER BY canonical_key COLLATE "C"`, unique under `UNIQUE(repository_id, graph_key_version, canonical_key)` with the repository and `graph_key_version = 1` fixed. Evidence: `ORDER BY canonical_key, evidence_key, link_kind` (all `"C"`), total because evidence is unique on `(run_id, graph_key_version, evidence_key)` with the run fixed, and the link's key is `(node, evidence, link_kind)` |
| PostgreSQL lexical capture (`retrieval_w5_matched_postgres.py:39-54`) | Stable: total `ORDER BY` | `ORDER BY binding_id, source_relative_path` is total within the authority's one generation (authority key `repository_id`; documents key `(repository_id, generation, binding_id, path)`), so `LIMIT 25` keeps the same 25 rows. It uses the default collation, but both stages read the same database. It feeds checks and the sorted projection digest only, not the request bytes |
| SQLite capture and retained publication | Stable | Not in the request bytes. In the measure stage they are used through sorted witnesses (`w5_preflight_diagnostic_disclosure.py:130-140`) |
| `id(fit)` in the measurement | Stable | Compared only inside P-measure's process and never serialized (`w5_preflight_diagnostic_measurement.py:95,132`) |
| The measurement and `measurement.json` | Not compared | Computed only in P-measure. The controller checks it against its own plan, never against P-requests |
| Attempt ids, plan digest, artifact profile, commitment, markers, publication digests | Stable | Controller constants, identical in both stage inputs |
| Admission identities, V_x outputs | Stable | Derived from the request bytes. P-measure checks them against its rebuilt partition (`w5_preflight_diagnostic_measurement.py:45-56`), which is now equal |

### K.13 Re-pins

Recomputed mechanically on `11cb31e6` (from `git archive`, under that
tree's own code) and on R13's working tree:

| Pin | Before (`11cb31e6`) | After (R13) |
|---|---|---|
| `diagnostic_program`: `w5_preflight_diagnostic_controller.py` | `b1e836c3…` | `e56eec08…` |
| `diagnostic_program`: `w5_preflight_diagnostic_guest.py` | `c2c6597a…` | `1858226f…` |
| `diagnostic_program`: `w5_preflight_diagnostic_inputs.py` | `453a2b55…` | `0d3dbfcf…` |
| `diagnostic_program`: the other 19 members (22 in all) | unchanged | unchanged |
| Capsule manifest, measurement (holds the guest and the inputs) | `85bd2e0a…` | `b8e984a4…` |
| Capsule manifest, verifier (its child imports the inputs) | `4e1ddbcc…` | `e0ce00ed…` |
| `init_program_sha256`, `grants_sha256`, `engine_call_set_sha256` | `ca174238…`, `2388c200…`, `2c05123e…` | unchanged |
| Publication program members (H's own reader) | 791 | 791; no changed file is a member |
| Host import census file | `5c0e57b3…` | unchanged (`--check` passes) |
| Role-source map | `5cfa2d49…` | unchanged |
| Retention inventory file | `c724bf1d…` | `b755eb9e…` (additions only, K.11) |

**Superseded by W5REC-R13's new H**, as in K.4: every O1, O2 or O3
artifact bound to H `11cb31e6`. That covers the O1 diagnostic envelopes,
including NATIVE10-C's, whose `diagnostic_program` and both capsule pins
change; the carry-forward report used as `item_7_check_sha256`; the census
and map re-derive report; the launcher revision and the H builder pinning
COMMIT and TREE; the O2 review; and every NATIVE10 record on `11cb31e6`.
NATIVE10-C diagnostic 1's record stays in its own generated ledgers and is
not rewritten (section 9, restart after W5REC-R13).

Closure membership of each changed tools file (computed on the working
tree): none of `w5_preflight_diagnostic_controller.py`,
`w5_preflight_diagnostic_guest.py` and `w5_preflight_diagnostic_inputs.py`
is in the host census, the role-source map, the W2 matched closure, or the
W4 closure of section 8.1 item 4(a) over the 149 `W4_ENTRIES` of
`43d6659c` (756 paths on this tree). All three are in
`diagnostic_program`. The guest and the inputs are also in the measurement
capsule, and the inputs in the verifier capsule.
`w5_preflight_diagnostic_closure.unit.test.py`, in the scoped gate, checks
the same.

### K.14 What is not verified without a native run, and verification scope

Not verified here:

- P-measure on the native host, in its container, after real W_x and V_x
  runs. The integration test runs the guest's real entry in host
  processes against a temporary PostgreSQL, with synthetic verifier
  outputs. Only NATIVE10-C's rerun at O3 on the new H shows that the
  diagnostic completes, with every condition false (section 8.3).

Verification:

- **Unit:** the scoped unit gate of K.6, through
  `tools/run_tests.py --suite unit --no-coverage`: 151 files (K.6's 150 plus the new
  `w5_preflight_diagnostic_scope.unit.test.py`), 3991 passed, 1 skipped
  (R12's 3985 plus R13's six). The tests must run from a virtual
  environment outside the checkout: with one inside it,
  `test_importing_the_entries_as_the_host_does_loads_only_census_members`
  counts the environment's own site-packages as repository modules and
  fails. That happened once in this phase, and the rerun from an outside
  environment passed.
- **Lint and type:** Ruff and `compileall` are clean on the seven changed
  Python files, and `git diff --check` is clean. Mypy, run as the
  repository runs it (`MYPYPATH` of `src/main/python`, `tools` and
  `src/test/support/python`; `--explicit-package-bases`), is clean on the
  three changed tools files and the two new test files. It reports errors
  that predate R13 in two changed test files, the same on `11cb31e6`:
  `var-annotated` on `change` in the inputs test's verifier-expectations
  test, an `assignment` error in the orchestration test's `_guest` helper,
  and two errors in its fixtures module. The largest changed file has 383 lines.
- **Integration:** through `tools/run_tests.py --suite int --no-coverage`, in the
  Docker-backed sandbox, on the six W5 files K.6 names plus
  `w5_preflight_diagnostic_two_process.int.test.py`: 12 passed (R12's 11
  plus R13's one).
- **Re-pins:** recomputed as in K.13; the host census `--check` passes.
