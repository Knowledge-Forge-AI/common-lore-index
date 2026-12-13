# W1 owned-deployment proof

This runbook closes the remaining W1 evidence in the
[release-readiness ledger](../specs/cloe-v010-release-readiness.md#acceptance-register):
the exact owned deployment, its recovery, and installed MCP readback. It
converts the maintainer's live MCP deployment from the predecessor to the
v0.1.0 candidate wheel. It reads the deployment back through the installed
MCP server, proves rollback to the predecessor, and records private evidence.

Status: **prepared, not executed.** No step below has been run. The
procedure applies the general
[installed upgrade path](cloe-installed-upgrade-compatibility.md#upgrade-from-v005)
and the [configuration migration commands](cloe-config-compatibility.md#apply-rollback-and-finalize)
to one deployment. It does not replace either reference.

## Ground rules

- Use one dedicated zsh session for the whole procedure. Each step is one
  command line: paste it, compare the output with **Expect**, and stop at
  any **STOP** condition. Variables and helper functions defined in phase 0
  stay in that session.
- No command prints, echoes or passes a secret on a command line. The
  launchers and the product CLIs read `runtime/.env` themselves. Your only
  direct read is step 1.6, which prints a count and a fixed token. Never
  `cat`, `source` or copy that file.
- The evidence directory is private, owner-only and outside every
  repository. Transcripts in it contain graph names, paths and run details.
  Only the redacted ledger line in phase 9 is public.
- Phases 0–3 change nothing live. Step 1.7 adds one Docker image tag.
  **The attended window** runs from phase 4 to the end of phase 8. During it,
  MCP clients and the Server role are down.
- Never finalize the configuration migration during this procedure.
  Finalizing ends rollback. It is a separate decision (U11).
- Do not run `docker compose up`, `cloe local up`, `repomap-kg local up`
  or `docker compose build` for this home at any point. The compose file
  builds the Server image from a moving source checkout. Its `http` and
  `coordinator` services also bind-mount the legacy configuration file by
  path, and that path does not exist while the home is converted.

## Deployment as found

Read-only inspection on 2026-12-13 found the following. Phase 1 re-verifies
every point that matters before anything changes.

1. **The MCP launch path.** One stdio registration in the site's shared MCP
   source is compiled into every enabled client: Codex, Claude, Antigravity
   and Muse. Each client starts its own process. The registered command is a
   site wrapper that runs whatever `python3` is on the client's `PATH`.
   That wrapper runs a site Python entrypoint, which imports the
   predecessor `repomap_kg` package from a source checkout through
   `PYTHONPATH`. The checkout's distribution metadata calls it `repomap-kg`
   with a pre-rename version string. The entrypoint reads the read-status
   password from the home's owner-only `runtime/.env`. It sets
   `REPOMAP_PSQL_COMMAND` to a site `psql` adapter that runs `docker exec`
   into the PostgreSQL container, then runs
   `python -m repomap_kg mcp serve --repo-map-home <home>`. The registration
   also sets `REPOMAP_STORAGE_READBACK_DRIVER=psql`. There is no wheel and
   no launchd or systemd unit for MCP.
2. **The Server role.** It is a Docker Compose project from the home's
   `runtime/compose.yaml`, with no launchd service. The only launchd trace
   is an empty, leftover coordinator `.plist.lock` file (U10). Running
   containers:
   - `postgres`, upstream `postgres:16-bookworm`, pinned by digest, with a
     bind-mounted data directory;
   - `http`, port 55881;
   - `coordinator`.

   All three use `restart: unless-stopped`. `init-upgrade` exited
   successfully. The `mcp` and `lifecycle-admin` services are behind compose
   profiles and are not running. `http` and `coordinator` run a locally
   built `repomap_kg` image (Python 3.12, PostgreSQL 16 client), created
   2026-08-16. The image's build context is a separate source checkout that
   has moved since then (U4).
3. **The home.** It is a `0700` directory with `logs/`, `runtime/`,
   `status/`, and one legacy configuration file, `repomap.rpl.toml`
   (`0600`, one link). That file declares PostgreSQL in a container with
   host port publishing disabled, nine graphs, and a read-only
   server-memory bridge. The database password is referenced by
   environment-variable name only.
4. **Container identity depends on the exact path string.** Runtime
   container, network and project names come from the first 12 hex digits of
   the SHA-256 of the home path *as written*. Neither the predecessor nor
   the candidate CLI resolves symlinks. The site root is reached through a
   symlink, and the running containers were created with the **symlinked
   spelling** of the home path. The current MCP entrypoint and its `psql`
   adapter *resolve* the path before deriving the container name. That name
   matches no container. So the incumbent MCP's database-backed reads, such
   as refresh status, are expected to fail today. This was inferred from the
   source and not executed; steps 1.5 and 3.2 confirm it (U6).
5. **The candidate cannot run behind the current launcher.** v0.1.0 refuses
   `--repo-map-home`, `REPOMAP_PSQL_COMMAND`,
   `REPOMAP_PG_HOST`/`PORT`/`USER`/`DATABASE` and the legacy
   `REPOMAP_STORAGE_*` readback selectors. Its normal loader refuses the
   legacy `.rpl.toml` layout. It ships no `repomap_kg` package, and the
   current `psql` adapter imports one. The candidate's default readback
   driver is psycopg, which the wheel does not include. A reviewed site
   launcher and adapter are therefore required ([contract](#site-launcher-contract), U1).
6. **Commands each side provides.** The predecessor CLI provides
   `local db dump-all`, `backup-inspect` and `restore-all`, but has no
   configuration migration. The candidate provides:
   - `ops config-migration-plan`, `-apply`, `-rollback` and `-finalize`;
   - `identity --installation-check`;
   - `ops config-check`;
   - `local status`;
   - `mcp serve --cloe-home`.

   `local db upgrade-schema --dry-run` returns a fixed plan without
   inspecting the database, so it cannot show whether a schema is current.
   The candidate first touches the live databases at step 7.1.
7. **Release inputs.** The candidate is
   `common_lore_index-0.1.0-py3-none-any.whl`, and the CI176 release wheel's
   SHA-256 is
   `f378e4ce91fcf1d30af1b290036004a7c10ce6a8f2c395b762403548de8baf6a`. The
   final campaign may replace it, so the wheel is a parameter. The only
   runtime dependency is `typing-extensions==4.16.0`, SHA-256
   `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`. The
   candidate requires Python 3.12 or newer.

## Questions the maintainer must answer

| ID | Question | Blocks |
|---|---|---|
| U1 | Who writes and commits the reviewed site launcher and `psql` adapter that meet the [contract](#site-launcher-contract)? What are the exact site commands that recompile each enabled client's MCP configuration? | Steps 2.10 and 6.1–6.3 |
| U2 | How will the Server role (`http`, `coordinator`) move to the candidate? Its image runs `repomap_kg` and bind-mounts the legacy configuration filename. The candidate's `local setup` does not overwrite an existing compose file or Dockerfile. Until this is decided, the Server role stays stopped whenever the home is converted, so scheduled refresh is paused. | The end state after phase 8 |
| U3 | Which `python3` does each client's `PATH` resolve for the predecessor wrapper? Use it as `W1_OLD_PY`. | Phases 1, 3 and 4 |
| U4 | Which source commit built the running Server image? Only its image ID can be recorded. | Evidence only |
| U5 | The predecessor checkout has no release tags, so its lineage relative to the v0.0.5 preview is unverified. Are the live graph schemas current for v0.1.0? A storage schema error at step 7.2 means no, and leads to phase 8. | Step 7.2 |
| U6 | Do steps 1.5 and 3.2 confirm that the incumbent MCP's database reads already fail? If so, record it as a pre-existing defect of the incumbent registration. | Ledger wording |
| U7 | What are the final wheel's path and SHA-256, and where is the `typing-extensions` wheel? | Phase 2 |
| U8 | Is there enough free disk for a full logical backup? | Step 1.10 |
| U9 | Which visible graph and which term should the useful read at step 7.4 use? Choose a known symbol so that at least one hit is expected. | Step 7.4 |
| U10 | Was a launchd coordinator ever meant to exist? Only an empty lock file remains. | None |
| U11 | When will the configuration migration be finalized? Its retained backups may contain credentials. | After this proof |
| U12 | Decided 2026-12-13: the candidate MCP reads as the read-status role. The launcher exports only `REPOMAP_READ_STATUS_PASSWORD`, which `load_mcp_ops_config` projects onto that role on the `configured` route; the configured `[postgres].user` is the bootstrap superuser and its password is never exported. Phases 6–7 must still prove the role exists with the grants readback needs. | [Contract](#site-launcher-contract) item 3, phases 6–7 |

## Site launcher contract

The site launcher and adapter belong to the site configuration repository,
not this one. The reviewed launcher must:

1. Run the candidate venv's interpreter in isolated mode, either
   `<venv>/bin/python -I -m common_lore_index mcp serve --cloe-home <home>`
   or `-m common_lore_index.server.mcp` with `CLOE_HOME=<home>`.
2. Pass the home path string exactly as the runtime was created (`W1_HOME`
   below). Never resolve symlinks: the candidate derives container names
   from that string.
3. Supply only the read-status credential (U12, decided 2026-12-13).
   Host port publishing is disabled in this home, so the candidate selects
   the `configured` PostgreSQL route. When `REPOMAP_READ_STATUS_PASSWORD`
   is set in the MCP process, `server/_ops_records.py`
   (`load_mcp_ops_config`) projects the configuration onto the read-status
   role (`runtime/database_role_contract.py`,
   `project_read_status_config`), and `runtime/postgres_route.py`
   (`readback_postgres_authority`) then reads that variable as the
   read-status role. This is the same role the incumbent uses. The
   configuration's `[postgres].user` is the bootstrap superuser, so the
   launcher must never export the configured `[postgres].password_env`
   value or any other credential. The launcher reads the value from
   `runtime/.env` with the current regular-file, owner and `0600` checks,
   exports it only as `REPOMAP_READ_STATUS_PASSWORD`, never places it on
   argv, and drops every other credential in that file. The reviewed
   launcher is agent-central `bin/cloe-mcp` (commit `7c3697f`,
   `docs/ops/cloe-mcp-site-launcher.md`). The first live readback (6.2 and
   7.1) must prove the role exists and has the grants readback needs.
4. Set `CLOE_STORAGE_READBACK_DRIVER=psql` and `CLOE_PSQL_COMMAND` to the
   adapter. The adapter's file name must be `psql`, and its path must
   contain no whitespace.
5. Remove every refused legacy selector from the child environment:
   - `PYTHONPATH`;
   - `REPOMAP_PSQL_COMMAND`;
   - `REPOMAP_PG_HOST`, `REPOMAP_PG_PORT`, `REPOMAP_PG_USER` and
     `REPOMAP_PG_DATABASE`;
   - `REPOMAP_OPS_CONFIG` and `REPOMAP_MCP_CONFIG`;
   - `REPOMAP_STORAGE_PG_CONNECTOR` and `REPOMAP_STORAGE_READBACK_DRIVER`.

   The registration itself must not set any of them.

The adapter must run
`docker exec -i --env PGPASSWORD repomap-postgres-<hash of W1_HOME> psql "$@"`.
It keeps the current host and port guard (`postgres`, `5432`) and needs only
`PGPASSWORD`. It must not import `repomap_kg`.

Keep the incumbent wrapper, entrypoint and adapter unchanged in the tree, so
that reverting the registration restores the predecessor launch exactly.

## Phase 0: session setup

**0.1 Shell options.**

```zsh
setopt no_clobber pipe_fail && print W1_SHELL_OK
```

Expect `W1_SHELL_OK`. With `no_clobber`, no step can overwrite an evidence
file.

**0.2 Paths.** Replace every `<…>` placeholder. `W1_HOME` must use the same
spelling as the compose project's working directory. Step 1.4 proves it.

```zsh
typeset -g W1_HOME='<home path as the runtime was created>' W1_CENTRAL='<site configuration checkout>' W1_PRED_SRC='<predecessor source checkout>' W1_OLD_PY='<python3 used by clients (U3)>' W1_EVIDENCE='<new private evidence directory>' W1_PROJECTION='<compiled Codex MCP projection file in the site checkout>'
```

**0.3 Candidate inputs** (U7). The digests shown are the CI176 release wheel
and the pinned `typing-extensions`. Replace the wheel digest with the final
campaign's value when it exists.

```zsh
typeset -g W1_PY='<absolute python3.12+>' W1_VENV='<new venv path>' W1_WHEEL='<dir>/common_lore_index-0.1.0-py3-none-any.whl' W1_WHEEL_SHA256='f378e4ce91fcf1d30af1b290036004a7c10ce6a8f2c395b762403548de8baf6a' W1_TE_WHEEL='<dir>/typing_extensions-4.16.0-py3-none-any.whl' W1_TE_SHA256='481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8' W1_ADAPTER='<reviewed psql adapter path (U1)>' W1_LAUNCHER='<reviewed launcher path (U1)>'
```

**0.4 Incumbent registration.** Copy the command, its arguments and its
environment exactly from the compiled Codex projection of the `repomap`
server. Step 1.9 prints that projection for comparison.

```zsh
typeset -ga W1_OLD_CMD=('<registered command>' --repo-map-home '<registered home argument>') W1_OLD_ENV=('PYTHONPATH=<registered value>' 'REPOMAP_HOME=<registered value>' 'REPOMAP_STORAGE_READBACK_DRIVER=psql')
```

**0.5 Guard.**

```zsh
w1_need() { local v bad=(); for v in "$@"; do [[ -n ${(P)v} && ${(P)v} != *'<'* ]] || bad+=($v); done; (( $#bad == 0 )) || { print -u2 -r -- "W1 STOP: unset or placeholder: $bad"; return 1; }; }
```

```zsh
w1_need W1_HOME W1_CENTRAL W1_PROJECTION W1_PRED_SRC W1_OLD_PY W1_EVIDENCE W1_PY W1_VENV W1_WHEEL W1_WHEEL_SHA256 W1_TE_WHEEL W1_TE_SHA256 W1_ADAPTER W1_LAUNCHER W1_OLD_CMD W1_OLD_ENV && print W1_VARS_OK
```

Expect `W1_VARS_OK`. **STOP** on `W1 STOP: …`.

**0.6 Helpers.** Paste each definition once. `w1_rpc` writes one stdio
session: initialize, the tools list, the graph list and all-graph refresh
status, using the server's tool prefix. `w1_sum` reduces a transcript to the
fields this proof compares. Graph IDs are hashed, and error texts are kept
only as digests. `w1_key` prints every value of one JSON key.

```zsh
w1_rpc() { print -rl -- '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"w1-proof","version":"1"}}}' '{"jsonrpc":"2.0","method":"notifications/initialized"}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' "{\"jsonrpc\":\"2.0\",\"id\":3,\"method\":\"tools/call\",\"params\":{\"name\":\"${1}_list_graphs\",\"arguments\":{}}}" "{\"jsonrpc\":\"2.0\",\"id\":4,\"method\":\"tools/call\",\"params\":{\"name\":\"${1}_refresh_status\",\"arguments\":{}}}"; }
```

```zsh
w1_sum() { "$W1_PY" -I -c '
import hashlib, json, sys
def h(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()[:16]
out = {"unparsed_lines": 0}
for line in open(sys.argv[1], encoding="utf-8"):
    if not line.strip():
        continue
    try:
        m = json.loads(line)
    except ValueError:
        out["unparsed_lines"] += 1
        continue
    i, r, key = m.get("id"), m.get("result") or {}, "id%s" % m.get("id")
    if "error" in m:
        out[key] = {"rpc_error": (m["error"] or {}).get("code")}
    elif i == 1:
        info = r.get("serverInfo") or {}
        out[key] = {"server": info.get("name"), "version": info.get("version")}
    elif i == 2:
        names = sorted(t.get("name", "") for t in r.get("tools", []))
        out[key] = {"tools": len(names), "prefixes": sorted({n.split("_", 1)[0] for n in names}), "suffixes": h([n.split("_", 1)[-1] for n in names])}
    else:
        s = r.get("structuredContent")
        if s is None:
            try:
                s = json.loads(r["content"][0]["text"])
            except (KeyError, IndexError, TypeError, ValueError):
                s = None
        if r.get("isError") or not isinstance(s, dict) or "graphs" not in s:
            out[key] = {"tool_error": True, "error_digest": h(r.get("content"))}
            continue
        gs = s["graphs"]
        rows = sorted([h(g.get("graph_id")), g.get("latest_run_id"), g.get("latest_run_status"), g.get("latest_run_finished_at"), g.get("canonical_nodes"), g.get("canonical_edges"), bool(g.get("error")), bool(g.get("db_checked"))] for g in gs)
        out[key] = {"graph_count": len(gs), "graph_ids": h(sorted(str(g.get("graph_id")) for g in gs)), "graph_errors": sum(1 for g in gs if g.get("error")), "rows": rows if i == 4 else None}
print(json.dumps(out, sort_keys=True, indent=1))
' "$1"; }
```

```zsh
w1_key() { "$W1_PY" -I -c '
import json, sys
k = sys.argv[1]
def walk(x):
    if isinstance(x, dict):
        for a, b in x.items():
            if a == k:
                print(json.dumps(b, sort_keys=True))
            walk(b)
    elif isinstance(x, list):
        for b in x:
            walk(b)
walk(json.load(sys.stdin))
' "$1"; }
```

**0.7 Evidence directory.**

```zsh
mkdir -m 700 -- "$W1_EVIDENCE" && { git -C "$W1_EVIDENCE" rev-parse --git-dir >/dev/null 2>&1 && print -u2 'W1 STOP: inside a Git work tree' || print W1_EVIDENCE_OK; }
```

Expect `W1_EVIDENCE_OK`. **STOP** if `mkdir` fails because the directory
exists, or on `W1 STOP`.

## Phase 1: inventory (read-only)

**1.1 Home.**

```zsh
[[ -d $W1_HOME && ! -L $W1_HOME ]] && stat -f '%Sp %Su' -- "$W1_HOME" && ls -A -- "$W1_HOME" | tee "$W1_EVIDENCE/home-entries.txt"
```

Expect `drwx------ <you>`, then `logs`, `repomap.rpl.toml`, `runtime` and
`status`. **STOP** if:
- the mode has any group or other bits;
- the owner is not you;
- any `*.cloe.toml` file, another `*.rp.toml` or `*.rpl.toml` file, or
  `.cloe-config-migration` is present;
- an entry appears that you cannot account for.

**1.2 Legacy configuration identity.**

```zsh
stat -f '%Sp links=%l' -- "$W1_HOME/repomap.rpl.toml" | tee "$W1_EVIDENCE/config-before.stat" && shasum -a 256 -- "$W1_HOME/repomap.rpl.toml" | cut -c1-64 | tee "$W1_EVIDENCE/config-before.sha256"
```

Expect `-rw------- links=1` and a 64-hex digest. **STOP** if the link count is
not 1. Migration refuses hard-linked files.

Then record the PostgreSQL connection identity. This prints key names and
values for `host`, `port`, `user`, `password_env` and `password_file`
only, never a literal `password` (U12):

```zsh
awk '/^\[/{p=($0=="[postgres]")} p && /^[[:space:]]*(host|port|user|password_env|password_file)[[:space:]]*=/' "$W1_HOME/repomap.rpl.toml" | tee "$W1_EVIDENCE/postgres-identity.txt"
```

Expect `host = "postgres"`, `port = 5432`, a `user` and a `password_env`
name. The candidate's readback uses that user and variable. **STOP** if
`password_file` appears, or if `user` or `password_env` is missing. The
[contract](#site-launcher-contract) assumes neither case.

**1.3 Home hash.**

```zsh
W1_HASH=$(print -rn -- "$W1_HOME" | shasum -a 256 | cut -c1-12) && print -r -- "declared=$W1_HASH resolved=$(print -rn -- ${W1_HOME:A} | shasum -a 256 | cut -c1-12)" | tee "$W1_EVIDENCE/home-hash.txt"
```

Expect two 12-hex values. They differ when the site root is reached through
a symlink, as found on 2026-12-13.

**1.4 Containers for the declared spelling.**

```zsh
docker ps -a --filter "label=org.repomap.home_hash=$W1_HASH" --format '{{.Names}} {{.State}} {{.Label "org.repomap.component"}}' | sort | tee "$W1_EVIDENCE/containers-before.txt"
```

Expect exactly four lines:
- the coordinator, `running`;
- `init-upgrade`, `exited`;
- `repomap-postgres-<hash>`, `running`;
- `repomap-server-<hash>`, `running`.

**STOP** if there is no output: `W1_HOME` is not the spelling the runtime
was created with. Correct 0.2, then repeat 1.3 and 1.4. Also **STOP** if an
`mcp` or `lifecycle-admin` component is running.

**1.5 Containers for the resolved spelling** (U6).

```zsh
docker ps -a --filter "label=org.repomap.home_hash=$(print -rn -- ${W1_HOME:A} | shasum -a 256 | cut -c1-12)" --format '{{.Names}}' | wc -l | tee "$W1_EVIDENCE/resolved-hash-containers.txt"
```

Expect `0` when the two hashes in 1.3 differ. This means the incumbent
launcher, which resolves the path, has no database container to reach. If
the hashes are equal, expect `4`.

**1.6 Runtime identity in the private env file.** This prints only a count
and a fixed token.

```zsh
grep -c '^REPOMAP_RUNTIME_HOME_HASH=' "$W1_HOME/runtime/.env"; [[ $(grep '^REPOMAP_RUNTIME_HOME_HASH=' "$W1_HOME/runtime/.env") == "REPOMAP_RUNTIME_HOME_HASH=$W1_HASH" ]] && print W1_ENV_HASH_OK
```

Expect `1` and `W1_ENV_HASH_OK`. If it prints `0`, the runtime predates the
recorded hash. Note that in the evidence and continue only because 1.4
matched. **STOP** on any other result.

**1.7 Protect the rollback image.** This is the only change before phase 4.

```zsh
W1_OLD_IMAGE=$(docker inspect --format '{{.Image}}' "repomap-server-$W1_HASH") && docker image tag "$W1_OLD_IMAGE" "repomap-runtime-$W1_HASH:w1-rollback" && docker inspect --format '{{.Name}} {{.Image}} {{.HostConfig.RestartPolicy.Name}}' "repomap-postgres-$W1_HASH" "repomap-server-$W1_HASH" "repomap-$W1_HASH-coordinator-1" | tee "$W1_EVIDENCE/container-images-before.txt"
```

Expect three lines, each with an image ID and `unless-stopped`. The server
and coordinator image IDs equal `W1_OLD_IMAGE`.

**1.8 Predecessor.**

```zsh
{ git -C "$W1_PRED_SRC" rev-parse HEAD; GIT_OPTIONAL_LOCKS=0 git -C "$W1_PRED_SRC" status --porcelain | wc -l | tr -d ' '; git -C "$W1_PRED_SRC" tag -l 'v0.0.*' | wc -l | tr -d ' '; "$W1_OLD_PY" -c 'import sys; print(sys.version.split()[0])'; env PYTHONPATH="$W1_PRED_SRC/src/main/python" "$W1_OLD_PY" -c 'import repomap_kg; print(repomap_kg.__file__)'; } | tee "$W1_EVIDENCE/predecessor.txt"
```

Expect:
- the 40-hex commit;
- `0`, meaning the checkout is clean;
- the release-tag count (`0` on 2026-12-13, which means lineage is
  unverified; see U5);
- the interpreter version;
- a module path inside `W1_PRED_SRC`.

**STOP** if the checkout is dirty or the module loads from anywhere else.
In this deployment, the **previous artifact** for rollback is this commit,
run by this interpreter through the incumbent registration. It is not an
archived wheel.

**1.9 Registration.**

```zsh
{ git -C "$W1_CENTRAL" rev-parse HEAD; GIT_OPTIONAL_LOCKS=0 git -C "$W1_CENTRAL" status --porcelain | wc -l | tr -d ' '; awk '/^\[mcp_servers\.repomap(\.env)?\]$/{p=1; print; next} /^\[/{p=0} p' "$W1_PROJECTION"; } | tee "$W1_EVIDENCE/registration-before.txt" && print -rl -- "${W1_OLD_CMD[@]}" "${W1_OLD_ENV[@]}"
```

Expect the commit, `0`, then the compiled `repomap` command, arguments and
environment. The last lines must match them exactly. **STOP** on any
difference: correct 0.4.

**1.10 Space** (U8).

```zsh
df -h "$W1_HOME" "$W1_EVIDENCE" && docker exec "repomap-postgres-$W1_HASH" du -sh /var/lib/postgresql/data
```

**STOP** unless the home's file system has at least twice the data
directory's size free.

## Phase 2: stage the candidate (no live change)

**2.1 Input digests.**

```zsh
[[ $(shasum -a 256 -- "$W1_WHEEL" | cut -c1-64) == "$W1_WHEEL_SHA256" && $(shasum -a 256 -- "$W1_TE_WHEEL" | cut -c1-64) == "$W1_TE_SHA256" ]] && print W1_WHEELS_OK
```

Expect `W1_WHEELS_OK`. **STOP** otherwise.

**2.2 Interpreter.**

```zsh
"$W1_PY" -I -c 'import sys; assert sys.version_info >= (3, 12), sys.version; print(sys.version.split()[0])'
```

Expect 3.12 or newer.

**2.3 Fresh venv.**

```zsh
[[ ! -e $W1_VENV ]] && "$W1_PY" -m venv "$W1_VENV" && print W1_VENV_CREATED
```

Expect `W1_VENV_CREATED`. **STOP** if the path exists.

**2.4 Offline install.**

```zsh
"$W1_VENV/bin/python" -I -m pip install --no-index --no-deps --disable-pip-version-check "$W1_TE_WHEEL" "$W1_WHEEL"
```

Expect `Successfully installed` for `common-lore-index` 0.1.0 and
`typing-extensions` 4.16.0. **STOP** on any error or download attempt.

**2.5 Installed set.**

```zsh
"$W1_VENV/bin/python" -I -m pip list --format=freeze --disable-pip-version-check | tee "$W1_EVIDENCE/venv-freeze.txt"
```

Expect exactly `common-lore-index==0.1.0`, `pip==<bundled>` and
`typing_extensions==4.16.0`.

**2.6 Version and ownership.**

```zsh
"$W1_VENV/bin/cloe" --version && "$W1_VENV/bin/cloe" identity --installation-check --json | tee "$W1_EVIDENCE/ownership.json"
```

Expect a version line ending in `0.1.0`, then JSON with
`"state": "single-owner"`.

**2.7 Module origin.**

```zsh
"$W1_VENV/bin/python" -I -c 'import common_lore_index as m, importlib.util as u, sys; print(m.__file__.startswith(sys.prefix), u.find_spec("repomap_kg"))'
```

Expect `True None`.

**2.8 Filename plan.**

```zsh
"$W1_VENV/bin/cloe" ops config-migration-plan --cloe-home "$W1_HOME" --json | tee "$W1_EVIDENCE/migration-plan.json"
```

Expect exit 0, `"filename_conversion_ready": true`, `"writes_performed": 0`,
and exactly one proposed rename: `repomap.rpl.toml` to
`repomap.local.cloe.toml`. **STOP** on any refusal.

**2.9 Apply dry run.**

```zsh
"$W1_VENV/bin/cloe" ops config-migration-apply --cloe-home "$W1_HOME" --dry-run --json | tee "$W1_EVIDENCE/migration-apply-dry-run.json" && diff "$W1_EVIDENCE/home-entries.txt" =(ls -A -- "$W1_HOME") && print W1_HOME_UNCHANGED
```

Expect `"result": "would-apply"`, `"writes_performed": 0`, `"refusals": []`
and `W1_HOME_UNCHANGED`.

**2.10 Reviewed launcher and adapter** (U1). First a static check, then an
adapter check that needs no secret.

```zsh
grep -nE 'repomap_kg|REPOMAP_PSQL_COMMAND|REPOMAP_PG_(HOST|PORT|USER|DATABASE)|PYTHONPATH|--repo-map-home|resolve\(' "$W1_LAUNCHER" "$W1_ADAPTER"; print -r -- "grep=$?"
```

Every match must be either an entry in the launcher's removal list
(contract item 5) or a `resolve(` call that does not touch the home path. Any
other match means **STOP**. `grep=1` means nothing matched.

```zsh
[[ ${W1_ADAPTER:t} == psql ]] && env -i HOME="$HOME" PATH="$PATH" ${DOCKER_HOST:+DOCKER_HOST=$DOCKER_HOST} PGPASSWORD=unused "$W1_ADAPTER" --version
```

Expect `psql (PostgreSQL) 16.…`, printed from inside
`repomap-postgres-<hash>`. **STOP** otherwise. Do not open the attended
window without a working adapter.

## Phase 3: baseline readback through the incumbent

**3.1 Transcript.** The incumbent launcher reads its own credential.

```zsh
w1_rpc repomap | env "${W1_OLD_ENV[@]}" "${W1_OLD_CMD[@]}" > "$W1_EVIDENCE/before.jsonl" 2> "$W1_EVIDENCE/before.stderr"; print -r -- "exit=$?"
```

Expect `exit=0` within a minute. **STOP** if it hangs: press Ctrl-C and
inspect `before.stderr`.

**3.2 Summary.**

```zsh
w1_sum "$W1_EVIDENCE/before.jsonl" | tee "$W1_EVIDENCE/before.summary.json"
```

Expect:
- `id1`: the predecessor's server name and version;
- `id2`: prefixes `["repomap"]`;
- `id3`: the visible graph count, with `graph_errors` 0.

`id4` takes one of two forms:
- rows with `graph_errors` 0, meaning the incumbent's database reads work;
- `tool_error: true`, or `graph_errors` greater than 0.

The second form is expected when 1.5 printed `0` (U6). Record which form
you saw. **STOP** if `id1`, `id2` or `id3` is missing.

## Phase 4: quiesce and back up (attended window opens)

**4.1 Close every MCP client** that uses the registration: Codex, Claude,
Antigravity and Muse sessions. Then check, from your own terminal (a
sandboxed shell cannot see other users' processes):

```zsh
pgrep -fl 'repomap_kg|repomap_mcp_entrypoint|common_lore_index'; print -r -- "pgrep=$?"
```

Expect only `pgrep=1`. **STOP** while any process is listed.

**4.2 Coordinator idle.**

```zsh
docker top "repomap-$W1_HASH-coordinator-1" -o pid,etime,args
```

Expect only the `ops coordinator-serve` process and its init. If a refresh
or worker process is listed, wait for it to finish and repeat this step.

**4.3 Stop the Server role.** Stop only these two containers; `postgres`
keeps running. An explicitly stopped container stays stopped across a Docker
restart.

```zsh
docker stop --time 60 "repomap-server-$W1_HASH" "repomap-$W1_HASH-coordinator-1" && docker ps --filter "label=org.repomap.home_hash=$W1_HASH" --format '{{.Names}} {{.Label "org.repomap.component"}}'
```

Expect the two names, then one line for the `postgres` component. **STOP**
if anything else is running. If you need to abandon from here, go to 8.5.

**4.4 Backup plan** (predecessor CLI).

```zsh
env PYTHONPATH="$W1_PRED_SRC/src/main/python" "$W1_OLD_PY" -m repomap_kg local db dump-all --repo-map-home "$W1_HOME" --reason w1-pre-conversion --dry-run --json | tee "$W1_EVIDENCE/dump-all-dry-run.json"
```

Expect exit 0, the configured databases listed, and no files created.

**4.5 Backup.**

```zsh
env PYTHONPATH="$W1_PRED_SRC/src/main/python" "$W1_OLD_PY" -m repomap_kg local db dump-all --repo-map-home "$W1_HOME" --reason w1-pre-conversion --json | tee "$W1_EVIDENCE/dump-all.json"
```

Expect a successful result with the new backup identifiers. Copy them into
the session:

```zsh
typeset -ga W1_BACKUPS=('<backup id or manifest path from 4.5>')
```

**4.6 Verify each backup.**

```zsh
for b in "${W1_BACKUPS[@]}"; do env PYTHONPATH="$W1_PRED_SRC/src/main/python" "$W1_OLD_PY" -m repomap_kg local db backup-inspect --repo-map-home "$W1_HOME" "$b" --json || { print -u2 -r -- "W1 STOP: $b"; break; }; done | tee "$W1_EVIDENCE/backup-inspect.json"
```

Expect every inspection to pass, with no `W1 STOP` line. **STOP** and go to
8.5 on any failure.

**4.7 Home listing after the backup.** `dump-all` writes under
`<home>/backups`, so the 1.1 listing no longer describes the home. Record
the listing that rollback must restore:

```zsh
ls -A -- "$W1_HOME" | tee "$W1_EVIDENCE/home-entries-pre-convert.txt" && diff "$W1_EVIDENCE/home-entries.txt" "$W1_EVIDENCE/home-entries-pre-convert.txt"
```

Expect the 1.1 entries plus `backups`. If `backups` already existed at
1.1, expect no difference. **STOP** on any other new or missing entry.

## Phase 5: convert the home's configuration

**5.1 Apply.**

```zsh
"$W1_VENV/bin/cloe" ops config-migration-apply --cloe-home "$W1_HOME" --yes --json | tee "$W1_EVIDENCE/migration-apply.json"
```

Expect `"result": "applied"`, `"rollback_available": true`,
`"finalize_pending": true` and `"refusals": []`. **STOP** and go to 8.3 on
anything else; rollback also recovers an interrupted apply.

**5.2 Same bytes under the new name.**

```zsh
ls -A -- "$W1_HOME" && [[ $(shasum -a 256 -- "$W1_HOME/repomap.local.cloe.toml" | cut -c1-64) == $(<"$W1_EVIDENCE/config-before.sha256") ]] && stat -f '%Sp links=%l' -- "$W1_HOME/repomap.local.cloe.toml"
```

Expect `.cloe-config-migration`, `backups`, `logs`,
`repomap.local.cloe.toml`, `runtime` and `status`, then
`-rw------- links=1`.

**5.3 Configuration check.** Do not add `--check-db` here. This shell has
neither the container adapter nor the read credential, so the check would
try a host `psql` against the in-network host name `postgres` and report a
database failure. Phase 7 proves database access through the reviewed
launcher.

```zsh
"$W1_VENV/bin/cloe" ops config-check --cloe-home "$W1_HOME" --json | tee "$W1_EVIDENCE/config-check.json" | w1_key graph_counts
```

Expect exit 0, and a total that matches the configured graph count recorded
before conversion (nine on 2026-12-13).

**5.4 Same runtime identity.**

```zsh
"$W1_VENV/bin/cloe" local status --cloe-home "$W1_HOME" --json | tee "$W1_EVIDENCE/local-status.json" | w1_key home_hash
```

Expect `"<W1_HASH>"`, the same value as in 1.3. **STOP** and go to 8.3
otherwise.

## Phase 6: switch the client registration (U1)

**6.1 The reviewed change is present.**

```zsh
git -C "$W1_CENTRAL" log -1 --format='%H %s'
```

Expect the reviewed launcher commit. **STOP** and go to 8.3 if it is absent.

**6.2 Recompile** each enabled client's MCP configuration with the site
commands named in U1. Then inspect the Codex projection:

```zsh
awk '/^\[mcp_servers\.repomap(\.env)?\]$/{p=1; print; next} /^\[/{p=0} p' "$W1_PROJECTION" | tee "$W1_EVIDENCE/registration-after.txt"
```

Expect the reviewed launcher, `--cloe-home` or `CLOE_HOME` with the `W1_HOME`
spelling, and no `PYTHONPATH`, `REPOMAP_*` or `--repo-map-home`.

**6.3 New registration in the session.** Copy it from 6.2:

```zsh
typeset -ga W1_NEW_CMD=('<registered command>' '<registered arguments>') W1_NEW_ENV=('<registered NAME=value entries, if any>')
```

## Phase 7: installed MCP readback (the W1 proof)

**7.1 Transcript.**

```zsh
w1_rpc cloe | env "${W1_NEW_ENV[@]}" "${W1_NEW_CMD[@]}" > "$W1_EVIDENCE/after.jsonl" 2> "$W1_EVIDENCE/after.stderr"; print -r -- "exit=$?"
```

Expect `exit=0`.

**7.2 Summary.**

```zsh
w1_sum "$W1_EVIDENCE/after.jsonl" | tee "$W1_EVIDENCE/after.summary.json"
```

Expect:
- `id1`: `common-lore-index` version `0.1.0`;
- `id2`: prefixes `["cloe"]`;
- `id3`: the same `graph_count` and `graph_ids` as the baseline;
- `id4`: no `tool_error`, `graph_errors` 0, and every row's final flag
  (`db_checked`) `true`. Each published graph shows a latest run.

**STOP** and go to 8.1 on any failure. A storage schema error answers U5:
the schema is not current for v0.1.0.

**7.3 Compare with the baseline.**

```zsh
diff =(w1_key id3 < "$W1_EVIDENCE/before.summary.json") =(w1_key id3 < "$W1_EVIDENCE/after.summary.json") && print W1_SAME_GRAPHS; diff =(w1_key rows < "$W1_EVIDENCE/before.summary.json") =(w1_key rows < "$W1_EVIDENCE/after.summary.json") && print W1_SAME_RUNS
```

Expect `W1_SAME_GRAPHS`: the whole `id3` (graph-list) record is identical. If
baseline `id4` had rows, also expect
`W1_SAME_RUNS`. A difference only in timestamp formatting must be recorded
and explained; any other difference in run IDs, statuses or counts means
**STOP** and go to 8.1. If baseline `id4` was a tool error, the row diff is
expected to differ. `after.summary.json` then becomes the run reference for
any later reconversion.

**7.4 Useful read** (U9). Use the
[readback workflow](skills/repomap-mcp-readback/SKILL.md) with a known
symbol.

```zsh
typeset -g W1_Q_GRAPH='<visible graph id>' W1_Q_TERM='<known symbol>'
```

```zsh
"$W1_PY" -I -c 'import json, sys; print(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "w1-proof", "version": "1"}}})); print(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})); print(json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "cloe_search_nodes", "arguments": {"graph_id": sys.argv[1], "query": sys.argv[2], "limit": 5}}}))' "$W1_Q_GRAPH" "$W1_Q_TERM" | env "${W1_NEW_ENV[@]}" "${W1_NEW_CMD[@]}" 2>/dev/null | "$W1_PY" -I -c 'import json, sys; r = [json.loads(l) for l in sys.stdin if l.strip()][-1]["result"]; s = r.get("structuredContent") or {}; print("isError=%s result_count=%s" % (r.get("isError", False), s.get("result_count")))' | tee "$W1_EVIDENCE/useful-read.txt"
```

Expect `isError=False result_count=<1 or more>`.

**7.5 A real client.** Start one client, for example Codex, and follow the
[smoke-test checklist](skills/repomap-mcp-smoke-test/SKILL.md) using the
`cloe_*` names:
1. list the graphs;
2. read refresh status;
3. repeat the 7.4 search.

Write the client name, the tool names seen and the counts into
`$W1_EVIDENCE/client-smoke.txt`, without graph IDs. Expect the same counts as
7.2 and 7.4.

**7.6 Process origin.** Run this while that client is open:

```zsh
ps -ww -o pid=,command= -p "$(pgrep -f 'common_lore_index' | head -1)" | tee "$W1_EVIDENCE/process.txt"
```

Expect a command starting with `$W1_VENV/bin/`, running `common_lore_index`
with the `W1_HOME` spelling. **STOP** if `repomap_kg` appears or the
interpreter is outside the venv. Do not use `ps -E`: it would print the
credential.

## Phase 8: rollback proof

**8.1 Close every client** and repeat 4.1. Expect `pgrep=1`.

**8.2 Restore the registration.** Revert the reviewed site commit and
recompile with the U1 commands. Then:

```zsh
diff =(sed -n '3,$p' "$W1_EVIDENCE/registration-before.txt") =(awk '/^\[mcp_servers\.repomap(\.env)?\]$/{p=1; print; next} /^\[/{p=0} p' "$W1_PROJECTION") && print W1_REGISTRATION_RESTORED
```

Expect `W1_REGISTRATION_RESTORED`.

**8.3 Roll back the configuration.**

```zsh
"$W1_VENV/bin/cloe" ops config-migration-rollback --cloe-home "$W1_HOME" --yes --json | tee "$W1_EVIDENCE/migration-rollback.json"
```

Expect `"result": "rolled-back"`. For an interrupted apply, the result may
instead be `nothing-to-recover`. **STOP** on `config-migration-drift`. Keep
the journal, and recover by hand using the
[recovery examples](cloe-config-compatibility.md#recovery-examples).

```zsh
diff "$W1_EVIDENCE/home-entries-pre-convert.txt" =(ls -A -- "$W1_HOME") && [[ $(shasum -a 256 -- "$W1_HOME/repomap.rpl.toml" | cut -c1-64) == $(<"$W1_EVIDENCE/config-before.sha256") ]] && diff "$W1_EVIDENCE/config-before.stat" =(stat -f '%Sp links=%l' -- "$W1_HOME/repomap.rpl.toml") && print W1_CONFIG_RESTORED
```

Expect `W1_CONFIG_RESTORED`.

**8.4 Incumbent readback after rollback.**

```zsh
w1_rpc repomap | env "${W1_OLD_ENV[@]}" "${W1_OLD_CMD[@]}" > "$W1_EVIDENCE/rollback.jsonl" 2> "$W1_EVIDENCE/rollback.stderr"; print -r -- "exit=$?"
```

```zsh
w1_sum "$W1_EVIDENCE/rollback.jsonl" > "$W1_EVIDENCE/rollback.summary.json" && diff =(grep -v '"error_digest"' "$W1_EVIDENCE/before.summary.json") =(grep -v '"error_digest"' "$W1_EVIDENCE/rollback.summary.json") && print W1_ROLLBACK_MATCHES_BASELINE; diff =(w1_key error_digest < "$W1_EVIDENCE/before.summary.json") =(w1_key error_digest < "$W1_EVIDENCE/rollback.summary.json") && print W1_SAME_ERROR_TEXT
```

Expect `exit=0`, then `W1_ROLLBACK_MATCHES_BASELINE`. Error digests are
left out of that comparison, so a baseline refresh-status failure must
recur in the same form: a `tool_error` or the same `graph_errors` count,
with identical rows. `W1_SAME_ERROR_TEXT` is informational. When the
baseline had no error it always prints. If it does not print, compare
`before.jsonl` and `rollback.jsonl` by hand. Accept the result only when
the error class is the same and only details such as timestamps or process
IDs differ, and record that. **STOP** if `W1_ROLLBACK_MATCHES_BASELINE`
does not print.

**8.5 Restart the Server role.** Use `docker start`, not compose. This keeps
the existing containers, image and mounts.

```zsh
docker start "repomap-$W1_HASH-coordinator-1" "repomap-server-$W1_HASH" && [[ $(docker inspect --format '{{.Image}}' "repomap-server-$W1_HASH") == "$W1_OLD_IMAGE" ]] && print W1_SAME_IMAGE
```

```zsh
docker ps --filter "label=org.repomap.home_hash=$W1_HASH" --format '{{.Names}} {{.Status}}'
```

Expect `W1_SAME_IMAGE`. Within about two minutes, all three running
containers should report `(healthy)`; repeat the second command until they
do. If one stays unhealthy, inspect `docker logs --tail 50 <name>`. The
escalation path is the predecessor CLI's `local db restore-all` from the 4.5
backup, following the
[database lifecycle guide](../../README.md#database-lifecycle). Treat that as
a separate, attended recovery.

**8.6 Choose the end state.**
- **Stay on the incumbent:** reopen the clients and go to phase 9.
- **Return to the candidate:**
  1. Repeat 4.1–4.3.
  2. Repeat 4.4–4.7. The Server role ran in 8.5 and may have published, so
     take a new backup.
  3. Repeat 5.1–5.4.
  4. Reapply the reviewed registration by reverting the revert, then
     recompile.
  5. Repeat 7.1–7.6.

  Leave `http` and `coordinator` stopped until U2 is decided.

The window closes here.

## Phase 9: evidence record

**9.1 Manifest.**

```zsh
chmod -R go-rwx "$W1_EVIDENCE" && (cd "$W1_EVIDENCE" && shasum -a 256 -- *(.) > MANIFEST.sha256) && shasum -a 256 -- "$W1_EVIDENCE/MANIFEST.sha256" | cut -c1-64
```

Expect one 64-hex digest. Keep the directory private and never commit it.

**9.2 Public ledger line.** Updating the W1 row is a separate reviewed change.
This procedure proves the owned deployment for the MCP role only. Until U2
is decided and its conversion is proven, the Server role (`http`,
`coordinator`) stays on the predecessor image. The ledger line must
therefore leave the W1 row open for the Server role rather than close it.
Use counts and digests only:

```text
W1 owned deployment, MCP role only (<date>): wheel sha256 <64-hex>; readback
role repomap_read_status; installed MCP readback
common-lore-index 0.1.0, <n> cloe_* tools, <g> graphs, 0 graph errors,
useful read <k> hits; real client <name> smoke passed; rollback restored the
legacy configuration bytes, incumbent readback equal to baseline
(<works | pre-existing database-read failure>), Server role healthy on the
prior image; end state <incumbent | candidate, Server role stopped pending U2>;
evidence manifest sha256 <64-hex> (private custody). Server role conversion
open (U2); W1 remains open.
```

## Where to go on a STOP

| Stopped in | Live state | Recovery |
|---|---|---|
| Phases 0–3 | Unchanged, apart from the 1.7 image tag | Fix the cause and restart at the failed step. |
| 4.1–4.2 | Clients closed | Reopen the clients. |
| 4.3–4.7 | Server role stopped | 8.5, then reopen the clients. |
| Phase 5 | Configuration converted or partly converted | 8.3, 8.5, then reopen the clients. |
| Phases 6–7 | Registration switched | 8.1–8.5. |
| Phase 8 | Partly restored | Finish the remaining phase 8 steps in order. |
