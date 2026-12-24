# ADR 0229. Verify W4 retention against the expected locations

## Status

Internal source design under ADR 0221. Generated fixtures exercise the
evidence rules. Prospective numeric acceptance, reserved inputs, and
runtime execution remain separate decisions.

## Context

The existing assessment accounts for ranked locators, bytes and work.
The calibration check for ambiguity accepts any disclosed tie, and its
duplicate-path check recognizes one case-specific fixture path. Those
checks do not establish whether a returned context packet retains the
alternatives expected for a particular case. The retained calibration
reports keep their original meaning.

## Decision

Use exact expected canonical key, binding and relative path identities
on the grading side. For ambiguity, require at least two distinct
expected keys and evidence that the returned seed locations belong to
the disclosed top tier. Use the product's exactness, affinity and match
class tier fields. An omission count supports incomplete evidence only
when it covers every missing expected key and none of those keys is
visible in the returned seeds. A returned lower-tier key or a key whose
expected location was dropped has failed the retention check. Canonical
key enumeration does not make a ranked ambiguity claim and reports
unavailable for that check. It remains eligible for duplicate-path proof.

For duplicate paths, require the expected locations to share a path and
span multiple bindings. Verify exact key, binding and path for every
expected location. A collision in another path or repeated copies from
one binding receive no credit.

Keep applicability on the custodian side. The version-2 grading release
adds the frozen catalog digest. Before reserving a release, verify that
the request projection manifest binds that catalog to the same attempt
and schedule, and that its digest matches the archived admission. The
grade-only projection carries the declared applicability flags and
locator targets. Bind these exact bytes through the existing gold
digest. Validate applicable target identity before projecting gold and
again at grading. A frozen case with insufficient targets requires a
custody disposition before the one-use grading release can be issued.

The version-2 grading terminal adds only typed outcomes for each slot,
with the existing attempt and observation correspondence. Applicable
native observations report unavailable because the native comparator
does not claim graph identity. Readback verifies the version and catalog
against independent anchors and keeps applicability constant for each
case. It reconstructs the projection digest from the trusted catalog,
attempt and exact schedule and matches the archived execution projection.
The assessor counts every outcome by arm. Version-1 grades remain
readable with their original rank-only semantics. Actual evaluation
still requires exact applicability evidence before any reserved inputs
are opened.

Keep repeated executions visible, and count unique cases separately for
prospective usefulness decisions. For the same backend and treatments,
a case is a consistent win, loss, tie or joint miss only when all three
repetitions agree in direction. Either a better rank or a candidate-only
hit counts in the winning direction. Any unrankable pair makes the case
unavailable. Mixed directions remain a separate outcome. Count partial
cases separately for each arm and report only the product's closed
omission categories, with counts of emitted omissions, affected repeats
and affected cases. Only complete and partial responses contribute
measured omission counts. Unavailable, stale, refused and failed
responses can carry counters from an incomplete read and therefore
count as unmeasured. Explicit binding scope can make unranked
enumeration partial through kind exclusion. Unscoped calibration does not establish projected
partial rates. Record lost credited locators
separately from an unavailable candidate response. Measure the largest
rank loss only across repeats with ranks on both sides. Report an
unmeasured maximum when no such repeats exist. Release assessment
exposes aggregate counts without case IDs.

## Consequences

Generated proof can distinguish retained, not retained, incomplete,
unavailable, and not applicable. This leaves the packet format,
calibration reports and execution-side inputs intact.
