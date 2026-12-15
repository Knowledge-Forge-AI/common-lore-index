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
    `w5_heldout_qualification_owner.py:236-237` (generated qualification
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
with its digest.

- Copies are exclusive-create and mode 0600. Each is read back and
  digest-checked.
- The journal copy must match the terminal's `journal_sha256`.
- If no journal exists (the guest stopped before `MatchedAttempt`), the
  manifest says so and lists no members.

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
  and `none` otherwise.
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
- the rank authority holds exactly the reservation and the terminal;
- the grade authority and assessment roots are empty;
- rank-container and worker cleanup is verified.

Any failure in these checks makes the host record a `technical_failure`
observation, not a floor observation.

**Retention.** Each evidence copy is held under custodian custody by
digest.

- A journal with ranked rows is never opened outside the grade path.
- A floor journal, whose rows are all `unstarted` and hold no ranks, is
  opened only for the checks above.
- No copy is destroyed under this ADR. Protocol line 222 retains original
  ranks for any graded attempt, and lines 136-137 require all earlier
  attempts and exposure states to be recorded.
- Any later destruction needs a recorded maintainer decision that cites
  those lines and is appended to the recovery ledger.

**The writable bind in G.** That bind goes into a `--privileged` outer
container. The risk is accepted and bounded:

- the bind is the only writable host member;
- after teardown, the host requires the directory's exact member census,
  by path relative to the evidence root, and nothing else:
  - `evidence-manifest.json`;
  - if a journal exists: the directories `ranking/` and `ranking/events/`,
    the journal `ranking/matched-ranking.json`, the lock
    `ranking/events/.lock`, and exactly the `ranking/events/NNNNN.json`
    members that the manifest lists. For an `inconclusive_floor` terminal
    those are exactly `00000.json` and `00001.json`;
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
digest, the evidence manifest digest and the exposure state.

- Every attempt uses a fresh, empty outbox. The existing refusal at
  `w5_heldout_operational_caller.py:154` stays.
- The successor caller (section 7.6) also appends
  `w5r-attempt-2-terminal.json` to the recovery ledger.
- The primary caller writes no ledger record. It never runs generated
  qualification: it refuses the native qualification cohort
  (`w5_heldout_operational_caller.py:145`) and any authorization, ledger or
  outbox inside a qualification home (`:122-124`, `:148`). It now also
  refuses this cohort, because `primary-<P>.json` exists (`:179-194`).
  Generated qualification runs through `run_w5_generated_qualification.py`
  (G), which writes no `w5r-*` record either. The qualification home census
  at `w5_heldout_qualification_owner.py:236-237` is therefore unchanged.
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
  - it runs the unchanged publication program of H (section 5.2), which
    publishes fresh, disposable SQLite and PostgreSQL publications of the
    sealed cohort;
  - it launches the one-use containers below;
  - it relays only three kinds of bytes, each as opaque bytes: R_D and R_Q
    from P to the worker and verifier that use them, and each verifier's
    output to P. **It never opens, mounts, lists, copies, exports or
    inspects a response directory**, and it never receives a worker
    response;
  - it validates the measurement guest's output against the section 5.3
    schema, value types and ranges before writing it.

  **Response directories.** Each worker run W_x writes to a fresh,
  empty, one-use container volume, not a host directory. The controller
  creates it, attaches it to W_x and then to V_x and to no other container,
  and deletes it after V_x has exited and reported the response removed.
  Those four engine operations are the only ones that name a response
  volume. The controller holds Docker engine authority, so this is a
  behavioural guarantee, not a missing permission. It rests on R5b's
  static test that the controller's engine-call sites are a closed set
  and on O2's review of the controller's engine calls (section 5.6).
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
      non-limited lexical role. Its catalog batch read (`:329-345`) returns
      the vector generation's identity and no vector value.
    - **What P never does:** call `MatchedPostgres.query`, or read a vector
      value.

    The bodies P reads are the cohort's projected public files, which P
    already holds through the preparation, so the read adds no new kind of
    content. It does make P's residual lexical capability concrete: P can
    query the projection's chunks. The envelope review (section 5.6)
    records the exact grants and this residual.
  - **No responses.** P has no network and no response-directory mount. It
    never parses a worker response, and never imports
    `retrieval_semantic_generator_output_parser` or
    `retrieval_semantic_generator_output_receipt`.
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
  - P's only output is the section 5.3 record, which the host controller
    validates by schema, value type and the closed value ranges of section
    5.3. P has no network and no other
    writable mount.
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

**Custodian check.** The custodian checks that every run-independent
content identity in the diagnostic's publications equals the
corresponding identity in attempt 1's approved rank plan. This covers the
policy, projection, file universe and per-case input digests.

**Input.** A fresh custodian directory that holds only `evaluator.tar`,
digest-checked against the commitment.

- The custodian copies it out of custody with a documented single-member
  extraction that never opens `grade.tar`.
- The diagnostic refuses if `grade.tar`, or any member other than
  `evaluator.tar` and the publication inputs, is present.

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
- exactly one **terminal disposition**, written at O6, which records one
  of these:
  - a branch (c) result;
  - a branch (d) result;
  - a branch (e) result once the cap is reached, which records the
    maintainer's decision;
  - a branch (e) result whose cause is an O0 error found after
    disposition-1 (section 6), written at once, below the cap too, which
    records the maintainer's decision. The review it rests on names the
    (e) cause `o0_error_after_disposition_1` (section 7.1);
- after a successor decision, the O9 disposition recording attempt 2's
  reviewed outcome.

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
within the cap. The review requires two complete diagnostics on the same
H. They must agree on all ten `P_old` clauses, every condition boolean and
count, every disclosure count, `request_caps_passed` and
`measurement_sha256`.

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
  lexical capability (section 5.1) and its PostgreSQL grants;
- that review also checks the host controller, not only the rendered
  container bindings. It reads the controller's complete list of engine
  calls and their source, and requires that no call copies from, exports,
  inspects or mounts a response volume other than the create, the two
  attaches (W_x, then V_x) and the delete of section 5.1, and that the
  controller relays only R_D, R_Q and the verifier outputs;
- it reviews P's output bound table (section 5.3) and P's
  `measurement_sha256` computation, and it records the residual 256-bit
  channel of section 5.3;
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
- the expected `measurement_sha256`.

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
- **H**: the commit and tree identities of the frozen recovery head. They
  must equal the H that both diagnostics record (section 5.3);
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

### 7.6 Successor

Attempt 2 launches through `tools/run_w5_heldout_successor.py`.

- The primary caller keeps refusing successor keys.
- The successor caller pins two extra members, outside the inherited
  members that `refuse_non_operational` scans:
  - the recovery decision;
  - the recovery ledger root identity.

**Precheck:**

- the reservation ledger holds `primary-<P>.json` and no `successor-` slot;
- the recovery ledger holds disposition-1, the latest O0 record of each
  kind (each re-validated by H's validators) and a decision;
- the decision names the latest review;
- that review reaches branch (a) or (b);
- no disposition later than disposition-1 exists;
- the decision's H equals both the source identity of the reviewed H
  runtime envelope and the commit and tree of the running checkout.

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
  `expected_measurement_sha256` to the decision's value.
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

Attempt 2's terminal is handled by section 3 and recorded as
`w5r-attempt-2-terminal.json`. O8 reviews it; O9 appends the disposition.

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
  `matched_closure`, `source_digests` and `read_publication_program`.
- **Items that rest on the checker:** 4(a), 4(b), 4(d) and 5. The reason is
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
       stops and returns for a design decision;
     - test modules directly under `src/test/unit/python/tools/` or
       `src/test/int/python/tools/` whose file name contains `w5`,
       excluding any file whose name starts with
       `retrieval_evaluation_context`, `test_retrieval_evaluation_context`
       or `context_evaluation`. Item 2 still keeps `src/test/support` and
       `src/test/fixtures` byte-identical (section 8.2);
     - `docs/**`, except `docs/specs/cloe-w5-matched-heldout-v1.md`,
       which must be byte-identical. Its digest is the launch `protocol`
       pin (`w5_heldout_pre_guest_bindings.py:42`). The custodian checks
       that digest against the envelope's `protocol` pin.

     At `43d6659c`, the only tracked files outside `*.py` and `docs/**`
     that name a W5 tool module are this inventory and
     `tools/w5_role_sources/source-map-v1.json`. A `git grep` done for this
     spec established that. The check repeats the search on H. If a new
     tracked artifact outside the allow-list names a changed path, 4(c)
     fails. The rank overlays under `tools/w5_role_sources/rank/` are not
     on the allow-list.
   - **(d) Dynamic reach.** The checker scans every member of the W2
     closure and the 4(a) closure on H for three things: `importlib`,
     `__import__`, `runpy`, `exec(` and `eval(`; string literals naming any
     changed module; and `sys.path` mutation. Each hit fails 4(d) unless it
     is identical at `43d6659c` and names no changed module. At `43d6659c`,
     `git grep` finds no `importlib`, `__import__` or `runpy` in
     `tools/retrieval_evaluation*.py`.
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
     `w5_native_rank_exit_witness.py`, `w5_native_sequential_supervisor.py`,
     `w5_heldout_qualification_owner.py`,
     `w5_generated_rank_interrupt_probe.py`, and R3a's
     `w5_heldout_native_owner.py` (`source-map-v1.json:8387`) and
     `w5_docker_native_study.py` (`:8239`), which carry the evidence root
     to the supervisor. All six are owner-only keys. The `owner` diff is listed
     path by path for the O2 review, but it is not AST-bounded, because
     owner code is host custody, not rank or grade behavior.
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

Each leg uses generated data, and each needs an operator approval. O3 runs
the legs under exactly the envelopes and launcher revision that O2
reviewed.

- **NATIVE10-A (below floor).**
  - **Cohort:** a generated cohort with one file that naturally projects
    two lexical entries (`F5`).
  - **Entry point:** `run_w5_generated_qualification.py`, the in-tree
    requalification entry point, in both runs. The operational callers
    cannot run a generated qualification: they refuse the native
    qualification cohort (`w5_heldout_operational_caller.py:145`) and any
    root inside a qualification home (`:122-124`, `:148`).
  - **Runs:** once through G, and once inside the reviewed custodian
    launcher revision (D2), whose export contract R8 documents.
  - **Expected result:** `inconclusive_floor` through the section 3 host
    path.
  - **Record:** it produces a `FLOOR-QUALIFIED` record, which requires two
    things. In G, the host re-reads the persisted journal and event chain
    from the `rank-evidence` host directory after the outer container is
    gone. In D2, the launcher's run record lists the exported evidence
    members with digests equal to the manifest.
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

**The successor caller never runs natively before attempt 2.** It keeps
the primary caller's refusals of the native qualification cohort and of
qualification homes, so no generated qualification can run it. This is a
disclosed residual, covered three ways: R6 tests it end to end through its
`main` with the fake engine and a generated recovery ledger; O2 reviews its
diff against the primary caller; and O8 reviews its first native run.

**Census and role map: committed in R, re-derived at O1, never
rewritten.** The host import census and the role-source map are committed
in each R phase that changes a member (section 9). Neither is rewritten
after O1.

- **O1:** the custodian re-derives both from frozen H into scratch and
  compares them byte for byte with the committed files. At the same step,
  the custodian generates the H runtime envelope (v2 or later, with the
  `rank-evidence` member) and the diagnostic envelope from H.
- **O2:** the independent reviewer re-derives both again, independently,
  and reviews them together with the envelopes generated at O1.
- **O3:** runs under exactly those envelopes.
- Any mismatch at O1 or O2 is a code change, and the sequence restarts at
  O1.

R4a covers the partial-generation floor path end to end with the fake
engine. The earlier generated over-limit response covered it on the
native path before H.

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
       in `w5_heldout_native_owner.py` and `w5_docker_native_study.py`.
       Both are owner-only keys of the role-source map, listed in the O2
       `owner` diff (section 8.1, item 6);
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
   - **Tests:** a generated floor journal, and forged variants: a ranked
     row; a pending slot; reordered rows; a digest mismatch; a technical
     postflight; an extra event; an extra or missing event key; a
     `launch_plan_sha256` that differs from the approved plan; postflight
     pins that differ from the preflight pins; a journal pair digest that
     differs from the `prepared` event's; a non-empty grade authority; a
     v1 terminal.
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
       `w5_heldout_qualification_owner.py:236-237` still holding after a G
       floor run;
     - the primary caller refusing the qualification cohort, a
       qualification home and an existing primary slot;
     - a non-empty outbox, refused.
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
7. **R5a. Diagnostic measurement.**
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
8. **R5b. Diagnostic orchestration.**
   - **Code:**
     - the host controller entry point, which decodes no case row;
     - the one-use containers P, W_D, W_Q, V_D and V_Q, and the one-use
       response volumes (section 5.1);
     - the plan schema;
     - the input-directory refusal;
     - the section 5.4 state machine, including terminal dispositions,
       built on R4b's validators;
     - the diagnostic envelope inputs, including P's PostgreSQL grants
       (section 5.1).
   - **Tests:**
     - no case decoding in the host controller;
     - the controller's engine-call sites form a closed set, and only the
       create, the two attaches and the delete name a response volume;
     - no response-volume mount in P's rendered container, and each
       response volume attached only to its W_x and V_x;
     - the input-directory refusal;
     - every state-machine precondition and cap, on generated ledgers from
       R4b's builder, including a refusal after a terminal disposition,
       no disposition for (e) below the cap, and the one exception: a
       terminal disposition below the cap for a review whose (e) cause is
       `o0_error_after_disposition_1`, refused for any other (e) cause.
9. **R6. Successor launcher.**
   - **Code:**
     - `run_w5_heldout_successor.py`, with the section 7.6 precheck,
       including H;
     - successor-1 naming;
     - `w5r-attempt-2-terminal.json`;
     - `run_w5_heldout_successor` added to `PROGRAM_ENTRIES` (section 5.2).
   - **Tests:**
     - refusals for a missing decision, index 2, a superseded review, a
       review of branch (c), (d) or (e), an existing slot, a changed
       commitment, a missing O0 record, a decision that lacks the expected
       digest, and a decision whose H differs from the envelope source or
       the running checkout;
     - an end-to-end run through `main` with the fake engine and a
       generated recovery ledger from R4b's builder.
10. **R7. Generated qualification support.**
    - **Code:**
      - the expected-floor outcome in `run_w5_generated_qualification.py`;
      - the runner-written `FLOOR-QUALIFIED` record;
      - a `floor_qualified` predecessor kind in the attempt binding and
        successor boundary;
      - a generated below-floor cohort fixture;
      - diagnostic qualification wiring, which builds the generated
        reservation and recovery ledgers of section 5.4 with R4b's
        builder;
      - a generated plan field for the expected digest.
    - **Tests:** one for each of these pieces.
11. **R8. Carry-forward check and closeout.**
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
      - a dynamic import added to a W4 closure member.
    - R8 runs last, because it guards the final tree.

**Operator and custodian sequence.** Each sealed step needs its own
approval.

1. **R1 to R4b.**
2. **O0.** Custodian records (section 6), through R4b's validating writer,
   then the operator writes disposition-1. O0 runs after R4b and before
   O4. It may run while R5a to R8 proceed.
3. **R5a to R8.**
4. **O1.** Freeze H. The custodian then:
   - runs the carry-forward check;
   - re-derives the host import census and the role-source map from H
     into scratch and compares them byte for byte with the committed
     files (section 8.3);
   - generates the H runtime and diagnostic envelopes;
   - produces the custodian launcher revision that implements the export
     contract R8 documents, and records its SHA-256.
5. **O2.** Independent review of:
   - the H runtime and diagnostic envelopes generated at O1, and the
     reviewer's own independent re-derivation of the census and the
     role-source map;
   - the `owner` diff, and the successor caller's diff against the primary
     caller;
   - the custodian launcher revision recorded at O1;
   - the checker's digest, computed independently from H, and the
     reviewer's own reproduction of items 1, 2, 3, 4(c), 6 and 7 (section
     8.1);
   - the checker's pinned item 6 allowances and item 7 differing-member
     and extra-member lists;
   - the diagnostic controller's engine calls, P's output bound table and
     `measurement_sha256` computation, and the measurement guest's
     residual native and lexical capability and PostgreSQL grants
     (sections 5.1, 5.3 and 5.6).
6. **O3.** NATIVE10-A (G and D2), then NATIVE10-C, then NATIVE10-B, under
   exactly the O2-reviewed envelopes and launcher revision.
7. **O4.** Diagnostics 1 and 2 on the sealed cohort.
8. **O5.** Rank-blind review.
9. **O6.** The operator does one of three things:
   - writes the decision, which binds H, for branches (a) and (b);
   - writes the terminal disposition (section 5.4), for branches (c) and
     (d), for (e) at the cap, and for (e) from an O0 error found after
     disposition-1;
   - writes nothing, for any other (e) below the cap, and O4 or O5
     continues within the cap.
10. **O7.** Branches (a) and (b) only: fresh activation for H, then
    `successor-1`.
11. **O8.** Independent review of attempt 2's terminal observation and
    evidence. In D2, this includes the launcher's export record.
12. **O9.** The operator appends the disposition recording attempt 2's
    reviewed outcome and label (section 7.5).

**Restarts.** A code change forced at O1 to O5, or at O6 before the
decision is written, restarts the sequence at O1 on a new H. Diagnostics
already run on a superseded H do not count toward the two the review
needs, but they do count toward the cap of four. So a restart after two
diagnostics leaves room for exactly one more complete pair, and a second
such restart leaves none: the result is then branch (e) at the cap, and
the maintainer decides. Once the decision is written, nothing restarts
(section 7.6). A code change needed at O7 or later goes to the
maintainer, and so does an O0 error found at O7 or later (section 6).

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
  entries and cohort records.** Detection: R8's failing cases, and the O2
  reviewer's own `jq` reproduction of item 4(c).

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
| 7 | Diagnostic not pinned to attempt 1's runtime | Fixed. The byte-identical pins are listed, and the custodian checks run-independent identities. | §5.2 |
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
