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

The custodian's admission builder revalidates the exact projected
request bytes and their destination digests before issuing native
grants. The native worker opens a single digest-bound request and view
descriptor through read-only mounts. Its command line carries paths
and digest anchors. It writes execution metadata to a separate receipt
root before returning the canonical response frame.

## Runtime obligations

Before requesting stream verification, the caller authenticates the
complete terminal record and its source archive, confirms the declaration
and the 432-event census, and independently resolves the authorized
schedule and destinations. The grade owner can use the immutable,
verified journal under separately released grade authority. An incomplete
or failed terminal remains separate from verified completion.


## Held-out grade release

The custodian supplies an independent digest for the canonical grade
release. The release identifies the rank admission, projected schedule,
destination census, completed terminal, observation journal, and native
stdout. A separate rank-exit receipt binds a successful exit and
cleanup to the same attempt, admission, schedule, and terminal. The
grader verifies these bindings and claims its own empty output root
before opening the catalog.

The grade inputs bind the accepted catalog, freeze, v2 criteria,
prerequisite and completed retained calibration. The grade owner
revalidates the calibration and grades the exact twelve held-out cases
in catalog order. The separate W2 native delivery criterion and public
delivery calibration have their own commitments. The terminal reports
the observed 5,120-byte delivery gate alongside graded rows.

The release digest must arrive through the custodian's trusted
channel. The grade launcher must provide separate role credentials,
verified read-only input mounts, and the measured live source closure.
Source qualification uses a generated cohort and leaves the definitive
runtime subject to the activation authority in this ADR.


## Public retained calibration renewal

The custodian projects the approved full catalog into a 24-case
calibration document and binds the projection to the catalog
commitment. The calibration process receives the projection and frozen
public source set on a read-only fixture mount. It checks the complete
file census before opening a retained attempt, because the attempt
archive includes the admitted fixture files.

The role must have no route to the full catalog through its fixture,
source capsule, or Git object store. A role capsule may carry the
single exact predecessor commit object so the existing runtime
identity check succeeds without a readable source history.

The runner verifies the projection, catalog, freeze, and candidate
closure digests. It retains all six arms with three repetitions,
then derives a v2 criteria proposal from the completed journal.
This renewal does not activate the sealed held-out comparison.
