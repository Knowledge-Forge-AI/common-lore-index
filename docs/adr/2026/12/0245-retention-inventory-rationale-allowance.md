# ADR 0245: Recorded retention-inventory allowances for 22e85fae and one sealed W2 module

## Status

Accepted on 2026-12-15 by the CLOE v0.1.0 prompter, under the maintainer's
delegated authority over the v0.1.0 CI campaigns and release, as the decision
of approved phase CLOE-RC010-W5REC-INV2. It is subject to that phase's final
review.

Amended on 2026-12-15 by approved phase CLOE-RC010-W5REC-INV3, on the same
authority, to add decisions 7 (the member moves in `22e85fae`) and 8 (a pinned
ratchet allowance for one sealed W2 module), and to narrow decision 6.

Amended on 2026-12-15 by approved phase CLOE-RC010-W5REC-INV4, on the same
authority, to record how the open residual of INV3 was cleared. This is a
documentation-only amendment; no decision above changes.

Amended on 2026-12-21 by approved phase CLOE-RC010-CI178-FIXES1, on the same
authority, to record that the lineage walk now checks real ancestry edges
instead of neighbours in `git log`'s date order (Context item 1). Hosted CI177
showed the old walk refusing a pull-request merge with a disappearance that
happened on no real edge. This is a documentation-only amendment; no decision
above changes, and no transition rule is weaker.

## Context

The retained-Python inventory check
(`tools/ci/python_retention_inventory.py --check`) treats each cohort's
`rationale` as immutable. `validate_cohort_transition` in
`tools/ci/python_retention_cohorts.py` refuses any change with
`cohort rationale cannot change: <id>`. `validate_path_history` in
`tools/ci/python_retention_history.py` applies that rule in two places:

1. **Lineage walk.** It checks every real ancestry edge of each audited
   lineage. The lineages are first-parent locally and on push,
   ancestry-path from the merge base in the target-merge-base context, and
   one per merge parent in the pull-request-merge context. Each audited
   inventory-changing commit is checked against the inventory at each of its
   Git parents that is the lineage base or lies on the ancestry path. A
   parent that did not change the inventory carries the inventory of its
   nearest audited ancestor, and that commit is the older side of the edge;
   `ancestry_edges` in `tools/ci/python_retention_history_git_lineage.py`
   checks that the blobs are equal and fails closed otherwise. On a
   first-parent lineage the edges are the consecutive pairs, as before, and
   so are they on any linear history. Until CI178-FIXES1 the ancestry-path
   lineages paired consecutive entries of `git log --reverse` output, which
   is a date-ordered flattening of the graph; after a side branch was merged
   back, that compared commits that were not parent and child. The edges are
   recorded in the history basis as `comparison_basis.audited_edges`.
2. **Candidate comparison.** It checks every audited commit against the
   candidate inventory, which is the committed candidate or the dirty
   worktree.

Commit `22e85faeecb9bb279f203620f0dcaf91951e5bc8`
("Integrate W2-SUPP-2/2B onto W2-SUPP-1; apply F3, D1/Q11, findings 3-5")
has exactly one parent, `231e7fa3fcc723998a881f9491c2061bbb3024d4`. It
changed the rationale of exactly three admitted cohorts and of no others:

- `zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners`
- `zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_support`
- `zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools`

All three carried the same text before and the same text after. The edit
replaced "consuming the probe receipts and" with "consuming the probe receipts
through the W2-SUPP-2B receipt module and", and removed the clause "the
probe-receipt reader and probe tool digest;". The same commit also added four
new `w2_supp2` and `w2_supp2b` cohorts, but those were additions, not
rationale changes. All three ids were introduced together in `231e7fa3`, and
no other commit has changed their rationale. HEAD still carries the
`22e85fae` text.

The same commit also moved two admitted members to cohorts it added. No
other member of any cohort changed cohort in that commit:

- `tools/retrieval_evaluation_w2_replacement_receipt.py` moved from
  `zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools` to
  `zzzzzzzzzzzz.cloe_rc010_w2_supp2b.tools`.
- `src/test/unit/python/tools/retrieval_evaluation_w2_replacement_receipt.unit.test.py`
  moved from `zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners` to
  `zzzzzzzzzzzz.cloe_rc010_w2_supp2b.test_owners`.

