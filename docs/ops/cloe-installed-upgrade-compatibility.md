# CLOE installed upgrade compatibility

The distribution is `common-lore-index`, its canonical import namespace is
`common_lore_index`, and installed resources live at `share/common-lore-index`.
The preferred command is `cloe`; `common-lore-index` names the same implementation.
The v0.0.5 preview also shipped the transitional `repomap-kg` command.
That compatibility applies to the published preview. The approved
[v0.1.0 source cutover](../adr/2026/11/0222-v010-canonical-only-cutover.md)
replaces the promise for later versions. During the cutover, the implicit
default is `~/.cloe`; automatic selection no longer searches `~/.repo-map`.
Select the predecessor home explicitly when preparing a conversion. An
ordinary setup with no explicit selector can initialize a separate canonical
home. Confirm the expected graph and recovery point before changing either
home.

Version and help identify the command selected by the executable.
Identity keeps its six-key record. MCP tools use `cloe_*` wire names. Existing
read-only result schemas and graph identities carry forward.

Update callers of `repomap_kg.ops.config_migration` to import
`common_lore_index.ops.config_migration`.

## Distribution metadata ownership

```sh
cloe identity --installation-check --json
```

This explicit mode reports `cloe-installation-ownership-v1`. Ordinary
`identity --json` keeps its original six fields. The diagnostic reads only
metadata for the two selected distribution names; it loads no entrypoint or
optional driver and does not inspect a home, database or PATH.

| State | Meaning | Exit |
|---|---|---|
| `single-owner` | One expected distribution's metadata is present. | 0 |
| `conflicting` | Both distributions or duplicate normalized metadata records exist. | 1 |
| `owner-mismatch` | Only the other selected distribution's metadata exists. | 1 |
| `unverified` | Metadata is absent, malformed or unavailable. | 1 |

Usage errors remain exit 2. Counts saturate at two; unavailable observations
are null. Names are normalized for comparison. Output contains only known names,
counts, states and diagnostic codes. Locations, versions, arbitrary metadata,
exception messages and environment values are omitted. A source checkout without
metadata is unverified. Exit 0 confirms metadata consistency only: it does not
qualify installed files, wrappers, resources, importability or runtime health.

Install the canonical distribution in a fresh, isolated environment, or
remove predecessor distribution metadata before replacement. The ownership
check reports both distributions as conflicting. The offline wheel matrix
exercises both installer orders and each uninstall and checks the surviving
wrapper and import namespace. Use an exact archived release to restore its
own launchers and package surface for rollback.

## Persisted native service definitions

Service generation derives its module from the current import owner. Strict
recognition retains the complete v1 definition: exact argv/fields, private owned
file, approved executable hashes, restricted environment, labels and filenames.
A current definition uses `common_lore_index` with `--cloe-home`.
The formerly generated `--repo-map-home` definition can contain
`common_lore_index` or `repomap_kg`. Inspection recognizes either exact
predecessor shape for the legacy handling below. The current CLI refuses
the former option. Prefixes, mixed legacy-module and current-option
forms, arbitrary aliases, extra fields and malformed content are refused. Existing v1 identifiers and closed fields remain stable during the
package move; do not mechanically replace them as branding text.

A legacy definition's status reports
`service_legacy_module_reinstall_required`, installed true, ready false and unknown
active/enabled state. Status makes no native-manager or health call and changes
no files. Validate/start/stop/restart/upgrade refuse that definition after their
existing configuration preflights. Use explicit
uninstall followed by install after selecting the replacement environment.

Uninstall retains ownership checks and may stop/disable the exact recognized
unit. On failure it restores the prior file when possible, but never starts or
enables the legacy module, including rollback. A
`service_uninstall_legacy_recovery_required` or rollback-failure result requires
operator inspection/recovery; it does not claim the prior active state was restored.
Current-module lifecycle and rollback behavior remain unchanged.

New definitions use `common_lore_index`. Tests explicitly render old `repomap_kg`
definitions before checking status and uninstall with disposable files and
recording manager doubles on Linux/macOS formats. They do not establish
native installed lifecycle qualification after a real package replacement.

## Upgrade from v0.0.5

