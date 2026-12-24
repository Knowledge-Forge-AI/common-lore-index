# ADR 0101: Retain Trixie with an explicit glibc risk disposition

## Status

Accepted for the enumerated glibc findings in the D12 staging candidate.
The operator stated on 2026-10-27: "Stick with Debian Trixie and accept the glibc
risk." This is the written ADR 0087 P3 disposition. It supersedes the proposed
Alpine route, including its self-imposed November 1 campaign cutoff. No
distribution or linking-model migration is selected.

## Date

2026-10-27

## Context

The Python 3.12.16 source correction under ADR 0100 and its scoped component
proofs are retained. The separate glibc finding CVE-2026-19499 had blocked
P3 while Trixie supplied 2.41-12+deb13u4. The retained catalogue also enumerates
twenty other findings against that same glibc source/version, including
severity conflicts and disputed legacy records. Package/version candidates
do not establish exploitable paths. Their scores and applicability claims
remain visible; Debian urgency labels never lower them.

## Decision

Keep the exact approved PostgreSQL 16.15 and Python 3.12.16 Trixie indexes.
Retain Psycopg/psycopg-c 3.3.6 and the approved dynamic linking model.
The dependency-only diagnostic observed libpq 17.11; the application candidate
uses PGDG libpq 18.6 (package 18.6-1.pgdg13+2). These are separate inventories;
this decision changes neither input.
Record each of the 21 retained glibc findings as accepted unresolved under
Samuel Leighton Lair. The operator's component-level disposition is expanded
into this finite per-finding record, not a wildcard for future advisories.

The public record is `tools/ci/d12_glibc_risk_disposition.json` at SHA256
`5ed32d84313cadab05514c0372b53c0e9e3081de9d2df072cde4bf989e2b0231`. Its retained source catalogue hash is
`b7be264228c3ab778074c27171cd0e7da7a7ae25adf7e2056e1e14e297feee6d`. The executable assessor
must verify the exact approved record, image indexes, platform and observed
glibc package/source version before returning accepted_unresolved. Missing,
duplicate, altered, extra, foreign-component or unobserved records refuse.
Accepted findings stay affected/unknown as recorded; never relabel them fixed,
outside_affected_range or image-qualified. Future findings or a changed libc
version need their own disposition.

## Implementation and evidence

Add a small stdlib-only assessor and integrate its retained result into D12
post-build evidence. Test the actual decision boundary with exact scoped unit
and canonical containerized integration owners using --no-coverage. The
integration owner observes the already pinned native Trixie component,
including config identity, actual libc package/version, ownership and byte
hashes, using only exact run-owned resources. It does not assemble a product
image. Independent source review precedes execution and parent acceptance.

The current CI-remediation objective continues. No old allocation is rearmed
or rewritten. Ordinary focused verification for this new accepted behavior
uses a separately recorded parent execution envelope, conditional repeats
only after a finding and correction. There is no complete local suite or
coverage override, new dependency, SDK rebuild, fifth application-build grant,
remote rerun, main promotion or live deployment in this risk disposition.
Any later application start must have fresh applicable authority and an exact
event/candidate grant; the four historical application starts stay spent.

## Preserved P3 boundaries

This closes the written disposition for these exact glibc findings only.
Other components and unknown runtime findings retain their existing rules.
The previously named incumbent-inventory comparison gap is not reinterpreted.
Missing final candidate bytes, licences/provenance, ABI, ownership or cleanup
evidence remains a refusal that risk acceptance cannot waive. Native AMD
qualification remains pending; ARM evidence is never substituted. No constant
P3/image accepted flag or unconditional stop removal is permitted.

## Consequences and rollback

The enumerated glibc risk remains unresolved and owned. New supplier fixes
should become a separately reviewed exact-input remediation. A future operator
can withdraw the acceptance by changing the reviewed finite record and its
assessor; do not rewrite this historical decision. No production admission or
post-staging promotion follows from this ADR.

## Amendment 2026-12-12: CI107 PostgreSQL index (CLOE-RC010-D12-GLIBC-BASE-INDEX1)

Status: accepted under the operator-approved phase
CLOE-RC010-D12-GLIBC-BASE-INDEX1. It adds one approved PostgreSQL base index
to the assessor. It does not change the glibc version, the record or any
finding. The decision above stays as written.

### Why

Hosted CI175 and CI176 retained the D12 glibc disposition as `refused`.
Reason: base
`postgres:16.15-trixie@sha256:5db6dac2ef5dcff512f4f00a009c3c332b9f2f28f24277175bf3e4a3d02ef83a`
was not an approved index. The assessor still named only the indexes approved
above. Under ADR 0105 the glibc result is informational, so the D12 gate
passed. The retained disposition still said `refused` when the observed glibc
identity matched this record.

### Index lineage

