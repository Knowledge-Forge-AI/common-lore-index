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

## Custodian projection

The custodian verifies the canonical catalog against the approved
digest and supplies the frozen case and destination census. It emits
only query members and their scheduled digests. The native plan
issuer takes the launcher owner's independently measured command
digests for the exact native ordinals and binds them to the same
requests and destinations.

The custodian passes the rank source closure as digests. The verified
rank launcher receives the corresponding admitted bytes and native
launch plan through its own artifact channel. The catalog and its
grading fields stay within the custodian and grading roles.

## Consequences

Existing adapters can consume the request without a task catalog import.
The codec establishes byte correspondence. The later launcher must still
authenticate the schedule and destination, verify the live publication or
native view, isolate ranking and grading, and journal attempted slots.
Calibration and public runtime interfaces keep their current contracts.
