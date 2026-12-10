# W5 Native Qualification Host

The W5 generated native qualification host runs on the operator machine. It
starts the outer supervisor and relays the operator's stage approvals through a
private mailbox. NATIVE7 passed on `b1b116f9` with all five stages approved
(publication, activation, rank, model, grade) and cleanup verified. During that
run the host code was an out-of-tree handoff draft. `CLOE-RC010-W5-HOST-INTREE1`
moves that host into `tools/`, so the sealed held-out study and any
requalification run reviewed in-tree code.

## Draft to in-tree mapping

Each "draft sha256" is the pin recorded in the NATIVE7 dossier
(`host_source_sha256s`, or the dossier's new artifacts for the mailbox helper).
"Byte-identical" means the in-tree file has exactly that digest.

| Draft file | Draft sha256 | In-tree file | Change |
|---|---|---|---|
| `run_w5_generated_qualification_native7_v11.py` | `f80e68d6…` | `tools/run_w5_generated_qualification.py` | non-mechanical, see below |
| `w5_native_qualification_mailbox_native7_v11.py` | `77f93315…` | `tools/w5_native_qualification_mailbox.py` | non-mechanical, see below |
| `w5_native_qualification_supervisor_native7_v11.py` | `6736b3f5…` | `tools/w5_native_qualification_supervisor.py` | byte-identical |
| `w5_generated_supervisor_lifecycle.py` | `76317027…` | `tools/w5_generated_supervisor_lifecycle.py` | byte-identical; replaces the older in-tree file |
| `w5_generated_supervisor_envelope.py` | `353d32f6…` | `tools/w5_generated_supervisor_envelope.py` | byte-identical; replaces the older in-tree file |
| `w5_generated_outer_engine.py` | `4511be7b…` | `tools/w5_generated_outer_engine.py` | byte-identical; replaces the older in-tree file |
| `w5_native_qualification_host_replies.py` | `5a9104c4…` | `tools/w5_native_qualification_host_replies.py` | byte-identical |
| `w5_native_qualification_runtime_offer.py` | `c970c754…` (not pinned at run time) | `tools/w5_native_qualification_runtime_offer.py` | byte-identical; provenance below |
| `w5_native7_checkout_host_modules.py` | `f11ee8cf…` | none | dropped; in-tree imports replace the loader |
| out-of-tree `context.py` helpers `git`, `snapshot`, `state`, `put`, `sha`, `enc`, `load` | `4130a5cd…` | `tools/w5_native_qualification_attempt.py` | adopted without private paths; `put` takes the run root explicitly |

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
gives each check its own code. A passed predecessor is refused as
`w5_qualification_host_predecessor_passed`. This applies to `require_host`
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

The binding has schema `cloe-w5-native-qualification-attempt-binding-v1`, with
exactly these keys:

| Key | Value |
|---|---|
| `schema` | the schema name |
| `phase` | `RC010-W5-GENERATED-QUALIFICATION-NATIVE<n>` |
| `run_root` | absolute, canonical run directory |
| `mailbox` | `private/...` |
| `projection` | input projection directory (`bundle.json`, `grant-review-draft.json`, `startup.py`, `approval/`) |
| `projection_evidence` | projection scope evidence JSON |
| `inputs` | exactly `owner`, `publisher`, `guest`, and `prior` (the directory with `worker/`, `artifacts/`, `sdk.tar`, `postgres.tar`, the release wheel and `grant.json`) |
| `predecessor` | exactly `phase`, `terminal`, `projection`, `source` (`[commit, tree]`), `stages_approved` (a prefix of the stage order), `refusal` |
| `protected_checkouts` | a list of `{root, baseline}`; the runner refuses an empty list |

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
  synthetic-only `72ed43af…`.
- **Map digest and `base_head`.** The map's own digest is now `fa5f4fce…`.
  `base_head` is unchanged and isn't read by the reader.

## Open items and consequences

- **Rank-entry renderer is out of tree.** The repository has no renderer for
  `entry/rank.py`; the reader treats it as a `rendered_entry` artifact and
  checks only its pin. `844a5184…` was produced by out-of-tree capsule tooling:
  the v7 renderer widens the closed-tag condition from synthetic-only to
  `synthetic` or `held_out`. The candidate now pins that render but cannot
  regenerate it. Bringing the renderer chain in-tree needs separate approval.
- **Passed predecessor.** The successor boundary still accepts only a refused
  predecessor. A requalification whose predecessor is the passed NATIVE7 is
  refused as `w5_qualification_host_predecessor_passed` until a reviewed
  passed-predecessor boundary exists.
- **Preparation tooling.** The out-of-tree preparation tooling must emit the
  new exact-review fields (`attempt_binding_sha256` and the in-tree
  `host_source_sha256s` keys) and an attempt binding before the next attempt.
- **Older rehearsal path.** The older generated-execution1 rehearsal path is
  affected in two ways:
  - Its owner capsule needs the rehearsal grant, which is no longer in the map.
  - Its launcher (`tools/w5_generated_host_launch.py`) pins the digests of the
    lifecycle, envelope and outer engine, which changed.

  A rehearsal review made against the older bytes no longer matches; that path
  needs a fresh review before reuse.
