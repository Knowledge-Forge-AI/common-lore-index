# ADR 0236. Bind W2 journal completion to the authorized schedule

## Status

Source preparation under ADR 0221. The generated rehearsal qualifies the
source path. The W2 held-out runtime and grading process require separate
activation authority.

## Decision

[ADR 0235](0235-w2-projected-execution-request.md) defines one projected
mixed-v1 request. The observer accepts a complete, canonical schedule for
the twelve authorized case identities and generations across all six arms
and three repetitions. Before it runs a query, it records the exact
attempt, ordinal, generation, repetition, request digest and independently
verified destination digest. It binds the same fields to the observation.

The verifier reads the two canonical events for all 216 slots in schedule
order. It verifies the typed query envelope, semantic outcome digest and
complete journal digest before returning stream evidence. Grade fields
belong to the separate authorized grade process. The capture-time policy
governs free-form query provenance.

## Native launch plan

The admission closure includes `native-launch-plan.json` with schema
`cloe-mixed-native-launch-plan-v1`. The canonical JSON document is
limited to 16 KiB and has one row for each of the 36 scheduled native
requests, in schedule order. Every row binds the slot ordinal,
request digest, native destination digest and command digest.
The controller verifies the closure member before reservation.

The launcher supplies the invocation and working directory. The
receiver derives their digest and compares it to the admission plan
before spawning a process. The controller revalidates the verified
native destination before and after capture. The completed source
archive and terminal retain the launch-plan binding for grade readback.

## Runtime obligations

Before requesting stream verification, the caller authenticates the
complete terminal record and its source archive, confirms the declaration
and the 432-event census, and independently resolves the authorized
schedule and destinations. The grade owner can use the immutable,
verified journal under separately released grade authority. An incomplete
or failed terminal remains separate from verified completion.
