# ADR 0227. Admit W4 projected attempts before request delivery

## Status

Source implementation under ADR 0221. Actual held-out activation remains a
separate decision for the exact candidate, criteria and execution projection.

## Context

The W4 request and observation codecs already bind each slot, and the
terminal reader checks the anchored schedule before exposing receipt names.
An attempt also needs to prove its authority and reserve the attempt before
its first request read. The older calibration path opens its own inputs and
has a different declaration and scoring contract.

## Decision

An externally anchored canonical admission record binds the W4 protocol,
attempt ID, candidate source closure, W4 calibration terminal, accepted
criteria, projected input identity, and exact ordered request schedule.
The caller supplies the trusted digest and independently measured criteria
and projection digests. The calibration custodian verifies the archive chain
outside the execution process and supplies only its verified attempt ID and
terminal digest. The controller binds those values and matches the source
closure while creating the existing exclusive journal
reservation in the caller's fixed, authority-bound attempts root. It
archives the schedule bytes and digest that the terminal index checks.
The retained W4 calibration summary has no status field. Its verified
terminal supplies completion, and the declaration, summary schema and
zero held-out counts establish the calibration boundary.

The request custodian derives the exact ordered schedule from the
independently anchored frozen catalog. It shares graph arm semantics with
calibration and attaches the configured graph, binding and publication
identity for each backend. Native requests bind their view identity.
The schedule binds every member digest. The projection manifest binds
that schedule and the catalog identity without carrying grading fields.
The execution controller verifies the exact manifest bytes against the
external projection digest, the independently supplied catalog identity,
the attempt and the exact schedule before claiming the attempt. Its
archive retains the verified projection manifest alongside the admission
and schedule. A matching digest field in the admission is insufficient
when the manifest binds another schedule.

Persist an open event before reading each bounded request member. Verify
the request and observation before publishing the observation and its
close event. A failed capture leaves the attempted slot open and records
a failure terminal if the journal can still be written. Replay of an
attempt ID refuses before reading any request. The receipt-census verifier
first authenticates the terminal and schedule, then validates each
request/observation pair through its exact digest in bounded reads. It
returns the ordered index only after every member verifies. The separate
custodian owns grading release.

## Verification

Use generated schedules to check successful closure, invalid authorization,
wrong protocol, schedule and calibration substitution, duplicate claims, and
failure before or during request capture. Keep calibration and held-out
grading inputs outside the execution proof.
