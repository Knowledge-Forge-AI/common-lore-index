# Common Lore Index v0.1.0 acceptance ledger

## Baseline

The public source preview is [v0.0.5](https://github.com/Knowledge-Forge-AI/common-lore-index/releases/tag/v0.0.5)
at `739bbb644944d508b83a74f7bf6363687257c821`. Its package and CLI report
`0.0.4`. Staging `d1b7112ee16027ae0ca7e85d53999de1837752a8` qualified in
[CI171 attempt 1](https://github.com/Knowledge-Forge-AI/common-lore-index/actions/runs/45491166838).
The tested merge was `ead8e3dc236a17d5fe3e8a3d2bb83841535b2199`, with the same
tree `806af44cbebd1710281b1cce4f665a08453a8fbf` as the preview.
Main subsequently took the website-only change `a6e771434564e86f1ff4f1a59ddfbd7148915003`.
The development contribution uses that main as its starting point. The
pre-existing private worktree is separately preserved. Adopt changes from it
only after confirming their exact base, ownership and applicability.

The same-attempt CI171 measured integration report validates 89.3058% line
coverage and 21,040 of 26,202 branches (80.2992%). The 80/80 integration and
85/85 unit hard gates passed. The 82% integration branch objective would have
needed 446 more covered branches on that denominator. The measured and abrupt
legs both passed. Earlier qualified checkpoints establish their historical
claims for their specific inputs.

## Acceptance register

| Requirement | Evidence now | Required exit and next action |
| --- | --- | --- |
| W0 source and custody | Preview, CI merge tree and website descendant reconciled. A read-only comparison accounted for 187 changed worktree paths and 516 net committed paths in the protected checkout. | Preserve public ancestry. The only original-path patch that applied is already represented in the canonical inventory. Review any remaining private material individually before import. |
| W1 naming and installed deployment | The local candidate uses the canonical distribution, CLI, runtime selectors, Go helper, MCP names, configuration filenames, and test-support package under [ADR 0222](../adr/2026/11/0222-v010-canonical-only-cutover.md) and [ADR 0223](../adr/2026/11/0223-test-support-namespace-lineage.md). [ADR 0230](../adr/2026/11/0230-canonical-explicit-home-option.md) selects the canonical explicit home option. Local proof covers a fresh install and disposable conversion with rollback from the exact v0.0.5 preview. No owned deployment has been recorded. <!-- PENDING:W1-DEPLOYMENT --> Pending: the owned service and MCP deployment, its recovery and the installed MCP readback on the final artifacts will be recorded here. | Corrected staging commit `36d3607c` qualified in [CI174 attempt 1](https://github.com/Knowledge-Forge-AI/common-lore-index/actions/runs/45856420811). Qualify the locally adopted home-option changes in a successor campaign. The exact owned deployment, recovery and installed MCP readback remain pending. |
| W2 evaluation | [Evaluation contract and calibration](cloe-retrieval-evaluation-v1.md) exist. The public functional calibration completed 144 queries. Generated preflight proved a complete 216-slot observation stream and exercised 36 native launches. [ADR 0237](../adr/2026/12/0237-w2-matched-successor-study-binding.md) binds the matched successor study. [ADR 0238](../adr/2026/12/0238-w2-scoped-successor-overlap-review.md) and [ADR 0239](../adr/2026/12/0239-w2-council-overlap-review.md) govern its overlap review, which left 23 of 24 candidates eligible. [ADR 0240](../adr/2026/12/0240-w2-successor-build-custody-and-binding.md) was accepted on 2026-12-13. Every phase the [W2 successor build spec](cloe-w2-successor-build-v1.md) defines is committed: W2-BUILD-1, 2, 2A2, 2B, 2C, 3, 4, 5, 5A, 5B and 6 to 12, with 12A. The custodian's result record for the sealed study, held outside this checkout, states that attempt `rc010-w2-heldout-3` ran on frozen candidate `43d6659c` and was accepted on 2026-12-14 under [ADR 0242](../adr/2026/12/0242-w2-supplement-authoring-and-attempt-3.md) decision 6, with [ADR 0241](../adr/2026/12/0241-w2-rerun-cell-feasibility-and-reachability.md) and [ADR 0243](../adr/2026/12/0243-w2-allocation-v2-slot-1-4-family-swap.md) governing the rerun and its allocation. All 15 quality targets, all 7 cost limits and all 5 invariants passed, delivery passed, and nothing was blocked. Attempt `rc010-w2-heldout-1` was not accepted and was superseded; attempt `rc010-w2-heldout-2` stopped before the seal. W2 stays bound to `43d6659c`. It carries forward to the release head only if the [W5 recovery carry-forward check](cloe-w5-primary-recovery-v1.md#81-carry-forward-check) passes; otherwise the maintainer decides. | Public calibration measured 72 native stdout responses. The largest complete frame was 4,716 bytes. The terminal verifier applies the prospective 5,120-byte limit to the authenticated client stdout capture. Bind the exact interface, runtime and grader before opening the sealed study. Build the successor under accepted [ADR 0240](../adr/2026/12/0240-w2-successor-build-custody-and-binding.md) and the [W2 successor build spec](cloe-w2-successor-build-v1.md), then rank and grade once on frozen candidate `43d6659c`. Done: attempt `rc010-w2-heldout-3` was accepted. W2 and W4 do not rebind. W5's successor ran on the recovery head `8b780635` under [ADR 0244](../adr/2026/12/0244-w5-primary-recovery.md), and W2 reaches that head only through the carry-forward check. |
| W3 lexical search | Installed ranked terms, normalized phrases, and literal captured text passed with the retained Server wheel on native Linux arm64, including revocation and managed restore. The [finite workload](#w3-finite-lexical-workload) supports deferring trigram admission under ADR 0051. <!-- PENDING:W8-FINAL-CAMPAIGN --> Pending: the same core modes on the advertised Server platforms in the final campaign will be recorded here. | Qualify the same core modes on advertised Server platforms. The question planner remains an evaluation tool. |
| W4 compact context | [Intent/context contract](cloe-intent-context-v1.md), installed mixed-source fixtures, and the renewed 420-slot public calibration cover bounded packets and accepted-publication literal scope. [ADR 0224](../adr/2026/11/0224-go-function-direct-context-evidence.md) direct Go function citations and the [ADR 0227](../adr/2026/11/0227-w4-projected-attempt-admission.md) to [ADR 0229](../adr/2026/11/0229-w4-context-retention-evidence.md) admission, grading-release and retention sources are in the candidate. The custodian's result record for the sealed study, held outside this checkout, states that `rc010-w4-heldout-1` ran on frozen candidate `43d6659c` and was accepted on 2026-12-14 after independent review. Intent navigation and compact context 16k each beat current graph navigation on SQLite and on PostgreSQL: each of the four same-backend pairs had 2 consistent wins and 0 consistent losses in 10 cases, and the other 8 cases showed no consistent difference. The packet-size, SQL-statement and freshness limits passed. The 512-byte minimal budget-error limit was not exercised, so the study is not evidence of conformance to it. Citation retention (ambiguity and duplicate path) is inconclusive because no case was eligible, and it is not counted as a pass. W4 stays bound to `43d6659c`. It carries forward to the release head only if the [W5 recovery carry-forward check](cloe-w5-primary-recovery-v1.md#81-carry-forward-check) passes; otherwise the maintainer decides. | The operator selected direct Go function citations and approved the W4 criteria phase. Scoped unit and disposable PostgreSQL checks verified the Go citation. The prospective assessor counts incomplete uncredited packets as unavailable and retains credited locators from partial packets. The sealed run is done, and its accepted outcome is recorded in this row. Before W4 is bound to the release head, the carry-forward check must pass on that head, including the custodian's attestation of W4's executed entry modules. |
| W5 optional semantic search and JSONB | [ADR 0218](../adr/2026/11/0218-w5-prospective-matched-heldout-design.md) defines the matched comparison. [ADR 0233](../adr/2026/11/0233-w5-heldout-separate-postgres-authority.md) has generated native evidence for split rank and grade logins. The [operational held-out caller](../ops/w5-native-qualification-host.md#operational-held-out-caller) is in source for primary attempts only; CALLER2 to CALLER6 added its provisioner, provisioning record, catalog publisher, role stager and operational rank capsule. Native generated qualification NATIVE8 attempt 4 passed on `f88b1a8c` for the NATIVE7-era wheel. PRIOR-REFRESH1 rebound the prior inputs to the CI176 release wheel `f378e4ce…`, so sealed activation requires a passed NATIVE9 requalification. NATIVE9 attempt 1 was refused on 2026-12-13 (`w5_qualification_pin_timeout`; the mailbox helper ran without `psycopg`). No later NATIVE9 attempt is recorded. <!-- PENDING:NATIVE9-OUTCOME --> Pending: the NATIVE9 requalification result for the W5 path on the CI176 wheel will be recorded here. Recorded custodian evidence, held privately and not in this checkout, states that NATIVE9 passed and that operator activation was granted. This row therefore keeps the NATIVE9 marker, and [ADR 0244](../adr/2026/12/0244-w5-primary-recovery.md) Context records the discrepancy. The same evidence states that attempt 1, the single primary reservation, was spent on frozen candidate `43d6659c` under the custodian's supervisor launcher, which held the role roots on tmpfs. Its rank guest closed `inconclusive_floor` (72 slots planned, 0 ranked, 0 refused, cleanup proven). The host rank-exit witness refused that terminal (`w5_native_rank_report`), and grade did not run. The launcher exported only the terminal and then removed the supervisor, so the journal was not retained. No score, rank or metric was produced. An independent review classified attempt 1 `incomplete_technical`. It stays `incomplete_technical` in every recovery branch, and it is under recovery per [ADR 0244](../adr/2026/12/0244-w5-primary-recovery.md) and the [W5 primary recovery spec](cloe-w5-primary-recovery-v1.md). The recovery branches are as follows. In (a) implementation defect only, or (b) genuine floor, one `successor-1` runs on the same cohort on the recovery head. A complete admissible successor is the protocol's primary. In (b), the expected witnessed `inconclusive_floor`, once reviewed, becomes W5's outcome. In (c) technical condition, or (d) residual integrity, there is no successor and a new design decision is needed. In (e) indeterminate, a further diagnostic or review may run below the cap, and at the cap the maintainer decides. Any W5 result binds to the recovery head; W2 and W4 stay bound to `43d6659c`. The [JSONB disposition](../../tools/ci/cloe-semantic1-exit.md) retains the relational baseline. Recovery ran on recovery head `8b780635`. After two preflight diagnostics, the rank-blind review reached branch (b), a genuine floor, and `successor-1` ran as attempt 2. Its rank terminal is a witnessed `inconclusive_floor` whose only floor condition is `F8_record_tokens` (a semantic record over the 512-token limit), with exposure `none`. The O8 review confirmed `inconclusive_floor`, and the O9 disposition records it as W5's reviewed outcome, bound to `8b780635`, with no maintainer decision required. Under [ADR 0244](../adr/2026/12/0244-w5-primary-recovery.md) this outcome is not a signal: it is neither a positive nor a negative result, because the cohort did not clear the floor and the comparison was not measured. | The operator approved classifying a verified over-limit fit as an inconclusive attempt before ranking. A generated over-limit response closed all 72 scheduled slots without ranking or importing a vector generation. Review the exact runtime before sealed activation. Obtain the actual comparison and close lifecycle and platform qualification for the selected optional scope. Recovery under [ADR 0244](../adr/2026/12/0244-w5-primary-recovery.md) runs these steps in order. Phases R1, R2, R3a, R3b, R4a and R4b, with generated data. O0, after R4b and before O4: custodian records from the launcher run record, written through R4b's validators, then disposition-1. Phases R4c (the later recovery records and the review's head), R5a, R5b and R6 to R8, with generated data. O1: freeze the recovery head, run the carry-forward check, re-derive and compare the host import census and role-source map, generate the envelopes, and produce the launcher's export revision. O2: review the runtime and diagnostic envelopes, an independent re-derivation of the census and role-source map, and the launcher's export revision. O3: NATIVE10-A (below floor), then NATIVE10-C (diagnostic), then NATIVE10-B (complete). O4: two sanitized preflight diagnostics. O5: the rank-blind review. O6: the decision or disposition. O7: in branches (a) and (b) only, activation and `successor-1`. O8: review of its terminal. O9: the disposition recording W5's reviewed outcome. A code change forced at O1 to O5, or at O6 before the decision is written, restarts at O1. The decision binds the recovery head; after it, a code change goes to the maintainer. O0 to O9 are complete. Optional pgvector semantic search is not advertised in v0.1.0, so no optional semantic qualification is required for this release. |
| W6 Rust | [Containerized Rust pilot](../adr/2026/11/0155-isolated-rust-source-parser-pilot.md) has bounded source and native evidence. The [ADR 0232](../adr/2026/11/0232-opt-in-rust-server-publication-readback.md) opt-in Server refresh and scoped readback are in source, and its source audit is complete. In CI175 Rust refused at its D12 prerequisite with no downloads and no component runtime. <!-- PENDING:W6-FINAL-CAMPAIGN --> Pending: the installed opt-in Rust Server qualification from the final campaign, and whether the capability is advertised, will be recorded here. | Qualify the opt-in refresh/query/change/delete path through shared semantics. The operator selected opt-in PostgreSQL Server refresh and authorized the bounded rust-analyzer comparison. The bounded native ARM64 comparison retained Tree-sitter as the incumbent. Complete the opt-in authority implementation and installed qualification before advertising the capability. |
| W7 resources and first use | The 36 required observations and terminal cleanup passed across the [disposable first-use recipes](#w7-disposable-workload-acceptance). The retained wheel met the declared command ceilings in the tested macOS Local and Linux arm64 Server workloads. <!-- PENDING:W1-DEPLOYMENT --> Pending: the owned-deployment result will be recorded here. <!-- PENDING:W8-FINAL-CAMPAIGN --> Pending: the binding of these results to the final artifacts and supported platforms will be recorded here. | Verify the owned deployment and bind the results to the final release artifacts and supported platforms. |
| W8 release readiness | Version 0.1.0 and the retained wheel and sdist are bound locally. The [support matrix](#w8-release-support-matrix) records exact preview conversion and recovery for SQLite Local and the disposable native ARM64 Server upgrade. The [v0.2 search decision packet](cloe-v020-search-decision.md) records the current direction. CI175 (run `48911759356`, head `6d964b5e`) failed. `4b752d84` bound the candidate to CI176. CI176 produced the release wheel `f378e4ce…`, and its D12 gate passed with the glibc result informational ([ADR 0101](../adr/2026/10/0101-trixie-glibc-risk-disposition.md)). CI176 (run `49030480795`, attempt 1, head `4b752d84`) succeeded with 15 of 15 jobs. The CI177 binding binds the frozen candidate (source checkpoint `f140be54`, nonce `12952a2d1c0e848c68964b03c64c4e08`) to CI177, the final hosted campaign. The first CI177 binding (`e4c656e5`, source checkpoint `3cd5f1d9`, nonce `8b67cb25faf942caa8eae72757a30c5c`) was superseded without being launched. CI177 (run `50547422967`, attempt 1, head `95f715e9`) failed. The CI178 binding binds source checkpoint `d085b2a7` (nonce `5db8a9f372ed33a6709341e6877e3b1b`) to CI178. CI178 (run `50862749184`, attempt 1, head `9ec87fbb`) was cancelled. The CI179 binding binds source checkpoint `79205a94` (nonce `9b892ba373bf39c5a64287bf653f7aa7`) to CI179. CI179 (run `51205612500`, attempt 1, head `fba4f734`) failed. The CI180 binding binds source checkpoint `2e1efd67` (nonce `94b9172d9ed418ffac3aca42fafc5e77`) to CI180. <!-- PENDING:W8-FINAL-CAMPAIGN --> Pending: the final hosted campaign on the frozen candidate, native AMD64 Local and Server, the advertised platform matrix and the final distribution set will be recorded here. v0.1.0 is distributed as a GitHub release only; package-manager publication is handed to RS9 onboarding after the GitHub release. | Qualify native AMD64 Local and Server. The release-qualification workflow's `w8-native-amd64` job now builds both kits from the exact candidate and runs them on a hosted native x86-64 runner; its CI176 preflight, prepare, Local and Server receipts passed, and the CI180 attempt on the frozen candidate is pending. Select advertised platforms, and bind the actual deployment, same-attempt hosted reports, and final distribution set. |

## Protected source reconciliation

The read-only comparison used the current projected release source and
its reachable Git history. Of 187 changed worktree paths, 39 matched
the projected path and mode exactly and another 51 had identical
content in its history. Of 516 net changed paths across the local
commit stack, the corresponding counts were 36 and 364. Historical
content matches establish provenance. Current behavior still follows
the maintained source and tests.

The sole tracked patch that passed an original-path dry application
added 26 retention cohorts and 40 file owners. The current inventory
already contains every addition, either exactly or under the canonical
product and test-support namespaces. Applying the historical patch
would repeat that inventory work.

The older D12 runtime edits correspond to package custody, image
rendering and payload owners that exist in the current source. Their
raw files remain with the private checkout. The private SQLite backup
change clarifies interruption and final directory sync; the maintained
[operator recovery guidance](../ops/sqlite-local.md) already documents
that contract. Private status records and unresolved source, test and
workflow differences remain under existing ownership. The verification
retains an item-level inventory privately and imports none of those
edits into the release source.

## Checkpoint A local evidence

The exact v0.0.5 predecessor proof covers a private disposable home,
source-blind MCP readback, a separate recovered copy with relative
source refresh, and rollback of the original bytes and permissions.
Ordinary runtime paths refuse legacy configuration suffixes. The migration
planner can read a recognized legacy configuration at the default CLOE
home, while apply, rollback, and finalize still require an explicit home.
The installed candidate can read the converted publication without opening
the original source. The restored legacy configuration is the archived
runtime's recovery input.
The current CLI, generated service definitions and image invocations use
`--cloe-home`. Current parsers refuse the previous spelling.
A recognized older service with the exact predecessor arguments and
pinned executable remains inspectable and eligible for owned removal.
The archived v0.0.5 artifact keeps the spelling it shipped with.

The corrected source passed independent review, 94 focused unit cases and
10 containerized integration cases over the retained released Server
upgrade and the native definition contracts. The earlier source proof
also covered disposable Local conversion and rollback. Program bytes
stayed identical through the test and documentation correction. Its
installed development wheel completed two coordinator generations,
verified replay and offline refusal, and rejected the previous spelling.
All six retained Linux static profiles passed. A successor hosted
candidate must qualify the adopted source.

The retained explicit-home development wheel passed the v0.0.5
conversion and rollback rehearsal on macOS arm64 with CPython 3.13.12.
Its 868 package inputs matched the clean candidate at `3fcfd6eb`.
The hash-pinned installations verified canonical source-blind MCP,
backup restore, generation 2 refresh and byte-coherent predecessor
rollback. The GitHub public REST default now derives its User-Agent
from the canonical package name and version. Offline request fixtures
verified the new default and an explicit override.

The test-support move preserves all 21,379 collected unit test IDs,
reconciles 464 maintained members, and renews 35 dynamic declarations.
The AMD Rust qualification workflow uses the successor manifest bound
to the namespace source checkpoint. Native qualification belongs to
the hosted attempt.

A mechanical coverage projection removes 18 fully covered executable
lines and four fully covered branches with the retired facades. At that
projected denominator, the prior baseline would need 447 additional
covered branches to reach 82%. The actual candidate's coverage awaits
hosted measurement under the existing hard gates.

The retained 0.1.0 wheel also exercised a synthetic PostgreSQL home
with one legacy local overlay. It refused conversion when the home
allowed access by other users. With owner-only permissions, dry-run
preserved the tree and the full conversion and rollback preserved the
overlay's bytes and permissions. The separate site launcher draft
started the isolated canonical interpreter and returned the expected
MCP identity and all 31 tools. The psql transport probe verified the
existing read-status role handoff with a stubbed container command.
This covers configuration and launcher behavior. A separate native
ARM64 PostgreSQL 16 rehearsal recovered a copied synthetic cluster
after immediate shutdown and restored its logical archive. The source
fixture's control bytes stayed unchanged. The private deployment's
retained physical directory has been located. Its quiescence, copy
verification, activation and live client graph readback remain open.

### Checkpoint A hosted outcome

[CI173 attempt 1](https://github.com/Knowledge-Forge-AI/common-lore-index/actions/runs/45771967915)
failed for source `7fd2966abf2d49787c3b000257f588087e9d4859`
and the tested merge `7bfc9901bac9b8a5b3233d0b4a6be4ccd6007fdf`.
The native AMD, Rust, smoke, system, measured m2 and abrupt integration
evidence passed their respective checks. Static suppression enforcement,
12 unit cases and eight measured integration cases failed. The staging
gate stopped on its producer prerequisite, leaving aggregate measured
coverage unavailable.

The local repair corrects the stale suppression fingerprints, cutover
test owners, dynamic registry evidence binding, executable references,
and expectations for static historical test inputs. The original
campaign remains in the record. [CI174 attempt 1](https://github.com/Knowledge-Forge-AI/common-lore-index/actions/runs/45856420811)
binds repaired staging `36d3607c` to tested merge `840541e3`. The
completed hosted unit job passed 21,341 cases. It measured 74,972 of
80,654 lines (93.0%) and 22,917 of 26,208 branches (87.4%), passing the
85/85 gate. All three measured shards and the aggregate staging gate
qualified. Independent readback reproduced the hosted contract report
and closure byte for byte from the same-attempt shard artifacts. That
covered 2,789 measured passes, 12 skips and five abrupt passes. Python
measured 72,032 of 80,654 lines (89.31%) and 21,050 of 26,210 branches
(80.31%). Go measured 616 of 714 statements (86.27%). The Python 80/80
and Go 80% hard floors passed. At this denominator, 443 additional
covered branches would reach the 82% objective.

Measured shard m2 has a verified same-attempt source and member
receipt. Its 860 recorded cases include 858 passes and two skips, with
clean teardown. Measured shard m0 recorded 1,015 passes and seven skips,
also with clean teardown and a verified same-attempt receipt. Independent
readback accepted the 36 first-use observations across the two shards:
15 Server, 13 Local and eight mixed. It also accepted the corresponding
installed environment, Local, Server and MCP bundles. Measured m1
recorded 916 passes and three skips with clean teardown. The exact
live switch requires its own deployment and recovery verification.

The Checkpoint A wheel was built offline from the exact tested tree and
retained with its SHA-256. On native macOS arm64 with Python 3.13.12,
the retained wheel and the separately built v0.0.5 predecessor passed
configuration conversion, source-blind MCP readback, generation advance,
exact backup restoration and coherent rollback in disposable homes.
Both wheels report 0.0.4. The owned deployment still requires its
selected runtime and clients, verified backup and writer coordination.

Scoped integration additionally exercised durable interruption during
migration preparation, overlay publication, backup restoration, and
finalization. Fresh CLI invocations refused conflicting operations,
preserved dry-run state, and recovered exact configuration bytes and
modes in owned fixtures. These checks cover the CLI recovery procedure
used in the attended deployment plan.

## Comparator calibration evidence

The archived W3 calibration recorded 495,781 bytes of native process output
or direct-selected text in its largest observation. The corresponding
serialized evaluator envelope was 4,715 bytes, also the largest across
the 72 native observations. Neither archive byte count measures delivery
through an installed user-facing command.

The W2 bounded stdout receiver separately measured all 72 native
responses for the 24 frozen public cases on native ARM64. The largest
complete canonical JSON frame with non-ASCII characters escaped,
including its line feed, was 4,716 bytes.
Rounding that measurement up to a 1 KiB boundary gives the prospective
5,120-byte limit for this exact interface. Raw process output remains
separate diagnostic evidence. The held-out scorecard binds the receiver
and public receipt before the reserved inputs are opened. A complete
frame may report refusal, unavailability, or another execution outcome.
Report those outcomes independently of the delivered-byte limit.
Missing or malformed native frames produce a failed terminal, consume
the reserved attempt ID, and keep grading closed. Retain the partial
journal under its originally admitted census.

A current six-arm functional check completed all 144 calibration queries.
Both SQLite and PostgreSQL correctly abstained on the prior absent-answer
case. The historical PostgreSQL 0/1 and SQLite 1/1 results remain part of
the record. Held-out runs, prospective criteria, and utility acceptance
remain open.

The current context-v1 functional calibration completed 420 observations
across its seven maintained arms. It preserved exact byte accounting and
the declared destination and work checks. Intent improved rank on four
calibration tasks. No reserved tasks were executed.

Digest-verified replay of that calibration compared all 20 unique
cases across three repetitions. On each backend, both intent navigation
and compact context recorded four consistent wins, one consistent loss
and 15 ties against current graph navigation. In each comparison the
repeat totals were 12 improved ranks, three worse ranks and 45 ties.
Compact context had one case with a partial result per backend. The
backend comparisons share the same cases. These observations guide
prospective criteria and leave the measured regression in the record.

The Local, Server and mixed first-use recipes all reconciled in the
current disposable sandbox. These runs repeat the maintained recipe;
the release workload limits and installed resource acceptance remain open.

The retained mixed-v1 v2 proposal re-derived exactly from the verified
archive. The native maximum breached its proposed 65,536-byte cap on
three repetitions of one task. Its median was 93 bytes, its nearest-rank
95th percentile was 11,610, and its highest serialized evaluator
envelope was 4,715. The other five arms stayed within their own proposed
limits for all 72 observations apiece. The archived absent-answer
failure also affected both captured projection arms and the PostgreSQL
lexical arm. The later graph-only check establishes neither their
current grades nor a replacement for the archived results.

A fresh six-arm calibration on the staging-derived 0.1.0 candidate
completed 144 queries. All six arms returned zero hits on the
historical absent-answer case. Native grep and both graph readers
searched their complete scopes and earned absence credit. The two
captured projection arms and PostgreSQL FTS searched a partial
captured-text scope and received no credit. Each disclosed four
omissions: an oversized artifact, invalid UTF-8, an embedded NUL and
a truncated projection. The latest run distinguishes an incomplete
zero-hit result from the archived PostgreSQL graph false positive.

The [calibration regression owner](../../src/test/int/python/repomap_kg/retrieval/postgres_navigation_and_w3_eval.int.test.py)
passed on the provisional regression commit `24932558`. It checks
zero hits, complete graph and native scope, and visible omissions
before withholding credit from incomplete arms. The original
calibration archive and grading policy retain their original bytes
and outcomes. Prospective criteria and reserved execution remain open.

The retained context-v1 replay verified all 420 observation identities.
The 12 compact packets at a 4,096-byte budget and the 108 at a 16,384-byte
budget stayed within their request limits. The native arm has 60 raw
stdout measurements and no packet-byte measurements. Keep the native
raw layer, evaluator envelopes and measured installed delivery separate.
Acceptance of a delivered-byte rule for context-v1 needs a successor
protocol and retained calibration of its delivery layer. The mixed-v1 guard
requires exact re-derivation of the archived criteria, so the original
artifact remains immutable.

The unadopted rehearsal source `1e1a5d46` reran the same
unscoped context-v1 calibration. The terminal archive bound all 420
observations and the same 20 public cases. Compared row by row with
the retained calibration, ranks, statuses, omitted-item counts,
serialized graph size, native stdout size and recorded work counts
all matched. Elapsed time was outside that comparison.

For SQLite and PostgreSQL, intent navigation and compact context each
recorded four consistent wins, 15 ties and one loss against current
graph navigation. The loss moved the same documentation locator from
second to third place. The six partial 4 KiB compact responses all
kept the intended locator; each backend's partials came from one
case with repeated multibyte-budget pressure. All 12 compact 4 KiB
packets and 108 compact 16 KiB packets stayed within their budgets.
The native comparator's largest raw stdout result was 590 bytes.
This rerun preserved the original treatment and supplied no evidence
for the proposed projected calibration, held-out assessment or
end-to-end user delivery claims.

On the retained 0.1.0 wheel, a separate installed Local diagnostic
measured actual command stdout using the same pinned generation of a
39-file public fixture. Raw Git grep returned 2,043 bytes for the
definition query and 250 for the Go symbol. The absent marker returned
zero raw bytes. CLOE's 4,096-byte packets stayed within budget and
omitted the definition with an explicit `output_budget` reason. The
16,384-byte packet returned the expected definition among ten cited
items. A one-item, one-location request still omitted the definition
at 4,096 bytes, across both the full and Python-only selections. It
returned the definition in 4,463 delivered bytes at a 5,120-byte
budget. The Go citation and absent-marker controls returned no items.

The diagnostic kept the accepted publication and durable SQLite files
fixed. Omitting only the designated echoes from the 5 KiB comparison
packet still leaves 4,241 bytes for the full selection and 4,238 for
the Python-only selection. There is no 4 KiB fit for those same
packets through echo compaction alone. With a Python class filter the
installed SQLite Local and PostgreSQL Server packets cited the
definition in 3,908 and 3,923 bytes. With its exact canonical key,
they cited it in 3,783 and 3,801 bytes. The broad 4 KiB ranked lookup
omitted it on both backends. The
[operator guide](../ops/compact-context.md#retrieve-one-known-kind-within-a-small-budget)
documents these existing controls. The scientific calibration archive
and prospective criteria retain their original scope.

The forward 0.1.0 projection repeats the six-arm public absence
regression with its explicit coverage guard. All six arms returned zero
hits on the absent-answer fixture. Native tools and both graph arms
proved complete scope. The guard withholds absence credit whenever an
arm reports incomplete scope. The maintained integration selector
passes on the forward release source. The public W4 calibration also
accounted for all 420 observations with unchanged ranks.

The six-arm functional regression also passed on the current forward
candidate after its evaluation source closure began tracking the W5
publication readback owner. All 144 public queries completed. Every
arm returned zero hits on the absence case, and credit required a
complete searched scope. The retained mixed-v1 calibration archive and
its proposed criteria keep their original evidence.

## W2 query-only request preflight

[ADR 0235](../adr/2026/11/0235-w2-projected-execution-request.md) defines the
canonical request for one mixed-v1 case, arm, and repetition. The decoder
checks the exact request digest and the independently supplied destination
digest. Each arm admits only the plan fields it uses. Native handoffs
select body-authorized bindings and use the source consumer's range bound.
The request representation suppresses the query and source-scope fields.
Local Python import tracing found no fixture catalog or scorer reachable
from the decoder, execution adapters, or repetition collector.

The generated-request proof passed 76 focused unit cases. One containerized
integration test exercised all six arms with SQLite, disposable PostgreSQL,
and native Git. It covered ranked and literal reads, graph traversal, direct
handoff, both captured-text references, and an ungraded FTS journal entry.
The next controller step must authenticate the full ordered schedule and
bind each attempted slot to the request digest and live destination before
grading can be independently admitted. The sealed W2 tasks remain closed.

The mixed-v1 schedule decoder verifies all 216 ordered request slots
against 12 independently supplied case identities and generations, six
arms, and three repetitions. Generated tests checked the full census
and refused missing, reordered, and substituted entries. Request bytes
are decoded only for their selected schedule row. This source proof
covers correspondence before the ranker opens any sealed inputs.

The request-to-journal source now records the actual scheduled repeat,
request digest, and destination on both the start and observation events.
The reader refuses a repeat whose predecessor is incomplete and refuses
a substituted request before it invokes the adapter. Disposable native
Git proved the first three generated repetitions through this path.
The existing six-arm calibration again completed 144 public queries.
The grade-side terminal correspondence and actual study authority remain
separate.

[ADR 0236](../adr/2026/11/0236-w2-ungraded-ranking-journal-custody.md)
records the stream verifier. It checks all 432 events for 216 generated
observations before corresponding grades can be admitted. It compares
the schedule and destination identities, canonical record bytes, outcome
digests and the complete journal digest. It rejected missing, reordered,
extra, amended and grade-bearing records in the generated proof. The
digest and destinations come from separately authenticated terminal
and runtime evidence. Grading and sealed study access require separate
authorization.

An offline rehearsal mounted the ranker and verifier sources in separate
containers. The ranker collected 36 actual Git queries and 180 generated
database outcomes. The verifier mounted the resulting journal, its
schedule, and a parent-issued terminal digest. It verified all 216
observations without access to request members or the generated corpus.

## W2 and W4 held-out controller preflight

The current mixed-v1 declaration and context-v1 declaration both restrict
execution to calibration. The mixed-v1 held-out prerequisite already
checks the accepted criteria, retained calibration and candidate closure.
Context-v1 needs its own prerequisite tied to its seven arms and fixture
identity. Keep the existing calibration entry points and perform each
held-out admission before fixture publication or query collection.

A synthetic admission rehearsal exercised both protocols with SQLite and
PostgreSQL labels. It closed 60 dummy slots and passed 44 refusal checks,
including cross-protocol receipt reuse, missing and duplicate slots,
injected grades, and a mismatched journal seal. The matched-study journal
used for that boundary check caps attempts at 146 events. For the full
population, the shared evaluation archive carried all 216 mixed-v1 and
210 context-v1 synthetic slots, with 852 verified journal records.
Terminal readback matched the declaration and exact slot order. Both
archives refused duplicate admission and late appends.

This rehearsal used dummy case identities and did not invoke retrieval or
load held-out cases or grades. The execution design still needs distinct
prerequisites, prospective criteria acceptance, an exact installed
candidate and comparator manifest, and separation between execution and
grading custody.

The W2 graph, PostgreSQL lexical, native, and captured-reference adapters
now import without the task catalog, scoring modules, or fixture
materializer. Query-only types separate the execution fields from the
catalog record. The calibration fixture still exposes its original
binding and projection-policy helpers. A disposable PostgreSQL fixture
proved the native, lexical, and reference locator for a generated source
file, preserved the graph's directory-only scope, and refused a
mailbox-only lexical request before querying. Actual held-out admission
and separate scoring remain open. The repetition collector now journals
ungraded envelopes and their existing signatures, timing, and byte
accounting before the calibration wrapper grades the slot. The collector
also imports in isolation from grading and fixture modules. A real
synthetic lexical query produced a start and observation record without
a grading record. [ADR 0225](../adr/2026/11/0225-w2-lexical-accepted-publication-fence.md)
records the lexical publication fence. The optional accepted marker is
now checked by the same PostgreSQL statement that admits lexical
candidates. A disposable integration test matched the current marker,
rejected six tampered identity fields, and refused the old marker after
a successful refresh and lexical rebuild. The unpinned comparator and
its existing privacy refusal still passed. Independent source review
passed, and a follow-up PostgreSQL check exercised all three lexical
query styles against both the current and the stale marker. The W5
synthetic adapter and ranking-only launch also passed on the reviewed
lexical source. Refresh the W5 rank and grade source digests when
preparing held-out activation.

[ADR 0226](../adr/2026/11/0226-w2-graph-read-publication-fence.md)
adds in-snapshot marker checks for ranked graph reads and direct handoff.
Real SQLite and PostgreSQL refreshes verified that an old marker
returns stale without hits and that a current marker preserves the
unpinned result. A broader selector run passed its assertions but
reported an unattributed Docker container at cleanup. The rerun stopped before
pytest at Docker Hub quota. A subsequent clean disposable run on both
stores verified that neighborhood traversal refuses an old marker even
when the seed has no reachable candidates. Every hop carries the same
marker, and a later-hop refusal discards the traversal result. Independent
review passed the ranked and direct-read source with advisory findings
about evidence wording and missing-marker parity. Observation reads
now compare the full marker in the SQLite transaction and the
PostgreSQL observation statement. A same-run mismatch refuses before
decoding observations. Held-out execution and separate grading remain
open.

The W4 request decoder now accepts only canonical, digest-bound execution
bytes. It binds the case, arm, repetition, explicit source bindings, and
either the expected graph publication or the native view digest. It rejects
scoring fields and filesystem overrides before query work.
Synthetic SQLite and PostgreSQL queries returned the selected graph
evidence, and stale pins returned no results. The isolated native request
projection exercised the exact digest and view checks without a grading
module or reserved fixture on the source path. A synthetic census
decoded all 210 scheduled requests and refused six substitutions or
structural changes. The census did not run queries. The decoder assumes a
digest from the parent authority. Durable admission and separate grading
still need to bind the full schedule before starting a reserved run.
Independent source review reported no blocking defects. The follow-up
bounds publication-pin text before handing it to the existing product
pin comparison and makes the external digest-authority assumption explicit.


W4 can capture one scoring-free observation from an exact execution
request. Each receipt records the case, arm, repetition, and request
digest. Graph receipts preserve the canonical product packet bytes,
including stale outcomes. Native receipts retain the typed locator
envelope, elapsed time, and byte accounting. Readback checks separately
supplied request and receipt digests and rejects cross-slot substitution.
A synthetic journal reconstructed all 210 scheduled receipts and
verified 420 open and close records. Full-census verification rejected
omitted, reordered, and cross-slot receipts.
The schedule decoder now validates the complete 210-slot order and each
request digest against the parent-supplied attempt and case order before
any request member is opened. The execution-only path derives member names
from ordinals and checks each request again against its slot on readback.
The terminal index reconciles every open and close record against that
schedule before a reader opens any observation member. It derives member
names from ordinals and requires a distinct receipt digest per slot.
Graph receipt readback verifies the packet's budget and work counters
against the exact request and serialized bytes. Native readback verifies
the literal comparator's capability, location, provenance, and output
accounting against the admitted request. The synthetic claim rehearsal
completed 210 slots; replay refused before reopening an input, and a
bad first request produced no observation. This rehearsal used generated
inputs with simulated query outcomes.
The receipt also requires canonical budget-error limits and reason,
ordered unique native locators, and output bytes for native hits.
Terminal readback requires the full 210-slot schedule.
The terminal index verifies an externally anchored terminal digest
and matches the exact schedule digest in both the declaration and the
retained input manifest before exposing receipt member names. A generated
210-slot rehearsal verified each retained receipt after that check. The
source tests reject a substituted terminal, declaration, and archived
schedule. [ADR 0227](../adr/2026/11/0227-w4-projected-attempt-admission.md)
adds maintained W4 admission and the claim-before-read sequence. Its
generated source proof covers the full census, replay refusal, and an
interrupted capture. The custodian now derives the exact 210 request
members from the pinned W4 catalog and backend identities. The generated
proof verified every arm and ordinal. Its compact requests found the
expected locator in disposable SQLite and PostgreSQL, and its first
native receipt passed the claim-bound capture path. Census readback verifies
each bounded request and observation pair before returning the index, with
late-member
substitution checks. [ADR 0228](../adr/2026/11/0228-w4-separate-grading-release.md)
binds the separate grading entry point to the closed census, admitted
criteria and released gold digest. Generated proof graded all 210 slots.
It recorded ranks for matching native and graph output and preserved the
status of a partial graph response with no matching locator. The proof
also covered invalid gold, wrong terminal or schedule authority, and
request or observation substitution after the grading reservation. Failed
grading records a terminal without query or gold values and refuses replay.
The custodian can project the exact ordered locator targets from a pinned W4 catalog
without carrying its queries or calibration case records. Exact
installed activation and actual held-out grading remain open.

Assessment readback now joins a separately anchored grade terminal to
each verified execution receipt in schedule order. It verifies the grade
and execution identities, requires each slot's typed status to agree with
the receipt, and rejects a rank outside the returned candidate list. It
opens no gold members. A complete assessment must exhaust the readback
before emitting an aggregate. The generated 210-slot proof exercises
the complete join. Disposable SQLite, PostgreSQL and native capture
evidence also demonstrates refusal to assess an interrupted attempt.
The assessment now produces one aggregate from the verified census. It
reports per-arm statuses and credited ranks and accounts separately for
graph packet bytes, native stdout, source reads and SQL work. Paired
graph ranks compare each candidate with current navigation on the same
backend, case and repetition. Refused or unavailable observations are
counted separately from paired cases where neither arm found a locator.
[ADR 0229](../adr/2026/11/0229-w4-context-retention-evidence.md) adds
generated proof for exact case-specific ambiguity and duplicate-path
retention. Missing tied alternatives with a disclosed omission count
remain incomplete. A version-2 grading release binds the catalog and its
grade-only applicability to the exact admitted request projection.
Execution now verifies and archives the manifest before opening any
request. Version-2 grading checks that same archived projection before
reserving access to the grade-only inputs.
Assessment reconstructs and verifies the archived projection from the
trusted catalog, attempt and schedule. It counts the typed results without
copying the declared target locations. It reports all 30 repeated
comparisons and the 10 unique cases per arm pair. Mixed and unavailable
cases stay visible. Candidate and baseline partial counts are separate,
with per-arm omission counts and affected repeat and case counts. Failed,
unavailable, refused and stale responses are unmeasured for omission
accounting even if the packet carries partial counters. Real
SQLite and PostgreSQL fixtures distinguish projected unranked
enumeration's scope omission from the corresponding unscoped request
and ranked bound request.
The report separates lost locators from unavailable candidate evidence
and records the maximum paired rank loss and its measured denominator.
PostgreSQL exact lookup and ranked context now report partial results
when the bounded read withholds oversized evidence. A disposable
PostgreSQL check distinguished both cases from a genuinely missing key
under the same publication pin. Exact and ranked reads used two SQL
statements each, and depth-one expansion used three. A statement that
withholds evidence still distinguishes a changed identity from a
malformed or oversized identity.
Independent review of the projection and omission corrections passed at
`4267ec43`. The original 420 observations used unscoped requests.
A successor needs a calibration-only projection of the 20 public cases,
with the same explicit bindings and pinned publications used by the
projected requests. A generated scratch rehearsal verified all 420
scheduled receipts and grades, refused crossed custody anchors, and
distinguished seed hits, neighbor hits, misses, and unavailable
observations. The rehearsal used generated comparators. Adoption and
disposable backend proof for the new calibration protocol, actual
calibration, prospective criteria, and reserved assessment remain open.

The later 420-slot public replay applied explicit binding scope on both
backends. In each of the four paired comparisons, four cases improved,
one lost one rank position, and 15 tied. Current navigation disclosed
the unlocatable-kind scope omission in all 60 repetitions per backend.
Intent navigation completed all 60. Compact context returned 57
complete packets and three budget-limited partial packets per backend.

The opt-in version-3 assessment adds packet-scope counts and paired
scope outcomes to the verified retention census. It records a complete
empty packet separately from an uncredited result, a scan-limited
partial packet, and unavailable execution. Scan-incomplete covers
bounded candidate reads and neighbor evidence scans. A complete empty
observation requires a complete scope, an initial page, a positive
accepted publication run identifier, and
the matching absence basis. These are observations of packet evidence.
The existing rank and retention totals retain their definitions.

Generated grade readback reconciled all 210 slots without exposing
request or gold values in the scope aggregate. A disposable PostgreSQL
run distinguished two empty packets withholding oversized evidence
from a complete empty result under the same publication. The public
calibration replay preserved every rank. Prospective criteria and
reserved assessment remain open.

The W4 graph and native execution entrypoints now import independently
of the default catalogs and scoring modules. The graph entrypoint returns
the product packet with its canonical serialized size. The native
entrypoint takes only the query fields and uses the existing bounded Git
grep implementation. Calibration still owns task expectations, scoring,
and report assembly. A projected source run used 425 files with no test
fixtures or grading modules, and observed a bounded graph budget refusal
and a native binding/path/line match. Disposable SQLite and PostgreSQL
fixtures verified the graph handoff to scoring. The mounted W5 synthetic
rehearsal also passed after the shared Git grep move. This evidence
supports the execution split. Held-out admission, sealed input delivery
and separate grading commands still need their own qualification.
Independent source review passed. It found that the older public-text
BODY treatment list does not include the extracted Git grep and shared
execution-state files. Preserve existing BODY receipts under their
original candidate and treatment identities. A future BODY plan on the
refactored source needs a separately approved treatment closure. The
mounted W5 matched rehearsal exercised a different controller.

## Installed mixed-source retrieval

With the retained v0.1.0 wheel installed, PostgreSQL Server returned
code and document citations and resolved the message's metadata by
exact identity with the fixture source hidden. Captured-text indexing
required explicit authorization and excluded the email body. The
body-only query had zero hits. An old selected publication became
stale after the message was removed and generation 2 was accepted.

SQLite Local and PostgreSQL Server both returned the deleted message
in a new generation-2 `current_literal_enumeration` packet, with its
original `historical_run` citation.
[ADR 0234](../adr/2026/11/0234-current-literal-publication-scope.md)
accepts current-publication membership for release. The initial
rehearsal wheel predates the change. Release acceptance requires the
updated implementation, parity and pagination proof, and a renewed
public calibration.

The adopted source returned only accepted-run direct locations in
literal enumeration. On an offline provisional wheel built from that
change, macOS ARM64 SQLite Local and native Linux ARM64 PostgreSQL
Server omitted the deleted message from current enumeration and
retained its historical citation in exact lookup. The Server fixture
kept captured email bodies excluded. The disposable environments
closed cleanly.

The full renewed context-v1 public calibration recorded 420 slots.
Its 120 broad literal comparator slots all disclosed partial kind
scope. Recorded ranks matched the prior calibration across all arms.
The final source and test owners passed the six Linux retention
profiles. The read behavior passed independent source review.
The native fixtures check correctness within their measured scope.

A scoped PostgreSQL diagnostic at source `d5f12f05` measured the
current-literal candidate statement against generated retained history.
Every graph had one current matching class and 128 historical matching
classes per retained generation. Current enumeration returned exactly
the current class. Exact lookup still returned a historical citation
for the retained control.

| Retained generations | Historical matches | SQL JSON value bytes | Warm executor range (ms) | Shared buffer hits per sample |
| --- | --- | --- | --- | --- |
| 1 | 128 | 2,606 | 0.662–0.764 | 58 |
| 4 | 512 | 2,610 | 0.768–0.867 | 210 |
| 16 | 2,048 | 2,617 | 1.736–1.761 | 449 |

Each graph was measured three times in the disposable fixture. All
plans reported zero shared block reads and zero temporary block writes.
Shared buffer accesses increased with retained history even though the
JSON value stayed bounded by current results in this fixture. The byte
count excludes database protocol framing and the assembled context
packet. The executor readings exclude planning, process startup and
network transport. Representative workloads, definitive studies and
exact final release qualification remain open.

## W3 finite lexical workload

Retain the core PostgreSQL path for ranked terms, normalized phrase, and
literal captured text under ADR 0051. A fresh instrumented run covered
19 documents and 55 chunks. Term and phrase plans used the scoped chunk
index. The literal path used scoped chunk and document indexes and
`strpos` to find exact occurrences. The three instrumented executor
observations ranged from 0.491 to 1.049 ms. The lexical lifecycle test and
terminal sandbox cleanup passed. Two earlier runs had passing lexical
assertions but reported an unattributed host container. The fresh run
supplies clean evidence for this fixture. It does not establish production
latency or extension uplift.

The [pg_trgm operator classes](https://www.postgresql.org/docs/16/pgtrgm.html)
cover supported text predicates. The shipped full-text operators and
`strpos` would require a different query path to use a trigram index.
This fixture establishes a bounded core baseline. Admission remains
deferred pending a measured product need, a predeclared threshold,
equivalent results, and the existing [extension admission record](../adr/2026/08/0051-postgresql-extension-and-database-capability-architecture.md#d15--the-exception-gate).

The development wheel from `82d254d4` also passed the installed core
workflow on the pinned PostgreSQL 16.15 Trixie image with dynamically
linked libpq 17.11. Ranked terms, normalized phrase, and literal captured
text returned their expected locators. The old lexical authority refused
readback after revocation. Format-2 restore preserved the canonical
content and invalidated the derived lexical state and public ACL.
The image, native client and wheel identities were checked before the
run. This establishes the installed core scope on Linux arm64.

## W5 custody and correspondence preflight

The selected 24-case, 72-slot evaluator archive still matches its seal
and overlap attestation. The grader remains in separate custody. The
historical runtime draft declares 24 sources and lists 26 distinct paths.
All 26 historical digests reconcile and all current source owners exist.
Eighteen carry identical bytes. A new runtime envelope needs an exact
source census, the retained model and worker bindings, and review of
the changed treatment owners.

Historical and current functions returned identical outputs on 216
synthetic alias inputs and 82 chunk cases. The current capture, query
scope and matched adapter owners passed scoped unit and sandbox checks.
The matched unit cases now live in separate worker, input-boundary and
grade-custody owners. The disposable integration scenario still uses 72
synthetic slots and now shares its vector and grading fixtures through
the test-support package. Fresh-process proof also covers importing the
artifact manifest before retrieval or storage callers initialize.
The cold subprocess also exercised the deferred PostgreSQL identity
and snapshot-vector decoders. The 29 candidate paths in six existing
retention cohorts passed the unchanged Linux retention profiles after
monotonic admission. This closes local retention evidence for that
projection. The sealed ranking and grading run still requires a
reviewed runtime envelope and separate activation.

The earlier resolved source-import scan reached three changed credential
owners from the ranking roots and the Server provisioning root, and none
from the grading root. The seven flagged operations resolve to two fixed
repository facades, one finite standard-library codec list, two imports
of the locked Psycopg driver, and two local namespace or dictionary
operations. Replaying the two repository edges added no files to the
605-file ranking, 513-file provisioning, or 248-file grading source sets.
The study-specific launcher, model and worker bytes, native PostgreSQL
and libpq, and one-use custody still need exact runtime binding.
The scan used source and seal metadata with cases and grades closed.

The W5 model and Python artifact bundle has been recovered from its
existing public pins. A fresh read verified all 30 files and 182,037,753
bytes against the historical manifest and reproduced artifact profile
`sha256:033cf41ffc5ca108b6e26638573554bac64b84be744903809904ef3364722180`.
The separately retained ARM runtime archive also matches its recorded
digest. In a network-disabled native arm64 SDK, the original hash-lock
installed all 20 approved wheels in a fresh Python 3.13.12 environment.
Dependency consistency and native NumPy, ONNX Runtime and tokenizer
imports passed, and the CPU provider was available. The committed
17-file worker closure reproduced its historical identity. This probe
mounted no model or study archives and started no inference session.

The retained 15-layer ARM64 runtime also ran inside the network-disabled
SDK's disposable daemon. PostgreSQL 16.16 Trixie started with the
extension inactive. The selected pgvector 0.8.7 library matched its
approved digest and returned exact cosine distances of 0, 1 and 2 for
three synthetic 384-dimensional vectors after explicit enablement.
The database image's libpq package was recorded separately from the
application client's library. The matched launcher still needs to bind
the client, publication correspondence, independent review and one-use
activation.

The synthetic matched query request round-tripped 20 eligible records
through the maintained worker parser. The two privacy and two unsupported
fusion controls stayed outside the request. Duplicate record IDs and
grading fields at either request level were refused. This was a query-only
wire check with synthetic identities.

A separate synthetic runtime imported 48 descriptor-backed axis vectors
into the maintained PostgreSQL study catalog on the retained pgvector
image. It executed the exact query over both admitted bindings, merged
20 ordered SQL rows and returned 10 matched fusion files. It recorded a
missing batch as unavailable and refused changed catalog and stale
publication inputs. Study-object and container cleanup passed.

The corrected grade-blind vector adapter passed independent source review
for synthetic use. A subsequent rehearsal admitted a response with 48
document embeddings and 20 query embeddings through the worker exchange,
verified its request and publication identities, and completed all 72
matched journal slots. It ranked 64 slots, refused all eight controls
before they could call a backend, and exercised live exact-vector SQL in
20 slots across two PostgreSQL publications. It also verified refusal of
a changed catalog and stale publication and recorded a missing batch as
unavailable. The disposable catalog and containers were removed. The
fixture supplied the embeddings. The synthetic fusion reader now
consumes one result issued for the exact slot plan and publication pair.
Scoped tests rejected an arm from a different slot with identical
bindings, an unissued raw result, and a reused receipt. The real launcher
still needs to bind the actual worker reply and query record to the SQL
invocation, verify model worker seals, and prove one-use custody.

A follow-up rehearsal applied the maintained receipt guard to all 20
fusion slots and checked the statement digests for all 40 exact SQL reads
against their admitted synthetic query records. It rejected a record
from another slot before SQL and a statement with a substituted vector
before receipt issuance. The 72-slot journal and terminal cleanup passed
again. The statement check ran in the disposable harness.

The maintained worker-query adapter binds the parsed response to its
request, controller admission and accepted PostgreSQL publication. It
checks the exact scheduled query IDs, text and order before selecting a
vector and refuses a different slot plan. A truncated query produces no
vector. The production launcher still needs to integrate these checks
with the live model and one-use runtime grant. The shared ranking
executor now loads the receipt type from a neutral module, with a
process-level test that neither the dry controller nor grading imports
through that entrypoint. The exact closure census must be refreshed
against the frozen launcher.

The owned PostgreSQL vector adapter derives the document and query
seal from the admitted response. It reads a slot's binding scopes
in one repeatable-read, read-only transaction after checking the
catalog and batch seal. Fusion receives the receipt only after the
queried rows pass projection and the publication is revalidated.
This source adapter still needs the live launch grant and runtime
verification for model and catalog provisioning.

The owned reader passed a second disposable synthetic cohort with 40
binding reads across 20 fusion slots. The journal closed all 72 slots
with 64 rankings and eight controls without backend calls. A different
batch seal and changed catalog were refused and terminal cleanup passed. The later generation check treats
loss of a bound batch as drift.

The matching batch provisioner derives its rows from the verified worker
document records and accepted preparation. It uses the existing catalog
fence and accepted-evidence checks inside one transaction and checks
the batch seal and row count before committing. A pre-batch capture
admits provisioning and cannot start a ranking attempt. Ranking independently
binds the accepted artifact profile and hashes the observed catalog
batch and entry contents in the exact read transaction. A different
generation, an unusable enrolled batch, or truncated worker input
refuses the affected operation. Fixture-only vector receipts are
confined to the dry cohort. The catalog profile uses the pinned model and
the admitted artifact identity in both provision and ranking. The
provisioner checks every document against the accepted file inventory
before beginning the import. After provision
the launcher binds a fresh ranking capture to the observed vector generation.
The actual model, one-use launch and held-out activation remain pending.

The disposable provisioning rehearsal refused a changed catalog and
proved rollback left no batch. It imported 48 document vectors from the
verified synthetic reply and bound the new generation for ranking.
A repeated provision and reuse of the old provisioning capture were both
refused. The full journal closed 72 slots with 64 rankings and eight
controls without backend calls, and cleanup passed.

A follow-up rehearsal changed one stored vector under an unchanged batch
seal. The vector generation changed and the bound ranker refused it.
The runner also derives token fit from the admitted worker reply and
its document-to-file census. Baseline preflight now witnesses the
materialized file scope and Git executable, and applies the PostgreSQL
lexical service's admission checks to the frozen lexical requests.
It runs no ranking queries and excludes the privacy controls from
both baseline planners. The ranker uses the same witnessed baseline
owners and Git executable.

The measured-fit rehearsal admitted 48 document and 20 query records
with 14,283 model-input bytes. A missing baseline census kept preflight
in technical failure. With the complete synthetic census, the full
72-slot journal closed with 64 rankings and eight controls without
backend calls. Cleanup passed.

The baseline rehearsal attested all 44 native and lexical plans before
the journal opened. A separate grader can reopen a verified complete
journal using its approved digest and original directory identity.
Readback verifies the publication pair, full slot order, ranked
evidence and correspondence with the retained event chain before the
grader receives a rank receipt.

The disposable rehearsal derived the study profile from the admitted
artifact, completed 64 rankings and eight no-call controls, and
reopened the complete journal against newly bound publications.
The synthetic grading integration check used the reopened receipt.
The real grader still needs its separately authorized launcher.

The ranking controller now consumes a launch grant in a separate
authority directory before opening the evaluator. The plan binds the
owner identities and exact runtime witness. The ranking process has no
grade handle. It retains a terminal receipt after rank-worker cleanup,
and the grader handoff requires the exact terminal digest and a complete
verified outcome before reopening the journal. The enclosing launcher
must preserve the reviewed publications until the custodian rebinds them
and verify final cleanup separately. The real operator grant, runtime
attestation and process-level custody remain required.

The native synthetic rehearsal consumed the launch before evaluator
access and refused a second runtime entry. The first launch completed
72 slots and closed the ranking workers. The custodian handoff checked
the terminal digest and reopened 64 ranked observations and eight
controls against fresh publication captures. The parent then removed
the disposable catalog and containers.

The readiness adapter now checks the admitted worker artifact profile
and verifies the authenticated reply against the exact PostgreSQL batch
and captured vector generation before using its token counts. A different
artifact profile and a different authenticated reply for the same records
were both refused in the native rehearsal.

The ranking launch plan now binds the grading authority directory by
filesystem identity. The rank process receives the identity without the
directory path. Grading consumes its own grant before opening the grade
archive and refuses a replacement grant pointing to a fresh authority
directory. Both phases refuse aliased or nested custody roots. The grader
verifies the sealed journal through a shared lock on a read-only descriptor,
which still excludes writers. Validation uses grader-owned temporary
storage and leaves the retained publications read-only. The journal's
prepared event seals the exact launch digest. The grader verifies the
matching reservation before accepting the journal. A replacement launch
with a matching terminal and reservation cannot reuse the old journal.

The native ARM64 rehearsal ran ranking and grading as separate processes
with scoped mount namespaces and no process capabilities. The rank process
exited before the synthetic grade archive was created. The grader reopened
the accepted publications without refreshing either store and assessed the
complete 72-slot ranking. The catalog and disposable containers were
removed. A separate SIGINT rehearsal preserved a technical-failure terminal
and its partial journal. It refused a replay of the spent rank grant and
refused to release the journal to grading. The supervisor removed the catalog
and the disposable containers.

The corrected synthetic supervisor passed independent review. Kernel
mount parent IDs govern which bindings are visible, including when a
later mount covers an earlier child. Ranking and grading use isolated
Python startup, private temporary directories and separate PID
namespaces. The supervisor verifies rank namespace exit before creating
the synthetic grade archive. The follow-up uses bounded, regular-file
handoff reads and refused a symlink, a pipe and an oversized member.
The exact arm64 synthetic workflow closed all 72 slots, verified all
40 binding reads, and removed its study catalog and containers.

A separate authenticated PostgreSQL read-only connection in the same
fixture reproduced the accepted publication, the 24 lexical documents
and the digest of all 48 vector rows. It refused owner assumption,
writes, access to an unrelated table and credential substitution. The
custodian removed its grants and login. The full synthetic grader in
that run still used the fixture's existing database account.

The grading journal currently binds the ranking configuration digest.
A separate grader configuration therefore needs independently bound
role evidence and an exact correspondence check before grading.
The live launcher still needs the restricted grade adapter, distinct
database privileges, final mount and network custody, independently
verified terminal and launch digests, and the approved model inputs.
The sealed cohort and model were closed during these proofs. A reviewed
runtime envelope and explicit operator activation remain required for
the scientific comparison.

On the unadopted rehearsal candidate `1e1a5d46`, the same
native ARM64 synthetic supervisor closed 72 slots and verified 40
owned input reads. The fresh grader reopened both publications
without refresh. A separate catalog reader reproduced the 24
captured documents and 48 vector rows. Five negative role checks
and terminal cleanup passed. The fixture used no held-out input
or model execution. Its assessment supplies no usefulness evidence.

The offline grade correspondence probe on that exact source
confirmed that the maintained journal reader refuses an independently
configured grader. Its generated prototype reconstructed the original
ranking identity from separately bound configuration digests and
refused eight substitutions. There is still a separate runtime
boundary: the
[maintained PostgreSQL reader](../../tools/retrieval_w5_matched_postgres.py)
assumes the study catalog owner during vector readback. The restricted
grade route needs authenticated read-only catalog access and a plan that
binds both configurations before the
[grading process](../../tools/retrieval_w5_matched_grade_process.py)
opens its archive. The synthetic full grader and the separate catalog
reader each verified only their own scope.

A disposable source prototype now exercises that correspondence in the
maintained grading entry point with generated captures. Two separately
bound configuration digests let the grader verify the original 72-slot
journal and score the synthetic archive without rewriting the journal.
The verifier refused an unbound grader, the rank configuration presented
as the grade configuration, a substituted rank digest, and a different
lexical generation before reserving grading. The legacy same-configuration
plan retains its original identity. All 125 scoped unit tests passed.
The follow-up prototype checks the simulated rank configuration before
spending the one-use reservation, compares it with the opened publication
before creating the journal, and requires grading to use the rank digest
from that launch plan. Its 126 scoped unit tests passed, including
refusal before reservation and cleanup after a mismatch at startup.
The unchanged same-configuration route also closed all 72 slots in
the disposable native ARM64 regression and released its test resources.
The maintained PostgreSQL reader also verified the synthetic publication
under a separate authenticated observer login. It matched all 24 captured
documents and the digest of all 48 vector rows, and refused a substituted
login and a privileged account. The observer's ranking and import methods
refused access. The sandbox removed the test login and catalog. That probe
used a supervisor-issued publication pin.

A follow-up on native ARM64 exercised the entire synthetic handoff with
distinct credentials. Ranking closed 72 slots and verified 40 owned
binding reads before its process exited. The supervisor removed the
ranking password from the grader's view and disabled password login for
the ranking account during grading. The isolated grader recovered its
own publication pin using its read-only login, verified the catalog
and configuration correspondence, and scored the unchanged journal.
The sandbox removed the observer login and the study catalog. The
matched receipt reader now honors file-backed PostgreSQL credentials.
All 153 scoped unit tests passed. This exercise used generated data.
On the same source, a follow-up mounted the grader's configuration and
credential read-only in a separate grade-only directory. Ranking could
not access that directory. Grading verified the write refusal, kept
scratch writable, and completed scoring and cleanup.
The supervisor also supplied the complete grade plan through that
read-only mount and pinned its digest independently. The grader refused
a changed decision digest before opening the evaluator archive, then
scored with the original plan and verified terminal cleanup.
Independent review accepted the synthetic claims for source `8abf1606`.
In a follow-up, the database rejected an actual login attempt using the
original ranking password before the isolated grader scored the journal.
The isolated observer prototype now guards grants in the live session.
Native ARM64 refused a predefined-role membership, a column write grant,
an unrelated table read grant, a schema creation grant, and a missing
required read grant before grading. After the fixture restored the exact
grants, the grader completed scoring and cleanup. The 153 scoped unit
tests also passed.

The restricted publication pin now uses the same effective PostgreSQL
route and grant checks as the capture reader. The native ARM64 exercise
used a configured address different from the effective loopback route
and a login whose default was read-write. Both pin issuance and repeat
readback passed in enforced read-only transactions. The scoped unit
group passed 155 cases, including refusal before the publication query.

The scoped unit group now also exercises the non-dry cohort refusals.
A native synthetic run changed the rank configuration after its first
slot was admitted. Ranking retained an inadmissible journal and the
original reservation, refused grading, and proved cleanup. The
supervisor left the grade archive unopened and uncreated.

[ADR 0233](../adr/2026/11/0233-w5-heldout-separate-postgres-authority.md)
selects separate custodian-issued authorizations for the held-out ranker
and grader. Independent review passed the design for operator
selection and identified clarifications now recorded in the proposal.
Native interruption after slot admission preserved the failure journal
and reservation, refused replay and grading, and proved cleanup.
The latest local prototype passed all 157 scoped unit tests, six Linux
retention profiles and the native 72-slot synthetic handoff. Release
qualification still needs a provisioned observer login and new
evidence from the frozen release runtime, including interruption with
the actual commands. The operator must separately activate the sealed study.

The maintained split runtime now requires independently pinned rank and
grade plans, distinct PostgreSQL configurations and authenticated logins,
and the exact release artifact. The rank plan binds both logins before
reservation. The grade plan binds the original rank terminal and a
custodian witness of rank process exit. The enforced read-only observer
checks the rank login is disabled and has no remaining sessions. Before
readback it verifies the required relations, effective grants, inherited
temporary database access and reachable security-definer routines. The
publication pin also checks the exact grader configuration before and
after querying.
Historical synthetic plan identities remain stable.

On native Linux arm64, the installed 0.1.0 wheel and maintained tools
closed all 72 generated slots and 40 exact binding reads. The supervisor
rejected the original ranking credentials, verified the separate mount
views and recovered the unchanged journal for grading. A second generated
exercise interrupted ranking after admission, preserved the failed journal
and one-use reservation, refused grading and verified cleanup. All 138
scoped unit and four scoped containerized integration tests passed, as did
the six Linux static profiles. The configuration-pin follow-up passed
142 scoped unit tests, the same four integration cases, and both
installed-wheel native rehearsals. The generated proof used no model and no
held-out inputs. The exact sealed runtime and its activation remain
separate from this source and generated qualification.

The maintained PostgreSQL readback queries the accepted run and its
portable receipt together through an explicitly supplied observer.
The legacy command adapter is owned by the test fixtures. The split
catalog observer now refuses both a login-enabled catalog owner and
a catalog owner with an extant session. The grade-plan test reads the
independently bound authorization from disk and refuses changed
ranking identity or a noncanonical payload.

The scoped isolated Linux unit selection passed 28 tests. Six scoped
integration cases passed, including the mixed-v1 six-arm check. The forward projection replayed
all 420 public context observations with unchanged ranks and 120
explicit literal-scope partials. The exact 868 package inputs remained
unchanged. The maintained supervisor, full generated model rehearsal
and sealed study activation remain open.

The split grader now requires a publication pin issued through the
same catalog observer as the capture reader. The pin binds the grade
configuration, both login identities, catalog name and retained
projection inputs. Its live revalidation repeats the restricted
publication read. The grade binder refuses an otherwise valid pin
issued by a different reader before it can load grade inputs.

The native Linux ARM64 generated rehearsal used the retained 0.1.0
wheel and completed all 72 slots and 40 binding reads. It refused a
pin from the previous fixture adapter before using the bound grade
pin. It also refused substituting a distinct pin with identical serialized
publication fields at the grading entry point. The interrupted run retained the reservation and incomplete
journal, refused publication of the grade release, and verified
catalog and process cleanup. All 54 scoped isolated Linux unit and
six containerized integration tests passed. Six static profiles
passed and the renewed 420 public context observations kept the same
ranks. The sealed supervisor and actual study remain pending.

The split grade observer also verifies effective CONNECT access before
readback. The study database must be accessible and every other
connectable database must be inaccessible to the observer. This includes
access inherited through PUBLIC. The disposable integration fixture
reproduced the old acceptance of a direct cross-database grant and now
refuses direct and PUBLIC grants as well as revoked study access in
an already open session. The native generated run refused both grant
variations before catalog readback or grade reservation, then completed
72 slots and 40 binding reads with the restricted grant. The run used
no model and kept the sealed cohort closed.

The matched worker seal now verifies each actual document's model-text
digest against its prepared descriptor before accepting the reply.
A generated regression changed the model text while retaining the
descriptor identity and a matching authenticated worker request.
The original seal accepted the substitution. The corrected seal
refused it. It also refuses malformed preparation records and text
before accepting descriptor identities. The native generated handoff, scoped integration and public
calibration continued to pass with the original admitted text.

The matched W5 worker request is built from a current SQLite and
PostgreSQL publication pair before the study vector batch exists.
It binds the launch plan, evaluator commitment, prepared document
descriptors, scheduled fusion queries and artifact profile. It
reconstructs each excerpt from the frozen source bytes and checks the
descriptor against the accepted PostgreSQL publication before applying
the existing metadata and excerpt privacy rules. It refuses substituted
text, foreign scopes, duplicate or stale descriptors, private markers,
invalid attempt identifiers and an existing vector generation. The native generated fixture publishes these exact bytes
through the existing worker exchange, binds an inert reply and proves
separate rank and grade authority across 72 slots and 40 binding reads.
The proof opened no held-out data and started no model.

The generated controller exchange also checks its acknowledged
admission against the exact rank plan, request bytes, source closure
and artifact profile. A valid generic admission with a different
operator decision, launch or protocol reference refuses before the
inert supplier replies. The corrected native split-logins fixture
completed the same 72 slots and 40 owned reads with the matched
admission, and the scoped tests exercised the unchanged generic
delivery path.

### W5 optional capability lifecycle

The canonical MCP subprocess now has a maintained PostgreSQL core
regression check alongside the existing SQLite Local check. Profile
discovery and stored-seed similarity return `disabled` without explicit
selection. With selection, core PostgreSQL returns `extension_absent`
and SQLite returns `sqlite_unsupported`. Ordinary navigation still
returns results after both semantic refusals, the PostgreSQL extension
census stays empty, and the accepted graph is unchanged. These two
MCP integration checks and three scoped storage/fusion checks passed
in the managed ARM sandbox with terminal cleanup.

The retained 0.1.0 wheel then passed two positive disposable runs on
native Linux ARM64 with the exact retained PostgreSQL 16 and pgvector
0.8.7 provider. The installed MCP subprocess discovered the selected
synthetic profile and returned four exact cosine candidates. It refused
disabled, stale and private-input cases. The storage check verified
reader and writer privileges, logical restore in a second database,
preserved ACLs and principal, and optional teardown with canonical rows
intact. Revoked SELECT and unaccepted publications refused. Both owned
containers and their temporary images were removed. These runs used
synthetic vectors and kept the sealed inputs and model closed.

For a supported enabled Server deployment, retain this negative control
and prove the positive path on the exact installed artifact:

| Claim | Proof owner and remaining evidence |
| --- | --- |
| Explicit enablement and qualified provider | [ADR 0051 D15](../adr/2026/08/0051-postgresql-extension-and-database-capability-architecture.md#d15--the-exception-gate) owns admission. [ADR 0199](../adr/2026/11/0199-pgdg-prebuilt-disposable-pgvector-qualification.md) covers disposable PostgreSQL 16 ARM SQL/ABI evidence. The supported provider, platform matrix, install route and readiness are still open. |
| Correct read-only retrieval | Reuse the [profile and stdio proof](../../src/test/int/python/repomap_kg/storage/embedding_profiles.int.test.py). Bind model, dimension, representation, rebuild and current publication to the installed selected path. Confirm disabled, stale and private-input refusals on that artifact. |
| Change, rollback and revocation | Reuse the [candidate runtime boundaries](../../src/test/int/python/repomap_kg/storage/semantic_candidate_runtime_boundaries.int.test.py) and [publication checks](../../src/test/int/python/repomap_kg/storage/semantic_candidates.int.test.py). On the installed path, carry a selected tuple through changed/deleted sources and a failed generation, then prove revoked input cannot be read and the remaining graph can. |
| Recovery | Select an owned restore or rebuild path and validate its output before accepting it. The [D9 extension restore proof](../../src/test/int/python/repomap_kg/runtime/d9_extension_restore_pgvector.int.test.py) has a disposable scope. A supported release needs exact installed provider/version identity and post-recovery graph and profile readback. |
| Exact and approximate retrieval | The documented MCP path uses exact cosine candidates. If the supported matrix includes approximate retrieval, rerun the [ANN provenance owner](../../src/test/int/python/repomap_kg/retrieval/semantic_observed_ann.int.test.py) and its exact-versus-approximate recall controls on the qualified environment. Preserve the separate matched-study quality outcome. |

The current configured Server scope accepts only public-dev graphs with
public-dev source bindings for these optional reads. Production extension
admission and broader input classes remain open.

## W6 Rust preflight

The retained CI173 native AMD report passed 13 fixture comparisons
covering 420 item claims and five curated navigation tasks. Ten scoped
sandbox checks on the current local source also passed witnessed
PostgreSQL publication, readback, and refusal cases. The internal pilot
and the configured installed Server workflow remain separate acceptance
items.

The tagged rust-analyzer stdin parser is a candidate for a bounded
comparison. Its Linux amd64 release asset has an upstream digest, and
the entrypoint can emit token and node spans without loading a project.
The alternative still needs artifact admission and a same-host comparison
against the incumbent. [Tagged parser entrypoint](https://raw.githubusercontent.com/rust-lang/rust-analyzer/2026-11-23/crates/rust-analyzer/src/cli/parse.rs)
[Upstream release](https://github.com/rust-lang/rust-analyzer/releases/tag/2026-11-23)

A scoped PostgreSQL integration published three snapshots using the
existing witnessed Rust pilot and its synthetic parser. Renaming the
function advanced its current identity. Removing the last Rust input
left no Rust rows in the newest run. The historical canonical rows
remained with their original last-seen run IDs, and the old raw
observations kept their source spans. All three cases passed with
terminal cleanup.

Request-pinned navigation returned `publication_absent` after each
direct pilot publication. That reader requires a portable-worker
publication identity. The staged Rust publisher has a different
authority, so this proof establishes publication lineage and history.
A supported Server workflow needs a selected publication and locator
contract, plus installed artifact evidence. The retained ARM and AMD
Tree-sitter profiles passed the existing inert lock and archive checks
without importing either native module or running a container.

The same upstream release also publishes a Linux arm64 asset. The
retained arm64 Tree-sitter archives match the pinned lock, and an
existing arm64 SDK provides a native comparison route. The tagged
rust-analyzer CLI emits syntax nodes and token spans after calling
`SourceFile::parse(...).tree()`. Its output omits the parser's diagnostic
list. A bounded comparison can measure structural and navigation
coverage on the same public fixtures and record diagnostic availability
explicitly. Acquisition and runtime admission remain pending.
[Exact upstream parser](https://github.com/rust-lang/rust-analyzer/blob/37721d141370e0904033f7fc3a3abe11c446c4c1/crates/rust-analyzer/src/cli/parse.rs)
[Upstream release](https://github.com/rust-lang/rust-analyzer/releases/tag/2026-11-23)

The retained 0.1.0 wheel exercised the real pinned Tree-sitter profile
and direct publication on disposable PostgreSQL 16.15. The macOS arm64
parent used the locked Psycopg Python wheel with the host's dynamically
loaded libpq 17.10. Native arm64 Linux parser containers used the
existing offline profile and settled after each run. This is an
installed pilot diagnostic.

The three publications produced eight, eight and zero current Rust
nodes. Canonical readback matched the witnessed nodes, and stored
observations retained both function spans after deletion. The
unchanged Python fixture remained visible. The scoped navigation and
node-location readers returned `publication_absent`, which confirms the
direct publication boundary with actual parser output. A closed witness
also refused staging.

[Selected ADR 0232](../adr/2026/11/0232-opt-in-rust-server-publication-readback.md)
defines the scope for an explicit Server workflow and a distinct
readback authority. A clause-by-clause source audit found no remaining
source gap; installed and hosted qualification of the workflow remain
open.

## W7 current interactive preflight

The retained 0.1.0 wheel repeated the 39-file workload on macOS arm64
with Python 3.13.12. All 13 Local commands met the existing limits.
Refreshes took 3.20 and 3.22 seconds against the 15-second limit. The
slowest other command took 0.27 seconds against the two-second limit.
Peak command RSS was 82.3 MiB against the 256 MiB limit. Sampling the
owned temporary directory every 100 milliseconds found zero regular-file
logical bytes. During the pre-commit interrupt rehearsal, the concurrent
read took 0.28 seconds and generation 1 remained accepted until the
retry published generation 2. The owned writer group, workspaces, and
temporary directory settled.

The same wheel ran 18 commands in the representative Linux arm64 Server
fixture with Python 3.12.16 and PostgreSQL 16.15. The slowest refresh
took 7.31 seconds, the slowest lexical build took 1.51 seconds, and the
slowest interactive call took 0.60 seconds. Peak command RSS was
67.7 MiB. All three time classes and the command memory ceiling passed.
The 470 samples found zero regular-file logical bytes in the dedicated
temporary directory. The Server run retained two shared-counter reports,
verified managed backup and restore, and verified resource cleanup.
These budgets cover the named commands and fixture. Shared PostgreSQL
counters, physical disk use, and whole-system memory retain their own
measurement scopes.

The [current Server lifecycle fixture](../../src/test/int/python/repomap_kg/ops/first_use_server.int.test.py)
passed its assertions on the candidate. While the validated successor was
staged, a separate reader held the accepted generation for compact context
and native lexical queries. The earlier selection became stale after
publication. A planned read budget of four times the selected fixture bytes
refused before extraction and left the accepted pin intact. The sandbox
reported one unattributed host container at final cleanup, so this run
supplied functional evidence with incomplete cleanup. A subsequent exact
scoped repeat passed the lifecycle assertions and the terminal sandbox
cleanup check. This closes the disposable fixture's interactive proof.

| Stage | Implemented control |
| --- | --- |
| Discovery and capture | Governed defaults allow 100,000 directory entries and three stable-capture attempts. Per-call read, write, open and elapsed ceilings are optional. The first-use refusal covers the planned read lower bound. |
| Extraction and workers | The portable protocol sets a 600-second worker deadline with 4 GiB artifact and 1 GiB streamed bundle limits. The first-use fixture operates below those limits. |
| Staging and publication | Staged ingestion validates before publication. The Server fixture exercises readers before and after the new publication becomes visible. |
| Lexical indexing | Projection defaults cap files at 65,536 and aggregate input at 256 MiB, with 1 MiB per input artifact, 256 KiB projected per file and 80 lines or 8 KiB per chunk. The default PostgreSQL build statement timeout is 30 seconds. The fixture exercises build, query and revoke. |
| Optional embeddings | The first-use workflow runs with embeddings disabled. Optional runtime and cost evidence stays with W5. |
| Graph expansion | Compact context caps seed expansion at five seeds, 64 edges per seed, 128 candidate neighbors and 256 aggregate relations, with a 10-second ledger deadline and backend-specific statement ceilings. |
| Response assembly | Context packaging meters the serialized envelope against the caller's budget and caps the minimal budget-error envelope at 512 bytes. |

For representative laptop acceptance, freeze the artifact, source scope,
file and byte counts, read/write workload, concurrency, and time and
resource criteria before execution. Report wall time, per-process peak RSS,
temporary storage and cancellation with their measurement scopes. The
maintained first-use fixtures and the current Server overlap evidence
remain available for that integrated acceptance.

Checkpoint A's hosted measured shard m2 passed with a verified artifact
receipt for merge `7bfc9901bac9b8a5b3233d0b4a6be4ccd6007fdf`. Its four accepted
verdicts cover eight installed-environment observations, 13 installed
Local observations, five installed Server observations and 15 Server
recipe observations. The shard's terminal cleanup passed. These runs
used the Checkpoint A source and forward the checked installation and
resource scenarios at that scope. Aggregate hosted coverage and the
later owned-deployment acceptance still require their respective gates.

CI174's verified first-use census supplies hosted timing evidence for
all three recipes. The largest recorded wall-clock call within each
recipe was 4.99 seconds across 13 Local observations, 10.76 seconds
across eight mixed observations, and 2.03 seconds across 15 Server
observations. These are individual steps from this runner and workload.
Peak RSS, physical I/O and representative laptop limits require their
own measurements or decisions.

A separate laptop source-mode Local rehearsal used two public-source
generations of 39 files. The second generation changed a single guide.
The metadata plans agreed with the closed inventory at 409,505 and
409,520 bytes, with no symlinked files. The rehearsal published both
generations, refused the old pin after publication and returned a fresh
Python definition. A planned 1,638,080-byte read limit refused before
extraction and preserved the accepted pin. The second refresh took 3.56
seconds in this rehearsal. The fresh context command took 0.44 seconds
and emitted 15,469 bytes including its newline under a 16,384-byte packet
budget. These are individual observations from a disposable source
checkout.

The matching Server source rehearsal used the same two generations on
disposable PostgreSQL in the native ARM sandbox. An explicitly
body-authorized Python binding supplied lexical search. Context and
lexical readers saw generation 1 while the successor was staged.
After generation 2 committed, the old pin became stale and a governed
read budget refusal preserved the new pin. Lexical build and rebuild
took about 0.90 and 0.91 seconds. The first refresh took 3.03 seconds.
The second took 3.16 seconds including the interleaved reads. Managed
sandbox cleanup passed. These wall-clock observations cover the fixture
and its measured operations. The final installed and owned deployment
still need the selected release artifacts.

A development wheel installed with hash-pinned dependencies in a clean
macOS arm64 Python 3.13.12 environment ran the two-generation workload
with network denied. The first wheel run exposed a missing
`CLOE_GO_HELPER` handoff to portable refresh. The corrected worker carries
the operator-selected helper path into its closed environment. The
existing executable check still applies. The Linux ARM packaged-worker
scope verified the configured helper with the package-local binary absent.

The two installed Local refreshes took 3.34 and 3.28 seconds. All 13
measured commands passed the predeclared 15-second refresh and two-second
readback limits. Maximum command RSS was 81.8 MiB against a 256 MiB
limit. Sampling the owned temporary directory every 100 milliseconds
found zero regular-file logical bytes, and it was empty after the run.
These measurements do not cover transient files between samples or the
database and portable worker's other owned directories. The installed
readback confirmed stale and fresh pins, a governed refusal that
preserved the accepted pin, and observed Go function evidence. This is
macOS Local development-wheel evidence.

A separate run used the same installed wheel and the maintained test
barrier to interrupt a writer before commit. A concurrent reader returned
generation 1 in 0.27 seconds. The accepted pin stayed at generation 1
after the interrupt, and the retry published generation 2 with generation
1 as predecessor. The owned writer process group settled and the worker
workspaces and temporary directory were empty. The managed Linux sandbox
also passed the maintained pre-commit killed-writer recovery and
post-commit SIGINT reconciliation cases, with terminal cleanup.
The corrective launcher retains a usable package-local helper and passes
the operator path when a wheel cannot use its own helper. The existing
worker executable checks still apply. The native Linux ARM worker probe
verified Go output from both paths. It preserved the packaged helper
when the parent supplied an instrumented helper filename and refused
six absent or invalid configurations on the wheel-style path. The
rebuilt macOS wheel passed both refreshes in 3.65 and 3.34 seconds and
passed the same pre-commit interruption and recovery walkthrough.
The same development wheel ran the public subset through the installed
CLI on Linux arm64 with CPython 3.13.12 and disposable PostgreSQL 17.
Native Psycopg 3.3.6 linked to system libpq 17.11. The installed migration
catalog applied and replayed 17 migrations. Cancelling a live diagnostic
query left the connection usable. The separate Go helper came from the
same source and produced observed Go function evidence in the graph.

The first refresh took 2.97 seconds. The second took
4.18 seconds including the synchronized reads. At the publication barrier,
compact context and ranked lexical search still read generation 1. After
commit the old pin was stale and the new pin returned generation 2.
Ranked, phrase, and literal modes located the selected Python source.
The budget refusal preserved generation 2 and lexical revocation made
the old index unavailable. Both refresh resource-view reports were
complete. The cluster and isolated container shut down with verified
cleanup.

The maintained first-use recipe also passed on the current source in the
managed native ARM sandbox. All 13 Local, 15 Server and eight mixed
observations reconciled with the expected refusals and terminal cleanup.
The source recipe and installed public subset prove their own workloads.

These observations cover direct installed Linux arm64 Server and macOS
Local on one development wheel. A separate scoped source check passed
configured coordinator credential handling and fenced publication with
disposable PostgreSQL.

The retained development wheel from `90c04b5b` also ran foreground
coordinator mode on Linux arm64 with network access disabled. The
fixture used a private bootstrap credential file and separate runtime
roles on disposable PostgreSQL. An offline submission refused. Two
refreshes published two versions of one synthetic Python file, and
both context pins bound their generation to the responsible job.
Replaying the first key returned the original job. The coordinator,
cluster and container stopped cleanly. CLI, coordinator and runtime
source owners match the later candidate at `d298e9f0`. Final release
artifacts, Linux amd64 qualification and the actual deployment remain
open.

The retained explicit-home wheel also passed the representative
macOS Local workload using the same predeclared limits. All 13
commands passed, the two refreshes took 3.25 and 3.20 seconds, and
maximum command RSS was 81.8 MiB. Sampling the owned temporary
directory found zero logical bytes. The disposable pre-commit
interrupt preserved generation 1, with a concurrent read in 0.27
seconds. Retry published generation 2 and the owned process group,
worker workspaces and temporary directory settled.

With the same current development wheel and reference PostgreSQL 16.15
Trixie image, the 39-file Server workload refreshed in 3.50 seconds and
3.98 seconds. The second elapsed measurement includes the synchronized
context and lexical reads of the previous accepted generation.
The old pin became stale after commit, the planned refusal preserved the
accepted pin, and both resource reports were complete. Managed backup
and restore, query cancellation with connection reuse, and full
disposable cleanup passed. This covers the public fixture and named
development artifacts. Final artifacts and the owned deployment retain
their separate acceptance requirements.

The retained 0.1.0 rehearsal wheel from the reviewed `7155fc96`
source also ran the same workload. All 13 installed macOS arm64 Local
operations met their predeclared limits. Refreshes took 3.23 and 3.22
seconds. Maximum command RSS was 81.9 MiB, and 100 ms sampling found
zero regular-file logical bytes in the owned temporary directory.
Interrupting the staged writer preserved generation 1. A concurrent
read completed in 0.26 seconds, and retry published generation 2 with
settled worker and temporary state.

On Linux arm64 Server, the same wheel's two schema 3 reports passed
the installed offline validator. The first and second staged-writer
brackets measured 62,266,968 and 62,656,736 bytes of cluster WAL
position movement. Database temporary-byte deltas were 0 and
18,636,800. These are shared counter samples. The second bracket
included concurrent readback. All lifecycle checks and exact
disposable cleanup passed. These runs extend the installed reference
evidence to the retained proposed artifact. Final platform and owned
deployment qualification remain open.

The same retained wheel also passed 18 instrumented installed Server
commands on Linux arm64. Its package source, metadata and dependency
lock match the unadopted rehearsal candidate `1e1a5d46`. The two refreshes
took 3.24 and 4.04 seconds against a predeclared 15-second bound. The
second elapsed time includes interleaved context and lexical reads.
The first and second refresh consumed 2.55 seconds of accounted CPU
time each. The largest command peak RSS was 66.3 MiB against 256 MiB.
The dedicated temporary-directory sampler observed zero regular-file
logical bytes in 313 samples and verified the directory was empty at
completion. Other commands also met their predeclared limits, and
disposable cleanup passed.

The 13 retained Local timing files matched the previously reported RSS
and elapsed observations. Their two refreshes used 3.17 and 3.19 seconds
of accounted CPU time. Taken together, these records cover the named
public workload, command-level CPU and peak memory, and each harness's
sampled temporary directory. They leave concurrent total RSS,
PostgreSQL process memory, physical I/O and the owned deployment
outside the measured scope.

On the staging-derived candidate, 65 scoped unit cases checked the
worker's typed artifact-bound refusals and cancellation, lexical source
admission, statement and relation work limits, and serialized context
packet budgets. These checks complement the installed Server staging
barrier and planned read refusal. Optional embeddings retain their W5
evidence requirements.

The same workload found a W4 Go citation gap. The SQLite graph contained
observed source evidence for the Go function, and scoped ranked compact
context returned zero items with an unlocatable-kind omission. An
isolated single-rule source probe returned two items including the
expected source location, on the same generation and under the same
budget. The cited scope is only observed Go function evidence.
A scoped PostgreSQL/SQLite parity test then supplied persisted canonical
evidence and confirmed that both readers cite the observed matching row
while excluding inferred and mismatched rows. An earlier Server refresh
fixture lacked the Go helper. With a helper at the package path, a
disposable native ARM Server refresh published real Go source and the
isolated rule returned ranked and exact citations with the expected
binding, file, and observed evidence. The scoped test and cleanup passed.
The narrow rule is documented in [proposed ADR 0224](../adr/2026/11/0224-go-function-direct-context-evidence.md).
Adoption and installed release evidence remain open.

### W7 disposable workload acceptance

The staging-derived 0.1.0 source at `2e3e892a` passed the maintained
Local, Server and mixed recipes. Their reconcilers accepted 13, 15 and
eight observations respectively, including expected refusals, stale
selection, lexical revocation and cleanup. The three scoped integration
cases also verified rejection of altered or incomplete evidence bundles.

Installed rehearsals used the same retained 0.1.0 wheel with SHA-256
`26feb97c29aded4c1a489f7cb209493a2887fb156582f2cfebfa474e84b8a4bd`.
Its package inputs match the tested candidate. The measured installed
commands below belong to their own workloads.

| Installed workload | Commands | Slowest refresh | Peak command RSS | Peak sampled temporary files |
| --- | ---: | ---: | ---: | ---: |
| macOS arm64 Local, representative public subset | 13 | 3.22 s | 82.3 MiB | 0 bytes |
| Linux arm64 Server, representative public subset | 18 | 7.31 s | 67.7 MiB | 0 bytes |
| Linux arm64 Server, mixed material | 17 | 0.90 s | 62.8 MiB | 0 bytes |

All three rehearsals met their declared command ceilings. The mixed
workload moved from five files and 1,159 bytes to four files and 771 bytes.
Its two refreshes consumed 0.85 s and 0.80 s of accounted command CPU.
The slowest interactive call took 0.59 s and lexical build took 0.54 s.
The 219 temporary-directory samples covered regular-file logical bytes,
and the dedicated directory was empty at completion.

The mixed workflow returned code, documentation and permitted message
metadata with the sources hidden. The message body remained excluded.
After deletion, a stale selection refused and current enumeration omitted
the message. Explicit identity lookup still located its historical record.
The representative Server rehearsal exercised readers during staging.
The separate Local interruption preserved generation 1 and retry
published generation 2. The disposable process, database and temporary
resource cleanup checks passed.

These results accept the named disposable W7 workloads. Command RSS
measures each awaited process as reported by the operating system.
The temporary-file figures cover the sampled dedicated directories.
The installed results cover the tested platforms and retained wheel.
The owned deployment and final release platform qualification remain open.

## W8 packaging preflight

The current 0.0.4 development source passed the
[source-distribution round trip](../../src/test/int/python/repomap_kg/runtime/arch7f_release_wheel.int.test.py)
in the managed test sandbox. The source archive rebuilt a wheel with
equivalent member payloads. Both wheel inventories and RECORD files
validated, and the isolated Local install reported the expected CLI
version. The sandbox reported zero terminal volume residue.

A [file-only index rehearsal](../../src/test/int/python/repomap_kg/runtime/arch7f_release_wheel.int.test.py)
resolved the same development version by distribution name in a fresh
Local environment. The installer report matched the exact wheel digest
and a file URL. The child used the installed entry point and the
verified SDK dependency projection. The canonical MCP entry point
returned code and document locations with the original graph source
hidden, without changing the database bytes. A mismatched wheel
payload and Python 3.11 were both refused. The final package-index rehearsal still
needs the intended 0.1.0 artifacts and dependency distribution route.

A follow-up on Linux arm64 and CPython 3.13.12 resolved both the development
wheel and the exact locked `typing-extensions==4.16.0` wheel from one file
index. A fresh environment without system site packages passed dependency
checks and the installed CLI and source-blind MCP probes. The resolver
refused a missing dependency, corrupted dependency, corrupted project
wheel, and Python 3.11. Source package inputs and lock bytes matched the
corrected Checkpoint A candidate. The managed runner hit registry rate
limits before pytest, so this evidence is from the package probe run
directly in the cached SDK container with networking disabled and the
checkout mounted read-only. The installed environment used the file index
for its runtime dependencies.

The successor development source at `53082214` passed the source
archive round trip and file-only index rehearsal on both macOS arm64
and Linux arm64. Both used the same 868-input census. On macOS with
CPython 3.13.12 and network access denied, the file index supplied
both the rebuilt wheel and its hash-locked dependency to a fresh
environment. The direct and rebuilt wheels had equivalent payloads.
The installed CLI reported 0.0.4, and MCP returned its source-blind
locators without changing the database bytes. The managed Linux run
used the verified SDK dependency projection and refused corrupted
wheel bytes and Python 3.11. Its 12 scoped cases and terminal cleanup
passed. This is development-version distribution evidence. The final
package artifacts and support matrix require their own qualification.

On native Linux arm64, a clean Server environment resolved the retained
0.1.0 wheel and the locked typing dependency by package name from a
temporary file-only index. Both installer selections matched their
expected versions, local URLs and SHA-256 digests. The resolver refused
a missing dependency, a corrupt dependency wheel and a corrupt project
wheel. The environment then completed the existing offline dynamic
Psycopg bootstrap, PostgreSQL 16.15 lifecycle and managed restore.

After hiding the configured source directories, the same installation
served the WorkLedger code location and compact-context document via
canonical read-only MCP using the configured read-status login. The
checked publication and canonical table digests stayed identical, and
the read-role sessions and disposable containers closed cleanly. This
is installed Server evidence for the retained wheel and Linux arm64.

A fresh Linux arm64 CPython 3.13.12 Server environment ran the documented
Psycopg bootstrap offline. The build used the three hash-locked tool
wheels, the verified Psycopg 3.3.6 wheel and psycopg-c source archive, and
the SDK's matching Debian libpq 17.11 headers and runtime. The installed
C extension declared a shared dependency on libpq and loaded the same
system library resolved by pg_config. The binary bundle was absent.
The separately installed development wheel applied 17 graph migrations
and reapplied them idempotently in a disposable PostgreSQL 17 cluster.
A bounded psycopg cancellation interrupted an active query, after which
the connection answered a new query. The cluster stopped and the
network-disabled container exited cleanly.

The same installed code and dependency route completed a two-generation
Server rehearsal through the direct CLI and an explicit configuration.
On the disposable PostgreSQL 17 UTF-8 cluster, ranked terms, phrase, and
literal captured-text searches returned the fixture's expected source
locator. After refresh, the prior context pin and lexical index were
stale. Rebuilding excluded the deleted source. Revocation made lexical
search unavailable while canonical context remained readable.

The first direct staged refresh failed when given only the CLOE
password-file setting. The source correction resolves the existing CLOE
credential in the trusted refresh process and supplies it to both the
staged admission and publication connections. The native Linux arm64
rehearsal repeated both generations and all three lexical modes with
the configured file as its sole credential and SCRAM on container
loopback. Coordinator workers retain their separate publication
credential. A setup attempt with SQL_ASCII returned a lexical
schema-readiness refusal, so the successful rehearsal used UTF-8.

A separate installed recovery rehearsal wrote a private custom-format
archive of generation 2 and replayed it into a new database in the same
disposable cluster using native PostgreSQL clients. The original database
kept its active index. The installed lexical reconciliation removed the
restored authority and derived rows and left the canonical counts intact.
The restored CLI returned the same three context items and refused
lexical queries with the restore invalidation reason. The archive digest
was unchanged by replay, and the cluster and archive were discarded.

Three scoped managed integration cases passed on the current source.
They covered backup manifest boundaries, extension-aware dump and
restore with synthetic SQL fixtures, and the PostgreSQL lexical
lifecycle through restored-index invalidation. The sandbox cleanup
reported zero owned volume and image residue. The managed-home control
plane, final Linux amd64 and PostgreSQL 16 artifacts, upgrade, and registry
route still need release qualification.

The native macOS arm64 rehearsal used the exact published v0.0.5 tag
source and the current development input census. Both wheels and the
pinned Local dependency were installed by hash in isolated environments.
The maintained conversion workflow ran with network access denied. It
verified source-blind MCP readback after config conversion, restoration
from the original backup, and an advance to generation 2. Rolling back
restored the original home bytes and the predecessor still answered.
An unselected fixture home stayed unchanged. The disposable environments
and backup were removed after recording their identities and outcomes.

A disposable 0.1.0 projection rehearsed the version change without
changing the roadmap candidate. Its source archive rebuilt a wheel
with equivalent member payloads and both RECORD files validated. The
file-only index selected the projected distribution and the existing
locked Local dependency by name and hash. The installed CLI reported
0.1.0 and read code and document locations through MCP with the
original sources hidden. Missing and corrupted dependencies, a
corrupted project wheel, and Python 3.11 were refused. The rehearsal
artifacts provide packaging evidence for the projection. The actual
release artifact and its publication inputs remain open.

The same projected wheel passed conversion and rollback from the actual
v0.0.5 preview source on macOS arm64. The predecessor still reports
0.0.4. Its inventory now validates its own metadata prefix before the
recovery checks. The test rejects the candidate's 0.1.0 prefix for that
wheel. Installed readback, backup restore, publication generation 2
and rollback passed in isolated environments. Both maintained preview
upgrade cases also passed in the managed Linux sandbox.

The final freeze needs 0.1.0 across the project and lock metadata, package
and CLI identity, installed-proof pins, and public export target. The
disposable initializer change invalidated seven of 47 active dynamic
attestations. Replay resolved exactly the same edges for all seven and
11 focused unit cases passed with the new version pin. Two replacements
passed the append-only rule in the initial replay. Five needed renewed
test evidence because the support owner or optional-import test retained
its bytes. The later projection below supplies that evidence using the
existing rule and preserves the complete four-record optional-import
group.

Record the full archive digests separately from member equivalence. Retain the
file bytes used for the package-name rehearsal and supported platform
checks. Bind the predecessor by the exact v0.0.5 source and wheel
digests because its metadata also reports 0.0.4. Native Local, the chosen Server provisioning path, and the owned
deployment still need evidence from the intended release artifacts.

A synthetic Markdown locator replay held inputs constant and changed the
extractor version from 0.0.4 to 0.1.0. The raw observations and canonical
evidence changed identity, and the bundle hash changed even though the
row counts matched. The final version selection is therefore an evaluation
input. Freeze it before definitive trials where it affects evidence.

The two retained public workload generations each produced 5,895 raw
observations from 39 files in both native macOS installations. Exactly
859 per generation changed their extractor version. All other fields
and row order matched, and 5,036 observations per generation were
byte-identical. The installed package files matched except for the version
initializer. The fixture and pinned Go helper passed byte checks, and the
probe ran with networking denied. This is installed extraction evidence
for the disposable projection. Definitive retrieval and release
qualification still require their frozen inputs.
Carry earlier results forward only under a protocol-approved equivalence
proof whose scope covers the changed identities and custody bindings.

The [v0.2 search decision packet](cloe-v020-search-decision.md) records the
current recommendation and the outcomes still needed to confirm it.

A native Linux arm64 rehearsal installed the retained sdist-rebuilt
0.1.0 projection and exercised PostgreSQL 16.15 with dynamically linked
libpq 17.11. The installed application applied all 17 migrations,
verified idempotent reapplication, cancelled an active query and reused
the connection. The maintained public workflow passed both refresh
generations, concurrent staged reads, stale-pin and revocation refusals,
budget refusal and both resource reports in the isolated stack. The
PostgreSQL 16 behavior now has projected artifact evidence. The native
amd64 reference environment, its archive recovery and the final release
artifact remain qualification work.

The same projected wheel also passed the managed format-2 backup,
inspection and restore flow with pinned PostgreSQL 16.15 clients. It
refused to overwrite the existing fixture database and restored an
unchanged archive into the absent target. Sorted row digests verified
the exact canonical nodes, edges and two runs. Restore invalidated the
derived lexical rows and removed their public ACL. This was a disposable
native arm64 test stack. A successor reran the installed workflow and
managed recovery with the exact pinned PostgreSQL 16.15 Trixie image and
its native clients. Its platform manifest, config and all 14 rootfs
layers matched the frozen image record. The SDK hosted the projected
wheel, so this proves the reference database side on arm64. The final
application image, native amd64 run and owned deployment still require
their own evidence.

After the explicit-home cutover, the disposable 0.1.0 projection
`047a9c27` appended seven initializer-bound successor records. It
preserved the historical prefix, all 47 active records, their resolved
edges, and the four-case optional-import group. The maintained public
wheel test builds at the selected export-policy version and checks
package, CLI and artifact correspondence. Historical preview fixtures
continue to use their shipped versions.

The projection passed 51 scoped unit cases, five packaging and upgrade
integration cases, six Linux static profiles, and a local public export
policy rehearsal. On macOS arm64 with CPython 3.13.12, the direct wheel
and the sdist-rebuilt wheel matched across 870 member payloads. Their
archive digests differed. A fresh installation resolved the retained
rebuilt wheel and its locked dependency from the offline index, then
verified source-blind MCP readback with unchanged database bytes. The
same retained wheel converted the exact v0.0.5 predecessor, advanced
the refresh generation, restored the backup and rolled back coherently.

Exact-source checks found two additional release owners. The inherited
Rust qualification manifest refused the explicit-home Dockerfile change
and the version initializer change. Its successor preserves the
274-member closure, renews those two digests and binds the new manifest
to a manifest-free source checkpoint. The earlier manifest remains in
the record. The real guard accepted the disposable fast-forward and
exact-tree merge and refused a squash with the same tree.

Independent review also caught the navigation golden replay. The
corrected projection `7155fc96` updates the 67-case replay's exact
version, bundle and raw payload evidence and verifies both adjacent
version transitions. The corrected source passed independent review,
176 scoped unit cases, 11 containerized integration cases and all six
Linux static profiles. Four unit selectors for absent standalone
workflows skipped. The 868 package inputs match the native artifact
rehearsal byte for byte. Static W5 source correspondence reaches the initializer from the
rank and grade roots. The model-worker source set and bytes match.
Rebind the actual rank and grade treatments before activation.

The selected local release source now reports 0.1.0 in the project
metadata, lock project entry, package, CLI and public export policy.
Dependencies and their resolution are unchanged. Seven initializer-bound
attestations were appended after independently re-resolving their edges.
All 47 active records, including the four-case optional-import cohort,
and the historical prefix were preserved. The maintained 67-query
navigation fixture records the new version-bound identities, with both
adjacent version transitions checked. Released preview fixtures retain
their shipped metadata.

The freeze passed 152 scoped unit cases and five containerized packaging
and upgrade cases. The local offline macOS arm64 artifact build verified
the direct and sdist-rebuilt wheel across 870 member payloads. The
retained rebuilt wheel resolved from a file-only index and served
source-blind MCP readback. Qualify the selected staging-derived artifacts
and bind definitive treatments to their exact versioned source before
reserving trials.

The seven-arm W4 public calibration on the frozen version accounted for
all 420 observations with unchanged ranks. The 120 graph-literal slots
retained the expected partial status. The calibration used public fixtures
and ran zero held-out requests.

### W8 release support matrix

The matrix identifies the environments to qualify against the final
0.1.0 release artifacts. Record OS, architecture and interpreter for each
qualified row. Keep optional capabilities outside the advertised matrix
until the corresponding runtime and input class are accepted.

| Environment | Evidence available | Final qualification still required |
| --- | --- | --- |
| macOS arm64 SQLite Local | On macOS 27.2.1 with CPython 3.13.12, the retained 0.1.0 wheel passed file-index installation, fresh source-blind MCP, exact v0.0.5 conversion, backup replay, generation advance and rollback. | Bind the retained evidence to the selected final artifact and distribution route. |
| Owned service and MCP deployment | Disposable conversion and recovery establish the procedure. <!-- PENDING:W1-DEPLOYMENT --> Pending: the owned deployment, recovery and installed MCP readback result will be recorded here. | Apply the reviewed transition to the owned deployment, verify canonical process and module origins, then restart and confirm useful read-only client results. Repeat on final artifacts. |
| Linux arm64 SQLite Local on Python 3.12 | The retained 0.1.0 wheel passed offline fresh use, conversion from the v0.0.5 preview, backup replay and rollback on native Linux arm64 with CPython 3.12.16. | Bind this result to the selected release artifact and decide the advertised platform matrix. |
| Linux amd64 SQLite Local | The retained wheel and exact preview predecessor passed an offline ARM64 control of the portable Local qualification kit. The hosted `w8-native-amd64` job is defined; this repository records no hosted attempt of it. <!-- PENDING:W8-FINAL-CAMPAIGN --> Pending: the hosted native amd64 Local result on the final artifacts will be recorded here. | Install the exact release wheel in a fresh amd64 environment, verify Local refresh and source-blind CLI/MCP, and confirm no Server, parser, or semantic dependency is required. |
| Linux arm64 PostgreSQL Server | The retained wheel passed file-index installation, lifecycle, source-blind read-only MCP and managed restore on CPython 3.12.16 and 3.13.12 with dynamic Psycopg and PostgreSQL 16.15. | Bind the evidence to the final wheel and selected support matrix. |
| Linux amd64 PostgreSQL Server | The retained wheel passed an offline ARM64 control of the Server qualification kit on PostgreSQL 16.15. The kit includes the AMD64 Go helper built from the same Go source tree. The hosted `w8-native-amd64` job is defined; this repository records no hosted attempt of it. CI176's D12 build retained amd64 server inventories ([ADR 0101](../adr/2026/10/0101-trixie-glibc-risk-disposition.md)); that is not a `w8-native-amd64` result. <!-- PENDING:W8-FINAL-CAMPAIGN --> Pending: the hosted native amd64 Server result on the final artifacts will be recorded here. | Qualify the selected PostgreSQL 16 release environment on amd64 with exact artifact correspondence, managed backup and recovery, upgrade and installed application startup. |
| PostgreSQL optional pgvector | Core MCP unavailable-path proof and disposable native ARM provider evidence. W5's reviewed outcome is `inconclusive_floor` (attempt 2 on `8b780635`); the capability is not advertised in v0.1.0. | A later advertisement needs a bounded installed runtime, supported platform and input classes, plus lifecycle and an independent study outcome that measures the comparison. |
| Optional Rust | Retained native AMD pilot qualification and scoped publication checks. <!-- PENDING:W6-FINAL-CAMPAIGN --> Pending: the installed opt-in Rust Server result from the final campaign will be recorded here. | Qualify the selected installed Server workflow and the parser decision. Advertise any Local or other platform combination only after its own artifact proof. |

Both Linux qualification archives were checked against the current
candidate. Their wheel bytes and package inputs matched. The Server
archive also matched the current runtime prerequisites and includes the
AMD64 helper from the same Go source tree. Because the Server harness
reads maintained tools from the candidate, it was rerun offline on native
Linux ARM64 with those tools mounted read-only. The exact wheel passed
install, managed backup and restore, and source-blind read-only MCP.
Both disposable containers were removed. The Server run exercised
recovery within 0.1.0. The Local kit rehearsed SQLite conversion from
the preview. Native AMD64 Local and Server runs remain required.

The release-qualification workflow now has a `w8-native-amd64` job on a
hosted `ubuntu-24.04` x86-64 runner. It refuses a non-native host, engine
or registered x86-64 emulation. It rebuilds both kits in-tree from the
exact merge candidate: the candidate wheel is rebuilt from its sdist, the
v0.0.5 preview is rebuilt from its pinned commit and package input census,
and the locked wheels, psycopg-c sdist, pinned images and public fixtures
are taken by digest. It then runs the Local worker in a network-less,
read-only, unprivileged container and the Server file-index and read-only
MCP rehearsal on PostgreSQL 16.15. It uploads receipts with exit status,
architecture, input and container digests, worker output and verified
container removal. Its first hosted attempt is pending, so this
requirement still stands. The rebuilt preview wheel is bound by its pinned
commit and input census; its wheel digest is recorded in `kit-inputs.json`
but is not yet pinned, and should be pinned from the first hosted attempt.

A separate offline native ARM64 Server rehearsal started with the exact
v0.0.5 source wheel, which reports 0.0.4. Both wheels contained the same
22 graph and coordinator migration payload files. The preview applied
the graph migrations to PostgreSQL 16.15 and published generation 1.
The installed 0.1.0 wheel read that publication and advanced to generation
2. Its managed restore replayed the preview's format-2 backup and matched
the original canonical node, edge, and run census. Both CLIs read the
restored generation 1. The derived lexical index was cleared. The
fixture provisioned the retained Go helper under the expected preview
filename and used the same helper bytes for 0.1.0. The two containers
were removed. This exercises one disposable Server upgrade and recovery
path with CPython 3.12.16 and dynamic Psycopg.

The retained 0.1.0 wheel resolved by name with its locked dependency from
a file-only index on macOS arm64 with networking denied. A fresh Local
home reached generation 1 and answered code and documentation queries
with the sources hidden. The graph and all existing files stayed
byte-identical. SQLite created a 32 KiB shared-memory sidecar and an empty
WAL. A separate home converted from the exact v0.0.5 source wheel
(`739bbb6`, reporting 0.0.4). Both versions restored its backup with the
source hidden. The candidate advanced the restored graph to generation 2,
and rollback restored the original home bytes and modes. The alternate
home stayed unchanged and the temporary environment was removed.

An additional macOS arm64 smoke check used the retained 0.1.0 wheel on
CPython 3.14.0. With networking disabled, a fresh Local environment
resolved the exact wheel and locked typing dependency by name from a
file index. It published generation 1 and returned code and document
locations through canonical MCP after the sources were hidden. The
SQLite database and any nonempty WAL stayed byte-identical. The
temporary home was removed.

A follow-up converted an exact v0.0.5 Local home created on CPython
3.13.12 using the frozen 0.1.0 wheel on CPython 3.14.0. Both versions
replayed the preview backup and returned source-blind results. The
candidate advanced the restored graph to generation 2, and rollback
restored the original home bytes and modes. The alternate home stayed
unchanged. The tested matrix covers these exact interpreter versions,
artifact bytes and macOS arm64 environment. Advertised platform
selection and the owned deployment remain open.

The Python 3.12 rehearsal used a read-only container with networking
disabled. A file-only index resolved the retained 0.1.0 wheel and its
locked typing dependency by exact hash. The installed CLI created a
SQLite Local graph and published generation 1 from the public test
fixture. With the source directories hidden, MCP returned the expected
Python function location and Markdown document. The SQLite database
and any nonempty WAL content stayed byte-identical across the reads.
The same native runtime converted a two-file legacy home created by a
digest-bound wheel from the actual v0.0.5 preview (`739bbb6`, which
reports 0.0.4). The retained 0.1.0 wheel returned the same function and
document citations while the sources were hidden. Both versions
restored the same immutable backup into separate homes. The candidate
advanced its restored graph to generation 2. Rolling back the original
home restored its exact bytes and permission modes, and the predecessor
still answered. An unselected home stayed byte-identical.

SQLite Local fresh installation and preview recovery passed at the
declared Python floor. The same wheel also passed on native Linux arm64
in the provisioned Server fixture using the pinned CPython 3.12.16
interpreter and PostgreSQL 16.15 with dynamic libpq 17.11. The file-only
index resolved the exact locked inputs and refused missing or corrupt
wheels. The installed Server passed 17 migrations, query cancellation
and connection reuse, the 39-file first-use workload, managed archive
restore and source-blind MCP under the read-status role. Canonical
content stayed unchanged across the MCP reads, and the disposable
containers were removed. Native amd64, optional components and the
final release artifacts need their own qualification.

The frozen wheel also exercised a complete coordinated format-2 backup
and restore on native Linux ARM64 with CPython 3.12.16 and PostgreSQL
16.15. A generated fixture used one graph database and one coordinator
database. The verified window held the control and graph locks through
the backup. Restore preflight refused the existing fixture targets.
After the disposable targets were removed, restore replayed the graph
database before the coordinator database, preserved the graph row and
control table census, and kept the archive bytes unchanged. Both
disposable containers were removed. A separate native run repeated
the procedure through a database alias on an isolated bridge with no
host port. Independent sessions confirmed that both maintenance locks
refused concurrent admission during backup and were released afterward.
The application, database and bridge were removed. This proof covers
the generated core topology. A final disposable run used nine graph
databases and one coordinator database. Every graph retained its
distinct fixture row, and the coordinator table census matched after
replay. Removing one member from a copied backup caused refusal
before the command reached the runtime. The original archive remained
byte-identical. The run used the same portless bridge and verified
lock release and resource cleanup.

## Milestones

- **M0:** reconcile the baseline and custody, then record each gate here. The
  current roadmap carries this ledger; historical exit reports retain their scope.
- **M1 / Checkpoint A:** land the canonical naming and installed migration
  slice as a connected batch. Validate shipped absence, disposable recovery,
  the exact initial draft-PR event, and projected coverage impacts before
  public qualification. Use the qualified candidate for the later authorized
  live switch.
- **M2:** accept W2–W6 under their actual installed interfaces and prospective
  tests. Preserve adverse or incomplete evidence. Scientific decisions retain
  their own protocol and authorized scope.
- **M3 / Checkpoint B:** accept W7 and integrated W2–W7 results with relevant
  W8 prerequisites. Keep the proposed candidate stable while CI runs.
- **M4 / Checkpoint C:** freeze the final source, 0.1.0 identifiers, package
  artifacts, platform support, deployment proof and consumer evidence.
  Combine B/C only when all final tracked inputs and deliverables were
  already frozen for B. Apply documented correspondence to retained native
  and scientific authority. Requalify changed behavior or changed measured
  treatments under the applicable contract.

A promotion rehearsal projected the same tree and public website across a
squash, an exact-tree merge and a fast-forward. The Rust binding refused
the squash after it lost the source checkpoint. It accepted the
ancestry-preserving projections.
[ADR 0231](../adr/2026/11/0231-v010-exact-qualified-release-ancestry.md),
accepted on 2026-12-19, defines the v0.1.0 exception. Recheck the exact
candidate, base and tested merge after final qualification.

The exact retained 0.1.0 rehearsal wheel also passed the installed
Server workflow on native Linux arm64 against the pinned PostgreSQL
16.15 Trixie image with dynamic libpq 17.11. Two publications, their
interleaved reads, three lexical modes, two resource reports and
revocation passed. Managed format-2 backup and restore preserved the
canonical rows and invalidated the derived state and public ACL.
This proof covers the disposable pinned runtime and leaves the final
release artifacts and native amd64 support for qualification.

Read-only public verification matched the CI174 merge object, its two
parents and its tested tree to the retained Checkpoint A receipt.
Public v0.0.5 remained the published prerelease, with no uploaded assets.
There was no v0.1.0 tag. CI174 covers the older canonical cutover. The
later 0.1.0 candidate needs its own exact hosted evidence.

A local distribution rehearsal verified a retained sdist, its rebuilt
wheel and a deterministic checksum file through a transfer round trip.
It rejected a same-name replacement wheel, a missing source archive,
an extra file and altered checksums. The final receipt must bind the
selected artifacts and tested tree before any authorized upload.
The public PyPI lookups returned 404. Registry selection and publisher
authority remain open.

The combined local 0.1.0 projection included the later roadmap, guides
and website changes and diverged from the qualified public staging
history. Its forward projection on CI174 preserved every public
retention attestation and appended nine provisional records in order.
The staged tree passed all six Python retention checks across 4,089
files, with no cohort regressions. Package inputs, lockfile and website
matched the combined local projection.

The staging-derived Rust closure differs in the two system grant
owners. A scratch digest update validated the projected source
members. The later rehearsal below was not adopted; the CI175
binding refreshes those digests in place. The rehearsal created no
public commit or CI run.

Focused tests on the staging-derived tree found two assertions that
still pinned Dockerfile recipes with the prior home option. The
unresolved, frozen and older-header renders changed only
`--repo-map-home` to `--cloe-home`. The corrected tree changes three
expected hashes in one test file. All 194 scoped unit tests and five
containerized integration tests passed. The latter checked hosted
admission refusals, import isolation and the offline package-index
workflow. Its test-built wheel used the same package input census,
with an archive digest distinct from the retained wheel. The runner
accounted for one test-runtime cache image and zero application image
builds. Terminal cleanup reported zero run-owned residue.

The corrected candidate's live D12 context differs in the Dockerfile,
recipe and source digests. The existing CI174 grant refused the
candidate as expected. Final staging needs a new exact grant and a
Rust manifest bound to its actual source closure.

A disposable forward-only projection recorded a new Rust source
checkpoint on the CI174 staging ancestry before introducing its
successor manifest. The production binding guard accepted the
checkpoint and refused the private-lineage checkpoint, a stale
candidate and a checkpoint that already contained the manifest.
The retained package census still matches all 868 inputs. The
exact candidate passed 58 Rust unit cases, four scoped Rust
integration cases, six Python static profiles and the local export
policy check.

The maintained W7 recipes passed on that same committed tree in the
containerized runner. All 13 Local, 15 Server and eight mixed
observations reconciled, including expected refusals and terminal
cleanup. This covers the fixture on the provisional source. The
owned deployment and final supported release artifacts retain their
separate acceptance gates.

Independent review accepted the provisional source with advisory
findings. Its worktree-only access left Git-object proof to the parent
checks. Checkpoint `0e76f957`, candidate `1e1a5d46` and the
successor manifest `rust_pilot_qualification_manifest_cloe_v010_v1.json`
came from a disposable rehearsal that was not adopted. The CI175
binding instead refreshes the grant owner and history closure digests
in place in `rust_pilot_qualification_manifest_cloe_namespace_v1.json`;
its source checkpoint stays `5b1f935e`.

The earlier 194 unit and five integration cases ran on tree
`da50e5a7`. The rehearsal candidate at tree `41656a72` differs
only in the roadmap ledger and successor manifest from that earlier
tree. The 58 Rust unit and four Rust integration cases, current
Python retention report and W7 recipe evidence bind to this latter
tree; that evidence does not bind the CI175 tree. The review's
test-scope advisory preceded receipt verification for the
exact-commit Rust integration. The CI175 binding binds the resulting
tree before the authorized hosted execution.

CI175 (run `48911759356`, attempt 1, head `6d964b5e`) failed. The
main-system gate passed and consumed one application start. The W6
hosted artifact admission refused after a metadata fetch, so native D12
sealing failed before any SDK build. Rust then refused at its D12
prerequisite after writing its entry intent, with no downloads and no
component runtime. The ledger therefore stands at 79/48/53/98, and CI176
reserves 80/49/54/100. The CI176 binding moves the grant to ordinal 176
with before `6d964b5e` and maximums 80/80. The D12 context stays the
one recomputed for this tree, and the namespace_v1 closure digests are
refreshed in place. The W6 package payload and server kit bind the
candidate commit and tree, so they must be rebound before CI176.

CI176 (run `49030480795`, attempt 1, head `4b752d84`, merge candidate
`eb8f0633`) succeeded with 15 of 15 jobs. It consumed one application
start, one component runtime execution, one Rust qualifier entry and two
wheel transfers, so the ledger stands at 80/49/54/100 and CI177 reserves
81/50/55/102. The CI177 binding moves the grant to ordinal 177 with
before `4b752d84` and maximums 81/81. The recomputed D12 context is
unchanged, and the namespace_v1 closure digests are refreshed in place.
The W6 package payload and server kit bind the candidate commit and
tree, so they must be rebound before CI177.

The first CI177 binding (`e4c656e5`, source checkpoint `3cd5f1d9`,
nonce `8b67cb25faf942caa8eae72757a30c5c`) was never launched. The source
change in `f140be54` invalidated it, so it is recorded as superseded and
both grant validators refuse its nonce and reservation. The current
CI177 binding binds source checkpoint `f140be54` with nonce
`12952a2d1c0e848c68964b03c64c4e08`. Ordinal 177, before `4b752d84`,
maximums 81/81, ledger_before and the D12 context are unchanged, because
CI177 never ran.

CI177 (run `50547422967`, attempt 1, head `95f715e9`, merge candidate
`d30ac076`) failed. Twelve jobs succeeded and three failed.
`d12-native-amd64` refused at `native_image_grant_event`, because the
operator grant variables still carried the CI176 values. This was an
operator sequencing error, not a product defect. `unit-tests` failed two
W5 custody tests, and `pre-review-static` failed
`python-retention-inventory`; `d085b2a7` fixes both. The main-system
gate consumed one application start. Rust refused at its D12
prerequisite after writing its entry intent, with no downloads and no
component runtime. The ledger therefore stands at 81/49/55/100, and
CI178 reserves 82/50/56/102. The CI178 binding binds source checkpoint
`d085b2a7` with nonce `5db8a9f372ed33a6709341e6877e3b1b`, ordinal 178,
before `95f715e9` and maximums 82/82, and both grant validators refuse
CI177's nonce and reservation. The recomputed D12 context is unchanged,
and the namespace_v1 closure digests are refreshed in place. The W6
package payload and server kit bind the candidate commit and tree, so
they must be rebound before CI178. All three operator grant variables
must be replaced before CI178 starts.

CI178 (run `50862749184`, attempt 1, head `9ec87fbb`, merge candidate
`cac606e2`) was cancelled. Fourteen jobs succeeded, including
`d12-native-amd64` and `w8-native-amd64`. `unit-tests` was cancelled at
its 60-minute job timeout with the suite at 99% and no failures or
errors, before coverage started. `79205a94` raises that timeout to 120
minutes. CI178 consumed one application start, one component runtime
execution, one Rust qualifier entry and two wheel transfers. The ledger
therefore stands at 82/50/56/102, and CI179 reserves 83/51/57/104. The
CI179 binding binds source checkpoint `79205a94` with nonce
`9b892ba373bf39c5a64287bf653f7aa7`, ordinal 179, before `9ec87fbb` and
maximums 83/83, and both grant validators refuse CI178's nonce and
reservation. The recomputed D12 context is unchanged, and the
namespace_v1 closure digests are refreshed in place. The W6 package
payload and server kit bind the candidate commit and tree, so they must
be rebound before CI179. All three operator grant variables must be
replaced before CI179 starts.

CI179 (run `51205612500`, attempt 1, head `fba4f734`, merge candidate
`d0674cad`) failed. Fourteen of fifteen jobs succeeded, including
`unit-tests`, `d12-native-amd64` and `w8-native-amd64`.
`pre-review-static` failed only because `python-retention-inventory` hit
the shared 300-second per-check limit (300.12 s); the other 19 checks
passed. `2e1efd67` gives that check its own 900-second limit. CI179
consumed one application start, one component runtime execution, one
Rust qualifier entry and two wheel transfers. The ledger therefore
stands at 83/51/57/104, and CI180 reserves 84/52/58/106. The CI180
binding binds source checkpoint `2e1efd67` with nonce
`94b9172d9ed418ffac3aca42fafc5e77`, ordinal 180, before `fba4f734` and
maximums 84/84, and both grant validators refuse CI179's nonce and
reservation. The recomputed D12 context is unchanged, and the
namespace_v1 closure digests are refreshed in place. The W6 package
payload and server kit bind the candidate commit and tree, so they must
be rebound before CI180. All three operator grant variables must be
replaced before CI180 starts.

The deliverable is a source- and artifact-bound release decision packet.
Release promotion, tag, GitHub release and registry publication require a
separate final instruction. No release-ready claim follows from this ledger
until every required row has an accepted terminal outcome.

<!-- PENDING:PROMOTION -->
Pending: the promotion decision, tag, GitHub release and exact released
commit and tree will be recorded here. v0.1.0 is distributed as a GitHub
release only. Registry publication is therefore not part of this release's
final instruction; package-manager publication is handed to RS9 onboarding
after the GitHub release.
