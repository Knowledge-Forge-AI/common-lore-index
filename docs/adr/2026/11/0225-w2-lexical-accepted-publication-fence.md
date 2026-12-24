# ADR 0225. Fence projected lexical reads to the accepted publication

## Status

Accepted for the W2 source phase under ADR 0221 after independent
review of `7d522cc6`. Held-out qualification remains open.

## Context

The lexical statement already checks that its active generation agrees
with the current graph publication. The service's optional envelope
identifiers do not constrain that statement. In a disposable PostgreSQL
trial, supplying a different bundle did not produce the expected stale
result. A projected evaluation must query the publication its admission
owner selected, even when the live graph has advanced coherently.

## Decision

Add an optional expected accepted-publication reference distinct from
the existing envelope identifiers. Resolve the graph and repository as
usual. An explicit reference must match that destination and carry the
run, bundle, snapshot manifest, extraction receipt, job and attempt.
Test those values in the existing single statement, before lexical
candidate admission. Keep the existing policy, authority and generation
comparisons. Report a stale result with no candidates on mismatch.
Earlier privacy refusals or unavailable requests may return without
opening the lexical statement, so those outcomes do not attest freshness.

The unpinned calibration and CLI paths retain their current behavior.
This reference is supplied by a trusted admission caller. It grants no
study or grading authority.

## Verification

Exercise matching and mismatched markers in disposable PostgreSQL and
check that ordinary unpinned reads and privacy refusals still work.
Run `t1b38d2aa04` verified all three styles after a real publication
advance and rejected invalid references before any lexical connection.
