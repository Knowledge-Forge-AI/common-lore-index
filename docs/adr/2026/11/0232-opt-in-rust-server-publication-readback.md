# ADR 0232. Expose opt-in Rust Server publications through scoped readback

## Status

Selected on 2026-11-27 for opt-in PostgreSQL Server refresh in v0.1.0.
This changes the internal-only boundary of
[ADR 0155](0155-isolated-rust-source-parser-pilot.md). The release must
still pass source review and qualification. The one-off comparison is
authorized within its separately reviewed execution scope.

## Context

The retained 0.1.0 wheel ran the approved native arm64 Tree-sitter
profile and published three direct snapshots into disposable PostgreSQL
16.15. Canonical storage readback found the module, trait, implementation
and functions. Renaming moved the expected function span from line 5
to line 6. Deletion left no Rust rows in the current snapshot and
preserved the original spans in history. Ordinary navigation and node
locations returned `publication_absent`.

Both reader paths select completed portable-worker publications.
The direct staged Rust publisher uses a live parent witness and creates
no portable publication receipt. The location role map also lacks a
Rust item rule. An observed Rust node-to-item link can describe a syntax
location. Parent links inferred from contained items must retain their
separate reference role.

## Decision

Develop an explicit Server-only workflow for an isolated,
single-source graph. Reuse the parent pilot controller, prepared
profile, witnessed canonicalizer and direct PostgreSQL staged
publisher. Use existing graph authorization and read-only role checks.
The workflow would fail before staging if the profile, containment or
witness is invalid. It would place graph selection and publication
authority checks on both refresh and readback.

Persist one typed Rust authority record per repository. A forward-only
PostgreSQL migration adds the table and its run and repository constraints.
The witnessed Rust publisher supplies the record through the prepared
staging path. It writes the record within the existing per-repository
publication lock and the transaction that completes the run. This is a
trusted-writer attestation under ADR 0155. Refresh-role users who can write
the graph database are inside that trust boundary.

Bind the authority to the selected isolated graph and its unique source,
the exact completed run and all four publication generations. Derive
source and configuration generations in the refresh owner and derive
extractor and canonicalizer generations from the existing Rust profile.
Refuse invalid graph, binding and policy identities before staging. A
per-file refusal from the bounded parser refuses the refresh, preserving
its prior accepted result. Rust publishes a complete admitted source
snapshot. A graph with retained coordinator authority is ineligible.
The operator can select a distinct isolated single-source graph for Rust.

The readback accepts a configured PostgreSQL connection and runs in a
read-only transaction. Match the latest completed run to the authority
and check the completed-run census in the same statement as the locator
evidence. A later completion with an older run ID must also invalidate
the pin. Record the census at successful Rust publication under the lock.
The census check belongs to the Rust readback transaction. Reconcile
uncertain commits using the existing run and stage
evidence, then report the Rust authority separately. The Rust interface
owns its stage identity and refuses a caller-supplied stage ID.

Expose bounded function, trait, implementation and module locators
from observed matching Rust item evidence. Preserve syntax
incompleteness and ambiguous identities. Use source lines from the
selected publication and keep historical evidence outside the current
result. The initial interface shape requires review against existing
Server CLI, MCP and graph configuration contracts.

The selected v0.1.0 guest is CPython 3.13.18 on Debian Trixie slim.
The host CLI selects a pinned OCI manifest for its native architecture,
verifies the exact local image identity, and binds that manifest to the
extractor generation. The historical CI parser qualification retains
its own CPython 3.13.12 runtime. Its evidence is specific to that guest.

The refresh accepts one root-relative folder selection with configured
exclusions. It captures the folder before extraction and rechecks the
configuration and source generation before the final transaction
publishes. The local Docker command uses an explicit Unix socket and a
private client configuration. The package performs no guest downloads.

See the [operator workflow](../../../ops/cloe-rust-server.md) for
commands and supported scope.

## Qualification

- Exercise installed refresh, readback, rename and deletion with the
  retained parser profile and one supported Server provisioning route.
- Prove stale, cross-graph, unselected, legacy direct-write and
  no-publication refusals. Include a simultaneous reader and failed
  refresh without changing the previously accepted result.
- Assert positive direct evidence and exclusion of inferred and
  mismatched evidence. Refuse malformed or unqualified authority.
- Prove ordinary Server and Local refresh and readback retain their
  existing contracts and run without the parser component.
- Bind the parser comparison and supported native platforms separately.
  No type resolution, macro expansion or target-code execution is
  implied.

## Alternatives

Keeping the pilot internal preserves the existing boundary and would
require an explicit release disposition for the supported Rust workflow.
Admitting Rust through the portable worker could reuse normal
navigation, but changes the worker bundle, parent trust and containment
contracts reserved by ADR 0155. The proposed Server workflow keeps
parser admission with the existing live parent.
