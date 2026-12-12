# ADR 0226. Fence W2 graph and observation reads

## Status

Implemented locally under ADR 0221. Independent review passed the ranked
and direct-read changes with advisory findings. A targeted independent
review passed the neighborhood and observation corrections at `d92311e6`,
including SQLite absence parity and the retained fence source archive.

## Context

The evaluator accepts a publication marker, but its ranked navigation and
direct handoff branches currently pass only a query to the read store. A
synthetic trace confirmed that both branches entered their read ports with
a stale caller marker. Comparing after fetching rows cannot bind the read
to the selected publication.

## Decision

Pass the existing seven-field publication pin to both read contracts. In
PostgreSQL, select the current accepted run before comparing the pin. Gate
candidate and location reads in the same statement. In SQLite, compare
against the accepted identity on the bound read transaction before
opening candidate or location cursors. Report a mismatch through the
existing unavailable shape with a specific stale reason, which the
evaluator maps to stale. Preserve the result and policy behavior of
unpinned reads.

For PostgreSQL pins, only the newest completed run can supply the
accepted identity. If that row fails the portable publication checks
or the strict repository predicate finds no identity, the pinned read
returns stale without rows. Unpinned reads keep their existing fallback.
SQLite point reads also return stale when a supplied pin finds no
publication. Observation scope mismatches refuse before database readback.
The retained evaluation archive binds the maintained fence owners.

The evaluator binds the trusted marker to the configured graph,
repository and backend before dispatch. This change covers ranked
navigation and direct handoff. Multi-read neighborhood traversal needs
its own publication check on every read before held-out activation.

### Neighborhood traversal

Bind each configured neighborhood read to the same expected publication.
PostgreSQL gates the center and its dependent nodes and edges in one
statement. SQLite checks the accepted identity inside the neighborhood
transaction. A stale refusal aborts traversal, including when the seed
would otherwise produce no reachable observations. Ordinary MCP calls
continue to request an unpinned neighborhood.

### Observation reads

Bind the full marker when traversal or stored-metadata evaluation reads
observations. SQLite compares it in the read transaction. PostgreSQL
gates observation candidates in the same statement as the accepted-run
selection and checks the statement's identity before decoding rows.
The existing before-and-after revalidation still applies.

## Verification

Prove that the old marker yields no candidates or direct locations after
an actual publication advance in each store. Preserve the correct result
with the new marker and with the original unpinned interface.

A clean disposable run passed both backends. In an expanded run, all
three pytest cases passed, including the separately exercised pin fields
and W4 context compatibility. The runner reported an unattributed
Docker container at cleanup. Read-only inspection later showed the
container had disappeared. An exact rerun then stopped at Docker Hub
prerequisite acquisition before pytest.

The neighborhood follow-up passed 11 scoped unit cases and both
disposable backend cases. A seed with no reachable candidates returned
an empty result under a current marker and stale under the previous
marker. A unit double confirmed that a stale second hop returns no
partial results and reaches no observation reads.

Observation tests verified current and stale markers on both stores.
The three receipt and attempt fields previously left to external
revalidation each refused when changed without altering the run.
A direct PostgreSQL statement check kept the accepted marker visible
and returned zero observation rows under a mismatched job. Existing
malformed-row refusal and the two-generation W5 public calibration
fixture also passed with clean teardown.