`validate_cohort_transition` refuses such a move twice: the removed-member walk
raises `admitted successor must remain in original cohort`, and the
reassignment check raises `cohort member cannot be reassigned`. The rationale
edit above only describes this move. INV2 left the move open; the prompter
then decided to allow it (decision 7).

Once the history rules pass, the check reaches its ratchet. A
`ratchet-regression` is the list of admitted cohorts that fail
`evaluate_cohorts` (`tools/ci/python_retention_cohort_evidence.py`). That
evaluation compares nothing against a base commit: it checks the candidate
tree on its own terms, in every context, including the pull request to
`main`. An admitted cohort fails if a member has a ruff, mypy or file-length
finding, is over 400 physical lines, has an uncertain dynamic or unresolved
import, or depends on a cohort that does not pass. The history context only
changes the history rules.

On the CI toolchain the ratchet findings were all in W2 study files: eight W2
unit tests over 400 lines, six unused imports in one of them, and two unused
imports (`F401`) in `tools/retrieval_evaluation_w2_cohort.py`. Each file was
checked against every sealed-study closure:

| File | Closures | Action |
|---|---|---|
| `tools/retrieval_evaluation_w2_cohort.py` | W2 `matched_closure`; W4 fixed-entry static closure; W4 candidate closure | not edited; decision 8 |
| the eight W2 unit tests | none | split, unused imports removed |

The W2 test files are in no closure: `src/test/unit` is no static-closure
root, W4's candidate closure takes only `retrieval_evaluation_context*` and
`context_evaluation*` test files, and the W5 role-source map names no W2 test
file. The W5 treatment closure and the W5 `roles.rank` and `roles.grade`
sources contain none of these files.

Because the lineage walk checks every step, the `22e85fae` step fails in
every context whose lineage contains it. Editing the current inventory cannot
repair this: restoring the old text only adds a second rationale change.

History cannot be rewritten. The sealed W2 and W4 results are bound to commit
`43d6659c`, which descends from `22e85fae`. Rewriting would orphan those
bindings. Public `main` does not contain `22e85fae`, because nothing on this
branch has been pushed to `main`. So the pull request to `main` will cross
this commit.

## Decision

1. **One allowance, held as committed data.** The allowance is a single
   record, `ALLOWANCES`, in
   `tools/ci/python_retention_rationale_allowance.py`. It names:

   | Field | Value |
   |---|---|
   | commit | `22e85faeecb9bb279f203620f0dcaf91951e5bc8` |
   | parent (record only) | `231e7fa3fcc723998a881f9491c2061bbb3024d4` |
   | `zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners` old → new | `97517185ca942010889bc00709e62f047629254bd920eade01eb69fffbff958d` → `eaf5d961a046e9255bb6df23b110236dba34f8f0401fec12772ea2a1b927b75f` |
   | `zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_support` old → new | `97517185ca942010889bc00709e62f047629254bd920eade01eb69fffbff958d` → `eaf5d961a046e9255bb6df23b110236dba34f8f0401fec12772ea2a1b927b75f` |
   | `zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools` old → new | `97517185ca942010889bc00709e62f047629254bd920eade01eb69fffbff958d` → `eaf5d961a046e9255bb6df23b110236dba34f8f0401fec12772ea2a1b927b75f` |

   Each digest is the sha256 of the UTF-8 rationale string. No environment
   variable, flag, or configuration file can widen, narrow, or disable the
   allowance.

2. **An exact match is required.** On any compared pair, the changed
   rationales are the ids present in both versions whose text differs. The
   allowance applies only if that set equals the three recorded ids exactly,
   with exactly the recorded old and new digests. Any other id, any other
   old or new text, a subset, or a superset is refused with the existing
   error. The reverse change and any later change to the same ids are
   refused too.

3. **Lineage walk.** A step is allowed only when its newer commit is exactly
   `22e85fae` and the digests match. The same change made in any other
   commit is refused.

