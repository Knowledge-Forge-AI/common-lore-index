# W5 Native Qualification Host

The W5 generated native qualification host runs on the operator machine. It
starts the outer supervisor and relays the operator's stage approvals through a
private mailbox. NATIVE7 passed on `b1b116f9` (tree `8f0e512d`, published as
`a92cafbc` after an author-identity rewrite) with all five stages approved
(publication, activation, rank, model, grade) and cleanup verified. During that
run the host code was an out-of-tree handoff draft. `CLOE-RC010-W5-HOST-INTREE1`
moves that host into `tools/`, so the sealed held-out study and any
requalification run reviewed in-tree code. `CLOE-RC010-W5-RENDER-PREDECESSOR1`
adds the in-tree rank entry renderer, a reviewed passed-predecessor kind and an
in-tree preparation entry point. `CLOE-RC010-W5-PREP-INTREE1` adds the grade
entry renderer, builds the owner, publisher and input projection from the
checkout, binds the predecessor's start intent, pins the host's whole import
closure and retires the older rehearsal launcher.

NATIVE7's RESULT still binds `(candidate, tree)` = (`b1b116f9`, `8f0e512d`),
and the recorded evidence is not edited. After the identity rewrite,
`b1b116f9` survives only on a local backup branch and is not an ancestor of
the candidate, so the runner's ancestry check can't use it.
`CLOE-RC010-W5-REWRITE-PREDECESSOR1` lets a successor binding name the
published commit instead: for NATIVE7, `predecessor.published_commit` is
`a92cafbccf08314898f1c84a0ad48f7d89d74711`. The runner proves the
equivalence before using that commit for ancestry, and the exact review must
name it (see "Identity-rewritten predecessor" under "Successor boundary").

`CLOE-RC010-W5-FAILPOINT-TERMINAL1` lets an attempt whose bundle declares
`qualification_failure_point` finish. The startup prints the exact failure
record in a failure terminal line, and the host driver accepts that line only
in place of the declared point's stage frame. The runner records it as
`evidence/<PHASE>-FAILURE-QUALIFIED.json`, never as a TERMINAL, and a new
`failure_qualified` predecessor kind lets the next attempt bind it (see
"Failure-qualified kind" under "Successor boundary" and the NATIVE8 plan under
"Qualification owner").

## Draft to in-tree mapping

