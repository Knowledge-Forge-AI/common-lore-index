# ADR 0244: W5 primary attempt recovery

## Status

Accepted for design and generated-data implementation on 2026-12-14. This
ADR records the decision of operator-approved phase
CLOE-RC010-W5-PRIMARY-RECOVERY-DESIGN1, revised by
CLOE-RC010-W5-PRIMARY-RECOVERY-DESIGN2. The CLOE v0.1.0 prompter took both
under the maintainer's delegated authority over sealed studies. The ADR is
subject to DESIGN2's final review.

The ADR authorizes implementation phases R1, R2, R3a, R3b and R4 to R8 of
[the recovery spec](../../../specs/cloe-w5-primary-recovery-v1.md). Those
phases use generated data only. The ADR does not authorize any run on the
sealed cohort. Each custodian or operator step O0 to O9 needs its own
operator approval. That includes the custodian records, each
requalification, each diagnostic and any successor attempt.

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
6. **Only complete terminals are readable.** No host reader accepts a rank
   terminal that did not complete. Five readers check the v1 schema:
   - `grading_handoff.py:42`;
   - `w5_generated_grade_predecessor.py:46`;
   - `w5_generated_rank_interrupt_probe.py:93`;
   - `w5_heldout_qualification_owner.py:211`;
   - `w5_native_rank_exit_witness.py:48`.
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
       digests, before it removes the supervisor.
     - In G it is the one writable `rank-evidence` bind.
   - **Floor acceptance.** An `inconclusive_floor` terminal is accepted
     only after the host verifies the persisted 72-slot all-unstarted
     ledger and its event chain.
   - **No destruction.** Copies are retained. None is destroyed without a
     maintainer decision that cites protocol lines 136-137 and 222.
   - **Precedence.** The launch mapping follows protocol precedence:
     `inadmissible` comes before `cleanup_unverified`. A gate before slot 1
     refuses ranking unless the detailed verdict is `ready` and any
     expected measurement digest matches.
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
     precedence over the floor.
   - **At most one.** The ruling is *at most one*. The code's "exactly one"
     is an implementation defect.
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
     does. It has read-only publications and a limited PostgreSQL login,
     and it never sees a worker response. That guest can still form a
     native or lexical rank. The diagnostic envelope review discloses and
     bounds that residual capability: the guest holds no gold, and its only
     output is the validated diagnostic record.
   - **Request caps.** The rank guest refuses `F6`, `F7` and most of `F9`
     before any journal exists. A diagnostic that reports `F6` or `F7`, or
     a failed request-cap check, therefore does not reproduce attempt 1.
   - **Query encoding.** It is disclosed.
   - **Shared state.** The diagnostic shares no catalog, retirement scope,
     worker attempt or response with any attempt.
   - **Pins.** It uses attempt 1's runtime pins byte for byte, and a
     custody directory that holds only `evaluator.tar`.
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
       reproduce attempt 1. Below the cap, a further diagnostic may run. At
       the cap, the maintainer decides.
   - **Disclosure.** The F names are disclosed in (a), (b) and (c).
   - **Labels.** A complete admissible `successor-1` is the protocol's
     primary (line 129). The spent attempt is recorded as attempt 1.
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
       protocol file byte-identical;
     - an identical W5 treatment closure, in both the host view and the
       rank-effective view, apart from the bounded `attempt.py` change and
       the new floor module that it imports;
     - `roles.rank` and `roles.grade` identical to `43d6659c`, apart from an
       enumerated path list, bounded statement by statement inside each
       changed function;
     - the publication program and its non-map data files byte-identical;
     - an O2 reviewer who recomputes the checker's digest and reproduces
       the deciding items without the checker.
   - **Pin changes.** The rank, grade, owner and `publication_inputs` pins
     change on the new head, and the spec states each one.
   - **W4 exception.** W4's whole-`tools` digest necessarily changes. This
     ADR accepts that difference, bounded by those checks.
   - **If the check fails.** Neither result carries forward, and the
     maintainer decides.
   - **Requalification.** Before any successor, NATIVE10 qualifies the new
     head with three legs, in this order:
     - a generated below-floor run, through G and through the launcher;
     - a generated diagnostic run;
     - a generated complete run gated on that diagnostic's digest.
6. **Implementation plan.** The plan is the spec's phases R1, R2, R3a, R3b
   and R4 to R8. Each is one dispatch with generated data and tests.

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
  and `src/test/int/python/tools/`. `src/test/support` and
  `src/test/fixtures` stay unchanged;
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
  difference to a named ruling.