4. **Candidate comparison.** A comparison is allowed only when the digests
   match and the comparison crosses `22e85fae`. Crossing means the candidate
   commit contains `22e85fae` and the audited commit does not. If the
   recorded commit is absent from the repository, the change is refused.
   Any other Git ancestry failure is a history error. For a dirty worktree,
   the candidate commit is HEAD. That is safe only because the digests are
   pinned: a worktree that changes these rationales again no longer matches
   the recorded new digests.

5. **Unchanged precedence.** The rationale refusal is still raised at its
   existing position, after the disappearance, `root`, and
   `governing_profile` checks. Its message is unchanged. The allowance is
   consulted only when a rationale actually differs.

6. **No precedent.** Any further allowance needs its own data entry and
   either its own ADR or an amendment of this one made on an explicit
   prompter decision. Neither this ADR nor its module may be generalized into
   a cut-off date, a wildcard or a switch.

7. **The member moves in `22e85fae`.** `MOVE_ALLOWANCES`, in the same module,
   holds one record with the commit and parent of decision 1 and exactly
   these moves:

   | Path | Old cohort | New cohort |
   |---|---|---|
   | `tools/retrieval_evaluation_w2_replacement_receipt.py` | `zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools` | `zzzzzzzzzzzz.cloe_rc010_w2_supp2b.tools` |
   | `src/test/unit/python/tools/retrieval_evaluation_w2_replacement_receipt.unit.test.py` | `zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners` | `zzzzzzzzzzzz.cloe_rc010_w2_supp2b.test_owners` |

   - **Exact match.** On a compared pair, the moves are the members of any
     older cohort that a different cohort lists in the newer version, each as
     path, old id and new id. The allowance applies only if that set equals
     the recorded set exactly. A subset, an extra move, a wrong old or new
     id, another path, the reverse move, and any later move of the same
     member are refused with the existing errors.
   - **Both places the rule runs.** In the lineage walk a step is allowed
     only when its newer commit is exactly `22e85fae`. In the candidate
     comparison it is allowed only when the comparison crosses `22e85fae`,
     with the same crossing rule, absent-commit refusal and dirty-worktree
     reasoning as decision 4.
   - **Admitted members only.** A permitted move skips only the removed-member
     walk of an admitted cohort and the reassignment error. Moves out of a
     pending cohort are not covered and still fail with
     `cohort member cannot silently change`.
   - **Unchanged precedence.** The disappearance, `root`,
     `governing_profile`, rationale and downgrade checks still run first, and
     the permit is consulted only when a moved member is about to be refused.

8. **A pinned ratchet allowance for one sealed W2 module.** The W2, W4 and W5
   results must carry forward byte-identically, so a file in any
   sealed-study closure is not edited. `RATCHET_ALLOWANCES`, in the same
   module, records:

   | Path | sha256 | Findings |
   |---|---|---|
   | `tools/retrieval_evaluation_w2_cohort.py` | `83a138d2ee0eb0f4c4bcce772a6879d3ff39beeef3c75ed7ae042e1fd01d8ff0` | ruff `F401` ×2 (`MAX_JOURNAL_BYTES`, `read_custody_file`) |

   - **Where it applies.** `check_inventory` passes each non-product root's
     profile result through `excuse_pinned_findings`. The allowance therefore
     changes the root check, not only the cohort view: the root status, the
     cohort direct findings, the reporting closure and the CI evidence
     projection (`compact_retention_evidence`, which requires a passed root
     check for a passed source) all see the same result.
   - **All or nothing per file.** A file's findings are excused only when it
     is analyzed by that root, its sha256 equals the pin, and its observed
     (check, code) multiset across ruff, mypy and file length equals the pin.
     Otherwise nothing of that file is excused. One changed byte, an extra,
     missing or different code, or a finding in another check excuses
     nothing. Findings in every other file are untouched.
   - **Recorded, not hidden.** Excused findings move to the check's
     `excused_findings`; each check's `count` and `status` and the root
     `status` are recomputed from what remains. Tool failures and incomplete
     checks are returned unchanged. The record is in the full `--check` JSON
     only: the compact summary and CI's compact evidence projection do not
     report excused findings, so a passing compact artifact does not show
     that the excusal was applied.
   - **Toolchain residual.** The codes were recorded with ruff 0.16.2, the
     version `pre_review_python.lock` pins. If CI ever reports different
     codes for these bytes, nothing is excused and the check fails closed.