Each "draft sha256" is the pin recorded in the NATIVE7 dossier
(`host_source_sha256s`, or the dossier's new artifacts for the mailbox helper).
"Byte-identical" means the in-tree file has exactly that digest.

| Draft file | Draft sha256 | In-tree file | Change |
|---|---|---|---|
| `run_w5_generated_qualification_native7_v11.py` | `f80e68d6…` | `tools/run_w5_generated_qualification.py` | non-mechanical, see below; RENDER-PREDECESSOR1 adds the passed-predecessor kind; REWRITE-PREDECESSOR1 adds the identity-rewritten predecessor ancestry; FAILPOINT-TERMINAL1 adds the FAILURE-QUALIFIED record and the failure-qualified kind; RUNNER-PINS1 keeps the host census pins for the loaded-source checks |
| `w5_native_qualification_mailbox_native7_v11.py` | `77f93315…` | `tools/w5_native_qualification_mailbox.py` | non-mechanical, see below |
| `w5_native_qualification_supervisor_native7_v11.py` | `6736b3f5…` | `tools/w5_native_qualification_supervisor.py` | byte-identical at adoption; FAILPOINT-TERMINAL1 adds the declared failure terminal |
| `w5_generated_supervisor_lifecycle.py` | `76317027…` | `tools/w5_generated_supervisor_lifecycle.py` | byte-identical; replaces the older in-tree file |
| `w5_generated_supervisor_envelope.py` | `353d32f6…` | `tools/w5_generated_supervisor_envelope.py` | byte-identical; replaces the older in-tree file |
| `w5_generated_outer_engine.py` | `4511be7b…` | `tools/w5_generated_outer_engine.py` | byte-identical; replaces the older in-tree file |
| `w5_native_qualification_host_replies.py` | `5a9104c4…` | `tools/w5_native_qualification_host_replies.py` | byte-identical at adoption; `CLOE-RC010-W5-HELDOUT-CALLER5` changed it, and it is now `c774482e…` |
| `w5_native_qualification_runtime_offer.py` | `c970c754…` (not pinned at run time) | `tools/w5_native_qualification_runtime_offer.py` | byte-identical; provenance below |
| `w5_native7_checkout_host_modules.py` | `f11ee8cf…` | none | dropped; in-tree imports replace the loader |
| out-of-tree `context.py` helpers `git`, `snapshot`, `state`, `put`, `sha`, `enc`, `load` | `4130a5cd…` | `tools/w5_native_qualification_attempt.py` | adopted without private paths; `put` takes the run root explicitly; RENDER-PREDECESSOR1 moves the binding to v2, PREP-INTREE1 to v3; REWRITE-PREDECESSOR1 adds the optional `predecessor.published_commit` and its equivalence proof |

The four stage modules NATIVE7 loaded from the candidate checkout were already
in-tree at the same digests:

- `w5_native_qualification_stage_frames.py`: `613fc3cf…` (FAILPOINT-TERMINAL1
  adds the failure terminal reader and writer)
- `w5_native_qualification_observation.py`: `b79b37b2…` (unchanged)
- `w5_native_qualification_pin.py`: `c43cc610…` (unchanged)
- `w5_native_qualification_live_stages.py`: `9136b059…` (FAILPOINT-TERMINAL1
  adds the declared early terminal)

The adopted lifecycle, envelope and outer engine are strict supersets of the
older in-tree files: every earlier function keeps its behavior.

### Non-mechanical changes

**Per-attempt constants.** The runner and mailbox helper used to hard-code the
phase, predecessor phase and source, predecessor projection, NATIVE6 stage list
and refusal, mailbox, projection, projection evidence, input roots, prior grant,
owner projection, and protected checkout paths and baselines. All of these now
come from one reviewed attempt binding (below). The runner's candidate checkout
is the repository containing it.

**Asserts become explicit raises.** Every `assert` in the runner and mailbox
helper is now `require_host(condition, code)`. That raises
`ValueError("matched_input:w5_qualification_host_<code>")` and never
`RuntimeError`. The supervisor owner treats a `RuntimeError` as a possible
refusal, so a host check can't be mistaken for one. The successor boundary
gives each check its own code. When the binding names a refused predecessor,
an exit-0 record is refused: as `w5_qualification_host_predecessor_passed` if
it carries every refused field, otherwise earlier as
`w5_qualification_host_predecessor_fields` (a real passed result such as
NATIVE7's lacks `refusal`, `preflight_passed` and `terminal_receipt_sha256`). A
passed predecessor needs the passed kind (see "Successor boundary"). This
applies to `require_host`
checks only. The reviewed preflight (`w5_preflight_*`), the bounded `git`
helper and the optimized-Python guard keep their NATIVE7 `RuntimeError`. Those
run outside the supervisor's refusal path.

**Optimized-Python guard.** The runner, mailbox helper and attempt module raise
`RuntimeError` at import, before any other import, when `not __debug__ or
sys.flags.optimize`. The adopted host modules contain no `assert` statements,
and a unit test enforces that.

**Loader replaced by provenance checks.** The checkout-module loader is gone.
Instead:

- The review's `host_source_sha256s` keys are exactly the in-tree paths:
  - `tools/run_w5_generated_qualification.py`
  - `tools/w5_native_qualification_attempt.py`
  - the supervisor, lifecycle, envelope, outer engine and host replies
  - the four stage modules
- Each listed file must equal its pin and its `HEAD` blob, and its loaded
  module must come from that file. The runner may run as `__main__`, but must
  not also be imported under its own name.
- `verify_loaded_sources` runs in the runner before the supervisor starts and
  again after it returns, before any result record is written. In the mailbox
  helper it runs at entry and again before each publish. Unpinned transitive
  imports were trusted by path in NATIVE7. They are now pinned by the host
  import census (see "Host import census"). It requires all of the following:
  - Python started with bytecode writes disabled.
  - Every loaded module comes from `tools/`, `src/main/python`,
    `src/test/support/python` or the interpreter's own prefixes.
  - No interpreter-side module shadows a repository top-level name.
  - Every loaded repository module is in the census at its pinned digest
    (`loaded_source_unpinned:<path>`, `loaded_source_pin:<path>`).
  - Every loaded repository module equals its `HEAD` blob and has no bytecode
    cache present, so it was compiled from source.

- The review's `host_source_sha256s` omits the mailbox helper and the runtime
  offer. Both run only in the separate mailbox-helper process. The host import
  census covers them: its entries include both, and the census file itself is
  a reviewed host source. The helper requires this checkout's `HEAD` commit and
  tree to equal the projection evidence's and the bundle's candidate
  (`mailbox_candidate`). The candidate tree therefore fixes the census bytes,
  and the census must equal its `HEAD` blob. In addition, the operator's
  runtime review pins the runtime envelope the offer renders, and the runner
  re-reads every reply by digest.

**Review binding.** The exact review must be a JSON object whose
`attempt_binding_sha256` equals the binding digest. A missing field refuses as
`w5_qualification_host_review_binding`.

**Binding tightening.** NATIVE7 always protected two checkouts. `protect`
refuses an empty `protected_checkouts` list (`protected_empty`), so the runner
stops before reading the review. The mailbox helper also requires `--mailbox`
to equal the binding's `mailbox` (`mailbox_binding`), matching the runner's own
check.

**Transitive provenance of what ran.** The NATIVE7 delegate ran the runner and
mailbox helper from the draft directory. That directory was therefore
`sys.path[0]`, ahead of the scratch `tools/` directory and the candidate
checkout (`w5-native7-source-checkout`, clean at `b1b116f9`). A static import
closure of the NATIVE7 runner, supervisor and mailbox helper, resolved in that
order, finds no stale module in the closure. The checkout loader forces the
four stage modules, as it did in the run. Draft-dir copies that differ from
in-tree (`w5_native_qualification_stage_frames`,
`w5_native_qualification_live_stages`, `w5_generated_role_staging`) were
either loader-overridden or outside the closure. Every module the closure
resolved from the draft or scratch directory is one of these three kinds:

- a file adopted here at the same digest: outer engine, envelope, lifecycle,
  host replies, runtime offer;
- the versioned runner, supervisor or mailbox helper itself;
- the dropped loader or `context.py`.

Every other module resolved to the checkout, whose bytes equal this `HEAD`.
This analysis is static: it reads `import` statements and doesn't follow
`importlib` calls.

**Runtime offer provenance.** NATIVE7 resolved the runtime offer from the draft
directory without pinning it. Its mtime predates the run. Re-rendering it
read-only from the NATIVE7 inputs (scope evidence, bundle, owner
`w5_role_source_bootstrap.py`, prior grant protocol and the recorded publication
observation) reproduces the delivered `runtime-envelope.json` byte for byte
(`sha256:427d6592…`). That digest is also in the delegate log.

## Attempt binding

The binding has schema `cloe-w5-native-qualification-attempt-binding-v3`, with
exactly these keys. No v1 binding was ever executed (NATIVE7 used the draft's
constants), and no v2 binding was executed, so v1 and v2 are both refused as
`binding_fields`.

| Key | Value |
|---|---|
| `schema` | the schema name |
| `phase` | `RC010-W5-GENERATED-QUALIFICATION-NATIVE<n>`, optionally suffixed `-ATTEMPT2` to `-ATTEMPT9` (FAILPOINT-TERMINAL1) |
| `run_root` | absolute, canonical run directory |
| `mailbox` | `private/...` |
| `projection` | input projection directory (`bundle.json`, `grant-review-draft.json`, `startup.py`, `approval/`, and since W5REC-R3a an empty `rank-evidence/`) |
| `projection_evidence` | projection scope evidence JSON |
| `inputs` | exactly `owner`, `publisher`, `guest`, and `prior` (the directory with `worker/`, `artifacts/`, `sdk.tar`, `postgres.tar`, the release wheel and `grant.json`) |
| `predecessor` | exactly `kind`, `phase`, `terminal` (the predecessor result record), `terminal_receipt`, `intent`, `projection`, `source` (`[commit, tree]`), `stages_approved`, `refusal`, and optionally `published_commit`; rules per kind below |
| `protected_checkouts` | a list of `{root, baseline}`; the runner refuses an empty list |

Predecessor kinds:

| `kind` | `refusal` | `terminal_receipt` | `intent` | `stages_approved` |
|---|---|---|---|---|
| `refused` | a `w5_*` refusal code | `null` | `null` | a prefix of the stage order |
| `passed` | `null` | a run-root member, different from `terminal` | exactly `private/<predecessor phase>-INTENT.json`, present | all five stages |
| `failure_qualified` | `null` | a run-root member, different from `terminal` (the FAILURE-QUALIFIED record) | exactly `private/<predecessor phase>-INTENT.json`, present | the stages before one failure point: publication, activation, rank (`before_observer`), or those and model (`after_observer`) |
| `floor_qualified` | `null` | a run-root member, different from `terminal` (the FLOOR-QUALIFIED record) | exactly `private/<predecessor phase>-INTENT.json`, present | exactly publication, activation, rank and model |

The `failure_qualified` kind and the phase suffix are additive: no executed v3
binding named either, so the schema stays v3. The suffix lets one NATIVE`<n>`
qualification chain separately approved attempts, each with its own phase and
therefore its own INTENT and evidence names. `-ATTEMPT1`, `-ATTEMPT0`,
`-ATTEMPT10`, a bare `-ATTEMPT` and lower case all refuse as `binding_phase`
(or `binding_predecessor_phase`). W5REC-R7 added the `floor_qualified` kind
the same way, under the same v3 schema (see "`floor_qualified` predecessor"
under "Generated qualification support").

Any other kind refuses as `binding_predecessor_kind`. A field that doesn't fit
its kind refuses as `binding_predecessor_refusal`,
`binding_predecessor_terminal_receipt`, `binding_predecessor_intent` or
`binding_predecessor_stages`.

`published_commit` is allowed for any kind. Absent, the binding behaves
exactly as before. Present, it must be a full 40-hex object id that differs
from `source[0]`. Otherwise, including an explicit `null`, it refuses as
`binding_predecessor_published`. Any other extra predecessor key still
refuses as `binding_predecessor`. The binding digest covers the field, and the
runner proves the equivalence at run time (see "Identity-rewritten
predecessor").

Path rules:

- Every path except `run_root` and the protected roots is relative to
  `run_root`.
- These paths have no empty, `.` or `..` component and must resolve to
  themselves, so no symlinked component is allowed.
- `mailbox` and each baseline must be under `private/`.
- Protected roots are absolute and canonical, and must be the Git top level of
  their own checkout. Each must equal the state recorded in its baseline both
  before the run and after it. The candidate checkout must have no Git status
  output.
- The binding itself is read from a mode-0700 directory under
  `run_root/private` and must match `--binding-sha256`.

## Successor boundary

`verify_successor_boundary` (in
`tools/w5_native_qualification_successor_boundary.py` since CI175-FIXES1)
checks the predecessor result record named by
`predecessor.terminal` against the binding's kind. Every kind requires:

- exactly one reviewed successor start;
- the predecessor phase and source equal to the binding;
- zero residual containers, networks and volumes, each an integer;
- `sealed_study_executed` false;
- exactly one consumed start;
- the predecessor bundle and grant equal to the predecessor projection's;
- a successor bundle and grant that differ from the predecessor's.

**Refused kind.** The NATIVE7 checks are unchanged and keep their relative
order and codes. Two checks are new:

- A record missing any refused field refuses first as `predecessor_fields`;
  this used to be an uncoded `KeyError`. A real passed result (NATIVE7's shape,
  without `refusal`, `preflight_passed` or `terminal_receipt_sha256`) bound as
  refused therefore fails here, not as `predecessor_passed`. Only an exit-0
  record that carries every refused field reaches `predecessor_passed`.
- A record carrying any passed marker (`outcome`, `cleanup_verified`,
  `terminal_evidence`, `terminal_evidence_sha256`, `terminal_sha256`) refuses
  as `predecessor_ambiguous`.

**Passed kind.** This is for a requalification after source changes, such as a
successor to the passed NATIVE7.

- The record must hold these 19 fields: `launcher_exit`, `outcome`, `phase`,
  `candidate`, `tree`, `bundle_sha256`, `grant_sha256`, `cleanup_verified`,
  the three residue counts, `sealed_study_executed`, `stages_approved`,
  `successor_starts_consumed`, `terminal_evidence`,
  `terminal_evidence_sha256`, `terminal_sha256`, `exact_review_sha256` (bare
  hex) and `preparation_identity_sha256` (`sha256:` form). The last two were
  optional before PREP-INTREE1; the start-intent check needs both.
- It may also hold the free-text lists `generated_only_exceptions` and
  `sealed_study_preconditions`.
- Any other key, including `refusal`, `preflight_passed` or
  `terminal_receipt_sha256`, refuses as `predecessor_passed_fields`.
- `outcome` must be `passed` and `launcher_exit` the integer 0
  (`predecessor_outcome`), and `cleanup_verified` must be true
  (`predecessor_cleanup`).
- `terminal_evidence` must equal the binding's `terminal_receipt` path, and the
  receipt bytes must hash to `terminal_evidence_sha256`
  (`predecessor_terminal_evidence`).
- The receipt is the runner-written `evidence/<PHASE>-TERMINAL.json`. It must
  have exactly `schema` (the supervisor terminal schema), `bundle_sha256`,
  `terminal_sha256`, a positive integer `terminal_bytes`, and `cleanup_verified`
  and `generated_only` both true. Its bundle and terminal digests must equal
  the record's (`predecessor_terminal_receipt`).
- The start intent is the runner-written `private/<PHASE>-INTENT.json`, read
  from the binding's `intent` path; that path must equal
  `private/<record phase>-INTENT.json` (`predecessor_intent`). Its bytes must
  be exactly the runner's encoding (`intent_record`, shared by the runner's
  writer and this check): the keys `candidate`, `tree`, `bundle_sha256`,
  `grant_sha256`, `review_sha256`, `command_sha256` (bare hex),
  `generated_only` (true) and `preparation_identity_sha256`, indented and
  sorted. Candidate, tree, bundle, grant and preparation identity must equal
  the record's, and `review_sha256` must equal the record's
  `exact_review_sha256`. Anything else, including an extra key or a
  re-encoded file, refuses as `predecessor_intent`.
- The binding must name all five stages, and the record must equal them.
- The successor candidate and tree must each differ from the predecessor's
  (`successor_source`).

NATIVE7's 21-key RESULT matches this schema exactly, and its INTENT passes the
start-intent check against it. The binding's `predecessor.terminal` is the
RESULT file, which the exact review pins as `predecessor_terminal_sha256`, and
the RESULT pins the receipt digest. The exact review also pins the INTENT as
`predecessor_intent_sha256` (`null` for a refused predecessor). The runner
checks it against the bound file before the boundary
(`review_predecessor_intent`).

**Failure-qualified kind (FAILPOINT-TERMINAL1).** This binds a NATIVE8
failure-point attempt that the runner recorded as qualified. Like the passed
kind, the successor candidate and tree must each differ, the record must hold
exactly one consumed start, and the start intent is checked the same way.

- The record must hold these 20 fields: `launcher_exit`, `outcome`, `phase`,
  `candidate`, `tree`, `bundle_sha256`, `grant_sha256`, `cleanup_verified`,
  the three residue counts, `sealed_study_executed`, `stages_approved`,
  `successor_starts_consumed`, `exact_review_sha256`,
  `preparation_identity_sha256`, `failure_point`, `failure_evidence`,
  `failure_evidence_sha256` and `failure_record_sha256`. It may also hold the
  two free-text lists. Any other key, including every passed-only key
  (`terminal_evidence`, `terminal_evidence_sha256`, `terminal_sha256`) and
  every refused-only key, refuses as `predecessor_failure_fields`.
- `outcome` must be `failure_qualified` and `launcher_exit` the integer 0
  (`predecessor_outcome`); `cleanup_verified` must be true
  (`predecessor_cleanup`).
- `failure_evidence` must equal the binding's `terminal_receipt` path, and the
  bytes must hash to `failure_evidence_sha256`
  (`predecessor_failure_evidence`).
- The receipt is the runner-written `evidence/<PHASE>-FAILURE-QUALIFIED.json`
  (schema `cloe-w5-native-qualification-failure-qualified-v1`, runner
  encoding). It has exactly `schema`, `bundle_sha256`, `failure_point`,
  `stages_approved`, `failure_record`, `failure_record_sha256`,
  `failure_record_bytes`, and `cleanup_verified` and `generated_only` both
  true. Its bundle, point and record digest must equal the record's, its stages
  must be exactly those before its point, and the embedded record must be the
  owner's exact `cloe-w5-heldout-qualification-failure-v1` record for that
  point with that digest and length (`predecessor_failure_receipt`).
- The binding's stages and the record's must equal the stages before the
  record's failure point (`predecessor_stages`).

A failure-qualified RESULT never satisfies a passed requirement. Bound as
passed, it fails `predecessor_passed_fields`; a RESULT forged to the passed
shape cannot use a FAILURE-QUALIFIED record as its terminal receipt
(`predecessor_terminal_receipt`). Bound as refused, it fails
`predecessor_fields`. The operational caller's `refuse_non_operational`
refuses both: the record by its `cloe-w5-native-qualification` schema and its
`generated_only` key, the RESULT by its `grant_sha256` and
`preparation_identity_sha256` keys. The sealed held-out activation
and the operational caller therefore still need a passed RESULT and its
TERMINAL.

Trust boundary: the RESULT is a reviewed operator dossier, not runner output.
The receipt attests the bundle, the supervisor terminal and cleanup. The
INTENT, written by the runner when the supervisor start was reserved, attests
that this start used the RESULT's candidate, tree, bundle, grant, exact review
and preparation identity. Stage approval is implied by the receipt. The runner
approves publication before the stage driver starts. The driver
(`bind_host_stage_driver`) waits for the supervisor terminal only after it has
approved and delivered activation, rank, model and grade in order. Since
FAILPOINT-TERMINAL1 the runner also records each approval as its reply is
published, and writes the TERMINAL receipt only for a verified, non-refusal
terminal of a bundle that declares no failure point, after all five recorded
approvals (`terminal_stages`). A failure-point attempt never writes a TERMINAL.
A receipt that names this RESULT's bundle and terminal therefore implies all
five approvals for the start the INTENT attests. A FAILURE-QUALIFIED record
likewise implies exactly the approvals before its point. The residue counts and the
consumed-start count still rest on the reviewed RESULT digest.

The embedded failure record rests on the container's own attestation, as a
passed TERMINAL's `terminal_sha256` does. On the host, the driver and runner
check only the shape of the record's `reservation_sha256` and
`terminal_sha256` (64 lowercase hex characters). Neither digest is bound to
anything the host observes.

The four-attempt NATIVE8 order (see the NATIVE8 list; FAILPOINT-DIAG1 inserted
a repeat `before_observer` attempt after attempt 1's refusal) is not enforced
mechanically. The boundary accepts any failure-qualified predecessor for a
successor with any failure point, or none. It does not tie an `-ATTEMPT<n>`
suffix to the predecessor's attempt number, so an `-ATTEMPT3` phase could bind
the bare NATIVE8 attempt directly. The exact review is the only control on the
order: before passing an attempt, the reviewer must confirm that its
predecessor and failure point are the ones the plan names.

**Identity-rewritten predecessor.** After the boundary, the runner checks that
the predecessor commit is an ancestor of the candidate `HEAD` (`git merge-base
--is-ancestor`, a bounded Git observation failure otherwise). When the binding
omits `published_commit`, that commit is `source[0]`, as before. When the
binding names one, `predecessor_ancestor` (in the attempt module) first
requires each of these, in order:

1. the published commit differs from the recorded one
   (`predecessor_published_distinct`);
2. the recorded commit object exists locally as a commit
   (`predecessor_recorded_object`);
3. its tree equals the recorded tree `source[1]`
   (`predecessor_recorded_tree`);
4. the published commit's tree equals that same tree
   (`predecessor_published_tree`; a missing published object also refuses
   here);
5. the published commit is an ancestor of `HEAD`
   (`predecessor_published_ancestor`);
6. the recorded commit is not an ancestor of `HEAD`
   (`predecessor_recorded_ancestor`). If it were, the field must be absent.

Only then does the ancestry check use the published commit. Each code is
`w5_qualification_host_<code>`. These probes run with replace refs and grafts
disabled (`GIT_NO_REPLACE_OBJECTS=1`, `GIT_GRAFT_FILE` set to the null device)
and lazy fetch disabled (`GIT_NO_LAZY_FETCH=1`), so the equivalence rests on
real local objects and never touches the network. A Git failure other than a
negative answer, such as a broken repository, is a bounded Git observation
failure, never a refusal code. The final `merge-base --is-ancestor` itself
still runs in the runner's ordinary Git environment, exactly as when the field
is absent; after the proof above it can only repeat a check that already
passed, or fail closed.

The published commit replaces the recorded one only in the ancestry check.
`predecessor_source` still compares the RESULT with the recorded `(commit,
tree)`, and `successor_source`, `successor_starts` and the per-kind rules are
unchanged. So a passed predecessor still needs a successor candidate and tree
that each differ from the recorded ones.

The only equivalence proven is tree identity. Any distinct commit with the
recorded tree that is an ancestor of `HEAD` would pass, for example a later
commit that restores the tree. The reviewer must therefore confirm that the
named commit is the rewritten predecessor itself. The binding digest covers the
field, and the exact review must carry it as `predecessor_published_commit`
(`review_predecessor_published`, checked right after
`review_predecessor_intent`). The runner reads that key with `.get`, so a
review without it is accepted only when the binding omits the field. Existing
reviews therefore stay valid. A review that omits or changes a field the
binding names, or names one the binding omits, refuses.

## Rank entry renderer

`tools/w5_rank_entry_render.py` renders `entry/rank.py` from
`tools/w5_role_templates/rank-entry.template` (`55823c67…`). That template is
the executed NATIVE7 (v11) entry with four sentinels, each present exactly
once:

- `@BOOTSTRAP_SHA256@`, the sha256 of `tools/w5_role_source_bootstrap.py`
  (`83e5bb56…`);
- `@RUNTIME_RECEIPT_SHA256@`, the sha256 of the rank `role-runtime.json`
  (public artifact digests only): the v11 receipt `8bf1c6b0…`, or since
  PRIOR-REFRESH1 the CI176 receipt `466dcca4…` (see "Prior successor");
- `@RANK_AUXILIARY_SHA256@`, the sha256 of the canonical rank auxiliary
  `{attempt_id: rc010-w5-native-qualification1, private_markers:
  [GENERATED_NATIVE_QUALIFICATION_PRIVATE_MARKER], worker_source_closure}`.
  The closure is the in-tree flat worker closure. The result is `e880c6af…`.
- `@MODE_CONDITION@`, the closed diagnostic mode set.

The mode set gives these renders:

| Mode set | Render |
|---|---|
| `synthetic` only | `faf64d18…` (the v1 qualification render) |
| `synthetic` and `held_out` | `844a5184…` with the v11 receipt (the v7 widening that NATIVE3–NATIVE8 ran); `0585d9c6…` with the CI176 receipt (the current map pin, PRIOR-REFRESH1) |

The renderer refuses any other mode set, a digest that isn't 64 lowercase hex
characters, a template without exactly one of each sentinel, and a render that
doesn't compile to exactly one `run_rank_guest` call (with those keyword
literals) and one mode test. The earlier synthetic-only map pin `72ed43af…`
came from older tooling and isn't reproduced.

The builder `build_rank_capsule` takes the reviewed map digest as input,
rather than recomputing it from the bytes it checks. It then:

1. checks the runtime receipt's exact key set and canonical bytes;
2. renders the auxiliary and the entry;
3. requires the entry to equal the map's `rendered_entry` pin;
4. rebuilds the manifest and requires its digest to equal
   `manifest_sha256.rank`;
5. runs the in-tree `project_role_source` reader with both external pins;
6. reads each `installed/` member against its pin;
7. writes a new capsule (directories 0700, files 0600) and re-verifies it with
   `verify_source` and `read_rank_auxiliary`.

Run it from the candidate checkout, with the environment given under
"Invocation" below:

```sh
python "$REPO/tools/w5_rank_entry_render.py" --map-sha256 "$MAP_SHA" \
  --installed "$RANK_INSTALLED_TREE" --runtime-receipt "$RANK_ROLE_RUNTIME" \
  --output "$NEW_CAPSULE_DIR"
```

Built from this candidate, with the v11 rank `source/installed` tree and the
v11 `controls/role-runtime.json`, the output matches the executed v11 rank
capsule byte for byte: 1019 files, entry `844a5184…`, auxiliary `e880c6af…`,
manifest `6cbc2a43…`. That reproduction needs the NATIVE7 map rows; the
current map pins the CI176 render instead.

Every check that can fail before writing runs before `--output` is created. A
failure while writing or in the final re-verification (`verify_source`,
`read_rank_auxiliary`) leaves the partial capsule directory in place for inspection; a rerun refuses
it as `w5_rank_capsule_output` until the operator removes it.

### Operational render (CALLER6)

`build_rank_capsule` still refuses any render other than the map's pin, so
the qualification path is unchanged. The operational rank capsule for the
held-out caller is built by `build_operational_rank_capsule`, from the same
template, bootstrap, runtime receipt and `QUALIFICATION_MODES` (held_out
capable, so the rank semantics are the qualification render's). Only the
auxiliary differs. It names the operational attempt id (the owner plan's
phase) and the maintainer's private markers. The map can't pin that render
ahead of time, so `operational_rank_source` derives it from the reviewed map:

1. it checks the map digest against the caller's expected digest and the rank
   row shape;
2. it rebuilds the map's own rank manifest and requires it to equal
   `manifest_sha256.rank`, then runs `project_role_source` on it unchanged;
3. it parses the canonical auxiliary. The attempt id must differ from the
   qualification attempt (`w5_rank_capsule_operational_attempt`), and the
   markers must be 1–128 non-blank, as `PrivateMarkerScope` requires
   (`w5_rank_capsule_operational_markers`). Re-rendering the auxiliary with
   the in-tree worker closure must be byte-equal
   (`w5_rank_capsule_operational_auxiliary`);
4. it renders the entry and returns the operational manifest: the map's rank
   rows with only `entry/rank.py` replaced.

The builder then reads the `installed/` members and writes and re-verifies the
capsule exactly as `build_rank_capsule` does. Its report adds
`source_manifest_sha256` and `rank_command_shape`. The reviewer pins the
former as the envelope's `rank_source` and the latter as `rank_command_shape`:
the command template embeds the source digest, so a per-run `rank_source` needs
a recomputed shape.

```sh
python "$REPO/tools/w5_rank_entry_render.py" --map-sha256 "$MAP_SHA" \
  --installed "$RANK_INSTALLED_TREE" --runtime-receipt "$RANK_ROLE_RUNTIME" \
  --operational-attempt-id "$PHASE" --private-markers "$MARKERS_JSON" \
  --output "$NEW_CAPSULE_DIR"
```

`--private-markers` names a canonical JSON list of strings. The two operational
options are required together. With the real map, the real receipt
(`8bf1c6b0…`), attempt `rc010-w5-operational-golden1` and the single marker
`GOLDEN_FIXTURE_PRIVATE_MARKER`, the unit test pins auxiliary `1856a477…`,
entry `368697c3…`, manifest `49511f85…` and shape `f311b26d…` over 133 tracked
members. The test also covers drift refusals for template, bootstrap, tracked
member, installed member, map digest, manifest pin, worker closure, the
qualification attempt and invalid markers. The source-map reader refuses the
operational manifest as the rank census manifest and still accepts the
unchanged map.

The marker list is a maintainer input that no reviewed artifact pins. Its
auxiliary digest reaches the entry and the manifest, so the pinned manifest
can confirm a guessed marker set; the markers must not be guessable.

## Grade entry renderer

`tools/w5_grade_entry_render.py` renders `entry/grade.py` from
`tools/w5_role_templates/grade-entry.template` (`9dbecc4c…`). That template is
the executed NATIVE7 (v11) entry with two sentinels, each present exactly once:

- `@BOOTSTRAP_SHA256@`, the sha256 of `tools/w5_role_source_bootstrap.py`
  (`83e5bb56…`);
- `@RUNTIME_RECEIPT_SHA256@`, the sha256 of the grade `role-runtime.json`:
  the v11 receipt `97283454…`, or since PRIOR-REFRESH1 the CI176 receipt
  `de9069f1…`.

The v11 render is `d0ee688c…`, the entry NATIVE7 and NATIVE8 executed. The
CI176 render `b9cba1fa…` is the current map pin. The renderer refuses a digest that
isn't 64 lowercase hex characters, a template without exactly one of each
sentinel, and a render that doesn't compile to exactly one
`run_grade_guest(sys.argv[1:], …)` call with exactly those two keyword
literals. The grade receipt must be canonical, name `grade`, carry bare-hex
wheel and archive digests, and have a null model profile and requirements, as
the guest runtime view requires for grade.

`build_grade_capsule` mirrors the rank builder (map digest as input, entry pin,
manifest `35d3109e…`, in-tree reader, pinned `installed/` members, a new
0700/0600 capsule re-verified with `verify_source`). Its controls are
`role-runtime.json` and `role-source-manifest.json`. Built from this candidate
with the v11 grade `source/installed` tree and receipt, it matches the
executed v11 grade capsule byte for byte: 1012 files. Its command line matches
the rank renderer's.

## Host import census

`tools/w5_native_qualification_host_closure.json` pins every repository module
the four host entry points reach through static imports. The entry points are
the runner, supervisor, mailbox helper and runtime offer. Modules are resolved
in the runtime `sys.path` order: `tools/` (the script directory) first, then
`src/main/python` and `src/test/support/python` as `PYTHONPATH` gives them.
The first root wins, and namespace portions are used only when no module or
package is found. The census is canonical JSON with `schema`, `entries`,
`roots` and `members` (repository path to sha256). At PREP-INTREE1 it pins 653
modules; a real import of the four entries loads 561 of them.

- Regenerate it with `python -B tools/w5_native_qualification_host_closure.py
  --write`, after removing the old file. It hashes the working tree, so the
  census can be regenerated in the same change that edits a member. `--check`
  refuses drift, and a unit test requires the committed census to equal a
  fresh render.
- Any edit to a census member needs a regenerated census, which is a reviewed
  host source.
- The walk is static. It follows `import` statements, including those inside
  functions, but not `importlib` calls. None of the host modules loads code
  dynamically. A module loaded some other way is refused at run time as
  unpinned.

## Preparation entry point

`tools/w5_native_qualification_prepare.py --binding-draft <json>` writes two
new mode-0600 records under the bound run root, then prints both digests:

- `private/attempt-binding.json`: the canonical binding, accepted by the
  runner's own parser against the live filesystem;
- `private/exact-review-fields.json`.

The review fields are all derived:

- `attempt_binding_sha256`;
- `bundle_sha256` and `grant_sha256`, from the projection evidence, each
  checked against the projection's `bundle.json` and `grant-review-draft.json`;
- `predecessor_terminal_sha256`, which must equal both the projection value and
  the record on disk;
- `predecessor_intent_sha256`, the digest of the bound start intent (`null`
  for a refused predecessor);
- `predecessor_published_commit`, the binding's `predecessor.published_commit`
  (`null` when the binding omits it). Preparation doesn't check the
  equivalence; the runner does;
- `preparation_identity_sha256`;
- `host_source_sha256s`, where every working file must equal its `HEAD` blob
  (it now includes the host import census);
- `successor_starts: 1`, now emitted mechanically instead of asserted by the
  reviewer;
- `qualification_failure_point` (FAILPOINT-TERMINAL1), the projected
  `bundle.json` value, `null` when absent. The projection evidence must carry
  the same value (`prepare_failure_point`).
- `qualification_expected_floor` and `expected_measurement_sha256`
  (W5REC-R7), emitted only when present (see "Expected fields").

The runner requires the review to carry `qualification_failure_point` equal to
the projection evidence's (`review_failure_point`, right after
`review_predecessor_published`), and the loaded bundle's value to equal it too
(`input_failure_point`). A review without the key refuses, so every exact
review prepared before FAILPOINT-TERMINAL1 must be regenerated on this commit.

Before writing, it also refuses an empty `protected_checkouts` list as
`w5_qualification_host_protected_empty`, as the runner's `protect` would. If
reading the written binding back fails, it removes that binding before raising,
so a failed run leaves neither record and can be rerun.

It never writes `verdict`. The exact reviewer adds `"verdict": "pass"` to these
fields to produce the review file that the runner takes with `--review` and
`--review-sha256`. A unit test requires the emitted fields plus `verdict` to be
exactly the keys the runner reads.

### Building the attempt inputs

`tools/w5_native_qualification_prepare.py --preparation-draft <json>` builds
the attempt's inputs from this checkout. Every output must not exist yet. The
draft has schema `cloe-w5-native-qualification-preparation-draft-v1` and
exactly these keys:

| Key | Value |
|---|---|
| `schema` | the schema name |
| `run_root` | absolute, canonical run directory; every other path is relative to it |
| `map_sha256` | reviewed digest of `tools/w5_role_sources/source-map-v1.json` |
| `installed` | the release-wheel installed tree |
| `rank_runtime_receipt`, `grade_runtime_receipt` | the role `role-runtime.json` receipts |
| `prior`, `prior_bundle_sha256` | the prior interruption inputs directory and its reviewed `bundle.json` digest |
| `wheel_source_commit` | the commit the release wheel was built from; `src/main` and `pyproject.toml` must not have changed since |
| `predecessor` | exactly `result`, `projection_evidence`, `projection` |
| `attempt` | the positive attempt number in the preparation identity |
| `spent_projection_evidence` | older projection evidence whose bundle and grant must not be reused |
| `outputs` | exactly `guest`, `owner`, `publisher`, `projection`, `evidence` |
| `qualification_failure_point` | optional; `before_observer` or `after_observer` (see "Qualification owner") |
| `prior_successor_sha256` | optional; the reviewed digest of `prior/prior-successor.json` (see "Prior successor") |
| `qualification_expected_floor` | optional; `true` selects the floor cohort, which requires it; excludes a failure point and an expected measurement (W5REC-R7, see "Expected fields") |
| `expected_measurement_sha256` | optional; bare hex, carried into the rank plan; excludes a failure point and an expected floor (W5REC-R7, see "Expected fields") |

The NATIVE7 generators it replaces (scratch `tools/`, sha256 prefix):

| Generator | sha256 | In-tree |
|---|---|---|
| `prepare-rc010-w5-qualification-role-capsules-v11.py` (carried the v10 bytes) | `723f577d…` | `tools/w5_rank_entry_render.py`, `tools/w5_grade_entry_render.py` (rendered, not carried) |
| `prepare-rc010-w5-qualification-owner-publisher-capsules-v11.py` | `6832b361…` | `tools/w5_native_qualification_capsules.py` |
| its v9 helpers (`module_name`, `import_names`, `closure`, `with_pins`, `emit`) | `5c9e6cbe…` | `tools/w5_static_import_closure.py`, `tools/w5_native_qualification_capsules.py` |
| `prepare-w5-generated-publisher-capsule-v2.py` `stage_static_closure` | `0516fba7…` | the same closure walk (v11 required both walks to agree) |
| `project-w5-native-qualification-supervisor-inputs-v11.py` | `7242da06…` | `tools/w5_native_qualification_projection.py` |
| `context.py` `git`, `enc`, `put`, `sha` | `4130a5cd…` | `tools/w5_native_qualification_attempt.py` (already adopted) |

It builds, in order:

1. `guest/rank` and `guest/grade` with the two renderers.
2. The owner capsule (`tools/w5_native_qualification_capsules.py`). Its
   tracked members are the static import closure of the qualification startup
   and the guest ownership probe over `tools/` then `src/test/support/python/`,
   plus the generator pins JSON. That closure must equal the map's owner
   census exactly. Its `resources/rdbms` members come from their tracked
   origins, its `installed/` members come from the installed tree against
   their map pins, and every tracked member must equal its `HEAD` blob. It
   adds `verify-source.py`, the publisher bootstrap with `ENTRY` switched to
   the startup. The capsule's own verifier re-checks it.
3. The publisher capsule: the publisher entry's closure, the same
   `installed/` and `resources/` members as the owner census, and
   `bootstrap.py`.
4. The input projection (`tools/w5_native_qualification_projection.py`). It
   writes `bundle.json`, `grant-review-draft.json`, `startup.py`, an empty
   `approval/`, an empty 0700 `rank-evidence/` (W5REC-R3a; see "Rank-evidence
   persistence") and the projection evidence, never starting the supervisor or
   opening sealed inputs. It binds the predecessor result to its own
   projection (same bundle, grant, preparation identity and scope, zero
   residue, one consumed start), refuses a reused bundle, grant or
   preparation identity, and derives the preparation identity from the
   attempt number, the predecessor result digest and the candidate.

The candidate is this checkout's `HEAD`, which must be clean.
`--source-checkout` changes only the projected candidate. It exists so an
earlier projection can be reproduced. The cohort, scope, database plan and
archive identity code always runs from this checkout.

Provenance change from v11: v11 copied the owner and publisher `installed/`
and `resources/` members from the previous capsule, checked against that
capsule's manifest. They now come from the map's owner census: `installed/`
members from the installed tree against their map pins, and `resources/rdbms`
members from their tracked origins. The publisher carries the same 882
`installed/` and 19 `resources/` members as the owner.

v11 projection checks not carried, and why:

- The private protected-checkout checks: the runner's `protect` enforces them
  per attempt binding.
- The check that exactly `candidate_commit`, `candidate_tree`,
  `owner_source_sha256` and `preparation_identity_sha256` differ from the
  predecessor bundle: this held only for NATIVE6 to NATIVE7. The builder
  reports the changed set instead.
- The check against projections 6 to 9 is now `spent_projection_evidence`.

Byte identity: with the NATIVE7 inputs, the reviewed v11 runtime receipts, the
v11 owner `source/installed` tree and `--source-checkout` set to the NATIVE7
checkout, one `--preparation-draft` run reproduces every NATIVE7 artifact byte
for byte:

| Output | Files | Identity |
|---|---|---|
| guest rank | 1019 | manifest `6cbc2a43…`, entry `844a5184…` |
| guest grade | 1012 | manifest `35d3109e…`, entry `d0ee688c…` |
| owner projection | 1250 | manifest `731b22d8…`, verifier `9e51a987…` |
| publisher capsule | 1147 | manifest `98055692…`, bootstrap `b57e2e71…` |
| input projection | 3 files and an empty `approval/` | bundle `1f023381…`, grant `e808115e…` |
| projection evidence | 1 | `61905ac4…` |

The owner and publisher are built from this checkout's `HEAD`. Since
`CLOE-RC010-W5-HELDOUT-CALLER5` the map's owner census is the re-rendered
`410bcf75…` (see "Role-source map"), so the owner projection row above
reproduces only from the NATIVE7 checkout. FAILPOINT-TERMINAL1 re-rendered the owner census to
`10abd663…`, and FAILPOINT-DIAG1 re-rendered it to `8dc6744a…`. A draft without
`qualification_failure_point` projects a bundle without that key, so the
NATIVE7 input projection is unchanged.

Only run inputs remain out of tree: the prior worker, artifacts, `sdk.tar`,
`postgres.tar`, release wheel and its installed tree, the grant, the prior
bundle, the role runtime receipts, the predecessor records, the
protected-checkout baselines and the two drafts.

## Invocation

Run from the candidate checkout, with `PYTHONOPTIMIZE` unset, bytecode writes
disabled and an empty bytecode cache prefix:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPYCACHEPREFIX="$EMPTY_PRIVATE_DIR" \
PYTHONPATH="$REPO/src/main/python:$REPO/src/test/support/python" \
python "$REPO/tools/run_w5_generated_qualification.py" \
  --binding "$RUN/private/attempt-binding.json" --binding-sha256 "$BINDING_SHA" \
  --review "$RUN/private/exact-review.json" --review-sha256 "$REVIEW_SHA" \
  --mailbox "$RUN/private/<mailbox>"
```

The mailbox helper `tools/w5_native_qualification_mailbox.py` takes the same
`--binding` and `--binding-sha256` plus `--mailbox`, `--stage`,
`--expected-observation` and, for publication, `--review-result` and
`--review-result-sha256`. Without the `-I` flag, the script's own directory
(`tools/`) is `sys.path[0]`. Do not add the scratch tools directory or a draft
directory to `PYTHONPATH`: the loaded-source check refuses any module outside
the repository roots and the interpreter prefixes.

The interpreter must also import `psycopg`, because the mailbox helper imports
it, and must pass `verify_host_sources`. NATIVE8 attempt 4 passed with the
CLOE development virtual environment (nix Python 3.13.12 with `psycopg`),
launched as `env -u PYTHONOPTIMIZE <venv>/bin/python3 -B`. NATIVE9 attempt 1
was refused because its helper ran under an interpreter without `psycopg`.

## Role-source map

`tools/w5_role_sources/source-map-v1.json` describes the candidate capsules.
Since `CLOE-RC010-UNIT-REGRESSIONS1` it no longer equals the manifests NATIVE8
executed: three installed release-wheel rows differ (see "Unit-regression
re-pin" and "Retention re-pin" below), since `CLOE-RC010-CI175-FIXES3` the
owner's tracked closure differs too (see "Layering re-pin" below), and since
`CLOE-RC010-W5-PRIOR-REFRESH1` the rank and grade entries are the CI176 renders
(see "CI176 re-pin" below), and since `CLOE-RC010-W5REC-R1B` the rank, grade
and owner tracked closures carry the W5 floor classifier (see "W5 recovery R1
re-pin" below), re-hashed for the launch gate and terminal v2 by
`CLOE-RC010-W5REC-R2` (see "W5 recovery R2 re-pin" below), and since
`CLOE-RC010-W5REC-R3a` the owner tracked closure carries the rank-evidence
custody (see "W5 recovery R3a re-pin" below), re-hashed for the rank-terminal
witness by `CLOE-RC010-W5REC-R3b` (see "W5 recovery R3b re-pin" below), for
the copied terminal and the expected measurement digest by
`CLOE-RC010-W5REC-R6b` (see "W5 recovery R6b re-pin" below), for generated
qualification support by `CLOE-RC010-W5REC-R7` (see "W5 recovery R7 re-pin"
below), and for the merge of those two sibling phases and the floor-cohort
refusal by `CLOE-RC010-W5REC-R6m` (see "W5 recovery R6m re-pin" below), and
for the O2 fixes by `CLOE-RC010-W5REC-R9` (see "W5 recovery R9 re-pin" below), and
for the NATIVE10-A fixes by `CLOE-RC010-W5REC-R10` (see "W5 recovery R10 re-pin"
below). The
in-tree `project_role_source` reader accepts all four
roles with no exception specific to the generated run.

| Role | Manifest |
|---|---|
| grade | `7e939051…` (W5REC-R2; W5REC-R1B `76abf6dd…`; PRIOR-REFRESH1 `d30123c1…`; CI175-FIXES1 `c35af327…`; UNIT-REGRESSIONS1 `14da5f85…`; NATIVE7 and NATIVE8 executed `35d3109e…`) |
| model | `98c44973…` (unchanged) |
| owner | `6a1f71fc…` (W5REC-R10; W5REC-R9 `28082ec4…`; W5REC-R6m `71fc542d…`; branch values W5REC-R7 `65a09ef5…` and W5REC-R6b `fbd8838c…`; W5REC-R3b `f8d39a5f…`; W5REC-R3a `02baf469…`; W5REC-R2 `316fe6f6…`; W5REC-R1B `589a268c…`; CI175-FIXES3 `905af806…`; CI175-FIXES1 `28b6009f…`; UNIT-REGRESSIONS1 `e776cd39…`; NATIVE8 executed `8dc6744a…` from FAILPOINT-DIAG1; FAILPOINT-TERMINAL1 was `10abd663…`, CALLER5 `410bcf75…`, CALLER4 `87b91d99…`, CALLER3 `a54995cd…`, CALLER2 `a9492e19…`; NATIVE7 executed `731b22d8…`) |
| rank | `66461233…` (W5REC-R2; W5REC-R1B `20f387f4…`; PRIOR-REFRESH1 `c3bd3bb0…`; CI175-FIXES1 `791c2112…`; UNIT-REGRESSIONS1 `c1796571…`; NATIVE7 and NATIVE8 executed `6cbc2a43…`) |

- **Owner resources.** An owner `resources/rdbms/<path>` member (`.sql` or
  `.yaml`) has tracked origin `src/main/resources/rdbms/<path>`. All 19 members
  are byte-equal to those tracked files and to their release-wheel twins under
  `installed/share/common-lore-index/rdbms/`. The unit test requires the 19
  members to be a subset of the tracked changelog. A later changelog addition
  therefore doesn't invalidate the pinned executed capsule.
- **Rehearsal grant.** `tools/w5_generated_rehearsal_grant.py` was dropped from
  the owner census. The executed owner capsule doesn't contain it. No owner
  member imports it or names it in its bytes, so it is outside the owner import
  closure.
- **Rank entry.** The rank `entry/rank.py` pin became the held_out-capable
  qualification render `844a5184…`, with auxiliary `e880c6af…`. It replaced the
  synthetic-only `72ed43af…`. The in-tree renderer reproduces it (see "Rank
  entry renderer"). PRIOR-REFRESH1 re-rendered it with the CI176 receipt (see
  "CI176 re-pin").
- **Owner re-render (CALLER2).** The qualification startup now enters
  `run_heldout_qualification`, so the owner import closure grows from 347 to
  353 tracked members. It adds `w5_heldout_qualification_owner.py`,
  `w5_heldout_operational_caller.py` (for its home marker) and the
  cohort-neutral `w5_heldout_role_staging.py`, `w5_heldout_role_provision.py`,
  `w5_heldout_model_admission.py` and `w5_heldout_study_scope.py`. Ten
  existing owner members changed bytes. The 901 `installed/` and `resources/`
  rows are unchanged. The rank, grade and model sections and manifests are
  unchanged: no changed module is in a guest census. The operational
  entrypoint and `w5_heldout_operational_provisioner.py` are outside the
  owner census.
- **Owner re-render (CALLER3).** The study publication producer moved out of
  test support into `tools/w5_study_publication_producer.py`,
  `tools/w5_study_publication_readers.py` and
  `tools/w5_study_catalog_producer.py` (see "Publication producer"). The owner
  import closure therefore shrinks from 353 to 342 tracked members. It adds
  the three producer modules. It drops the test-support
  `retrieval_body_publication_fixture.py`, `w5_experiment_ann.py`,
  `w5_experiment_postgres.py`, `w5_public_text_postgres.py` and
  `w5_public_text_readback.py`, and the tools `retrieval_body_capabilities.py`,
  `retrieval_body_catalog.py`, `retrieval_body_corpus.py`,
  `retrieval_body_tasks.py`, `retrieval_body_witness_records.py`,
  `retrieval_public_text_study_entries.py`, `retrieval_semantic_ann.py`,
  `retrieval_semantic_ann_lifecycle.py` and `retrieval_semantic_ann_plan.py`,
  which only the moved test-support modules reached. Nine existing owner
  members changed bytes. The `installed/` and `resources/` rows and the rank,
  grade and model sections are unchanged.
- **Owner re-render (CALLER4).** The caller now publishes the v3 rank
  observation, so the owner import closure grows from 342 to 343 tracked
  members by adding `tools/w5_heldout_rank_disclosure.py`. Four existing owner
  members changed bytes: `w5_heldout_operational_caller.py`,
  `w5_heldout_reviewed_runtime.py`, `w5_heldout_qualification_owner.py` and
  `w5_generated_postgres_publication.py`. The catalog publisher, its child, the
  study-input staging and the rank-plan CLI are outside the owner census. The
  `installed/` and `resources/` rows and the rank, grade and model sections
  are unchanged.
- **Owner re-render (CALLER5).** The cohort markers the qualification owner
  and the generated PostgreSQL publication read (`QUALIFICATION_HOME_MARKER`,
  `NATIVE_QUALIFICATION_COHORT`) moved from the operational caller into the
  import-free `tools/w5_heldout_cohort_markers.py`. The owner import closure
  therefore shrinks from 343 to 342 tracked members. It adds the markers
  module and drops `w5_heldout_operational_caller.py` and
  `w5_heldout_rank_disclosure.py`, which only the caller reached. Six existing
  owner members changed bytes: `w5_docker_native_study.py`,
  `w5_generated_postgres_publication.py`, `w5_heldout_qualification_owner.py`,
  `w5_heldout_reviewed_runtime.py`, `w5_heldout_role_staging.py` and
  `w5_native_qualification_owner.py`. The `installed/` and `resources/` rows
  and the rank, grade and model sections are unchanged.
- **CALLER6: no map change.** The operational rank render is derived from
  the unchanged map (see "Operational render"). Every module CALLER6 edits or
  adds is outside both the owner census and the host import census, so the
  map, its owner rows and `w5_native_qualification_host_closure.json` are
  byte-identical.
- **Owner re-render (FAILPOINT-TERMINAL1).** The startup prints the failure
  terminal, so four owner members changed bytes:
  `w5_native_qualification_startup.py`, `w5_native_qualification_live_stages.py`,
  `w5_native_qualification_stage_frames.py` and
  `w5_native_qualification_inner.py` (a comment). The member set stays at 342;
  the `installed/` and `resources/` rows and the rank, grade and model sections
  are unchanged. The host import census keeps its 653 members; five changed
  bytes (the runner, attempt module, supervisor, live stages and stage frames).
- **Owner re-render (FAILPOINT-DIAG1).** The owner import closure grows from
  342 to 343 tracked members by adding the standard-library
  `tools/w5_heldout_qualification_diagnostic.py` (see "Attempt-1 refusal").
  Three existing owner members changed bytes: `w5_docker_role_engine.py`,
  `w5_generated_guest_ownership.py` and `w5_heldout_qualification_owner.py`.
  The `installed/` and `resources/` rows and the rank, grade and model sections
  are unchanged. No changed module is a host import census member, so
  `w5_native_qualification_host_closure.json` is unchanged (`--check` reports
  `7198dcb0…`).
- **Unit-regression re-pin (UNIT-REGRESSIONS1).** Breaking two production
  import cycles changed `common_lore_index/retrieval/context_contracts.py` and
  `common_lore_index/storage/staged_ingestion.py`. The rebuilt release wheel
  differs from the executed one only in those two installed files and its
  `RECORD`. Those three `installed/` rows changed in the grade, owner and rank
  roles. No tracked census member, entry or auxiliary changed, and the model
  role is unchanged. `w5_native_source_projection.unit.test.py` proves that
  swapping the three rows back reproduces each executed manifest. The rank
  operational golden render is now manifest `35b6c3d2…`, command shape
  `e41fccb1…` (was `49511f85…`/`f311b26d…`). The host import census drops
  `navigation_search`, `staged_prepared_refresh` and the three
  `rust_direct_authority` modules that only the removed imports reached
  (653 to 648 members); `--check` reports `11ddd3e2…`. The NATIVE8 manifests and the release-wheel
  digest in its runtime receipts are therefore not the candidate's. Whether
  NATIVE8 still qualifies the candidate is an operator decision.
- **Retention re-pin (CI175-FIXES1).** `staged_ingestion.py` was compacted to
  the 400-line retention limit (docstring and blank lines only; no semantic
  change and no new module), so its `installed/` row (`5ab84dba…` to
  `5ff03b9a…`) and the wheel `RECORD` row (`6e9af020…` to `940c00aa…`) changed
  in the grade, owner and rank roles. The drifted set against NATIVE8 is still
  the same three `installed/` rows; the model role is unchanged. The rank
  operational golden render is now manifest `65befaa6…`, command shape
  `3ade30df…`. The runner's successor-boundary checks moved to
  `tools/w5_native_qualification_successor_boundary.py`, and the attempt
  module's host custody and loaded-source helpers moved to
  `tools/w5_native_qualification_host_custody.py` (re-exported unchanged from
  the attempt module). Both are reviewed host sources: the runner's
  `HOST_SOURCES` grows from 12 to 14, and the host import census grows from
  648 to 650 members; `--check` reports `5c66c9d6…`.
- **Scanner exclusions (CI175-FIXES1).** The digest-verified `exec` in the
  guest bootstraps `tools/w5_role_source_bootstrap.py` and
  `tools/w5_model_worker_preimport.py` is excluded from the general
  `repomap-python-dynamic-exec` Semgrep rule at config level, because an
  inline directive would change bytes pinned by the executed capsules. The
  companion rule `repomap-python-dynamic-exec-verified-guest` still flags any
  other `exec` call in those two files. This exclusion is not visible to the
  `scanner_suppressions.py` directive inventory.
- **Layering re-pin (CI175-FIXES3).** Tools no longer import test support.
  The code tools needed moved to tools-owned modules, and the old test-support
  modules re-export it. The moved code includes:
  - `w5_synthetic_matched_archives.py` and `retrieval_body_unit_identity.py`
  - `w5_study_publication_reader_core.py`, which `w5_study_publication_readers.py`
    now re-exports
  - the mixed-v1 homes, canaries, metric and TOML helpers, and the installed
    runtime and MCP probe used by the W8 kit

  `w5_generated_rehearsal_fixture.py` now builds its own structural PostgreSQL
  route. The owner import closure therefore no longer reaches the
  `common_lore_index_test_support` package and its resource, sandbox, pgvector
  and body-study subtree: it shrinks from 343 to 236 tracked members.
  - **Added:** the three moved modules above, plus
    `retrieval_semantic_generator_kernel_runtime_factory.py`, which the model
    worker bootstrap now imports statically.
  - **Removed:** 111 members.
  - **Changed bytes:**
    - `w5_generated_postgres_child.py`
    - `w5_generated_rehearsal_fixture.py`
    - `w5_generated_study_inputs.py`
    - `w5_model_worker_preimport.py`
    - `w5_native_qualification_authority.py`
    - `w5_native_qualification_publisher_bootstrap.py`, which gained an `entry=`
      parameter so the host calls it directly instead of `run_path`; bootstrap
      `b57e2e71…` to `3eabebab…`, derived owner verifier `9e51a987…` to
      `84135a7c…`
    - `w5_study_publication_readers.py`

  The owner manifest is `28b6009f…` to `905af806…`. The `installed/` and
  `resources/` rows, and the grade, model and rank sections, are unchanged. So
  are the rank operational golden render (`65befaa6…`/`3ade30df…`), the host
  import census (`--check` reports `5c66c9d6…`), the d12 `source_sha256` and
  the betterleaks configuration.

  `src/test/fixtures/w5_role_sources/owner-ci175-fixes3-executed-rows.json`
  records the executed value of each of the 122 differing owner rows.
  `w5_native_source_projection.unit.test.py` still proves that the map, with
  those rows and the three wheel rows swapped back, is the NATIVE8-executed
  `8dc6744a…`. The publisher-capsule and owner-projection rows of the NATIVE7
  byte-identity table reproduce only from the NATIVE7 checkout. NATIVE9
  requalifies this owner capsule.
- **CI176 re-pin (PRIOR-REFRESH1).** The rank and grade role-runtime
  receipts now name the CI176 release wheel `f378e4ce…` (rank `8bf1c6b0…` to
  `466dcca4…`, grade `97283454…` to `de9069f1…`; see "Prior successor"). The
  entries embed those digests, so the rank entry moved from `844a5184…` to
  `0585d9c6…` and the grade entry from `d0ee688c…` to `b9cba1fa…`. Only those
  two rows changed: the rank manifest is `791c2112…` to `c3bd3bb0…` and the grade
  manifest `c35af327…` to `d30123c1…`. The bootstrap (`83e5bb56…`), the rank
  auxiliary (`e880c6af…`), every tracked and `installed/` row, and the owner
  and model sections are unchanged. The `installed/` rows were already the
  CI176 wheel's payload, RECORD `940c00aa…` included; the producer re-checks
  that. The rank operational golden render (`65befaa6…`/`3ade30df…`) is
  unchanged, because it replaces the entry row. The host import census is
  unchanged: no touched module is a census member.
  `w5_native_source_projection.unit.test.py` swaps the two entry rows back with
  the three wheel rows and the owner rows, and still reproduces every executed
  manifest.
- **W5 recovery R1 re-pin (W5REC-R1B).** ADR 0244 phase R1 added
  `tools/retrieval_w5_matched_floor.py` (`a309300a…`), changed
  `tools/retrieval_w5_matched_attempt.py` (`df253677…` to `0a872e3f…`) and
  changed one comparison in `tools/w5_native_rank_worker.py` (`792d2cfc…` to
  `279ace13…`). The rank section re-hashes both changed rows and gains the floor
  row (1016 to 1017 rows; manifest `c3bd3bb0…` to `20f387f4…`). The grade
  section re-hashes the attempt row and gains the floor row (1010 to 1011;
  `d30123c1…` to `76abf6dd…`). The owner tracked closure gains the floor
  module (236 to 237 tracked members) and re-hashes the attempt row (manifest
  `905af806…` to `589a268c…`). The entries, the rank auxiliary, the bootstrap,
  every `installed/` and `resources/` row and the model section are unchanged.
  The rank operational golden render is now manifest `81478106…`, command shape
  `8e43f126…` (`65befaa6…`/`3ade30df…` before). The host import census
  re-hashes the attempt row and gains the floor row (650 to 651 members);
  `--check` reports `21b29198…` (`5c66c9d6…` before). The rank and grade rows
  were derived from the static closure of the rendered entry imports, and the
  owner rows from `closure_members(repo, OWNER_ENTRIES)`; `project_role_source`
  accepts all four roles. `w5_native_source_projection.unit.test.py` swaps the
  R1 rows back to their pre-R1 values (the floor row removed), checks the
  PRIOR-REFRESH1 manifests, and then still reproduces every executed manifest.
- **W5 recovery R2 re-pin (W5REC-R2).** ADR 0244 phase R2 added the launch
  gate, status mapping and terminal v2. It changed four tracked rows, and no
  membership:
  - `tools/retrieval_w5_matched_launch.py`: `715196fe…` to `fe911365…`;
  - `tools/retrieval_w5_matched_floor.py` (`launch_preflight` and `T10`):
    `a309300a…` to `cbcc1eac…`;
  - the owner-only `tools/w5_generated_rank_interrupt_probe.py`:
    `c64cb4ed…` to `7346e5c1…`;
  - the owner-only `tools/w5_heldout_qualification_owner.py`: `1d623fa8…`
    to `95cfe3b9…`.

  The rank section re-hashes the launch and floor rows (1017 rows; manifest
  `20f387f4…` to `66461233…`). So does the grade section (1011 rows;
  `76abf6dd…` to `7e939051…`). The owner section re-hashes all four rows
  (237 tracked members; `589a268c…` to `316fe6f6…`). The entries, the rank
  auxiliary, the bootstrap, every `installed/` and `resources/` row and the
  model section are unchanged. The rank operational golden render is now
  manifest `4a63e2f9…`, command shape `0029cd39…` (`81478106…`/`8e43f126…`
  before).

  The host import census re-hashes the launch and floor rows and keeps 651
  members. `--check` reports `7310fc64…` (`21b29198…` before).
  `w5_native_source_projection.unit.test.py` first swaps the R2 rows back
  and checks the R1 manifests, then reverts the R1 rows as before.
- **W5 recovery R3a re-pin (W5REC-R3a).** ADR 0244 phase R3a (spec section
  3.3) persists the rank journal before teardown. It touches only owner rows,
  so the rank, grade and model sections and pins are unchanged:
  - added `tools/w5_rank_evidence_custody.py` (`e4fcfb6e…`);
  - `tools/w5_native_sequential_supervisor.py`: `a15e5eda…` to `7c3284f1…`;
  - `tools/w5_docker_native_study.py`: `ff4eb03f…` to `dcbc1225…`;
  - `tools/w5_heldout_native_owner.py`: `82bd0669…` to `f4083460…`;
  - `tools/w5_native_qualification_owner.py`: `c8e1fe90…` to `233abbae…`;
  - `tools/w5_native_qualification_inner.py`: `c5368699…` to `838fd770…`.

  The owner section gains the custody row (237 to 238 tracked members;
  manifest `316fe6f6…` to `02baf469…`). The entries, the rank auxiliary, the
  bootstrap and every `installed/` and `resources/` row are unchanged, and so
  is the rank operational golden render. The host import census re-hashes
  `run_w5_generated_qualification.py` (`011f8d2b…` to `52cfed59…`) and
  `w5_generated_supervisor_envelope.py` (`353d32f6…` to `769e7300…`) and gains
  the custody row (651 to 652 members); `--check` reports `9bc4a2d4…`
  (`7310fc64…` before). `w5_native_source_projection.unit.test.py` first swaps
  the R3a owner rows back (the custody row removed) and checks the R2
  manifests, then reverts the R2 and R1 rows as before.
- **W5 recovery R3b re-pin (W5REC-R3b).** ADR 0244 phase R3b (spec section
  3.3 and Appendix F) adds the host rank-terminal witness and copies a
  journal-less event chain. It touches only owner rows, so the rank, grade
  and model sections and pins are unchanged:
  - `tools/w5_rank_evidence_custody.py`: `e4fcfb6e…` to `f6b2e3ea…`;
  - `tools/w5_native_rank_exit_witness.py`: `a7336371…` to `1a14ecff…`;
  - `tools/w5_native_sequential_supervisor.py`: `7c3284f1…` to `68a4e7bd…`;
  - `tools/w5_separated_owner_handoff.py`: `b5513c95…` to `b78f38fb…`;
  - `tools/w5_docker_native_study.py`: `dcbc1225…` to `d6c0f36f…`.

  The owner section keeps 238 tracked members (manifest `02baf469…` to
  `f8d39a5f…`). The new `tools/w5_rank_floor_journal.py` is not an owner
  member, because only the operational caller imports it. The entries, the
  rank auxiliary, the bootstrap and every `installed/` and `resources/` row
  are unchanged, and so is the rank operational golden render. The host
  import census re-hashes only the custody row and keeps 652 members;
  `--check` reports `b35f626a…` (`9bc4a2d4…` before).
  `w5_native_source_projection.unit.test.py` first swaps the R3b owner rows
  back and checks the R3a manifests, then reverts the R3a, R2 and R1 rows as
  before.
- **W5 recovery R6b re-pin (W5REC-R6b).** ADR 0244 phase R6 (spec sections
  3.3, 7.6 and Appendix H) copies the terminal as `terminal.json` and takes
  the successor decision's expected measurement digest as one optional
  keyword argument. It touches only owner rows, so the rank, grade and model
  sections and pins are unchanged:
  - `tools/w5_rank_evidence_custody.py`: `f6b2e3ea…` to `26d15bd5…`;
  - `tools/w5_native_control_issuer.py`: `1cd45ca8…` to `0b61d279…`;
  - `tools/w5_heldout_role_staging.py`: `a23b56d8…` to `9c7eefe7…`.

  The owner section keeps 238 tracked members (manifest `f8d39a5f…` to
  `fbd8838c…`). The new R6b modules are not owner members. The host import
  census re-hashes only the custody row and keeps 652 members; `--check`
  reports `a6cd9995…` (`b35f626a…` before).
  `w5_native_source_projection.unit.test.py` first swaps the R6b owner rows
  back and checks the R3b manifests, then reverts the R3b, R3a, R2 and R1
  rows as before. When R6b and R7 (a sibling branch) are combined, the map,
  the census and the retention inventory are regenerated, not text-merged.
- **W5 recovery R7 re-pin (W5REC-R7).** ADR 0244 phase R7 (spec section 9
  item 11) adds generated qualification support (see "Generated qualification
  support (W5REC-R7)" below). It touches only owner rows, so the rank, grade
  and model sections and pins are unchanged:
  - `tools/w5_generated_rehearsal_fixture.py`: `8f4c6264…` to `fe13f698…`;
  - `tools/w5_generated_role_staging.py`: `8a27fef1…` to `93044260…`;
  - `tools/w5_generated_study_inputs.py`: `d52c5858…` to `0aef30a1…`;
  - `tools/w5_heldout_role_staging.py`: `a23b56d8…` to `8ab5225a…`;
  - `tools/w5_native_control_issuer.py`: `1cd45ca8…` to `f3e1b124…`;
  - `tools/w5_native_qualification_authority.py`: `daac51a3…` to `c5b04d6c…`;
  - `tools/w5_native_qualification_inner.py`: `838fd770…` to `a59de185…`;
  - `tools/w5_native_qualification_live_stages.py`: `153cae0b…` to `31c972c7…`;
  - `tools/w5_native_qualification_owner.py`: `233abbae…` to `8cd693d9…`;
  - `tools/w5_native_qualification_provision.py`: `75287f8c…` to `dbaba1ab…`;
  - `tools/w5_native_qualification_stage_frames.py`: `9f697194…` to `b0cfc9c3…`.

  The owner section gains `tools/w5_generated_floor_cohort.py` (`6f2a0660…`;
  238 to 239 tracked members; manifest `f8d39a5f…` to `65a09ef5…`). All
  eleven re-hashed rows and the new row are owner-only keys; none is a rank,
  grade or model key. Spec section 8.1 item 6 names the owner keys R2 to R4a
  touch, and R7's are listed here, as R3a's were (the spec is not edited in
  R7). `tools/w5_native_qualification_startup.py` is unchanged: it is a
  declared dynamic-boundary owner in the retention inventory, whose
  `dynamic_boundaries` records stay byte-identical, so the rank-terminal frame
  is written by the inner module instead. The entries, the rank auxiliary,
  the bootstrap and every `installed/` and `resources/` row are unchanged, and
  so is the rank operational golden render. The host import census re-hashes
  `run_w5_generated_qualification.py`, `w5_native_qualification_attempt.py`,
  `_live_stages.py`, `_stage_frames.py`, `_successor_boundary.py` and
  `_supervisor.py`, and gains four members (652 to 656):
  `w5_native_qualification_floor.py`, and, through the runner's import of
  `accept_rank_terminal`, `w5_rank_floor_journal.py`,
  `w5_native_rank_exit_witness.py` and `w5_host_evidence_backing.py`.
  `--check` reports `0d6c4746…` (`b35f626a…` before; `84b0d09a…` before the
  R7 closeout bound the record's evidence members to its manifest digest).
  `w5_native_source_projection.unit.test.py` first swaps the R7 owner rows
  back (the floor-cohort row removed) and checks the R3b manifests, then
  reverts the R3b, R3a, R2 and R1 rows as before.
- **W5 recovery R6m re-pin (W5REC-R6m).** R6m merges R6b (a sibling branch
  from `d87b6e9a`) onto the recovery line, which already holds R7, and lands
  R7 ruling F5 (spec Appendix H.6). The R6b and R7 values above are branch
  values. Every pin below was regenerated from the merged bytes, not taken
  from either branch. Only owner rows change, so the rank, grade and model
  sections and pins are unchanged. Against R7:
  - `tools/w5_heldout_role_staging.py`: `8ab5225a…` to `0bb6b07f…`;
  - `tools/w5_native_control_issuer.py`: `f3e1b124…` to `d8d090bd…`;
  - `tools/w5_rank_evidence_custody.py`: `f6b2e3ea…` to `26d15bd5…` (R6b's
    value; R7 did not touch it).

  The owner section keeps 239 tracked members (manifest `65a09ef5…` to
  `71fc542d…`). The F5 pin lives in the operational caller, which is not an
  owner member, so `w5_heldout_cohort_markers.py` is unchanged. The host
  import census re-hashes the custody and `w5_rank_floor_journal.py` rows and
  gains `w5_rank_terminal_observation.py`, which the floor journal re-exports
  from since R6b (656 to 657 members). `--check` reports `08ef1e33…`
  (`0d6c4746…` on R7, `a6cd9995…` on R6b). The W5 recovery phase layers of
  `w5_native_source_projection.unit.test.py` moved to
  `w5_native_source_projection_phases.py` (a test-owner module recorded in
  the inventory), which adds the R6m layer first. The test swaps the R6m
  rows back to R7's manifests, then reverts R7, R3b, R3a, R2 and R1 as
  before. R6b's own branch layer (`f8d39a5f…` to `fbd8838c…`) is subsumed by
  the R6m layer.
- **W5 recovery R9 re-pin (W5REC-R9).** R9 fixes the O2 review findings
  (spec Appendix J). Two owner rows change; the rank, grade and model
  sections and pins are unchanged:
  - `tools/w5_heldout_qualification_owner.py`: `95cfe3b9…` to `ff0a0df2…`
    (the 16 KiB terminal read, O2 finding m6);
  - `tools/w5_native_rank_exit_witness.py`: `1a14ecff…` to `dadfbb62…`
    (an unknown cleanup result, O2 finding m7).

  The owner section keeps 239 tracked members (manifest `71fc542d…` to
  `28082ec4…`). The host import census re-hashes only the exit-witness row
  and keeps 657 members; `--check` reports `8f366a6e…` (`08ef1e33…` on R6m).
  `w5_native_source_projection_phases.py` adds the R9 layer first, which
  swaps those two rows back to the R6m manifests.
- **W5 recovery R10 re-pin (W5REC-R10).** R10 fixes the NATIVE10-A refusal
  (spec Appendix J.7, rulings N10-1 and N10-2). Two owner rows change; the
  rank, grade and model sections and pins are unchanged:
  - `tools/w5_generated_floor_cohort.py`: `6f2a0660…` to `5bc6fda0…` (the
    81-line floor file, N10-2);
  - `tools/w5_native_rank_exit_witness.py`: `dadfbb62…` to `886e21c8…`
    (the three-member rank-authority census, N10-1).

  The owner section keeps 239 tracked members (manifest `28082ec4…` to
  `6a1f71fc…`). The floor cohort is not a host import census member, so the
  census re-hashes only the exit-witness row and keeps 657 members;
  `--check` reports `5c0e57b3…` (`8f366a6e…` on R9). The operational
  caller's `FLOOR_QUALIFICATION_COHORT_SHA256` moves from `d870b4b2…` to
  `b61c5f59…`; the caller is in neither the map nor the census.
  `w5_native_source_projection_phases.py` adds the R10 layer first, which
  swaps those two rows back to the R9 manifests.
- **Retention re-pin (RELEASE-HYGIENE1).** `CLOE-RC010-RELEASE-HYGIENE1`
  removes one unused import (`RankTerminalEvidence`, a retention `F401`
  finding) from `tools/w5_rank_floor_journal.py`: `360027e0…` to
  `28bdcb44…`. The module's runtime behaviour is unchanged; it still imports
  `w5_native_rank_exit_witness` for its other names. The journal is in neither
  the map nor its manifests, so the map, its digest and every role section
  are unchanged. The host import census re-hashes only that row and keeps 657
  members; `--check` reports `6b5be906…` (`5c0e57b3…` on R10). ADR 0245
  decision 10 admits the census to the post-H5 allow-list for this reason.
- **Map digest and `base_head`.** The map's own digest is now `5cfa2d49…`
  (W5REC-R10; W5REC-R9 `f43bf9f2…`; W5REC-R6m `46e7b755…`; branch values W5REC-R7 `3ac1c58e…` and W5REC-R6b `ddd3cebd…`; W5REC-R3b `4cf95c64…`; W5REC-R3a `12294cc5…`; W5REC-R2 `9d7f1a47…`; W5REC-R1B `268d3d10…`; PRIOR-REFRESH1 `a2fbb026…`; before that `37210421…` from CI175-FIXES3, CI175-FIXES1 `b20658e1…`, UNIT-REGRESSIONS1 `502e2f2c…`, FAILPOINT-DIAG1 `05b52f0a…`, FAILPOINT-TERMINAL1 `df9f997e…`, CALLER5 `45aed082…`, CALLER4 `7da1c169…`,
  CALLER3 `48ebb67c…`, CALLER2 `df454f59…`, before that `fa5f4fce…`).
  `base_head` is unchanged and isn't read by the reader.
- **Re-rendering.** Recompute the owner rows from
  `closure_members(repo, OWNER_ENTRIES)`: each `tools/` or `support/` member
  gets its sha256 and `tracked_origin`, and the `installed/` and `resources/`
  rows stay. Then set `manifest_sha256.owner` to the sha256 of the canonical
  member-to-digest manifest, and write the map as two-space indented,
  key-sorted JSON. `w5_native_qualification_capsules.unit.test.py` and
  `w5_native_source_projection.unit.test.py` pin the result. A capsule build
  also requires every census member to equal its `HEAD` blob, so building the
  owner capsule byte for byte is possible only after the change is committed.

## Prior successor (PRIOR-REFRESH1)

The projection copies the release wheel and three carried guest bootstraps
from the prior bundle, and the guests check their `role-runtime.json` receipt
against that wheel at run time. A NATIVE run on a candidate whose release wheel
differs from the prior bundle's therefore needs a reviewed successor of the
prior inputs. `tools/w5_native_qualification_prior_successor.py` produces one,
and the projection reads it. Neither needs Docker, a network or a NATIVE run.

### Trust chain before PRIOR-REFRESH1

| Pin | What bound it |
|---|---|
| Prior bundle `c8aae48c…` (`rc010-w5-generated-execution1`, NATIVE7 era, `release_head` `3f2761c6…`) | Reviewed in the NATIVE7 phase. Every preparation draft names it by digest (`prior_bundle_sha256`). It supplies the reused SDK, PostgreSQL, model, platform, slot and supervisor pins, the wheel, the three carried bootstraps and the receipt pins `roles.{rank,grade}.host_runtime_receipt_sha256`. |
| Release wheel `79ba7f7f…` | Only `bundle.release_wheel_sha256`, plus the projection rule that `src/main` and `pyproject.toml` haven't changed since `wheel_source_commit` (`9464621d…`). UNIT-REGRESSIONS1 and CI175-FIXES1 broke that rule by changing `context_contracts.py` and `staged_ingestion.py`. |
| Receipts rank `8bf1c6b0…`, grade `97283454…` | Produced by v11 scratch tooling; no in-tree producer existed. Bound by the prior bundle digest, by the map's entry pins (the entry embeds the receipt digest) and, at run time, by `bundle.roles.*.runtime_receipt_sha256` and the guests' wheel check (`w5_rank_command_adapter.py`, `w5_grade_command_adapter.py`). |
| Carried bootstraps (model `390192f2…`, ownership probe `984523d9…`, role `83e5bb56…`) | The projection's equality rule: the owner capsule's bytes must equal the prior bundle's, so the guests run the bootstraps NATIVE7 reviewed. |

**Discrepancy found and fixed.** From UNIT-REGRESSIONS1 to this phase, the
map's `installed/` rows were the rebuilt wheel's, but its entries still
embedded the receipts naming `79ba7f7f…`. No single release satisfied both.
The operational stager would have refused that map
(`w5_heldout_role_programs.py`: the receipt must name the envelope wheel, and
`require_installed_members` must match the `installed/` rows to that wheel).
The "Release identity" text said the rows required the NATIVE7 wheel. Both
are corrected here.

### Mechanism

The producer takes a draft with schema
`cloe-w5-native-qualification-prior-successor-draft-v1` and exactly these
keys: `schema`, `predecessor_prior`, `predecessor_bundle_sha256`,
`release_wheel`, `release_wheel_sha256`, `wheel_source_commit`,
`carried_member_changes` (`{name: {sha256, reason}}`), `map_sha256` and
`output`. Paths are absolute and canonical, and `output` must not exist. Before
writing anything, it refuses with `w5_prior_successor_<code>`:

| Code | Refuses |
|---|---|
| `draft`, `draft_prior`, `draft_wheel`, `output` | wrong keys or schema, non-canonical paths, an existing output |
| `source_dirty` | any dirty or untracked path under `src/main` or `pyproject.toml` |
| `wheel_commit` | a `wheel_source_commit` that isn't the last commit touching those paths at `HEAD` |
| `bundle` | a prior bundle that doesn't hash to its reviewed digest |
| `wheel`, `w5_heldout_release_wheel_*` | the old wheel, or a wheel failing `read_release_wheel` (digest, RECORD binding) |
| `wheel_source_member` | any package, data or license member that isn't the source commit's tracked blob under `src/main/python/common_lore_index`, `src/main/resources`, `LICENSE` or `NOTICE`, or a tracked file missing from the wheel. Only `METADATA`, `WHEEL`, `entry_points.txt`, `top_level.txt` and `RECORD` are exempt. |
| `map`, `installed` | a map not at its reviewed digest, or any role's `installed/` row (RECORD included) that isn't exactly the wheel payload's |
| `carried_source` | a carried bootstrap whose working bytes aren't its `HEAD` blob |
| `carried_member` | an unlisted changed bootstrap, a listed one with another digest, an unchanged or unknown listed one, or an empty reason |
| `receipt` | predecessor receipts (`guest/<role>/controls/role-runtime.json`) not at the bundle pins, or not reproduced byte for byte by the in-tree derivation |
| `entry_pin` | map rank or grade entry rows or manifests that aren't the renders of the successor receipts |
| `profile` | artifacts whose verified profile or derived offline requirements differ from the bundle's |

**Receipts by derivation.** No in-tree receipt producer existed, and this
phase doesn't invent one from host state. Instead, `prior_receipts` in the
projection derives each receipt from public pins only: the wheel, the bundle's
PostgreSQL archive and model profile, and `derive_offline_requirements()`;
grade carries a null profile and null requirements. The producer requires
this derivation to reproduce both v11 receipts byte for byte from the old
wheel. Only then does it emit the successor receipts: the same derivation,
with only the wheel replaced.

It then writes `<output>/prior/` with `bundle.json`, `grant.json`, `sdk.tar`
and `postgres.tar`, each copied and checked against its bundle pin (the grant
has no pin and is audit only). It also writes the new wheel, which takes the
predecessor wheel's mode; `worker/`, whose manifest must equal
`model_manifest_sha256`; and `artifacts/`, re-verified after copying. Copies
keep the source modes, and group- or world-writable sources are refused. It
also writes `<output>/receipts/{rank,grade}-role-runtime.json` and
`<output>/installed/`, which must be exactly the wheel payload map. Last, it
writes `prior/prior-successor.json`, after reading the record back through
the projection's parser. A failure after `output` exists leaves it without a
record, and a rerun refuses the occupied output (`copy` code for a copy that
misses its pin). A missing or unreadable input file, such as an absent
`guest/<role>/controls/role-runtime.json`, raises `OSError` rather than a
named refusal; it still writes nothing.

**Single hop.** A successor output keeps the predecessor bundle and has no
`guest/` directory, so it can't be the `predecessor_prior` of a later refresh
(that attempt fails with `OSError` before writing). A later wheel refresh
starts again from the original prior inputs (bundle `c8aae48c…` with its
guest receipts): the record always relates that bundle to the new wheel, and
the projection reads that bundle unchanged. Chaining successors would need a
new, reviewed record shape.

The record has schema `cloe-w5-native-qualification-prior-successor-v1` and
exactly these keys:

- `predecessor_bundle_sha256`;
- `release_wheel` `{predecessor_sha256, sha256, source_commit}`;
- `role_runtime_receipts` `{rank, grade}`, each
  `{predecessor_sha256, sha256}`;
- `carried_members` `{name: {predecessor_sha256, sha256, reason}}`, listing
  only moved members;
- `producer_attested_inputs`. This is audit data that the projection doesn't
  re-check: copied file digests, tree digests, `installed/` digest, map
  digest, entry and manifest pins.

**Projection.** With `ProjectionInputs.prior_successor_sha256` (from the
optional preparation-draft key), the projection reads the record. It refuses
with `w5_projection_prior_successor` if the digest is wrong, the bytes aren't
exact and canonical, or any of these doesn't hold:

- every predecessor equals the prior bundle's value;
- every new digest is bare hex and differs from its predecessor;
- `source_commit` equals `wheel_source_commit`;
- every carried name is known and every reason is non-empty.

It then expects the record's wheel, carried values and receipt digests,
keeping the existing codes: `w5_projection_wheel`,
`w5_projection_carried_member`, and the new `w5_projection_role_runtime`.

On every path, with or without a successor, each guest `role-runtime.json`
must be exactly the derived receipt for the expected wheel. A receipt the
guests would refuse at run time is therefore refused before the start is
spent. NATIVE7 reproduction is unaffected, because its receipts are exactly
that derivation. The successor digest goes into the projection evidence and
report only when it is set. It isn't added to the bundle, so
inner, supervisor and mailbox parsers see no new key. The bundle already
names the moved wheel, receipt digests and bootstrap.

### Procedure

1. Re-pin the map's rank and grade entries to the renders of the successor
   receipts (see "CI176 re-pin"), or the producer refuses `entry_pin`. The
   producer binds the map by digest, not by commit, and its tool sources need
   not be committed. The CI176 set below was produced from this phase's
   working tree on base `38e0620c…`, with the map at `a2fbb026…`.
2. From a checkout with clean `src/main` and `pyproject.toml`, with the
   "Invocation" environment, run
   `python -B tools/w5_native_qualification_prior_successor.py --draft <draft>`.
   Keep the draft outside the repository.
3. For a NATIVE run, copy `<output>/prior`, `<output>/receipts` and
   `<output>/installed` into the run root's `inputs/`. Name them in the
   preparation draft (`prior`, `rank_runtime_receipt`,
   `grade_runtime_receipt`, `installed`), keep `prior_bundle_sha256` as the
   predecessor bundle, set `wheel_source_commit` to the record's
   `source_commit`, and add `prior_successor_sha256`.

### Produced set for CI176

The set was produced into `$SCRATCH/w5-prior-ci176/` (operator scratch,
outside the repository) from the NATIVE8 attempt-4 prior inputs. The draft
`w5-prior-ci176.draft.json` sits beside it, sha256 `c5c5a5cc…`.

| Pin | Before | After |
|---|---|---|
| Release wheel | `79ba7f7f…` | `f378e4ce91fcf1d30af1b290036004a7c10ce6a8f2c395b762403548de8baf6a` (the CI176 release wheel) |
| Wheel source commit | `9464621d…` | `5d9379868ad7aeaa291687f98a82ad0e4e908f80` (the last `src/main`/`pyproject.toml` commit at `4b752d84…` and at this phase's base `38e0620c…`) |
| `model_bootstrap_sha256` | `390192f2…` | `126a9a8c4c36e7d1e54ac8587835f3d200beeff0bc1ccfddfb61d977fb3cfbd8` (see below) |
| Rank receipt | `8bf1c6b0…` | `466dcca411aad0ff6f9c0a747cce5625342130aefbca4ef4039bddf72eefe626` |
| Grade receipt | `97283454…` | `de9069f15b1a61e80d1269b6ecb0915871d2733956417fc10ce19f3068eee5d6` |
| Rank entry / manifest | `844a5184…` / `791c2112…` | `0585d9c6…` / `c3bd3bb0…` |
| Grade entry / manifest | `d0ee688c…` / `c35af327…` | `b9cba1fa…` / `d30123c1…` |
| Map | `37210421…` | `a2fbb026d8989fce04ebcf8b5060e70d6e190ad94afa9abfd475c182b545f79d` |

The record `prior/prior-successor.json` is
`7bb6da377da15ab9a3acef4ddf029bcf8915b4b303a64a1e0c024aa347310d63`. Its
predecessor bundle is `c8aae48c…`. At closeout, the phase's final producer
was rerun from the same draft into a fresh directory. It reproduced this
record byte for byte, and the output tree and file modes were identical. The copied files are byte-identical to the
predecessor's:

| File | sha256 |
|---|---|
| `bundle.json` | `c8aae48c…` |
| `grant.json` | `80b56efa…` |
| `sdk.tar` | `8c5f6122…` |
| `postgres.tar` | `efa131b8…` |
| `worker/` tree | `5221e271…` (manifest `98c44973…`) |
| `artifacts/` tree | `9a3780e1…` (profile `033cf41f…`, requirements `0adf1700…`) |

`installed/` has 882 files, tree digest `a140bc0f…`. The ownership probe
(`984523d9…`) and role bootstrap (`83e5bb56…`) are unchanged.

From the produced `installed/` tree and receipts, the rank and grade capsule
builders reproduce the new pins: rank has 1016 members and grade has 1010.

**Model bootstrap reason.** `1e3535e1` (CI175-FIXES3 layering) changed one
line in `run_verified_worker`:
`import_module("retrieval_semantic_generator_kernel_runtime_factory").make_native_runtime_factory`
became a static `from … import make_native_runtime_factory`. It names the same
top-level module and name. That module is in the unchanged model source
closure (`aea8490f…`), and it is now visible to the static owner closure (see
"Layering re-pin"). The only behavioural difference is the exception type if
the name were missing: `ImportError` instead of `AttributeError`. No other
byte changed between `f88b1a8c…` and this phase.

**What would make this wrong.**

- The CI176 wheel isn't byte-reproducible from `5d937986…`. The producer
  proves the payload equals that commit's tracked blobs, but not the
  generated `METADATA`, `WHEEL`, `entry_points.txt` or `top_level.txt`.
  Those depend on `pyproject.toml`, which is unchanged since that commit.
- A guest reads a receipt field other than the five public digests.
- The NATIVE7 receipts weren't the pure function of public pins that the
  derivation reproduces.

**Remaining live step.** The mechanism and the produced set need no Docker
build and no NATIVE run. Only the requalifying NATIVE9 itself remains, as an
operator-run step. Its candidate is the commit that carries this phase, not
`4b752d84…`. The phase touches only `tools/`, tests and docs, so the wheel and
the produced set stay valid for it. Whether the CI176 hosted binding must be
re-bound to that commit is an operator or prompter decision. The NATIVE9
attempt must record that decision explicitly; it must not inherit the
CI176 binding implicitly. Attempt binding schema v3 has no field for it, so
the decision is recorded in the attempt's operator decision
(`private/NATIVE9-OPERATOR-DECISION.json`, `campaign_c_decision`): the CI176
binding is not re-bound; the final candidate is hosted-qualified in a later
campaign.

**NATIVE9 attempt 1 (refused, 2026-12-13).** The bare `…NATIVE9` attempt on
`cf206b85` (predecessor NATIVE8 attempt 4, `passed`) passed preflight and
`reserve()` and emitted the publication observation. The delegate then
launched the mailbox helper under an interpreter without `psycopg`, so no
approval was written, and the supervisor refused
`w5_qualification_pin_timeout` at the 240-second publication wait. No stage was
approved and no `cloe-w5` container, network or volume remained. Its RESULT
binds as a `refused` predecessor for attempt 2. Attempt 2 must launch the
runner and the helper with the interpreter NATIVE8 attempt 4 used (see
"Invocation").

## Operational held-out caller

`CLOE-RC010-W5-HELDOUT-CALLER1` added a separate operational owner around the
existing owned Docker study. `CLOE-RC010-W5-HELDOUT-CALLER2` added its
provisioner and the direct study-scope closure. It moved the shared rank,
grade, model and provisioning bodies into cohort-neutral modules, which the
generated qualification reuses through cohort-gated wrappers.
`CLOE-RC010-W5-HELDOUT-CALLER3` added the launch-manifest provisioning record,
the operational owner measurement, the shared model identity check, the
product-side publication producer and the qualification-only failure-point
selection. `CLOE-RC010-W5-HELDOUT-CALLER4` added the operational catalog
publisher, the v3 rank observation and the maintainer's rank-plan computation,
and made the qualification failure points require their exact codes. Its only
host import census change is the member digest of
`w5_heldout_reviewed_runtime.py`, still 653 members.
`CLOE-RC010-W5-HELDOUT-CALLER5` added the operational role-program stager
(G3), the v2 reviewed envelope that pins publication inputs instead of the
per-run recipe (D1), the v2 grade observation and the maintainer's grade-plan
computation (G4), and moved the shared cohort markers to a neutral module. Its
host import census change is the member digests of
`w5_heldout_reviewed_runtime.py` and `w5_native_qualification_host_replies.py`,
still 653 members. The owner census changed again (see "Role-source map").
`CLOE-RC010-W5-HELDOUT-CALLER6` added the operational rank render and its
stager check, direct archive and wheel identity (provisioning record v4),
grade-staging cleanup, the v3 grade observation's retirement witness, the
full program closure (publication inputs v2), and checkout identity for both
maintainer CLIs. It changes neither census.
`CLOE-RC010-W5-REWRITE-PREDECESSOR1` changes only the host import census
member digests of `run_w5_generated_qualification.py` and
`w5_native_qualification_attempt.py`, still 653 members, and the census was
regenerated in the same change. The owner census is unchanged.
`CLOE-RC010-W5-RUNNER-PINS1` changes only the host import census member digest
of `run_w5_generated_qualification.py`, still 653 members, and the census was
regenerated in the same change. The runner's role-pin loop used to rebind
`pins`, so the loaded-source checks before the supervisor starts and before
the result is written got the last role's pins, not the census. NATIVE8
attempt 1 was refused before reservation with
`w5_qualification_host_loaded_source_unpinned:tools/run_w5_generated_qualification.py`.
The owner census is unchanged.

| Module | Role |
|---|---|
| `tools/run_w5_heldout_primary.py` | `__main__`: argument parsing, clean-checkout source, Docker endpoint |
| `tools/w5_heldout_operational_caller.py` | Input loading, refusals, ledger precheck, Docker-quiet gate, authorization channel |
| `tools/w5_heldout_operational_provisioner.py` | Owned PostgreSQL bootstrap, role roots, catalog-publisher seam, publisher retirement, scope closer |
| `tools/w5_heldout_operational_provisioning.py` | The launch manifest's provisioning record: shape, checkout bytes, reviewed-envelope binding |
| `tools/w5_heldout_owner_measurement.py` | Operational guest-owner measurement through the record's probe, under the record's role root |
| `tools/w5_study_publication_producer.py`, `tools/w5_study_publication_readers.py`, `tools/w5_study_catalog_producer.py` | Study publication producer moved out of test support (see "Publication producer") |
| `tools/w5_heldout_role_provision.py` | Rank offer and approved guest controls from one provisioned role world |
| `tools/w5_heldout_role_staging.py` | Rank control staging; grade release written only after grade approval |
| `tools/w5_heldout_model_admission.py` | One model admission per approved `held_out` rank; the shared reviewed-model identity check |
| `tools/w5_heldout_study_scope.py` | Admin readiness; drop and query the study catalog and logins on every exit |
| `tools/w5_heldout_qualification_owner.py` | Separate qualification owner and its test observer |
| `tools/w5_heldout_catalog_publisher.py` | The operational `CatalogPublisher` seam (see "Catalog publisher") |
| `tools/w5_heldout_publisher_child.py` | Cohort-neutral PostgreSQL publisher child, run in the owned network namespace |
| `tools/w5_heldout_study_inputs.py` | Body checks against the commitment, the held-out recipe, `/evaluator` and `/grader` staging |
| `tools/w5_heldout_rank_disclosure.py` | The v4 rank observation: builder and strict parser, digests only |
| `tools/w5_heldout_rank_plan.py` | The maintainer's pure rank-plan computation and its CLI |
| `tools/w5_heldout_cohort_markers.py` | The qualification home marker and native qualification cohort, shared without importing the caller |
| `tools/w5_heldout_publication_inputs.py` | The v2 envelope's `publication_inputs` record and the published recipe and profile checks |
| `tools/w5_heldout_role_programs.py` | The operational role-program stager: origin verification, rank and model staging, deferred grade program |
| `tools/w5_heldout_grade_disclosure.py` | The v3 grade observation: builder and strict parser, digests and booleans only |
| `tools/w5_heldout_grade_plan.py` | The maintainer's pure grade-plan computation and its CLI |
| `tools/w5_heldout_release_identity.py` | Direct PostgreSQL archive, loaded-image and release-wheel checks against their pins |
| `tools/w5_heldout_checkout_identity.py` | Clean-checkout identity, shared by the entrypoint and both maintainer CLIs |

None of the operational modules imports `common_lore_index_test_support` or
any qualification owner. A unit test checks this statically and in a fresh
interpreter.

### Invocation

```sh
PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$REPO/src/main/python" \
python "$REPO/tools/run_w5_heldout_primary.py" \
  --authorization-dir "$AUTH" --ledger "$LEDGER" --observation-outbox "$OUTBOX" \
  --runtime-envelope-sha256 "$ENVELOPE_SHA" --review-receipt-sha256 "$RECEIPT_SHA" \
  --review-result-sha256 "$RESULT_SHA" --activation-decision-sha256 "$DECISION_SHA" \
  --launch-manifest-sha256 "$MANIFEST_SHA" --cohort-sha256 "$COHORT_SHA" \
  --docker "$DOCKER" --docker-socket "$SOCKET" \
  --wait-timeout 60 --controller-timeout 600 --reply-timeout 3600
```

The parser accepts exactly these options. It has no interruption, fixture or
successor option. Optimized Python is refused. The checkout must be clean,
including untracked files. Its `HEAD` commit and tree are the source the
reviewed envelope must name. On refusal the caller prints one bounded code and
exits 1; it never prints paths or record bytes.

### Inputs

- **Authorization directory.** The private operator and custody channel. It
  must be absolute and canonical, mode 0700, owned by the effective uid, and
  must not overlap the ledger, the outbox or any guest role root. At launch it
  holds exactly five members: `runtime-envelope.json`, `review-receipt.json`,
  `review-result.json`, `activation-decision.json` and `launch-manifest.json`.
  Each is read through the pinned root under its argument digest. Any other
  member refuses, including a generated grant or a reply supplied early.
- **Launch manifest.** Schema `cloe-w5-heldout-operational-launch-v2`, with
  exactly `schema`, `cohort_sha256`, the owner `database_plan` and
  `provisioning`. v1 is refused; it was never executed. Both images must be
  `sha256:` image IDs, never tags. The plan is pinned by the envelope's
  `owner_plan` pin, and the cohort by the decision and the `--cohort-sha256`
  argument. The whole manifest is pinned by `--launch-manifest-sha256`.
- **Provisioning record.** Schema `cloe-w5-heldout-operational-provisioning-v5`
  (W5REC-R3a), with exactly these keys; v1 to v4 are refused (v4, which has no
  `evidence_root`, was never executed with a persisted journal).
  Every digest carries the `sha256:` prefix.

  | Key | Value |
  |---|---|
  | `attempt_id` | must equal the database plan's phase |
  | `catalog_identity` | the catalog digest the publisher seam must return |
  | `roles_root` | absolute, canonical, private (0700, effective uid), empty; outside any qualification home; overlapping neither the authorization directory, the ledger nor the outbox |
  | `programs` | `bootstrap_sha256`, `rank_source_manifest_sha256`, `grade_source_manifest_sha256` |
  | `release` | `archive_sha256`, `wheel_sha256`, and (v4) `archive_path` and `wheel_path`: absolute, outside any qualification home, regular files opened without following links, not group- or other-writable |
  | `model` | `bootstrap_sha256`, `source_manifest_sha256`, `requirements_sha256`, `artifact_profile_sha256` |
  | `worker_source_closure` | relative path to digest, non-empty |
  | `ownership_probe_sha256` | the owner-measurement probe |
  | `input_commitment` | the sealed cohort commitment's five fields (`cohort`, `frame_sha256`, `cases_sha256`, `evaluation_sha256`, `grading_sha256`, bare hex); its digest must equal the reviewed `input_commitment` pin |
  | `cohort_inputs` | absolute, canonical, private directory holding `evaluator.tar` and `grade.tar`; checked by `stat` only before the spend, never listed or read; overlapping no other root, and outside any qualification home |
  | `work_root` | absolute, canonical, private, empty publisher working directory; overlapping no other root |
  | `publisher` | `nsenter` and `psql`: absolute paths with exactly those basenames |
  | `artifacts` | `capsules_root` and `model_root` (absolute, canonical, private, overlapping no other root, outside any qualification home), `rank_runtime_receipt_sha256`, `grade_runtime_receipt_sha256`, `rank_auxiliary_sha256` |
  | `evidence_root` | (v5) absolute, canonical, private (0700, effective uid), empty; outside any qualification home; overlapping neither the authorization directory, the ledger, the outbox, `roles_root`, `cohort_inputs`, `work_root`, `capsules_root` nor `model_root`. The sequential supervisor persists the rank journal here (see "Rank-evidence persistence") |

  `capsules_root` holds `rank/{controls,source}` and `grade/{controls,source}`;
  `model_root` holds `source/`, `worker-source-manifest.json` and
  `artifacts/`. These are the pinned origins the role-program stager installs
  from (see "Role-program stager").

  `load_operational_provisioning` reads `tools/w5_role_source_bootstrap.py`,
  `tools/w5_model_worker_preimport.py` and
  `tools/w5_generated_guest_ownership_probe.py` from the clean checkout under
  those digests, and the publication program (see "Reviewed envelope v2"). It requires the model requirements digest to equal the
  requirements this checkout derives. `verify_reviewed_provisioning` then
  compares the record with the envelope: `rank_source`, `grade_source`,
  `oci_archive`, `release_wheel`, and through the shared model identity check
  `model`, `model_bootstrap`, `model_requirements`, `model_source_manifest`
  and `worker_closure`, and first the `input_commitment` digest against the
  `input_commitment` pin (`w5_heldout_provisioning_input_commitment`). It
  requires a v2 envelope (`w5_heldout_provisioning_runtime_schema`) and its
  `publication_inputs` pin to equal the record recomputed from the commitment
  and this checkout's publication program
  (`w5_heldout_provisioning_publication_inputs`). Each
  mismatch refuses with its own `w5_heldout_provisioning_*` or
  `w5_heldout_model_identity*` code before the slot is spent. The record
  carries no catalog bytes and no rank-plan, retirement or grade-plan digest.

  Only the fields above are compared with reviewed pins. `catalog_identity` is
  checked for shape only; `roles_root`, `cohort_inputs` and `work_root` for
  privacy, non-overlap and (except `cohort_inputs`) emptiness; the publisher
  tools for absolute paths and basenames. None of these is compared with a
  reviewed value. Neither the activation decision nor the reviewed envelope
  pins the launch manifest or this record. Both are bound only by the
  operator-supplied `--launch-manifest-sha256` argument, so these fields rest
  on the operator's word. The archives in `cohort_inputs` do not: after the
  spend each must hash to its commitment digest. No record digest is computed
  or carried elsewhere.
- **Ledger.** The private activation ledger, with the same mode and ownership
  rules. The decision pins its device and inode.
- **Observation outbox.** Where the caller publishes digest-only observations.
  It has the same mode and ownership rules, must be empty at launch, and must
  not overlap the ledger, the authorization directory or any guest root.

### Authorization points

| When | The caller publishes | The maintainer supplies, in the authorization directory |
|---|---|---|
| Before launch | Nothing | The five static members and their digests as arguments, plus the sealed cohort commitment |
| After provisional setup, with both guests stopped | `rank-observation.json` (`cloe-w5-heldout-rank-observation-v4`, see below) | `retirement-scope.json`, `retirement-runtime.json` and `rank-pins.json` (`cloe-w5-heldout-rank-pins-v1`: `observation_sha256`, bare-hex `rank_sha256` and `retirement_sha256`), written by `tools/w5_heldout_rank_plan.py` |
| After rank exit, the ranking-login retirement and observer admission | `grade-observation.json` (`cloe-w5-heldout-grade-observation-v3`, see below) | `grade-approval.json` (`cloe-w5-heldout-grade-approval-v1`: `observation_sha256`, bare-hex `grade_plan_sha256`), written by `tools/w5_heldout_grade_plan.py` |

Each reply must be canonical and private. It must name the digest of the
observation it answers, and it is checked against that digest. The rank plan
file and the runtime owner's output never supply an expected digest: neither
observation carries the rank-plan, retirement or grade-plan digest. The
maintainer computes those from a separate view of the reviewed runtime, the
observed owners and endpoint, and the verified terminal, and the host compares
each against the plan it actually issued. Until CALLER3 the rank observation
carried only the host-side backing identities, not the in-guest owners; v2
added `guest_owners`. The host
checks the two rank digests through `bind_rank_plan` and
`bind_retirement_runtime` before either guest starts. The grade digest goes
through the existing grade-release binder. The supervisor's existing transition
does the terminal and journal readback, the `NOLOGIN` retirement and session
drain, observer admission and the grade-runtime comparison with the envelope
pins. The sealed grade archive opens only inside the verified grade role.

**Rank observation v4.** v3 kept every v2 key and added, as digests and
non-secret names only, each per-run value the rank command template embeds.
v4 (CALLER5) replaces the recipe digest with the published recipe itself;
v3 is refused:

| Key | Value |
|---|---|
| `attachment_sha256` | the database attachment digest (the retirement scope needs it) |
| `input_commitment` | the commitment the published catalog was checked against |
| `publication` | `recipe` (`sqlite_graph`, `postgres_graph`, `sqlite_result_sha256`, `postgres_result_sha256`), `profile_sha256`, `catalog_sha256`, `sqlite_route_sha256`, `sqlite_config_sha256` |
| `rank_configuration` | the rank configuration members as `[name, sha256]` pairs, `credential_name` and `credential_sha256` |
| `split_runtime` | `configuration_sha256` and `login` for the rank and the grade role |

It never carries a credential, nor the rank-plan, command, retirement or
grade-plan digest; the parser refuses any of those keys
(`w5_heldout_rank_observation_forbidden`). Before publishing it, the
provisioner recomputes the plan from the observation with the maintainer's
function and requires it to equal the plan it issued
(`w5_heldout_operational_rank_disclosure`), so an observation that cannot
reproduce the plan is never published.

The two result digests name each `portable-result.json`, whose receipt carries
a random `direct-<token>` job id. They are per-run values: the maintainer's
computation derives the recipe digest from them, and `bind_rank_plan` binds
it through the approved plan's runtime witness. A different job id therefore
computes a different plan, which the host binds; it is never refused as such.

**Reviewed envelope v2 (D1).** `cloe-w5-heldout-runtime-v2` has the v1 pin
set minus `publication_recipe`, plus `publication_inputs`. v1 keeps its
meaning and is still read: the generated qualification (`w5_native_qualification_owner`,
`w5_native_qualification_host_replies`) requires v1 and refuses v2 as
`w5_qualification_runtime_schema`, and the operational caller requires v2 and
refuses v1 as `w5_heldout_operational_runtime_schema` before any setup.
`verify_rank_witness` and the study's held-out rank check compare
`publication_recipe` only under v1 (keyed on the parsed schema); under v2 the
recipe digest is bound by the approved rank plan.

`publication_inputs` is the digest of the canonical
`cloe-w5-heldout-publication-inputs-v2` record (v1, which pinned only the
eleven listed modules, is no longer produced):

| Key | Value |
|---|---|
| `input_commitment` | the commitment digest (repeated so the record is self-contained) |
| `body_identity` | the `HELDOUT_BODY_IDENTITY` fields |
| `recipe_graphs` | `sqlite` and `postgres`, both `HELDOUT_GRAPH` |
| `projection_limits` | the fixed projection-policy parameters (policy version, chunk, file and aggregate limits) |
| `program` | path to sha256 of the full checkout-loaded closure of the operational path (see below) |

The full projection profile cannot be pinned before the run, because its
bindings use the alias names in the sealed `cohort.json`; its derivation is
covered by the program digests and its fixed parameters by
`projection_limits`. After publication and before any guest, the provisioner
requires the published recipe to name the pinned graphs and the profile to be
canonical with the pinned graph and limits
(`w5_heldout_operational_publication_inputs`).

The program (CALLER6) is the static import closure that
`w5_static_import_closure.static_closure` computes over `tools` and
`src/main/python` (the entrypoint's `sys.path` order) from
`run_w5_heldout_primary` and `w5_heldout_publisher_child`, and, since
W5REC-R6, `run_w5_heldout_successor`. Added to it are the
checkout files the operational path reads as bytes (`OPERATIONAL_DATA`, 23
members): the role-source map, the rank entry template, the role and model
bootstraps, the ownership probe, `retrieval_semantic_generator_pins.json` and
the worker source files. At `43d6659c` the program had 777 members; on the W5
recovery head (W5REC-R8 onward, still at W5REC-R9) it has 791. The
eleven `PUBLICATION_PROGRAM` modules must be a subset. A change to any
transitive module therefore changes the pin. The entrypoint reads the map
from its checkout and requires its digest to equal the program's map entry
(`w5_heldout_operational_rank_source_map`), and the stager uses that digest as
the expected map digest of the operational render.

Both maintainer CLIs also check their own checkout before computing anything:
they read the pinned envelope, then require the checkout to be clean and its
`HEAD` commit and tree to equal the envelope's
(`w5_heldout_{rank,grade}_plan_checkout`, `…_checkout_dirty` for a dirty
tree, including untracked files). Only then do they read the bootstrap and
the program. A refusal writes nothing. `git` runs with every inherited
`GIT_*` variable removed and a 30-second timeout; a missing `git`, a timeout
or unparseable output refuses with the bounded
`w5_heldout_operational_source` code. The clean check does not see
git-ignored files, so the custody checkout must hold none and the CLIs run
with `python -B`.

**Grade observation v3 (G4, CALLER6).** `cloe-w5-heldout-grade-observation-v3`
(v1 and v2 are refused) carries, as digests, booleans and non-secret names
only:

| Key | Value |
|---|---|
| `rank_observation_sha256` | the rank observation it follows |
| `terminal_sha256` | the verified rank terminal, which commits to the journal digest |
| `database_sha256` | the admitted observer's database witness |
| `publication_pair_sha256` | the ranked publication pair, read from the unchanged journal |
| `rank_custody_sha256` | the rank custody record |
| `grade_configuration` | the grade configuration members as `[name, sha256]` pairs, `credential_name` and `credential_sha256` |
| `ranking_retirement` | `login_disabled` and `sessions_exhausted` (JSON booleans) and `witness_sha256` |

`witness_sha256` is the digest of the canonical
`{schema: cloe-w5-heldout-rank-retirement-witness-v1, retirement_sha256,
terminal_sha256, rank_login, login_disabled, sessions_exhausted}`. The
observation never carries the bare retirement digest.

The parser refuses a grade-plan digest, a bare `retirement_sha256`, a
credential or password key (`w5_heldout_grade_observation_forbidden`), and a
retirement boolean that is not a JSON boolean
(`w5_heldout_grade_observation_retirement`). The grade-release binder hands
these values to the provisioner before it asks for approval; the provisioner
recomputes the plan with the maintainer's function and requires it to equal
the issued plan (`w5_heldout_operational_grade_disclosure`), and the caller
requires the terminal and database digests to equal the callback's
(`w5_heldout_grade_observation_mismatch`). `database_sha256` binds the host's
observation check, not the plan digest.

The ranking login's retirement is now in the observation. After the
supervisor's transition and before asking for approval, the provisioner runs
one read-only query on the supervised study route (`verify_admin_route`, then
`pg_roles.rolcanlogin` and `pg_stat_activity` for the rank login). An answer
that is not two booleans refuses (`w5_heldout_operational_retirement_query`).
The provisioner builds the witness from the retirement digest the caller
approved with the rank pins. `compute_grade_plan` takes that retirement digest
as a required input. It recomputes the witness from the digest, the terminal
and the split runtime's rank login and requires equality
(`w5_heldout_grade_plan_retirement_witness`), then requires both booleans to
be true (`w5_heldout_grade_plan_retirement`). The CLI derives the digest by
recomputing the rank approval from the rank observation, and the host uses the
approved one. Both call the same function, so they agree, and another run's
retirement, terminal or login refuses. The grade-plan identity itself is
unchanged. The witness binds host-reported booleans to this run. It is not
independent maintainer evidence: the maintainer still relies on the host's
query.

### Maintainer steps

Run every step from a clean custody-side checkout at the reviewed commit,
never from the caller's private directories. Both CLIs refuse any other
checkout before computing (see "Reviewed envelope v2"). `$AUTH` is the
authorization directory and `$OUTBOX` the observation outbox.

1. **Before launch.**
   - Put the sealed cohort's `evaluator.tar` and `grade.tar` in the private
     `cohort_inputs` directory, and the commitment's five fields in the
     provisioning record's `input_commitment`. Its canonical-JSON digest must
     equal the reviewed envelope's `input_commitment` pin, or the caller refuses
     before the spend.
   - Write the five static members to `$AUTH` and take each digest with
     `shasum -a 256 "$AUTH/<member>"`. Pass them as the `--*-sha256` arguments
     of the invocation above, with `--cohort-sha256` set to the decision's
     cohort.
2. **Rank authorization.** Wait for `$OUTBOX/rank-observation.json`. Then run:

   ```sh
   OBS_SHA=$(shasum -a 256 "$OUTBOX/rank-observation.json" | cut -d' ' -f1)
   PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$REPO/src/main/python" \
   python "$REPO/tools/w5_heldout_rank_plan.py" \
     --runtime-envelope "$CUSTODY/runtime-envelope.json" \
     --runtime-envelope-sha256 "$ENVELOPE_SHA" \
     --rank-observation "$OUTBOX/rank-observation.json" \
     --rank-observation-sha256 "$OBS_SHA" \
     --decision-sha256 "$DECISION_SHA" --output "$AUTH"
   ```

   `$CUSTODY/runtime-envelope.json` is the maintainer's own copy of the
   reviewed envelope; its digest must be the one approved before launch. Every
   path must be absolute, and `--output` must be a private (0700, effective
   uid) directory. The CLI reads the envelope and the observation only under
   their digests, plus the rank bootstrap `tools/w5_role_source_bootstrap.py`
   from its own checkout. That third read is deliberate: the envelope's
   `rank_command_shape` pin covers the bootstrap text, so a different bootstrap
   refuses as `w5_heldout_rank_plan_command_shape`. It refuses unless the
   observation is canonical and names `--decision-sha256`, the envelope is v2
   (`w5_heldout_rank_plan_envelope_schema`) and its bytes hash to
   `--runtime-envelope-sha256`, the commitment matches the `input_commitment`
   pin, its own checkout is clean at the envelope's commit and tree
   (`w5_heldout_rank_plan_checkout`), the `publication_inputs` pin equals the
   record recomputed from the commitment and the program closure of that
   checkout (`w5_heldout_rank_plan_publication_inputs`), the observed recipe names the
   pinned graphs (`w5_heldout_rank_plan_publication_recipe`), and the
   configuration owner matches the measured owner. The recipe's per-run
   result digests are accepted and bound into the plan. It then writes,
   each exclusively, `retirement-scope.json`, `retirement-runtime.json` and
   last `rank-pins.json`, and prints `rank_sha256=` and `retirement_sha256=`.
   On refusal it prints one bounded code and exits 1, having written nothing
   if the refusal came before the first write. The caller binds both digests
   through `bind_rank_plan` and `bind_retirement_runtime`; the CLI does not
   replace those checks.
3. **Grade authorization.** Wait for `$OUTBOX/grade-observation.json`. Then
   run:

   ```sh
   GRADE_SHA=$(shasum -a 256 "$OUTBOX/grade-observation.json" | cut -d' ' -f1)
   PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$REPO/src/main/python" \
   python "$REPO/tools/w5_heldout_grade_plan.py" \
     --runtime-envelope "$CUSTODY/runtime-envelope.json" \
     --runtime-envelope-sha256 "$ENVELOPE_SHA" \
     --rank-observation "$OUTBOX/rank-observation.json" \
     --rank-observation-sha256 "$OBS_SHA" \
     --grade-observation "$OUTBOX/grade-observation.json" \
     --grade-observation-sha256 "$GRADE_SHA" \
     --decision-sha256 "$DECISION_SHA" --output "$AUTH"
   ```

   The CLI reads the three inputs only under their digests, plus the role
   bootstrap and the publication program from its own checkout, after the same
   checkout check (`w5_heldout_grade_plan_checkout`). It first recomputes the
   rank plan exactly as step 2 does, and with it the approved retirement
   digest, which it requires the observation's retirement witness to bind
   (see "Grade observation v3"). It then requires the grade
   observation to name the rank observation's digest
   (`w5_heldout_grade_plan_rank_observation`), the grade configuration members
   to equal the split runtime's grade configuration
   (`w5_heldout_grade_plan_configuration`), the grade and rank sources to
   differ (`w5_heldout_grade_plan_source`), and the grade template to have
   the envelope's `grade_command_shape` (`w5_heldout_grade_plan_command_shape`).
   It writes `grade-approval.json` exclusively and prints
   `grade_plan_sha256=`. The host still checks the reply through the existing
   grade-release binder (`w5_generated_grade_release_approval`).

### Rank-evidence persistence (W5REC-R3a)

ADR 0244, recovery spec section 3.3, implemented by
`tools/w5_rank_evidence_custody.py`.

- **Copy before teardown.** After the rank guest exits and before any root,
  scratch space or tmpfs is removed, the owner-side sequential supervisor
  copies `ranking/matched-ranking.json` and every `ranking/events` member
  (`.lock` and the contiguous `NNNNN.json` chain) from the attempt root into
  the evidence root, then writes `evidence-manifest.json`
  (`cloe-w5-rank-evidence-manifest-v1`: `plan_sha256`, `terminal_sha256`,
  `journal_sha256`, path-sorted `members`) last. Copies are exclusive-create,
  mode 0600 in 0700 directories, owned by the evidence root's owner (a
  root-run supervisor hands them over with `fchown`), and each is read back
  against its digest. The journal must match the terminal's
  `journal_sha256`. A missing terminal is recorded as `terminal_sha256: null`
  and any journal is still copied. Since R6b (ruling H1) the copy also
  writes the terminal bytes as `terminal.json` (exclusive create, 0600),
  listed as the manifest's last row under `terminal_sha256`; the row exists
  exactly when that digest is non-null.
- **No journal (prompter ruling, spec Appendix F).** If the guest was
  interrupted before it wrote the journal, the supervisor still copies every
  existing event-chain member: `.lock` and the contiguous `NNNNN.json` chain
  from `00000.json`. The manifest records `journal_sha256: null`, and with
  no chain it lists no members. Such evidence supports only
  `incomplete_technical` or `inadmissible`, and `require_persisted_journal`
  refuses it. The copy is refused, and the root stays empty, if the
  terminal names a journal that is absent (`w5_rank_evidence_journal_unbound`)
  or if `events/` holds something `MatchedJournal` could not have written:
  a gap, an unknown or non-regular member, a symlink, or rows without
  `.lock` (`w5_rank_evidence_events`).
- **Raising rank role.** If the rank role raises after its lifecycle has
  removed the guest, the copy still runs, best effort. A failed copy only
  adds the note `w5_supervisor_rank_evidence_unpersisted:<type>`, and the
  role's own error and refusal code are unchanged. A cleanup or ownership
  uncertainty (`RoleCleanupUnverified`, `RoleOwnershipUnverified`, an
  exception group, a `w5_unverified_role` attribute) and any non-`Exception`
  interruption are never copied, because the guest may still run.
- **D1 (operational caller).** `run_w5_heldout_primary.py` always passes the
  v5 `evidence_root`. Before the spend the caller requires it private and
  empty, outside any qualification home, and apart from the authorization
  directory, the ledger and the outbox (`w5_heldout_evidence_root_*`), and
  then apart from every guest root (`w5_heldout_evidence_guest_overlap`).
  After the owner returns from its verified teardown, the caller re-reads
  only the copies and requires the approved rank plan's journal and terminal
  (`w5_rank_evidence_journal_required`). If the owner raises, the caller adds
  a note `w5_rank_evidence:<manifest digest>|empty` (or
  `w5_rank_evidence_unverified:<type>`) and re-raises.
- **G (generated qualification).** The outer envelope's only writable bind is
  `rank-evidence` at `/rank-evidence` (`bind-propagation=rprivate`), outside
  `/inputs`. Every other member stays a recursively read-only `/inputs`
  bind, and the generated-execution envelope is unchanged. Render and
  preflight require the host directory empty
  (`w5_preflight_rank_evidence_not_empty`), and the realized-mount check
  accepts exactly that one writable bind. The inner qualification requires
  `/rank-evidence` to be an empty mount outside `/work` and `/inputs`. After
  the outer container is removed and the post-run loaded-source check
  passes, the runner re-reads the copies and prints
  `{"rank_evidence": <manifest digest>|null}`. A passed terminal requires the
  journal (`w5_qualification_host_rank_evidence_journal`). If the
  supervisor run raises, the runner re-reads the copies too, adds the same
  `w5_rank_evidence:<manifest digest>|empty` (or
  `w5_rank_evidence_unverified:<type>`) note as D1, and re-raises without
  writing a result record.
- **Read-back census.** The evidence root must be 0700, owned by the host
  user, at its pinned identity. Its members must be exactly the manifest,
  `terminal.json` when the manifest's terminal digest is non-null, and, when
  it lists any chain member, `ranking/`, `ranking/events/` and the listed
  files. The D2 export includes `terminal.json`.
  Each is regular, 0600, with one link and no symlinks, and every digest is
  re-checked. The census is taken again after the reads.
- **Not yet proven.** How Docker Desktop reports the writable bind, and how
  ownership and modes behave across the macOS file share, are proven only
  by NATIVE10-A at O3.

### Rank-terminal witness (W5REC-R3b)

ADR 0244 phase R3b (spec sections 3.3 and 3.4, Appendix F) lets the host
witness a non-complete rank terminal without any grade step.

- **Branch.** After the rank guest exits and the evidence is copied, the
  sequential supervisor reads the terminal's schema. If it is terminal v2
  and the evidence root holds a manifest bound to that terminal, the
  supervisor calls `issue_rank_terminal_evidence`
  (`tools/w5_native_rank_exit_witness.py`). Every other terminal still goes
  to the unchanged `issue_rank_exit_evidence`, which refuses v2. That
  includes a v2 terminal with no evidence root, as in the synthetic
  rehearsal.
- **Witness.** It runs before teardown.
  - It refuses a different container or plan, a different rank-authority
    backing, a terminal that is not canonical v2 with the exact key sets,
    mode and plan, and a terminal whose digest differs from the manifest's.
  - It records the exit code, the OOM and interrupt flags and
    `process_cleanup_verified` rather than raising on them.
  - For `inconclusive_floor`, it records the first failed pre-teardown floor
    check as `floor_precheck` (`w5_rank_floor_exit`, `_terminal`,
    `_journal_absent`, `_process_cleanup`, `_roots_unreadable`,
    `_rank_authority`, `_grade_authority`, `_assessment`).
  - The rank authority must hold exactly `reservation-<plan>.json`,
    `native-custody-<plan>.json` (published by `execute_rank` before
    ranking) and `terminal-<plan>.json`; anything else, or a missing
    member, is `_rank_authority` (W5REC-R10, ruling N10-1; spec
    Appendix J.7). Before R10 the check required only the reservation and
    the terminal, so NATIVE10-A's genuine floor was refused.
- **Record.** `run_separate_roles` checks the witness against the rank plan
  and the terminal digest and returns its canonical record
  (`cloe-w5-rank-terminal-witness-v1`). It never runs the transition, the
  observer, grade authorization or the grade plan.
- **Acceptance (D1).** After the verified teardown, the operational caller
  recognises the record, re-reads the copies with `read_rank_evidence`, and
  calls `accept_rank_terminal` (`tools/w5_rank_floor_journal.py`). The
  manifest, plan, terminal and commitment digests must equal the witness
  and the caller's offer.
  - A floor is kept only if `floor_precheck` is null and every journal and
    event check of spec section 3.3 passes on the copies. Otherwise the
    observation becomes `technical_failure` with a `w5_rank_floor_*` code.
  - Other statuses are kept by digest and never parsed.
  - Exposure is `ranks_produced_unopened` if the terminal reports ranked
    slots, if no journal was persisted and more than two events were
    copied, or if the host parsed a floor journal and its census, shape or
    row-state checks failed. Otherwise it is `none`.
  - The commitment digest is a required argument, so no caller can skip
    its cross-check.
  - The caller then publishes `rank-terminal-observation.json` to the outbox
    (R4a) and exits 3, printing `w5_heldout_operational_rank_terminal`. The
    raised error carries the note
    `w5_rank_terminal:<observed status>:<manifest digest>:<exposure>`,
    followed by the refusal code when there is one.
  - Since R6b (R4a rulings as amended by the R6 rulings; spec 3.3, 3.4 and
    Appendix H), every spent attempt outside the grade path gets exactly
    one observation (`tools/w5_rank_terminal_copied.py`):
    - a refused witness gives a no-witness observation with the witness's
      refusal code;
    - an owner that raised after the copy gives an observation from the
      copied `terminal.json`, never a kept floor or complete ranking
      (refusal `w5_rank_terminal_copied`; a copied v1 complete terminal
      records `w5_rank_terminal_complete_unwitnessed` with no counts);
    - no terminal, or unparseable copies, give a no-witness observation;
      after rank approval, empty, unreadable or other-plan copies record
      `ranks_produced_unopened` with a null manifest digest;
    - a failure after the spend and before rank approval gives null plan,
      manifest and rank-observation digests and exposure `none`.

    The record's `refusal` field is null or a `w5_[a-z0-9_]{1,60}` code
    (`w5_rank_refusal_unclassified` otherwise). A failure before the spend
    is a refusal (exit 1), and one after the grade-approval callback was
    entered stays the grade path's error. If publishing the observation
    fails, the original error keeps the note
    `w5_rank_terminal_unobserved:<type>`.
- **G.** Before R7, the witness record crossed the owner and the inner
  module, but the startup printed only its digest and length, and the host
  stage driver refused that line in place of the model or grade frame. No
  witness reached the host and no record was written. Since W5REC-R7, G
  carries the witness to the host and accepts it after teardown (see
  "Generated qualification support (W5REC-R7)").

### Successor launcher (W5REC-R6)

ADR 0244 phase R6 (spec section 7.6, Appendix H):
`tools/run_w5_heldout_successor.py` runs attempt 2.

- **Arguments.** The primary's arguments, plus:
  - `--recovery-ledger` and `--recovery-ledger-identity DEV:INO`;
  - `--recovery-decision-sha256` (bare hex);
  - `--diagnostic-envelope` (an absolute path; read once, bounded);
  - `--attempt-1-commitment-sha256`, copied from the primary result review
    dossier.
- **Precheck** (`verify_successor_authority`), before any Docker work, in
  this order. Each refusal is `w5_heldout_successor_*` unless noted:
  - the cohort is neither generated qualification cohort
    (`w5_heldout_non_operational_cohort` for the native one,
    `w5_heldout_floor_qualification_cohort` for the floor one; R7 ruling F5,
    W5REC-R6m). The entry point already refused both while loading the
    inputs; this repeat covers directly built inputs;
  - the activation, reviewed runtime, owner plan and review result, as for
    the primary;
  - the reservation ledger holds `primary-<P>.json` (`_primary_absent`) and
    no `successor-` slot (`_slot_exists`);
  - the recovery root is private, outside any qualification home and apart
    from every other root (`w5_recovery_root`, `w5_recovery_root_overlap`,
    `w5_recovery_qualification_home`), at the pinned identity
    (`_recovery_identity`), and loads under H's validators;
  - disposition-1 (`_disposition_1_absent`), the latest O0 record of each
    kind (`_o0_absent`) and the pinned decision (`_decision`) exist;
  - the latest review reaches branch (a) or (b) (`_branch`), and no O6 or
    attempt 2 record exists (`_later_disposition`);
  - the decision's H equals the reviewed envelope's source and the running
    checkout (`_head`), and it carries a 64-hex expected measurement digest
    (`_expected_measurement`);
  - the diagnostic envelope is canonical, bound to the cohort and named by
    every cited diagnostic (`_envelope`, `_envelope_cohort`), and its
    `input_commitment` pin equals the dossier digest and H's runtime pin
    (`_commitment`).
- **Run.** The provisioner is built with the decision's expected digest,
  which the issued rank plan carries; the maintainer passes
  `--expected-measurement-sha256` to `w5_heldout_rank_plan` and
  `w5_heldout_grade_plan`. The slot spent is `successor-1-<S1>.json`
  (`cloe-w5-successor-reservation-v1`).
- **Ledger writes.** `w5r-attempt-2-terminal.json` is written once:
  - for a witnessed complete rank, at the grade-approval callback, before
    the grade observation is published;
  - for every other observed attempt, after teardown, before the outbox
    record.

  If the callback's write fails, no grade step follows, and the raise path
  writes the no-witness terminal once. A ledger write that still fails adds
  the note `w5_recovery_attempt_2_terminal_unwritten:<code>`, printed to
  stderr. A written terminal is never rewritten.
- **Exit codes.** 0 (`w5_heldout_successor_complete`) after grading; 3
  (`w5_heldout_operational_rank_terminal`) for an observed rank terminal,
  with the error's code on stderr; 1 for a refusal; 2 for a usage error.

### Order and refusals

1. Before any Docker work, the caller loads the inputs. It refuses
   `fixture_control`, `interrupt_after_reservation`, attempt bindings,
   preparation identities, grants, `generated` and `native-qualification`
   schemas, `predecessor` or `successor` fields
   (`w5_heldout_successor_unsupported`), both generated qualification
   cohorts by digest (`refuse_generated_cohort`: the native one as
   `w5_heldout_non_operational_cohort`, and since W5REC-R6m the floor one as
   `w5_heldout_floor_qualification_cohort`, R7 ruling F5), and any path under
   a qualification home.
2. It then repeats the cohort refusal (for directly built inputs) and
   authenticates the decision and the reviewed runtime (a stale source
   refuses as `w5_reviewed_runtime:source_changed`) and checks the owner plan
   pin and the review result.
3. It prechecks the ledger. It opens the ledger with `O_NOFOLLOW` and compares
   the device and inode on the descriptor. An existing primary slot refuses as
   `w5_heldout_primary_slot_exists`. A replaced root refuses as
   `w5_heldout_ledger_identity`.
4. It checks that the provisioner is available, in this order: a provisioning
   record and an owner-measurement binding, the reviewed runtime bound once,
   the record against the reviewed envelope (including the shared model
   identity check), an empty private role root, a matching phase, a bound
   catalog publisher (`w5_heldout_operational_catalog_publisher_unavailable`),
   a bound role-program stager
   (`w5_heldout_operational_role_programs_unavailable`), a bound image
   inspector (`w5_heldout_operational_release_identity_unavailable`), the
   PostgreSQL archive check (see "Release identity"), and finally the
   stager's verification of every pinned origin against the envelope (each
   mismatch refuses with its own `w5_heldout_role_programs_*` or
   `w5_heldout_release_wheel_*` code). All four steps so far run before the
   primary slot is spent.
5. `run_heldout_primary_owner` reserves the slot exclusively and starts the
   disposable database.
6. Before and after provisioning, rank approval and control binding, the
   Docker-quiet gate refuses any container carrying the study phase label, or
   named `cloe-w5-{rank,grade,model}-*`, beside the owned database
   (`w5_heldout_guest_started_before_binding`). It ignores unrelated
   containers. The owner-measurement probes are named
   `cloe-w5-owner-probe-{rank,grade}-*`, never a study guest name, and are
   removed before the gate runs.
7. On every exit, while the database container still runs, the provisioner's
   `close_scope` drops the study database (`WITH (FORCE)`) and the publisher,
   rank, observer (grade) and study-owner roles through the supervised
   bootstrap route. It then queries `pg_database` and `pg_roles`. If any
   remains, a completed run fails with `w5_heldout_study_scope_open`. After a
   refusal, a closure failure is added as a bounded note and the refusal stays
   the reported cause.

Spent records are never removed, whatever the outcome. The slot name is
`primary-<sha256("cloe-w5-matched-heldout-v1\n<cohort>\n")>.json`. A different
decision for the same cohort hits the same slot. This slice admits primary
attempts only.

### Provisioner

`bind_operational_provisioner` performs the provisional infrastructure setup
inside the owned database, after `prepare_primary` reserved the slot and
rechecked the route:

1. `await_database_ready` waits for the supervised bootstrap route.
2. `provision_rank` bootstraps the fresh cluster with
   `prepare_generated_postgres`. That creates the sole study database, a
   setup-only publisher login, and `NOLOGIN` rank and grade roles with PUBLIC
   privileges revoked. It allocates fresh role roots under the private,
   empty `roles_root`, stages the rank program and the model onto them (see
   "Role-program stager"), and calls the `CatalogPublisher` seam (see
   "Catalog publisher"). It first requires the prepared runtime to be the
   reviewed runtime bound at step 4. The seam's evaluator commitment must
   equal the reviewed `input_commitment` pin, and the published recipe and
   profile must meet the pinned publication inputs
   (`w5_heldout_operational_publication_inputs`, after the spend and before
   any guest exists). It then retires the publisher login, measures the guest
   owners once, through `bind_operational_owner_measurement`, and stages the
   `held_out` rank controls. The measurement requires the plan's SDK image,
   phase, guest uid and gid, and every mount directly under `roles_root`, with
   the role backings unchanged across the probe. The caller's Docker-quiet gate
   brackets this step.
3. `bind_guest_controls` runs after the lease binds the maintainer's rank
   pins. Before it issues the model admission, it runs
   `require_reviewed_model` again against the prepared runtime's pins. That is
   the same identity check the generated path makes: the model bootstrap
   bytes, the derived offline requirements, the worker source manifest, the
   artifact profile and the worker closure identity against the reviewed
   `model*` and `worker_closure` pins. It binds the grade release to the
   channel's grade approval, with the deferred grade program and the grade
   disclosure. It admits the rank login last. There is no
   per-request maintainer model reply. Model release rests on the approved rank
   pins plus the reviewed model pins. `confirm_model_authorization` checks the
   bound rank pin and that the request names a well-formed digest;
   `matched_worker_admission_bytes` already binds the request's artifact
   profile to the plan's runtime.

   Neither check here adds independent authority. The second
   `require_reviewed_model` compares the same static provisioning record with
   the same reviewed pins already checked before the spend (`provision_rank`
   proved the prepared runtime is that reviewed runtime), and it reads no
   staged model bytes. The rank-pin comparison in `confirm_model_authorization`
   repeats `bind_controls`, which already required the lease's rank approval to
   equal this rank's identity. Both are defence-in-depth re-checks that cannot
   fail on a run that reached this step; the authority remains the reviewed
   pins and the approved rank pins.

### Role-program stager

`bind_operational_role_stager` binds the stager from the provisioning record's
`artifacts`. It reuses the generated path's `stage_generated_role_capsule` and
`stage_generated_model` and the `verify_source` and `verify_capsule` readers;
it copies none of them.

- **Before the spend** (`verify`, from `require_available`): each origin
  `role-source-manifest.json` must hash to the `rank_source` or
  `grade_source` pin, and its tree must pass `verify_source`. Each
  `role-runtime.json` must hash to the record's receipt digest and name its
  role, the `oci_archive` and `release_wheel` pins, and for rank the `model`
  and `model_requirements` pins (null for grade). `rank-auxiliary.json` must
  hash to its digest and name the record's attempt id and worker closure.
  Each pinned `entry/<role>.py` must contain its receipt digest (and for rank
  the auxiliary digest) exactly once. The model source must pass
  `verify_capsule` against the `model_source_manifest` pin, and the artifact
  profile must equal the `model` pin with derived requirements equal to
  `model_requirements`.
  - **Rank render (CALLER6).** `operational_rank_source` re-derives the rank
    capsule from this checkout's map (under the program's map digest), the
    origin receipt and the origin auxiliary. The origin manifest bytes must
    equal the operational manifest, the origin entry the render, and the
    template's bootstrap the provisioning's rank bootstrap
    (`w5_heldout_role_programs_rank_render`). The `rank_command_shape` pin
    must equal the shape recomputed from that bootstrap and the `rank_source`
    pin (`w5_heldout_role_programs_rank_command_shape`), so an envelope that
    updates only `rank_source` refuses before the spend.
  - **Installed members (CALLER6).** The wheel at the record's `wheel_path`
    must hash to `release_wheel`, and every `installed/` member of the rank
    and grade origin manifests must be a wheel payload member with an equal
    digest (see "Release identity").
- **Rank and model** (`stage_rank_and_model`, after the role roots are
  allocated and before publication and rank binding): the origins are
  verified again, staged, and the staged controls, source trees and model are
  re-read against the same pins. Any mismatch refuses with
  `w5_heldout_role_programs_*_staged` or `_staging`.
- **Grade** (`grade_program`): a `DeferredGradeProgram` whose `issue_root` is
  the verified origin `grade/controls`. Grade issuance reads only the program
  digests there, so the grade roots stay empty until the approval matches.
  The binder then calls `stage()`, which verifies the origin, stages the grade
  capsule and re-verifies it, and only then writes the pending grade
  controls, `grade-plan.json` last. A staging failure after approval leaves
  no grade plan and no pending control; the binder refuses replay.
  - **Partial staging (CALLER6).** `stage()` first requires both grade roots
    (`/source` and `/controls`) to be empty
    (`w5_heldout_role_programs_grade_occupied`; an occupied root is left
    untouched, with its evidence). If the staging or its re-verification then
    fails, it removes every entry it created under both roots with an
    fd-relative walk that does not follow links. It keeps the measured root
    directories, checks that both are empty and re-raises the original
    refusal. If cleanup fails, it raises
    `w5_heldout_role_programs_grade_residue` with the original refusal as a
    note. Unit tests fail the real `stage_generated_role_capsule` after one
    and after three source reads and after the controls are written; the
    end-to-end test does the same after grade approval and checks for one
    spent slot, no `grade-plan.json`, no pending control, no assessment and a
    closed scope. Those tests run with the guest uid equal to the test's uid.
    The staged directories belong to the guest uid with mode 0700, so the
    host-side removal works natively only if the caller can remove
    guest-owned entries. That is a NATIVE8 item.

The grade capsule and the model source need no separate operational
producer, so neither is a source gap. The grade render carries no per-run
value, so the in-tree `build_grade_capsule` (`tools/w5_grade_entry_render.py`)
reproduces the map pin when the run uses the map's receipt release. Since
PRIOR-REFRESH1 that is the NATIVE7 archive with the CI176 release wheel
`f378e4ce…`, which the map's `installed/` rows and both entry pins require
(see "Prior successor"). Between UNIT-REGRESSIONS1 and PRIOR-REFRESH1 this
paragraph said the rows required the NATIVE7 wheel; they had already been the
rebuilt wheel's, while the entries still named the NATIVE7 receipts, so no
single release satisfied that map. The model source is the map-pinned NATIVE7
worker and artifacts, which the stager checks against the `model*` pins. The
operational path is therefore bound to one release: a new archive, wheel or
model needs a source-map update through its documented process first. NATIVE8
items 9, 10 and 14 exercise both on real inputs.

### Release identity

`tools/w5_heldout_release_identity.py` (CALLER6) checks the release inputs
directly, not only through the role runtime receipts:

- **PostgreSQL archive.** `oci_archive` is the PostgreSQL runtime archive (a
  `docker save` tar). Before the spend, `verify_runtime_archive` stream-hashes
  the record's `archive_path` against the pin
  (`w5_heldout_release_archive_digest`). The archive's config must hash to the
  owner plan's `image`, be linux/arm64 and list its `diff_ids`
  (`…_archive_config`). Its user and environment must equal the plan's
  `postgres_uid` and `environment` (`…_archive_process`). `docker image
  inspect` of the plan's image, through the entrypoint's Docker endpoint, must
  report that ID, platform and exactly those layers (`…_archive_loaded`). The
  existing container check (`Image` equal to the plan's image) then ties the
  running database to the archive bytes.
- **Release wheel.** `read_release_wheel` reads the wheel once, bounded,
  checks it against `release_wheel` (`…_wheel_digest`) and its own RECORD
  binding, and maps payload members to installed paths:
  `<name>.data/data/X` to `installed/X`, every other member to
  `installed/<member>`. Any other `.data` scheme refuses (`…_wheel_scheme`).
  `require_installed_members` requires each manifest `installed/` member to be
  a payload member with an equal digest (`…_wheel_installed`). The installed
  `dist-info/RECORD` may be rewritten by installers. It must equal the wheel's
  RECORD, or be row-consistent: each row naming a manifest member, after
  stripping leading `../` segments, carries that member's wheel digest and
  size, and every other `installed/` member is named
  (`…_wheel_installed_record`).

Both release files are opened with `O_NOFOLLOW`, must be regular files, and
must not be group- or other-writable.

### Publication producer

The study publication producer now lives in `tools/`:

- `w5_study_publication_producer.py`: `write_body_home` and
  `publish_body_fixture`;
- `w5_study_publication_readers.py`: `PublishedCorpusState`, the
  retained-attempt reader and the SQLite and PostgreSQL accepted-publication
  readers;
- `w5_study_catalog_producer.py`: the study role names, `execute_sql`,
  `install_candidate_schema`, `run_study_sql` and `create_study_relations`.

Test support imports these names instead of owning them, so each is one
object. The generated publication, staging and rehearsal-fixture modules import
the producer directly. The definitions were moved byte for byte with four
listed edits: the two accepted-publication readers and the matched PostgreSQL
reader take `graph_id` as a required argument instead of defaulting to the
mixed-v1 graph (test support keeps thin defaulting wrappers), and
`write_body_home` takes a structural `PostgresEndpoint` instead of the
test-support container class. `w5_study_publication_producer.unit.test.py`
pins each moved definition's pre-move source digest and proves the edits
reverse to it. None of the three modules imports test support.

### Catalog publisher

`bind_operational_catalog_publisher` is the entrypoint's `CatalogPublisher`. It
introduces no new publication semantics. It takes two pinned inputs: the
sealed cohort commitment, from the provisioning record and equal to the
`input_commitment` pin before the spend, and the publication recipe, which is
reviewed source. It publishes at most once, after the spend and before rank
binding, in this order:

1. **Study inputs.** `stage_heldout_study_inputs` opens `cohort_inputs`
   against the identity recorded before the spend and reads `evaluator.tar`
   and `grade.tar`. Each must hash to its commitment digest. It publishes them
   to the guests' `/evaluator` and `/grader`. From the published evaluator
   archive it decodes only `cohort.json` and `source-frame.json`:
   - `cohort.json` must name the commitment's cohort, frame, cases and grading
     digests;
   - `cases.json` is hashed against the commitment and never decoded;
   - every body must match its `source-frame.json` sha256 and git blob;
   - `native-plans.json`, `lexical-plans.json` and `schedule.json` are never
     decoded, and the grader archive is copied as opaque bytes.

   `load_matched_input` is deliberately not used, because it decodes the
   clue-derived members. A unit test publishes successfully with those three
   members replaced by malformed JSON.
2. **SQLite publication.** It writes the public working copy, then runs
   `write_body_home`, `publish_body_fixture` and
   `stage_generated_retained_publication`.
3. **PostgreSQL publication.** It writes the PostgreSQL body home for the
   setup-only publisher login and builds the rank and grade configurations with
   `prepare_generated_role_configurations`. It seals a publisher plan
   (`cloe-w5-heldout-postgres-publisher-v1`) and a 0600 passfile in
   `work_root`. It then runs `w5_heldout_publisher_child` through
   `run_generated_postgres_publisher`. That runs
   `nsenter --net=/proc/self/fd/<n>` into the owned database's network
   namespace, so the caller needs the privilege to enter a network namespace
   (`CAP_SYS_ADMIN`), the same as the generated path. Both passfiles are removed when the child exits, whatever the outcome.
   - **Child startup.** The child runs isolated (`-I -B`). Its inline
     bootstrap puts this checkout's `tools/` and the parent's
     `common_lore_index` root on `sys.path`.
   - **Child checks.** It re-derives the policy from the plan's aliases. It
     then calls `prepare_heldout_postgres_publication`, which refuses the dry
     and native-qualification cohorts (`w5_heldout_pg_publication_scope`)
     before delegating to the generated publication body.
4. **Binding.** `bind_generated_publication_controls` binds the guest
   publication files from the child's report.

The recipe is the generated path's, applied to the held-out aliases.
`HELDOUT_BODY_IDENTITY` and `heldout_projection_policy` reproduce
`make_body_identity()` and `synthetic_policy()`, including their `unit-body-`
catalog, corpus and graph strings and `CLOE-W5-BODY1-UNIT`. These values are
part of what the envelope's commit and tree pin, and a unit test asserts the
parity. The provisioner then compares the commitment with the envelope pin
and the published recipe and profile with the pinned publication inputs (see
"Reviewed envelope v2").

### Current limit

**With fabricated valid approvals and the fake engine, the operational
entrypoint now spends the primary slot once and completes end to end.**
`w5_heldout_operational_end_to_end.unit.test.py` drives
`run_w5_heldout_primary.main` and exits 0 with
`w5_heldout_operational_primary_complete`, one spent slot, both observations
and both replies. Real in that test: the input and provisioning loaders, the
provisioner, the role-program stager over fabricated origins, the role
provisioner, rank and grade issuance, the deferred grade release, the owner
and lease binders, both maintainer computations and the held-out rank check at
the study boundary. Faked: the checkout identity, the disposable engine, owner
measurement, the catalog publisher (its files meet the pinned inputs), the
database primitives and scope closer, endpoint observation, and the guest
study (it writes fabricated closed-rank evidence and waits for grade
authorization). Model admission is not exercised there. Since CALLER6 the
rank origin is built by the real `build_operational_rank_capsule` over a
synthetic checkout. The archive check and the retirement query are faked at
that level and proved in their own unit tests.

CALLER5 closed G3, D1 and G4. CALLER6 added the operational rank build and
closed the four review findings: partial grade staging, direct archive and
wheel identity, the retirement witness, and the full program closure with the
CLIs' checkout identity. No source gap remains before NATIVE8. These residuals
are accepted, and they are open operator inputs:

- **Private markers.** The operational markers come from a maintainer file
  that no reviewed artifact pins. Their auxiliary digest reaches the pinned
  entry and manifest, so a guessable marker set can be confirmed by hashing
  guesses.
- **SDK image.** The image the role guests run in is pinned only through
  `owner_plan`.
- **Release binding.** The grade capsule comes from the in-tree
  `build_grade_capsule` and reproduces the map pin only with the NATIVE7
  archive and, since PRIOR-REFRESH1, the CI176 wheel `f378e4ce…` (before that
  the map was internally inconsistent; see "Prior successor"). The model
  source is the map-pinned NATIVE7 one. This is a release binding, not a
  source gap: another release needs a source-map update first, which the
  prior-successor producer checks.
- **Ignored files.** The checkout-identity clean check does not see
  git-ignored files, and the closure digest hashes `.py` source only, so
  ignored bytecode or interpreter startup hooks could still change what the
  maintainer CLIs run. The custody checkout must hold no ignored files and
  the CLIs run with `python -B` (NATIVE8 item 18).
- **Retirement booleans.** They are host-reported (see "Grade observation
  v3").

**Operator activation is not granted.** None of the operational path has run
natively (see the NATIVE8 list).

### Qualification owner

`run_heldout_qualification` wraps `run_generated_native_qualification`. It uses
the fabricated non-dry native qualification cohort and dummy source, questions
and golds. `create_qualification_home` makes a fresh 0700 home that holds a
marker, the ledger and the approvals. The operational caller refuses that
marker on any ancestor of its paths. Every approval must name the home's ledger
and approval root.

`RankInterruptionObserver` is the separate test observer. It fails a run at one
of two points:

- **`before_observer`.** At model admission, after the rank's `held_out`
  72-slot reservation is visible, it verifies the single rank container by
  phase label, name, image, running state and pid. It sends `SIGINT` through
  `docker container kill` and refuses the model request.
- **`after_observer`.** It refuses the grade approval. That callback runs after
  the observer was admitted.

`verify_qualification_failure` checks these after either failure:

- one spent primary record and exactly one observer event;
- the rank's `held_out` 72-slot reservation still present;
- a canonical `held_out` rank terminal for the exact plan. For
  `before_observer` its status must be `technical_failure` or
  `cleanup_unverified` with no ranked slot, so an interrupt that let the rank
  finish refuses. For `after_observer` its digest must equal the terminal
  digest the observer saw at grade admission;
- no grade plan at either point. The grade controls root holds only the
  staged program members `role-source-manifest.json` and `role-runtime.json`;
- no assessment or grade-authority output;
- the owner's direct scope closure: the study catalog, the observer login and
  every study login queried absent while the database still ran. A missing
  closure record refuses. The closer reads the observer's login flag once,
  just before it drops the roles. That reading must show the login enabled
  for `after_observer`: grade approval is asked only after the observer was
  enabled and verified, and nothing disables it before closure. It must show
  the login disabled for `before_observer`. This is a closure-time reading,
  not a history: it can't show that a login was never enabled and later
  disabled;
- no owned rank, grade or model container, and the database container
  removed.

**Grade release order.** The shared grade-release binder issues the grade
controls in memory. It writes them, `grade-plan.json` last, only after the
grade approval equals the issued plan. A refused or substituted approval, or a
failure before observer creation, therefore leaves no grade plan, rank exit or
entry policy. A write that fails partway leaves no grade plan. This applies to
the synthetic rehearsal binder (`bind_generated_grade_release`) and both
`held_out` binders.

The qualification startup enters `run_heldout_qualification` under
`/work/qualification-home` and passes a `StudyScopeCloser` for the owned
database. The approvals directory and ledger the startup names are the home's.

**Failure terminal (FAILPOINT-TERMINAL1).** With a declared failure point, the
startup prints one canonical line instead of the digest-and-length terminal:
`{schema: cloe-w5-generated-supervisor-failure-terminal-v1, bundle_sha256,
failure_point, failure_record}`, where `failure_record` is the exact record
`run_failure_point_qualification` returned. The startup builds it with
`failure_terminal_line`, which refuses (and so turns into a supervisor
refusal) unless the shared host reader accepts it. That reader
(`read_failure_terminal` in `w5_native_qualification_stage_frames.py`)
requires the exact keys, canonical bytes, the same bundle, a known point, and a
record with exactly the owner's keys, schema, point, the point's exact refusal
code, 64-hex reservation and terminal digests, a scope with the catalog,
observer and logins absent, and `observer_was_login` true exactly for
`after_observer`. The reader copies the owner's schema, refusal codes and
points rather than importing the owner; a unit test pins the copies and
proves the reader accepts exactly what the owner returns.

The host stage driver (`bind_host_stage_driver(..., failure_point=...)`)
accepts that line only where the declared point's stage frame was expected:

- `before_observer`: in place of the model frame, after activation and rank
  were approved;
- `after_observer`: in place of the grade frame, after model was approved.

At that slot the line may arrive while the supervisor runs or after it exits;
any other state refuses at once. After the line the driver verifies the
container again and requires the logs to be unchanged, and it approves and
delivers nothing more. It refuses a failure terminal at any other slot or for
the other point, a failure terminal when no point is declared (at a stage slot
or as the final line), and any other line at the declared slot, including a
real stage frame or an ordinary terminal, so a full run with a declared point
refuses. The supervisor-refusal path is unchanged. The driver itself does not
check the exit status; the supervisor owner (lifecycle) then requires exit 0, the unchanged transcript and cleanup, exactly as for a
terminal; a valid failure terminal followed by any other exit fails closed.

The runner records each approval as its reply is published. For a declared
point it requires the failure terminal for that point and exactly the stages
before it (`failure_terminal`), then writes
`evidence/<PHASE>-FAILURE-QUALIFIED.json` and exits 0. It never writes a
TERMINAL for such an attempt, and writes a TERMINAL only with no declared point
and all five approvals (`terminal_stages`). Refusals are still recorded as
before.

### Attempt-1 refusal (FAILPOINT-DIAG1)

**Outcome.** NATIVE8 attempt 1 (`RC010-W5-GENERATED-QUALIFICATION-NATIVE8`,
`before_observer`, candidate `d35ce46b`, bundle `c8c150de…`) spent its start
and ended as a clean supervisor refusal:
`matched_input:w5_heldout_qualification_failure_scope`, 3 frames, exit 2,
cleanup verified. The host approved publication and activation. No rank
request reached the host. The transcript was not retained.
`run_failure_point_qualification` kept the run's own error only in a local
variable and raised the scope code in its place, so the record names no cause.
Attempt 1 is therefore a refused predecessor, not a failure-qualified one.

**Root cause (high confidence, reproduced in process).** CALLER2 renamed the
guest ownership probe's containers to `cloe-w5-owner-probe-<role>-<32 hex>`.
The probe still created them through `bind_role_engine`, whose `create`
accepted only `cloe-w5-(rank|grade|model)-<32 hex>`. Every probe `create`
therefore refused as `matched_input:w5_engine_create_arguments`, which the
lifecycle re-raised as `RoleOwnershipUnverified`. That happens in
`measure_guest_owners`, inside the provisioner. By then the database has
started, publication and activation have been approved, and the primary has
been reserved (the slot is spent). It happens before `approve_rank`. This
matches attempt 1 exactly: a recorded database, no `rank_sha256`, no rank
frame, and a scope refusal. Neither the engine's name check nor the probe
binder had a unit test. The operational owner measurement uses the same probe,
so it was broken in the same way; its tests inject a fake probe binder.

No in-process reproduction can rule out a second native-only cause after the
probe. That includes the real Docker probe, root-owned publication hand-off
and the SQLite lease, and the stage-authority rank frame.

**Fixes.**

- `bind_role_engine(..., owner_probe=True)` admits exactly the probe names, and
  nothing else. The default engine still admits only the guest names. A probe
  engine that also owns the database refuses as `w5_engine_scope`.
  `bind_generated_guest_owner_probe` now binds the probe mode.
- `w5_heldout_qualification_composed.unit.test.py` drives the real
  failure-point, held-out and native owners, the provisioner, the probe and
  `_run_custodied_guests` up to the rank request over a fake Docker CLI.
  Against the pre-fix engine it reproduces
  `…failure_scope__at_reserved__engine_create_arguments`. An AST check pins
  the inner qualification keyword set to the native owner's parameters.
- Static check of the publication hand-off: every publication tree is written
  by the supervisor's effective uid (or its `nsenter --net` child, the same
  uid), with no hard links, so `give_generated_publications_to_guest`'s
  ownership precondition holds. This is unproven natively.

**Diagnostic refusal reasons.** A failure-point run that refuses after the run
itself failed now keeps its existing code as the exact prefix and appends
`__at_<stage>__<cause>`. The new module `tools/w5_heldout_qualification_diagnostic.py`
builds the suffix; it uses only the standard library.

- `<stage>` is the furthest of `start`, `runtime` (approval asked),
  `approved`, `reserved` (a `primary-*` record in the home ledger), `staged`
  (`rank-plan.json` exists in the rank controls), `rankreq` (rank approval
  asked), `ranked` and `observed`. `_nodb` is appended when the owned
  database was never recorded. The two filesystem probes test existence only,
  never read a member, and never raise.
- `<cause>` is the body of the deepest coded error on the
  `raise … from` chain, with `:` mapped to `_` (for example
  `engine_create_arguments` through `RoleOwnershipUnverified`). An exception
  group yields its first coded leaf. Otherwise the cause is
  `type_<lowercased type>_s<8 hex of the raising file's basename>_l<line>`.
  Message text that is not a refusal code is never included, so no held-out
  data can leak.
- The reason is bounded to the host grammar
  `(?:matched_input:)?w5_[a-z0-9_]{1,120}`. A cause that doesn't fit is cut
  and given an 8-hex digest suffix. If too little room is left, the cause is
  dropped, and the bare code is the last fallback. The builder never raises.

The suffix applies to `w5_heldout_qualification_failure_scope`, to
`w5_heldout_qualification_failure_refusal`, and to any coded refusal from
`verify_qualification_failure` after a failed run.
`w5_heldout_qualification_failure_not_reached` and the record schema are
unchanged. The host's strict readers (`read_supervisor_refusal`, the lifecycle
and the attempt binding's `_REFUSAL`) already accept every such reason, so no
host module changed. A unit test proves that every code, at every stage, with
the longest cause, passes `read_supervisor_refusal` and the startup's
`refusal_code` unchanged. A 121-character body still refuses as
`w5_qualification_refusal_frame`.

The NATIVE8 generated qualification must exercise:

1. the re-rendered owner capsule entering `run_heldout_qualification` under a
   qualification home;
2. both failure points natively, then a positive run, as chained attempts
   (FAILPOINT-TERMINAL1; reordered by FAILPOINT-DIAG1), each prepared and
   exactly reviewed on its own commit, so each has a distinct candidate and
   tree:
   1. attempt 1 (`RC010-W5-GENERATED-QUALIFICATION-NATIVE8`, done):
      `before_observer`, predecessor NATIVE7 (`passed`, `published_commit`
      `a92cafbc…`). It refused as
      `matched_input:w5_heldout_qualification_failure_scope` after publication
      and activation (see "Attempt-1 refusal");
   2. attempt 2 (`…NATIVE8-ATTEMPT2`, done, failure qualified):
      `before_observer` again, on `54e241dd`, which contains FAILPOINT-DIAG1.
      Publication, activation and rank were approved; the observer refused the
      model request with `matched_input:w5_qualification_model_approval` after
      interrupting rank; the scope closure found the catalog, the study logins
      and the observer absent, with the observer login never enabled; the
      runner wrote `evidence/…NATIVE8-ATTEMPT2-FAILURE-QUALIFIED.json` (failure
      record `1322d511…`), exited 0, and left no `cloe-w5` container, network
      or volume. Its predecessor is attempt 1, kind
      `refused`: `refusal`
      `matched_input:w5_heldout_qualification_failure_scope`,
      `stages_approved` `["publication", "activation"]`, no
      `terminal_receipt`, no `intent` and no `published_commit`. The runner
      wrote only `evidence/…NATIVE8-REFUSAL.json`. The RESULT is the operator's
      reviewed dossier with the refused fields (`launcher_exit` 2, the
      residue counts, `sealed_study_executed` false, `stages_approved`,
      `refusal`, `preflight_passed` true, `successor_starts_consumed` 1,
      `terminal_receipt_sha256` null). It carries no passed marker, so it has
      no `outcome` or `cleanup_verified` (`predecessor_ambiguous`). The
      boundary accepts a refused predecessor for a successor with a failure
      point. The exact review pins `predecessor_intent_sha256` as `null`;
   3. attempt 3 (`…NATIVE8-ATTEMPT3`, done, failure qualified):
      `after_observer` on `481fe353`, predecessor attempt 2
      (`failure_qualified`, three stages). Publication, activation, rank and
      model were approved and the rank completed; the observer refused grade
      with `matched_input:w5_heldout_qualification_observer_interrupt`; the
      scope closure found the catalog, the study logins and the observer
      absent, with the observer login enabled at closure; the runner wrote
      `evidence/…NATIVE8-ATTEMPT3-FAILURE-QUALIFIED.json` (four stages), exited
      0, and left no `cloe-w5` container, network or volume;
   4. attempt 4 (`…NATIVE8-ATTEMPT4`, done, passed): no failure point, on
      `f88b1a8c`, predecessor attempt 3 (`failure_qualified`, four stages).
      All five stages were approved, grade ran, and the runner wrote
      `evidence/…NATIVE8-ATTEMPT4-TERMINAL.json` (terminal `02e8809b…`,
      receipt `9d59c718…`), exited 0, and left no `cloe-w5` container,
      network or volume. Its passed RESULT (`f5b88d99…`) satisfies
      `verify_passed_record` against that receipt and the attempt-4 INTENT.
      This passed RESULT and TERMINAL were the native qualification for the
      NATIVE7-era wheel. After the CI176 wheel and the prior successor
      (PRIOR-REFRESH1), the sealed held-out activation requires the passed
      RESULT and TERMINAL of the NATIVE9 requalification instead.

   If attempt 2 refuses again, its reason now names the stage reached and the
   cause. The next attempt then binds it as another `refused` predecessor with
   that full reason, and the later attempt numbers shift by one.

   The sealed held-out activation requires the positive attempt's passed RESULT and
   TERMINAL. A FAILURE-QUALIFIED record cannot stand in for it (see
   "Failure-qualified kind"). Each point is selected by the preparation draft's
   `qualification_failure_point`. The projection writes it into the bundle,
   so the grant's bundle digest covers it. The inner qualification then runs
   `run_failure_point_qualification`, which arms the `RankInterruptionObserver`,
   requires the run to fail, captures the issued rank plan digest and the owned
   database, runs `verify_qualification_failure` against the scope closure and
   returns the canonical `cloe-w5-heldout-qualification-failure-v1` record in
   place of the terminal. The operational caller refuses the key, and the bundle
   still refuses `fixture_control`. Each bundle carries one point, so the two
   points need two separately approved bundles and two attempts.
   - **Exact refusal codes.** Since CALLER4, `run_failure_point_qualification`
     requires each point's exact refusal, after `verify_qualification_failure`
     has checked the residue:
     - `before_observer`: `matched_input:w5_qualification_model_approval`;
     - `after_observer`: `matched_input:w5_heldout_qualification_observer_interrupt`.

     Any other refusal refuses with
     `matched_input:w5_heldout_qualification_failure_refusal`. This includes the
     other point's code, a non-code exception, and an exception group from a
     lifecycle cleanup failure. Since FAILPOINT-DIAG1 that code, the
     `failure_scope` code, and any coded residue refusal after a failed run carry
     the `__at_<stage>__<cause>` suffix (see "Attempt-1 refusal"). The exact
     codes above, and the failure record, are unchanged.
   - **The `before_observer` code.** It comes from the production model
     admission binder (`code="w5_qualification_model"` plus the matched-input
     prefix). NATIVE8 must confirm that the native path does not wrap it
     differently.
   - **Evidence.** Since FAILPOINT-TERMINAL1 the startup prints the whole
     failure record in the failure terminal, and the host checks it against the
     bundle's declared point before writing the FAILURE-QUALIFIED record, which
     carries the point, the approved stages, the record and its digest. Every
     attempt must be prepared on a commit that contains this change (new owner
     capsule, startup, bundle and exact review);
3. in-container `SIGINT` delivery to the ownership-verified held-out rank, and
   its failure terminal;
4. Docker-level removal of the rank, model and owner-probe containers;
5. direct PostgreSQL queries showing the study catalog and observer login
   absent on every exit, before the database container is removed;
6. no grade plan, grade control or assessment after either failure;
7. the shared provisioner primitives: bootstrap, staging after reservation,
   and grade release deferred until approval;
8. the moved publication producer publishing inside the publisher capsule;
9. (CALLER5) native capsule staging and real-profile model staging under the
   guest uid with `stage_generated_role_capsule` and `stage_generated_model`;
10. (CALLER5) the guest ownership probe over grade roots that are still
    empty. Deferred grade-program staging after approval is not on the
    qualification path (only the operational provisioner passes
    `deferred_program`), so NATIVE8 cannot prove it; it keeps unit coverage
    only (see below);
11. (CALLER5) a v2 envelope's `publication_inputs` and the per-run recipe
    against a real `direct-<token>` job id, bound through the approved rank
    plan;
12. (CALLER5) the qualification path keeping its v1 envelope and the v1
    `publication_recipe` check;
13. (CALLER6) on real inputs and without the cohort,
    `w5_rank_entry_render.py --operational-attempt-id` over the real map, the
    NATIVE7 rank installed tree and receipt, then the stager's render and
    `rank_command_shape` check on that capsule;
14. (CALLER6) the wheel check against the real release wheel and the real
    rank and grade installed trees, including the installed RECORD rule and
    the `.data/data` mapping;
15. (CALLER6) the archive check against the real `postgres.tar`: config
    digest equal to the plan's image, user and environment, and
    `docker image inspect` layers;
16. (CALLER6) grade-staging cleanup of guest-owned partial roots by the host,
    across uids. Like item 10, this is not on the qualification path and keeps
    unit coverage only;
17. (CALLER6) the v3 retirement query after the real transition;
18. (CALLER6) the program-closure digest and both CLIs' checkout identity on a
    clean custody checkout with no git-ignored files, the CLIs run with
    `python -B`.

The following keep unit coverage only:

- the operational caller, its provisioning record, owner measurement and
  provisioner, and the operational spend itself (driven end to end only with
  fabricated approvals and the fake engine);
- the shared `require_reviewed_model` check and the operational model
  admission;
- the operational catalog publisher, its child and the study-input staging;
- the role-program stager, the deferred grade program and its partial-staging
  cleanup;
- the v4 rank and v3 grade observations, and both maintainer computations and
  CLIs, which have never run on real observations.

None of them can run natively yet. The caller refuses the qualification
cohort, and the qualification path runs neither the operational model
identity check, the operational stager nor the operational publisher.

W5 ledger row text: "W5 held-out: operational caller, provisioner,
provisioning record v4 with direct archive and wheel identity, owner
measurement, model identity check, operational catalog publisher,
role-program stager with the operational rank render and grade-staging
cleanup, reviewed envelope v2 with full-closure publication inputs (v2), rank
observation v4, grade observation v3 with the retirement witness, and
maintainer rank- and grade-plan computations with checkout identity in source;
the entrypoint spends once and completes end to end with fabricated approvals
and the fake engine; qualification failure points require exact codes, and a
refusal before the point names the stage reached and a bounded cause; the
owner-probe engine admits its own container names; primary only; no source gap before NATIVE8 beyond the accepted residuals
(maintainer-file private markers, SDK image pinned through owner_plan, NATIVE7
release binding of the grade capsule and model source, ignored files outside
the checkout-identity check, host-reported retirement booleans); native
generated qualification NATIVE8 attempt 1 refused before rank (owner-probe
engine names, fixed), attempts 2 to 4 pending; operator activation not
granted."

## Generated qualification support (W5REC-R7)

ADR 0244 phase R7 (spec section 9 item 11; sections 3.3, 3.4, 5.4 and 8.3;
Appendices F and G) adds what O3 needs to run the three generated
requalification legs: NATIVE10-A (below floor, through G), NATIVE10-C (the
generated diagnostic) and NATIVE10-B (complete, gated on the diagnostic's
digest). Generated data only.

- **Below-floor cohort.** `tools/w5_generated_floor_cohort.py` builds
  `generated-native-qualification-floor`: the native qualification cohort
  with its public, gold-free `oak/specimen_11.py` replaced by an 81-line
  ASCII file (one short function, 79 blank lines, one comment). The
  product chunker (80-line chunks) projects it as exactly two lexical
  entries (lines 1-80 and 81), so the expected floor condition set is
  `F5_multi_entry_file` alone. R7's 96-line file made its whole-file
  semantic record about 571 tokens, so NATIVE10-A also reported
  `F8_record_tokens` and was refused; W5REC-R10 (ruling N10-2, spec
  Appendix J.7) changed the file. The unit tests prove the chunking, that
  the cohort differs from the native one only in that file and its frame,
  and, through the product's descriptor path, that every semantic record
  of every population file and every fusion query satisfies
  `len(model_text) + 2 <= 400`, which bounds its token count by 400
  (`test_every_floor_cohort_semantic_record_is_provably_at_most_400_tokens`).
  That no other F or T condition fires is still proven natively only by a
  NATIVE10-A run.
- **Two cohorts, no more.** `require_native_qualification_commitment`
  accepts exactly the native and the floor commitments, and the owner digests
  the fixture's own commitment for its scope. The inner module selects the
  archives by the bundle's `cohort_sha256`.
- **Expected fields.** The projection and the preparation draft accept
  `qualification_expected_floor` (true selects the floor cohort; the floor
  cohort requires it) and `expected_measurement_sha256` (bare hex). Both are
  written into the bundle and the projection evidence only when present, and
  the reviewed exact-review fields carry them only then; the runner compares
  each with the projection (`review_expected`, `input_expected`). An expected
  floor excludes a failure point and an expected measurement; a failure point
  excludes an expected measurement.
- **Plan field.** `expected_measurement_sha256` passes from the bundle
  through the inner module, the owner, the provisioner, the role stagers and
  `issue_rank_controls` into `MatchedLaunchPlan`. When it is absent, the
  issued plan bytes are unchanged.
- **Carrying the witness.** When the inner result is a rank-terminal witness
  record (`cloe-w5-rank-terminal-witness-v1`), the inner module writes it
  whole in one canonical frame, `cloe-w5-generated-supervisor-rank-terminal-v1`
  (at most 4096 bytes; the F5 witness frame is about 1.4 KB), before it
  returns. The unchanged startup then prints its TERMINAL line, whose
  `terminal_sha256` and `terminal_bytes` bind the same record. The host
  stage driver admits the frame only at the model or grade slot after the
  rank approval, with no failure point declared, and reads it and the
  TERMINAL line even when both arrive before it polls and the supervisor has
  exited. Nothing may follow the TERMINAL line, and any other first line at
  those slots must stand alone. The host supervisor requires the TERMINAL
  digest and length to equal the witness's, exit 0, an unchanged transcript
  and verified cleanup.
- **Acceptance and `FLOOR-QUALIFIED`.** After teardown the runner re-reads the
  copies in the `rank-evidence` host directory and calls
  `accept_rank_terminal` (`tools/w5_native_qualification_floor.py`) with the
  rank frame's approved plan digest (normalised to bare hex) and
  `expected_commitment_sha256` set to the projection's cohort digest. It writes
  `evidence/<PHASE>-FLOOR-QUALIFIED.json` only when the bundle declares an
  expected floor, the observed status is `inconclusive_floor`, the floor
  conditions are exactly `F5_multi_entry_file`, there is no technical condition
  and no refusal, exposure is `none`, and the approved stages are exactly
  publication, activation, rank and model. Anything else prints the
  digest-only observation and refuses with
  `w5_qualification_host_rank_terminal`; a lowered floor also prints its
  `w5_rank_floor_*` code. A TERMINAL record still requires all five approvals,
  and a bundle that declares an expected floor never writes one
  (`w5_qualification_host_floor_terminal`). The record
  (`cloe-w5-native-qualification-floor-qualified-v1`) is closed and holds the
  bundle digest, the four approved stages, the witness with its digest and
  length, the observation (with the rank frame's digest), the evidence
  manifest digest and members, and `cleanup_verified` and `generated_only`.
  `verify_floor_qualified_record` re-derives the evidence manifest from the
  listed members and the witness's plan and terminal digests (through
  `parse_manifest`, so a journal must be among them) and requires its digest
  to equal the recorded `evidence_manifest_sha256`.
- **`floor_qualified` predecessor.** The attempt binding admits it with
  exactly those four stages, a hash-bound FLOOR-QUALIFIED receipt and the
  start intent. The successor boundary checks a closed RESULT
  (`outcome: floor_qualified`, `floor_evidence`, `floor_evidence_sha256`,
  `evidence_manifest_sha256`), re-verifies the record, and never accepts it for
  a passed, failure-qualified or refused requirement. Because NATIVE10-A and
  NATIVE10-B both run on the frozen H, this kind alone admits a successor on
  the same candidate and tree; candidate and tree must be both equal or both
  different. The projection admits a predecessor on the other generated
  cohort, with that cohort's own catalog identity and the same owner plan.
- **Phase names.** The spec's leg labels are not phase strings. The
  operator names each run inside the runner's pattern
  (`RC010-W5-GENERATED-QUALIFICATION-NATIVE<n>`), for example NATIVE10 for
  the floor leg and a later number for NATIVE10-B.
- **Diagnostic wiring (NATIVE10-C).** `tools/w5_generated_diagnostic_qualification.py`
  prepares one fresh private base outside any qualification home: generated
  reservation and recovery ledgers built with R4b's `build_generated_ledgers`
  (no precondition bypass), a custody directory holding only the native
  cohort's committed `evaluator.tar` (never `grade.tar`), and the canonical
  host configuration that `read_host_inputs` accepts. It also builds the
  generated attempt-1 runtime-v2 envelope, which carries the diagnostic
  envelope's nine attempt-1 pins unchanged and whose `publication_inputs`
  pin is the value the plan's `attempt_1_sha256` must carry. The envelope,
  review, plan (including `item_7_check_sha256`) and approval stay custodian
  and operator records. The module's name is outside
  `w5_preflight_diagnostic_*`, so it is not in the diagnostic program.
- **Diagnostic publication (W5REC-R11).** At `7a2beb95` NATIVE10-C refused
  at publication: the frozen held-out child refuses this cohort. The
  diagnostic now runs its own child, `w5_preflight_diagnostic_publisher`,
  with kind `native10c` for this cohort. When a diagnostic's cause is
  `publication` or `cleanup_unverified`, the run root also holds
  `refusal.json`, which names each failed stage's closed refusal code.
  Read it before deciding a rerun. Spec sections 5.2, 5.3 and 8.3 and
  Appendix K have the details.
- **Diagnostic publication ownership (W5REC-R12).** At `b9caf7d9`
  NATIVE10-C published and then ended `measurement_guest_requests`: the
  publication members the root-run diagnostic wrote stayed root-owned, so
  P (uid 1000, no capabilities) could not read them. `publish` now gives
  them to the guest before the publisher is retired, as the primary flows
  do. A stray or unsafe member there refuses the run as `publication`.
  `refusal.json` then usually names `w5_generated_publication_guest_root` or
  `w5_generated_publication_guest_member`; the list is not exhaustive. The
  handoff can also refuse with `w5_generated_publication_guest_drift`,
  `w5_generated_publication_guest_bound`, a `w5_host_evidence_*` code from
  the root check, or a bare exception class name such as `PermissionError`.
  O1 to O3 restart on the new H.
  Spec section 8.3 and Appendix K.7 to K.10 have the details.
- **Section 8.1 item 7.** The floor cohort module enters the publication
  program through the authority module (780 to 781 members). The members that
  differ from `43d6659c` because of R7 are
  `w5_generated_floor_cohort.py` (new), `w5_native_qualification_authority.py`,
  `w5_heldout_role_staging.py`, `w5_native_control_issuer.py` and the
  role-source map; all are on the 4(c) allow-list and none is a
  `PUBLICATION_PROGRAM` file. The frozen
  `prepare_native_qualification_postgres_publication` still documents "the
  fixed generated native-qualification cohort"; through the authority it now
  admits either generated cohort, and its file stays byte-identical.
  Since W5REC-R6m the program has 791 members, because R6b's successor entry
  and its closure join it (790 on R6b alone). Against the two branches, R6m
  changes only the operational and successor callers (F5), the two merged
  owner modules and the map (spec Appendix H.6).
- **The floor cohort and the operational callers (closed by W5REC-R6m).**
  R7 left this residual: the primary caller refused only the native
  qualification cohort by digest, and so does the frozen
  `prepare_heldout_postgres_publication`, which stays unchanged. R7 ruling F5
  made the floor-cohort refusal binding. Since R6m, the primary caller and
  the successor launcher refuse the floor cohort's digest
  (`FLOOR_QUALIFICATION_COHORT_SHA256` in
  `w5_heldout_operational_caller.py`) as
  `w5_heldout_floor_qualification_cohort`, both while loading the inputs and
  in their authority checks (see "Order and refusals" and "Successor
  launcher"). The qualification-home refusal, the generated-schema and key
  refusals, and the custodian records that pin the sealed cohort still
  stand.
- **Merge with R6 (closed by W5REC-R6m).** R6b added the same optional
  keyword to `issue_rank_controls` and `stage_heldout_rank`, with the same
  plumbing, so the merge chose no behaviour. The map, the census, the
  capsule and projection pins and the inventory were regenerated from the
  merged bytes (see "W5 recovery R6m re-pin"). Since the merge, the
  `FLOOR-QUALIFIED` record's `evidence_members` also lists R6b's
  `terminal.json`, and its observation carries the v1 `refusal` field
  (null).
- **Closeout dispositions, now ruled.** R7 raised these as readings for O2
  or a prompter ruling. The prompter ruled on each on 2026-12-17, and R8
  wrote the rulings into the spec (sections 8.3 and 9, Appendix I) and ADR
  0244 (decision 5).
  - *Same-H successor* (ruling F1, accepted, scoped). `floor_qualified` is
    the only predecessor kind whose successor may run on the same candidate
    and tree: NATIVE10-B may name NATIVE10-A on H, because a floor outcome
    spends no ranks and opens no grade. This applies only to generated
    qualification records; the sealed-cohort successor stays under ADR 0244's
    own successor rule.
  - *Generated attempt-1 envelope* (ruling F3, a disclosure). For
    NATIVE10-C, `generated_attempt_1_envelope` copies the diagnostic
    envelope's nine attempt-1 pins and derives `publication_inputs` from the
    cohort, so the plan's `attempt_1_sha256` comparison is tautological.
    NATIVE10-C proves the diagnostic's mechanics on a real engine, not the
    comparison's power to discriminate; that power rests on the unit
    refusals.
  - *NATIVE10-C expected output* (ruling F4, accepted). Section 8.3 requires
    NATIVE10-C's output to equal the expected booleans and counts, all
    conditions false. R7 adds no comparator; the prompter, as custodian,
    compares it by hand at O3 and records the comparison as an O3 evidence
    member.
- **Test residual: the guest side of the end-to-end test.** Spec section 9
  item 11 asks for a G run carried "through the owner, the inner module and
  the mailbox to the runner". `w5_generated_floor_end_to_end.unit.test.py`
  runs the real sequential supervisor and R3b witness, the real frame writer,
  and the real host supervisor, stage driver and runner. It does not run
  `run_heldout_qualification` or `run_inner_qualification` (they need the
  guest's mounts and inner engine). The inner module's frame call is pinned
  by source text, and the startup's TERMINAL line is reproduced by
  `startup_output`. The operator's mailbox replies and the reply publishers
  are doubles. NATIVE10-A in G is the first run of the whole guest path.

## Carry-forward check (W5REC-R8)

`tools/w5_recovery_carry_forward_check.py` is the mechanical check of spec
section 8.1. It decides whether W2 and W4, accepted at `43d6659c`, carry
forward to a recovery head H (ADR 0244, decision 5). It uses only the
standard library and is in no census, role-map or publication-program
closure.

### Invocation

```zsh
python tools/w5_recovery_carry_forward_check.py <H> \
  --output <new file> \
  --w4-attestation-sha256 <64 hex> --w4-readback-recomputes yes|no
```

- `<H>` is any revision; the report records its commit and tree.
- `--repo DIR` names the repository (default: this checkout).
- `--output` is written by exclusive create, mode 0600, and refuses if the
  file exists. Without it, the report goes to stdout.
- The two attestation options are given together or not at all. The
  digest is the SHA-256 of W4's private run record, from which the
  custodian attests W4's executed entries (item 4(a)) and whether W4's
  sealed readback recomputes `context_candidate_source_files()` (item
  4(b)). The checker never reads that record.
- One `PASS` or `FAIL` line per item, with its failure codes, and a final
  line with the report's SHA-256, go to stderr.
- Run it with an interpreter that imports `psycopg`, such as the CLOE
  development virtual environment (`env -u PYTHONOPTIMIZE
  <venv>/bin/python3`). The frozen functions run under the checker's own
  interpreter and import census members that import `psycopg`. Without
  it, W5REC-R9B saw item 4(e) fail with `set_unavailable` and item 7 with
  `frozen_error` (`ModuleNotFoundError`), exit 1.

The checker extracts `43d6659c` and H with `git archive` into a scratch
directory and checks every extracted file against its tree entry (blob id,
executable bit, symlink target). It refuses a tree whose archive differs,
for example through `export-ignore`. Frozen functions (`matched_closure`,
`source_digests`, `static_closure`, `context_candidate_source_files`,
`read_publication_program`) run only in a `python -I -B` subprocess from an
extracted tree, with the environment reduced to `PATH` and `LC_ALL`, never
in-process from the checkout. Every item is evaluated; none stops another.

### Exit status

| Exit | Meaning |
|---|---|
| 0 | custodian pass: every item passes, the W4 attestation is given, the checker and its eleven helpers equal their blobs in H, the checkout is clean, and its `HEAD` is H |
| 1 | at least one item failed |
| 2 | refusal or usage error: bad options, an existing output file, a helper whose bytes differ from the digest pinned in the CLI, an unknown revision, an extraction that differs from its tree, any other error raised outside an item (for example an archive member the extraction filter rejects or a Git timeout), or a report that cannot be written (no partial report is left) |
| 3 | every item passes, but the run is not a custodian pass |

Only exit 0 supports a carry-forward. A development run, such as R8's own
run before its commit, exits 3.

### Report

The report is canonical JSON (sorted keys, compact separators, UTF-8, one
trailing newline), with schema `cloe-w5-recovery-carry-forward-check-v1`.
It has no timestamp, and a passing report has no scratch path, so the
same inputs give the same bytes for a passing run. A failing report can
differ between runs: an `item_error` message or a frozen child's error line
may embed the run's scratch directory path. O1 and O2 rely only on passing
reports. Fields:

- `checker_sha256`: the SHA-256 of the CLI file. `helper_sha256`: the
  digest of each helper, which the CLI also pins, so `checker_sha256`
  covers all checker code. `checker_matches_head`: whether every checker
  file equals its blob in H.
- `base`, `head` (`commit`, `tree`), `inv4`, and `checkout` (`clean`,
  `head_is_h`).
- `items`: one entry per item `1`, `2`, `3`, `4a` to `4e`, `5`, `6`, `7`,
  each `{passed, failures, details}`. Each failure has a `code` and a
  `source`: `spec` when section 8.1 states the rule, `reading` when the
  rule is one of R8's stricter readings (spec Appendix I.4). A stop caused
  only by `reading` failures goes to the prompter for a ruling, and the
  check is not weakened.
- `details` carry what O2 reads: closure sizes and digests (3, 4(a),
  4(b)), the 4(b) whole-`tools` difference count, the protocol file's
  digest (4(c)), the full 4(d) hit list, the per-tree 4(e) set census,
  item 6's printed allowances, floor imports and path-by-path owner diff,
  and item 7's differing and extra member lists and `PROGRAM_ENTRIES`.
- `item_7_sha256`: the digest of item 7's canonical result.
- `attestation`: `{w4_run_record_sha256, w4_readback_recomputes}` or
  `null`. `passed` and `custodian_pass`.

**`item_7_check_sha256`.** The diagnostic plan's `item_7_check_sha256`
(spec section 5.2) is the SHA-256 of the exact report bytes of the
custodian run on (`43d6659c`, H), as written to `--output`, not
`item_7_sha256` (spec Appendix I.4, reading 3).

### O1 and O2

- **O1.** The custodian runs the check from a clean checkout of the frozen
  H with the attestation, keeps the report, and records its digest. The
  report is retained with attempt 2's activation record (spec section 8.1).
- **O2.** The reviewer computes
  `git show H:tools/w5_recovery_carry_forward_check.py | shasum -a 256`
  and requires it to equal `checker_sha256`; `checker_matches_head` then
  covers the helpers. The reviewer reproduces items 1, 2, 3, 4(c), 6 and 7
  without the checker, with plain `git`, `jq`, `ast.dump` and the
  `43d6659c` copies of `matched_closure`, `source_digests` and
  `read_publication_program`, and the four parts of 4(e) that spec
  section 8.1 lists. The reviewer reads the 4(d) hit list, item 6's
  allowances and owner diff, and item 7's member lists.

### Tests

`src/test/unit/python/tools/w5_recovery_carry_forward_{paths,inventory,closures,program,bound,cli}.unit.test.py`
build generated Git repositories (helpers
`w5_recovery_carry_forward_{fixtures,repo}.py`) with a base, an INV4 and
an H commit, and assert that each section 8.1 item passes or fails with
its code, including every case of spec section 9 item 12 and the 29-path
ADR 0245 table. The generated base uses the real `43d6659c` blobs of the
attempt, launch and rank-worker modules, `w5_static_import_closure.py` and
the W4 custody module; the generated H uses this checkout's versions. One
CLI test runs the production profile on this clone's `HEAD` (about 30 s)
and fails, rather than skips, if `43d6659c` or INV4 is missing.

## Custodian launcher export contract (D2)

The custodian launcher is out of tree. ADR 0244 (decision 1) and spec
section 3.3 state its contract, O1 produces the revision that implements
it, and O2 reviews that revision. Its D2 rehearsal runs after O3 (see
"D2 launcher rehearsal" below), and O7 runs under the reviewed revision.
Attempt 1's
launcher exported only the terminal and removed the supervisor, which is
why its journal was lost (spec section 1).

**Required (spec and ADR).**

- After the entry point exits, and before the launcher removes the
  supervisor container, it exports every member of the evidence root
  (`evidence_root` in provisioning record v5) together with the terminal.
  The evidence root holds `evidence-manifest.json`, `terminal.json` when
  the terminal digest is non-null, the journal copy when it exists, and
  the event-chain copies (see "Rank-evidence persistence (W5REC-R3a)").
- The launcher's run record lists each exported member with its SHA-256.
- In D2, the custodian compares the exported digests with the evidence
  manifest and the run record at O8; the O8 record carries
  `launcher_export_record_sha256`, and `evidence_checks_passed` covers that
  comparison (spec section 7.4.3).
- The D2 launcher rehearsal passes only when the run record's export is
  complete and its exported digests equal the manifest (spec section 8.3).

**R8 readings, flagged for the prompter** (spec section 3.3 and Appendix
I.4, reading 16; ADR 0244 decision 1):

- the export runs on every exit path of the entry point, including a
  raise, an interrupt and a non-zero exit, not only after a clean exit;
- a failed or incomplete export leaves the supervisor in place, under
  ADR 0244's "No destruction" rule, and the run record says so;
- the run record also carries the evidence manifest's digest (`null` when
  no manifest exists) and whether the supervisor was removed.

**Ruling P4 (spec Appendix J.6).** The out-of-tree launcher (`eccca0a7…`)
keeps the supervisor whenever the ledger shows a spend and no export
manifest exists (O2 finding M4, `ledger_spend`). Spec section 3.3 cites
that behaviour; there is no residual. The launcher revision produced at O1
for a new H must keep it, and its O2 review checks it.

**D2 launcher rehearsal (O1 D2 ruling; placed by W5REC-R9).** D2 is not a
NATIVE10 leg and never produces a `FLOOR-QUALIFIED` record; NATIVE10-A
runs once, through G, and produces that record. D2 proves this export
contract on a real engine through the operational path O7 uses:

- **Cohort.** The launcher's synthetic below-floor rehearsal cohort
  (`rehearse --floor`), recomputed from H. It is not either generated
  qualification cohort, so the operational callers accept it; it is
  acceptable only because the rehearsal writes no qualification record.
- **When.** After O3: the custodian first writes the H prior-refresh
  record and the `prior_pins` file from NATIVE10's records on H. The
  launcher's `prepare` runs the H builder, which refuses a prior record
  attesting another commit's role-source map, so D2 cannot run earlier.
  It runs before O7.
- **Required result.** The host records the guest terminal
  `inconclusive_floor` (not a refusal), and the run record's
  `evidence_export` is complete with `exported_equals_manifest` true. The
  verdict comes from the run record alone (`check_export_record`).
- **Then.** The custodian generates the H v2 runtime envelope with the H
  builder revision, and one independent review covers that envelope, the
  launcher revision, the D2 run record and export, and the v1 runtime
  offers retained from O3, before O7 activation (spec section 9, O3b).
- `qualify` and `qualify-probe` are not part of the reviewed launcher.

**NATIVE10 G legs.** They run under the v1 generated runtime offers. The
operator-side mailbox helper (`tools/w5_native_qualification_mailbox.py`)
calls `render_runtime_offer` at O3 on the live publication observation,
and each offer needs an operator runtime review
(`cloe-w5-generated-runtime-review-v1`); `run_w5_generated_qualification.py`
does not call the renderer. O2 reviews the renderer only. Retain every
offer and its review with the NATIVE10 records for the O3b review.

## Preflight diagnostic runtime (W5REC-R9)

The diagnostic envelope is
`cloe-w5-heldout-preflight-diagnostic-envelope-v2`; v1 is refused. Its
runtime block pins two images and the engine's image store:

- `database_image` starts only the disposable diagnostic database, with the
  pinned database arguments (third-from-last argument = this image);
- `guest_image` runs the measurement guest, the workers, the verifiers and
  the init containers;
- `image_store` is `classic` or `containerd`. Each pin is what that store
  reports as `docker image inspect --format '{{.Id}}'`: the config digest
  under `classic`, the index digest under `containerd`.

Before the run root, `prepare_run` checks the database arguments against
the database image and the on-disk model root and worker-closure files
against the envelope pins (`tools/w5_preflight_diagnostic_prespend.py`).
**O4 gate:** before approving the O4 plan, the custodian runs the same
source checks on the model root, and on the engine O4 will use records the
store and both images' `{{.Id}}`, each equal to its pin. Both go in the O4
plan; O4 does not start without them (spec section 9).

## Open items and consequences

- **Older rehearsal path retired.** `launch_generated_supervisor` in
  `tools/w5_generated_host_launch.py` now refuses at once, as
  `w5_generated_host_launch_retired`, before touching the filesystem. Its
  review pinned the old lifecycle, envelope and outer engine digests, and its
  owner capsule needed the rehearsal grant, which the map's owner census no
  longer carries. The rehearsal grant module stays for its own tests.
  Requalification uses `tools/run_w5_generated_qualification.py`.
- **Residue and consumed starts.** For a passed predecessor, the residue
  counts and the consumed-start count rest on the reviewed RESULT digest (see
  "Successor boundary"). The bound INTENT attests the start, source and
  review. The receipt attests the end, and through the stage driver's order,
  all five approvals.
- **Failure-qualified predecessors.** As for a passed predecessor, the residue
  counts and the consumed-start count rest on the reviewed RESULT digest. The
  bound INTENT attests the start; the FAILURE-QUALIFIED record attests the end,
  the declared point, the exact failure record and, through the stage driver's
  order, exactly the approvals before the point.
- **Census maintenance.** Any change to a module in the host import closure
  needs a regenerated census in the same change
  (`python tools/w5_native_qualification_host_closure.py --check`). The
  closure reaches beyond W5 into `src/main/python/common_lore_index`, so an
  unrelated product edit to a census member fails the W5 census unit test and
  changes a reviewed host source. This coupling is accepted for this phase.
- **Interpreter-side modules.** The loaded-source check pins every repository
  module, but still accepts modules under the interpreter's own prefixes (the
  standard library and site-packages, including `psycopg`, which census
  members import) by location, not by digest. Pinning the interpreter side is
  not done here.
- **Reproduction checkout.** `--source-checkout` moves only the projection's
  candidate; the owner and publisher capsules still come from this checkout.
  Preparation does not refuse that split. Its report says
  `reproduction_only: true`, and the runner's `candidate_source` check refuses
  such a bundle at run time.
- **Operational held-out caller.** In source with its provisioner,
  provisioning record, owner measurement, catalog publisher, role-program
  stager and the maintainer's rank- and grade-plan computations (see
  "Operational held-out caller"). With fabricated approvals and the fake
  engine it spends once and completes end to end. The operational rank
  capsule is now rendered in-tree from the reviewed map. The accepted
  residuals are listed under "Current limit". Neither the caller nor its
  qualification owner has run natively yet, and operator activation is not
  granted.
