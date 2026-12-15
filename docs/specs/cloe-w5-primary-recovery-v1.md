# W5 primary attempt recovery (v1)

Status: selected by [ADR 0244](../adr/2026/12/0244-w5-primary-recovery.md).
This spec carries the mechanics of that ADR. It amends the implementation of
[the matched held-out protocol](cloe-w5-matched-heldout-v1.md) ("the
protocol"); it changes none of the protocol's thresholds, cases, treatments
or grading rules. Every phase below uses generated data only. Each operator
step on the sealed cohort (section 9) needs its own operator approval.

## 1. Primary attempt record

| Field | Value |
|---|---|
| Candidate | `43d6659c` |
| Slot | `primary-<P>.json`, P = `sha256("cloe-w5-matched-heldout-v1\n<cohort>\n")` (`tools/w5_heldout_primary_reservation.py:10-30`) |
| Guest terminal | v1; mode `held_out`; stage `cleanup`; status `inconclusive_floor`; 72 planned, 0 ranked, 0 refused; cleanup `proven`; journal digest and owner present |
| Implied by `43d6659c` code | preflight `below_floor`; 72 `unstarted` rows in schedule order; event chain `prepared` then `closed`; guest-side journal readback passed. Postflight is `verified` or `technical_failure`; which one is unwitnessed. |
| Host | rank-exit witness refused `w5_native_rank_report`; journal digest never observed; grade not run |
| Journal | lost at teardown; only its digest and owner survive |
| Initial classification | `incomplete_technical` (independent review) |
| Exposure | `none`: no score, rank or metric |

The "implied" row follows from these points in the `43d6659c` code:

- `inconclusive_floor` at stage `cleanup` requires journal preflight
  `below_floor` (`tools/retrieval_w5_matched_launch.py:271-280`).
- With that preflight, `_plan_next` never issues a slot
  (`tools/retrieval_w5_matched_attempt.py:223`).
- `_seal_ranking` fills every slot with `unstarted` (`:382`).
- `ClosedRanking.revalidate` re-reads the published bytes under the digest
  before the terminal is written (`:396`).
- `close` turns postflight into `technical_failure` on an `OSError`
  (`:369`). A postflight of `inadmissible` would have produced status
  `inadmissible`, so it is excluded.

The ledger never rewrites this record. Section 7 appends dispositions after
it.

## 2. Exposure states

The ledger records each attempt with one state from this closed set:

- `none`;
- `ranks_produced_unopened`: a journal holding ranked rows was retained by
  digest and never parsed;
- `ranks_opened`;
- `scores_exposed`.

A diagnostic adds a cohort-level `structural_floor_disclosure` entry. That
entry is not an attempt exposure state.

## 3. Host terminal handling

### 3.1 Guest terminal v2

`cloe-w5-matched-ranking-terminal-v2` keeps the v1 fields. It adds these:

- `preflight` and `postflight`, as enum values;
- `floor_conditions` and `technical_conditions`, each a sorted list of
  condition names from section 4. They hold names only, never counts.

The condition names reach terminal v2 like this. After it constructs
`MatchedAttempt`, `launch.py` calls the floor module's evaluation directly
on the same `pair` and `runtime.fit` it passed to the attempt. It already
holds both (`retrieval_w5_matched_launch.py:254-260`). It requires the
evaluation's verdict to equal the attempt's recorded preflight; a mismatch
is `technical_failure`, with an empty `floor_conditions`. It copies the
names into the terminal. If the attempt was never constructed, both lists
are empty. `MatchedAttempt` gains no attribute, property or method for
this purpose (section 8.1, item 5).

The launch mapping (`retrieval_w5_matched_launch.py`) applies the
protocol's precedence (protocol lines 244-256) in this order:

1. Postflight `inadmissible` or preflight `inadmissible` gives
   `inadmissible`, whatever the cleanup result. The terminal's existing
   `cleanup` field still records an unverified cleanup, so an integrity
   or forbidden-work finding is never masked. This reverses the
   `43d6659c` order, which lets `cleanup_unverified` overwrite every status
   (`retrieval_w5_matched_launch.py:287-288`).
2. Otherwise, if cleanup is not proven, the status is `cleanup_unverified`.
   Like `technical_failure`, it is a protocol `incomplete_technical`
   outcome.
3. Otherwise, preflight `technical_failure` or postflight
   `technical_failure` gives `technical_failure`.
4. Otherwise, preflight `below_floor` gives `inconclusive_floor`, but only
   when every event is `unstarted` and `floor_conditions` is non-empty.
   Otherwise it gives `technical_failure`.
5. Otherwise, preflight `ready`, postflight `verified` and 64 `ranked` plus
   8 `control_checked` events give `ranking_complete`.
6. Anything else gives `technical_failure`.

The journal schema `cloe-w5-matched-ranking-v1` does not change.

### 3.2 Host acceptance

The host accepts exactly these statuses: `ranking_complete`,
`inconclusive_floor`, `technical_failure`, `inadmissible` and
`cleanup_unverified`.

- `issue_rank_exit_evidence` stays complete-only. It reads v2 and still
  produces `RankExitEvidence`.
- A new `issue_rank_terminal_evidence` produces `RankTerminalEvidence` for
  every other status. No grade binder, grade plan or grading handoff
  accepts that type.

`retrieval_w5_matched_grading_handoff.py` keeps its complete-only gate.

### 3.3 Journal persistence before teardown

**Export channel.** The sequential supervisor reads `roots.attempt` inside
the outer supervisor container (`tools/w5_native_sequential_supervisor.py:112-118`).
That container's `/work` is tmpfs, and its host binds are a closed,
read-only list, `MEMBERS` and `_QUALIFICATION_MEMBERS`, with no ledger
mount (`tools/w5_generated_supervisor_envelope.py:8-29` and `:85`). A copy
made only inside the container would therefore be lost as the primary's
journal was. R3 adds exactly one writable member, `rank-evidence`:

- It is bound read-write to a fresh, empty, custodian-owned host directory
  `<slot-stem>.rank-evidence/` under the operational ledger root. The
  operational caller creates it exclusively before it launches the outer
  container.
- It is mounted at one fixed container path outside `/inputs`, which R3
  sets. No role guest mounts it, and it is the outer container's only
  writable host bind.
- The realized-mount verifier and the rendered create command expect it
  exactly. It is part of the reviewed envelope for H (section 8.3), for
  generated qualification and for the operational caller alike.

**Copy.** After the rank guest exits, and before any role root, scratch
space or supervisor tmpfs is removed, the supervisor copies two things
from `roots.attempt` into `rank-evidence`:

- `ranking/matched-ranking.json`;
- every event-chain member under `ranking/`.

Copies are exclusive-create, mode 0600, read back and digest-checked. The
journal copy must match the terminal's `journal_sha256`. After the outer
container is torn down, the host re-reads the copies from the host
directory and checks their digests again. Only these host-side copies feed
the checks below. NATIVE10-A proves that they survive outer-container
teardown (section 8.3).

What happens next depends on the terminal:

- **`ranking_complete`:** the grade path does not change. It still reads
  the journal from `roots.attempt` as the `43d6659c` supervisor does
  (`:112-118` and `:120-138`). The persisted copy is kept by digest. The
  exposure state is `ranks_produced_unopened` at rank exit. It becomes
  `ranks_opened` when the grade authorization is issued and the grade
  guest receives the journal. It becomes `scores_exposed` when any
  assessment value or metric is emitted.
- **Any other status except `inconclusive_floor`:** the host keeps the
  persisted copy by digest and does not parse it. The exposure state is
  `ranks_produced_unopened` if the terminal reports `ranked_slots > 0`,
  and `none` otherwise.
- **`inconclusive_floor`:** the host parses the persisted journal and
  requires all of the following:
  - schema `cloe-w5-matched-ranking-v1`;
  - evaluation, cases, grading and publication-pair digests equal to the
    launch plan's commitment;
  - preflight `below_floor` and postflight `verified`;
  - exactly 72 rows, in the schedule order recomputed from ordinals 1-24 and
    the design module's fixed permutation order;
  - every row `unstarted`, with empty hits, null coverage, effective mode
    and observed publication, `refusal_correct` null and `fallback` false;
  - an event chain that seals to the journal's `event_seal` and holds
    exactly `prepared` (preflight `below_floor`, 72 planned slots) and then
    `closed` (postflight `verified`, `observed_slots` 0, `pending_slot`
    false).

  The schedule recomputation is case-free. It is a new helper outside
  `retrieval_w5_matched_design.py`, and a test proves it equal to
  `plan_slots` on generated cases.

For an `inconclusive_floor` terminal, the host also verifies these before
accepting it:

- the guest exited 0, with no OOM and no interrupt;
- the terminal is v2, at stage `cleanup`, with cleanup `proven`, counts
  72/0/0, a non-empty `floor_conditions` and an empty
  `technical_conditions`;
- the rank authority holds exactly the reservation and the terminal;
- the grade authority and assessment roots are empty;
- rank-container and worker cleanup is verified.

Any failure in these checks makes the host record a `technical_failure`
observation, not a floor observation.

### 3.4 Grade stays closed

On every non-complete terminal:

- No grade observation, approval request or grade authorization is issued.
- The observer login is never enabled, and `grade.tar` is never staged.
- The administrator still removes the observer login, if present, and the
  study catalog (ADR 0233). `close_scope` runs unchanged.

The operational caller writes these records:

- the outbox record `rank-terminal-observation.json`, with schema
  `cloe-w5-heldout-rank-terminal-observation-v1`. It holds only digests,
  status, counts, condition names and the exposure state;
- the append-only ledger record `<slot-stem>.terminal.json`.

The caller then exits with a dedicated non-zero status, fixed in R4, that
is distinct from refusal, and prints the code
`w5_heldout_operational_rank_terminal`.

This record is an *observed* terminal. It becomes the *reviewed* terminal
outcome only through a disposition record (section 7).

## 4. Floor classification

`classify_preflight` keeps its signature and its `Preflight` result. Its
rules move to the new module `tools/retrieval_w5_matched_floor.py`, which
returns the verdict and the condition names. Technical conditions are
evaluated first, and any technical condition gives `technical_failure`.

Only conditions that the protocol names as eligibility requirements are
floor conditions (protocol lines 28-33, 79-91 and 160-166). Every other
condition is technical.

| Name | Condition | Class | `43d6659c` predicate it came from |
|---|---|---|---|
| `F1_eligible_files` | fewer than 22 fit-eligible files | floor | `len(eligible) < 22` |
| `F2_binding_spread` | fewer than two selected public bindings hold an eligible file | floor | eligible binding set ≠ public bindings (stricter; see the rulings) |
| `F3_native_plan_empty` | a required native slot's frozen plan has no patterns | floor | unreachable baseline |
| `F4_lexical_plan_refused` | the lexical service's immediate admission envelope refuses a frozen plan | floor | unreachable baseline |
| `F5_multi_entry_file` | a scoped file has more than one lexical projection entry | floor | `lexical_entries != 1` |
| `F6_document_records` | more than 80 document records | floor | `> 80` |
| `F7_combined_records` | more than 500 combined records | floor | `> 500` |
| `F8_record_tokens` | a record has more than 512 tokens | floor | `max > 512` |
| `F9_model_text` | model text over 8 MiB | floor | `> 8 MiB` |
| `T0_census_shape` | the fit's document, query or baseline keys do not match the inputs | technical | already technical |
| `T1_native_binding_missing` | a selected binding is absent from the native capture | technical | unreachable baseline |
| `T2_baseline_unobservable` | native reachability is `None` (no git identity) | technical | already technical |
| `T3_lexical_scope` | lexical admission shows pre-omissions, or admitted bindings ≠ selected | technical | unreachable baseline |
| `T4_zero_token_record` | a record has 0 tokens | technical | `min == 0` |
| `T5_query_census` | more than 24 queries (cannot happen once T0 passes; kept as an invariant) | technical | `> 24` |
| `T6_zero_entry_projection_gap` | a file has 0 lexical entries but at least one fit document record | technical | `lexical_entries != 1` |
| `T7_fusion_component_unready` | the fit is bound as a partial-generation shortfall and `F8` does not hold (an invariant; unreachable at `43d6659c`, see the rulings) | technical | none |
| `T8_fusion_projection_gap` | a file has at least one lexical entry but no fit document record, and no declared preparation exclusion covers it | technical | none |

The rulings:

- **At most one.** A file with 0 lexical entries and no fit document
  record is a disclosure count, not a condition. A file with 0 lexical
  entries that fusion does measure is `T6`, because the protocol requires
  exact projection correspondence (lines 145-149).
- **Binding spread.** The protocol requires at least 22 rank-eligible
  files "across at least two selected source bindings" (protocol lines
  90-91). The `43d6659c` clause requires every public binding to hold an
  eligible file (`attempt.py:73`). That is stricter whenever the cohort
  has more than two public bindings, and the frozen binding count is not
  known in this checkout. The protocol's wording governs, as it does for
  "at most one". `F2` holds only when fewer than two selected public
  bindings hold an eligible file. A public binding with no eligible file
  is a disclosure count (section 5.2), not a condition. The `43d6659c`
  clause stays in the predicate replica, so `P_old` still reproduces it.
  A binding whose files reach the lexical projection but not the fit
  remains `T8`.
- **Partial generation.** On the partial-generation path every record is
  counted, because `exact.py:239` zips strictly. F1-F9 are therefore all
  measured validly there. The fit records each record's
  `token_count_before_limit` (`exact.py:242-244`). A record is truncated
  exactly when that count exceeds `MODEL_MAX_TOKENS`
  (`retrieval_public_text_response.py:159`), and `MODEL_MAX_TOKENS` is 512
  (`retrieval_semantic_generator_kernel_contracts.py:24`). This is the
  protocol's per-record ceiling (protocol lines 80-83). Every verified
  partial generation therefore has `F8`, and the operator-approved
  over-limit rule is the protocol's own statement that truncation
  invalidates the fixed input. `T7` is an invariant, not a reachable
  class. If the model limit and the 512 ceiling ever diverge, a
  shortfall-bound fit without `F8` is technical and can never surface as
  a floor. `MatchedAttempt.__init__` enforces this in place of the
  `fit_shortfall` check; `exact.py` does not change.
- **Native reachability.** It is split into `F3` and `T1`.
- **Lexical admission.** It is split into `F4` and `T3`.

`F4` covers only refusal codes that the protocol names for plan
eligibility: no distinct eligible content term, and the byte and style
rules. R1 fixes that code list. Any other immediate refusal is `T3`.

## 5. Preflight diagnostic

### 5.1 What runs

The diagnostic runs `tools/run_w5_heldout_preflight_diagnostic.py`. Only
the custodian (ADR 0233 role) runs it, under a reviewed diagnostic
envelope and an operator approval.

It runs:

- a fresh disposable SQLite and PostgreSQL publication of the sealed cohort;
- `attest_matched_baselines`;
- the model worker on the matched worker request, binding the diagnostic
  plan digest where the request takes a launch-plan digest;
- `verify_matched_worker_generation`.

It builds a diagnostic measurement directly from the verified generation,
using the fit's document-to-file mapping. It does not call
`matched_worker_fit`, because that function requires either a bound vector
generation or a partial one (`exact.py:207-219`). A test proves that on
generated cohorts the measurement equals what `matched_worker_fit` yields
on the provisioned path.

It never runs:

- the rank or grade guest;
- `provision_matched_worker_batch`;
- `MatchedAttempt`, `run_matched_ranking` or `run_next`;
- `execute_matched_*`;
- `MatchedPostgres.query`;
- any grade, grading or assessment module.

Its input directory holds only `evaluator.tar` and the publication inputs.
It refuses if `grade.tar` or any grading member is present.

Static-import and code-structure (AST) tests enforce both lists.

The worker produces document and query vectors. The diagnostic destroys the
response directory, with removal verified, before it emits anything.

### 5.2 Output

The output schema is `cloe-w5-heldout-preflight-diagnostic-v1`. It
contains:

- **Digests:** the cohort and commitment digests, the publication content
  identities, and the diagnostic plan and envelope digests.
- **Every condition in section 4:** a held/failed boolean and a count of
  offending files, slots, bindings or records.
  - `F9` is a boolean only.
  - `F4` and `T3` add counts per refusal-code name from the lexical
    service's closed enumeration.
- **Disclosure counts:**
  - the eligible-file count;
  - the count of selected public bindings, and the count of those with no
    eligible file;
  - a 3×2 table: files with 0, 1 or more than 1 lexical entries, crossed
    with files with or without fit document records;
  - the count of declared preparation exclusions per closed reason
    category;
  - whether any record was truncated.
- **The `43d6659c` predicate:** the ten original clauses of
  `classify_preflight`, each as a boolean, and the verdict they give.

It never contains paths, binding aliases, terms, texts, per-task or
per-ordinal values, or token values.

The diagnostic reports measurements, not a verdict. The reviewer applies
section 4.

### 5.3 Ledger names and attempt isolation

Diagnostic `n` is recorded as `diagnostic-<n>-<Dn>.json`, where
Dn = `sha256("cloe-w5-matched-heldout-v1\ndiagnostic-<n>\n<cohort>\n")`,
in the operational ledger root.

The diagnostic has these preconditions:

- the primary slot exists;
- no `successor-` slot exists;
- every `diagnostic-<m>` for m < n exists.

It never writes a `primary-` or `successor-` member. Its plan schema is
`cloe-w5-heldout-preflight-diagnostic-plan-v1`. `MatchedLaunchPlan`, the
operational caller and every grade binder refuse that schema.

If a diagnostic fails, diagnostic n+1 may run under a fresh approval.

### 5.4 Why it is not exposure

The protocol defines exposure as score, rank or metric exposure (lines
129-137). The diagnostic produces none of these:

- no treatment executes a request;
- no rank exists;
- golds are absent;
- no metric is computable.

Its outputs are the structural, pre-query facts the protocol requires to be
verified "independent of terms, scores or golds" (lines 30-31). Recovery
forbids changing cases or treatments, so the counts cannot feed tuning. The
ledger still records each diagnostic as `structural_floor_disclosure`.

### 5.5 Review of the diagnostic run itself

Before the diagnostic touches the sealed cohort:

- NATIVE10-C (section 8) runs it on a generated cohort;
- an independent reviewer reviews its envelope, which covers the worker,
  artifact closure, publication lifecycle and one-use command (protocol
  lines 213-217);
- the operator approves that exact envelope.

## 6. Residual-custody check (O0)

This check runs before the diagnostic, and the custodian does it
rank-blind. The custodian lists whether any retained copy of the primary's
`/attempt/ranking/` exists:

- a host backup or a surviving supervisor root;
- any other retained copy.

For each candidate, the custodian compares only its SHA-256 digest with
the terminal's journal digest, without opening it otherwise.

The custodian records `primary-<P>.residual.json`
(`cloe-w5-heldout-residual-custody-v1`) with the candidates it found and
whether any matched.

If a copy matches, the section 3.3 floor checks run on it. Their result
settles the primary's postflight. Otherwise the record says that
postflight is unwitnessed.

## 7. Rank-blind review and successor protocol

### 7.1 Review

The reviewer is independent and has had no case, gold or treatment-output
access. They read only these:

- the primary record (section 1);
- the residual-custody record;
- every diagnostic record;
- this spec;
- the source diff from `43d6659c` to the new head H;
- the runtime review receipt and review result that the operational caller
  pinned for the primary, and the cohort's custody and approval records,
  limited to the question of whether "exactly one lexical entry" or
  "every public binding holds an eligible file" was adopted as the
  reviewed floor.

They issue `cloe-w5-heldout-recovery-review-v1` as
`review-<n>-<Dn>.json`. It names:

- the diagnostic it relies on;
- `P_old`: the `43d6659c` predicate's verdict over that diagnostic;
- `C`: the section 4 classification, as sets of F and T names;
- the branch it reaches;
- the defect codes.

### 7.2 Decision tree

| Branch | Condition | Result |
|---|---|---|
| (e) indeterminate | the diagnostic is incomplete; or `P_old` is not `below_floor` (the primary does not reproduce); or two complete diagnostics disagree | No disposition change. A further diagnostic may run. If the non-reproduction or disagreement persists, the maintainer decides; no successor under this ADR. |
| (a) code defect only | `P_old` is `below_floor` and `C` is empty | The operator may issue `cloe-w5-heldout-recovery-decision-v1` (`decision-1-<S1>.json`), authorizing `successor-1` on the exact same cohort. The defect codes name the `43d6659c` rule that misfired. |
| (b) genuine shortfall | `C` has F names and no T names, and the primary's postflight is not witnessed `technical_failure` | Append `primary-<P>.disposition-2.json`: reviewed outcome `inconclusive_floor`, under the ADR 0244 exception for the unwitnessed postflight. No successor. |
| (c) technical present | `C` has any T name, with or without F names; or (b) fails only on a witnessed technical postflight | The reviewed outcome stays `incomplete_technical`, with the F names disclosed. No successor under this ADR. Correcting a T condition needs a new design decision, after which a fresh diagnostic re-enters this tree. |

Branch (a) has one further check. The review may find that "exactly one
lexical entry", or "every public binding holds an eligible file", was the
reviewed floor (ADR 0244, first item under "This decision would be wrong
if"). If it does, and the `43d6659c` clause concerned is one that fails
over the diagnostic, the result is (e), and the maintainer decides.

### 7.3 Records

All records are exclusive-create members of the operational ledger. None is
ever rewritten.

- `primary-<P>.disposition-1.json` (`cloe-w5-heldout-attempt-disposition-v1`)
  records section 1 with the initial classification `incomplete_technical`
  and exposure `none`. R6 writes it from the prompter-supplied sanitized
  facts.
- Each later disposition names the digest of the one before it, the review
  it rests on, and the new reviewed outcome. Earlier classifications stay
  readable.
- The new host path never re-witnesses the primary.

### 7.4 Successor

The successor slot is `successor-1-<S1>.json`, with
S1 = `sha256("cloe-w5-matched-heldout-v1\nsuccessor-1\n<cohort>\n")`.
Because the name is deterministic, a second decision cannot spend it twice.

The successor launches through `tools/run_w5_heldout_successor.py`. The
primary caller keeps refusing successor keys. The successor caller pins one
extra member, the recovery decision, outside the inherited members that
`refuse_non_operational` scans.

The successor caller's precheck requires:

- the primary slot exists;
- `primary-<P>.disposition-1.json` exists;
- a branch (a) review exists;
- a decision exists that names the primary slot, the diagnostic and review
  digests, the defect codes and index 1;
- no successor slot exists.

Index 2 or higher needs a new ADR.

The successor binds the identical commitment: evaluation, cases and
grading digests. Its runtime envelope, review receipt, review result and
activation decision are reissued for H.

The successor's preflight measurements must equal the diagnostic's. A
difference is an `inadmissible` integrity finding unless it is fully
explained by the corrected defect.

Its terminal is handled by section 3 and recorded as
`successor-1-<S1>.terminal.json`.

## 8. Release consequences

### 8.1 Carry-forward check

The check is `tools/w5_recovery_carry_forward_check.py <H>`, added in R8.
The custodian runs it from a clean checkout of H. It extracts
`43d6659c` and H with `git archive` into two scratch trees, and it passes
only if every item below holds.

1. **Ancestry:** `git merge-base --is-ancestor 43d6659c H` succeeds.
2. **Product unchanged:** `git diff --name-only 43d6659c H -- src/main src/test/support pyproject.toml requirements.txt requirements-dev.txt uv.lock poetry.lock Pipfile.lock tools/ci/pre_review_python.in tools/ci/pre_review_python.lock`
   prints nothing. This also keeps the CI176 wheel and the PRIOR-REFRESH1
   inputs valid.
3. **W2:** `source_digests(matched_closure(tree))`
   (`tools/retrieval_evaluation_w2_closure.py`) is identical for both trees.
   This catches any new `tools/retrieval_evaluation*.py` file.
4. **W4:** all three of the following hold.
   - **(a)** `static_closure(tree, ("tools", "src/main/python", "src/test/support/python"), W4_ENTRIES)`
     gives identical path-to-digest maps for both trees. W4_ENTRIES is this
     fixed list of the 26 modules `tools/retrieval_evaluation_context*.py`
     at `43d6659c`:

     ```text
     retrieval_evaluation_context
     retrieval_evaluation_context_admission
     retrieval_evaluation_context_arm_request
     retrieval_evaluation_context_arms
     retrieval_evaluation_context_assessment
     retrieval_evaluation_context_calibration_custody
     retrieval_evaluation_context_catalog
     retrieval_evaluation_context_custodian_catalog
     retrieval_evaluation_context_custody
     retrieval_evaluation_context_grade_projection
     retrieval_evaluation_context_grade_readback
     retrieval_evaluation_context_grade_release
     retrieval_evaluation_context_grading
     retrieval_evaluation_context_graph_execution
     retrieval_evaluation_context_manifest
     retrieval_evaluation_context_native
     retrieval_evaluation_context_observation
     retrieval_evaluation_context_prepare
     retrieval_evaluation_context_projection_manifest
     retrieval_evaluation_context_request
     retrieval_evaluation_context_request_projection
     retrieval_evaluation_context_retention
     retrieval_evaluation_context_retention_outcome
     retrieval_evaluation_context_schedule
     retrieval_evaluation_context_terminal
     retrieval_evaluation_context_transport
     ```

     At `43d6659c` this closure has 489 files and contains no
     `retrieval_w5_*` or `w5_*` module.
   - **(b)** `context_candidate_source_files()`, run from each tree's own
     copy (byte-identical by (a)) and restricted to paths that do not
     match `tools/**/*.py`, is identical for both trees.
   - **(c)** Every path in `git diff --name-only 43d6659c H` is on the W5
     allow-list:
     - `tools/retrieval_w5_matched_{attempt,launch,grading_handoff,floor}.py`;
     - `tools/w5_*.py` and `tools/run_w5_*.py`, except
       `w5_static_import_closure.py` and `w5_study_publication_reader_core.py`;
     - `tools/w5_role_sources/**` and `tools/w5_role_templates/**`;
     - `tools/w5_native_qualification_host_closure.json`;
     - `tools/ci/python_retention_inventory.json`, under a constraint.
       `tools/ci/python_retention_inventory.py:151-164` requires every
       tracked Python file to have an entry, so every new module and test
       changes this file. Between the two trees its entries may only be
       added: no existing entry may change or disappear, any other
       top-level field must be identical, and every added entry's path must
       itself be on this allow-list;
     - unit tests whose file name contains `w5`;
     - `docs/**`.

     At `43d6659c` the only tracked files outside `*.py` and `docs/**`
     that name a W5 tool module are this inventory and
     `tools/w5_role_sources/source-map-v1.json` (`git grep`, done for this
     spec). The check repeats that search on H. If a new tracked artifact
     outside the allow-list names a changed path, 4(c) fails.
5. **W5 treatment closure.** T is the seven modules
   `retrieval_w5_matched_{baselines,postgres,exact,publications,worker_queries,vector_read,observer}`.
   Every comparison below runs on each tree, and every map must be
   identical for both trees, except for two paths:
   `tools/retrieval_w5_matched_attempt.py` and the new
   `tools/retrieval_w5_matched_floor.py`.
   - **(a) Host view.** `static_closure(tree, ("tools", "src/main/python"), T)`.
     The diagnostic and host-side publication run this code.
   - **(b) Rank-effective view.** The rank guest does not run the tracked
     `tools/retrieval_w5_matched_postgres.py`. Its role-source map maps
     that path to the overlay
     `tools/w5_role_sources/rank/retrieval_w5_matched_postgres.py`, which
     imports `w5_matched_vector_batch` (line 38) and
     `w5_rank_existing_study_role_read` (line 112). For each tree, build
     a view from that tree's own `tools/w5_role_sources/source-map-v1.json`:
     for every `roles.rank` key under `tools/`, place the bytes at its
     `tracked_origin` at the key; otherwise use the tree. Then take
     `static_closure(view, ("tools", "src/main/python"), T)`, mapped to
     each member's `tracked_origin` and its digest. At `43d6659c`, this
     closure has 92 `tools/` files, two more than (a):
     `w5_matched_vector_batch.py` and `w5_rank_existing_study_role_read.py`.
     The postgres member resolves to the overlay. Every member is a
     `roles.rank` key. In both trees every closure member must be a
     `roles.rank` key, and the map's `sha256` must equal the bytes placed.
   - **(c) Rank overlays.** Every file under `tools/w5_role_sources/rank/`
     is byte-identical in both trees, including overlays outside (b), such
     as `w5_matched_admission_bytes.py` and
     `w5_retained_publication_runtime.py`.
   - **(d) Worker sources.** Every `roles.model` entry has an identical key
     set, `sha256` and `tracked_origin` bytes in both trees.
   - **(e) `attempt.py`.** Its top-level statements must be the same
     sequence in both trees, with two exceptions: `classify_preflight` and
     `MatchedAttempt` may differ, and one import from
     `retrieval_w5_matched_floor` may be added. Every other statement must
     be `ast.dump`-identical, so no definition is added, removed or
     reordered. `classify_preflight` keeps an `ast.dump`-identical
     signature and return annotation. The `MatchedAttempt` class body must
     be the same sequence of `ast.dump`-identical statements, except for
     the body of `__init__`. This forbids any new method, property,
     attribute declaration or decorator.

W4's recorded whole-closure digest differs only in `tools/**/*.py` paths
outside 4(a). ADR 0244 accepts that difference explicitly.

If any item fails, neither W2 nor W4 carries forward, and the maintainer
decides. The check's JSON output is retained with the successor's
activation record.

### 8.2 Forbidden during R1 to R8

- `src/**`;
- the six W2-closure W5 modules;
- any new or changed `tools/retrieval_evaluation*.py`;
- the W5 treatment closure outside item 5's two paths, in both the host
  and the rank-effective view. That covers the rank overlays under
  `tools/w5_role_sources/rank/`, `tools/w5_matched_vector_batch.py` and
  `tools/w5_rank_existing_study_role_read.py`;
- the worker closure, meaning the `roles.model` sources;
- cases and grading rules.

### 8.3 Requalification on H (NATIVE10)

Each leg runs through the supervisor launcher with generated data. Each
needs an operator approval.

- **NATIVE10-A (below floor).** A generated cohort with one file that
  naturally projects two lexical entries (`F5`). The run expects
  `inconclusive_floor` and the section 3 host path, and it produces a
  `FLOOR-QUALIFIED` record. That record requires the host to re-read the
  persisted journal and event chain from the `rank-evidence` host
  directory after the outer container is gone, with matching digests.
- **NATIVE10-B (complete).** A generated complete run. It produces a passed
  RESULT and TERMINAL, as NATIVE9 did.
- **NATIVE10-C (diagnostic).** The diagnostic on a generated cohort with a
  known condition set. Its output must equal the expected booleans and
  counts.

After that, the host import census, the role-source map, the reviewed
envelope (v2 or later, with the `rank-evidence` member) and the diagnostic
envelope are regenerated and independently reviewed for H.

R4 covers the partial-generation floor path end to end with the fake engine.
The earlier generated over-limit response covered it on the native path
before H.

## 9. Implementation phases and operator sequence

Each phase is one dispatch, uses generated data only, and records exact
scoped unit selectors. A phase that edits a host-census or role-source-map
member regenerates both in the same change.

1. **R1. Floor classifier.**
   - **Code:** `retrieval_w5_matched_floor.py`; `classify_preflight`
     delegates to it; the shortfall rule in `MatchedAttempt.__init__`.
   - **Tests:** a generated `FitObservation` for each F and T condition;
     precedence; at-most-one with zero-entry files that have and lack
     document records; binding spread with two eligible bindings and a
     third without one (not `F2`), and with one (`F2`); partial generation
     with `F8`, and a forced shortfall-bound fit without `F8` (`T7`);
     equality of the `43d6659c` predicate replica.
2. **R2. Terminal v2 and launch mapping.**
   - **Code:** the section 3.1 mapping; the direct floor evaluation in
     launch; terminal v2; v2 readers in the grading handoff (still
     complete-only), the interruption probe, and the qualification owner
     and supervisor readers.
   - **Tests:** each status, including `below_floor` with postflight
     `technical_failure` (which maps to `technical_failure`), and
     `inadmissible` with unverified cleanup (which stays `inadmissible`
     with cleanup `unverified`); a launch-evaluation verdict mismatch.
3. **R3. Host rank-terminal witness.**
   - **Code:** `issue_rank_terminal_evidence`; the `rank-evidence` envelope
     member in the generated and operational supervisor envelopes and
     their realized-mount verifiers; journal persistence; the case-free
     schedule helper; the supervisor's branch with no grade step.
   - **Tests:** the rendered and realized mounts with the one writable
     member, and refusal of any second writable bind; persisted copies
     re-read from the host directory after a simulated outer teardown; a
     generated floor journal, plus forged variants:
     - a ranked row;
     - a pending slot;
     - reordered rows;
     - a digest mismatch;
     - a technical postflight;
     - an extra event;
     - a non-empty grade authority;
     - persistence attempted after teardown.
4. **R4. Operational caller.**
   - **Code:** the rank-terminal observation; the ledger terminal record;
     the exit status.
   - **Tests:** a generated below-floor end-to-end run through
     `run_w5_heldout_primary.main` with the fake engine (F5 and the
     partial-generation F8 path); a generated `technical_failure` run; the
     complete path shown unchanged.
5. **R5. Preflight diagnostic.**
   - **Code:** the entry point; the diagnostic plan and output schemas; the
     ledger naming; sanitization; the diagnostic envelope inputs.
   - **Tests:** static and AST exclusions; the `grade.tar` refusal;
     preconditions on primary, successor and diagnostic slots; one
     generated cohort per condition; equality with `matched_worker_fit`
     measurements; a scan proving no path or term bytes appear in the
     output.
6. **R6. Recovery records and successor launcher.**
   - **Code:** the disposition, residual, review and decision schemas;
     `run_w5_heldout_successor.py`; successor-1 naming.
   - **Tests:** refusals for a missing decision, index 2, a branch (b), (c)
     or (e) review, an existing slot, and a changed commitment.
7. **R7. Generated qualification support.**
   - **Code:** the expected-floor outcome in `run_w5_generated_qualification.py`;
     the runner-written `FLOOR-QUALIFIED` record; a `floor_qualified`
     predecessor kind in the attempt binding and successor boundary; a
     generated below-floor cohort fixture; diagnostic qualification wiring.
   - **Tests:** one for each of these pieces.
8. **R8. Carry-forward check and closeout.**
   - **Code:** `tools/w5_recovery_carry_forward_check.py`; updates to
     `docs/ops/w5-native-qualification-host.md`.
   - **Tests:** synthetic Git repositories that pass and that fail each item
     of section 8.1. These include a changed rank overlay, a changed
     `w5_matched_vector_batch.py`, a role-source map pointing a treatment
     key at a different origin, a new `MatchedAttempt` method, an
     inventory entry changed rather than added, and an added inventory
     entry for a path outside the allow-list.
   - R8 runs last, because it guards the final tree.

The operator sequence after R8 needs a separate approval at each sealed
step:

1. **O0.** Residual-custody check (section 6). It may run before R1.
2. **O1.** Freeze H and run the carry-forward check.
3. **O2.** Independent review of the H runtime and diagnostic envelopes.
4. **O3.** NATIVE10-A, then NATIVE10-B, then NATIVE10-C.
5. **O4.** Diagnostic 1 on the sealed cohort.
6. **O5.** Rank-blind review.
7. **O6.** Disposition, or the operator's recovery decision.
8. **O7.** For branch (a) only: fresh activation for H, then `successor-1`.

## 10. Falsifiers

This spec is wrong if any of the following holds. Each item says how it
would be detected.

- **"Exactly one" or "every public binding" was the reviewed floor.** The
  pinned runtime review or the cohort custody records adopted it. The
  section 7.1 review detects this, and the result is branch (e).
- **The rank guest runs treatment code outside item 5's views.** For
  example, a role other than `rank` executes ranking, or code is loaded
  dynamically. The H census and role-source map review detect this.
- **Publication measurements vary across runs of the same cohort and
  treatment closure.** Disagreeing diagnostics or a non-reproducing
  `P_old` detect this.
- **The diagnostic's aggregates reveal golds or case content, or vectors
  outlive the response directory.** The R5 scan, the NATIVE10-C review and
  the envelope review guard against this.
- **The primary exposed a score, rank or metric.** That would change its
  exposure state. The review checks the outbox and the retained logs.
- **The primary's terminal was not produced by `43d6659c` code.** Section
  1's implied facts then fail, and the integrity path applies.
- **W4 or W2 reach code dynamically outside the checked closures, and the
  recovery changed that code.**
- **A successor's preflight differs from the diagnostic for a reason other
  than the corrected defect.**
