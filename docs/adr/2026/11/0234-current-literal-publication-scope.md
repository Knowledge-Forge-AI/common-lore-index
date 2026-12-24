# ADR 0234. Publication scope for current literal enumeration

## Status

Accepted for v0.1.0. The operator selected the accepted-publication rule,
scoped implementation and public W4 calibration renewal on November 26,
2026. Definitive study activation and publication require their own scope.

## Context

[ADR 0133](0133-intent-aware-navigation-and-bounded-context.md) defines
`current_literal_enumeration` as a canonical-key ordered metadata scan.
It specifies mode inputs and ordering without explicitly stating whether
historical evidence belongs in this mode.

The retained v0.1.0 wheel published a synthetic code, document and
message fixture, then published generation 2 after removing the email
file. The fresh generation-2 literal enumeration returned the deleted
message and labeled its location `historical_run` with the old run ID.
The exact result reproduced on SQLite Local and PostgreSQL Server.
On Server the old generation-1 selection correctly became stale.
Message metadata lookup worked with the source hidden, and the
PostgreSQL captured-text projection recorded `email_body_forbidden`.
The body-only query returned zero hits.

Both navigation backends prefer evidence from the accepted run and can
fall back to a prior run. The literal context mode shares that candidate
read with ranked discovery, then orders the resulting seeds. This
explains why a request pinned to the latest publication can include
older evidence with correct provenance.

## Proposed decision

Interpret `current_literal_enumeration` as enumeration of the accepted
publication's matching metadata with direct, verified source locations.
For an unscoped request, a seed must have a public direct location in the
accepted run anywhere in the graph. For a scoped request, at least one
such location must also match a requested binding and path prefix.
Reference-only nodes, nodes without a verified direct location and nodes
observed only in another run are outside this result set. This intentionally
changes the results of some unscoped queries even without a deletion.

Every emitted location must satisfy the same accepted-run and scope
predicate before it can consume a location slot. Keep matching locations
from distinct bindings or paths distinct. Apply canonical-key ordering,
offset and item limits to the eligible seeds. A complete empty result
means there are no matches with qualifying current direct locations in
scope. Use the existing direct-locatable absence basis for this mode,
including an unscoped request over the whole graph, together with the
accepted publication identity. If evidence or scope cannot be verified
within existing work and transport limits, preserve the applicable
partial or unavailable result and its disclosed reason.

Extend the existing direct-locatable kind disclosure gate to literal
enumeration even when the request has no binding or path filter.
For a valid publication and an otherwise successful scan, apply these
outcomes. Existing early budget, storage and staleness outcomes still
take precedence.

| Request | Packet status and disclosure | CLI exit |
| --- | --- | --- |
| No explicit kind, with or without binding/path scope | `partial`, `scope_complete=false`, excluded kind tokens `["*"]`, count `unlocatable_kind_pattern_excluded=1`. The packet has no unavailable reason. This applies with or without returned items. | 3, or 0 with the existing `--allow-partial` |
| Any explicit kind outside `DIRECT_LOCATABLE_CANONICAL_KINDS_V1`, including a mixed kind list | `unavailable/unlocatable_kind_in_scoped_selection`, `scope_complete=false`, empty excluded-token list and zero pattern-exclusion count. The existing explicit-kind refusal exposes the reason instead of silently dropping the requested kind. | 1 |
| Explicit kinds all directly locatable | Apply existing completion, omission and budget rules. A fully verified scan with no omissions is `complete` with `scope_complete=true` and an empty kind-exclusion list, including for zero hits. | 0 on complete |

For this mode, the accepted-publication direct-location absence basis
supersedes the unscoped metadata-wide basis in the intent/context
specification. Use the same rule in packet construction, required-size
calculation and capacity reservation, including empty-result
compaction. The kind disclosure remains visible on nonempty partial
packets. Other modes retain their existing scope disclosures.

