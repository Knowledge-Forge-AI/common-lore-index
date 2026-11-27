# ADR 0235. Project one query-only W2 execution slot

## Status

Source preparation under ADR 0221. Qualification uses generated requests.
Definitive W2 execution requires a separate activation decision.

## Context

The existing W2/W3 calibration launcher opens the full task catalog and
expects the calibration task IDs. A held-out query process must receive only
one permitted query and must not load the catalog, grader, or answer locators.

## Decision

Add an internal canonical JSON request to project one mixed-v1 case, arm,
and repetition. Bind the exact bytes to the digest supplied by the caller.
Check the declared destination kind and digest against the independent
destination identity supplied by the caller. Preserve binding selection,
literal directory scope, query intent, and the applicable query plan.
Restrict the query plan to fields consumed by the selected adapter and
mode. Require explicit graph seeds for investigation. Reject malformed
or inconsistent execution inputs.

A native direct handoff's path, range, and literal recheck text belong to the
caller-supplied task. Native handoffs select only body-authorized bindings. The projector must never infer them from gold.
Repetition and destination identity belong to the request even when the
underlying adapter takes only its query parameters.

## Consequences

Existing adapters can consume the request without a task catalog import.
The codec establishes byte correspondence. The later launcher must still
authenticate the schedule and destination, verify the live publication or
native view, isolate ranking and grading, and journal attempted slots.
Calibration and public runtime interfaces keep their current contracts.
