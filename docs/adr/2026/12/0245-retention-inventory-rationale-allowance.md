# ADR 0245: One recorded allowance for the cohort-rationale change in 22e85fae

## Status

Accepted on 2026-12-15 by the CLOE v0.1.0 prompter, under the maintainer's
delegated authority over the v0.1.0 CI campaigns and release, as the decision
of approved phase CLOE-RC010-W5REC-INV2. It is subject to that phase's final
review.

## Context

The retained-Python inventory check
(`tools/ci/python_retention_inventory.py --check`) treats each cohort's
`rationale` as immutable. `validate_cohort_transition` in
`tools/ci/python_retention_cohorts.py` refuses any change with
`cohort rationale cannot change: <id>`. `validate_path_history` in
`tools/ci/python_retention_history.py` applies that rule in two places:

1. **Lineage walk.** It checks every consecutive pair of inventory-changing
   commits in each audited lineage. The lineages are first-parent locally
   and on push, ancestry-path from the merge base in the target-merge-base
   context, and one per merge parent in the pull-request-merge context.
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

The same commit also moved two admitted members, and this ADR does **not**
cover that move. `tools/retrieval_evaluation_w2_replacement_receipt.py`
moved from `zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools` to
`zzzzzzzzzzzz.cloe_rc010_w2_supp2b.tools`.
`src/test/unit/python/tools/retrieval_evaluation_w2_replacement_receipt.unit.test.py`
moved from `zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners` to
`zzzzzzzzzzzz.cloe_rc010_w2_supp2b.test_owners`. The check still refuses
that step with `admitted successor must remain in original cohort` and
`cohort member cannot be reassigned`. The rationale edit only records this
move, but whether to allow the move is a separate decision, still open in
CLOE-RC010-W5REC-INV2.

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

6. **No precedent.** Any further allowance needs its own ADR and its own
   data entry. Neither this ADR nor its module may be generalized into a
   cut-off date or a wildcard.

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

## This decision would be wrong if

- `22e85fae` changed any cohort rationale beyond these three, or the three
  did not share the recorded old and new text.
- The allowance accepts some comparison that does not cross `22e85fae`, or
  some step whose newer commit is not `22e85fae`.
- A lineage context reaches `22e85fae` only through a step whose newer commit
  is not `22e85fae`. That could happen if a merge put a side-branch commit
  that still holds the old text after it in ancestry-path order. HEAD's
  history has no merge commit after `739bbb64`, which is an ancestor of
  `231e7fa3`, so this does not occur now. A future merge could make it
  occur.
- The sealed W2 and W4 bindings do not actually depend on `22e85fae`, in
  which case rewriting history would have been possible and preferable.
