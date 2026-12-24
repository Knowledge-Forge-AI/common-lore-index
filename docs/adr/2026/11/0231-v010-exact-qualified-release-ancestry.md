# ADR 0231. Preserve the qualified v0.1.0 source ancestry

## Status

Accepted on 2026-12-19, selected by the CLOE v0.1.0 release prompter
under the maintainer's delegated authority. The concrete promotion
object, either the tested merge object that the Decision prefers or an
eligible direct fast-forward to the qualified head, is verified against
the Decision's checks and recorded at promotion. Acceptance does not itself authorize promotion; see Scope.

Proposed on 2026-11-26.

## Context

The [changelog](../../../../CHANGELOG.md) defines a squash as the usual
release promotion. The Rust qualification manifest binds the exact
candidate tree and an ancestor source checkpoint. A release commit
with the same tree can lose the checkpoint when created by squash.

The local [release rehearsal](../../../specs/cloe-v010-release-readiness.md)
preserved the website tree and exercised the maintained Rust guard.
The guard accepted fast-forward and exact-tree merge objects and
refused the same-tree squash with `source_checkpoint_invalid`.

## Decision

For v0.1.0, retain the exact qualified source ancestry. Prefer the
actual tested merge object when its first parent is the current public
main, its second parent is the qualified staging head, and its tree
matches the recorded qualification. Advance main to that verified
object by fast-forward. A direct fast-forward to the staging head is
eligible when it descends from main and the release qualification
binds that exact head as the authorized candidate.

Before promotion, verify the two public refs, parent IDs, candidate
tree, website content, Rust source checkpoint, hosted event, and
retained artifact digests. A change to those inputs requires a new
qualified promotion decision. Tag the exact promoted commit after
the separately authorized advancement succeeds.

## Scope

This exception covers v0.1.0. Later releases follow the
changelog convention unless separately selected. Existing historical
release objects retain their topology. Publication to main, tag
creation, GitHub release creation and artifact uploads require the
final operator instruction.
