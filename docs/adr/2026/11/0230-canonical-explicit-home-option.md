# ADR 0230. Canonical explicit home option and native service transition

## Status

Accepted for local source under the canonical-only scope of
[ADR 0222](0222-v010-canonical-only-cutover.md). Installed release
qualification and owned deployment are pending.

## Context

ADR 0222 selected a canonical CLI, environment and home. The current
installed parser still exposes `--repo-map-home`. Changing that spelling
must keep the v0.0.5 rollback path coherent and protect native definitions
which can outlive the installed executable.

## Decision

`--cloe-home` selects an explicit home on current commands. `CLOE_HOME`
and the existing default continue through the same resolver. Preserve the
internal argparse destination. Current commands, including migration,
refuse the former flag. Compose, image entrypoints, native definitions,
current operator documentation and test consumers use the canonical flag.

A definition using the former flag and a recognized predecessor module
or the current module remains recognizable for status and owned
removal if the existing full definition and pinned executable checks pass.
Standalone stop and the other legacy lifecycle refusals cover that definition.
Owned removal can stop it as part of uninstall. A mixed
legacy module and new flag is unrecognized. Do not launch a recognized
legacy definition with the new environment. A retained predecessor stays
with its own executable, option spelling and recovery snapshot.

The current service label, stable roles, data identifiers, JSON fields,
container mount identity and historical artifacts remain part of their
existing contracts. No live service, deployment or public action is part
of this source checkpoint.

## Verification

Exercise both home selection roles across ordinary CLI, MCP, coordinator,
local lifecycle and migration commands. Assert parser refusal when the old
option is added to otherwise valid current arguments. Verify exact render,
inspection and lifecycle guards against both recognized predecessor forms.
Use the actual archived v0.0.5 wheel with its shipped flag and preserve
source-hidden readback, backup restore and coherent rollback. Qualify the
selected final image and package proof separately before the release.