9. **Reading of "closure" for the CI tooling.** W4's candidate closure,
   read literally, contains every `tools/**/*.py`, including the
   `tools/ci` modules this ADR edits. This ADR follows the W5 recovery spec
   (section 8.1, item 4(b)) and ADR 0244, which compare that closure only
   outside `tools/**/*.py` and accept differences across `tools`. Decision 7
   could not be carried out under the literal reading, because the rule it
   amends lives in `tools/ci`.

10. **Post-H5 descent (amendment).** This paragraph was added on 2026-12-19
    by approved phase CLOE-RC010-RELEASE-HYGIENE1. It records a binding
    ruling of the CLOE v0.1.0 prompter, made under the maintainer's delegated
    authority. The Status section above is unchanged.

    The ruling: the carry-forward check (W5 recovery spec section 8.1; ADR
    0244) checks H5's own descent from the W2 and W4 bases. H5 is
    `8b780635827638420867537e8f654bf9ee0ec958` (W5REC-R13). The check keeps
    exactly its current semantics, and its production unit test runs it on
    H5 instead of HEAD.

    Commits after H5 are checked separately and mechanically by
    `post_h5_descent` in `tools/w5_recovery_carry_forward_paths.py`. The
    carry-forward checker never calls it. The check passes only when both
    hold:
    - H5 is an ancestor of the head.
    - Every path in `git diff --name-status --no-renames H5 head` passes
      `post_h5_allowed`.

    The allowed paths are:
    - `docs/**`, `CHANGELOG.md` and `README.md`;
    - `tools/ci/**` and `.github/workflows/**`;
    - test code under `src/test/**`;
    - the W5 tool files item 4(c) admits: `tools/w5_*.py` and
      `tools/run_w5_*.py`, minus `W5_TOOL_EXCEPTIONS` and the `43d6659c`
      publication program.

    Changes under `src/main/**`, to `pyproject.toml`, to the W2 and W4 study
    closures, or to anything else are refused. A refusal lists every refused
    path.

    The phase applied the ruling with these readings, each recorded for the
    prompter's confirmation:
    - a. **The host import census is admitted.** The census is
      `tools/w5_native_qualification_host_closure.json`. It pins the bytes of
      the W5 tool files it covers, and item 4(c) admits it. The ruling asks
      for both the retention `F401` fix in `tools/w5_rank_floor_journal.py`,
      which is a census member, and a passing check on this clone. Both are
      possible only if the census re-pin is admitted. The role-source map
      stays refused.
    - b. **Item 2's pathspec is refused in full, before any allowance.** This
      includes `src/test/support/**`, `src/test/fixtures/**`, the lock and
      requirements files, and `tools/ci/pre_review_python.{in,lock}`, even
      though the last two are inside the ruled `tools/ci/**`. Item 2 holds
      these paths unchanged at H5. W4's static closure roots also include
      `src/test/support/python`.
    - c. **"Test code only" means Python files.** It covers `.py` files under
      `src/test/` outside item 2's pathspec. Files whose names start with a
      `TEST_EXCLUDED_PREFIXES` entry are excluded, because those are the W4
      candidate test names.
    - d. **Files the other items freeze are refused.** These are the W5
      protocol `docs/specs/cloe-w5-matched-heldout-v1.md`, which is inside
      the ruled `docs/**`, and the item 6 `FROZEN_FILES`, three of which are
      `tools/w5_*.py`. Items 4(c) and 6 hold them byte-identical.
    - e. **Study closures are refused by the path rule.** The check computes
      no closure at run time. Instead,
      `w5_recovery_carry_forward_post_h5.unit.test.py` computes, on the
      working tree, the W2 `matched_closure`, the 4(a) closure, the
      restricted 4(b) set and item 5's T closure. It requires that
      `post_h5_allowed` admits no member of any of them.
    - f. **The function lives in an existing helper.** The ruling asks for a
      small function in the carry-forward tools. It is added to the existing
      helper `w5_recovery_carry_forward_paths.py`, so the key set of
      `HELPER_SHA256`, and therefore the checker report's format, is
      unchanged. That helper's pinned digest changes.

    Retirement (prompter ruling, recorded on 2026-12-19 by approved phase
    CLOE-RC010-HOSTED-C177-BIND2): the post-H5 descent rule covers the
    v0.1.0 release candidate only, and it retires at the v0.1.0 tag. The
    first post-release change that touches product code removes the HEAD
    descent test,
    `src/test/unit/python/tools/w5_recovery_carry_forward_post_h5.unit.test.py::test_this_clone_head_descends_from_h5_within_the_allow_list`,
    in the same commit. The Status section above is unchanged.

