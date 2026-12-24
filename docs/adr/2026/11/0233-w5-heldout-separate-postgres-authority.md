# ADR 0233. Separate PostgreSQL authorities for the W5 held-out study

## Status

Accepted for maintained implementation and qualification with generated
inputs. The study design remains [ADR 0218](0218-w5-prospective-matched-heldout-design.md).
Actual sealed-cohort execution requires independent review of the exact
runtime and a separate activation decision.

## Context

Ranking provisions the enrolled vector batch. Grading needs the final
publication, captured text and exact batch identity, plus the independently
sealed journal and grading archive. Reusing the ranking login in the
grader carries write authority into the process that opens the answers.
Using a different login changes the PostgreSQL configuration digest,
which the ranking journal binds.

The native ARM64 synthetic prototype verified the same publication and
scored the unchanged journal through a separate observer login. It also
verified a grade-only read-only configuration mount, refusal of the
original ranking login, and refusal of altered grade authorization.
The test fixture used generated content and independently supplied the
grade plan. Its ranking launch still derives authorization inputs
within the fixture. Its split-configuration interfaces refuse non-dry
cohorts by design.

## Decision

Use a one-use split-authority envelope for the frozen held-out runtime.
Custody is a workflow role that the sole maintainer may administer.
Keep the rank and grade processes, database logins and input views
separate, and verify the required receipts at each handoff.
The custodian issues a rank authorization before either process starts.
It binds the exact source, runtime, command, protocol, operator
activation and input commitment. It also binds the expected rank and
grade PostgreSQL configuration digests and the grade authorization
root. The rank process verifies its observed configuration before
reserving the attempt, against its opened publication, and throughout
ranking. Held-out execution requires the split envelope, two different
configuration digests and two different PostgreSQL logins. Its launcher
refuses the same-configuration launch and grade schemas. Existing
synthetic and historical receipts retain their current interpretation.

The custodian supplies each independently expected authorization digest
to the corresponding launcher. Hash a fixed command template separately
from the per-attempt authorization digest arguments. Hash executable
source separately from authorizations, configuration and credentials.
The configuration digest includes the path to each credential file.
Bind the actual arguments and exact secret-file mounts as part of custody
verification. Derive these inputs before hashing either authorization.

The custodian issues a distinct grade authorization only after verifying
the original rank terminal, process exit and cleanup, complete journal,
and both configuration pins. Disable the ranking login and confirm
its sessions have ended before issuing the grade authorization. The
grade authorization binds the same operator decision, rank launch and
terminal, publication-pair digest, grader runtime witness and grade
owner. Its configuration digest must equal the grade digest in the
rank authorization.

The grader receives the two authorizations, ranking authority root,
rank journal, SQLite publication and native view, evaluator and grade
inputs, and isolated grade credentials through verified read-only
mounts. It gets separate writable scratch and output authority. The
ranking login, model, worker inputs and rank temporary files stay
outside the grade mount view. The rank view excludes the grader
credential and grade authority directory.

The administrator enables the fresh observer login after verifying the
rank terminal and enrolled batch, before the custodian issues the grade
authorization. Limit the role to CONNECT on the disposable study
database, required schema USAGE, and SELECT on the nine accepted
publication, receipt, lexical and enrolled study relations. Prove the
observer has no role membership, including the catalog owner and
predefined PostgreSQL roles. Check inherited PUBLIC privileges,
including TEMP and function EXECUTE, and reject any reachable definer
function that could bypass the scope. Verify the effective and
authenticated login, the read-only transaction and the grants before pin,
capture and vector readback. Use the effective PostgreSQL route and
exact configuration for each read. The administrator removes the
observer login when present and the study catalog on every terminal
path, including failure, interruption and an inconclusive rank.

The grade verifier recovers its own publication pin, checks the
observer's bound configuration, and reconstructs the rank-side digest
by replacing only that configuration field with the custodian's rank
pin. All other publication, capture, policy, locator and vector batch
fields must correspond. Preserve the rank journal and its event chain
byte for byte. Refuse when the correspondence or any authority is
incomplete, changed or reused.

## Qualification

- Independently review the exact source and the commands, configuration
  and credentials plan, data flow, SQL grants, mount view and output
  schemas before freezing the runtime. Prove activation and grade plan
  authorization work with the outer custodian supplying the digests.
- Rehearse with generated data on the actual release runtime. Exercise
  grant drift, swapped credentials, an altered rank configuration after
  startup, and a changed journal, terminal, locator or vector generation.
  Prove that grading input stays closed after every failed rank.
- Interrupt the frozen ranking launcher after reservation and verify the
  failure result, process and database cleanup, and refusal to reuse that
  reservation. Verify the effective network and mount boundaries in
  both roles.
- Obtain explicit operator activation for the selected sealed cohort
  and final approved model. Keep the treatments, slots, scoring and
  prospective thresholds of ADR 0218. Retain adverse or retry evidence
  according to that protocol.

## Alternatives and consequences

Reusing the rank login would preserve its configuration digest but
expose ranking credentials to the grader. Copying the publication into
a separate export could avoid live SQL privileges but would add a new
data transfer and a separate correspondence contract. The proposed
runtime independently checks the existing publication through a narrow
read-only connection and requires a reviewed, more involved launch.
The grade authorization is one-use for a rank plan. A grade-side
technical failure after reservation consumes the attempt. A successor
requires the protocol's recovery review, a fresh operator decision
and a new rank attempt.
The synthetic proof supplies no learned-vector usefulness result.