The [v0.0.5 source preview](https://github.com/Knowledge-Forge-AI/common-lore-index/releases/tag/v0.0.5)
identifies the release by tag. Its distribution metadata and
`cloe --version` report 0.0.4. Use the tag and the exact predecessor
artifact for recovery because the version string is shared by both previews.

1. Keep the predecessor environment available and install Common Lore Index
   into a fresh environment. Check installation ownership before changing
   launchers or services.
2. Record the selected home, graph identities, and service or MCP launch
   configuration. Quiesce any writers and verify a backend-appropriate
   backup. Use [SQLite Local backup and restore](sqlite-local.md) for Local
   or the [database lifecycle guide](../../README.md#database-lifecycle)
   for a managed PostgreSQL runtime.
3. Plan against the exact existing home. Apply a filename conversion only
   for a legacy filename layout. Review the plan and dry-run output first.

   ```sh
   cloe ops config-migration-plan --cloe-home "$cloe_home" --json
   cloe ops config-migration-apply --cloe-home "$cloe_home" --dry-run --json
   ```

   Here `cloe_home` is the path to the explicitly selected existing home.
   The [migration guide](cloe-config-compatibility.md#apply-rollback-and-finalize)
   covers confirmation, interrupted operations, rollback and finalization.
4. Update clients and site-managed launchers to the canonical interfaces.
   Check the migrated home and existing graphs before the first refresh.

   ```sh
   cloe identity --installation-check --json
   cloe ops config-check --cloe-home "$cloe_home" --check-db --json
   cloe ops graphs --cloe-home "$cloe_home" --check-db --json
   ```

   Restart each configured service and MCP client you changed. Verify a known
   code or document location through read-only MCP with the expected graph. Keep the backup and
   predecessor installation together. If the candidate has accepted writes,
   account for them before restoring the predecessor state.

### Recover a managed PostgreSQL preview backup

For a backup from the v0.0.5 preview whose graph schema is behind the
current ledger, restore with the exact predecessor environment against
the owned recovery target. The 0.1.0 restore requires a current schema
and refuses this archive. Keep the original archive and verify its
checksums and graph readback with the predecessor before upgrading.

To move the recovered database forward, use the 0.1.0 environment and
select the exact owned home and database. Quiesce writers before
running the backup-first schema upgrade. Check that the backup was
verified and the schema is current, then verify the same graph through
the canonical read-only interface before resuming writes.

```sh
cloe local db upgrade-schema --cloe-home "$cloe_home" --database "$database" --backup-first --yes
```

The [database lifecycle guide](../../README.md#database-lifecycle)
describes the managed restore commands. For SQLite Local, follow the
[SQLite Local guide](sqlite-local.md).

### Canonical caller and client settings

| Predecessor setting | v0.1.0 setting |
|---|---|
| `repomap-kg` or `python -m repomap_kg` | `cloe`, `common-lore-index`, or `python -m common_lore_index` |
| `repomap_kg.server.mcp` | `common_lore_index.server.mcp` |
| `repomap_kg.ops.config_migration` | `common_lore_index.ops.config_migration` |
| `--repo-map-home <dir>` | `--cloe-home <dir>` |
| Legacy home or MCP environment settings | `CLOE_HOME`, `CLOE_OPS_CONFIG`, `CLOE_MCP_CONFIG`, as applicable |
| `repomap_*` MCP tool names | `cloe_*` MCP tool names |

Use the absolute Python executable from the new environment for an MCP
module launch, followed by `-m common_lore_index.server.mcp`. Configure
selectors using the [MCP setup guide](skills/repomap-mcp-configuration/SKILL.md).
The legacy executable and import facades are available only with the
predecessor. The canonical operation still recognizes eligible historical
configuration as input to the explicit conversion. Existing SQL changesets,
graph identities and recovery journals continue to identify the same data.

## Installed experience proof

[ADR 0181](../adr/2026/11/0181-exact-installed-experience-and-evidence.md) and the
[installed-experience contract](../specs/cloe-installed-experience-v1.md) add a
diagnostic proof that the exact candidate wheel, installed on its own, gives a
working experience. The five installed evidence bundles were checked at the
qualified CI161 source census. [CI161 qualification](../../tools/ci/cloe-ci161-qualification.md)

What it covers: the candidate wheel is built offline once per test process and
checked against an inventory derived from source. Installed wrappers and modules
then run the Local workflow (configure, initialize, check, guarded refresh, a
predeclared navigation question, context selection and packing, backup, restore
and source-blind readback), canonical stdio MCP, legacy-launch absence, and
configuration migration apply, rollback and finalize over owned homes whose
paths contain spaces. The incumbent `repomap-kg` command checks the legacy home
where it supports it. Each owner writes one bounded bundle under
`first-use-workload/installed-experience/<owner>/<local|server>-<attempt>/`
through the unchanged first-use writer and reader. Bundles are checked from a
checkout with `python3 tools/installed_experience.py check <bundle-dir>
--candidate-source-sha256 <hex>`.

The environment classes and their labels:

| Label | Construction | Meaning |
|---|---|---|
| `pure-local` | Fresh venv without system site packages; the wheel plus a verified projection of the SDK's installed `typing-extensions` 4.16.0, nothing else | Wheel-only Local; origin closure is witnessed, never assumed |
| `incumbent-local` | The same construction with the incumbent `repomap-kg` 0.0.3 wheel, in a separate root | Rollback target for migration checks only |
| `provisioned-server` | Venv with system site packages; the wheel installed without dependencies | Installed Server code paths over the SDK's Psycopg and libpq and a temporary PostgreSQL; never reported as pure |

The scoped proof runs in the canonical Linux sandbox on the host's architecture.
Hosted AMD64 evidence comes from staging CI and its host `check` of the
exported bundles.

The `typing-extensions` projection copies only `RECORD`-verified files of the
SDK's installed distribution and compares them with reviewed frozen digests.
It is test preprovisioning, not public package resolution: it proves nothing
about installing from an index, and no wheel is fabricated or downloaded.

### Earlier v0.0.4 upgrade diagnostic

The disposable upgrade qualification rebuilt wheels offline from the exact
v0.0.4 release commit and the candidate source. Each environment's installed
metadata matches its wheel. A package member that changed between the
inputs distinguishes the two installs even while both versions are 0.0.4.

For Local, both environments read the same test-authored home configuration.
The released environment populates the home and creates a pre-upgrade backup.
The candidate opens the existing publication with the
source material hidden, then publishes a new generation after a source
edit. Both environments restore the pre-upgrade bundle into separate empty
homes and read back the original publication. Recovery uses the retained
backup and the released environment. It does not open a candidate-written
database with the released software.

For provisioned Server, the two installed environments use the same
disposable PostgreSQL database. The candidate reads the release's
publication without source material, reapplies the existing migration
catalog, and publishes a second generation over that database. A new
navigation query locates the added symbol. This diagnostic uses the SDK's
existing dynamic Psycopg and libpq.

The Linux harness cases passed on [CI162](https://github.com/Knowledge-Forge-AI/common-lore-index/actions/runs/44674001015).
The [native Apple Silicon successor](../../tools/ci/cloe-w8-macosup1-exit.md)
also replaced the release wheel in the same venv and read the existing Local
publication before advancing it to generation 2. Both wheel versions
restored the pre-upgrade backup into separate homes with the source hidden.
The same milestone verified installation by package name from a local
file index. Native services, Windows Local mutation, the release image
and package-manager publication have separate gates.

### Offline source distribution check

The release-wheel integration owner builds the declared-version source
distribution with the pinned setuptools backend. It checks that the archive
contains the same package inputs, including both migration catalogs and the
license and notice files. It checks the archive's metadata against the
declared distribution name and version. [Source distribution format](https://packaging.python.org/en/latest/specifications/source-distribution-format/)

The wheel rebuilt from that archive is compared with one built directly from
the same inputs. Each wheel has its own verified `RECORD`. The check compares
the member contents with ZIP timestamps and record ordering outside the
comparison. The archived-source wheel then runs in a fresh Local environment
with the SDK's verified dependency projection. This exercises the published
format through an offline build and install. Index resolution and release
delivery have separate evidence.