## Consequences

- The rationale rule still applies to every other change, in every context:
  local, push, target-merge-base, and the pull request to `main`.
- `src/test/unit/python/tools/ci/python_retention_rationale_allowance.unit.test.py`
  ties the production record to this ADR. It checks that every digest, the
  commit, and the parent appear here, and that the new digests equal the
  current inventory text. It also checks that the module reads no
  environment.
- The three cohort rationales are now frozen at their `22e85fae` text. The
  allowance does not permit another edit of them.
- The new module and its test file join the inventory as admitted `tools` and
  `test_owners` members. No existing rationale is touched.
- `src/test/unit/python/tools/ci/python_retention_move_allowance.unit.test.py`
  holds the move allowance in every context and checks the production record
  against this ADR, the current inventory, and the inventory at the recorded
  parent and commit.
- `src/test/unit/python/tools/ci/python_retention_ratchet_allowance.unit.test.py`
  holds the ratchet allowance's all-or-nothing matching and checks the pin
  against the file's current bytes and this ADR.
- The eight over-limit W2 unit tests keep their paths and cohort records.
  Cohesive groups of their tests moved unchanged into eleven sibling files,
  which form the new admitted cohort
  `zzzzzzzzzzzz.cloe_rc010_w5rec_inv3.test_owners`. Six unused imports were
  removed from `retrieval_evaluation_w2_replacement_probe_static.unit.test.py`.
  No test, assertion or helper was edited, and the collected test IDs are
  unchanged.
- **The INV3 residual, cleared in INV4.** With decisions 7 and 8 and the
  splits in place, the check on the CI toolchain (Linux, pre-review tool root)
  passed every history rule and every root check, but still reported
  `ratchet-regression` for three admitted cohorts:
  `zzzzzzzzzzzz.cloe_rc010_w2_rerun2.test_owners`,
  `zzzzzzzzzzzz.cloe_rc010_w2_rerun2a.test_owners` and
  `zzzzzzzzzzzz.cloe_rc010_w2_rerun6.test_owners`. Their only blocker was
  `dynamic import uncertainty`: `importlib.import_module` spies in
  `w2_reach_diagnosis.int.test.py`, `w2_reachability.int.test.py`,
  `retrieval_evaluation_w2_reachability.unit.test.py` and
  `retrieval_evaluation_w2_route_reach.unit.test.py`. The blocker predates
  INV3. The prompter decided to rewrite the spies, not to add
  `dynamic_boundaries` records, which Appendix D, B2 holds fixed. INV4
  therefore imports each spied module statically and keys each spy target by
  the module object, not by its name string. Spy names still come from the
  module's `__name__`, so every recorded name, every `PASS_THROUGH` key and
  every assertion is unchanged. No `dynamic_boundaries` record and no
  inventory entry was added. With INV4 in place, the check on the CI
  toolchain passes: classification `passed`, no cohort regressions, and all
  three cohorts above effectively enforced.
  INV4 checked its own four files against every sealed-study closure:

  | File | Closures |
  |---|---|
  | `src/test/unit/python/tools/retrieval_evaluation_w2_reachability.unit.test.py` | none |
  | `src/test/unit/python/tools/retrieval_evaluation_w2_route_reach.unit.test.py` | none |
  | `src/test/int/python/repomap_kg/retrieval/w2_reachability.int.test.py` | none |
  | `src/test/int/python/repomap_kg/retrieval/w2_reach_diagnosis.int.test.py` | none |

  No static-closure root is under `src/test`. W4's candidate closure walks
  `src/test/int/python/repomap_kg/retrieval` but takes only
  `retrieval_evaluation_context*` and `context_evaluation*` files. The W5
  treatment closure and role-source map name none of the four.