| Step | PostgreSQL 16.15 Trixie index | Change |
| --- | --- | --- |
| This ADR (CI73TRIXIE1) | `9e2cf6287f25c3151f4c9421ccce2b17f3e60061c111a29165e0d2cdd9ff0a97` | approved; amd64 config `066167ff…` (ADR 0091/0092) |
| CI84REPAIR1, commit `bec5bff3`, ADRs 0104/0105 | `1beaa3084eee2676f20a9cd9928f0bf2c5bf674f8e49f81017912183d377c61c` | stable-slim refresh; amd64 config became `74d436cb…` |
| CI107REPAIR1, commit `4eae9e49`, ADR 0139 | `5db6dac2ef5dcff512f4f00a009c3c332b9f2f28f24277175bf3e4a3d02ef83a` | index-only; ADR 0139 records identical children |

Compared with the index approved above, more than the index changed. The base
image content changed at CI84REPAIR1, as its new config shows. What is
unchanged is the glibc identity this record covers. Neither CI84REPAIR1 nor
CI107REPAIR1 assessed glibc or updated this assessor. ADR 0104 kept the
record and said no identity was added; the assessor then kept refusing each
new base.

On review: commit `4eae9e49` has no review trailers.
`tools/ci/cloe-ci107-repair-exit.md` states that the change had independent
`dynamic_default` resulting-state review, recorded in its exact-commit report.
That report is not in this repository. So the only evidence of the CI107
review is that statement in the exit record.

### Evidence (amd64, CI176, native)

The retained candidate and server post-build inventories for this base show:

- `libc6` and `libc-bin` are each one row, `2.41-12+deb13u4` amd64.
- The `glibc` source is `2.41-12+deb13u4`.
- The OS is Debian 13 (trixie) on x86_64.
- `/usr/lib/x86_64-linux-gnu/libc.so.6` has SHA-256
  `9792e3cbb541c8f44c7acf5f14f4022ea62998ecc787d326bed4d8b6547dfd92`, is
  owned by libc6, and its dpkg md5 matches.
- The libc6 copyright notice is
  `f5788886720a2605a946e81d571e6c8162b09f58d2e2ceb8d36e5768fccd850d`.
- The server image ID is the pinned amd64 config `74d436cb…`.

The libc bytes match the evidence retained at the time of this ADR
(`docs/specs/postgresql-d12-p3-artifact-evidence-v1.json`). The notice
matches ADR 0091.

Finding-set identity is inferred, not re-derived. The inference rests on
three facts:

- The glibc source version and the libc bytes are unchanged.
- The finite record is the only glibc enumeration in the repository or
  retained evidence.
- CI176 claims no catalogue (ADR 0105). Its only CVE IDs are PostgreSQL and
  libpq advisories.

No added or removed glibc finding was found. Any advisory not in the retained
catalogue `b7be2642…` stays unaccepted.

### Decision

- Add `CI107_POSTGRES_INDEX` (`5db6dac2…`) to `BASE_REFERENCES` in
  `tools/system/d12_glibc_risk.py`.
- Index digests, including the new one, still refuse as image identities.
- Hard-code the literal rather than importing the release pin. Any later
  pin move then needs its own disposition.
- Keep the two historical references. The record's fixed `postgres_index`
  and `python_index` fields and its pinned SHA-256 require them, and this
  decision is not rewritten.
- Do not extend the current Python index
  `b18b261e1b4974b4f321451ad5251ded85abb22c2b8b262da527dda1d031ab30`.
  D12 post-build assesses only the PostgreSQL base, and no Python-base glibc
  observation is in scope.
- Leave the record unchanged:
  - its bytes and SHA-256 `5ed32d84…0231`;
  - the 21 IDs, their classes and their order;
  - `accepts_image_or_other_findings: false`.
- Relabel no finding.
- The assessor still requires exact native `2.41-12+deb13u4` package rows,
  libc bytes, owner, md5 and notice evidence on every run.

### Consequences and limits

- **Disposition:** the retained D12 glibc disposition becomes
  `accepted_unresolved` with `image_qualified: false`, but only when the
  per-run evidence matches. Under ADR 0105 it stays informational for the
  current qualification route.
- **Historical strict route:** ADR 0101's strict route in
  `tools/system/d12_system_evidence.py` no longer refuses glibc solely
  because of this base. Its other stops remain.
- **arm64:** no arm64 observation of the CI107 base (config `6162f376…`) is
  retained. On arm64, acceptance relies only on the assessor's runtime checks.
- **Tripwire:** a unit test asserts that this literal equals the current
  PostgreSQL release pin. The next ADR 0105 index refresh fails that test
  until a fresh glibc disposition covers the new index.
- **Changed version or findings:** a changed glibc version or finding set
  still needs its own disposition.
- **Pins:** no pinned digest covers the touched files, so none moves. The
  D12 recipe source, Dockerfile and recipe digests cover only `pyproject.toml`,
  `README.md` and `src/main`.
- **Candidate bindings:** the new commit changes the candidate commit and
  tree. The prompter rebinds candidate-bound hosted grants and ledgers.
