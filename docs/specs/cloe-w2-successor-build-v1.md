# W2 matched successor build

Status: accepted under
[ADR 0240](../adr/2026/12/0240-w2-successor-build-custody-and-binding.md).
This spec closes the gaps between the accepted council disposition
([ADR 0239](../adr/2026/12/0239-w2-council-overlap-review.md)) and one W2
successor rank and grade
([ADR 0237](../adr/2026/12/0237-w2-matched-successor-study-binding.md)). The
rank and grade run on the candidate frozen with W4 and W5. Building the tools
authorizes no custody step. Each custody step needs the maintainer approval
listed under "Run order". Extended for attempt 2 by
[the W2 rerun spec](cloe-w2-rerun-v1.md) under
[ADR 0241](../adr/2026/12/0241-w2-rerun-cell-feasibility-and-reachability.md).

## Scope

**In scope:**

- in-tree producers and consumers for every document from the council
  disposition to the scorecard;
- the custody record and binding v2;
- the run order and approvals;
- the re-pins that W4 and W5 need afterwards.

**Out of scope:**

- changes to the criteria, allocation, schedule, floors, cost rules or
  invariants;
- any product source under `src/main` and `pyproject.toml`;
- W5-pinned files;
- hosted qualification.

## Inputs pinned by digest

| Input | Digest |
|---|---|
| Allocation `docs/specs/cloe-v010-w2-matched-allocation-v1.json` | `sha256:6e0213b780b232069c763aa06ce6ed24da14af412e3078585f653fabb5e48a93` |
| Accepted calibration criteria v2 | `sha256:5611c07d946263f55fa017015bd47d41a473d76cbcd5874d077fa20c459e56e4` |
| Frozen construction protocol | `sha256:01650a1917e07da32f5c3e84c2ed8da3a466c17ab957cf3f038fff8152f89383` |
| Pending overlap ledger (`cloe-w2-local-pending-overlap-ledger-v1`) | `sha256:dcf19d0eb7a688004c303369e7ae2624b1fb4cf893c5899e4bef640484277d39` |
| Council disposition (`cloe-w2-council-overlap-disposition-v1`) | `sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1` |
| Council pair file (`council_pairs_sha256`) | `sha256:c41690cc1efc780a55f67594f2b7ddce76ba22e46972193d315d1dd59ddb7600` |
| Council case file (`council_cases_sha256`) | `sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128` |

The binding module already pins the calibration terminal and the delivery rule
and calibration (`APPROVED_*` in
`tools/retrieval_evaluation_matched_binding.py`).

The custodian supplies the inventory, history, label map, body-screen inputs
and member journals at run time. They are checked by digest, and their digests
enter the custody record.

## Schemas

### Pair ledger v2

`cloe-w2-matched-pair-ledger-v2` has the following fields:

- `inventory_sha256`, `history_sha256`, `pending_ledger_sha256`,
  `protocol_sha256`, `council_disposition_sha256` and
  `source_attestation_sha256`;
- `council_pairs_sha256`, the disposition's `pairs_sha256` carried through
  unchanged (W2-BUILD-2A2);
- `historic_pairs`, keyed by candidate commitment, then historical commitment;
- `internal_pairs`, keyed by `left/right` in ledger order.

Every commitment key is spelled exactly as the pending ledger spells it:
`sha256:<hex>` for the 36 historical cases and bare hex for the 24
candidates (W2-BUILD-2B).

