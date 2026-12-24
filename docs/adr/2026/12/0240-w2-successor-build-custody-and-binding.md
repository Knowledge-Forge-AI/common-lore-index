# ADR 0240 W2 successor build custody and binding

## Status

Accepted by the CLOE v0.1.0 prompter on 2026-12-13 under the maintainer's
delegated authority, after the design dispatch's plan and final reviews.
Implements the binding requirement of
[ADR 0238](0238-w2-scoped-successor-overlap-review.md) decision 5 and the
exposure record of [ADR 0239](0239-w2-council-overlap-review.md). The quality
gate, criteria, allocation, schedule and scorecard rules of
[ADR 0237](0237-w2-matched-successor-study-binding.md) are unchanged, as are
the eligibility rules of ADRs 0238 and 0239. The build is specified in
[the W2 successor build spec](../../../specs/cloe-w2-successor-build-v1.md).
Decision 4 is amended by the
[2026-12-13 amendment on generated source records](#amendment-2026-12-13-generated-source-records).
Amended by [ADR 0241](0241-w2-rerun-cell-feasibility-and-reachability.md)
(step 4b cell feasibility, binding v3, custody record v2 and attempt 2).
Decision 3's approver is amended for attempt 3 by
[ADR 0242](0242-w2-supplement-authoring-and-attempt-3.md).

## Context

The maintainer chose on 2026-12-13 to build the W2 matched successor study for
v0.1.0, so that W2 can rank and grade once on the same frozen candidate as W4
and W5. The council disposition accepted under ADR 0239 has schema
`cloe-w2-council-overlap-disposition-v1` and digest `sha256:5c29069f…`. It
binds the pending ledger `sha256:dcf19d0e…` and covers 1,140 pairs: 864
historical and 276 internal. Its other counts are:

- 1,096 pairs settled in round 1 and 44 in round 2 with the prompter's review;
- two historical pairs judged overlapping, both on one candidate, and no
  internal overlaps;
- 23 of 24 candidates eligible.

Each disposition row carries `pair_id`, `kind`, two opaque case labels, a
single `final` verdict and its `basis`.

The in-tree source can authenticate only a generated successor. Read-only
inspection of `0b500b00` found these gaps:

1. **Nothing connects the disposition to selection.** The drafted chain
   expects per-pair worksheet files with separate paraphrase and
   equivalent-gold judgments, plus a pair-level exact and near-source
   attestation that was never produced. The council instead gave one
   contamination verdict per pair. The body screen measured 825 pairs. It
   left 315 unmeasured: 45 internal pairs whose sides both lack eligible body
   sets, and 270 historical pairs. No in-tree record gives those 315 pairs a
   status.
2. **No real-document producers.** Only the generated test fixture produces
   the catalog, freeze, freshness, exposure and binding documents. The setup
   cost and stale-control receipts that
   `tools/retrieval_evaluation_matched_acceptance.py` consumes have no
   producer at all.
3. **No in-tree held-out entry point.**
   - `tools/retrieval_evaluation.py` refuses held-out declarations.
   - Setup, rank, teardown, grade release and scoring exist only as
     out-of-tree drafts. The drafts load reviewed code by digest and `exec`.
   - The release draft emits the legacy mixed release schema, not
     `cloe-w2-matched-grade-release-v1`.
   - The view-witness draft validates a generated control schema. It is not
     a live witness and does not emit `cloe-w2-matched-exposure-v1`.
4. **The binding is closed.** `cloe-w2-matched-study-binding-v1` pins exactly
   seven documents, and the freshness record is closed. Neither can carry the
   screen parameters, the council journal or the exposure record. ADR 0238's
   own "would be wrong if" anticipated this.
5. **The closure does not cover what W2 runs.** `candidate_source_files`
   globs `tools/retrieval_evaluation*.py` plus a fixed list. The existing
   matched modules statically reach two other tools modules
   (`portable_handoff.py` and `source_navigation_consumer.py`) and several
   hundred `src/main/python` modules outside that set. The function also
   lives in `tools/retrieval_evaluation_admission.py`, which imports test
   support at module level.
6. **Exposure is broader than ADR 0239 records.** ADR 0239 names the three
   council providers and the prompter. Agent dispatches authored the 24
   candidates, and their work reviews checked the inventory, so those
   parties saw case material too. The earlier single-contributor custody
   decision said that no case material goes to a provider. ADR 0239
   superseded that for the council but not for authoring.
7. **The selector does not apply ADR 0239 rule 6.** It compares internal pairs
   only among candidates that are already eligible. An internal overlap then
   skips only the later candidate, whereas rule 6 makes both ineligible.
   There are no internal overlaps now, so the outcome is unaffected.

## Decision

1. **Binding v2 carries a custody record.**
   - **Documents.** `cloe-w2-matched-study-binding-v2` pins eight documents:
     the existing seven plus `custody`, a `cloe-w2-matched-custody-record-v1`.
     The record holds commitments only: digests, counts, model identifiers,
     thresholds and fixed enumerations. It holds no case text, labels, paths
     or pairs.
   - **Sections.** `construction`, `screen`, `council`, `case_exposure` and
     `cohort`, as the spec defines them.
   - **Distinct digest names.** The council's case-file digest is
     `council_cases_sha256`. The freeze's ordered `(task_id, generation)`
     digest remains `cases_sha256`.
   - **Authentication.** `authenticate_matched_study` checks the census
     arithmetic and the `cohort` cross-binds to the catalog, freeze and
     freshness documents. The scorecard reprints `custody_sha256` and
     `case_exposure`.
   - **Unchanged.** Freshness v1 is unchanged. Binding v1 is refused, because
     it never bound a real cohort.
2. **All W2 held-out tools are in-tree.**
   - **Names.** Selection, sealing, setup, witness, stale controls, rank,
     release, grade and scoring move into `tools/` as
     `retrieval_evaluation_w2_*` modules. Static imports replace the drafts'
     digest-and-`exec` loading.
   - **Closure.** The W2 matched candidate closure is the union of
     `candidate_source_files` and every repository module statically
     reachable from the W2 held-out entry points. The existing
     `w5_static_import_closure.static_closure` walker computes that set. The
     freeze pins the union's per-file digests, and every W2 role recomputes
     it from its checkout.
   - **Test support.** The closure functions move to a tools module that
     imports no test support. `tools/retrieval_evaluation_admission.py`
     re-exports them unchanged for existing callers, and no W2 held-out
     module imports `common_lore_index_test_support`.
   - **Held-out entry.** `tools/retrieval_evaluation.py` keeps its held-out
     refusal.
3. **The prompter holds custody of case bytes.**
   - **Where.** The prompter is the custodian and is already exposed. The
     prompter runs only in-tree tools from a clean checkout of the frozen
     candidate, against private mode-0700 roots outside the repository.
   - **Output.** Tools print commitments, counts and bounded refusal codes,
     never paths or content.
   - **Implementation and review.** Dispatches use generated fixtures only.
     They never receive custody paths, labels or case text.
   - **Approvals.** The maintainer approves each custody step by digest.
   - **New exposure.** A party that sees case text before sealing must be
     added to `case_exposure`. Any exposure after sealing stops W2 for a new
     decision.
4. **Every pair gets an explicit source status.**
   - **Attestation.** `cloe-w2-source-overlap-attestation-v2` gives each of
     the 1,140 pairs `exact` and `near_source` statuses, each one of
     `distinct`, `overlap` or `unresolved`.
   - **Basis.** Each pair records one basis:
     - `body_screen`: exactly the 825 measured pairs, recomputed in-tree;
     - `identity_screen`: the identity checks below, for a pair whose sides
       both have eligible body sets but which the body screen did not
       measure;
     - `no_source_records`: one side has an empty eligible body set.
   - **Identity checks.** They compare all source records of both cases
     across all four bindings:
     - exact and normalized content digests;
     - `(binding, path)` identity;
     - gold-locator identity;
     - trigram similarity, at the existing threshold, over every available
       body.
   - **When a pair is `distinct`.** It needs no match on any check that
     applies to its basis. For `no_source_records`, trigram similarity has no
     body to compare, so the applicable checks are the content-digest,
     `(binding, path)` and gold-locator checks over every source record either
     side has. Such a pair is `distinct` only when none of them matches.
   - **Uncomputable checks.** A pair is `unresolved` when any check that
     applies to its basis cannot be computed, for example because a source
     record is unreadable or a gold locator is missing. A pair with any match
     is `overlap` or `unresolved`, never `distinct`.
   - **Effect.** An `unresolved` or `overlap` status makes the candidate
     ineligible, and fewer than 12 eligible candidates stops W2 (ADR 0238
     rule 4).
   - **Approval.** Accepting this ADR approves the rule.
5. **Council intake recomputes the pair identities.**
   - **Pair ID.** Each `pair_id` is the lowercase hex SHA-256 of the canonical
     bytes of `{"ledger": <pending ledger digest>, "pair": [kind, left,
     right]}`, with candidate and historical descriptor commitments in ledger
     order.
   - **Label map.** The custodian supplies a label map that binds each council
     label to exactly one commitment. It is digest-checked against
     `council_cases_sha256`.
   - **Checks.** The intake recomputes every row's `pair_id` from the mapped
     commitments. The disposition's ID set must equal the ledger's exactly,
     so labels are never trusted on their own.
   - **Semantic flag.** The council's single verdict becomes the pair
     ledger's `semantic` flag. It is not split into separate paraphrase and
     equivalent-gold judgments that the council never made.
   - **Freshness counts.** Freshness v1 keeps its four counts. Over the pairs
     that involve a selected candidate, `exact_matches` counts `exact` that
     is not `distinct`, and `near_duplicate_sources` counts `near_source`
     that is not `distinct`. `paraphrased_intents` and
     `equivalent_gold_targets` both count `semantic` that is not `distinct`.
     Selection makes all four zero. The two semantic field names do not mean
     that two separate judgments were made.
6. **The in-tree selector applies ADR 0239 rule 6.** It evaluates internal
   pairs over all candidates. An internal `overlap` or `unresolved` status
   makes both candidates ineligible before any slot is filled. Slot order,
   descriptor ordering and the unfilled-slot hold stay as in the frozen
   protocol.
7. **Receipts follow the digests they bind.**
   - **Setup.** It records measurements and role epochs when it builds the
     destinations. It emits `cloe-w2-matched-setup-cost-v1` only after the
     admission is projected from the sealed binding, because that receipt
     carries `binding_sha256`, `admission_sha256` and the ordered
     `destinations_sha256`.
   - **Stale controls.** They run after the admission is projected and
     before the rank grant is used, while the destinations are live.
8. **A feasibility gate precedes the later phases.** The first phase that
   delivers intake and attestation must run once on the real inputs. This is
   a custody step: the maintainer approves it, and the prompter runs it as
   custodian. Only aggregate counts and the tools' source digests are
   reported. It exposes no new party. If fewer than 12 candidates remain
   eligible, W2 stops before any later phase is built.

## Consequences

- **Re-pins.** Every W2-BUILD commit changes the W4 context closure, which
  covers all of `tools/*.py` and test support, so W4 must be re-pinned at the
  frozen candidate. W2-BUILD must not touch `src/main`, `pyproject.toml` or
  any file pinned by `tools/w5_native_qualification_host_closure.json` or
  `tools/w5_role_sources/source-map-v1.json`. The W5 census, source map and
  CI176 prior inputs then stay valid, but the frozen candidate's W5 review
  pins must still be re-rendered.
- **W5 coupling.** `tools/w5_static_import_closure.py` imports
  `tools/retrieval_w5_matched_inputs.py`, which the W5 host closure pins. Once
  the W2 closure uses that walker, W5-owned modules are inside the W2 closure,
  and any W5 change to them changes the W2 freeze. Before the freeze, both
  are re-pinned at the frozen candidate. After it, neither can change. If W2
  needs a different walk, W2-BUILD adds its own module instead of editing the
  W5 walker.
- **Freeze.** After sealing, no tool or document may change. The frozen
  closure includes every W2 tool, so a change after sealing is refused.
- **One use.** Rank and grade each run once. A spent attempt needs a new
  identifier and a new maintainer decision.
- **Audit.** The council's judgments can be audited through digests without
  anyone re-reading the case text.
- **Workload.** The build has 12 bounded implementation phases and a custody
  run order in which the maintainer approves each step.

## Rejected alternatives

- **A custody record outside the binding, referenced by digest.** Rank
  admission, grade and the scorecard each authenticate one binding digest. A
  record outside that digest would be unauthenticated, and ADR 0238 requires
  the record to be inside the binding.
- **Extending freshness v1.** It is a closed, zero-count attestation that the
  authenticator already checks. Adding council and exposure fields would mix
  two kinds of record without adding authority.
- **Pinned out-of-tree drafts.** The frozen closure would not cover them, and
  digest-and-`exec` loading is what W5 retired when it moved its host
  in-tree.
- **A committed W2 closure census like W5's.** The matched freeze already pins
  per-file digests of the same set. A committed census would be a second pin
  with no added authority, and it would churn with every `src/main` change.

## This decision would be wrong if

- recomputing pair identities from the pinned ledger and the label map does
  not reproduce the disposition's 1,140 IDs;
- a party not recorded in `case_exposure` saw case text before sealing;
- the identity screen marks `distinct` a pair that shares source content, a
  path within the same binding, or a gold locator;
- a W2 held-out entry point loads a module outside the frozen closure;
- a W2-BUILD phase must change `src/main`, `pyproject.toml` or a W5-pinned
  file;
- binding v2 cannot be consumed without changing the rank admission's
  `SOURCE_MEMBER` semantics;
- the no-source rule turns most pairs `unresolved`, which leaves fewer than 12
  eligible candidates. The feasibility gate must find that before later
  phases are built.

## Amendment 2026-12-13: generated source records

Made on 2026-12-13 by the CLOE v0.1.0 prompter under the maintainer's
delegated authority (phase W2-BUILD-2B). It amends decision 4 only.

**Context.** While preparing the real step F inputs as custodian, the
prompter found three historical gold files under a path component named
exactly `generated`. They are build outputs that are not in the pinned
fixture tree, and the earlier v3 body screen skipped them. Under decision 4
as written, these records cannot be read, so 50 pairs were `unresolved` and
no candidate was eligible.

**Ruling.**

- **What counts as generated.** A source record is generated when its
  canonical relative path has a `/`-separated component exactly equal to
  `generated`. Case matters, and a component that only contains the word
  (`generatedx`, `generated.txt`) does not count.
- **Declaration.** A generated record must be declared `eligible: false`
  with `body: null`. Any other declaration is refused
  (`w2_attestation:generated_record`).
- **Excluded.** A generated record is excluded from the readability
  requirement, from body screening, and from content comparison (exact,
  normalized and trigram).
- **Kept.** It still takes part in the `(binding, path)` identity check, and
  its gold locators still count.
- **Unchanged.** Every other record keeps the decision 4 rules. The 825
  body-screen census rule is unchanged. The attestation records the rule as
  the screen parameter `generated_component`.

**Consequences.**

- **Basis can move.** A generated record is never eligible. A case whose
  only eligible records were generated therefore has no eligible record, and
  its pairs move from `identity_screen` to `no_source_records`. The 825
  census cannot change, because a generated record never had a screenable
  body, but the 88/227 split of the other 315 pairs can.
- **Candidates fail closed.** If a candidate's inventory lists a generated
  record as an eligible `core` or `companion` body with screenable content,
  that body's digest is part of the candidate's expected screened bodies. The
  custodian must declare the generated record with `body: null`, so the
  attestation refuses with `w2_attestation:candidate_bodies` before this
  ruling can apply.
- **Body-screen pairs.** Decision 4 does not check `(binding, path)`
  identity on `body_screen` pairs. A generated record shared by two
  body-screened cases therefore does not make their pair `overlap`.

**This amendment would be wrong if:**

- a candidate's source is a non-generated copy of the same generated
  content, which path identity would not catch;
- a generated file is the only source of an answer region that a candidate
  also targets by a different path;
- a hand-authored source sits under a `generated` directory, so its content
  is wrongly left out of comparison;
- a generated record is shared on a `body_screen` pair, where path identity
  is not checked;
- the real inputs hold generated records other than the three historical
  gold files, or any on a candidate.
