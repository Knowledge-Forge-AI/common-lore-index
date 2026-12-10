# W5 Native Qualification Host

The W5 generated native qualification host runs on the operator machine. It
starts the outer supervisor and relays the operator's stage approvals through a
private mailbox. NATIVE7 passed on `b1b116f9` with all five stages approved
(publication, activation, rank, model, grade) and cleanup verified. During that
run the host code was an out-of-tree handoff draft. `CLOE-RC010-W5-HOST-INTREE1`
moves that host into `tools/`, so the sealed held-out study and any
requalification run reviewed in-tree code. `CLOE-RC010-W5-RENDER-PREDECESSOR1`
adds the in-tree rank entry renderer, a reviewed passed-predecessor kind and an
in-tree preparation entry point.

## Draft to in-tree mapping

Each "draft sha256" is the pin recorded in the NATIVE7 dossier
(`host_source_sha256s`, or the dossier's new artifacts for the mailbox helper).
"Byte-identical" means the in-tree file has exactly that digest.

| Draft file | Draft sha256 | In-tree file | Change |
|---|---|---|---|
| `run_w5_generated_qualification_native7_v11.py` | `f80e68d6…` | `tools/run_w5_generated_qualification.py` | non-mechanical, see below; RENDER-PREDECESSOR1 adds the passed-predecessor kind |
| `w5_native_qualification_mailbox_native7_v11.py` | `77f93315…` | `tools/w5_native_qualification_mailbox.py` | non-mechanical, see below |
| `w5_native_qualification_supervisor_native7_v11.py` | `6736b3f5…` | `tools/w5_native_qualification_supervisor.py` | byte-identical |
| `w5_generated_supervisor_lifecycle.py` | `76317027…` | `tools/w5_generated_supervisor_lifecycle.py` | byte-identical; replaces the older in-tree file |
| `w5_generated_supervisor_envelope.py` | `353d32f6…` | `tools/w5_generated_supervisor_envelope.py` | byte-identical; replaces the older in-tree file |
| `w5_generated_outer_engine.py` | `4511be7b…` | `tools/w5_generated_outer_engine.py` | byte-identical; replaces the older in-tree file |
| `w5_native_qualification_host_replies.py` | `5a9104c4…` | `tools/w5_native_qualification_host_replies.py` | byte-identical |
| `w5_native_qualification_runtime_offer.py` | `c970c754…` (not pinned at run time) | `tools/w5_native_qualification_runtime_offer.py` | byte-identical; provenance below |
| `w5_native7_checkout_host_modules.py` | `f11ee8cf…` | none | dropped; in-tree imports replace the loader |
| out-of-tree `context.py` helpers `git`, `snapshot`, `state`, `put`, `sha`, `enc`, `load` | `4130a5cd…` | `tools/w5_native_qualification_attempt.py` | adopted without private paths; `put` takes the run root explicitly; RENDER-PREDECESSOR1 moves the binding to v2 |

The four stage modules NATIVE7 loaded from the candidate checkout were already
in-tree at the same digests and are unchanged:

- `w5_native_qualification_stage_frames.py`: `613fc3cf…`
- `w5_native_qualification_observation.py`: `b79b37b2…`
- `w5_native_qualification_pin.py`: `c43cc610…`
- `w5_native_qualification_live_stages.py`: `9136b059…`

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
- `verify_loaded_sources` runs in the runner (before the supervisor starts) and
  at mailbox-helper entry. Unpinned transitive imports were trusted by path in
  NATIVE7; they are now covered here. It requires all of the following:
  - Python started with bytecode writes disabled.
  - Every loaded module comes from `tools/`, `src/main/python`,
    `src/test/support/python` or the interpreter's own prefixes.
  - No interpreter-side module shadows a repository top-level name.
  - Every loaded repository module equals its `HEAD` blob and has no bytecode
    cache present, so it was compiled from source.

- The review census deliberately omits the mailbox helper and the runtime
  offer. Both run only in the separate mailbox-helper process, never in the
  runner, so the runner's loaded-module origin check can't cover them. They are
  covered three ways:
  - `verify_loaded_sources` at helper entry requires each to equal its `HEAD`
    blob.
  - The runtime envelope the offer renders is pinned by the operator's runtime
    review.
  - The runner re-reads every reply by digest.

  Pinning them in the exact review would need a second census, read in the
  helper.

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

The binding has schema `cloe-w5-native-qualification-attempt-binding-v2`, with
exactly these keys. No v1 binding was ever executed (NATIVE7 used the draft's
constants), so v1 is refused as `binding_fields` rather than accepted
alongside v2.

| Key | Value |
|---|---|
| `schema` | the schema name |
| `phase` | `RC010-W5-GENERATED-QUALIFICATION-NATIVE<n>` |
| `run_root` | absolute, canonical run directory |
| `mailbox` | `private/...` |
| `projection` | input projection directory (`bundle.json`, `grant-review-draft.json`, `startup.py`, `approval/`) |
| `projection_evidence` | projection scope evidence JSON |
| `inputs` | exactly `owner`, `publisher`, `guest`, and `prior` (the directory with `worker/`, `artifacts/`, `sdk.tar`, `postgres.tar`, the release wheel and `grant.json`) |
| `predecessor` | exactly `kind`, `phase`, `terminal` (the predecessor result record), `terminal_receipt`, `projection`, `source` (`[commit, tree]`), `stages_approved`, `refusal`; rules per kind below |
| `protected_checkouts` | a list of `{root, baseline}`; the runner refuses an empty list |

Predecessor kinds:

| `kind` | `refusal` | `terminal_receipt` | `stages_approved` |
|---|---|---|---|
| `refused` | a `w5_*` refusal code | `null` | a prefix of the stage order |
| `passed` | `null` | a run-root member, different from `terminal` | all five stages |

Any other kind refuses as `binding_predecessor_kind`. A field that doesn't fit
its kind refuses as `binding_predecessor_refusal`,
`binding_predecessor_terminal_receipt` or `binding_predecessor_stages`.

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

`verify_successor_boundary` checks the predecessor result record named by
`predecessor.terminal` against the binding's kind. Both kinds require:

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

- The record must hold these 17 fields: `launcher_exit`, `outcome`, `phase`,
  `candidate`, `tree`, `bundle_sha256`, `grant_sha256`, `cleanup_verified`,
  the three residue counts, `sealed_study_executed`, `stages_approved`,
  `successor_starts_consumed`, `terminal_evidence`,
  `terminal_evidence_sha256` and `terminal_sha256`.
- It may also hold these, each type-checked: `exact_review_sha256`,
  `preparation_identity_sha256` (`sha256:` form), and the free-text lists
  `generated_only_exceptions` and `sealed_study_preconditions`.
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
- The binding must name all five stages, and the record must equal them.
- The successor candidate and tree must each differ from the predecessor's
  (`successor_source`).

NATIVE7's 21-key RESULT matches this schema exactly. The binding's
`predecessor.terminal` is the RESULT file, which the exact review pins as
`predecessor_terminal_sha256`, and the RESULT pins the receipt digest. The
receipt therefore needs no new review field.

Trust boundary: the RESULT is a reviewed operator dossier, not runner output.
Only the receipt attests the bundle, the supervisor terminal and cleanup. The
claims for stage approval, residue, source and the consumed start rest on the
reviewed RESULT digest alone.

## Rank entry renderer

`tools/w5_rank_entry_render.py` renders `entry/rank.py` from
`tools/w5_role_templates/rank-entry.template` (`55823c67…`). That template is
the executed NATIVE7 (v11) entry with four sentinels, each present exactly
once:

- `@BOOTSTRAP_SHA256@`, the sha256 of `tools/w5_role_source_bootstrap.py`
  (`83e5bb56…`);
- `@RUNTIME_RECEIPT_SHA256@`, the sha256 of the rank `role-runtime.json`
  (`8bf1c6b0…`; public artifact digests only);
- `@RANK_AUXILIARY_SHA256@`, the sha256 of the canonical rank auxiliary
  `{attempt_id: rc010-w5-native-qualification1, private_markers:
  [GENERATED_NATIVE_QUALIFICATION_PRIVATE_MARKER], worker_source_closure}`.
  The closure is the in-tree flat worker closure. The result is `e880c6af…`.
- `@MODE_CONDITION@`, the closed diagnostic mode set.

The mode set gives these renders:

| Mode set | Render |
|---|---|
| `synthetic` only | `faf64d18…` (the v1 qualification render) |
| `synthetic` and `held_out` | `844a5184…` (the v7 widening that NATIVE3–NATIVE7 ran, and the current map pin) |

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
manifest `6cbc2a43…`.

Every check that can fail before writing runs before `--output` is created. A
failure while writing or in the final re-verification (`verify_source`,
`read_rank_auxiliary`) leaves the partial capsule directory in place for inspection; a rerun refuses
it as `w5_rank_capsule_output` until the operator removes it.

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
- `preparation_identity_sha256`;
- `host_source_sha256s`, where every working file must equal its `HEAD` blob;
- `successor_starts: 1`, now emitted mechanically instead of asserted by the
  reviewer.

Before writing, it also refuses an empty `protected_checkouts` list as
`w5_qualification_host_protected_empty`, as the runner's `protect` would. If
reading the written binding back fails, it removes that binding before raising,
so a failed run leaves neither record and can be rerun.

It never writes `verdict`. The exact reviewer adds `"verdict": "pass"` to these
fields to produce the review file that the runner takes with `--review` and
`--review-sha256`. A unit test requires the emitted fields plus `verdict` to be
exactly the keys the runner reads.

Out-of-tree preparation must still supply:

- the projection directory: `bundle.json`, `grant-review-draft.json`,
  `startup.py` and an empty `approval/`;
- projection evidence with `candidate`, `tree`, `bundle_sha256`,
  `draft_grant_sha256`, `predecessor_terminal_sha256`,
  `preparation_identity_sha256`, `owner_plan_sha256` and `cohort_sha256`;
- the owner, publisher and guest role capsules. The rank capsule can now be
  built in tree; the grade capsule can't yet.
- the prior worker, artifacts, `sdk.tar`, `postgres.tar`, release wheel and
  grant;
- the protected-checkout baselines;
- the binding draft.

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

## Role-source map

`tools/w5_role_sources/source-map-v1.json` now describes the capsules NATIVE7
executed. The in-tree `project_role_source` reader accepts all four roles with
no exception specific to the generated run.

| Role | Manifest |
|---|---|
| grade | `35d3109e…` (unchanged) |
| model | `98c44973…` (unchanged) |
| owner | `731b22d8…` |
| rank | `6cbc2a43…` |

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
- **Rank entry.** The rank `entry/rank.py` pin is now the held_out-capable
  qualification render `844a5184…`, with auxiliary `e880c6af…`. It replaces the
  synthetic-only `72ed43af…`. The in-tree renderer reproduces it (see "Rank
  entry renderer").
- **Map digest and `base_head`.** The map's own digest is now `fa5f4fce…`.
  `base_head` is unchanged and isn't read by the reader.

## Open items and consequences

- **Grade entry renderer.** The grade `entry/grade.py` pin `d0ee688c…` is still
  a `rendered_entry` artifact with no in-tree renderer.
- **Projection, owner and publisher preparation** stay out of tree. The
  preparation entry point above lists what they must supply.
- **Stage-approval attestation.** For a passed predecessor, the stage, residue,
  source and start claims rest on the reviewed RESULT digest. The runner-written
  `private/<PHASE>-INTENT.json` isn't bound.
- **Older rehearsal path.** The older generated-execution1 rehearsal path is
  affected in two ways:
  - Its owner capsule needs the rehearsal grant, which is no longer in the map.
  - Its launcher (`tools/w5_generated_host_launch.py`) pins the digests of the
    lifecycle, envelope and outer engine, which changed.

  A rehearsal review made against the older bytes no longer matches; that path
  needs a fresh review before reuse.