Carry a private literal-only opt-in to the shared readers. Constrain
`canonical_evidence.run_id` to the accepted run before candidate and
evidence window limits. A maximum historical run, a node's last-seen
run or any reference/link in the accepted run cannot substitute for
qualifying direct evidence. A scope check after pagination can produce
a short or empty page while eligible results still exist. On PostgreSQL,
apply the run predicate before transport, admit binding and path within
the bounded transport before page construction, and disclose an
incomplete scan if that ceiling prevents verifying the result. Run
verified public-location admission within the same bounded transport
for unscoped literal requests as well, including private-marker and
identity-verification checks. Preserve accepted-identity transport and
comparison even when zero rows qualify.
Use SQLite's existing guarded read transaction and admission budgets.

Exact identity, ranked discovery, graph investigation and MCP navigation
retain their existing evidence selection. Capture and optional semantic
policy stay separate. The proposal uses existing packet fields and
work budgets and requires no storage schema, index, observation schema
or grade schema change.

## Alternative

Keep the existing history-inclusive metadata read and explain that
`current_literal_enumeration` selects the latest accepted publication
as the read anchor. Clients would need to check
`publication_relation` for each location when they require current
membership. This preserves existing pages and evidence behavior,
with an explicit caveat for deleted or superseded material.

## Proof and release consequences

Use the same matched public fixture on both backends. Establish current
code, document and message metadata, then delete the message and
change another file. Verify the fresh literal page contains only
eligible accepted-run results while exact identity still returns the
historical location. Include unscoped reference-only and location-less
nodes, a current node with eligible and ineligible locations, direct
evidence in a different binding, duplicate relative paths, and earlier
historical keys that could crowd out a later current page. Check
zero-hit identity, admitted spans, old-selection staleness and
concurrent publication advance. Confirm that email bodies stay excluded.

Exercise a multi-generation fixture under the existing candidate,
evidence, SQLite step and PostgreSQL statement and transport budgets.
Verify the read stays bounded and discloses exhaustion. For PostgreSQL
include scope admission at the transport ceiling and check native
planner evidence for the selected query. Exhaustion or an unexpected
plan requires its own disposition before any performance claim or
out-of-scope index change.

The public context-v1 calibration calls this product mode on its two
current graph navigation arms. The verified archive contains 60 slots
per arm, across 20 cases and three repetitions, or 120 of its 420 slots.
These are slots that call the affected mode. The journal preserves
ranks and returned keys without per-location publication relations, so
it cannot establish how many outcomes would change. W4 admission binds
one calibration attempt and terminal digest plus source closure. Renewal
requires a full new 420-slot calibration attempt and fresh paired rank
and byte comparisons, with the 120 direct literal calls in the new census.
Both existing unfiltered literal comparator arms will now report the
declared partial scope on their otherwise-successful packets. Update the
unscoped baseline assertion in `context_projection_scope.int.test.py`
to require this disclosure, while retaining the ranked control and
separate binding-scope checks. Preserve the baseline's actual status
and report it beside rank and byte results. A comparison may treat
two scopes as comparable only under prospectively accepted criteria.
Do not turn partial results into complete observations or lower
thresholds based on their measured outcome.

The existing W4 grader gives the same rank to synthetic accepted-run
and historical-run citations with identical canonical key, binding and
path. If accepted, add a shared literal-arm packet check at calibration
observation validation and closed-census verification before grading.
Check every item and every location against the packet's accepted run
and verified binding/path scope, and require zero neighbors and
relations. Reject location-less items and historical or mislabeled
locations. Keep separate binding/path identities when relative paths
coincide. Preserve existing dispositions for budget errors, stale,
unavailable, refused and failed packets without assigning a rank.
A violation fails calibration or the pre-grade gate using the existing
attempt failure contract.
Preserve the relation in the existing measured packet. Grade other
modes according to their existing contracts.

The mixed-v1 and public W5 calibration catalogs also name literal
enumeration in some tasks. Their graph comparator uses a separate
accepted-publication observation reader for ordinary literal queries.
Trace the exact route and binding for each affected evaluation before
deciding what to rerun. Preserve old receipts under their original
source and treatment identities. Readiness requires renewed evidence
for the changed candidate and its affected comparisons.
