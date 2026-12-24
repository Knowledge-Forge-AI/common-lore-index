# ADR 0237 W2 matched successor study binding

## Status

Accepted. Adopted locally in `c1e3908d` (`CLOE-RC010-W2MATCHED: Authenticate
the successor study and exact floor membership`). That commit's message
records that an independent corrective review passed. `7fb10f12` added the
acceptance scorecard section. Git history holds no separate maintainer
acceptance record.

Later decisions build on it:

- [ADR 0238](0238-w2-scoped-successor-overlap-review.md) amends its
  cohort-construction step.
- [ADR 0239](0239-w2-council-overlap-review.md) supersedes ADR 0238's judging
  procedure.
- [ADR 0240](0240-w2-successor-build-custody-and-binding.md), which is
  accepted, extends the binding with a custody record.
- [ADR 0243](0243-w2-allocation-v2-slot-1-4-family-swap.md) replaces the
  allocation with allocation v2 for attempt `rc010-w2-heldout-3`. In v2,
  slots 1 and 4 swap families, and the criteria, cells and floors are
  unchanged.

## Decision

Retain the comparative quality gate and the exact accepted calibration criteria.
A successor study uses a distinct sealed 12-case catalog and freeze, with the
same six-arm, three-repeat execution schedule. The original catalog and freeze
continue to authenticate the calibration criteria. A separate externally pinned
binding authenticates the new cohort, ordering, allocation, exposure witness,
schedule, policy and destinations. The binding leaves the legacy same-catalog
path available to read its original evidence.

Each prospective floor has an exact positive membership set. The custodian
binds the routes for all case-arm pairs, including those outside the floor
allocation. A graded observation satisfies a planned membership only at its
exact nine-field cell. Missing and unexpected memberships hold the gate.
Unmeasured observations contribute zero to a separate fixed-denominator
diagnostic, without changing the original floor or overstating coverage.

## Acceptance scorecard

The scorecard authenticates the grade, rank journal, delivered stdout, release,
execution schedule, and original criteria. The matched freeze binds the
candidate closure and destination set. Setup and stale control receipts carry
the same closure and the release's admission and ordered destination commitments.
Each stale control records the accepted destination, distinct stale pin, role
and epoch, and observed fencing outcome. The existing five invariants and
cost rules apply alongside all 15 quality floors.
Raw native output remains diagnostic. Delivered native stdout retains its
5,120-byte ceiling and all 36 scheduled frames must be accounted for before
the delivered-frame gate passes.

## Scope

This source phase uses generated input. Generated proof and independent review
precede local source adoption. Real cohort construction and separate rank and
grade activation require their respective releases. The database, product
search interfaces, and original calibration evidence require no migration.