- The inventory changed only by appended `files` entries and cohort records
  in INV3. Each INV phase nonetheless changes paths that are not on the W5
  recovery spec's section 8.1, item 4(c) allow-list:
  - INV2 added `tools/ci/python_retention_rationale_allowance.py` as a new
    member of the existing `tools-ci.python_retention` cohort, which
    Appendix D, B2 forbids, and changed `tools/ci` modules.
  - INV3 changed `tools/ci` modules and split W2 test files.
  - INV4 changed two W2 unit tests and two W2 integration tests.

  While the INV commits are in the `43d6659c..H` range, R8's item 4(c)
  check fails until
  ADR 0244 and that spec are amended, or the INV commits are kept out of
  that range.
- **Decision 10.** `w5_recovery_carry_forward_cli.unit.test.py` runs the
  production profile on H5, and the test fails rather than skips when H5,
  `43d6659c` or INV4 is missing. Hosted CI checks out with `fetch-depth: 0`.
  `w5_recovery_carry_forward_post_h5.unit.test.py` holds the post-H5 rule as
  a table, on generated repositories, against the study closures, and on this
  clone's HEAD.

  In the same phase, retention and scanner fixes changed five carry-forward
  helpers, the checker's own file and `HELPER_SHA256`. Their runtime
  behaviour is unchanged. The checker at HEAD therefore no longer equals
  H5's checker byte for byte, so a run of the HEAD checker on H5 can show
  that every item passes (exit 3) but can never be a custodian pass. A
  custodian pass (exit 0) still requires H5's own checker, run on a clean
  checkout of H5 with the W4 attestation, as before.

  In the pull-request context the hosted head is GitHub's merge commit. If
  `main` gains commits that are not on the branch, those paths enter
  `H5..head`, and the check names them.

## This decision would be wrong if

- `22e85fae` changed any cohort rationale beyond these three, or the three
  did not share the recorded old and new text.
- The allowance accepts some comparison that does not cross `22e85fae`, or
  some step whose newer commit is not `22e85fae`.
- A lineage context reaches `22e85fae` only through a step whose newer commit
  is not `22e85fae`. That could happen if a merge put a side-branch commit
  that still holds the old text after it in ancestry-path order. When this
  decision was accepted, HEAD's history had no merge commit after
  `739bbb64`, an ancestor of `231e7fa3`. Merges have since been added, from
  `fed83483` and the W5REC-INV2..INV4 merge `dce0577a` onwards, and the
  date-ordered walk could then pair commits from different branches, as
  hosted CI177 showed. Since CI178-FIXES1 the walk pairs real edges, so a
  step's newer commit is always a real child of its older side. The hazard
  remains for a
  merge with a parent that forked before `22e85fae`: that merge's edge from
  the parent shows the recorded changes with the merge as newer commit and
  is refused. On the CI177 candidate's audited path, both parents of every
  merge contain `22e85fae`.
- The sealed W2 and W4 bindings do not actually depend on `22e85fae`, in
  which case rewriting history would have been possible and preferable.
- A lineage context reaches a moved member through a step whose newer commit
  is not `22e85fae`, or the move set allowed in one comparison is not the
  one `22e85fae` made.
- A file named in decision 8 is in no sealed-study closure, so it could have
  been fixed instead of excused.
- CI's ruff or mypy reports different codes for the pinned bytes. The check
  then fails closed rather than passing.
- `excuse_pinned_findings` removes a finding from any file other than a
  pinned one, or from a pinned file whose bytes or findings differ from the
  pin.
- In INV4, a spied module's `__name__` under the test runner's import path
  differs from the name string it replaced, for example a `tools/` module
  imported under a package prefix. Spy names, the `PASS_THROUGH` keys and the
  `node_location_queries.node_locations` suffix filter would then stop
  matching without an import error.
- Under decision 10, any of the following holds:
  - A member of a W2 or W4 study closure, or a file the carry-forward items
    hold byte-identical, matches the post-H5 allow-list.
  - H5 is not the commit the carry-forward check passed on.
  - A post-H5 change to an admitted W5 tool file changes a W5 decision,
    measurement, refusal or record format. The path rule cannot see this;
    only review of each change can.
