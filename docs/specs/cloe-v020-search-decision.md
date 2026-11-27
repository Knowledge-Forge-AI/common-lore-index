# v0.2 search direction

**Working decision for v0.1.0 readiness.** Keep PostgreSQL as the Server search
engine and improve one demonstrated weakness in natural-language question
formulation. The installed terms, phrase and literal styles retain their
current semantics. Decide whether to expose the existing deterministic question
planner after a prospective comparison of the intended public route. The
matched W5 result and final installed support matrix remain open.

## Evidence by search surface

| Surface | Outcome and boundary |
| --- | --- |
| PostgreSQL native lexical | The scoped captured-text configuration supports ranked terms, normalized phrase, and literal search against a pinned lexical generation. The current installed fixture covers building, ranking and revoking the projection. In a finite plan check at source `21b0498bf6e2582d36a89cc5de7d948fd7bddca5`, 19 documents and 55 chunks exercised scoped index access with observed executor times below 1.5 ms. That observation excludes setup, process transport and cleanup acceptance. [Lexical contract](cloe-native-lexical-search-v1.md) · [Installed lexical fixture](../../tools/ci/cloe-w8-installed-lexical1-exit.md) · [Finite workload](cloe-v010-release-readiness.md#w3-finite-lexical-workload) |
| Compact context | The current context-v1 calibration at source `9c764e76f3bb58eb9934e3fd9877decf8dfb0447` completed 420 observations over seven arms. Intent improved ranking on four calibration tasks. The current mixed-v1 check recovered the known PostgreSQL absent-answer discrepancy. Stale pins refuse and omitted source families remain explicit. The Go probe found a function with canonical evidence that the current direct-citation table excludes. The isolated rule retrieved it in Local and in a disposable Server refresh with a packaged helper. A persisted-evidence fixture also confirmed both backends exclude inferred and mismatched evidence. The Go rule and later held-outs remain separate acceptance decisions. [Context contract](cloe-intent-context-v1.md) · [Current calibration and Go findings](cloe-v010-release-readiness.md#comparator-calibration-evidence) |
| Optional semantic fusion | The body-v2 calibration retained 432 slots across 24 cases. The common positive set contained 12 distinct intents. The native-tools contrast yielded +0.168 nDCG@10, and the old PostgreSQL FTS arm returned zero files over all 36 common-set slots. Absence outcomes were mixed across the full controls. This is a descriptive signal over the frozen treatment, with exact identities and outcomes in the retained observation. The approved CPU model is BGE-small-en-v1.5 at `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. [Body-v2 observation](../../tools/ci/cloe-w5-bodystudy1-observation.json) · [Model and artifact pins](../adr/2026/11/0136-w5-local-embedding-and-fusion-evidence.md) |
| Stronger lexical comparison | The paired exposed-case replay used the same PostgreSQL lexical generation and matched scope, ranking and timeout. The deterministic question planner reached 0.6925 nDCG@10, 0.6208 MRR@10 and 0.9167 recall@10 where the historical term formulation returned zero for the body positives. Both arms answered both absence controls correctly. The lexical replay measured two lexical treatments. Fusion against the stronger comparator requires the separate 24-case, 72-slot matched protocol and its sealed grader custody. [Planner contract](cloe-w5-lexical-comparator-v1.md) · [Replay exit](../../tools/ci/cloe-w5-lexical-replay2-exit.md) · [Matched criteria](cloe-w5-matched-heldout-v1.md) |

Classify each scheduled measurement as positive, negative, absent, ambiguous,
unsupported or refused. The lexical fixture covers stable
ambiguous locators and available zero candidates. Capability absence, missing
projection or stale publication can refuse even when backing text exists.
An unavailable response supplies no absence judgment. Context-calibration
envelope bytes and native process output cover different measurement scopes.
The largest archived native observation was 495,781 bytes and its serialized
evaluator envelope was 4,715 bytes. Neither is an installed delivery claim.

The 0.1.0 forward projection replayed all 420 public context observations
with unchanged ranks. The current literal treatment uses the accepted
publication and records its scope omissions. The six-arm mixed-v1
regression returned zero hits for the absent-answer fixture and required
complete scope for absence credit. The W5 split rank and grade runtime
closed 72 generated slots and refused grading after an interrupted run.
The pending sealed comparison is the basis for deciding whether fusion
improves results over the stronger standalone lexical treatment.

## Costs and database disposition

- **Setup and refresh.** Measure sealing, extraction, staged publication and
  lexical population independently. The current W7 fixture distinguishes
  governed input budgets from PostgreSQL statement telemetry. Setup and
  refresh measurements are required for any future formulation or index
  decision that changes publication footprint.
- **Installed workload.** The retained 0.1.0 wheel met the declared
  bounds for the 39-file Local and Server fixture on native ARM64.
  The slowest refresh was 3.22 seconds on macOS Local and 7.31 seconds
  on Linux Server. These observations cover the named commands and fixture.
  [Resource evidence](cloe-v010-release-readiness.md#w7-current-interactive-preflight)
- **Query.** Rank, phrase and literal plans in the finite fixture used the
  current scoped path. The measured failure for the historical all-term
  question formulation occurred with the lexical index populated. Improve
  formulation before attributing that failure to engine capacity.
  The accepted-publication literal diagnostic held the current match
  constant while retained history grew to 2,048 matching classes.
  The SQL JSON value stayed near 2.6 kB and shared buffer accesses grew
  from 58 to 449. Recheck representative retained-history workloads
  before proposing a search index or drawing production cost conclusions.
  [Retained-history fixture](cloe-v010-release-readiness.md#installed-mixed-source-retrieval)
- **Model.** The actual captured-text observation recorded model load and
  inference separately and charged 12,008,527,666 controlled read bytes
  and 520,767,233 transfer bytes. These are run custody counters. Keep them
  separate from physical I/O, PostgreSQL resource costs and query latency.
- **Storage.** Keep the relational baseline for the measured JSONB workload.
  The named experiment checked 474 projected rows, seven workloads and four
  variants, exact row equality, construction, query and footprint. Its one
  warm repetition supports the bounded disposition. [JSONB evidence](../../tools/ci/cloe-semantic1-exit.md#named-jsonb-workload)
- **Trigrams.** Defer extension admission. The maintained full-text operators
  and literal `strpos` route need a distinct, tested query path to benefit
  from a trigram index. A future comparison needs a measured workload where
  it remedies the reported failure, equivalent results and a prospective
  improvement threshold.

## Rust and remaining risks

The retained Checkpoint A native AMD proof covered 13 Rust fixture comparisons,
420 item claims and five curated navigation tasks. Local tests covered the
existing witnessed PostgreSQL publication and readback path. The current
optional pilot and an installed workflow have separate admission obligations.
The screened rust-analyzer parser asset needs a same-host, source-bound
comparison before any selection. [Rust evidence](cloe-v010-release-readiness.md#w6-rust-preflight)

| Classification | Remaining question |
| --- | --- |
| Extraction | Prove the selected Rust parser, scope and installed workflow. Retain optional capability refusal evidence. |
| Representation and query | Verify captured body scope and estimate whether the deterministic question planner warrants a product route. |
| Ranking | Complete the prospective W2/W4 held-outs and W5 matched comparison before claiming general quality or fusion advantage. |
| Context | Keep bounded response assembly, citation provenance and real source availability in the same evaluation. Prove the Go citation behavior with the selected rule and installed Server artifacts if admitted. |
| Vocabulary | Measure legitimate questions whose relevant content uses different terms. Keep the exposed replay separate from a prospective cohort. |
| Operating cost | Measure exact release artifacts and representative setup, update, query, model and storage costs under the selected workload. |

Revisit a separate search-engine experiment only if an adopted PostgreSQL
workflow leaves a measured unresolved requirement. Keep lexical, context and
semantic outcomes and their source bindings separate as the final evidence
arrives.