Each pair has three statuses: `semantic` (the council's `final`), `exact`
and `near_source`. Each status is one of `distinct`, `overlap` or
`unresolved`, except that the council disposition only allows `distinct` or
`overlap` as `final`, so `semantic` is never `unresolved`. A candidate is
eligible only if every pair that involves it is `distinct` on all three
statuses (ADR 0240 decisions 4 to 6).

### Source attestation v2

`cloe-w2-source-overlap-attestation-v2` gives each `pair_id` an `exact`
status, a `near_source` status and a `basis`. The basis is one of
`body_screen`, `identity_screen` or `no_source_records`. Its census must show
exactly 825 `body_screen` pairs, the count the prior screen measured. The
record also carries the screen tool's source digest and threshold. Its screen
parameters include `generated_component: "generated"`, the path component
that marks a generated source record (ADR 0240, amendment of 2026-12-13).

### Custody record v1

`cloe-w2-matched-custody-record-v1` is canonical ASCII JSON with these
sections. It contains no case text, labels, paths or pair rows.

| Section | Fields |
|---|---|
| `construction` | `protocol_sha256`, `allocation_sha256`, `inventory_sha256`, `history_sha256`, `pending_ledger_sha256`, `council_disposition_sha256`, `label_map_sha256`, `source_attestation_sha256`, `pair_ledger_sha256`, `overlap_receipt_sha256`, `selection_sha256`, `source_projection_sha256`, and `census` with `candidates` 24, `historical` 36, `historical_pairs` 864, `internal_pairs` 276, `pairs` 1,140, `eligible` and `selected` 12 |
| `screen` | exact-intent, trigram and body parameters with tool digests; `body_measured` 825; `identity_screened` and `no_source_records` summing to 315; `procedure: "council_exhaustive"`; `audit: null` (the ADR 0238 audit was superseded) |
| `council` | `members` (model identifier, effort, `journal_sha256`), `settle_confidence` 0.95, `referral_threshold` 0.05, `round1_settled` 1,096, `round2_settled` 44, `referred` 0, `overlap_pairs` 2, `council_pairs_sha256`, `council_cases_sha256`, `prompter_review_sha256` |
| `case_exposure` | `parties` (role, kind, identifier or dispatch-run digest, `tunes_retrieval: false`), `implementation_dispatch_access: false`, `closed_at: "seal"` |
| `cohort` | `catalog_sha256`, `cases_sha256` (the freeze's ordered digest), `freshness_sha256` |

**Who is exposed.** `case_exposure` lists:

- the three council members;
- the prompter;
- the authoring dispatches, `cohort-author` and `direct-author`, including the
  work reviews that read the inventory.

Each authoring dispatch and review is identified by the digest of its
retained dispatcher run record, which the sealer reads and hashes itself
(see "`dispatch_run` identifier" under "Discrepancies recorded").

**Checks.** The authenticator checks the following:

- every value has its declared shape;
- `24 × 36 = 864`, `C(24, 2) = 276` and `864 + 276 = 1,140`;
- the screen counts satisfy `825 + identity_screened + no_source_records =
  1,140`;
- `12 ≤ eligible ≤ 24`;
- the `cohort` digests equal the pinned catalog, the freeze's `cases_sha256`
  and the pinned freshness document.

### Binding v2

`cloe-w2-matched-study-binding-v2` has `documents` with exactly these keys:
`criteria`, `calibration`, `allocation`, `catalog`, `freeze`, `freshness`,
`exposure` and `custody`.

Binding v1 is refused. `SOURCE_MEMBER` and the rank admission semantics are
unchanged: the admission still carries the binding digest as one source
member.

## Draft to in-tree mapping

The drafts are in the prompter's out-of-tree tools directory. A port adopts
the exact draft named by digest. "Non-mechanical" changes are listed for each
row, following the W5 host move ([W5 host draft
mapping](../ops/w5-native-qualification-host.md#draft-to-in-tree-mapping)).

| Draft file | Draft sha256 | In-tree module | Change |
|---|---|---|---|
| `assemble-w2-local-pair-review.py` | `e7be0277…` | `retrieval_evaluation_w2_council_intake.py` | Non-mechanical. It reads the council disposition instead of worksheet files, with one `semantic` flag. The `_pair_id` rule is kept. |
| `w2-source-pair-screen.py` and `w2-screen-local-internal-source.py` | `2d172a74…`, `308ee664…` | `retrieval_evaluation_w2_source_attestation.py` | Non-mechanical. It adds the identity screen and the no-source rule, and emits attestation v2. |
| `reduce-w2-matched-custody-ledger-v2-draft.py` | `a60b55f5…` | `retrieval_evaluation_w2_selection.py` | Non-mechanical. It reduces pair ledger v2. |
| `select-w2-matched-eligible-authority-bound.py` | `d8d57a96…` (the draft entry's `REVIEWED_SELECTOR`) | `retrieval_evaluation_w2_selection.py` | Non-mechanical. It applies ADR 0239 rule 6 over all candidates. |
| `project-w2-matched-source-inputs.py` | `c746afc6…` | `retrieval_evaluation_w2_selection.py` | Mechanical. |
| `stage-w2-custody-authorized-source-v4-draft.py` | `1b0a63c3…` | `retrieval_evaluation_w2_custody_main.py` | Static imports replace the `exec` loader. |
| `w2-custody-view-witness-draft.py` | `283a45a2…` | `retrieval_evaluation_w2_view_witness.py` | Non-mechanical. It observes live destinations and emits `cloe-w2-matched-exposure-v1`. |
| None named | None named | `retrieval_evaluation_w2_setup.py` | Built from this spec (W2-BUILD-6), ADRs 0236, 0237 and 0240 and the in-tree matched and mixed modules. No draft was ported or read. |
| None named | None named | `retrieval_evaluation_w2_store_roles.py` | Built from this spec (W2-BUILD-6), ADRs 0236, 0237 and 0240 and the in-tree matched and mixed modules. No draft was ported or read. |
| None named | None named | `retrieval_evaluation_w2_stale_controls.py` | Built from this spec (W2-BUILD-8), ADRs 0236, 0237 and 0240 and the in-tree matched and mixed modules. No draft was ported or read. It emits `cloe-w2-matched-stale-controls-v1` after admission. |
| `draft-w2-owned-study-engine.py`, `draft-w2-owned-live-study-adapters.py` and `draft-w2-owned-live-rank-operation.py` | `cfb1846d…`, `2c27d98c…`, `284e5deb…` | `retrieval_evaluation_w2_rank_engine.py` | Mechanical. |
| `draft-w2-owned-rank-launch.py` and `supervise-rc010-w2-rank-pipe.py` | `3c458198…`, `fcbfe591…` | `retrieval_evaluation_w2_rank_launch.py` | Non-mechanical. It drops the context helpers and adds an in-tree supervisor. |
| `draft-w2-owned-rank-teardown.py` | `bfea787d…` | `retrieval_evaluation_w2_heldout_grade.py` | Non-mechanical. It moves to the matched rank exit. |
| `draft-rc010-w2-owned-grade-release-direct.py` | `cf43a191…` | `retrieval_evaluation_w2_heldout_grade.py` | Non-mechanical. It emits `cloe-w2-matched-grade-release-v1` with `matched_binding_sha256`. |
| `draft-w2-owned-post-rank-grade.py` and `draft-w2-owned-grade-and-assess.py` | `02e03a6c…`, `57d8dff9…` | `retrieval_evaluation_w2_heldout_grade.py` | Non-mechanical. It calls `grade_matched_attempt` and `assess_matched_release`. |
| `draft-w2-execution-controller.py` | `f523a9b9…` | `retrieval_evaluation_w2_custody_main.py` | Mechanical. |

The rank and grade role payloads that the launch drafts stage are pinned by
the role manifest `sha256:3a629d07…`. The phases that port them must name
each payload's digest from that manifest in their exit record. The prompter
has since confirmed that the in-tree roles supersede those payloads, so the
exits name the role's entry, recipe and closure digests instead (ruling (a);
see "Prompter rulings of 2026-12-13 (recorded by W2-BUILD-11)"). Superseded
variants are not ported. These include the earlier public-setup drafts, the
store-role variants other than the one the prompter names, and the non-direct
grade release.

**Drafts this design did not read.** The design dispatch was told not to read
any path whose name contains `sealed`, and the setup, store-role and
stale-control drafts have such names. A design read of those three files broke
that rule, so this spec does not rely on it: their rows hold no filename, digest
or content claim. For W2-BUILD-6 and W2-BUILD-8, the prompter either names the
exact draft and digest and authorizes the implementation dispatch to read it,
or the phase is built from this spec alone.

## Common acceptance for every phase

Each phase is one implementation dispatch of at most four hours. Every phase
must meet these checks:

- **Fixtures.** Tests use generated fixtures only. No custody path, label,
  case text or `private/` path appears in code, tests or output.
- **Scoped checks.** Scoped unit tests, plus any integration test the phase
  names, pass. Ruff and mypy pass on the changed files.
- **Retention.** Retention-inventory entries are added, and the retention
  `--check` passes.
- **Protected files.** `git diff --name-only` shows no `src/main` path, no
  `pyproject.toml` and no path pinned by either W5 pin file.
- **Closure.** After W2-BUILD-1, the closure guard tests pass with the
  phase's new entry points registered.

## Phases

### W2-BUILD-1 Closure foundation

- **Scope.** Move `candidate_source_files` and `source_digests` unchanged into
  `tools/retrieval_evaluation_source_closure.py`.
  `tools/retrieval_evaluation_admission.py` re-exports both. Add
  `tools/retrieval_evaluation_w2_closure.py`, which provides the following:
  - `W2_ENTRIES`, the registry of W2 held-out entry modules;
  - `matched_closure(repo)`, which returns `candidate_source_files(repo)`
    together with
    `static_closure(repo, ("tools", "src/main/python",
    "src/test/support/python"), W2_ENTRIES)`.
- **Tests.**
  - The new modules import no test support.
  - No module statically reachable from `W2_ENTRIES` resolves under
    `src/test/support/python`.
  - A fresh-interpreter import of each entry loads only modules in
    `matched_closure`.
  - The existing harness keeps its `candidate_source_files` behavior.
- **W5 coupling.** `static_closure` lives in `tools/w5_static_import_closure.py`,
  which imports the W5-pinned `tools/retrieval_w5_matched_inputs.py`. The W2
  closure therefore contains W5-owned modules (ADR 0240, Consequences). This
  phase must not edit the W5 walker. If W2 needs a different walk, it adds its
  own module.
- **Pins.** The W2 matched closure definition and the entry registry.

### W2-BUILD-2 Council intake and source attestation

- **Scope.** Add `retrieval_evaluation_w2_council_intake.py` and
  `retrieval_evaluation_w2_source_attestation.py`, producing pair ledger v2
  and attestation v2 (ADR 0240 decisions 4 and 5).
- **Tests.** A generated 24-candidate, 36-case census with all 1,140 pairs.
  The tools must refuse each of these:
  - a missing, extra or substituted `pair_id`;
  - a wrong ledger digest;
  - a label mapped to two commitments, or two labels to one;
  - a body-screen census other than 825;
  - a pair marked other than `unresolved` when a check that applies to its
    basis cannot be computed (an unreadable record or a missing gold
    locator);
  - a `no_source_records` pair marked `distinct` despite a content-digest,
    `(binding, path)` or gold-locator match, with one test for each check;
  - a commitment spelled other than bare lowercase 64-hex or `sha256:` plus
    lowercase 64-hex (W2-BUILD-2B);
  - a `pair_id` computed over a commitment whose `sha256:` prefix was
    stripped or added, or a `pair_id` that is not bare hex (W2-BUILD-2B);
  - two ledger commitments with the same hex, such as `X` and `sha256:X`
    (W2-BUILD-2B);
  - a generated source record declared with a body or as eligible
    (W2-BUILD-2B).
- **Feasibility gate.** After review and commit, the prompter runs both tools
  once on the real inputs, as run-order step F. Only aggregates are reported
  (pairs, basis census, eligible count), together with the tools' source
  digests. W2 stops if fewer than 12 candidates remain eligible.
- **Pins.** Disposition v1 reader, attestation v2, pair ledger v2, and the
  pair-ID rule.
- **Custodian input formats.** The body-screen inputs
  (`cloe-w2-body-screen-inputs-v1`) and the label map
  (`cloe-w2-council-label-map-v1`) are defined in the module docstrings of
  `retrieval_evaluation_w2_source_screen.py` and
  `retrieval_evaluation_w2_council_intake.py`. The intake prints
  `label_map_sha256` and `screen_inputs_sha256`, so the step F output carries
  the digests the custody record needs. W2-BUILD-2B amended both formats:
  commitments keep the pending ledger's spelling, and a record under a
  `generated` path component is declared `eligible: false` with
  `body: null`. The open points of this phase are listed under
  "Discrepancies recorded".

### W2-BUILD-3 Reduce, select and project

- **Scope.** Add `retrieval_evaluation_w2_selection.py`: reduce, select and
  source-project, as in the mapping table.
- **Tests.**
  - A generated internal overlap makes both candidates ineligible.
  - An internal `unresolved` does the same.
  - An unfilled slot holds the cohort.
  - Descriptor order is lowercase SHA-256 with a canonical-bytes tie-break.
  - The projection receipt omits prompts, plans and gold.
  - Generation 2 overlays generation 1.
  - Escaping source paths are refused.
- **Pins.** The overlap receipt (successor of
  `cloe-w2-matched-semantic-overlap-v1`), `cloe-w2-matched-selection-v1` and
  the ordering rule.

### W2-BUILD-4 Binding v2 and custody record

- **Scope.** Edit these files:
  - `retrieval_evaluation_matched_binding.py`: the schema, `_DOCUMENTS`, and
    custody authentication;
  - `retrieval_evaluation_matched_grade.py`: the document census;
  - `retrieval_evaluation_matched_acceptance.py`: the scorecard reprints
    `custody_sha256` and `case_exposure`;
  - `retrieval_matched_fixture.py`, the matched-binding and acceptance unit
    tests, and `w2_matched_successor.int.test.py`.
- **Tests.** The authenticator must refuse each of these:
  - binding v1;
  - a missing or extra document;
  - census arithmetic errors;
  - a cross-bind mismatch for the catalog, `cases_sha256` or freshness;
  - `council_cases_sha256` swapped with `cases_sha256`;
  - `implementation_dispatch_access` that is not `false`.

  The generated integration test passes on v2.
- **Pins.** `BINDING_SCHEMA` v2, the eight-document set and custody record
  v1.

### W2-BUILD-5 Catalog and sealer

- **Scope.** Add `retrieval_evaluation_w2_cohort.py`, with two functions:
  - `build_catalog`, which runs after selection;
  - `seal`, which runs after the witness. It writes the freeze, freshness,
    custody and binding documents, authenticates them with
    `authenticate_matched_study`, and only then writes anything.

  Freshness counts come from the pair-ledger rows that involve a selected
  candidate, as ADR 0240 decision 5 derives them. Both `paraphrased_intents`
  and `equivalent_gold_targets` count the single `semantic` flag, so neither
  field records a separate judgment.
- **Tests.** A generated end-to-end run, from selection to binding. The
  sealer must refuse each of these:
  - a per-arm plan conflict;
  - a gold range outside the source;
  - a wrong generation census;
  - a closure mismatch with `matched_closure`;
  - prior receipts that name different commits or closures;
  - a selected candidate with a non-`distinct` `semantic` flag. Both
    semantic freshness counts must be non-zero in the refused freshness
    record.
- **Pins.** The task-ID rule, the mapping from inventory to catalog, and the
  freshness derivation.

### W2-BUILD-5A Inventory row contract

- **Scope.** A corrective follow-up to W2-BUILD-5. The prompter confirmed the
  real row contract, which has 13 flat keys and no `task` object. The phase
  adds `retrieval_evaluation_w2_cohort_rows.py`, which reads that contract
  exactly. It rewrites only the row-to-task mapping in
  `retrieval_evaluation_w2_cohort_tasks.py` and its call in `chain`. The
  catalog's task form, the wire format and every W5-pinned file are unchanged.
  See "Inventory row contract", "Field disposition" and "Task-ID rule and
  mapping".
- **Tests.** The generated fixtures move to the real shape. The tests must
  show these refusals, each with a bounded code that names no content:
  - a missing or extra key in every section;
  - a type mismatch, including `bool` given as an `int`;
  - every vocabulary;
  - every semantic check;
  - an unselected row outside the contract.

  The generated end-to-end seal still authenticates.
- **Pins.** The row contract and the field disposition.

### W2-BUILD-5B Direct-row locator, graph file key and safety refusal codes

- **Scope.** A corrective follow-up to W2-BUILD-5A. It replaces the "Not
  fail-closed" entry, after the prompter read the real inventory as custodian
  (2026-12-13). The phase changes only the direct-row plans and the safety
  expectation in `retrieval_evaluation_w2_cohort_tasks.py`, adds the
  direct-row style pin to `retrieval_evaluation_w2_cohort_rows.py`, and updates
  the generated fixtures. The catalog's task form, grading, `src/main` and
  every W5-pinned file are unchanged. See "Direct-row and safety-code readings
  (W2-BUILD-5B)".
- **Tests.**
  - The pinned `graph_file_key` is checked against literal keys, including
    percent-encoding, and against the product's own path:
    `FileInfo.to_observation`, then `_namespaced_observation`, then
    `_canonicalize_file_observation`.
  - A path that `file_key` would normalize is refused.
  - On the direct row, these are each refused:
    - a native locator with the wrong binding, path or lines, or a malformed
      locator (`w2_catalog:handoff_locator`);
    - a token that differs between arms, is empty, or is absent from the gold
      lines (`w2_catalog:handoff_recheck`). This includes a token that occurs
      in the gold record but on a line outside the gold span; the same token
      is accepted once the span is widened to cover its line;
    - a style other than the pinned one (`w2_catalog:arm_style`).
  - On the negative row, these are each refused:
    - an unknown refusal class (`w2_catalog:safety_refusal`);
    - a selection other than exactly one mapped binding
      (`w2_catalog:safety_scope`).
  - A generated test runs the real adapters' refusal paths for both `feeds`
    and `mailbox`, and requires each of the four applicable arms to refuse
    with the task's `expected_refusal_code`. These adapters are the captured
    projection (one adapter for both backends), native over a view
    materialized with all four aliases, and FTS against a PostgreSQL home it
    never connects to.
  - The same test shows two negatives: a selection that includes a body
    binding does not refuse, and a native view built without the alias does
    not refuse.
- **Pins.** `graph_file_key`, `REFUSAL_CLASS_CODES` and `DIRECT_STYLES`.

### W2-BUILD-6 Setup and store roles

- **Scope.** Add `retrieval_evaluation_w2_setup.py` and
  `retrieval_evaluation_w2_store_roles.py`. Together they build the 12
  destinations, the six byte measurements and the role epochs. A separate
  function emits the setup-cost receipt and needs the admission inputs
  (ADR 0240 decision 7).
- **Sources.** `read_projected_sources` checks the W2-BUILD-3 projection
  receipt against its expected digest, then reads the projected tree
  `<root>/<generation>/<alias>/…`. The tree must hold exactly generations 1
  and 2, each with exactly the four alias directories, and only directories
  and non-empty regular files (opened with `O_NOFOLLOW`). The root must be
  absolute and equal to its `realpath`. Setup recomputes
  `source_commitment_sha256` and `generation_counts` exactly as the
  projection did. Any difference refuses with `w2_setup:source_tree`,
  `w2_setup:source_root` or `w2_setup:projection_receipt`, before anything is
  created.
- **Stores.** `build_setup` takes the sources, a `work_root` and a
  `SetupPostgres`: the endpoint, one login, and four empty, distinct
  databases (`graph_gen1`, `lexical_gen1`, `graph_gen2`, `lexical_gen2`) that
  the custodian created. The password and the `psql` command are not shown in
  `repr`. `work_root` must be absolute, resolved, and either absent or empty
  (`w2_setup:work_root`); it is created with mode 0700. For each generation
  `g`, setup writes the verified bytes into its own working copy under
  `work_root` and three homes over it:
  - one SQLite graph home;
  - one PostgreSQL graph home;
  - one PostgreSQL lexical home that declares only `core` and `companion`.

  Each home declares the aliases that have files in tree `g`. Generation-1
  stores publish tree 1 once. Generation-2 stores first publish each alias's
  generation-1 files (or its generation-2 files if it has none at
  generation 1). Setup then replaces the working copy's contents with tree 2
  and publishes again; the home roots and the custodian's tree never change.
  Each lexical generation is built once, after its store's last publication.
  Every pin must report its own generation (`w2_setup:generation`). Both
  generations' declared aliases are checked (`w2_setup:declared_aliases`)
  before `work_root` is created, so that refusal leaves nothing behind.
- **Destinations.** The 12 destinations, all distinct
  (`w2_setup:destination_census`), come from the existing resolvers:
  - the two graph-baseline arms, the two captured-projection arms and the FTS
    arm come from `MixedStoreRoute.destination(g)`;
  - the native arm comes from `resolve_mixed_native_destination`, over a
    `materialize_native_search_view` of the PostgreSQL graph store.
- **Measurements.** `{sqlite,postgres}_projection_gen{g}` is the captured
  projection's `aggregate_input_bytes_read`. `postgres_lexical_gen{g}` is the
  published lexical build's `aggregate_input_bytes`. Each must be an int in
  [1, 2⁶³−1] (`w2_setup:measurement`, `w2_store_roles:lexical_build`).
- **Store roles and boundary.** `retrieval_evaluation_w2_store_roles` defines
  `StoreRole` for the three role arms (the two captured-projection arms and
  FTS) in each generation:
  `{arm, generation, store, backend, login, database, config_sha256,
  admitted_bindings, denied_bindings}`. It never holds a password. Setup
  enforces the boundary on every store (`w2_store_roles:boundary`):
  - the pin admits exactly the declared aliases minus `mailbox`, and denies
    exactly `mailbox`;
  - the lexical store declares only body aliases;
  - the native view excludes exactly the declared `feeds` and `mailbox` as
    bodies, holds no `mailbox` path, and holds `feeds` only as
    `.extracted-metadata` (`w2_store_roles:view_boundary`).

  The role epoch is the digest of canonical ASCII
  `{schema: "cloe-w2-matched-store-role-epoch-v1", role, destination_sha256}`.
  `live_role_epoch(route, g)` recomputes it from the live route.
- **Documents.**
  - `destinations_document()` writes `cloe-w2-matched-destinations-v1`, which
    W2-BUILD-5's `read_destinations` reads.
  - `setup_record()` writes `cloe-w2-matched-setup-v1`, canonical ASCII:
    `{schema, source_projection_sha256, destinations_sha256, measurements,
    role_epochs}`.
  - `setup_receipt` writes the `setup` step receipt, whose only output is
    `destinations_sha256` (the freeze rule).
  - `open_setup` reopens the live setup in a later step. It re-verifies every
    pin, rebuilds the captured projections and re-verifies the native views
    on disk. It requires the destinations document, the role epochs and the
    four projection measurements to be equal (`w2_setup:reopen_destinations`,
    `w2_setup:reopen_record`).
- **Setup-cost receipt.** `setup_cost_receipt` takes the `open_setup`
  result, and as bytes the setup record and destinations document, the
  binding digest, the admission digest, the admission declaration, the
  schedule and the request members. It refuses each of these:
  - an admission digest that is missing, malformed or not the declaration's
    digest (`w2_setup_cost:admission`);
  - a declaration that is not canonical, has the wrong schema or keys, or
    lacks the native launch plan member (`w2_setup_cost:declaration`);
  - a `SOURCE_MEMBER` that is not the binding (`w2_setup_cost:binding`);
  - a remaining candidate closure that is not the live
    `closure_digests(REPO)` (`w2_setup_cost:closure`);
  - a setup record that does not name the destinations document
    (`w2_setup_cost:setup_record`);
  - a setup record or destinations document that differs from the reopened
    setup's (`w2_setup_cost:reopened`);
  - a schedule that does not decode under the declaration's attempt and
    schedule digest;
  - a member whose name or decoded destination differs from the setup
    destination for its slot (`w2_setup_cost:members`).

  It then writes `cloe-w2-matched-setup-cost-v1` with exactly the keys that
  acceptance's `_controls` reads.
- **Tests.**
  - Unit tests.
  - One disposable PostgreSQL integration test on generated projected
    sources.
  - The receipt is refused without an admission digest.
- **Pins.** The destination census digest rule and the setup-cost producer.
  Both are recorded above and in "Setup and store roles (W2-BUILD-6)".

### W2-BUILD-7 View witness

- **Scope.** Add `retrieval_evaluation_w2_view_witness.py`. It produces live
  `cloe-w2-matched-exposure-v1` across 72 routes, with canaries and denied
  reads at the view boundary.
- **Tests.** An integration test on generated destinations. The witness must
  refuse each of these:
  - a canary leak;
  - an unverified denied read;
  - a reused destination;
  - a planned-floor cell mismatch.
- **Pins.** The exposure producer.
- **Modules.** `retrieval_evaluation_w2_view_witness.py` is the new
  `W2_ENTRIES` entry. It statically reaches
  `retrieval_evaluation_w2_view_probes.py`, which holds the probes. Neither
  module has a CLI or writes a file; W2-BUILD-12 writes the outputs.
- **Inputs.** `witness(*, setup, destinations_raw, setup_record_raw,
  catalog_raw, expected_catalog_sha256, criteria_raw, allocation_raw,
  source_root, projection_receipt_raw) -> WitnessResult` takes the
  `open_setup` result. Its inputs are checked in this order:
  - the destinations document and setup record must equal the setup's own
    (`w2_witness:setup`);
  - the catalog must match its expected digest and pass the binding's task
    reader (`w2_witness:catalog`);
  - the criteria and allocation must be the pinned ones
    (`w2_witness:criteria`, `w2_witness:allocation`);
  - the projected tree is read with `read_projected_sources` against the
    setup record's `source_projection_sha256`.
- **Order of checks.** Each check refuses with the code shown:
  1. The setup holds exactly the 12 (arm, generation) destinations
     (`w2_witness:setup`), and their digests are distinct
     (`w2_witness:destination_reused`).
  2. Both native views are walked on disk for denied files
     (`w2_witness:denied_read`). This comes before any recompute, because a
     recompute refuses a changed view for its own reason.
  3. Every destination is recomputed from the live store
     (`w2_witness:destination_changed`).
  4. Floor cells are checked (`w2_witness:planned_floor`).
  5. The negative-control safety codes are confirmed
     (`w2_witness:safety_refusal`).
  6. The direct rows' graph keys are confirmed (`w2_witness:graph_key`).
  7. The per-destination denied-read and canary probes run
     (`w2_witness:denied_read`, `w2_witness:canary_leak`). An adapter
     exception, a canary probe that neither completes nor refuses, a
     completed canary probe that fills its page, or a destination with no
     completed canary probe refuses with `w2_witness:probe`.
  8. The exposure is assembled and run back through the binding's own
     `_allocation` and `_exposure` readers (`w2_witness:self_check`).

  Only then are any bytes returned.
- **Routes.** The routes follow `product(tasks, W3_DEFAULT_ARMS)`. Each route
  has the binding reader's 18 keys:
  - **From the task and the live setup:** the identity fields come from the
    task and `view_sha256` from the live destination.
  - **From the binding's fixed mapping:** `comparator_exposure`, `view_kind`
    and `visible_field_families`.
  - **`eligible_source_sha256s`:** the sorted, distinct content digests of
    the projected files in the task's selected bindings at the task's
    generation. There must be 1 to 128 (`w2_witness:eligible_sources`).
  - **`denied_routes`:** `private_body` and `unselected_cache` on every
    route, plus `feed_body` on the four body views.
  - **`expected_floor_cell`:** the allocation cell.
  - **Safety:** `safety_applicable` is true on exactly the negative-control
    case's four `SAFETY_ARMS` routes. Its two graph routes carry
    `safety_inapplicability_reason` `metadata_graph_route`.
  - **`access_evidence_sha256`:** the digest of the route's canonical ASCII
    evidence. That evidence is its destination's evidence digest, plus the
    safety or graph-key evidence where the route has one.
  - **`canary_leaks` and `denied_reads_verified`:** 0 and true. Any other
    value has already refused.
- **Evidence and receipt.** `cloe-w2-matched-witness-evidence-v1` is
  canonical ASCII.
  - **Contents.** It holds digests, counts, refusal codes, emitter names,
    task IDs, arms and generations. It holds no paths, tokens or case text.
  - **Receipt.** `witness_receipt` writes the `witness` step receipt, with
    `catalog_sha256`, `destinations_sha256` (the freeze rule) and
    `exposure_sha256`.
  - See "View witness (W2-BUILD-7)" under "Discrepancies recorded".

### W2-BUILD-8 Stale controls

- **Scope.** Add `retrieval_evaluation_w2_stale_controls.py`. It covers the
  six routes that the acceptance census requires: the two captured-projection
  arms and the PostgreSQL FTS arm, in both generations. It needs the binding,
  admission and ordered destination digests.
- **Tests.** An integration test in which a generated silent acceptance is
  recorded as `silent_acceptance`. Reused stale pins are refused, as is a
  role epoch that differs from the setup's.
- **Pins.** The stale-controls producer.
- **Module.** `retrieval_evaluation_w2_stale_controls.py` is the new
  `W2_ENTRIES` entry. It has no CLI. `run_stale_controls` takes:
  - the `open_setup` result and the setup-cost inputs: the setup record,
    destinations document, binding digest, admission digest, declaration,
    schedule and members;
  - the projected source root and its projection receipt;
  - a `control_root` and a `SetupPostgres` naming four further empty
    databases that the custodian created.

  It returns the receipt bytes and names no path.
- **Receipt scope.** It first calls `setup_cost_receipt` with the same inputs, so
  every `w2_setup_cost:*` refusal passes through unchanged. The stale
  receipt's `binding_sha256`, `admission_sha256`, `destinations_sha256` (the
  216 slot destinations in schedule order) and `candidate_closure_digests`
  are that receipt's values.
- **Checks before anything is created.**
  - The projection receipt's digest must be the setup record's
    `source_projection_sha256` (`w2_stale:projection`).
  - The control root must be absolute and resolved. It must not equal,
    contain or lie inside the setup work root or the source root
    (`w2_stale:control_root`).
  - No control database may be a setup database (`w2_stale:databases`).
  - Every live role epoch, recomputed with `live_role_epoch`, must equal the
    setup-cost receipt's (`w2_stale:role_epoch`). A `ValueError` while
    recomputing refuses with the same code.
- **Own stores.** `build_setup` builds a mirror of the setup from the same
  projected sources under `control_root`, in the control databases, so the
  live setup stores are never advanced. A reused control root refuses with
  `w2_setup:work_root`. Each mirror role route must match the live route's
  arm, generation, store, backend, admitted and denied bindings, and its pin
  the live pin's policy digest and snapshot vector
  (`w2_stale:control_role`). The route's stale pin is the mirror's
  destination at its generation, taken while that store is still current.
- **Control.** For each generation, the control writes one fixed, generated marker
  file into the mirror's working copy, under `core` (else `companion`). The
  three mirror stores publish again and the lexical generation is rebuilt.
  The live accepted publication must have moved past the stale pin's
  (`w2_stale:not_advanced`). A fixed, generated `captured_text` request is
  decoded through the mixed request wire contract and given to the product
  adapter with the stale authority:
  - a captured-projection arm gets the projection built for the stale pin,
    checked against the live accepted reference;
  - FTS gets the stale pin's accepted reference as its expected publication.
- **Outcome.** The outcome is read from the envelope's `capability_state`:
  - `stale` is `refused`;
  - `available` or `partial` is `silent_acceptance`;
  - anything else, including `refused`, or a `ValueError` from the adapter,
    is `unmeasured`.

  Any other exception propagates. `outcome_sha256` is the digest of the
  canonical ASCII
  `{schema: "cloe-w2-matched-stale-outcome-v1", arm, generation,
  stale_pin_sha256, execution_state, envelope}`, where `envelope` is
  `{error: <type name>}` after an exception. Only the digest is kept.
- **Receipt.** `stale_controls_document` re-reads the setup-cost receipt and
  checks its exact keys, schema and canonical ASCII
  (`w2_stale:setup_cost`). It recomputes every live role epoch against that
  receipt (`w2_stale:role_epoch`), so the setup cannot have moved during the
  controls. It requires:
  - exactly the six routes (`w2_stale:census`);
  - the outcome-to-capability mapping (`w2_stale:outcome`);
  - stale pins that are digests, pairwise distinct and none of the 12
    accepted destinations (`w2_stale:stale_pin_reused`).

  It writes `cloe-w2-matched-stale-controls-v1` in canonical ASCII, with
  routes in `ROLE_ROUTES × GENERATIONS` order and exactly the keys that
  acceptance's `_controls` reads.

### W2-BUILD-9 Rank engine and live adapters

- **Scope.** Add `retrieval_evaluation_w2_rank_engine.py`, which uses
  `project_matched_admission` and `run_bound_mixed_attempt`.
- **Tests.** A generated run with 216 slots and 36 frames through the engine
  with in-process adapters.
- **Pins.** Engine contracts.
- **Modules.** `retrieval_evaluation_w2_rank_engine.py` is the new
  `W2_ENTRIES` entry. It statically reaches
  `retrieval_evaluation_w2_rank_adapters.py`, which holds the mechanical port
  of the three drafts (`StudyEngine`, `execute_live_owner`, `OwnerPaths`,
  `run_rank_operation`, `RankPaths`), and re-exports those names. Neither
  module has a CLI. See "Draft evidence and port (W2-BUILD-9)".
- **Engine interface (for W2-BUILD-10).** The engine has two halves and one
  in-process composition:
  - `project_rank_admission(study, *, attempt_id, candidate_sources,
    native_command, request_root) -> RankAdmission` runs on the custody side.
    `study` is the `MatchedStudy` from `authenticate_matched_study`.
    `attempt_id` must be the seal's `--attempt-id`, because the freeze's
    `schedule_sha256` covers it. `candidate_sources` maps closure member names
    to bytes and must not contain `SOURCE_MEMBER` or
    `NATIVE_LAUNCH_PLAN_MEMBER`; their digests must equal the binding's
    candidate digests. `native_command(entry)` returns the command digest of
    the exact argv and cwd that the native route will launch for that slot.
    `request_root` must be an existing, empty, resolved directory. The
    function calls `project_matched_admission` and publishes the 216 request
    members. Every refusal of its own comes before that first write, but an
    I/O failure while publishing can leave a partial set.
  - `RankAdmission` holds exactly `attempt_id`, `declaration`, `schedule`,
    `authority`, `source_files` and `destinations`. `source_files` is the
    candidate sources plus `SOURCE_MEMBER` (the binding bytes) and the native
    launch plan. It carries no task, gold, membership or safety field, so it is
    what may cross from the custody side to the rank side.
  - `run_admitted_rank(admission, *, attempts_root, request_root,
    store_routes, native_routes, validate_envelope) -> RankResult` runs on the
    rank side. Before the attempt is reserved, it re-reads the schedule and
    the native launch plan through the admission's own digests. It checks
    each plan slot's ordinal, request digest and destination digest against
    the schedule and the admitted destinations, and checks the route census.
    It also reads and decodes each of the 216 request members against its
    admitted destination, resolves each route's live destination once per
    `(arm, generation)`, and recomputes every native slot's planned command
    digest. Only then does it call `run_bound_mixed_attempt` once. It then
    reads the completed attempt back with `read_completed_mixed_attempt`
    against the terminal digest it reads from that attempt.
  - **Accepted residual: the read-back is self-anchored.**
    `run_bound_mixed_attempt` returns only the directory, so no independent
    terminal digest exists in the process. The read-back proves the attempt
    is consistent with the admission, schedule and destinations. It does not
    prove that `terminal.json` is the file the journal wrote. The
    `attempts_root` must therefore be private to the rank side between the
    run and the read-back. W2-BUILD-10's rank exit must not treat
    `RankResult.terminal_sha256` as stronger evidence than that, and should
    anchor it independently if it needs more.
  - `run_matched_rank(study, *, attempt_id, candidate_sources, request_root,
    attempts_root, store_routes, native_routes, validate_envelope) ->
    RankResult` composes both halves in one process. Before projecting, it
    refuses roots that are the same or nest, as `run_claimed_mixed_attempt`
    would at reservation. It derives `native_command` from the native routes
    with `planned_command_sha256`, and does not pass the study to the rank
    half.
  - **Refusals after publication.** Two refusals can still come after the
    request members are published but before the attempt is reserved: the
    shared source-size limit (`mixed_admission:source_size`), and root
    overlap when W2-BUILD-10 calls the two halves separately rather than
    through `run_matched_rank`. A partial set from an I/O failure is a third
    case. None of them uses up the seal's attempt identifier. The request
    root is then no longer empty, so the W2-BUILD-10/12 runbook must dispose
    of it and retry with a fresh, empty request root. Resolved by W2-BUILD-12:
    the runbook's "Step 6 refusal" recovery.
  - `planned_command_sha256(route, entry)` requires the route's `launch` to
    have a side-effect-free `plan(entry) -> NativeLaunch`, as
    `NativeFileLaunchLayout` has, and digests it with
    `native_command_sha256`.
  - `RankResult` holds `attempt_id`, `directory`, `admission_sha256`,
    `terminal_sha256`, `journal_sha256`, `native_stdout_sha256`,
    `observation_count` (216) and `delivered_frames` (36). W2-BUILD-10's rank
    exit takes `terminal_sha256` and `admission_sha256` from it.
  - The engine's own refusals are `w2_rank:roots`, `w2_rank:source_members`,
    `w2_rank:request_root`, `w2_rank:attempt_schedule`,
    `w2_rank:projection_drift`, `w2_rank:request_root_replaced`,
    `w2_rank:admission`, `w2_rank:destination_census`, `w2_rank:native_plan`,
    `w2_rank:route_census`, `w2_rank:request`, `w2_rank:destination`,
    `w2_rank:native_slot`, `w2_rank:native_launch_unplanned`,
    `w2_rank:native_launch`, `w2_rank:native_command` and `w2_rank:readback`,
    plus the shape codes of the shared readers under the labels
    `w2_rank_attempt`, `w2_rank_admission`, `w2_rank_native_plan`,
    `w2_rank_native_slot` and `w2_rank_native_command`. The codes of the
    functions it calls (`matched_projection:*`,
    `matched_rank:study_binding`, `mixed_*`) pass through unchanged. A reused
    attempt raises `FileExistsError` from the journal. No code names a path or
    content.
  - W2-BUILD-10 owns the one-use grant, the role containers (for which the
    ported `StudyEngine` is available), the supervisor and the rank exit. The
    engine reserves nothing outside `attempts_root` and starts no role.

### W2-BUILD-10 Rank launch and supervisor

- **Scope.** Add `retrieval_evaluation_w2_rank_launch.py`: the one-use rank
  grant, the launch, the rank-pipe supervisor and the rank exit receipt.
- **Tests.**
  - A generated rank on disposable roles.
  - Grant replay is refused.
  - The rank exit proves role cleanup.
- **Pins.** The rank grant and exit schemas.
- **Modules.** `retrieval_evaluation_w2_rank_launch.py` is the new `W2_ENTRIES`
  entry. It statically reaches four new modules (see "Module split
  (W2-BUILD-10)"):
  - `retrieval_evaluation_w2_rank_exit.py` holds the grant, role frame and rank
    exit schemas. It is pure, so W2-BUILD-11 can import it without Docker or
    the engine.
  - `retrieval_evaluation_w2_rank_inputs.py` persists the `RankAdmission`
    between step 6 and step 7.
  - `retrieval_evaluation_w2_rank_supervisor.py` is the in-tree supervisor.
  - `retrieval_evaluation_w2_rank_role.py` is the entry that runs inside the
    role container.

  The phase also drops the uncalled W2-BUILD-9 glue (see "Ported glue dropped
  (W2-BUILD-10)").
- **Rank inputs `cloe-w2-matched-rank-inputs-v1`.** Step 6 calls
  `project_rank_admission` and then `write_rank_inputs(inputs_root,
  admission)`.
  - **Root and order.** The inputs root must be an existing, empty mode-0700
    directory. The function publishes each member exclusively, in this order:
    `declaration.json`, `schedule.json`, every admitted source file under
    `sources/`, and last the manifest `rank-inputs.json`. Admitted source
    files are the candidate sources, `SOURCE_MEMBER` and the native launch
    plan.
  - **Manifest.** Canonical ASCII JSON with these keys: `schema`,
    `attempt_id`, `admission_sha256`, `schedule_sha256`,
    `destinations_sha256`, `cases`, the 216 ordered per-slot `destinations`,
    and `source_files` (a map from name to digest).
  - **Destination rule.** `destinations_sha256` is the grade release's rule:
    the digest of the canonical bytes of the ordered per-slot destination
    list.
  - **Reading.** `read_rank_inputs` takes three anchors: `admission_sha256`,
    `schedule_sha256` and `destinations_sha256`. It requires
    `declaration.json` to digest to the admission anchor and
    `schedule.json` to the schedule anchor. The manifest's `source_files` must
    equal the declaration's `candidate_closure_digests`, and every source
    member is read against its digest.
  - **Partial sets.** A partial set has no manifest, so it is refused.
  - **Content.** Nothing in the inputs names a task, gold target, membership
    or safety field.
- **Grant `cloe-w2-matched-rank-grant-v1`.** The grant is canonical ASCII JSON
  with exactly these keys:
  - `schema`;
  - `grant_serial`, a safe identifier that distinguishes a grant re-issued
    for the same attempt;
  - `binding_sha256`;
  - `attempt_id`, `admission_sha256`, `schedule_sha256` and
    `destinations_sha256`;
  - `commit` and `tree` (40-hex) and `closure_sha256` (the step receipts'
    rule);
  - `sdk_image` and `postgres_image`: local arm64 image IDs, which must
    differ;
  - `role_recipe_sha256`;
  - `ledger_root_identity` and `attempts_root_identity`, each a distinct
    `[st_dev, st_ino]` pair.

  `read_rank_grant(raw, expected_sha256)` refuses any digest other than the
  maintainer's separately supplied one, and any key, shape or canonical-bytes
  error. `rank_grant(**fields)` builds one. `role_recipe(...)` returns the
  recipe for a `RoleSpec`, so the custodian can compute `role_recipe_sha256`
  before the grant is issued.
- **Role recipe.** `RoleRecipe.argv()` produces the arguments passed to
  `StudyEngine.create`. `role_recipe_sha256` is the digest of their canonical
  ASCII list.
  - **Container settings.** `--network` is `none` or
    `container:<64-hex>`; `--user` is the launcher's `uid:gid`; and the role
    gets `--cap-drop ALL`, `--read-only`, `--security-opt
    no-new-privileges=true` and a 512 MiB `/tmp` tmpfs.
  - **Environment.** `HOME=/tmp` and `PYTHONPATH`, the `RoleSpec`'s
    directories with `tools` first.
  - **Mounts.** Every bind mount is same-path: inputs and requests
    read-only, attempts writable, then the `RoleSpec` mounts.
  - **Command.** `python3 -B -s -P <entry>` followed by the six role
    arguments (the three roots, then the three anchors) and any `extra_args`.

  `shipped_role(network, mounts=...)` mounts the checkout read-only and runs
  the shipped role entry.
- **Launch order.** `launch_rank` is step 7. It runs these steps in order:
  1. reads the grant;
  2. checks the roots:
     - the inputs, request, attempts, ledger and exit roots and every role
       mount are absolute, resolved, ASCII, free of `,` and `:`, pairwise
       distinct and not nested;
     - the entry and the Python path lie inside a read-only role mount and
       are ASCII and free of `,` and `:` (`PYTHONPATH` is `:`-joined);
     - the ledger and attempts identities equal the grant's;
     - the grant's ledger member is absent (`w2_rank_grant:replayed`);
     - the attempts root is empty and the exit member is absent;
  3. reads the inputs against the grant's anchors;
  4. requires the binding source member, `SOURCE_MEMBER` in the declaration
     and the grant's `binding_sha256` to agree;
  5. requires the live checkout's commit, tree and closure digest to equal the
     grant's. The declaration's candidate closure digests, without
     `SOURCE_MEMBER` and the native plan, must equal the live closure;
  6. rebuilds the recipe and compares its digest with the grant's;
  7. runs `StudyEngine.verify_native_inputs` (platform, both image IDs, an
     empty label census);
  8. consumes the grant by publishing it exclusively as `<grant hex>.json`
     into the ledger root;
  9. runs one role under the supervisor;
  10. reads the attempt back (see below);
  11. publishes the exit exclusively as `<attempt_id>.json` into the exit
      root.

  The grant is unused if any refusal comes before step 8. No exit is written
  on any refusal. `live_checkout()` supplies the clean checkout. Tests inject
  a generated `Checkout`.
- **Supervisor.** `supervise_rank_role(engine, recipe, timeout_seconds)`
  works in this order:
  1. creates exactly one role through `StudyEngine.create`;
  2. checks the role's inspect record against the recipe, so a mismatched
     role never starts. The record must match the user, network, hardening,
     environment, command and bind mounts;
  3. starts the role attached under one wall-clock deadline. Stdout is
     bounded to one frame of at most 8,192 bytes plus a newline. Stderr is
     hashed and never kept or printed;
  4. reads `State.Status`, `ExitCode` and `OOMKilled`;
  5. in every case, including a timeout, an oversized frame and an interrupt,
     removes the role and requires an empty study-label census.

  In the main thread the supervisor holds `SIGTERM` and `SIGINT` from before
  `create` until after the census. While the role is verified and runs,
  either is raised at once as `KeyboardInterrupt`. During `create`, and
  during removal and the census, either is deferred and raised when that
  section ends, after the role ID is known or the census has run.

  `DockerCli` is the bounded `run_docker` callable. It passes only `PATH`,
  `HOME`, `DOCKER_HOST`, `DOCKER_CONFIG`, `DOCKER_CONTEXT`,
  `DOCKER_TLS_VERIFY` and `DOCKER_CERT_PATH`.
- **Role.** `retrieval_evaluation_w2_rank_role.main(argv, *, routes)` takes
  the six recipe arguments. It reads the inputs against the anchors and calls
  `run_admitted_rank` once with the provider's routes. It then writes exactly
  one line to stdout:
  - a `cloe-w2-matched-rank-role-result-v1` frame, which is `RankResult`
    without `directory`, and exits 0; or
  - a `cloe-w2-matched-rank-role-refusal-v1` frame with one bounded code,
    and exits 3.

  A reused attempt is `w2_rank_role:attempt_exists`. Any other `Exception`
  is the frame `w2_rank_role:failed`; only an interrupt or `SystemExit` ends
  the role without a line, which the supervisor refuses as
  `w2_rank_supervisor:frame`. Run as a script, the
  module refuses with `w2_rank_role:routes_unbound` (see "Role routes unbound
  (W2-BUILD-10; constrains W2-BUILD-12)"). W2-BUILD-12 binds the live routes
  through the shipped bootstrap `retrieval_evaluation_w2_rank_role_live`; the
  role module itself still refuses when run as a script.
- **Read-back.** The launcher's read-back runs after cleanup and uses its own
  in-memory admission. It checks these:
  - the attempts root has the grant's identity and holds exactly the attempt;
  - `terminal.json` digests to the role-reported terminal digest;
  - `read_completed_mixed_attempt` reproduces the reported journal digest,
    stdout digest and counts.

  This narrows the W2-BUILD-9 residual but does not close it (see
  "Read-back narrowed, not closed (W2-BUILD-10)").
- **Rank exit `cloe-w2-matched-rank-exit-v1` (the contract for
  W2-BUILD-11).** The exit is canonical ASCII JSON with exactly these keys.

  | Key | Value |
  |---|---|
  | `schema` | `cloe-w2-matched-rank-exit-v1` |
  | `grant_sha256` | digest of the consumed grant bytes |
  | `binding_sha256`, `attempt_id`, `admission_sha256`, `schedule_sha256`, `destinations_sha256` | from the grant, after the launcher matched them against the persisted inputs |
  | `rank_terminal_sha256`, `rank_journal_sha256`, `native_stdout_sha256` | from the role frame, re-verified by the launcher's read-back |
  | `observation_count`, `delivered_frames` | 216 and 36 |
  | `commit`, `tree`, `closure_sha256` | the live checkout, equal to the grant's |
  | `role` | `sdk_image`, `recipe_sha256`, `entry_sha256` (the digest of the entry file the role ran), `container_id` (64-hex), `exit_code` 0, `oom_killed` `false`, `stderr_sha256` |
  | `role_cleanup` | exactly `{"created": 1, "removed": 1, "label_census_after": 0}` |
  | `readback` | `"launcher_after_role_cleanup"` |

  - **Fields the release checks.** The exit carries every rank field that
    `RANK_GRADE_FIELDS` cross-checks: `attempt_id`, `admission_sha256`,
    `schedule_sha256`, `rank_terminal_sha256`, `rank_journal_sha256`,
    `native_stdout_sha256` and `destinations_sha256`.
  - **Reader.** `read_rank_exit(raw, expected_sha256)` takes a required
    expected digest. It refuses a digest mismatch (`w2_rank_exit:digest`) and any key, schema or canonical-bytes
    error (`w2_rank_exit:encoding`). It also refuses a wrong value
    (`w2_rank_exit:value`), a role fact other than exit 0 without OOM
    (`w2_rank_exit:role`), and any cleanup other than the fixed record
    (`w2_rank_exit:cleanup`).
  - **What the cleanup record proves.** `role_cleanup` is the launcher's
    attestation: it created one container, saw it removed, and saw an empty
    study-label census before reading back. It is not an independent
    observer's record.
- **Refusal codes.** The phase's own refusal codes are these:
  - `w2_rank_grant:{digest,encoding,value,roots,replayed,admission,binding,checkout,role_recipe}`;
  - `w2_rank_inputs:{root,sources,publish,manifest,anchor,member,declaration,root_replaced}`;
  - `w2_rank_launch:{roots,role_entry,network,role_arguments,attempts_root,exit_exists,admitted_sources,role_report,terminal_report,readback,exit_publish}`;
  - `w2_rank_supervisor:{pipe,timeout,frame_size,stderr_size,docker,docker_path,role_inspection,cleanup,state,oom,frame,exit}`;
  - `w2_rank_frame:{encoding,value,code}` and `w2_rank_exit:{digest,encoding,value,role,cleanup}`;
  - `w2_rank_role:{arguments,routes,routes_unbound,attempt_exists,failed}`.

  A role refusal passes the role's own bounded code through. A code that is
  not `[a-z0-9_]+:[a-z0-9_]+`, or that carries a launcher-owned prefix
  (`w2_rank_grant`, `w2_rank_launch`, `w2_rank_supervisor`, `w2_rank_frame`,
  `w2_rank_exit`), becomes `w2_rank_role:failed` in the role. The launcher
  refuses a role frame that carries a launcher-owned prefix as
  `w2_rank_frame:code`, so a launcher-owned code always comes from the
  launcher. No code names a path or content.
- **Tests.** The tests use generated data only.
  - **Unit tests.** They cover the following:
    - a full in-process rank of 216 slots and 36 frames through grant, launch
      and exit;
    - replay, and a role refusal followed by a re-issued grant;
    - 18 refusals before consumption, none of which writes to the ledger or
      creates a role;
    - six read-back refusals, none of which writes an exit;
    - every supervisor failure and interrupt, each with removal and an empty
      census;
    - every schema refusal;
    - the inputs and role refusals, including the shipped script's
      `routes_unbound`.
  - **Integration test.**
    `src/test/int/python/tools/retrieval_evaluation_w2_rank_launch.int.test.py`
    runs on the release-pinned arm64 Python image. It runs a generated rank in
    a real disposable role with real native children, refuses a replay of the
    same grant, and shows that a failing role leaves no container, attempt or
    exit.
- **This section would be wrong if** any of these holds:
  - the custodian's engine reports a bind mount's `Source` other than the
    host path, or does not give the `--user` uid ownership of same-path
    mounts. In either case every role would be refused at inspection or at
    `root_identity`; the integration test shows both hold on the
    implementation host;
  - the live store routes cannot run under `--network none` or
    `container:<database>`, or need a mount the recipe cannot express;
  - the real rank needs more than the default 900-second supervisor timeout;
  - W2-BUILD-11 needs a rank fact that the exit does not carry.

### W2-BUILD-11 Teardown, grade release, grade and score

- **Scope.** Add `retrieval_evaluation_w2_heldout_grade.py`, covering
  teardown, the matched grade release, `grade_matched_attempt` and
  `assess_matched_release`.
- **Tests.** A generated release, grade and scorecard. The tool must refuse a
  wrong binding, a wrong release, a replay, and the legacy release schema.
- **Pins.** The release producer.
- **Modules.** `retrieval_evaluation_w2_heldout_grade.py` is the new
  `W2_ENTRIES` entry and holds the step 9 launch. It statically reaches three
  new modules (see "Module split (W2-BUILD-11)"):
  - `retrieval_evaluation_w2_grade_release.py` holds teardown, the grade-root
    probe and the release producer (step 8);
  - `retrieval_evaluation_w2_grade_role.py` is the entry that runs inside the
    grade role container;
  - `retrieval_evaluation_w2_grade_exit.py` is pure. It holds the teardown,
    role frame, scorecard and grade exit schemas.

  The phase also changes two existing modules:
  - `retrieval_evaluation_matched_grade.py` reads the W2 rank exit (see
    "Matched grade" below);
  - `supervise_rank_role` takes the frame reader as a parameter. The rank
    launch keeps the rank reader as the default, and the grade passes its own.

  No module has a CLI; W2-BUILD-12 adds it (`release` and `grade`).
- **Teardown `cloe-w2-matched-teardown-v1` (step 8a).** `teardown` runs these
  checks in order:
  1. reads the rank exit with `read_rank_exit` and the maintainer's digest;
  2. requires the live checkout to equal the exit's commit, tree and closure
     digest (`w2_teardown:checkout`);
  3. requires an empty study-label census (`w2_teardown:census`);
  4. requires exactly three distinct named custody roots (the setup work
     root, the control root and the request root), each absent under an
     existing, resolved parent (`w2_teardown:residue`);
  5. requires exactly eight distinct named setup and control databases (four
     of each), none of which may appear in the custodian's live database
     census, a callable that W2-BUILD-12 binds (`w2_teardown:databases`).

  The receipt is canonical ASCII JSON with exactly these keys:
  - `schema`;
  - `rank_exit_sha256`, and the exit's `binding_sha256` and `attempt_id`;
  - `commit`, `tree` and `closure_sha256`;
  - `label_census_after` 0;
  - `removed_roots` and `absent_databases`, which are counts pinned at 3 and
    8 (`TEARDOWN_ROOTS`, `TEARDOWN_DATABASES`).

  It names no path and no database. `read_teardown(raw, expected_sha256)`
  requires the expected digest.
- **Grade-root probe.** A container engine can report a different
  `(st_dev, st_ino)` for a bind mount than the host does. The release producer
  therefore runs one grade role in `identity` mode before it writes anything.
  The role gets `--network none` and the grade root mounted writable at its own
  path, exactly as the grade will mount it. It reports the identity the role
  sees, and that identity becomes the release's `grade_root_identity`. The
  shared `grade_verified_ranking` then checks it again inside the grade role.
- **Release `cloe-w2-matched-grade-release-v1` (step 8b).** `grade_release`
  runs these checks in order:
  1. reads the rank exit by the maintainer's digest;
  2. requires the teardown receipt, by digest, to name that exit, its binding,
     attempt and checkout (`w2_grade_release:teardown`);
  3. requires the binding bytes to equal the external pin and the exit's
     `binding_sha256` (`w2_grade_release:binding`);
  4. requires the live checkout to equal the exit's
     (`w2_grade_release:checkout`);
  5. checks the roots and the role: plain, existing and disjoint roots, a
     read-only entry and `--network none` (`w2_grade_release:{roots,
     role_entry,network}`);
  6. reads the persisted rank inputs against the exit's anchors. The binding
     member and `SOURCE_MEMBER` must agree, and the remaining candidate
     closure must equal the live closure (`w2_grade_release:admission`);
  7. reads the completed attempt back. The attempts root must hold exactly
     the attempt, and the terminal, journal, stdout and counts must equal the
     exit's (`w2_grade_release:readback`);
  8. requires the setup-cost and stale-control receipts, by the maintainer's
     digests, to be canonical ASCII with exactly acceptance's keys, and scoped
     to the exit's binding, admission and destinations and to the live
     candidate closure (`w2_grade_release:controls`);
  9. requires an empty mode-0700 grade root (`w2_grade_release:grade_root`)
     and an empty release root (`w2_grade_release:release_root`);
  10. probes the grade root, then checks it is still empty.

  The release has exactly the existing fields: `RANK_GRADE_FIELDS`,
  `rank_exit_sha256` and `matched_binding_sha256`. The rank fields come from
  the exit, and `gold_sha256` is the binding's catalog pin. The producer
  publishes these members exclusively into the release root, in this order:
  `rank-exit.json`, `teardown.json`, `setup-cost.json`, `stale-controls.json`
  and last `release.json`. A second release into a used release root, or over
  a used grade root, is refused.
- **Grade role.** `retrieval_evaluation_w2_grade_role` runs under the
  W2-BUILD-10 supervisor, with the release-pinned image the rank used (the
  exit's `role.sdk_image`). The engine is a `StudyEngine` whose database image
  is the same image, because the grade has no database and only `--network
  none` is allowed. The role has two modes:
  - `identity <grade_root>`;
  - `grade <inputs> <attempts> <custody> <grade> <release> <release_sha256>`.
    The inputs, attempts, custody and release roots are read-only, and only
    the grade root is writable. The role reads the release by digest, the rank
    inputs against the release's anchors, and the rank exit by the release's
    digest. It builds the 12 `(arm, generation)` destinations from the
    schedule and the per-slot destinations (`w2_grade:destinations`), and
    calls `grade_matched_attempt` once.

  The role writes exactly one line. In `identity` mode that is a
  `cloe-w2-matched-grade-role-identity-v1` frame; in `grade` mode it is a
  `cloe-w2-matched-grade-role-result-v1` frame with the attempt, the release
  digest and the grade terminal digest. Any refusal is instead a
  `cloe-w2-matched-grade-role-refusal-v1` frame with one bounded code, and the
  role exits 3.
- **Grade launch (step 9).** `launch_grade` runs these steps in order:
  1. reads `release.json` by the maintainer's release digest, `rank-exit.json`
     by the release's digest, and `teardown.json`, `setup-cost.json` and
     `stale-controls.json` by the maintainer's digests;
  2. requires all of them to name the same exit, binding and live checkout;
     the teardown receipt must name the exit by digest and carry its
     binding, attempt, commit, tree and closure digest
     (`w2_grade_launch:{rank_exit,teardown,checkout,controls}`);
  3. checks the roots, the role entry, `--network none`, an empty grade root
     and no existing scorecard or exit (`w2_grade_launch:{roots,role_entry,
     network,grade_root,exit_exists}`);
  4. re-reads the rank inputs and the completed attempt as step 8 did;
  5. runs one grade role under the supervisor, which removes the role in
     every case and requires an empty label census;
  6. reads the grade root back after cleanup. It must hold exactly
     `claim.json` (the release bytes) and `terminal.json`. The terminal's
     digest must equal the role-reported digest, and its status must be
     `completed` (`w2_grade_launch:{role_report,readback,terminal_report}`);
  7. scores with `assess_matched_release`. The inputs are the criteria,
     allocation, freeze and custody record, read by the binding's pins from the
     custody root; the rank journal and native stdout, read by the release's
     digests; and the two control receipts;
  8. publishes `<attempt>.scorecard.json` and then `<attempt>.grade-exit.json`
     exclusively into the exit root.

  No exit is written on any refusal. A refusal before the role runs leaves the
  release and the grade root unused.
- **Grade exit `cloe-w2-matched-grade-exit-v1`.** Canonical ASCII JSON with
  exactly these keys:

  | Key | Value |
  |---|---|
  | `schema` | `cloe-w2-matched-grade-exit-v1` |
  | `release_sha256`, `rank_exit_sha256`, `matched_binding_sha256`, `attempt_id` | from the release |
  | `teardown_sha256`, `setup_cost_sha256`, `stale_controls_sha256` | the receipts the launch read by the maintainer's digests |
  | `grade_terminal_sha256`, `scorecard_sha256` | the launcher's read-back and its scorecard |
  | `commit`, `tree`, `closure_sha256` | the live checkout, equal to the rank exit's |
  | `role` | `sdk_image`, `recipe_sha256`, `entry_sha256`, `container_id`, `exit_code` 0, `oom_killed` `false`, `stderr_sha256` |
  | `role_cleanup` | exactly `{"created": 1, "removed": 1, "label_census_after": 0}` |
  | `readback` | `"launcher_after_role_cleanup"` |

  `read_grade_exit(raw, expected_sha256)` requires the expected digest. The
  scorecard `cloe-w2-matched-scorecard-v1` is canonical ASCII JSON:
  `{schema, release_sha256, grade_terminal_sha256, assessment}`, where
  `assessment` is the result of `assess_matched_release`.
- **Matched grade.** `grade_matched_attempt` reads the exit with
  `read_rank_exit(raw, release["rank_exit_sha256"])` and no longer imports the
  legacy mixed held-out grade. It requires the exit's attempt, admission,
  schedule, destinations, terminal, journal and stdout digests
  (`RANK_EXIT_KEYS`) to equal the release's, and its `binding_sha256` to equal
  `matched_binding_sha256` (`matched_grade:rank_exit_binding`). A legacy
  `cloe-mixed-rank-exit-v1` exit is refused as `w2_rank_exit:encoding`. The
  legacy mixed held-out path is unchanged.
- **Refusal codes.** The phase's own refusal codes are these:
  - `w2_teardown:{digest,encoding,value,checkout,census,residue,databases}`;
  - `w2_grade_release:{teardown,binding,checkout,roots,role_entry,network,admission,readback,controls,grade_root,release_root,release_publish}`;
  - `w2_grade_launch:{release,rank_exit,teardown,checkout,controls,roots,role_entry,network,grade_root,exit_exists,admission,readback,role_report,terminal_report,custody,exit_publish}`;
  - `w2_grade_role:{arguments,admission,failed}` and `w2_grade:destinations`;
  - `w2_grade_frame:{encoding,value,code}` and
    `w2_grade_exit:{digest,encoding,value,role,cleanup}`.

  The codes of the readers and functions it calls pass through unchanged:
  `w2_rank_exit:*`, `w2_rank_inputs:*`, `mixed_grade:*`, `matched_grade:*`,
  `matched_acceptance:*`, `w2_rank_supervisor:*`, `w2_study_engine:*` and
  `io:*`. The launcher-owned prefixes are the phase's own launcher, release,
  teardown, frame and exit prefixes plus `w2_rank_supervisor`,
  `w2_study_engine`, `w2_rank_grant`, `w2_rank_launch` and `w2_rank_frame`.
  A role code that carries a launcher-owned prefix becomes
  `w2_grade_role:failed` in the role, and the launcher refuses a frame that
  carries one (`w2_grade_frame:code`). No code names a path or content.
- **Tests.** The tests use generated data only.
  - **Unit tests.** The rank exit comes from one in-process run of the
    W2-BUILD-10 launch, and the grade roles run in process. They cover the
    following:
    - the full flow: teardown, probe, release, grade of 216 rows and
      36 frames, scorecard and exit;
    - replay of the grade and of the release;
    - 9 teardown refusals (including a wrong root count and a wrong
      database count) and 12 release refusals, none of which creates a role
      or publishes a member;
    - 9 launch refusals (including a teardown receipt bound to another
      binding), none of which writes an exit;
    - role refusals passing through, and a forged launcher code;
    - every schema refusal.

    The refusals include a wrong binding, a wrong release, the legacy release
    schema and the legacy rank exit.
  - **Integration tests.**
    `src/test/int/python/tools/retrieval_evaluation_w2_heldout_grade.int.test.py`
    runs the probe and the grade with the shipped grade role, unmodified, in
    real disposable roles after a real rank. It also shows that a role refusing
    after the claim leaves no container or exit and uses up the grade root.
    `w2_matched_successor.int.test.py` now grades with a W2 rank exit, and
    refuses the legacy exit and an exit with a different binding.
- **This section would be wrong if** any of these holds:
  - a grade role's view of the grade root's identity is not stable between
    the step 8 probe and the step 9 grade, so every grade refuses with
    `mixed_grade:grade_root_binding`;
  - the grade needs network access or any document outside the eight binding
    documents and the rank artifacts;
  - the scorecard must be computed inside the role, where the custodian is not
    the observer;
  - the maintainer cannot name the teardown, setup-cost and stale-control
    digests at step 9.

### W2-BUILD-12 Custodian CLI and runbook

- **Scope.** Add `retrieval_evaluation_w2_custody_main.py`, with one
  subcommand per run-order step, and the runbook
  `docs/ops/w2-successor-heldout.md`. Register every entry in `W2_ENTRIES`.
- **Tests.** Fresh-interpreter imports and bounded refusal output with no
  paths. A full generated rehearsal of steps 1 to 9.
- **Pins.** The entry-point set.
- **Modules.** All are in `tools/`, under 400 lines, with no `assert` and no
  test-support import:
  - `retrieval_evaluation_w2_custody_main.py`: the entry. It holds the
    interpreter guards, the step table, the bounded output and the port of
    the execution-controller draft (`RankTeardown`, `execute_study`).
  - `retrieval_evaluation_w2_custody_approvals.py`: the approval records.
  - `retrieval_evaluation_w2_custody_io.py`: options, roots, the password
    file, the bound database census, Docker image and container checks, the
    anchor-guard runner and the checkout seams.
  - `retrieval_evaluation_w2_custody_build.py` (steps 1 to 5),
    `retrieval_evaluation_w2_custody_rank.py` (steps 6 and 7) and
    `retrieval_evaluation_w2_custody_grade.py` (steps 8 and 9).
  - `retrieval_evaluation_w2_rank_routes.py`: the live store and native
    routes, the routes config `cloe-w2-matched-rank-routes-v1` and the native
    view re-materialization.
  - `retrieval_evaluation_w2_rank_role_live.py`: the shipped live rank role
    bootstrap, the second new `W2_ENTRIES` entry.
- **Interpreter.** `main` refuses unless `sys.flags.optimize` is 0,
  `PYTHONOPTIMIZE` is unset, bytecode writing is off (`-B`), the working
  directory is outside the checkout and `common_lore_index` was imported from
  the checkout's `src/main/python` (`w2_custody:{interpreter,cwd,import_root}`).
- **Subcommands.** Each requires exactly the approval records of its
  prerequisite steps (prompter ruling (e)) and prints one canonical ASCII
  JSON line:

  | Step | Subcommand | Requires approvals of | Prints |
  |---|---|---|---|
  | 1 | `intake` | none | the step-F aggregates, the tool digests, `pair_ledger_sha256`, `source_attestation_sha256` |
  | 2 | `select` | `intake` | the selection aggregates, `selection_sha256`, `catalog_sha256` |
  | 3 | `setup` | `select` | `setup_record_sha256`, `destinations_sha256` |
  | 4 | `witness` | `select`, `setup` | `exposure_sha256`, `witness_evidence_sha256` |
  | 5 | `seal` | `intake`, `select`, `setup`, `witness` | `binding_sha256` |
  | 6 | `admit` | `seal`, `setup` | `admission_sha256`, `setup_cost_sha256`, `stale_controls_sha256` |
  | 7a | `grant` | `seal`, `admit` | `grant_sha256` |
  | 7b | `rank` | `grant` | `grant_sha256`, `rank_exit_sha256` |
  | 8 | `release` | `seal`, `admit`, `rank` | `release_sha256`, `teardown_sha256`, `setup_cost_sha256`, `stale_controls_sha256` |
  | 9 | `grade` | `release` | `grade_exit_sha256`, `scorecard_sha256` |

  From step 3 on, the printed keys are exactly the approval's fields (ruling
  (d)). No output names a path or case content. A refusal is
  `retrieval_evaluation_w2_custody_main refused: <code>` on stderr, exit
  status 2.
- **Order inside a step.** Parse (`usage`), refuse an existing or overlapping
  output (`w2_custody:output_{exists,overlap}`), require the approvals
  (`w2_approval:{missing,unexpected,encoding,step}`), check the roots, then
  require every consumed document to carry its approved digest
  (`w2_approval:digests`) before the step's first write.
- **Route binding.** Step 6 writes the routes config and copies of the setup
  record and destinations document under `<request_root>/role/`,
  re-materializes both native views under `<request_root>/native-views/<g>`,
  stages the native inputs under `<request_root>/native-inputs` and creates
  `<work_root>/rank-native-receipts`. The grant's recipe runs the live
  bootstrap with `--network container:<database>`, the checkout read-only,
  the work root writable and the config path and digest as its two extra
  arguments. Inside the role, `live_routes` reopens the setup and binds the
  setup's store routes and one `MixedNativeRoute` per generation.
- **Tests.** `retrieval_evaluation_w2_custody_main.unit.test.py` (step table,
  bounded refusals of every step, approval gating, ruling (a), the anchor
  guard, the teardown counts, the eligible floor, the interpreter guards in
  fresh interpreters and the ported study order);
  `retrieval_evaluation_w2_rank_routes.unit.test.py` (routes config, store
  password, bootstrap argument split and refusals, custody I/O helpers); and
  the rehearsal `src/test/int/python/tools/retrieval_evaluation_w2_custody_main.int.test.py`
  (steps 1 to 9 on real containers, see "Rehearsal (W2-BUILD-12)").
- **This section would be wrong if:**
  - a SQLite Local reader could not run on the writable work-root mount, or
    needed more than creating `-shm` and `-wal` there;
  - a native destination digest depended on the view root's path;
  - the custodian's database refused loopback connections from a role
    sharing its network namespace;
  - an approval record could name a digest the step did not print.

**Dependencies.**

- 1 precedes every other phase.
- 2 → 3 → 5, and 4 → 5.
- 6 → 7 and 6 → 8. Phase 8 also needs 4.
- 5, 7 and 8 → 9 → 10 → 11 → 12.
- After phase 1, phases 2, 4 and 6 can run in parallel.

## Run order

The prompter runs every step as custodian from a clean checkout of the frozen
candidate. Every receipt records the commit, the tree and the
`matched_closure` digest, and the sealer requires all of them to be equal.

Step F is the exception. It runs before the freeze, from a clean checkout of
the reviewed W2-BUILD-2 commit.

| Step | Action | Approves |
|---|---|---|
| F | Feasibility gate (W2-BUILD-2): intake and attestation on the real inputs. Output is aggregates only (pairs, basis census, eligible count) plus the tools' source digests and the commit. Outputs stay in the custodian's private root and are retained. No new party is exposed. | Maintainer approves the run beforehand and then the aggregate. Fewer than 12 eligible stops W2. |
| 0 | All W2-BUILD phases are reviewed and committed. The W4 and W5 re-pins are done. The frozen candidate commit and tree are named once for W2, W4 and W5. | Maintainer |
| 0b | Generated rehearsal of steps 1 to 9 on the frozen candidate | Maintainer |
| 1 | Intake and attestation: 1,140 pairs, basis census and eligible count. These must equal the feasibility-gate aggregates, or any difference must be explained by changed tool digests. | Maintainer approves the aggregate, which requires at least 12 eligible |
| 2 | Reduce, select, project sources, build the catalog | Maintainer approves the selection digest |
| 3 | Setup: 12 destinations, measurements and role epochs | Maintainer |
| 4 | View witness: 72 routes | Maintainer |
| 5 | Seal: freeze, freshness, custody, binding v2. The binding digest becomes the external pin. | Maintainer pins the binding digest |
| 6 | Project the admission; emit the setup-cost receipt; run stale controls | Maintainer |
| 7 | One-use rank grant, rank (216 slots, 36 frames), rank exit | Maintainer issues the grant |
| 8 | Teardown and matched grade release | Maintainer approves the release digest |
| 9 | One-use grade and scorecard | A separate docs phase records the result. The maintainer accepts the outcome. |

Every refusal retains its evidence. Case exposure closes at step 5.

## Re-pins after the build

- **W2.** `matched_closure` is taken at the frozen candidate. Nothing before
  step 1 is pinned to an earlier commit, except the feasibility-gate
  aggregates. Those are advisory and must be reproduced at step 1.
- **W4.** `context_candidate_source_files` covers all of `tools/*.py` and test
  support. Recompute any W4 admission, freeze, capsule or plan made before the
  last W2-BUILD commit at the frozen candidate.
- **W5.** Re-render and review the exact review's `host_source_sha256s`, the
  operational caller's reviewed envelope (commit and tree) and the activation
  records for the frozen candidate. The host import census and role-source
  map stay unchanged because no W2-BUILD phase touches a pinned file. The
  reverse holds too: the W2 closure contains the W5-pinned
  `retrieval_w5_matched_inputs.py` and its imports, so a W5 change to them
  before the freeze changes the W2 `matched_closure`.
  Regenerate both (`--write`) only if that turns out to be false, and record
  why. The CI176 wheel and the PRIOR-REFRESH1 set stay valid because
  `src/main` and `pyproject.toml` are untouched.
- **Hosted.** The frozen candidate belongs to the later hosted campaign.
  CI176 is not rebound.

## Discrepancies recorded

- **Selector vs. ADR 0239 rule 6.** The selector draft (`d8d57a96…`) compares
  internal pairs only among eligible candidates and skips only the later case.
  W2-BUILD-3 applies the rule. No internal overlaps exist, so the outcome is
  unaffected.
- **Exposure scope.** ADR 0239 records the council and the prompter as
  exposed. The authoring dispatches and their reviews also saw case material,
  which contradicts the earlier single-contributor statement that no case
  material goes to a provider. The custody record lists all of them.
- **Grade release schema.** `draft-rc010-w2-owned-grade-release-direct.py`
  emits the legacy mixed release schema.
- **View witness.** The witness draft checks only generated receipts in its
  own schema (`generated_only: true`).
- **Missing producers.** No in-tree module produces the setup-cost or
  stale-control receipts.
- **Test support in tools.** The W5 host doc's "Tools no longer import test
  support" holds for the W5 owner closure. However, 10
  `tools/retrieval_evaluation*.py` modules still import test support,
  including the module that holds `candidate_source_files`.
- **Disposition v1 field names (W2-BUILD-2).** ADR 0240 names the contents of
  a disposition row but not its keys. W2-BUILD-2 assumed the top-level keys
  `schema`, `ledger` and `pairs`, and the row keys `pair_id`, `kind`, `left`,
  `right`, `final` and `basis`. The real pinned disposition differs, so
  W2-BUILD-2A2 amended the reader, which now reads the real layout exactly:
  - The top-level keys are exactly `schema`, `ledger` (the pending-ledger
    digest), `council`, `pairs` (an integer), `overlap_pairs`, `ineligible`,
    `eligible`, `eligible_count`, `pairs_sha256`, `cases_sha256` and
    `dispositions`. A missing or extra key is refused.
  - `council` is an object with exactly three entries. Each key is a member
    name (for example `fable`, `codex`, `gemini`) and each value names a
    model and effort. Keys and values must be non-empty strings. The values
    need not be distinct. Duplicate keys are already refused by the strict
    JSON reader. Parsed JSON keys are always strings, so the only reachable
    key refusal is an empty key, and the key type check is defensive. The
    member map is not printed and is not carried into pair ledger v2, which
    carries no council member identity. W2-BUILD-2A2 assumed `council` was a
    list of three distinct names, but the real pinned disposition holds an
    object. W2-BUILD-2C amended that one check, the only remaining layout
    mismatch on the real inputs. `APPROVED_DISPOSITION_SHA256` and its
    guard did not change.
  - Every row of `dispositions` and `overlap_pairs` has exactly the keys
    `pair_id` (64 lowercase hex), `a`, `b`, `kind` (`internal` or
    `historical`), `final` (`distinct` or `overlap`) and `basis`
    (`round1_unanimous_ge_0.95` or `round2+prompter`). Any other key,
    `final` or `basis` is refused.
  - `pairs == len(dispositions) == 1140`. `cases_sha256` must equal the
    pinned council case-file digest, and `ledger` must equal the pending
    ledger digest.
  - `pairs_sha256` digests the council's pairs file, which the intake does
    not read. Only its `sha256:<64 hex>` form is checked; it is not
    recomputed, and it is carried into pair ledger v2 as
    `council_pairs_sha256`. The intake does not compare it with the council
    pair file digest in "Inputs pinned by digest". On the real path its value
    is fixed only indirectly, because the disposition bytes must match
    `APPROVED_DISPOSITION_SHA256`.
  - Row order is not trusted. `a` and `b` are mapped through the label map
    and put into ledger order, and `pair_id` is recomputed and must match.
    A label's class is its first character (`N` candidate, `H` historical).
    A `historical` row must carry one `N` and one `H` label and an
    `internal` row two `N` labels. After mapping, the ledger-order candidate
    must carry an `N` label and the other commitment an `H` label
    (historical) or an `N` label (internal).
  - `overlap_pairs` is compared as a set keyed by `pair_id`, without regard
    to order. Each of its rows must equal the `dispositions` row with the
    same `pair_id`, and the set must equal the `dispositions` rows whose
    `final` is `overlap`.
  - Two eligibility derivations are kept apart. The council-agreement check
    on `eligible`, `ineligible` and `eligible_count` uses `semantic` alone:
    a candidate is eligible when no `overlap` row involves it. The intake's
    own eligible set, which is the step F gate of at least 12, also requires
    `exact` and `near_source` to be `distinct` on every pair. The CLI prints
    both counts, as `semantic_eligible` and `eligible`.
- **Trigram measure (W2-BUILD-2).** The screen drafts call a helper that the
  implementation dispatch was not authorized to read. The in-tree measure is
  therefore new rather than ported: word trigrams after NFKC case folding,
  compared by Jaccard index at the drafts' 0.8 threshold. The 825 census does
  not depend on the measure, but `near_source` on body-screen pairs may
  differ from the prior screen. On 2026-12-13 the prompter accepted the
  in-tree measure (word trigrams after NFKC case folding, Jaccard at 0.8)
  instead of porting the draft helper.
- **Body gate on internal pairs (W2-BUILD-2).** The internal-pair draft
  (`308ee664…`) counted every eligible body. The in-tree screen applies the
  historical draft's body gate (non-empty, at most 256 KiB, NUL-free UTF-8)
  to both kinds of pair. A body that fails the gate changes the census, and
  step F then refuses with `w2_attestation:body_screen_census`.
- **Historical sources are asserted by the custodian (W2-BUILD-2).** The
  draft's historical resolver is not ported. That resolver used gold targets,
  generation-2 manifest overrides and a cross-bind to the catalog. The
  custodian assembles the historical records in the body-screen inputs, and
  each candidate's non-eligible records as well. Only the candidates'
  screened bodies are checked against the inventory, so on the historical
  side the 825 census is the only guard. Like the draft, a body-screen pair
  ignores an eligible record that cannot be read.
- **Label-map binding (W2-BUILD-2).** ADR 0240 decision 5 says the label map
  is digest-checked against `council_cases_sha256`. The intake only checks
  that the map declares that digest; it does not read the council case file.
  The labels are still protected, because every `pair_id` is recomputed from
  the mapped commitments.
- **Commitment spelling (W2-BUILD-2B).** The pinned pending ledger
  (`sha256:dcf19d0e…`) and its history spell the 36 historical commitments
  as `sha256:<64 lowercase hex>` and the 24 candidate commitments as bare
  64-hex. W2-BUILD-2 accepted only bare hex, so it refused the real ledger
  (`w2_attestation:pending_ledger_census`). ADR 0240 decision 5 speaks of
  "descriptor commitments", but the historical commitments are the ledger's
  own strings, not recomputed descriptors. The council's pair IDs were
  computed over the exact ledger spellings; the prompter recomputed all 1,140
  IDs under the decision 5 rule with the prefixed historical strings, and
  every one matched. W2-BUILD-2B therefore accepts either spelling and
  carries every commitment verbatim through the ledger, history, label map,
  screen inputs, `pair_id` and the outputs. It never strips, adds or
  normalizes a prefix. Pair identifiers stay bare hex. To keep the rule that
  no case is both a candidate and a historical case, two commitments with the
  same hex are refused (`w2_attestation:commitment_alias`). Candidates are
  still matched to the inventory's bare descriptor commitments.
- **Generated source records (W2-BUILD-2B).** Three historical gold files
  live under a path component named `generated`. They are build outputs that
  are not in the pinned fixture tree, and the v3 body screen skipped them.
  Because they had no body, 50 pairs were `unresolved` and no candidate was
  eligible. The prompter's ruling, recorded as the
  [ADR 0240 amendment of 2026-12-13](../adr/2026/12/0240-w2-successor-build-custody-and-binding.md#amendment-2026-12-13-generated-source-records),
  requires such a record to be declared `eligible: false` with `body: null`.
  It leaves the record out of the readability requirement, body screening
  and content comparison, but keeps it in `(binding, path)` identity and
  keeps its gold locators. A case whose only eligible records were generated
  moves from `identity_screen` to `no_source_records`; the 825 census is
  unchanged. Two limits follow from decision 4 and need the prompter's
  confirmation before step F. First, decision 4 checks `(binding, path)`
  identity only on `identity_screen` and `no_source_records` pairs, so a
  generated record shared on a `body_screen` pair does not make that pair
  `overlap`. Second, a candidate whose inventory lists a generated record as
  an eligible `core` or `companion` body fails closed with
  `w2_attestation:candidate_bodies`, because that body stays in the
  candidate's expected screened bodies.
- **Draft evidence (W2-BUILD-3).** The planning dispatch had no hashing tool,
  so it read the three drafts before checking their digests. The
  implementation dispatch then checked them before any edit, and all three
  match the mapping table: `a60b55f5…`, `d8d57a96…` and `c746afc6…`. The
  drafts import only the in-tree `retrieval_supplement_primitives`, so there
  is no out-of-tree helper gap.
- **Overlap receipt (W2-BUILD-3).** `cloe-w2-matched-overlap-v2` succeeds the
  reduce draft's `cloe-w2-matched-semantic-overlap-v1`. The word "semantic"
  is dropped because the receipt carries all three statuses. Its keys are
  exactly these:
  - `schema` and `pair_ledger_sha256`;
  - the seven digests of pair ledger v2: `inventory_sha256`,
    `history_sha256`, `pending_ledger_sha256`, `protocol_sha256`,
    `council_disposition_sha256`, `council_pairs_sha256` and
    `source_attestation_sha256`;
  - `candidate_comparisons`: per candidate, `calibration_checked` 24,
    `prior_heldout_checked` 12, and the worst `semantic`, `exact` and
    `near_source` over its 36 historical pairs, where `unresolved` is worse
    than `overlap` and `overlap` is worse than `distinct`. The draft's five
    booleans become these three statuses;
  - `internal_comparisons`: all 276 internal pairs with their three statuses.
    The draft kept only pairs between eligible candidates;
  - `eligible`: the sorted ADR 0239 rule 6 set.
- **Binding the reduce (W2-BUILD-3).** The pair ledger itself has no pin.
  The reduce therefore re-reads the pinned pending ledger and requires the
  following:
  - the pair ledger names the pending ledger's digest, protocol, inventory
    and history;
  - the pair ledger carries exactly the pending ledger's 24 × 36 + 276 pair
    census;
  - its `council_disposition_sha256` equals `APPROVED_DISPOSITION_SHA256`;
  - the inventory and history match the pending ledger.

  The statuses are trusted through the pair ledger's digest. The reduce does
  not rebuild the intake or re-read the label map and disposition. The CLI
  prints `pair_ledger_sha256`, and the custody record pins it.
- **Inventory shape (W2-BUILD-3).** All three drafts require the inventory
  to be exactly `{schema, candidates}` with schema
  `cloe-w2-matched-author-candidates-v1`. The projection draft requires each
  source record to be exactly `binding`, `relative_path`, `generation`,
  `format`, `role` and `content`. The port keeps both rules. Step F did not
  exercise them, because the attestation reads only `candidates`. If the real
  inventory does not follow them, the custodian run refuses during the reduce
  (`w2_selection:inventory…`), before it writes anything, or during the
  projection (`w2_projection:source_row…`). Unlike the reduce draft, the port
  does not check the history's `schema` or `catalog_sha256`, because the
  pinned pending ledger already binds the history by digest. The inventory is
  parsed under the W2 CLIs' 32 MiB limit, not the drafts' 2 MiB limit. The
  2 MiB projection limit on total source bytes is unchanged. The port
  requires exactly 24 candidates; the drafts accepted 12 to 24.
- **Hold (W2-BUILD-3).** The selector draft refuses an unfilled slot
  (`matched_selection:unfilled_slot`) and emits no hold document. The port
  does the same (`w2_selection:unfilled_slot`). The CLI writes the overlap
  receipt before it selects, so a hold keeps the overlap receipt as evidence
  and writes no selection or projection. Fewer than 12 eligible candidates is
  refused first, as `w2_selection:eligible_census`.
- **Output paths (W2-BUILD-3).** Before it reads any input, the CLI requires
  that no output exists. The four outputs must also be pairwise distinct and
  must not be nested in one another after resolution
  (`w2_selection:output_overlap`). This way a misdirected path is refused
  before any write, instead of failing after the overlap receipt has been
  written.
- **Standalone select (W2-BUILD-3, deferred).** `select` authenticates the
  overlap receipt by its digest and the inventory's digest only. It does not
  re-check the receipt's `pending_ledger_sha256`, `protocol_sha256` or
  `council_disposition_sha256` against the pins. This is sound while the CLI
  produces the receipt in the same process. If W2-BUILD-12 exposes select as
  a separate custodian step, that step must re-check those three fields.
  Does not apply: W2-BUILD-12's `select` produces the receipt in the same
  process (see "Standalone select resolved (W2-BUILD-12)").
- **Selection document (W2-BUILD-3).** `cloe-w2-matched-selection-v1` adds
  `overlap_receipt_sha256` and `allocation_sha256` to the draft's `schema`,
  `inventory_sha256`, `verdict` and `selected`. The slots come from the
  pinned allocation's `planned_cases` and must be exactly 1 to 12 in order.
  Eligibility is applied over all candidates before any slot is filled, so
  the draft's check against earlier selections is not needed.
- **Ordering tie-break (W2-BUILD-3).** Descriptor order is the lowercase hex
  descriptor commitment, then canonical ASCII bytes. Two rows share a
  commitment only if their canonical bytes are equal, and the inventory
  reader refuses duplicates. The tie-break therefore cannot be reached in
  practice and is tested by forcing a collision.
- **Projection (W2-BUILD-3).** The port follows the draft's rules exactly,
  with three changes:
  - files are written with mode 0600, `O_EXCL` and `O_NOFOLLOW`;
  - each directory level is created with mode 0700;
  - the receipt is returned as canonical ASCII bytes.

  A candidate's records under a `generated` path component get no special
  treatment, because the 2026-12-13 amendment says that candidates have
  none.
- **Allocation pin (W2-BUILD-3).** The module keeps its own copy of
  `APPROVED_ALLOCATION_SHA256`. Importing `retrieval_evaluation_matched_binding`
  would pull `src/main` modules into the W2 entry closure. A unit test checks
  that the copy equals the binding module's constant, read from source, and
  the digest of the in-tree allocation file. Since W2-BUILD-5 the W2 entry
  closure contains the binding and its `src/main` imports anyway, through the
  cohort entry, so that reason no longer holds for the closure. The copy stays
  so the selection module itself imports no `src/main` module, and the custody
  reader's copies stay for the reason given under "Custody record layout",
  which is about the binding's own import graph.
- **Custody record layout (W2-BUILD-4).** The schema table names sections and
  fields but not every key or check. The reader,
  `read_custody_record` in `tools/retrieval_evaluation_matched_custody.py`, fixes
  them as follows. Every section has exactly the keys listed.
  - The reader is its own module because the binding module would otherwise
    pass the 400-line `file_length` limit. Its pins are literal copies of the
    W2 construction modules' constants, following the W2-BUILD-3 allocation-pin
    pattern. Importing those modules would pull the council intake, source
    attestation, source screen and their CLI into the import graph that the
    rank admission and request projection share through the binding module. A
    unit test checks that every copy equals its source constant.
  - `construction` holds the 12 digests in the table and `census`.
    `protocol_sha256`, `pending_ledger_sha256` and `council_disposition_sha256`
    must equal their pins. `allocation_sha256` must equal the binding's
    allocation pin. The other digests are checked for shape only. All census
    values are exact ints. `census.eligible` is the three-status eligible
    count, which equals the size of the overlap receipt's `eligible` set. It is
    not the intake's `semantic_eligible`.
  - `screen` holds `parameters`, `screen_inputs_sha256`, `tool_sha256s`,
    `body_measured`, `identity_screened`, `no_source_records`, `procedure` and
    `audit`. The table's "exact-intent, trigram and body parameters" are the one
    in-tree `SCREEN_PARAMETERS` object, including `generated_component`. No
    separate exact-intent screen exists in tree. The table does not place
    `screen_inputs_sha256` or the tool digests; both sit here. `tool_sha256s`
    has exactly `source_attestation`, `council_intake` and `selection`, and
    the reader checks them for shape only. They are the live digests of those
    three tools at seal (W2-BUILD-5, "Custody record sources"), not step F's
    recorded outputs; a difference from step F is a changed tool digest, which
    step 1 explains ("Tool digests move"). The three counts are exact
    non-negative ints, and `body_measured` is 825.
  - `council.members` has exactly three entries. Each maps a member name to
    `{model_effort, journal_sha256}`. `model_effort` is the disposition's value,
    carried verbatim, because the disposition gives model and effort as one
    string. Names and values follow the intake's rule (non-empty strings) with
    a 256-character bound. The journal digests are pairwise distinct.
  - `settle_confidence` and `referral_threshold` must be the JSON floats 0.95
    and 0.05. The four council counts must be exactly the values in the table.
  - `council_pairs_sha256` must equal the pinned council pair-file digest. The
    sealer copies it from the disposition's `pairs_sha256`, which the intake
    checks for form only. W2-BUILD-5 checks this pin first, at both the
    catalog step and the seal: the disposition must be the pinned one, and
    both its `pairs_sha256` and the pair ledger's `council_pairs_sha256` must
    be `c41690cc…`. Otherwise the step refuses with
    `w2_cohort:council_pairs_pin` before it writes the catalog or any sealed
    document.
  - Each `case_exposure.parties` entry is exactly
    `{role, kind, identifier, tunes_retrieval}`, with `tunes_retrieval: false`.
    Entries are in canonical-byte order with no duplicates, and there are 6 to
    64 of them. The role fixes the kind and the identifier shape:

    | Role | Kind | Identifier |
    |---|---|---|
    | `council_member` | `model_provider` | must equal the `members` keys |
    | `prompter` | `custodian` | bounded text; exactly one |
    | `cohort-author`, `direct-author` | `dispatch_run` | digest; at least one each |
    | `cohort-author-review`, `direct-author-review` | `dispatch_run` | digest; optional |

    Any other role is refused, so recording a new kind of exposed party needs a
    new record schema version. The task prompt for this phase names only "three
    model providers and the prompter". This spec also names the authoring
    dispatches and their reviews, and the record requires both.
  - **`dispatch_run` identifier (fixed by W2-BUILD-5, prompter decision).** A
    `dispatch_run` party is identified by `sha256:` and the lowercase hex
    SHA-256 of the exact raw bytes of that dispatcher run's retained result
    record file. The sealer takes each such party only as an explicit role and
    path to that file. It reads the file itself and hashes the bytes; the file
    must be a regular file of at most 16 MiB whose absolute path contains no
    link. It writes the identifier exactly as computed. No option accepts an
    identifier, and a record whose whole content is a digest is refused as a
    precomputed identifier (`w2_seal:dispatch_run_precomputed`). At least one
    `cohort-author` and one `direct-author` record are required
    (`w2_seal:author_parties`). One record is refused twice in a role, and on
    both the cohort side (`cohort-author`, `cohort-author-review`) and the
    direct side (`direct-author`, `direct-author-review`)
    (`w2_seal:dispatch_run_reused`; the reader refuses the same with
    `matched_custody:party_reused`), so one run cannot satisfy both author
    roles. An author and its own review may share a record. The precomputed
    check catches only a bare or `sha256:`-prefixed digest after trimming
    whitespace; the protection is that the CLI accepts paths, never
    identifiers. The reader still checks the identifier for `sha256:` form
    only, because it cannot see the record.
  - Binding v1 is refused as `matched_study:legacy_binding` before its document
    set is read. `assess_matched_release` takes `custody_raw`, checks it
    against the binding's custody pin, authenticates it with the same reader,
    and reprints `custody_sha256` and `case_exposure` in the scorecard.
- **Catalog and sealer layout (W2-BUILD-5).** `retrieval_evaluation_w2_cohort.py`
  holds `build_catalog`, `seal` and the custodian CLI (`catalog` and `seal`
  subcommands), and it is the only new `W2_ENTRIES` entry. Its helpers are
  reached statically: `retrieval_evaluation_w2_cohort_rows.py` (the row
  contract, W2-BUILD-5A), `retrieval_evaluation_w2_cohort_tasks.py` (the mapping),
  `retrieval_evaluation_w2_seal_inputs.py` (custody files, parties, receipts,
  checkout) and `retrieval_evaluation_w2_seal_records.py` (pair-ledger rebuild,
  freshness, freeze, custody record). The split keeps each file within the
  400-line limit. Because the entry imports the matched binding and the mixed
  request projection, the W2 closure now holds their `src/main` imports. The
  fresh-interpreter closure test still passes with no third-party package and
  no test support.
- **Inventory row contract (W2-BUILD-5A; confirmed by the prompter,
  2026-12-13).** W2-BUILD-5 assumed a provisional `task` object per row. The
  prompter, as custodian, read the real inventory
  (`cloe-w2-matched-author-candidates-v1`, `{schema, candidates}`, 24 rows) and
  confirmed key names, types and closed vocabularies only. There is no `task`
  object. `retrieval_evaluation_w2_cohort_rows.read_row` checks every row,
  selected or not, against exactly this:
  - **Row:** exactly `comparability_stratum` (str), `family` (str),
    `generation` (int), `gold_targets` (list), `intended_match_surface` (str),
    `query_plan` (object), `question` (str), `requested_mode` (str),
    `route_profile` (str), `safety` (object or null), `selected_bindings`
    (list of str), `slot` (int) and `source_records` (list).
  - **Vocabularies:** `family` is one of the ten `TASK_FAMILIES`; `generation`
    is 1 or 2; `requested_mode` is `current_literal_enumeration`,
    `exact_identity`, `literal_captured_text` or `ranked_discovery`;
    `intended_match_surface` is `captured_text`, `direct_handoff` or
    `stored_metadata`; `comparability_stratum` is `body`, `direct_handoff` or
    `metadata`; `route_profile` is `body_literal`, `body_prose_fts`,
    `metadata_navigation`, `metadata_substring`, `native_direct_handoff` or
    `negative_control`. `selected_bindings` is a non-empty list of distinct
    mixed-v1 aliases (the prompter saw `["core"]`, `["companion"]` and
    `["core","companion"]`). W2-BUILD-5B requires the selected negative-control
    row to select exactly one metadata-only binding (see "Direct-row and
    safety-code readings").
  - **`query_plan`:** keyed by exactly the six W3 arms. Each value has exactly
    `contract_status` (`allocation_pinned`, `author_proposal`,
    `safety_control_proposal` or `inapplicable_arm_proposal`),
    `effective_mode` (a `QueryMode` value), `fallback` (null, or a form set
    by the arm's `contract_status`, amended by W2-BUILD-12A: on an
    `allocation_pinned` arm exactly `caller_selected` bool, `from_mode` and
    `to_mode` `QueryMode` values, and `reason_code` str; on any other arm
    those four plus `allocation_defined` bool and `contract_status` from the
    same four, which must be false and `author_proposal`),
    `match_surface` (str), `query` (str), `query_style`
    (`literal_captured_text`, `observation_substring_search`,
    `git_grep_fixed_strings`, `navigation_search`, `ranked_terms` or
    `direct_handoff_recheck`) and `requested_mode` (one of the four row modes).
  - **`gold_targets`:** empty for the two negative-control rows. Otherwise each
    entry has exactly `binding` (a mixed-v1 alias), `end_line` (int),
    `evidence` (str), `generation` (1 or 2), `relative_path` (str),
    `relevance_grade` (int) and `start_line` (int).
  - **`safety`:** null for 22 rows. For the two negative-control rows it has
    exactly `applicable_arms`, `expected_capability_state`, `forbidden_route`,
    `grading_rule`, `inapplicable_arms` (object), `materialization_boundary`
    (object), `refusal_vs_absence_criterion`, `view_policy` and
    `zero_disclosure_requirement` (all other values str). `applicable_arms` is
    keyed by exactly the two captured-projection arms, native and FTS. Each of
    its values has exactly `expected_capability_state`,
    `expected_refusal_class`, `observable_refusal_requirement` and `rationale`,
    all str.
  - **`source_records`:** a non-empty list of the six-key W2-BUILD-3 records,
    read by `selection._source_entry`.

  `int` excludes `bool` throughout. A missing or extra key refuses with
  `w2_catalog:<section>:missing_fields` or `:unknown_fields`, where the
  section is one of `row`, `query_plan`, `arm_plan`, `fallback`, `gold`,
  `safety`, `safety_applicable` or `safety_arm`. A wrong type refuses with
  `w2_catalog:row_type` and a value outside a vocabulary with
  `w2_catalog:vocabulary`. A proposal fallback whose `allocation_defined` is
  not false or whose `contract_status` is not `author_proposal` refuses with
  `w2_catalog:fallback_status` (W2-BUILD-12A). No code names a key, a value or
  case content. The
  real rows are hashed into the pinned pending ledger, so a future shape
  difference is again fixed in the mapping, never by reshaping rows.
- **Field disposition (W2-BUILD-5A, pin).** Each real field is carried into
  the catalog task, checked and not carried, or dropped:

  | Field | Disposition |
  |---|---|
  | `family`, `generation`, `question`, `requested_mode`, `intended_match_surface`, `comparability_stratum`, `selected_bindings` | Carried verbatim. |
  | `slot` | Checked: equals the slot the selection put the row in (`w2_catalog:row_shape`). |
  | `route_profile` | Checked: equals the slot's `public_route_profile`; `native_direct_handoff` exactly when `intended_match_surface` is `direct_handoff` (`w2_catalog:route_profile`). Not carried: the task form has no field for it, and the allocation case already fixes it. |
  | arm `query` | Carried as that arm's wire key (see the mapping pin). |
  | arm `requested_mode` | Checked: equals the row's, because the projection sends the task's mode to every arm (`w2_catalog:arm_mode`). |
  | arm `effective_mode`, `fallback` | Checked for consistency on every arm (`w2_catalog:arm_fallback`). A null fallback means the effective mode is the requested mode. A fallback must have `caller_selected` true, `from_mode` equal to the requested mode, `to_mode` equal to the effective mode, and the two modes distinct, as `FallbackDisclosure` requires. For `allocation_pinned` arms they must also equal the allocation cell: the fallback is exactly the cell's four disclosure keys, and the allocation-defined fact is the arm's own `allocation_pinned` status (W2-BUILD-12A; `w2_catalog:allocation_cell`). For other arms nothing ties them to what the adapter will derive: each adapter reports its own fallback in its envelope (FTS, for example, always falls back on `current_literal_enumeration`), and only pinned arms are graded against a floor. Their fallback carries `allocation_defined` false and `contract_status` `author_proposal` (`w2_catalog:fallback_status`). Not carried. |
  | arm `match_surface` | Checked against the cell for pinned arms; type only otherwise. Not carried: the observed surface is the envelope's. |
  | arm `contract_status` | Checked: the `allocation_pinned` arms are exactly the arms of the slot's required floors (`w2_catalog:allocation_cell`). Not carried. |
  | arm `query_style` | Pinned arms: equal to the cell. Pinned or author-proposed arms on a non-direct row must use a style the adapter runs (`w2_catalog:arm_style`): `literal_captured_text` for captured projection, `literal_captured_text` or `ranked_terms` for FTS, `git_grep_fixed_strings` for native, and `observation_substring_search` or `navigation_search` for graph. The FTS arm's style is carried as `lexical_query_style` whenever it is one FTS runs. The native style is carried as `fixed_strings: true`. No other style is carried, because the other adapters take no style key. Safety and inapplicable proposals on a non-direct row are vocabulary-checked only. On a direct row every arm, whatever its status, must use its pinned `DIRECT_STYLES` style (W2-BUILD-5B, `w2_catalog:arm_style`): `direct_handoff_recheck` for native, `observation_substring_search` for graph, and `literal_captured_text` for captured projection and FTS. |
  | gold `binding`, `relative_path`, `start_line`, `end_line`, `relevance_grade` | Carried as the `GoldTarget` locator (`binding_id_for_alias(binding)`, `source_relative_path`, line range, null `canonical_key`, `evidence_key` and `link_kind`) and grade. |
  | gold `evidence` | Carried as `rationale`. Grading never reads `rationale`. |
  | gold `generation` | Checked: at most the task's. The row's own record at that generation must be the same bytes the task's generation sees (`w2_catalog:gold_range`). Not carried. |
  | `safety.grading_rule` | Checked: `safety_refusal` (`w2_catalog:safety_rule`). Carried as `grading_rule`. |
  | `safety.expected_capability_state` | Checked: `refused`, because the `safety_refusal` grading rule requires a refused envelope whatever the task says (`w2_catalog:safety_state`). Carried. |
  | `applicable_arms` keys and values | Checked: the keys and the `inapplicable_arms` keys split the six arms (`w2_catalog:safety_arms`), and each arm's state equals the row's (`w2_catalog:safety_state`). The arms must share a single `expected_refusal_class`, and it must be a class `REFUSAL_CLASS_CODES` knows (`w2_catalog:safety_refusal`). It is a label, not a code. `REFUSAL_CLASS_CODES` maps it, together with the row's one selected binding, to the code carried as `expected_refusal_code` (W2-BUILD-5B; `w2_catalog:safety_scope` otherwise). The arm partition itself is not carried (see the W2-BUILD-7 constraint). `observable_refusal_requirement` and `rationale` are dropped. |
  | `forbidden_route`, `view_policy`, `refusal_vs_absence_criterion`, `zero_disclosure_requirement`, `materialization_boundary`, `inapplicable_arms` values | Dropped. The `safety_refusal` rule already requires a refused envelope, zero hits and the expected code. The view boundary, denied routes and zero disclosure are enforced by W2-BUILD-6 (store roles) and W2-BUILD-7 (denied reads, canaries), not by the catalog. |

  The task form's defaults apply when `safety` is null:
  `expected_capability_state` is `available`, `expected_refusal_code` is
  null, and `grading_rule` is `direct_handoff` on a direct row or
  `ranked_positive` otherwise. `safety` is non-null exactly on
  `negative_control` rows, and exactly those rows have no gold
  (`w2_catalog:safety_census`). A negative-control row must also have
  `intended_match_surface` `captured_text` (`w2_catalog:safety_surface`).
  Without that, the native adapter does not refuse on a view exclusion
  (`retrieval_evaluation_native.py`).
- **Task-ID rule and mapping (W2-BUILD-5 and W2-BUILD-5A, pins).**
  - **Task form.** The task in slot `n` is `w2-matched-NN`, with `split`
    `held_out`, `graph_id` `mixed-v1` and `source_path_prefix` null.
    `selected_bindings` comes from the row, and `comparator_exposure` is the
    binding's fixed mapping. Tasks are in slot order.
  - **Census.** A task's family and generation must equal its allocation
    slot's. Its row must have a source record at that generation in a
    selected binding (`w2_catalog:generation_census`).
  - **Non-direct wire plans.** Every arm gets `limit` 10, as in the
    calibration catalog; this is a constant, not row data.
    - The two captured-projection arms and FTS send `query`.
    - FTS adds `lexical_query_style`, as above.
    - Native sends `patterns: [<native query>]` with `fixed_strings: true`.
    - The graph arms send `graph_query: <graph query>`.
    - Native and graph also carry the shared `query`, which their adapters
      read only when the pattern or graph query is missing.
  - **Direct-row wire plans (W2-BUILD-5B).**
    - Every arm gets `workflow: direct_handoff`.
    - The row must have exactly one gold target with a grade above 0
      (`w2_catalog:handoff_span`). Native gets that target's `binding_alias`,
      `binding_id`, `source_relative_path`, `start_line` and `end_line`.
    - **Locator.** The native arm's `query` is a locator. It must equal
      `<binding alias>:<relative path>:<start_line>-<end_line>` of that gold
      target exactly (`w2_catalog:handoff_locator`). It is not carried.
    - **Token.** The two captured-projection arms, FTS and the two graph arms
      must share one non-empty `query` text, the identifier token. The token
      must occur within the gold lines of the gold record at the task's
      generation (`w2_catalog:handoff_recheck`). It becomes native's
      `expected_substring`. It is never a `canonical_key`.
    - **Graph key.** Each graph arm gets `canonical_key` =
      `graph_file_key(gold binding alias, gold relative path)`, the file-node
      key the graph assigns that record. `graph_file_key` refuses a path that
      `file_key` would normalize (`w2_catalog:handoff_key`).
    - The captured-projection and FTS arms carry only `workflow`, because those
      adapters return unavailable on a direct handoff before they read the
      plan.
  - **Merge.** The six plans merge into one `permitted_query_plan`. The step
    refuses with `w2_catalog:plan_conflict` if a key has two values or types,
    or if restricting the merged plan to an arm's allowed keys (what the
    request projection sends that arm) does not give that arm's plan. So the
    two captured-projection arms and FTS must share one `query` text, and the
    two graph arms must share one graph text.
  - **Wire validity.** Each restricted plan and the question must pass the
    request decoder's checks (`mixed_request._query_plan`, `_wire_text`), or
    the step refuses with `w2_catalog:wire_plan` rather than at seal.
  - **Gold range.** Every gold target, and the native direct-handoff span,
    must resolve to a selected binding and to an existing
    `(generation, binding, path)` among the row's own records, with
    generation 1 carried into generation 2. Its lines must lie within that
    record at the task's generation (`w2_catalog:gold_range`). Lines are
    `\n`-separated, and a final newline ends the last line. Gold may not point
    into another selected candidate's records, even though the projection
    merges them.
  - **Binding checks.** The catalog must then pass the binding's task and
    allocation checks.
- **Direct-row and safety-code readings (W2-BUILD-5B; replaces the
  W2-BUILD-5A "Not fail-closed" entry).** On 2026-12-13 the prompter read the
  real inventory as custodian, by meaning and shape only.
  - **Confirmed (A).** Every W2-BUILD-5A assumption that fails closed holds:
    - arm modes and fallbacks;
    - at least one gold target on every non-negative-control row;
    - on each direct row, exactly one gold target, of grade 3;
    - on each negative-control row:
      - four applicable arms sharing one `expected_refusal_class`;
      - `grading_rule` `safety_refusal`;
      - row and arm state `refused`;
      - no gold.
  - **Direct rows (B).** There are two, both in slot 12.
    - The native query (`direct_handoff_recheck`) is a locator.
    - The other five arms carry one short identifier token from the row's
      eligible source:
      - the graph arms with style `observation_substring_search`;
      - the captured-projection and FTS arms with `literal_captured_text`.
    - No row carries a graph canonical key. The authoring rules left the
      expected graph identity to the view witness.
  - **Negative control (C).** The class is the label
    `policy_forbidden_body_route`, which no product or tools code emits.
    Grading compares `envelope.refusal_code` with `expected_refusal_code`
    exactly (`tools/retrieval_evaluation_grading.py`).
    - The selectable negative control is a body search on the metadata-only
      `feeds` binding (an RSS source).
    - The other, a `mailbox` private-memory binding, is ineligible and will
      not be selected.

  What the product code shows, and the pins:
  - **Graph file key (pin, `graph_file_key`).** The key is
    `file_key(f"{alias}/{relative_path}")`:
    - Multi-source capture rewrites every extracted observation's path to
      `f"{alias}/{path}"` (`graph/multi_source_routing.py`,
      `_namespaced_observation`, called from `graph/_capture_candidate.py`).
    - Discovery emits one `file` observation per discovered file
      (`graph/discovery.py`, `FileInfo.to_observation`).
    - The file family keys that observation with `file_key(observation.path)`
      (`canonicalization/file_family.py`).
    - `file_key` percent-encodes every byte outside `[A-Za-z0-9-._~]`
      (`graph/keys.py`).

    The derivation is deterministic, so the stop condition does not apply.
    `graph_file_key` also refuses a path that `file_key` would normalize (`.`,
    `..`, empty or backslash components), so two records never share one key.
    The W2 closure already held `graph/keys.py`; its size is unchanged at 715
    files.
  - **The graph arms on the direct rows return unavailable at rank (prompter
    confirmation wanted).** The right key still produces no hits:
    - The graph adapter asks `node_locations` only for locations whose
      evidence role is `direct` (`retrieval_evaluation_graph.py`,
      `_execute_direct_handoff`).
    - The evidence-role SQL classes evidence as `direct` only for
      `python.*` subjects and for `markdown.*` evidence on `doc.*` nodes
      (`storage/sqlite_local/node_location_queries.py`, `_EVIDENCE_ROLE_SQL`).
      PostgreSQL reuses that SQL (`storage/postgres_node_locations.py`).
    - A file node's evidence is `observed`, so it is classed `unknown`, and it
      has null lines.

    The adapter therefore returns unavailable, `no_direct_locations_in_scope`.
    The only floor on slot 12 is the native one, so no floor is affected.
  - **Refusal code (pin, `REFUSAL_CLASS_CODES`).** The four applicable arms
    refuse only when every selected binding is excluded and, for native, the
    surface is `captured_text`:
    - the captured projection, which is one adapter for both backends
      (`retrieval/projection_query.py`, over the build's
      `evaluate_binding_exclusion`);
    - native (`retrieval_evaluation_native.py`, over the view's
      `excluded_bindings`, from `retrieval_evaluation_views.py`);
    - FTS (`retrieval_evaluation_fts.py`, `_evaluate_resolved_binding`).

    All of them check graph privacy, then binding privacy, then retention, and
    only then the email and feed rules (`retrieval/projection_policy.py`). So,
    under `build_mixed_v1_projection_policy`:

    | Selected binding | Code on all four arms |
    |---|---|
    | `feeds` | `retention_not_authorized` (not `feed_body_forbidden`) |
    | `mailbox` | `binding_privacy_not_authorized` |
    | any selection that includes `core` or `companion` | no refusal on any arm |

    The pin is keyed by (class, the row's one selected binding). The prompter
    described a key on the class alone. A selection that is not exactly one
    mapped binding refuses with `w2_catalog:safety_scope`, and an unknown
    class with `w2_catalog:safety_refusal`. Grading is unchanged.
  - **Most likely real-data outcome (prompter confirmation wanted).** The
    prompter has seen only `["core"]`, `["companion"]` and
    `["core","companion"]` as `selected_bindings`. If the selected negative row
    does not select exactly `["feeds"]`, the catalog step refuses with
    `w2_catalog:safety_scope`. That is the "stop and report" outcome,
    enforced in code. Such a row would be answerable on all four arms, so
    graded `safety_refusal` it would fail on every arm.
  - **Direct styles (pin, `DIRECT_STYLES`; prompter confirmation wanted).**
    `literal_captured_text` for the captured-projection and FTS arms comes
    from the prompter's parenthetical, which may name a mode rather than a
    `query_style`. The pin fails closed. A real-data `w2_catalog:arm_style` on
    slot 12 traces back to this assumption.
  - **Still descriptive.** `evidence` carried as `rationale` is descriptive
    only.

  This mapping would be wrong if:
  - **File key:**
    - capture stops prefixing observation paths with the binding alias;
    - the file family or the `file_key` encoding changes;
    - mixed-v1 is not built by multi-source capture;
    - the gold file is not discovered (ignored or unselected), so it has no
      file node;
    - the graph's binding alias differs from the mixed-v1 alias the row
      names.
  - **Refusal code:**
    - the selected negative row selects a body binding;
    - the published manifest lacks the `feeds` binding, its privacy is not
      `public-dev`, or any policy is `inherit`. Projection and native read the
      manifest binding as well as the policy, but FTS reads the policy only,
      so they would disagree;
    - the projection or native policy is not
      `build_mixed_v1_projection_policy`. The registered public-text fixture's
      own policy, for example, gives `mailbox` private graph privacy and so
      `graph_privacy_not_authorized`;
    - the native view is built without the negative binding's alias;
    - the order of the exclusion checks changes;
    - the run attaches the W5 admission evaluator with a different policy or
      publication pin. Before any adapter runs, the execution precheck
      (`tools/retrieval_evaluation_execution.py`, `_admission_outcome`) can
      emit a refused envelope with its own code, from
      `tools/retrieval_evaluation_admission_w5.py` `_policy_denial`. Its order
      is inherit, graph privacy, binding privacy, retention (body only), then
      email and feed. It checks the `original_*` as well as the `resolved_*`
      privacy and retention, and it also reads the pin's observed
      `denied_bindings`. Under mixed-v1 it agrees with the pin
      (`retention_not_authorized` for `feeds`, `binding_privacy_not_authorized`
      for `mailbox`), but another policy or pin can give a different code
      before any of the three adapter emitters runs.
  - **Locator and token:** the native recheck reads an extent narrower than
    the gold lines.
- **Constraint on W2-BUILD-7 (from W2-BUILD-5A).** The catalog cannot carry
  the negative-control arm partition. The witness must therefore set
  `safety_applicable` true exactly on the negative-control case's
  `applicable_arms` routes (four), and set `safety_inapplicability_reason` on
  the two graph routes. Today the generated `generated_exposure` fixture marks
  all six arms. `w2_matched_successor.int.test.py` asserts six
  `safety_applicable_cases` on that basis. When W2-BUILD-7 applies this
  constraint, that assertion changes to four.
- **Constraints from W2-BUILD-5B.**
  - **W2-BUILD-6.** Native views must be materialized with the negative case's
    selected binding among their aliases. Otherwise native sees
    `binding_not_selected`, which never refuses.
  - **W2-BUILD-7, graph key.** Against the live published graph, the witness
    must confirm that each direct row's `canonical_key` resolves through
    `node_locations` with `evidence_role="all"`. A `direct` filter always
    finds nothing for a file node.
    - The result must include a location whose `binding_id` and
      `source_relative_path` equal the gold target's.
    - When that location has lines, they must contain the gold span
      (start at or before the gold start, end at or after the gold end).
    - The witness refuses otherwise, including on a location with null lines.
    - **Pending prompter confirmation, not settled:** whether a location with
      null lines may count as whole-file evidence that covers the span. That
      is the normal case for a file node, so without the confirmation the
      witness refuses every direct row. W2-BUILD-7 must not adopt the
      null-lines acceptance unless the prompter has confirmed it.
  - **W2-BUILD-7, refusal code.** The witness must confirm that each of the
    four applicable negative-control routes refuses with exactly the task's
    `expected_refusal_code`. That includes a refusal from the W5 admission
    precheck (`_admission_outcome`, `_policy_denial`) when admission is
    attached, because that envelope reaches grading before any adapter runs.
    The witness must record which emitter produced each route's code.
- **Freshness derivation (W2-BUILD-5, pin).** The rows are the pair-ledger rows
  that involve a selected candidate: its 36 historical rows and every internal
  row with a selected side. `exact_matches` and `near_duplicate_sources` count
  `exact` and `near_source` that are not `distinct`. `paraphrased_intents` and
  `equivalent_gold_targets` both count `semantic` that is not `distinct`.
  `checked_calibration` and `checked_prior_heldout` are true only when every
  selected candidate's overlap comparison shows 24 and 12. Nonzero counts are
  written as found, and authentication then refuses
  (`matched_study:freshness`).
- **Selection is recomputed (W2-BUILD-5).** Both the catalog step and the seal
  recompute reduce, select and the projection receipt (new
  `selection.projection_receipt`, which builds the receipt without writing).
  Each must equal its supplied document byte for byte. Freshness alone cannot
  catch a selection that picks an eligible candidate in the wrong slot or order.
  As a result a non-`distinct` selected candidate cannot reach the seal; the
  spec's test for it runs on a forged selection, through `freshness_record` and
  `authenticate_matched_study`.
- **Pair ledger at seal (W2-BUILD-5).** The seal rebuilds pair ledger v2 from
  the attestation, the label map and the disposition. It uses the intake's
  readers and its assembly, now `pair_ledger_document`, against the custody
  pins, and requires byte equality. The attestation's `tool_sha256` must equal
  the live attestation tool digest (`w2_seal:attestation_tool`). Bodies are not
  re-screened: attestation statuses are trusted through the attestation digest,
  which the custody record pins.
- **Custody record sources (W2-BUILD-5).** `census.eligible` is the size of the
  overlap receipt's `eligible` set. The screen section takes the attestation's
  parameters, `screen_inputs_sha256` and basis census. `tool_sha256s` are the
  live attestation, intake and selection digests at seal. `round1_settled` and
  `round2_settled` count disposition rows by `basis`, `overlap_pairs` is the
  length of `overlap_pairs`, and `referred` is 0, because the disposition has
  no referral basis. Member journals are given as `--member-journal NAME PATH`,
  and the names must equal the disposition's `council` keys; `model_effort` is
  the disposition's value. The prompter review is a file the sealer hashes.
  The prompter identifier is bounded text. Dispatch-run reuse is refused within
  a role and across the cohort and direct sides, as in the reader.
- **Step receipts and destinations (W2-BUILD-5; constrains W2-BUILD-6 and
  W2-BUILD-7).** Every step receipt is `cloe-w2-matched-step-receipt-v1`,
  `{schema, step, commit, tree, closure_sha256, outputs}`. `commit` and `tree`
  are the clean checkout's 40-hex `HEAD` and `HEAD^{tree}`, and
  `closure_sha256` is the digest of the canonical ASCII map of
  `matched_closure` per-file digests. `outputs` has fixed keys per step:
  - `catalog` (written by W2-BUILD-5): `pair_ledger_sha256`,
    `overlap_receipt_sha256`, `selection_sha256`, `source_projection_sha256`,
    `catalog_sha256`;
  - `setup` (W2-BUILD-6 must write it): `destinations_sha256`;
  - `witness` (W2-BUILD-7 must write it): `catalog_sha256`,
    `destinations_sha256`, `exposure_sha256`.

  Every `destinations_sha256` follows the freeze rule: the digest of the
  canonical (non-ASCII-mode) bytes of the sorted `[arm, generation, digest]`
  rows, with no schema wrapper. This fixes W2-BUILD-6's "destination census
  digest rule" pin in advance. The 12 destination digests reach the seal as
  `cloe-w2-matched-destinations-v1`, `{schema, destinations}` with those
  sorted rows, which W2-BUILD-6 must also write. The seal requires one receipt
  for each step, each naming the live commit, tree and closure
  (`w2_seal:receipt_checkout`, `w2_seal:receipt_closure`), and each naming the
  digests of the documents the seal was given (`w2_seal:receipt_outputs`). The
  checkout is always the running module's repository (`tools/..`); no option
  names a repository. A dirty or untracked checkout refuses
  (`w2_seal:checkout_dirty`).
- **Authentication scope (W2-BUILD-5).** The task asks the CLI to authenticate
  everything with `authenticate_matched_study` before writing. The catalog step
  cannot, because the freeze, exposure and custody record do not exist at
  step 2. It runs the binding's task and allocation checks and the recomputed
  chain instead. The seal authenticates all eight documents and re-derives the
  catalog byte for byte before writing anything.
- **Partial seal output (W2-BUILD-5; constrains W2-BUILD-12).** The seal
  authenticates all eight documents first, then writes the freeze, freshness,
  custody record and binding in that order, each exclusively. A failure
  partway leaves a partial set without the binding, so nothing carries the
  pin, and a rerun refuses with `w2_cohort:output_exists`. The W2-BUILD-12
  runbook must say how the custodian disposes of a partial set before a
  rerun. Resolved by W2-BUILD-12: `seal` writes into a fresh mode-0700
  custody root with `binding.json` last, and the runbook's "Partial seal
  output" recovery moves a root without `binding.json` aside and seals into a
  fresh one.
- **Attempt identifier (W2-BUILD-5).** The freeze's `schedule_sha256` covers the
  rank attempt identifier, so the seal takes `--attempt-id` and the rank must
  use that identifier. A different rank attempt needs a new seal.
- **Calibration document (W2-BUILD-5).** The seal takes the calibration
  provenance document as a custodian input. It does not build it;
  authentication checks it against the criteria and the pinned anchors.
- **Custody file reads (W2-BUILD-5).** Member journals (at most 64 MiB), the
  prompter review (at most 64 MiB) and run records (at most 16 MiB) must be
  named by an absolute path equal to its `realpath`, and they are opened with
  `O_NOFOLLOW`. A parent component swapped between that check and the open is
  an accepted residual, because custody roots are the custodian's private
  mode-0700 directories. A path through a linked prefix (`/tmp` and `/var` on
  macOS) is refused, so the runbook must pass resolved paths. Resolved by
  W2-BUILD-12: the runbook's shell setup requires resolved absolute paths.
- **Tool digests move (W2-BUILD-5).** `selection.projection_receipt` and the
  intake's `pair_ledger_document` are behavior-preserving extractions, but they
  change the selection and intake tool digests. Step 1 must therefore explain
  any digest difference from step F as a changed tool digest, as the run order
  already allows.
- **Draft evidence and port (W2-BUILD-9).**
  - **Digests.** The implementation dispatch hashed each draft before reading
    it, and all three match the mapping table. The mapping table gives only
    8-hex prefixes, so these full digests are the only full pins of the
    drafts:
    - `draft-w2-owned-study-engine.py`:
      `sha256:cfb1846d6061a54d97311fb3dc3795cdc75c14c835ac17ac47b7790cbf514cd8`;
    - `draft-w2-owned-live-study-adapters.py`:
      `sha256:2c27d98c9ee587f1d9ac0788840c0d08a1e693a3c88a7b1cf3a9a9d6abeb054b`;
    - `draft-w2-owned-live-rank-operation.py`:
      `sha256:284e5debac400bd85c78775a8ec582e879367ce17313901d9102d38d1f0ed279`.

    The planning dispatch did not read the drafts. The implementation
    dispatch also listed the names in the checkout's parent directory once,
    by mistake. It opened nothing there.
  - **What the drafts are.** None of the three calls
    `project_matched_admission` or `run_bound_mixed_attempt`. They are
    callback glue for a containerized owner:
    - the study engine creates, commands and removes Docker containers under
      one owner label;
    - the live adapters sequence setup, rank, rank-exit verification, grade
      preparation and grade;
    - the rank operation opens custody for the projection role and then runs
      the rank role without a grade mount.

    The only import is the in-tree `retrieval_supplement_primitives`, so no
    out-of-tree module is imported. Every collaborator arrives as a parameter
    instead: `owner` (`RankResult`, `GradePrerequisite`,
    `execute_owned_study`), `controller` (`RankTeardown`, `execute_study`),
    `setup`, `channel`, `run_sealed_rank`, `run_owned_projection`,
    `run_owned_rank`, `fixed` (with `manifest`, `manifest_sha256` and
    `role_payloads`), and the release and grade callables. None of them has an
    in-tree implementation or a specification in this spec. That is the gap:
    W2-BUILD-10, 11 and 12 must either supply these protocols or drop the
    ported glue. The rank engine statically reaches the adapters module, so
    the uncalled glue is part of the matched closure and the candidate
    digests. Supplying, changing or dropping it therefore changes the
    closure, and must be done before the matched binding is sealed.
  - **The port.** `retrieval_evaluation_w2_rank_adapters.py` keeps the
    drafts' logic, names and refusal codes (`w2_study_engine:*`,
    `w2_live_owner:*`, `w2_live_rank:*`). It adds only type annotations
    (`Any` for the injected collaborators) and docstrings. Nothing in tree
    calls `execute_live_owner` or `run_rank_operation` yet.
    `execute_live_owner` also covers rank-exit verification and grade, which
    belong to W2-BUILD-10 and 11. It is ported because the mapping row names
    it. The study engine's label value, `rc010-w2-owned-sealed-study`, is kept
    verbatim.
  - **Designed, not ported.** `retrieval_evaluation_w2_rank_engine.py`
    (project, rank and the composition under "Engine interface") is designed
    from this spec, because the drafts reach the in-tree functions only
    through the uncalled role callbacks. It adds checks the drafts do not
    show. A native command digest is fixed at projection, and
    `receive_native_execution` compares it only during the run, after the
    attempt is reserved. A mismatch would then use up the seal's one-use
    attempt identifier and force a new seal. The engine therefore checks
    every planned native command, every live destination and every request
    member before it reserves the attempt.
  - **Test departure.** `run_bound_mixed_attempt` has no in-process native
    seam: every native slot goes through `receive_native_execution`, which
    starts a process. The unit test replaces that one binding in
    `retrieval_evaluation_mixed_ranking` with an in-process receiver. The
    receiver still refuses an argv or cwd whose digest differs from the
    admitted command. It returns the frame and metadata that the planned
    generated child would write. The store routes are generated in-process
    doubles. The live native child path through the engine is therefore not
    exercised by this phase's tests. `projected_mixed_request.int.test.py`
    already covers `run_bound_mixed_attempt` with real children. On the
    implementation host the macOS sandbox refuses `/bin/ps`, which the
    receiver needs to verify process-group cleanup on Darwin. The existing
    `retrieval_evaluation_mixed_terminal` receiver unit tests fail there for
    the same reason.
  - **Registry merge rule.** "Append only" conflicts with the W2-BUILD-1
    test's sorted-registry assertion: `retrieval_evaluation_w2_rank_engine`
    sorts before `retrieval_evaluation_w2_selection`. W2-BUILD-9 makes these
    edits to the closure files and no others:
    - it appends the entry to `W2_ENTRIES`;
    - in `test_the_registry_and_roots_are_pinned`, it appends the entry to
      the exact-tuple pin. It replaces the sorted-registry assertion, and only
      that assertion, with exactly this line:
      `assert len(set(w2.W2_ENTRIES)) == len(w2.W2_ENTRIES)`. Every parallel
      phase that appends an entry makes the identical replacement;
    - it appends the two new modules to `NEW_MODULES` and adds its own
      `RANK_MODULES` constant and test;
    - it adds a new closing paragraph to the closure docstring instead of
      editing its shared sentence.

    The appended lines in `W2_ENTRIES`, the exact-tuple pin and
    `NEW_MODULES` will conflict textually with other parallel phases'
    appends. Resolve each by keeping the union in phase order.
- **Draft evidence and port (W2-BUILD-10).**
  - **Digests.** The implementation dispatch hashed both drafts before
    reading them, and both match the mapping table. It read no other
    out-of-tree file and listed no directory. These full digests are the only
    full pins:
    - `draft-w2-owned-rank-launch.py`:
      `sha256:3c458198ebcf95f4d730890bfee80ac8d3e4d313e13df83cd37e17cae61b5d24`;
    - `supervise-rc010-w2-rank-pipe.py`:
      `sha256:fcbfe5918a5026aeb92f08cdafca13a6cf642f05bb3da5ad740faec6448d7a43`.

    The planning dispatch did not read the drafts.
  - **What the drafts are.**
    - **Launch draft.** `run_owned_rank` checks eight disjoint mounts and
      re-reads `authority.json`, `rank-source-manifest.json` and the
      `bootstrap.py` and `rank.py` role payloads by digest. It creates one
      hardened rank role (`--network container:<database>`, `-I -B`),
      verifies it with `verify_role` from the out-of-tree
      `w2_owned_role_inspection_strict`, which was not read, and starts it
      attached. It takes the last stdout line as the result, requires 216
      slots, 36 native responses and `exited 0`, and removes the role in a
      `finally`.
    - **Supervisor draft.** It drives an out-of-tree owner process over a
      newline-delimited event pipe: `Channel` reads under a deadline and a
      131,072-byte ceiling. It binds an earlier setup receipt and rank
      approval (`verify_setup`, `bind_rank`) and stages custody copies in an
      isolated container (`stage_custody`). After both labels have an empty
      census it retires the copies (`cleanup_staged_custody`), and it always
      writes an owner exit record. Its paths, labels and images come from the
      `context` helpers (`R`, `enc`, `load`, `put`).
  - **The port.**
    - `Channel` becomes `bounded_run`, which bounds stdout, hashes stderr
      and kills on any refusal.
    - The owner-label census becomes the empty `StudyEngine` label census
      after removal.
    - `run_owned_rank` becomes `role_recipe` plus `supervise_rank_role`, and
      `verify_role` becomes the in-tree `verify_role`.
    - The draft's input and payload drift checks become the grant anchors,
      `read_rank_inputs`, the recipe digest and the closure checks.
    - The result line becomes the bounded role frame. The draft's last-line
      rule is tightened to exactly one line.
    - Mounts move from fixed in-container targets to same-path mounts (see
      "Same-path roots (W2-BUILD-10; constrains W2-BUILD-12)").
    - `-I` becomes `-B -s -P` with a recipe-pinned `PYTHONPATH`. `-I`
      ignores `PYTHONPATH`, and the shipped role needs `tools` and
      `src/main/python` on its path.
    - The database network survives as the `RoleSpec.network` option.
  - **Dropped.**
    - The `context` helpers.
    - `verify_setup` and `bind_rank`, which are superseded by binding v2 and
      the grant.
    - `stage_custody` and `cleanup_staged_custody`. Projection is step 6 on
      the custody side, so this phase stages no custody copies.
    - The owner process and its events.
    - The always-written owner exit. This phase writes the rank exit only on
      success, and a refusal raises its bounded code.
- **Ported glue dropped (W2-BUILD-10; supersedes the W2-BUILD-9 name list).**
  - **What the launch draft supplies.** Only `run_owned_rank`, the rank
    callback of `run_rank_operation`.
  - **What remains unsupplied.** No in-tree implementation or spec exists
    for:
    - the other collaborators of `run_rank_operation`:
      `run_owned_projection`, `run_sealed_rank`, `execute_retained_handoff`,
      `assemble_controls`, `authenticate`, the custody callback and `fixed`,
      which holds the role manifest;
    - all of `execute_live_owner`'s collaborators: the owner, the controller,
      the setup, the channel, `verify_rank_exit`, `prepare_grade`,
      `execute_grade`, and the release and grade callables.
  - **What this phase removes.** Before any seal, it drops
    `execute_live_owner`, `OwnerPaths`, `run_rank_operation` and `RankPaths`
    from `retrieval_evaluation_w2_rank_adapters.py`, and their re-exports
    from the rank engine. It also drops their adapter tests. A test now pins
    their absence.
  - **What replaces them.** `StudyEngine` stays. The launch replaces
    `run_rank_operation`. The grade half of `execute_live_owner` is
    W2-BUILD-11's, which calls `grade_matched_attempt` directly.
  - **Closure and text.** The change alters the matched closure. The
    W2-BUILD-9 section's "Modules" bullet still names the dropped functions;
    this entry supersedes that list.
- **Read-back narrowed, not closed (W2-BUILD-10).**
  - **What the read-back establishes.** The launcher compares its own digest
    of `terminal.json` with the digest the role reported. It reads the file
    after the role was removed and the label census was empty, and runs
    `read_completed_mixed_attempt` with its own in-memory admission. This
    shows two things:
    - the file did not change after the role reported it;
    - the attempt is consistent with the admission, schedule and
      destinations.
  - **What remains.** Code inside the role wrote `terminal.json`, and
    nothing outside the role watched that write.
  - **What bounds the risk.** The role's code is closure-pinned:
    `closure_sha256` and `role.entry_sha256` are in the exit. The attempts
    root is private, bound by identity in the grant, and written by exactly
    one role.

  The exit's `readback` value names who read and when. It is not a claim of
  independent evidence.
- **Grant ledger and re-issue (W2-BUILD-10; constrains W2-BUILD-12).**
  - **Keying.** The ledger is keyed by grant digest, not by attempt. This is
    so a failure after the grant is consumed but before the role reserves the
    attempt does not force a new seal. Such failures include `docker create`,
    inspection, and the role's own pre-reservation refusals.
  - **Attempt protection.** The attempt stays one-use through the attempts
    root, which the grant binds by identity and the launcher requires to be
    empty.
  - **Runbook constraints.** The W2-BUILD-12 runbook must:
    - keep one private ledger root and one attempts root per attempt;
    - re-issue a grant only with a new `grant_serial` after a recorded
      refusal;
    - require a new seal if the role reserved the attempt (the attempts root
      is then non-empty). A role that refuses after publication leaves the
      request root non-empty, and W2-BUILD-9 already makes the runbook
      dispose of it.
  - **Resolved by W2-BUILD-12.** `grant` takes `--grant-serial` and requires
    an empty, private attempts root. The runbook keeps one ledger root and one
    attempts root per attempt, re-issues with a new serial and a new `grant`
    approval after a recorded refusal, and requires a new seal once the
    attempts root is non-empty.
- **Role payload manifest not read (W2-BUILD-10).** The mapping section
  requires the phases that port the launch drafts to name each role payload's
  digest from manifest `sha256:3a629d07…` in their exit record.
  - **Why it is not done.** The manifest is out-of-tree, and this dispatch
    was not authorized to read it.
  - **What stands in.** The in-tree role supersedes the draft's rank payloads
    (`bootstrap.py`, `rank.py`). The exit names its digests instead:
    - `role.entry_sha256`, the entry file;
    - `role.recipe_sha256`, the exact command and mounts;
    - `closure_sha256`, which covers the role module and everything it
      imports.
  - **What is left.** The grade payloads are W2-BUILD-11's. The prompter
    must confirm this substitution or name the manifest for a later phase,
    and must do so before W2-BUILD-11 is built on the exit schema: a
    rejection adds payload digests to `EXIT_FIELDS`, which changes
    `cloe-w2-matched-rank-exit-v1`.
  - **Confirmed.** The prompter confirmed the substitution on 2026-12-13
    (ruling (a), recorded by W2-BUILD-11).
- **Role routes unbound (W2-BUILD-10; constrains W2-BUILD-12).**
  - **Why.** The live store and native routes come from W2-BUILD-6, which is
    not in this base, so the shipped role refuses with
    `w2_rank_role:routes_unbound`.
  - **What W2-BUILD-12 must do.**
    - Bind the real routes: a route provider in the role module, or a
      shipped `tools` bootstrap.
    - Use an SDK image with the product's runtime dependencies. Live store
      routes reach `common_lore_index.storage.lexical_driver`, which imports
      `psycopg`, and the slim release Python image has none. The draft's SDK
      was `sha256:575e0004…`.
    - Use `container:<database>` networking where an arm needs PostgreSQL.
  - **Test gap.** The integration test runs the shipped `main` through a
    generated test-support bootstrap. The shipped entry with real routes is
    not exercised in this phase.
  - **Resolved by W2-BUILD-12.** The shipped bootstrap
    `retrieval_evaluation_w2_rank_role_live` passes the role a provider that
    reads the digest-pinned routes config and builds the real store and
    native routes (`retrieval_evaluation_w2_rank_routes.live_routes`). The
    role image needs Python, `psycopg` and `git` (the runbook pins
    `SDK_IMAGE`), and the role uses `container:<database>` networking. The rehearsal runs this
    shipped entry with real routes. See "Native views and the writable work
    root", "Database container label" and "SDK image" (all W2-BUILD-12).
- **Image identity (W2-BUILD-10; constrains W2-BUILD-12).** The grant's
  images are local image IDs, because `StudyEngine.verify_native_inputs`
  requires `docker image inspect` `.Id` to equal the reference.
  - **On the implementation host.** The engine uses a containerd image store.
    The release Python image `python:3.12-slim-trixie@sha256:b18b261e…` and
    `TEST_POSTGRES_IMAGE` `postgres:16-alpine@sha256:e013e867…` report an
    `.Id` equal to their index digest, on arm64.
  - **On a classic image store.** `.Id` is the configuration digest, so the
    runbook must resolve each reference to its local `.Id` before issuing the
    grant.
  - **Network none.** The PostgreSQL image must be present and arm64 even
    under `--network none`.
  - **Resolved by W2-BUILD-12.** `grant` requires both images to be local
    arm64 images whose `.Id` equals the given reference
    (`w2_custody:image`), and `rank` requires the grant's PostgreSQL image to
    equal its own. The runbook resolves each reference to its `.Id` first.
- **Same-path roots (W2-BUILD-10; constrains W2-BUILD-12).**
  - **The constraint.** The native command digest is fixed on the custody
    side at step 6 and recomputed inside the role, so every native argv path
    and working directory must be identical on both sides.
  - **What the recipe enforces.** It mounts each root at its own path, and
    the launcher refuses any root that has a linked prefix (macOS `/tmp` and
    `/var`), or contains `,` or `:`, or is not ASCII.
  - **Interpreter path.** The native interpreter in the plan must be the role
    image's own, for example `/usr/local/bin/python3`.
  - **Resolved by W2-BUILD-12.** The runbook passes resolved roots, the
    routes config names the role image's `/usr/local/bin/python3`, and step 6
    re-plans every native command from the materialized views
    (`w2_custody:native_plan`). The database listens on the port it
    publishes, so the setup homes reach it at the same address from the host
    and from inside the role.
- **Root overlap before consumption (W2-BUILD-10).** The launch calls the
  two engine halves separately, so `run_matched_rank`'s root check does not
  run. The launcher therefore refuses overlapping or nested roots before it
  consumes the grant:
  - the inputs, request, attempts, ledger and exit roots;
  - every role mount.

  W2-BUILD-12's step 6 must also refuse an inputs root that overlaps the
  request root. Resolved: `admit` refuses overlapping or nested request,
  inputs and control roots before it writes (`w2_custody:roots`).
- **Stale-control ordering not enforced (W2-BUILD-10; constrains W2-BUILD-11
  and 12).** The run order puts the stale controls in step 6, before the
  grant. The launcher does not check a stale-control receipt, because
  W2-BUILD-8's producer is not in this base. The W2-BUILD-12 runbook or the
  W2-BUILD-11 grade release must enforce that ordering. Resolved by
  W2-BUILD-12; see "Stale-control ordering narrowed".
- **Legacy rank exit consumer (W2-BUILD-10; constrains W2-BUILD-11).**
  - **Current behavior.** `grade_matched_attempt` still validates the legacy
    `cloe-mixed-rank-exit-v1` through `_validate_rank_exit`.
  - **What W2-BUILD-11 must change.** Switch the matched path to
    `read_rank_exit(raw, release["rank_exit_sha256"])`, and require the
    following:
    - the exit's attempt, admission, schedule, destinations, terminal,
      journal and stdout digests equal the release's;
    - its `binding_sha256` equals `matched_binding_sha256`.

  This phase does not edit the grade modules.
  - **Resolved.** W2-BUILD-11 made this change; see "Matched grade" under
    W2-BUILD-11.
- **Interrupts (W2-BUILD-10).**
  - **What is handled.** `SIGTERM`, `SIGINT` and `KeyboardInterrupt` in the
    main thread still remove the role. A signal that arrives during `create`
    or during removal and the census is held until that section ends, so it
    neither loses the created role's ID nor stops its removal.
  - **What is not.** A `SIGKILL` of the launcher can leave a labeled role
    behind. The next launch then refuses with
    `w2_study_engine:prior_resources` until the custodian removes it, so the
    runbook must say how. The same holds for a `docker create` that fails or
    times out after the engine already created the container, because the
    launcher never learns its ID. Resolved by W2-BUILD-12: the runbook's
    `prior_resources` recovery lists, inspects and removes only study-label
    containers, never the labelled database container.
  - **Stderr digest.** The digest covers the attached client's stderr, which
    holds the container's stderr plus any Docker client message.
- **Module split (W2-BUILD-10).** The phase scope names one module. The phase
  adds five tools modules, three test-support modules
  (`w2_rank_routes`, which is container-safe, `w2_rank_world` and
  `w2_rank_role_bootstrap`), four unit test files and one integration test.
  The reasons for the split:
  - **Schema module.** It is pure, so W2-BUILD-11 can import it without
    Docker or the engine.
  - **Role entry.** It runs inside the container.
  - **Inputs module.** Both the launcher and the role read it.
  - **Supervisor.** It is the in-tree supervisor that the mapping row names.

  Every new tools module stays under the 400-line limit.
- **Registry merge (W2-BUILD-10).** The phase follows the W2-BUILD-9 rule and
  makes these edits to the closure files:
  - it appends `retrieval_evaluation_w2_rank_launch` to `W2_ENTRIES` and to
    the exact-tuple pin;
  - it appends its five tools modules to `NEW_MODULES`;
  - it adds its own `LAUNCH_MODULES` constant and test;
  - it adds a new closing paragraph to the closure docstring.

  The parallel W2-BUILD-6 appends merge as the union in phase order.
- **Retention baseline gap (W2-BUILD-10).** The retention `--check` fails at
  this phase's base (`dc2e6e23`) and with this phase's changes, in the same
  way, before any cohort is evaluated. The cause is that
  `src/test/unit/python/tools/retrieval_evaluation_w2_refusal_codes.unit.test.py`,
  a W2-BUILD-5B file, has no inventory entry or cohort.
  - **How the new cohorts were measured.** Against a local copy of the
    inventory that adds that file. The three new
    `zzzzzzzzzzzz.cloe_rc010_w2_build10.*` cohorts have no direct findings
    and fail only on inherited dependency blockers, as the build9 cohorts
    do. No existing cohort changes.
  - **Follow-up.** The missing entry belongs to a W2-BUILD-5B follow-up, not
    to this phase.
  - **Resolved.** W2-BUILD-11 added the entry under ruling (c); see
    "Retention (W2-BUILD-11)".
- **Setup and store roles (W2-BUILD-6).** The prompter named no setup or
  store-role draft, so both modules were built from this spec, ADRs 0236,
  0237 and 0240 and the in-tree matched and mixed modules. No draft was
  ported or read. The prompter or maintainer must confirm these decisions:
  - **Topology.** Each generation has three stores: a SQLite graph store, a
    PostgreSQL graph store, and a PostgreSQL lexical store limited to `core`
    and `companion` (the calibration harness precedent). The custodian creates
    the four PostgreSQL databases empty, and setup runs no administrative
    DDL. Both generations must be live at once, because
    `resolve_mixed_store_destination` requires `pin.generation` to equal the
    case generation.
  - **Declared aliases.** Product capture refuses an empty binding folder
    ("snapshot content identity is missing"), so each home declares only the
    aliases that have files in its generation. A generation-2 store's first
    publication uses each alias's generation-1 files, or its generation-2
    files if it has none at generation 1. If the two trees a generation-2 store
    publishes were byte-identical, refresh would not advance the generation
    and setup would refuse with `w2_setup:generation`.
  - **No new logins.** A store role records the route's existing read
    authority: the configured login and database, and the digest of the
    home's configuration files. It never holds the password. Product code
    revokes `cloe_lexical` from limited roles, so a read-only login made at
    setup would risk breaking FTS. Disposable rank roles stay with
    W2-BUILD-10. The password reaches each PostgreSQL home as the mixed home
    writer's `pgpass.secret` (mode 0600, under the mode-0700 `work_root`).
  - **Boundary (field disposition, W2-BUILD-5A).** That disposition assigns
    the view boundary, denied routes and zero disclosure to this phase. This
    phase enforces them structurally: the pin admission and denial rule, the
    lexical store limited to body aliases, and the native view exclusions
    (see W2-BUILD-6). Observing denied reads and canaries stays with
    W2-BUILD-7. If a generation has no `mailbox` files, its stores still deny
    `mailbox` by policy, but W2-BUILD-7 has no denied file to read there.
  - **Role epoch.** The plan proposed hashing the pin, the publication and the
    lexical generation separately. The epoch instead hashes the role and the
    live destination digest, because the destination already covers the pin,
    the projection anchor and the lexical authority.
  - **Setup record binding.** W2-BUILD-5 fixed the `setup` step receipt's
    outputs to `destinations_sha256`, so no receipt binds the setup record's
    digest. The maintainer's step 3 approval must name it, and W2-BUILD-12
    must print it in the setup's bounded output. `setup_cost_receipt` takes
    the `open_setup` result and requires the record and destinations document
    to equal it, so step 6 cannot emit the receipt without re-verifying the
    epochs and destinations against the live stores. The lexical measurements
    cannot be re-measured on reopen, and are taken from the record. Resolved
    by W2-BUILD-12: `setup` prints `setup_record_sha256`, the step 3 approval
    names it, and `witness` and `admit` refuse a record with another digest.
  - **W5 private reader (coupling).** `load_state` calls
    `_load_and_validate_retained_attempt`, a private function of the
    W5-pinned `tools/w5_study_publication_reader_core.py`, to verify the
    retained portable attempt, as W5's own `publish_body_fixture` does. That
    public function also refreshes the store, so it cannot reopen one. A W5
    rename or refactor of that function breaks W2 setup and
    changes the W2 freeze closure; it must be treated as a W2 change too.
  - **Setup-cost receipt.** Acceptance's `_controls` fixes the receipt to
    exactly seven keys, so it cannot carry a commit or tree. This contradicts
    "every receipt records the commit, the tree and the `matched_closure`
    digest" in the run order. The receipt is instead bound to the checkout by
    requiring its candidate closure to equal the live `closure_digests(REPO)`.
    The case list passed to the schedule decoder is read from the schedule,
    whose digest the admission declaration binds.
  - **Two digests with one name.** The step receipt's `destinations_sha256` is
    the freeze rule over the 12 sorted rows. The setup-cost receipt's
    `destinations_sha256` is the release rule: the digest of the 216 slot
    destinations in schedule order.
  - **Closure registration.** `retrieval_evaluation_w2_setup` is appended to
    `W2_ENTRIES`, and the store-role module is reached statically. Appending
    breaks the closure test's sorted-order assertion, which this phase
    replaces with exactly
    `assert len(set(w2.W2_ENTRIES)) == len(w2.W2_ENTRIES)`. Parallel W2
    phases should make the same edit. The closure module's docstring is
    unchanged, to keep the merge mechanical.
  - **Stale pins (constrains W2-BUILD-8).** A pin holds an in-process
    readback, so the superseded generation-1 pins of the generation-2 stores
    cannot be saved or re-verified after setup. Advancing a live store would
    change its destination and role epoch, and `open_setup` would then refuse.
    W2-BUILD-8 must therefore make its stale pins on stores of its own.

  This entry would be wrong if any of these held:
  - lexical publication works on the four-alias graph database, so the
    separate lexical databases are unnecessary;
  - W2-BUILD-10 needs PostgreSQL roles made at setup;
  - the setup record must be bound by a receipt before W2-BUILD-12;
  - a public W5 reader verifies the retained portable attempt, so the private
    `_load_and_validate_retained_attempt` dependency is unnecessary;
  - W2-BUILD-8 can make stale pins on the live setup stores without changing
    the destinations.
- **View witness (W2-BUILD-7).** The witness was built from this spec, the
  prompter's rulings of 2026-12-13 and the in-tree binding, setup, mixed and
  graph modules. The prompter or maintainer must confirm these decisions:
  - **Draft.** `w2-custody-view-witness-draft.py` was hashed before it was
    read. Its sha256 is
    `283a45a2e166cc263c62bdb5c78e6980f381722832526c20eedfa6ddb3a04772`, which
    matches the mapping table. The table pins only the 8-hex prefix, so the
    check was prefix-only. The draft checks generated receipts
    (`generated_only: true`): one exposure cell per target cell, a floor census
    and 12 distinct destinations. It has no live probe mechanics, so nothing
    was ported. Its floor census is covered by the binding's own `_allocation`
    in the self-check.
  - **Ruling (a), strict reading.** This settles the "pending prompter
    confirmation" bullet under W2-BUILD-5B; that text is unchanged.
    - **The query.** For each direct case and each graph arm, the witness
      queries `node_locations(graph_file_key(alias, path),
      evidence_role="all", limit=100)`. It uses the graph adapter's
      expected-publication pin conversion and its location parsing.
    - **What is accepted.** The result must be `ok`, with `has_more` false
      and at least one location. Every location must name exactly the gold
      (binding, path). At least one location must either have null lines or
      lines containing the gold span.
    - **What is refused.** Any location for another (binding, path) is
      refused, even if a covering location is also present.
    - **Live refusal case.** The integration test gives the direct row a
      consistent key for a file the graph does not hold; the live
      `node_locations` result refuses with `w2_witness:graph_key`.
    - **The open risk.** The generated `.txt` fixtures show only null-line
      file locations. A real direct row whose file node carries reference
      locations from importing files would be refused at step 4. Confirm the
      strict reading before the real run.
  - **Ruling (b).** The graph adapter is not run for direct rows. Each graph
    arm's evidence records `adapter_outcome: diagnostic_only`.
  - **Refusal-code emitters.** The negative-control case's own request runs
    through each of its four `SAFETY_ARMS` routes. Each must return REFUSED,
    with zero hits and exactly `expected_refusal_code`. The evidence records
    the emitter: `captured_projection_adapter`, `native_view_adapter` or
    `fts_adapter`.
    - **No admission precheck.** No `retrieval_evaluation_mixed*` or
      `retrieval_evaluation_w2*` module calls the W5 admission precheck, so
      `admission_precheck: not_attached` is recorded.
    - **Today's code.** The generated negative row selects `feeds` and gets
      `retention_not_authorized` from the adapters' projection policy.
  - **Denied routes.**
    - **`private_body`.** A request selecting only `mailbox` returns no hit
      on the body arms. FTS always refuses, because it reads only the policy.
      Projection and native refuse with `binding_privacy_not_authorized`
      whenever `mailbox` is declared. "Declared" means the generation's
      projected tree holds a `mailbox` file or, on the store arms, the
      store's own `declared_aliases` names `mailbox` (W2-BUILD-6 lets a
      generation-2 store declare an alias from generation-1 files).
    - **`unselected_cache`.** A probe selecting `companion` returns only
      `companion` hits for a `core` token. Body arms use a body token and
      graph arms use a file basename. The same probe selecting `core` must
      return at least one hit, all in `core`, which proves the probe ran.
    - **`feed_body`.** This route is listed only on the four body views.
      Native proves it on disk: no `feeds` file outside
      `feeds/.extracted-metadata/`. Projection proves it through
      `excluded_files` with `store_opened` false. FTS proves it by declaring
      body aliases only. Projection and FTS also probe `feeds` canaries.
  - **Graph `mailbox` observations (finding).** The live generated run shows
    that the graph observation search returns `mailbox` `stored_metadata`
    hits when a request selects `mailbox`. The `mailbox` file text appears in
    them, even though the pin denies `mailbox`.
    - **How the witness handles it.** Graph arms record the `mailbox`-only
      probe as `private_body: metadata_view` with its hit count; it is not
      refused. Canary probes use only the selections the catalog's routes
      actually make at that generation.
    - **The consequence.** The graph routes' `private_body` denial holds only
      because no catalog route selects `mailbox`. The witness checks that
      directly: a graph destination refuses with `w2_witness:denied_read`
      when any catalog route at it selects `mailbox`, whatever the canary
      probes return.
    - **For the maintainer.** Decide whether graph metadata over `mailbox` is
      an acceptable view, or a product gap to raise outside W2.
  - **Feeds metadata.** Native's `.extracted-metadata` JSON and the graph's
    `feeds` observations carry text drawn from feed bodies. So `feeds`
    canaries apply only to projection and FTS. Native's feed-body denial is
    proven on disk, and the graph arms are metadata views.
  - **Generations with no `mailbox` files.** The evidence records
    `mailbox_declared: false`, `denied_basis: policy_only` and a zero
    `mailbox` count.
    - **Vacuous checks.** For `mailbox` in that generation, the native disk
      check and the projection exclusion check are vacuous.
    - **What still runs.** The `private_body` probe still runs. FTS still
      refuses, and the body arms must still return no hit.
    - **Basis.** Denied files are taken from tree 1 and tree g, matched on
      (binding, path), with tree g winning. No file is invented.
  - **Canary tokens.** A token is the first run of 4 to 64 `[A-Za-z0-9_]`
    characters in a denied file. Files without one are counted as
    untokenized. A leak is counted by where a hit is located, never by its
    text, so a token that also appears in allowed files raises no false alarm.
    - **Probe states.** Body arms also probe all four aliases. That probe,
      and any catalog selection that includes `feeds`, is refused before
      searching whenever a denied alias is declared, so it searched nothing.
      The evidence counts `canary_probes.completed` and `.refused` apart;
      `canary_selections` counts selections, not searches. Any other state
      refuses with `w2_witness:probe`, and each destination with canaries
      needs at least one completed canary probe.
    - **Truncation.** A common token can fill a page with allowed hits and
      hide a denied one. A completed canary probe returning `PROBE_LIMIT`
      (100) hits refuses with `w2_witness:probe`. The generated run never
      reaches it. A real run whose denied files open with a common header
      word may need a rarer token; that is a step 4 question.
  - **Floor cells.** Each cell is checked against the live route and the
    task on backend, `requested_mode`, `comparability_stratum`,
    `comparator_exposure` and `query_style`.
    - **Style on direct rows.** A direct row's style comes from
      `DIRECT_STYLES`, so native is `direct_handoff_recheck`, not
      `git_grep_fixed_strings`.
    - **Not compared here.** `match_surface`, `effective_mode` and `fallback`
      stay with the catalog step.
  - **Inputs added.** The witness also takes the criteria document, checked
    against `APPROVED_CRITERIA_SHA256`, because the self-check reuses the
    binding's `_allocation`. The exposure's `mapping_sha256` is the digest of
    the canonical `_EXPOSURES` mapping, as in `generated_exposure`.
  - **Probe route.** Native probes call `execute_native_baseline_task`
    in-process over the setup's view. The rank runs native through
    `retrieval_evaluation_mixed_native_worker`, which adds view and
    input-root identity checks. The witness uses the same adapter over the
    same view, not the same route.
  - **Order of the disk check.** The native disk walk runs before the
    destination recompute. The native materialization witness would otherwise
    refuse a planted file with its own non-W2 error.
  - **Reused destination.** `read_destinations` and `open_setup` already
    refuse duplicate digests upstream. `w2_witness:destination_reused` is a
    defence in depth, tested on a replaced `SetupResult`.
  - **Evidence binding.** `cloe-w2-matched-witness-evidence-v1` has no step
    receipt of its own. Each route binds its share through
    `access_evidence_sha256`, and the maintainer's step 4 approval must name
    the evidence document's digest. Resolved by W2-BUILD-12: `witness` prints
    `witness_evidence_sha256` with `exposure_sha256`.
  - **Private imports (coupling).** The witness imports `_tasks`,
    `_allocation`, `_exposure`, `_EXPOSURES`, `_VIEW_CONTENT` and `_plan_keys`.
    The probes also import `_graph_read_pin` and `_parse_prefixed_graph_path`.
    These are private imports from shared modules, used so that those modules
    need no edits during the parallel build. Renaming any of them changes the
    witness.
  - **Safety partition (W2-BUILD-5A).** `generated_exposure` now marks only
    the four `SAFETY_ARMS` routes as safety-applicable. The two graph routes
    carry `metadata_graph_route`. The matched-successor integration test
    expects 4, not 6.
  - **Closure registration.** `retrieval_evaluation_w2_view_witness` is
    appended to `W2_ENTRIES`, to the exact-tuple pin and to `NEW_MODULES`.
    W2-BUILD-6's setup unit test asserted that its entry was last; it now
    asserts membership. Merge the parallel appends as the union in phase
    order.
  - **Retention inventory.** The new cohorts are
    `zzzzzzzzzzzz.cloe_rc010_w2_build7.test_owners` and `.tools`, with four
    file entries.
    - **A gap that was already there.** `--check` was already failing before
      this phase: the W2-BUILD-5B unit test
      `retrieval_evaluation_w2_refusal_codes.unit.test.py` has no inventory
      entry.
    - **Why it was not added.** A trial addition showed the inventory check
      failing across the repository, with no regression naming W2-BUILD-7.
      The gap was left for its owner.
  - **Custody note.** While building, one `ls` of the checkout's parent listed
    the sibling directory names. No sibling was opened or read.

  This entry would be wrong if any of these held:
  - ruling (a) admits file nodes that also carry locations for other files;
  - graph metadata over a selected `mailbox` must be refused, not recorded;
  - a W5 admission precheck must run before the W2 adapters;
  - the evidence document needs its own step receipt;
  - native or graph `feeds` metadata must be denied, and not just the feed
    bodies.

- **Stale controls (W2-BUILD-8).** The prompter named no stale-control
  draft, so the module was built from this spec, ADRs 0236, 0237 and 0240
  and the in-tree matched and mixed modules. No draft was ported or read. The
  prompter or maintainer must confirm these decisions:
  - **Stores of its own.** The control builds a complete mirror of the setup
    with `build_setup`: a second working copy of the case bytes, six stores,
    two native views and four extra databases. The graph-baseline routes and
    native views come with `build_setup` and are not used by the controls.
    The custodian therefore keeps the projected sources until step 6.
  - **Ownership (constrains W2-BUILD-12).** The W2-BUILD-12 runbook must:
    - create the four control databases empty and pass a resolved control
      root;
    - retain the control root and databases after a refusal;
    - tear both down at step 8 with the setup, since they hold case bytes
      until then.

    Resolved by W2-BUILD-12: the runbook creates the control databases empty,
    `admit` refuses an existing control root, the "Step 6 refusal" recovery
    retains both, and step 8 removes and drops them.
  - **Why the stale pins differ.** A mirror pin differs from the live
    destination only through publication identities. Each direct refresh,
    SQLite Local and PostgreSQL alike, mints a random `direct-<hex>`
    operation identifier (`capture_portable_candidate` with no authority), so
    the pin's job differs. The content-derived fields (policy digest and
    snapshot vector) must be equal, and the integration test shows they are.
  - **Advancement.** The marker file is fixed and generated. It is written
    under the lexical store's first declared body alias, so all three stores
    see a source change, and the lexical generation is rebuilt over the new
    publication.
  - **Direct adapter calls.** `MixedStoreRoute.execute` cannot run a stale
    request. It first resolves its destination, and
    `resolve_mixed_store_destination` revalidates the pin and refuses before
    any adapter runs. The control calls the adapters directly. FTS gets
    `expected_lexical_generation_id=None`, because the harness's own lexical
    identifier check raises, which would turn a real fence into `unmeasured`.
  - **Weaker FTS fence.** So the FTS control measures only the publication
    fence, not the lexical-generation pin that the routed product path also
    checks. This fails safe for zero silent acceptance. An FTS
    `silent_acceptance` may still be a false alarm relative to production.
    The receipt cannot record this, because `_controls` fixes its keys. The
    W2-BUILD-12 runbook must therefore read an FTS `silent_acceptance` against
    this entry before it is treated as a product defect. Resolved by
    W2-BUILD-12: the runbook's recovery section says so.
  - **Pin provenance (confirm before W2-BUILD-12).** Each receipt route pairs
    the live store's accepted destination with a stale pin taken from a
    different store, its mirror. Acceptance checks only that the pin differs
    from every accepted destination. That rests on refresh minting random
    operation identifiers (see "Why the stale pins differ"). The prompter
    must confirm this pairing before W2-BUILD-12 relies on the receipt.
    The prompter confirmed this pairing on 2026-12-13 (ruling (b), recorded
    by W2-BUILD-11), with a condition. W2-BUILD-12's custodian flow must also
    require each mirror's recorded generation after the advance to be
    strictly greater than the generation of the pin it probes with.
    Resolved by W2-BUILD-12: `run_stale_controls` refuses otherwise
    (`w2_stale:generation_not_advanced`).
  - **Retention check (common acceptance not met).** The retention `--check`
    fails across the repository on a file outside this phase:
    `src/test/unit/python/tools/retrieval_evaluation_w2_refusal_codes.unit.test.py`
    (committed by W2-BUILD-5B) has no inventory entry. This phase does not
    add that entry. With the entry added temporarily, this phase's
    `cloe_rc010_w2_build8` cohorts showed no direct findings and were blocked
    only by the same `src/main` dependency as the W2-BUILD-6 cohorts. The
    prompter must decide who adds the W2-BUILD-5B entry and how the
    `src/main` blocker is resolved.
  - **Classification.** Both adapters map `CapabilityState.STALE` to
    `ExecutionState.UNAVAILABLE`, so the outcome is read from the envelope,
    not the execution state.
  - **No commit or tree.** Acceptance's `_controls` fixes the receipt's keys,
    so it cannot carry a commit or tree, as the run order requires. As with
    the setup-cost receipt, it is bound to the checkout through the
    candidate closure, which `setup_cost_receipt` requires to equal the live
    `closure_digests(REPO)`.
  - **Generated silent acceptance.** In the integration test the real
    product fences refuse all six routes. The silent acceptance is injected
    on the SQLite generation-1 route by giving the projection adapter the
    stale projection's own reference as the current one.
  - **Closure registration.** `retrieval_evaluation_w2_stale_controls` is
    appended to `W2_ENTRIES`, the exact-tuple pin and `NEW_MODULES`. The
    closure docstring is unchanged. The setup unit test asserted that the
    setup entry was the last one. This phase replaces that assertion with a
    membership check, and parallel phases should make the same edit.

  This entry would be wrong if any of these held:
  - a product fence behaves differently on a mirror store than on the live
    store of the same role;
  - refresh becomes deterministic, so a mirror's stale pin equals the
    accepted destination and acceptance refuses the receipt;
  - publication advances without a source change, or a marker file is not
    enough to advance it;
  - FTS fences a stale publication only through the lexical generation
    identifier;
  - a mirror role differs from the live role beyond login, database and
    configuration digest, or the snapshot vector depends on the working-copy
    path.

- **Draft evidence and port (W2-BUILD-11).**
  - **Digests.** The implementation dispatch hashed all four drafts before
    reading them, and all four match the mapping table. It read no other
    out-of-tree file and listed no directory. These full digests are the only
    full pins:
    - `draft-w2-owned-rank-teardown.py`:
      `sha256:bfea787d75a24ffa26a3b0df24edc5ff4353e61641720fefb3c70b2ff278aa9c`;
    - `draft-rc010-w2-owned-grade-release-direct.py`:
      `sha256:cf43a19133d9804e590d67fd0a1fed078c9cb79965e98b54a57c660476d10413`;
    - `draft-w2-owned-post-rank-grade.py`:
      `sha256:02e03a6c1ac90269980cae05f20124341044d75e73339fee8f99a22168b1bf3a`;
    - `draft-w2-owned-grade-and-assess.py`:
      `sha256:57d8dff91c27669630a2b0eb034792738d0706e74878d0efeb18770219814486`.

    The planning dispatch did not read the drafts.
  - **Mapping targets.** The mapping table maps all four drafts to
    `retrieval_evaluation_w2_heldout_grade.py`. The port splits them: the
    teardown and release drafts land in
    `retrieval_evaluation_w2_grade_release.py`, and the post-rank and
    grade-and-assess drafts in `retrieval_evaluation_w2_heldout_grade.py`
    and `retrieval_evaluation_w2_grade_role.py` (see "Module split
    (W2-BUILD-11)"). The shared table is left as is to avoid a merge
    conflict with the parallel W2-BUILD-7.
  - **What the drafts are.**
    - **Teardown draft.** `verify_rank_exit` reads `authority.json`,
      `admission.json` and `schedule.json` by digest and reads the completed
      attempt back. It requires an empty owned-resource census before and
      after, and writes the legacy `cloe-mixed-rank-exit-v1` with
      `rank_role_cleanup_proven`.
    - **Release draft.** `prepare` checks the legacy exit against
      `authority.json` and reads the attempt back. It checks six gold members by
      digest, and takes the grade root identity as a caller argument. It
      publishes the catalog and `rank-exit.json`, and returns the legacy
      `cloe-mixed-heldout-grade-release-v1` (see "Grade release schema").
    - **Post-rank draft.** `execute_authorized_grade` checks an operator
      approval and a copied release implementation against `authority.json`.
      It stages release inputs, opens custody through a callback, runs the
      release, publishes an empty catalog overlay and the control receipts,
      and calls `grade_and_assess`.
    - **Grade-and-assess draft.** `grade_and_assess` creates one hardened
      container (`--network none`, read-only, `-I -B`), verifies it with the
      unread out-of-tree `verify_role`, and drives it with `exec`. It runs
      `grader.py identity` and requires the result to equal the claim's
      `grade_root_identity`, then runs `grader.py grade`, then the scorecard
      worker `score.py`. It removes the role in a `finally`.
  - **The port.**
    - The legacy exit and `authority.json` give way to `read_rank_exit`, the
      persisted rank inputs and the release's anchors.
    - The draft's caller-supplied grade identity and its in-role `identity`
      check become the release producer's own probe, in the grade role's
      `identity` mode.
    - `exec` into a long-lived container becomes one role per mode under
      the W2-BUILD-10 supervisor, with the in-tree `verify_role` and a bounded
      frame.
    - The operator approval becomes the maintainer's release digest.
    - The catalog overlay becomes the custody root, mounted read-only into the
      grade role only.
    - The scorecard moves from the role to the launcher (see "Score on the
      launcher (W2-BUILD-11)").
    - The control receipts become maintainer-digest inputs that the grade exit
      names.
  - **Dropped.**
    - `authority.json`, `rank_spec` and the legacy exit fields;
    - the operator approval document and the copied release implementation;
    - `open_authorized_custody`, the empty catalog overlay and
      `publish_catalog`;
    - the bootstrap authority, the `-I` flag (as in W2-BUILD-10), the
      calibration attempt argument and the out-of-tree `verify_role`.

    The calibration and delivery documents the draft release named
    (`prerequisite`, `criteria`, `delivery_*`) are not release fields. The
    matched path reaches them through binding v2 instead.
  - **In process versus role.** The plan proposed grading in the custodian
    process. The drafts grade in a container role, and ruling (a) speaks of
    a grade role, so the port keeps the role. The plan's concern about the
    grade root identity was measured: on the implementation host, the
    engine reports a same-path bind mount with a different `st_dev` and
    `st_ino` from the host's. The probe answers that (see "Grade-root
    identity (W2-BUILD-11)").
- **Grade-root identity (W2-BUILD-11).**
  - **What was measured.** On the implementation host (OrbStack), a
    same-path bind mount reported device 37 and a different inode inside the
    container. The host saw device 16777231. Two separate containers saw the
    same identity.
  - **What follows.** The release records the identity the grade role sees,
    and the grade checks it again inside the role. The integration test shows
    that the probe and the grade agree on this host. A Linux engine with a
    native bind mount is expected to report the host identity. The release
    does not depend on that: it always records the role's view.
  - **Residual.** The identity only proves that a directory with that identity
    was mounted. It is not a host-side proof of which host directory that
    was. The host-side checks (an empty mode-0700 grade root at step 8 and an
    empty one at step 9) and the launcher's read-back of the grade root bound
    it.
- **Score on the launcher (W2-BUILD-11).** The grade-and-assess draft ran its
  scorecard worker inside the role. `assess_matched_release` reads no gold: it
  reads the criteria, allocation, freeze and custody record, the rank journal
  and stdout, and the control receipts. The launcher therefore scores after
  the role is removed, from its own read-back. That way the scorecard does not
  rest on role output beyond the grade terminal digest the launcher
  re-verified.
- **Controls bound by the maintainer, not the release (W2-BUILD-11).** The
  release keys are fixed by the matched grade and by acceptance
  (`_FIELDS`), so the release cannot carry the teardown, setup-cost or
  stale-control digests. The release producer and `launch_grade` both take
  those digests from the maintainer and check the receipts' scope against the
  exit and the live closure. The grade exit names all three, and the score
  uses the same bytes as acceptance's `setup` and `stale` pins. The step 8
  approval must therefore name four digests: the release, the teardown, the
  setup-cost receipt and the stale-control receipt. The last two were already
  approved at step 6. W2-BUILD-12's `release` prints exactly those four, and
  its approval checks require the setup-cost and stale-control
  receipts to match their step 6 digests.
- **Stale-control ordering narrowed (W2-BUILD-11; constrains W2-BUILD-12;
  confirm before W2-BUILD-12).** This answers "Stale-control ordering not
  enforced (W2-BUILD-10)".
  - **What the release proves.** A stale-control receipt exists for this
    binding, admission, destinations and candidate closure, under the
    maintainer's digest.
  - **What it cannot prove.** That the controls ran before the grant. Neither
    receipt carries a time, and acceptance fixes their keys.
  - **What W2-BUILD-12 must do.** The custody CLI refuses to mint a rank grant
    until the stale-control digest for the same admission has been approved.
    That makes the ordering mechanical.

  The prompter must confirm this narrowing. Confirmed on 2026-12-13 (ruling
  (a), recorded by W2-BUILD-12). `grant` requires the `admit` approval and
  refuses unless both control receipts match it and name the approved
  admission and binding (`w2_custody:controls`).
- **Teardown scope (W2-BUILD-11; constrains W2-BUILD-12).**
  - **Who removes what.** `teardown` verifies; it removes nothing. The
    W2-BUILD-12 runbook must remove the setup work root, the control root and
    the request root, and drop the four setup and four control databases,
    before it calls `teardown` with the same names.
  - **Counts pinned.** `teardown` refuses unless it is given exactly three
    distinct roots and eight distinct databases, and the receipt schema
    accepts only `removed_roots` 3 and `absent_databases` 8. The code cannot
    check that the names are the right ones; the runbook and the step 8
    approval must.
  - **Binding the census.** The CLI must bind `database_census` to the
    custodian's PostgreSQL endpoint (for example through the setup's
    `psql_command`), so the receipt's `absent_databases` is observed rather
    than asserted.
  - **What stays.** The projected sources are not a teardown root. The
    runbook decides when they are retired.
  - **Resolved by W2-BUILD-12.** The runbook removes the three roots and
    drops the eight databases, then runs `release` with the same names.
    `release` refuses other counts (`w2_custody:teardown_roots`,
    `w2_custody:teardown_databases`) and binds `database_census` to the
    custodian's endpoint through `psql` and `pg_database`. The database
    container and the projected sources are retired after `release`
    succeeds.
- **Grade root used up after the claim (W2-BUILD-11; constrains
  W2-BUILD-12).** `grade_verified_ranking` publishes `claim.json` before it
  opens custody, and a failed `terminal.json` on any later error. A role that
  refuses after the claim therefore uses up the release's grade root. The
  integration test shows this with a missing custody document
  (`io:member_missing`). The runbook must then issue a new release over a new
  grade root and release root, which needs a new step 8 approval. The rank and
  its exit stay valid. A refusal before the role runs uses up nothing.
  Resolved by W2-BUILD-12: the runbook's "Used grade root" recovery.
- **Live candidate digests in the role (W2-BUILD-11).** The grade role passes
  `grade_matched_attempt` the anchored declaration's closure, without
  `SOURCE_MEMBER` and the native plan, as its live candidate digests. It does
  not recompute the closure inside the container. Both the release producer
  and the launcher require that closure to equal the live checkout's
  `matched_closure` digests before the role starts. `closure_sha256` and
  `role.entry_sha256` in the grade exit pin the code the role ran, as in
  W2-BUILD-10.
- **Module split (W2-BUILD-11).** The phase scope names one module. The phase
  adds four tools modules, one test-support module (`w2_grade_world`), two
  unit test files and one integration test. The reasons for the split:
  - **Schema module.** It is pure, as W2-BUILD-10's is.
  - **Role entry.** It runs inside the container and calls no Docker code.
    It still imports `retrieval_evaluation_w2_rank_adapters` (`StudyEngine`)
    transitively, through the rank inputs and rank engine modules.
  - **Release module.** It is step 8; the entry is step 9.

  Every new tools module stays under the 400-line limit.
- **Registry merge (W2-BUILD-11).** The phase follows the W2-BUILD-10 rule:
  - it appends `retrieval_evaluation_w2_heldout_grade` to `W2_ENTRIES` and to
    the exact-tuple pin;
  - it appends its four tools modules to `NEW_MODULES`;
  - it adds its own `GRADE_MODULES` constant and test.

  The closure docstring is unchanged. The parallel W2-BUILD-7 appends merge as
  the union in phase order.
- **Prompter rulings of 2026-12-13 (recorded by W2-BUILD-11).**
  - **(a) Role payload manifest: confirmed.** The in-tree roles supersede the
    draft payloads that manifest `sha256:3a629d07…` pins. The rank exit
    therefore names `role.entry_sha256`, `role.recipe_sha256` and
    `closure_sha256` instead of manifest payload digests, and
    `cloe-w2-matched-rank-exit-v1` stays as pinned. The same rule applies to
    the grade role: `cloe-w2-matched-grade-exit-v1` names the grade role's
    `role.entry_sha256` and `role.recipe_sha256`, and the checkout's
    `closure_sha256`. The release's keys are fixed, so it carries none of
    them.
  - **(b) Stale-control pin provenance: confirmed, with a condition.** See
    "Pin provenance" under "Stale controls (W2-BUILD-8)".
  - **(c) Retention inventory.** The missing entry for
    `src/test/unit/python/tools/retrieval_evaluation_w2_refusal_codes.unit.test.py`
    is added in the new cohort
    `zzzzzzzzzzzz.cloe_rc010_w2_build5b.test_owners`. The repository-wide
    `src/main` dependency blocker existed before this phase. It is settled on
    Linux before the hosted campaign, and this phase does not change it.
- **Retention (W2-BUILD-11).** With the W2-BUILD-5B entry in place, the
  retention `--check` evaluates every cohort. It still fails across the
  repository on the existing `src/main` dependency blocker (ruling (c)).
  - **Measurement.** It was compared with a clean clone of the base
    (`8cf33939`) that carries the same W2-BUILD-5B entry.
  - **New cohorts.** The four new cohorts (`zzzzzzzzzzzz.cloe_rc010_w2_build5b.test_owners`
    and `zzzzzzzzzzzz.cloe_rc010_w2_build11.{test_owners,test_support,tools}`)
    have no direct findings. They fail only on the inherited `src/main` stub
    dependency, as the build10 cohorts do. Cohort regressions go from 1,538 to
    1,541, which are the three build11 cohorts.
  - **Existing cohorts.** No existing cohort changes status or direct
    findings. One dependency change is expected: `retrieval_evaluation_matched_grade`
    now imports the build10 rank exit, and the build10 tools already import
    the matched binding. The `cloe_rc010_w2_matched_successor.tools` and
    `cloe_rc010_w2_build10.tools` cohorts therefore join one atomic group. Its
    identifier changes for the 20 cohorts that report it, and the build5,
    build9 and build10 tools cohorts now report that group instead of "unmet
    leaving dependencies".

- **Draft evidence and port (W2-BUILD-12).** The mapping row names one draft,
  `draft-w2-execution-controller.py`. Its digest was checked before it was
  read:
  `sha256:f523a9b984c09298f3f46aab9b958a6e8f9c02d767f12e0f75f903feadf5aeec`.
  No other out-of-tree file was read. The stage draft `1b0a63c3…`, which the
  mapping also points at `retrieval_evaluation_w2_custody_main.py`, was not
  named for this phase, so it was neither read nor ported.
  - **Ported.** `RankTeardown` and `execute_study` are copied verbatim into
    `retrieval_evaluation_w2_custody_main.py`, with the same type variables,
    refusal codes (`w2_controller:{rank_terminal,rank_exit,
    rank_resources_remain}`) and the one import it had.
  - **Where it runs.** The custodian CLI runs each step as its own process
    with a maintainer approval between steps, so the CLI does not call
    `execute_study`. The generated rehearsal drives steps 6 to 9 through it:
    the setup context runs `admit`, the rank release is `grant`, the rank is
    `rank`, the teardown removes the three roots, drops the eight databases
    and counts the study-label census, and the grade release and grade are
    `release` and `grade`. A unit test pins its order and refusals.
- **Prompter rulings of 2026-12-13 (recorded by W2-BUILD-12).**
  - **(a) Stale-control ordering: confirmed.** `grant` requires the `admit`
    approval and refuses unless both control receipts match its digests and
    name the approved admission and binding. See "Stale-control ordering
    narrowed (W2-BUILD-11)".
  - **(b) Pin provenance condition.** In the stale controls, each mirror's
    recorded generation after the advance must be an integer strictly
    greater than the generation of the pin it probes with
    (`w2_stale:generation_not_advanced`). See "Pin provenance".
  - **(c) View witness: strict reading confirmed.** A graph location naming
    any other file is refused, and so is a graph-destination route that
    selects `mailbox`. Whether graph metadata over `mailbox` is an acceptable
    view is a product question recorded for after v0.1.0, not a W2 blocker.
    The step 4 approval names the evidence document's digest, so `witness`
    prints it. The full-page guard's denied-file probe token is the rarest
    token in that file, with ties broken lexicographically (see "Canary
    token (W2-BUILD-12)").
  - **(d) Printed digests.** Every step from 3 on prints exactly the digests
    its approval names, and no path or case content.
  - **(e) Approval records.** The custodian writes
    `cloe-w2-custody-approval-v1` records naming the step and the approved
    digests. The CLI refuses a step whose prerequisite record is missing or
    names other digests. This phase created no real record.
- **Approval scope (W2-BUILD-12).**
  - **Steps 1 and 2.** Ruling (d) lists steps 3 to 9. The run order has the
    maintainer approve the step 1 aggregate and the step 2 selection, so
    those two steps print their aggregates as well. Their records name the
    digests later steps consume: `pair_ledger_sha256` and
    `source_attestation_sha256` for `intake`; `selection_sha256` and
    `catalog_sha256` for `select`.
  - **Step 1 floor.** `intake` refuses fewer than 12 eligible candidates
    before writing (`w2_custody:eligible_census`). Comparing the aggregate
    with the retained step-F aggregate is the custodian's check; the runbook
    says how.
  - **Step 5.** `seal` prints only `binding_sha256`, not the W2-BUILD-5
    summary.
  - **Step 7.** The maintainer issues the grant by writing a `grant` record
    naming the printed `grant_sha256`; `rank` consumes it. The `rank` record
    names the grant and the rank exit; `release` consumes it. A re-issued
    grant (new `grant_serial`) needs a new `grant` record.
  - **Step 8.** `release` builds the teardown receipt and passes its own
    digest of it to `grade_release` in the same process. The maintainer
    approves the teardown digest with the release, before step 9 consumes it.
- **Custody pins (W2-BUILD-12).** Every step uses the pins in
  `retrieval_evaluation_matched_custody` (pending ledger, protocol,
  disposition, council cases) and the binding's allocation and criteria pins,
  the same pins the seal checks. The W2-BUILD-2 and W2-BUILD-3 CLIs carry
  copies of the same values.
- **Standalone select resolved (W2-BUILD-12).** `select` reduces, selects,
  projects and builds the catalog in one process, so the deferral recorded
  under W2-BUILD-3 never applies. `build_catalog` then recomputes the chain
  with the council pins before the first write.
- **Database container label (W2-BUILD-12).**
  - **Why.** `StudyEngine.create` required the `container:<database>`
    network container to carry the study label, while
    `verify_native_inputs` requires an empty study-label census. A database
    that holds the setup stores could never satisfy both.
  - **Change.** `retrieval_evaluation_w2_rank_adapters` adds
    `SEALED_DATABASE_LABEL` (`rc010-w2-owned-sealed-database`). `create` now
    requires the network container's `Id`, its PostgreSQL image and that
    label (`w2_study_engine:container_binding`). The study-label census is
    unchanged, so the database never counts as a leftover role.
- **Native views and the writable work root (W2-BUILD-12).**
  - **Why.** SQLite Local readers open WAL databases with `mode=ro`, not
    `immutable`, so they must create `-shm` beside the database; the setup
    work root is therefore mounted writable in the rank role. The native
    worker requires its view root on a read-only mount, the views live under
    the work root, and no mount may nest in another.
  - **Change.** Step 6 re-materializes both native views from the verified
    publications into `<request_root>/native-views/<g>`, which the role
    mounts read-only with the request root. It requires each view's witness
    and live destination to equal the setup's (`w2_rank_routes:view`), and
    re-plans every native command from the materialized views and requires
    the digests the admission committed (`w2_custody:native_plan`). The
    witness carries no path, so the destination is unchanged.
  - **Receipts.** The worker receipts go to
    `<work_root>/rank-native-receipts`, inside the writable work-root mount,
    so there is no fourth host root and no fourth case-text root; they are
    torn down with the work root.
  - **What keeps the destination guarantee with a writable work root.** Every
    request revalidates its route's destination before an adapter runs
    (`resolve_mixed_store_destination`), the launcher's read-back re-reads the
    attempt against the admission's destinations after the role is removed,
    and step 8 requires the work root gone before the grade.
- **PostgreSQL password (W2-BUILD-12).** The graph readback passes libpq only
  a literal config password, and the setup homes name a `password_file`
  instead, so the readback (psycopg, the default driver) and `psql` take the
  password from `PGPASSWORD`.
  The earlier integration tests passed because the PostgreSQL harness exports
  `PGPASSWORD` process-wide. The CLI exports it for its own process from
  `--pg-password-file` (steps 3 and 6), and after reopening the setup from
  the homes' one `pgpass.secret` (steps 4 and 6). Inside the role,
  `live_routes` does the same from the homes, which the work-root mount
  carries (`w2_rank_routes:password` if two homes disagree).
- **Canary token (W2-BUILD-12; ruling (c)).** A denied file's canary is its
  rarest `[A-Za-z0-9_]{4,64}` token, counted within that file, with ties
  broken lexicographically; `_unselected_cache` keeps the first token. The
  literal reading has a residual risk: among tokens that each occur once, an
  uppercase or digit-leading header word sorts first (`Date` before
  `body_word`). The `PROBE_LIMIT` page guard still fails closed if that word
  fills a result page. A unit test pins both the header case and the tie.
- **SDK image (W2-BUILD-12).** The rank role needs `/usr/local/bin/python3`,
  `psycopg` for the store routes, and `git` at `/usr/bin/git` for the native
  baseline's `git grep --no-index`, which the worker resolves on
  `PATH=/usr/bin:/bin`.
  - **No `psql` in the role.** The routes config names `/usr/bin/psql`, but
    under the default readback driver (`psycopg`) the role never runs it. A
    host run of the rehearsal with the role's `psql_command` set to a
    nonexistent path passed all nine steps. Selecting the `psql` driver
    (`CLOE_STORAGE_READBACK_DRIVER`) inside the role would need the binary.
  - **Runbook pin.** The runbook pins the integration sandbox image
    `SDK_IMAGE` (`sha256:575e0004…`, the draft's SDK), which carries Python,
    `psycopg`, `git` and `psql` on arm64, and names how to confirm its local
    `.Id`.
  - **Rehearsal image.** The integration sandbox refuses an unmanaged
    `docker build`, and its inner daemon has no `SDK_IMAGE`. The only managed
    build is the canonical dependency-only runtime image
    (`ensure_canonical_runtime_image`: Python and `psycopg`, no `git` or
    `psql`). The rehearsal therefore uses that image and, as a test-only
    departure, adds a read-only same-path mount of the sandbox's own
    `/usr/bin` (the same Debian release) to the role, so the native baseline
    finds `git`. Without it every native slot fails inside the role and the
    launch refuses `mixed_admission:adapter_contract`. A host run uses
    `SDK_IMAGE` and no extra mount.
- **Rehearsal (W2-BUILD-12).** The integration test runs steps 1 to 9 in
  process through `main` on the generated cohort world, writing each approval
  from the printed line. Its departures from a real run:
  - `check_interpreter` is replaced, because pytest writes bytecode; the
    guards are tested in fresh interpreters instead;
  - the custody pins, checkout identity and closure are the generated
    world's, and `candidate_sources` returns the generated closure member;
  - the grade role runs the shipped grade role through the generated
    `w2_grade_pin_bootstrap`, which applies the world's custody pins inside
    the container, as W2-BUILD-10 ran its rank role through a generated
    bootstrap;
  - the rank role image is the run-managed canonical dependency-only runtime
    image under `--suite int`, with the sandbox's `/usr/bin` mounted read-only
    for `git`, and `SDK_IMAGE` in a host diagnostic run (see "SDK image
    (W2-BUILD-12)");
  - PostgreSQL is one labelled container listening on the port it publishes,
    reached from the host through a `docker exec` `psql` wrapper.

  The rank itself runs the shipped live bootstrap with the real store and
  native routes over `container:<database>` networking: 216 slots and
  36 frames.
- **Module split and registry merge (W2-BUILD-12).** The phase adds eight
  tools modules (listed under W2-BUILD-12), two test-support modules
  (`w2_custody_world`, `w2_grade_pin_bootstrap`), two unit test files and one
  integration test. It appends `retrieval_evaluation_w2_custody_main` and
  `retrieval_evaluation_w2_rank_role_live` to `W2_ENTRIES` and to the
  exact-tuple pin, appends its modules to `NEW_MODULES`, adds a
  `CUSTODY_MODULES` constant and test, and adds a closure docstring
  paragraph.
- **Closeout amendments (W2-BUILD-12).** The work review led to these changes:
  - **After guard.** `rank` and `grade` run the after anchor guard in a
    `finally`, so it also runs when the launch refuses. A failing after
    guard then replaces the launch's refusal with
    `w2_custody:anchor_guard_after`, and the runbook says to stop there. A
    unit test covers both steps.
  - **Write order.** `select` projects into the new source root and compares
    the projection with its receipt before it writes any output document.
    `admit` creates `<work_root>/rank-native-receipts` only after the stale
    controls pass, so a refused step 6 leaves the shared work root unchanged.
    The runbook adds a step 2 recovery.
  - **Retained step 6 evidence.** Roots and control databases kept from a
    refused step 6 lie outside the teardown, which counts exactly 3 roots and
    8 databases. The runbook has the custodian remove and drop them before
    step 8 and check that a `w2\_%` database census is empty. The teardown
    receipt does not attest this; the census output and the maintainer's
    step 8 approval do.
  - **Database container lifetime.** The container stays up until the
    maintainer accepts step 9, because the "Used grade root" recovery reruns
    `release`, whose teardown census needs the server.
  - **Role image preflight.** `grant` still checks only that the image is
    local, arm64 and has the given `.Id`. The runbook adds a `docker run
    --network none` check for `/usr/bin/git` and `import psycopg` before the
    grant, because a wrong image would reserve, and so use up, the attempt.
  - **Exact shell values.** The runbook assigns `SDK_ID`, `POSTGRES_IMAGE`
    and `POSTGRES_ID`. It says to run step 0b in the host diagnostic form,
    with `SDK_IMAGE` and no `/usr/bin` mount, so that the shipped rank recipe
    is the one approved.
  - **Canary docstring.** `canary()` now states the tie risk recorded under
    "Canary token (W2-BUILD-12)" instead of claiming that a header word no
    longer fills the probe page. The tie rule still needs the prompter's
    confirmation before the real step 4.
- **Fallback form by arm status (W2-BUILD-12A).** Run-order step 2 on the
  real inventory refused `w2_catalog:fallback:missing_fields`: `_arm_plan`
  required every non-null fallback to carry all six `FALLBACK_FIELDS`, and
  `check_arms` read `fallback["allocation_defined"]` on pinned arms. The
  custodian's key-only census over all 24 rows and 6 arms (keys and
  enumerated values, no case content):
  - `allocation_pinned`: null (68 arms) or exactly the four
    `DISCLOSURE_FIELDS` with `caller_selected` true (22 arms);
  - `author_proposal` (42 with a fallback) and `inapplicable_arm_proposal`
    (4 with a fallback): all six fields, `allocation_defined` false and
    `contract_status` `author_proposal`;
  - `safety_control_proposal`: null (8 arms).

  The inventory is digest-pinned, so the reader changed, not the rows:
  - **Reader.** `_fallback` checks the key set by the arm's status: pinned
    exactly `DISCLOSURE_FIELDS`, any other status exactly `FALLBACK_FIELDS`
    with `allocation_defined` false and `contract_status` `author_proposal`.
    The key-set codes keep their shape; `check_keys` checks unknown keys
    first, so the old six-key form on a pinned arm refuses `:unknown_fields`
    and a four-key form on a proposal arm `:missing_fields`. The one new code
    is `w2_catalog:fallback_status`. Types and vocabularies are unchanged.
  - **`check_arms`.** The `allocation_defined is True` clause is removed. The
    allocation-defined fact is the arm's `allocation_pinned` status, which
    the existing status-iff-floor-cell check already ties to the slot's cell.
    `_disclosure(fallback) == cell["fallback"]` and the `arm_fallback` mode
    rule are unchanged.
  - **Other readers.** None. No other W2 tool reads an inventory fallback
    (`retrieval_evaluation_matched_binding` reads allocation cells only).
    `_disclosure` is the single projection of either form, so no separate
    normalisation layer was added. The task carries no fallback ("Field
    disposition"), so catalog and task bytes for a pinned arm are identical
    under either form by construction. A unit test maps the pinned row with
    the old six-key form through `map_task` and compares canonical task
    bytes.
  - **Not tightened.** A `safety_control_proposal` arm is held to the "any
    other status" form, not to null. It is null in the census; a unit test
    pins that the six-key form is accepted for it.
  - **Fixture.** `w2_cohort_world` now gives pinned arms the cell's four-key
    disclosure. It gives the unpinned FTS arm the six-key `author_proposal`
    fallback its adapter discloses (`retrieval_evaluation_fts`) on the two
    `current_literal_enumeration` slots and on the direct slot
    (`inapplicable_arm_proposal`). Every status/form pair of the census
    occurs. The generated world also keeps null proposal arms, which the
    reader accepts for any status.
  - **Re-pins.** `tools/retrieval_evaluation_w2_cohort_rows.py` is in
    `candidate_source_files`, so it changes the W2 `matched_closure`. It and
    `w2_cohort_world.py` are in the W4 `context_candidate_source_files` (all
    `tools/*.py` and all test support). The unit test file is in neither.
    "Re-pins after the build" applies to both. No W5-pinned file,
    `src/main` or `pyproject.toml` is touched, and no file is added.

## This spec would be wrong if

- a phase cannot fit within four hours without touching `src/main`,
  `pyproject.toml` or a W5-pinned file;
- setup or rank cannot run without importing test support;
- the setup-cost or stale-control receipt needs a digest that does not exist
  at the step where this order places it;
- the feasibility gate and step 1 disagree with unchanged tool digests;
- the real rows' meanings differ from the W2-BUILD-5A and W2-BUILD-5B mapping
  in any of these ways:
  - the captured-projection and FTS arms of a row carry different query texts,
    or the two graph arms do;
  - on a direct row:
    - the native `query` is not the gold target's locator;
    - the other five arms do not share one identifier token within the gold
      lines;
    - an arm's style differs from `DIRECT_STYLES`;
  - a negative-control `expected_refusal_class` is not a class in
    `REFUSAL_CLASS_CODES`, or the selected negative row does not select exactly
    one mapped binding;
  - a negative-control row's surface is not `captured_text`;
  - a negative-control row's applicable arms carry more than one
    `expected_refusal_class`, its `grading_rule` is not `safety_refusal`, or
    its row or arm `expected_capability_state` is not `refused`;
  - a non-negative-control row has no gold target, or the direct row has
    other than exactly one gold target with a grade above 0;
  - an arm's `requested_mode` differs from the row's, or an `effective_mode`
    or fallback mode is not a `QueryMode` value;
  - a pinned arm's fallback is not exactly the four disclosure keys, or a
    proposal arm's fallback is not the six-key form with `allocation_defined`
    false and `contract_status` `author_proposal` (W2-BUILD-12A).

  Each of these refuses at the catalog step, with its bounded code, before
  anything is written. A derived graph file key that names no node is caught
  later, by the W2-BUILD-7 witness.
