# ADR 0224. Direct Go function citations in compact context

## Status

Accepted for v0.1.0 on 2026-11-27. The isolated probes establish
feasibility. Exact installed qualification of the resulting release
candidate remains required.

## Context

The existing compact-context rule omits Go nodes from scoped direct
citations even when the graph includes their source location. In the
representative public-source rehearsal, the Local graph contained
`go.source_function` for `ParseSource`, linked to an observed
`go.function` at its correct file and source span. The current ranked
query returned zero items and marked its scope partial. The Go code
family already participates in definition and implementation affinity.
That affinity does not establish direct location authority.

## Decision

Add one rule to the structured direct-evidence registry. A canonical
`go.source_function` may cite underlying `go.function` evidence linked
as `observed`. The ordinary path, binding, publication and visibility
checks still apply. The shared rule drives both Local and Server read
queries. The locatable set continues to be derived from that registry.

Preserve the reference role for inferred links and exclude mismatched
raw kinds. Keep the Go wildcard scope omission because the rule covers
one kind. Preserve packet schema, size limits, rank limits, answer
freshness, supported query modes and read-only MCP behavior. Document the
explicit scope for function definitions after acceptance.

## Evidence and adoption checks

- An isolated Local comparison queried the same published generation
  and returned two items after the rule was added, including the
  recorded Go source location. The same query returned zero items
  under the current rules.
- A SQLite and PostgreSQL fixture with persisted canonical evidence
  admitted the observed matching row and excluded inferred and
  mismatched rows. The test and managed cleanup passed.
- A native ARM sandbox with the Go helper at its package path refreshed
  a disposable real PostgreSQL graph from Go source. Both scoped ranked
  and exact identity reads returned the observed source citation. The
  integration test and managed cleanup passed.
- Before product adoption, rerun the scoped positive and negative
  owners on the final implementation and update the compact-context
  contract and operator guide. Exercise the same workflow with the
  exact retained Server artifact before advertising installed support.

## Alternatives and recovery

Keeping the existing omission preserves the current documented
capability and leaves this function-discovery gap open. Admitting a
whole Go family would require additional source-evidence contracts.
The proposed rule changes readback over stored evidence and requires no
schema migration or rewrite. Removing it restores the prior refusal
scope.
