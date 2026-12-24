# W2 matched successor held-out run (custodian runbook)

This runbook takes the custodian through run-order steps 1 to 9 of
[the W2 successor build spec](../specs/cloe-w2-successor-build-v1.md#run-order)
with the custodian CLI `tools/retrieval_evaluation_w2_custody_main.py`
(W2-BUILD-12). The prompter runs every step as custodian; the maintainer
approves between steps. Step F (feasibility), step 0 (freeze) and step 0b
(generated rehearsal, `src/test/int/python/tools/retrieval_evaluation_w2_custody_main.int.test.py`)
come first. Attempt 2 (the [W2 rerun](../specs/cloe-w2-rerun-v1.md), ADR 0241)
adds step 4b (`cells`), the iteration loop and step RD. It uses the steps
below as amended by "Attempt 2" further down; read that section before
starting attempt 2. Attempt 3 (the [W2 supplement](../specs/cloe-w2-supplement-v1.md),
ADR 0242) adds the supplement steps S1 to S6, the pin commits P1 and P2, and
custody record v3; see "Attempt 3 (W2 supplement)".

For step 0b, prefer the host diagnostic form of the rehearsal over the
`tools/run_tests.py --suite int` form. Outside an admitted test run the
rehearsal's role image is the local pinned `SDK_IMAGE` with no extra mount, so
the shipped rank recipe is what the maintainer approves. Under `--suite int`
the role instead borrows the test sandbox's `/usr/bin` read-only for `git`, a
test-only departure recorded in the spec ("SDK image (W2-BUILD-12)").

## Custody rule

Case texts never reach implementation agents. Nothing under the private root
below, no input file, no projected source and no store leaves the custodian.
The only things that leave are the lines the CLI prints. Each is one JSON
object of digests and aggregates, with no path and no case content, and they
go only to the maintainer. A refusal prints one line,
`retrieval_evaluation_w2_custody_main refused: <code>`, and every refusal
keeps its evidence: never delete a root or database to retry a step, except
where a recovery below says so.

## Prerequisites

- **Checkout.** A clean checkout of the frozen candidate commit. Every step
  records the commit, the tree and the `matched_closure` digest, and refuses
  a dirty checkout.
- **Host.** A native arm64 Docker engine and a host `psql` client: the
  database census at step 8 and the database preparation below run `psql` on
  the host.
- **Interpreter.** The repository's virtual environment Python, with the
  `psycopg` extra installed, because steps 3, 4 and 6 reach PostgreSQL through
  `psycopg`.
- **Rank role image (SDK).** A local arm64 image with `/usr/local/bin/python3`,
  `psycopg` (the role reads PostgreSQL through `psycopg`; leave
  `CLOE_STORAGE_READBACK_DRIVER` unset) and `/usr/bin/git` (the native
  baseline runs `git grep`). The pinned one is the integration sandbox
  image `SDK_IMAGE` in `tools/offline_qualification_values.py`
  (`sha256:575e0004…`). It is built and cached from
  `tools/test_sandbox/Dockerfile` by any `tools/run_tests.py --suite int` run
  on this host. Confirm it with
  `docker image inspect <id> --format '{{.Id}} {{.Architecture}}'`; the output
  must be the same ID and `arm64`. On a classic image store, `.Id` is the
  configuration digest, so always pass the inspected `.Id`, never a tag.
- **PostgreSQL image.** The image the database container runs, for example
  `postgres:16-alpine@sha256:e013e867e712fec275706a6c51c966f0bb0c93cfa8f51000f85a15f9865a28cb`.
  Resolve it to its local `.Id` the same way.
- **Anchor guard.** The custodian's own anchor-guard check, wrapped as one
  absolute executable that takes `before|after` and `rank|grade` as its two
  arguments and exits 0 when the custody anchors are intact. This checkout
  does not define it. The CLI runs it with a minimal environment, discards its
  output, and allows 300 seconds.

## Shell setup

Use resolved absolute paths only. A root must not sit under a linked prefix
(macOS `/tmp` and `/var`), and must not contain `,`, `:` or a newline. Every
root must sit outside the checkout, and no root may contain another.

```sh
CK=/resolved/clean/checkout          # frozen candidate
PY=/resolved/repository/venv/bin/python
W=/resolved/private/w2-custody       # private, outside the checkout
mkdir -p "$W" && cd "$W" && umask 077
mkdir -p in out approvals printed
custody() {
  env -u PYTHONOPTIMIZE PYTHONPATH="$CK/tools:$CK/src/main/python" \
    "$PY" -B "$CK/tools/retrieval_evaluation_w2_custody_main.py" "$@"
}
PSQL=$(realpath "$(command -v psql)")   # the CLI refuses a linked path
DOCKER=/resolved/real/docker            # see "Host form" below
"$DOCKER" version --format '{{.Client.Version}}'   # must print a version
SDK_REF='sha256:575e0004d8be9a5a8fa73e3301d1e7033280208b9020c1a3155b5d4866598c42'   # SDK_IMAGE
POSTGRES_IMAGE='postgres:16-alpine@sha256:e013e867e712fec275706a6c51c966f0bb0c93cfa8f51000f85a15f9865a28cb'
SDK_ID=$(docker image inspect "$SDK_REF" --format '{{.Id}}')
POSTGRES_ID=$(docker image inspect "$POSTGRES_IMAGE" --format '{{.Id}}')
docker image inspect "$SDK_ID" "$POSTGRES_ID" --format '{{.Id}} {{.Architecture}}'   # both must say arm64
```

`SDK_REF` must equal `SDK_IMAGE` in `tools/offline_qualification_values.py`
of the frozen candidate.

**Host form.** Every `custody` call runs the virtual environment's Python
with `-B`, `PYTHONPATH` set to exactly `$CK/tools:$CK/src/main/python`, and
`PYTHONOPTIMIZE` unset, as the function above does. Run it from `$W`, never
from inside the checkout. Every `--psql` and `--docker` path must be
absolute, free of links, and a regular executable file (`w2_custody:psql`,
`w2_custody:docker`):

- **psql.** Pass `"$PSQL"`, the resolved path. A package manager's linked
  `psql` (for example a Nix profile link) is refused as given.
- **docker.** `"$DOCKER"` must be a real docker CLI binary that still runs
  when called by its resolved path. Some engines install `docker` as a link
  to a multi-call binary that chooses its tool by the name it was called by.
  OrbStack's `xbin/docker -> docker-tools` is one: called by the resolved
  path it exits with `unsupported argv0 "docker-tools"`. On such a host, use
  a standalone docker CLI. If none is available, use a two-line wrapper
  script in a private mode-0700 directory outside the checkout
  (`#!/bin/sh` and `exec /usr/local/bin/docker "$@"`); that is how the
  rehearsal runs. Check it with `"$DOCKER" version` before step 1.

The CLI refuses an optimized interpreter, bytecode writing, a working
directory inside the checkout, or a product imported from anywhere other than
`$CK/src/main/python` (`w2_custody:{interpreter,cwd,import_root}`).

Put the custodian's inputs in `$W/in`: the pending ledger, inventory, history,
screen inputs, the body root, the council disposition, the label map, the
calibration document, the member journals, the dispatch run records and the
prompter review.

## Approval records

The custodian writes one approval record per approved step into
`$W/approvals/<step>.json`. The CLI never writes one. Each record is strict
JSON:

```json
{"schema": "cloe-w2-custody-approval-v1", "step": "<step>",
 "approved": {"<field>": "sha256:<64 hex>"}}
```

The `approved` keys must be exactly that step's fields:

| Step | Approved fields | Consumed by |
|---|---|---|
| `intake` | `pair_ledger_sha256`, `source_attestation_sha256` | `select`, `seal` |
| `select` | `selection_sha256`, `catalog_sha256` | `setup`, `witness`, `cells`, `seal` |
| `setup` | `setup_record_sha256`, `destinations_sha256` | `witness`, `cells`, `seal`, `admit` |
| `witness` | `exposure_sha256`, `witness_evidence_sha256` | `cells`, `seal` |
| `cells` | `cell_feasibility_sha256`, `cell_exclusions_sha256` | `infeasible`: the next iteration's `select`; `feasible`: `seal` (attempt 2) |
| `seal` | `binding_sha256` | `admit`, `grant`, `release` |
| `admit` | `admission_sha256`, `setup_cost_sha256`, `stale_controls_sha256` | `grant`, `release` |
| `grant` | `grant_sha256` | `rank` |
| `rank` | `grant_sha256`, `rank_exit_sha256` | `release` |
| `release` | `release_sha256`, `teardown_sha256`, `setup_cost_sha256`, `stale_controls_sha256` | `grade` |
| `grade` | `grade_exit_sha256`, `scorecard_sha256` | the maintainer's acceptance |

From step 3 on, a step prints exactly the digests its approval names, so the
maintainer approves the printed line. `cells` is the exception: it also
prints `iteration`, `verdict` and the census, and its approval names only
the two digests. Pass a step exactly the approvals the "Consumed by" column
lists for it, each with `--approval`. `select` at iteration k > 1 takes
`intake` and iteration k-1's `cells`. In attempt 2, `seal` takes `intake` and
the final iteration's `select`, `setup`, `witness` and `cells`. A missing,
extra, malformed or mismatching record refuses (`w2_approval:{missing,
unexpected,encoding,step,digests}`). `diagnose` (step RD) is read-only and has
no row.

## Preparation: database

Start one PostgreSQL container carrying the database label. It must listen on
the same port it publishes, so the setup's stores reach it at
`127.0.0.1:$PGPORT` from the host and from the rank role, which shares its
network:

```sh
PGPORT=55471
printf '%s\n' "<generated password>" > "$W/pg-password"   # mode 0600 under umask 077
export POSTGRES_PASSWORD="$(head -n1 "$W/pg-password")"
docker run -d --platform linux/arm64 --name w2-custody-db \
  --label org.common-lore-index.phase=rc010-w2-owned-sealed-database \
  -e POSTGRES_PASSWORD -p "127.0.0.1:$PGPORT:$PGPORT" "$POSTGRES_IMAGE" postgres -p "$PGPORT"
unset POSTGRES_PASSWORD
DB=$(docker inspect --format '{{.Id}}' w2-custody-db)
PG="--pg-host 127.0.0.1 --pg-port $PGPORT --pg-user postgres --pg-password-file $W/pg-password --psql $PSQL"
for name in setup_graph_gen1 setup_lexical_gen1 setup_graph_gen2 setup_lexical_gen2 \
            control_graph_gen1 control_lexical_gen1 control_graph_gen2 control_lexical_gen2; do
  PGPASSWORD="$(head -n1 "$W/pg-password")" psql -X -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
    -c "CREATE DATABASE w2_$name"
done
```

The four `setup_*` databases serve step 3 and the four `control_*` databases
serve step 6. All eight must exist and be empty.

## Steps

### Step 1: intake and attestation

```sh
custody intake --pending-ledger in/pending-ledger.json --inventory in/inventory.json \
  --history in/history.json --screen-inputs in/screen-inputs.json --body-root "$W/in/bodies" \
  --disposition in/disposition.json --label-map in/label-map.json \
  --attestation-output out/attestation.json --pair-ledger-output out/pair-ledger.json | tee printed/intake.json
```

The step refuses fewer than 12 eligible candidates before it writes anything
(`w2_custody:eligible_census`). It prints the pair count, basis census, status
counts, eligible and semantic-eligible counts, the tool digests and the
document digests. Compare them with the retained step-F aggregates. They must
be equal, or every difference must be explained by changed tool digests;
otherwise stop. The maintainer approves the aggregate; write
`approvals/intake.json`.

### Step 2: reduce, select, project and catalog

```sh
custody select --approval approvals/intake.json \
  --pending-ledger in/pending-ledger.json --pair-ledger out/pair-ledger.json \
  --disposition in/disposition.json --inventory in/inventory.json --history in/history.json \
  --allocation "$CK/docs/specs/cloe-v010-w2-matched-allocation-v1.json" \
  --criteria "$CK/docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json" \
  --overlap-output out/overlap.json --selection-output out/selection.json \
  --projection-output out/projection.json --source-root "$W/sources" \
  --catalog-output out/catalog.json --catalog-receipt-output out/catalog-receipt.json | tee printed/select.json
```

Use the allocation and criteria documents the binding pins (the step checks
their digests). Everything is recomputed and checked before the first write.
The first write is the projection into `$W/sources`; it is compared with its
receipt before any of the five output documents is written.
Write `approvals/select.json`. Keep `$W/sources` until step 6 has passed: the
stale controls rebuild stores from it.

### Step 3: setup

```sh
custody setup --approval approvals/select.json --source-root "$W/sources" \
  --projection out/projection.json --work-root "$W/work" $PG \
  --database graph_gen1=w2_setup_graph_gen1 --database lexical_gen1=w2_setup_lexical_gen1 \
  --database graph_gen2=w2_setup_graph_gen2 --database lexical_gen2=w2_setup_lexical_gen2 \
  --destinations-output out/destinations.json --setup-record-output out/setup-record.json \
  --setup-receipt-output out/setup-receipt.json | tee printed/setup.json
```

It prints `setup_record_sha256` and `destinations_sha256`. Write
`approvals/setup.json`.

### Step 4: view witness

```sh
custody witness --approval approvals/select.json --approval approvals/setup.json \
  --destinations out/destinations.json --setup-record out/setup-record.json --catalog out/catalog.json \
  --criteria "$CK/docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json" \
  --allocation "$CK/docs/specs/cloe-v010-w2-matched-allocation-v1.json" \
  --projection out/projection.json --work-root "$W/work" --source-root "$W/sources" --psql "$PSQL" \
  --exposure-output out/exposure.json --evidence-output out/evidence.json \
  --witness-receipt-output out/witness-receipt.json | tee printed/witness.json
```

It prints `exposure_sha256` and `witness_evidence_sha256`. Write
`approvals/witness.json`.

### Step RD: reach diagnosis (attempt 2, iteration 1 only)

Run order RD of [the W2 rerun spec](../specs/cloe-w2-rerun-v1.md) (ADR 0241
decision 4). Run it once, after step 4 of attempt 2's iteration 1 and before
`cells`. Name the attempt-1 held graph task or tasks with one `--task` each.
The command below uses the attempt-1 layout; in attempt 2, run it from
`$W/iter-1` (so `out/` is that iteration's) with
`--approval ../approvals/iter-1/<step>.json`, `--work-root "$W/iter-1/work"`
and `--report-output out/reach-diagnosis.json`.

```sh
custody diagnose --approval approvals/select.json --approval approvals/setup.json \
  --approval approvals/witness.json \
  --destinations out/destinations.json --setup-record out/setup-record.json --catalog out/catalog.json \
  --selection out/selection.json --projection out/projection.json --work-root "$W/work" \
  --psql "$PSQL" \
  --attempt-selection-sha256 <attempt-1 selection_sha256> \
  --attempt-projection-receipt-sha256 <attempt-1 source_projection_sha256> \
  --attempt-catalog-sha256 <attempt-1 catalog_sha256> \
  --task <task id> --report-output out/reach-diagnosis.json | tee printed/diagnose.json
```

- **Approvals.** The step takes exactly the `select`, `setup` and `witness`
  approvals of this iteration. It has no approval record of its own and is
  not a row of the approval table. The witness approval is checked for
  presence and shape only.
- **Attempt-1 digests.** Copy the three `--attempt-*` values from attempt 1's
  retained printed `select` line (`selection_sha256`,
  `source_projection_sha256` and `catalog_sha256`). Unless this iteration's
  selection, projection receipt and catalog have exactly those digests, the
  step refuses `w2_diagnose:cohort` before any store is read. Then no
  diagnosis is run, and attempt 1's graph rows are recorded `indeterminate`.
- **Other refusals.** The step refuses `w2_diagnose:task` for an unknown or
  repeated `--task`. It refuses `w2_approval:digests` for a document the
  approvals do not name, or a projection receipt that the approved setup
  record does not name.
- **Maintainer approval.** The maintainer approves the run by the R2.1
  digests before it starts.
- **What it reads and writes.** It reads the live setup only. It never seals,
  admits or ranks, and calls no search. Its only write is the report,
  `cloe-w2-reach-diagnosis-v1`, created with mode 0600.
- **What it prints.** One line: `reach_diagnosis_sha256` and a count per
  reachability class. The line names no task, path or text.

**Reading the report.** The report holds one row for each named task, each
arm and each positive gold (`gold_index`, in catalog order). Each row has
these fields:

- `class`, from `reach_route`. On a graph arm it reads as follows:
  - `path_absent` or `path_no_overlap`: the gold is absent from the graph's
    exposure;
  - `not_returnable`: the gold is present, but the arm cannot return it on
    `query_path`;
  - `match_null_lines` or `match_overlap`: a returnable match;
  - `lookup_refused`: the read failed.
- `query_path`, the path passed to `reach_route`. `not_applicable` means the
  arm has no query path for the route.
- `locations_at_path`, the count of scoped exposure locations at the gold's
  binding and path.
- `file_node`, on graph arms only. It is the file-node lookup (`node_locations`
  on the gold's file key, `evidence_role="all"`), read as follows:
  - `null_lines` or `covering_span`: the file node covers the gold;
  - `other_lines`: the file node has locations at the gold path, none
    covering. A whole-file gold (no gold lines) can never be
    `covering_span`, so it reads `other_lines` whenever its file-node
    locations all carry lines, even when `class` is a match. For such a
    gold, `other_lines` is not by itself an exposure gap;
  - `absent`: no file node, or none at the gold;
  - `refused`: the read failed, the destination changed, or the result was
    incomplete.

**What stays private.** The report and the printed line stay with the
custodian. Only the categorical disposition (`exposure_gap`,
`retrieval_miss` or `indeterminate`), with no task ID, leaves the custodian.
The later results docs phase records it.

### Step 5: seal

```sh
custody seal --approval approvals/intake.json --approval approvals/select.json \
  --approval approvals/setup.json --approval approvals/witness.json \
  --pending-ledger in/pending-ledger.json --pair-ledger out/pair-ledger.json \
  --disposition in/disposition.json --inventory in/inventory.json --history in/history.json \
  --overlap out/overlap.json --selection out/selection.json --projection out/projection.json \
  --allocation "$CK/docs/specs/cloe-v010-w2-matched-allocation-v1.json" \
  --criteria "$CK/docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json" \
  --label-map in/label-map.json --attestation out/attestation.json --calibration in/calibration.json \
  --catalog out/catalog.json --catalog-receipt out/catalog-receipt.json --destinations out/destinations.json \
  --setup-receipt out/setup-receipt.json --exposure out/exposure.json --witness-receipt out/witness-receipt.json \
  --member-journal <member>=in/<journal> ... --dispatch-run <role>=in/<run record> ... \
  --prompter-review in/prompter-review --prompter <prompter> --attempt-id <attempt> \
  --custody-root "$W/custody" | tee printed/seal.json
```

The custody root receives the eight bound documents as `<name>.json` and then
`binding.json`. In attempt 2 the seal binds ten (binding v3: also
`cell_feasibility` and `cell_exclusions`); use the attempt-2 seal command
below. The step prints only `binding_sha256`, which becomes the
external pin. Write `approvals/seal.json`. Case exposure closes here. The rank
must use the same `--attempt-id`; a different attempt needs a new seal.

### Step 6: admission, setup-cost receipt and stale controls

```sh
mkdir -m 700 "$W/request" "$W/rank-inputs"
custody admit --approval approvals/seal.json --approval approvals/setup.json \
  --setup-record out/setup-record.json --destinations out/destinations.json --projection out/projection.json \
  --custody-root "$W/custody" --work-root "$W/work" --source-root "$W/sources" \
  --request-root "$W/request" --inputs-root "$W/rank-inputs" --control-root "$W/control" \
  --attempt-id <attempt> $PG \
  --control-database graph_gen1=w2_control_graph_gen1 --control-database lexical_gen1=w2_control_lexical_gen1 \
  --control-database graph_gen2=w2_control_graph_gen2 --control-database lexical_gen2=w2_control_lexical_gen2 \
  --setup-cost-output out/setup-cost.json --stale-controls-output out/stale-controls.json | tee printed/admit.json
```

The request and inputs roots must be empty, mode 0700 and disjoint. The
control root must not exist yet. Every root is checked before the first
write. The native receipt directory `$W/work/rank-native-receipts` is created
only after the stale controls pass, just before the two outputs are written.
The step prints `admission_sha256`, `setup_cost_sha256` and
`stale_controls_sha256`.

Before approving, read any FTS `silent_acceptance` in the stale-control receipt
against "Weaker FTS fence" in the spec: the FTS control measures only the
publication fence, so it may be a false alarm relative to the product path. It
is not treated as a product defect without that reading. Write
`approvals/admit.json`.

### Step 7: grant, then rank

First check the role image. `grant` checks only that the image is a local
arm64 image with the given `.Id`; an image without `psycopg` or `git` would
fail every slot inside the role after the attempt is reserved, which uses up
the seal. Both commands must succeed:

```sh
docker run --rm --network none --entrypoint /usr/bin/git "$SDK_ID" --version
docker run --rm --network none --entrypoint /usr/local/bin/python3 "$SDK_ID" -c 'import psycopg'
```

```sh
mkdir -m 700 "$W/attempts" "$W/ledger" "$W/rank-exits"
custody grant --approval approvals/seal.json --approval approvals/admit.json \
  --inputs-root "$W/rank-inputs" --request-root "$W/request" --attempts-root "$W/attempts" \
  --ledger-root "$W/ledger" --work-root "$W/work" --setup-cost out/setup-cost.json \
  --stale-controls out/stale-controls.json --docker "$DOCKER" --sdk-image "$SDK_ID" \
  --postgres-image "$POSTGRES_ID" --database-container "$DB" --grant-serial <serial> \
  --grant-output out/grant-<serial>.json | tee printed/grant.json
```

`grant` mints nothing until the `admit` approval names the stale-control
receipt of this admission (prompter ruling (a)). The maintainer issues the
grant by writing `approvals/grant.json`, which names the printed
`grant_sha256`.

```sh
custody rank --approval approvals/grant.json --grant out/grant-<serial>.json \
  --inputs-root "$W/rank-inputs" --request-root "$W/request" --attempts-root "$W/attempts" \
  --ledger-root "$W/ledger" --work-root "$W/work" --exit-root "$W/rank-exits" \
  --docker "$DOCKER" --postgres-image "$POSTGRES_ID" --database-container "$DB" \
  --anchor-guard /resolved/anchor-guard | tee printed/rank.json
```

`rank` runs the anchor guard (`before rank`) before anything else, ranks once
in one supervised role (216 slots, 36 frames), and runs the guard again
(`after rank`). The after guard also runs when the rank refuses; if it
fails, the step refuses `w2_custody:anchor_guard_after` in place of the
rank's own code. The role runs the shipped live bootstrap
`tools/retrieval_evaluation_w2_rank_role_live.py` with
`--network container:<database>`, the checkout read-only and the work root
writable. The step prints `grant_sha256` and `rank_exit_sha256`. Write
`approvals/rank.json`.

### Step 8: teardown and grade release

First retire anything a refused step 6 left behind (see "Step 6 refusal"
below), then tear down, then verify. Remove the three roots and drop the eight
databases, using the same names the release then receives:

```sh
rm -rf "$W/work" "$W/control" "$W/request"
for name in setup_graph_gen1 setup_lexical_gen1 setup_graph_gen2 setup_lexical_gen2 \
            control_graph_gen1 control_lexical_gen1 control_graph_gen2 control_lexical_gen2; do
  PGPASSWORD="$(head -n1 "$W/pg-password")" psql -X -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
    -c "DROP DATABASE w2_$name"
done
PGPASSWORD="$(head -n1 "$W/pg-password")" psql -XAt -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
  -c "SELECT datname FROM pg_database WHERE datname LIKE 'w2\_%'"   # must print nothing
mkdir -m 700 "$W/release" "$W/grade"
custody release --approval approvals/seal.json --approval approvals/admit.json --approval approvals/rank.json \
  --custody-root "$W/custody" --inputs-root "$W/rank-inputs" --attempts-root "$W/attempts" \
  --release-root "$W/release" --grade-root "$W/grade" --rank-exit "$W/rank-exits/<attempt>.json" \
  --setup-cost out/setup-cost.json --stale-controls out/stale-controls.json --docker "$DOCKER" \
  $PG --census-database postgres \
  --removed-root "$W/work" --removed-root "$W/control" --removed-root "$W/request" \
  --dropped-database w2_setup_graph_gen1 --dropped-database w2_setup_lexical_gen1 \
  --dropped-database w2_setup_graph_gen2 --dropped-database w2_setup_lexical_gen2 \
  --dropped-database w2_control_graph_gen1 --dropped-database w2_control_lexical_gen1 \
  --dropped-database w2_control_graph_gen2 --dropped-database w2_control_lexical_gen2 | tee printed/release.json
```

`release` takes exactly three removed roots and eight dropped databases. It
checks them against the study-label census and its own `psql -XAt` census of
the database server, so `absent_databases` is observed rather than asserted.
The code cannot check that the names are the right ones; the maintainer's
approval does. The step prints `release_sha256`, `teardown_sha256`,
`setup_cost_sha256` and `stale_controls_sha256`; the last two must equal the
step 6 values. Write `approvals/release.json`.

After `release` succeeds, retire `$W/sources`; it is not a teardown root.
Keep the database container running until the maintainer has accepted step 9
(`approvals/grade.json`): the "Used grade root" recovery reruns `release`,
whose teardown census needs the server. Only then remove it
(`docker rm -f -v w2-custody-db`).

### Step 9: grade and scorecard

```sh
mkdir -m 700 "$W/grade-exits"
custody grade --approval approvals/release.json --custody-root "$W/custody" --inputs-root "$W/rank-inputs" \
  --attempts-root "$W/attempts" --release-root "$W/release" --grade-root "$W/grade" \
  --exit-root "$W/grade-exits" --docker "$DOCKER" --anchor-guard /resolved/anchor-guard \
  | tee printed/grade.json
```

The anchor guard runs (`before grade`), then the one-use grade role, the
launcher's read-back and the score, then the guard again (`after grade`),
also when the grade refuses. The
step prints `grade_exit_sha256` and `scorecard_sha256`. A separate docs phase
records the result, and the maintainer accepts the outcome by writing
`approvals/grade.json`.

## Attempt 2 (W2 rerun)

Attempt 2 follows the run order of [the W2 rerun
spec](../specs/cloe-w2-rerun-v1.md#run-order-attempt-2) under ADR 0241. It
uses the steps above, with the changes in this section. The attempt
identifier is `rc010-w2-heldout-2`. Attempt 1's retained custody root,
scorecard and printed lines are read only where a step below names them.

### Run order and approvers

| Step | What the custodian runs | Who approves |
|---|---|---|
| R0 | Nothing: W2-RERUN-1 to 6 are committed, W4 and W5 are re-pinned, and one new frozen candidate is named for W2, W4 and W5. | Maintainer |
| R0b | The generated rehearsal (host form below). It covers steps 1 to 9, step 4b with one exclusion iteration, the unfilled-slot stop, the iteration cap and `diagnose`. | Maintainer |
| R1 | Step 1 `intake`, same inputs. Its aggregates, `pair_ledger_sha256` and `source_attestation_sha256` must equal attempt 1's, or W2 stops. | Maintainer approves the aggregate (`approvals/intake.json`) |
| R2.k | `select --iteration k`. At k = 1, `selection_sha256`, `source_projection_sha256` and `catalog_sha256` must equal attempt 1's, or W2 stops. | Maintainer approves the selection digest (`approvals/iter-k/select.json`) |
| R3.k | Step 3 `setup` into iteration k's roots and databases. | Maintainer (`approvals/iter-k/setup.json`) |
| R4.k | Step 4 `witness`. | Maintainer (`approvals/iter-k/witness.json`) |
| RD | k = 1 only, after R4.1 and before R4b.1: step RD `diagnose`. | Maintainer approves the run by the R2.1 digests; only the disposition category leaves the custodian |
| R4b.k | Step 4b `cells`. `feasible`: go to R5. `infeasible` with k < 4: iteration recovery, then R2.k+1. `infeasible` at k = 4: W2 stops before the seal. | Maintainer (`approvals/iter-k/cells.json`) |
| R5 | The custodian attests `outcome_exposure`, then runs the attempt-2 `seal`. | Maintainer pins `binding_sha256` (`approvals/seal.json`) |
| R6 | Step 6 `admit`. | Maintainer (`approvals/admit.json`) |
| R7 | The custodian states the anchor guard's digest, then step 7 `grant` and `rank`. The guard runs before and after the rank. | Maintainer issues the grant (`approvals/grant.json`), then approves `approvals/rank.json` |
| R8 | Step 8 teardown and `release`. Every retired iteration's databases are already gone. | Maintainer approves the release digest (`approvals/release.json`) |
| R9 | Step 9 `grade`. The guard runs before and after the grade. | A separate docs phase records the result and RD's category; the maintainer accepts the outcome (`approvals/grade.json`) |

Case exposure closes at R5. After the seal, any exposure, or any change to a
tool or a document, stops W2 (ADR 0240).

**RD placement.** The prompter's W2-RERUN-5 assignment asked for RD "before
attempt 2's step 1". This runbook follows the spec instead: RD runs after
R4.1 and before R4b.1. `diagnose` needs iteration 1's `select`, `setup` and
`witness` approvals, and iteration 1's live setup, and neither exists before
R1. The two sources disagree; the spec's order is the one that can run.

### Iteration layout

Iteration k (1 to 4) keeps everything it writes apart from every other
iteration:

```sh
K=1                                    # the iteration being run
I="$W/iter-$K"                         # iteration root
mkdir -p "$I/out" "$I/printed" "$W/approvals/iter-$K"
A="$W/approvals/iter-$K"               # this iteration's approvals
for name in graph_gen1 lexical_gen1 graph_gen2 lexical_gen2; do
  PGPASSWORD="$(head -n1 "$W/pg-password")" psql -X -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
    -c "CREATE DATABASE w2_i${K}_setup_$name"
done
```

- Iteration k's source root is `$I/sources` and its work root is `$I/work`.
  Its outputs go to `$I/out`, its printed lines to `$I/printed`, and its
  approvals to `approvals/iter-k/<step>.json`. This departs from the spec's
  single `approvals/cells.json`, so that every iteration's `select`,
  `setup`, `witness` and `cells` record is kept.
- Its four setup databases are `w2_i<k>_setup_{graph,lexical}_gen{1,2}`.
  Create the four `control_*` databases of "Preparation: database" once, for
  step 6. Do not create the unsuffixed `setup_*` databases in attempt 2.
- `intake` runs once (R1). Its outputs stay in `$W/out`, and its approval
  stays `approvals/intake.json`.

### R2.k: select

```sh
cd "$I"
custody select --approval ../approvals/intake.json \
  ${PREV:+--approval ../approvals/iter-$PREV/cells.json --cell-exclusions ../iter-$PREV/out/cell-exclusions.json} \
  --iteration "$K" \
  --pending-ledger "$W/in/pending-ledger.json" --pair-ledger "$W/out/pair-ledger.json" \
  --disposition "$W/in/disposition.json" --inventory "$W/in/inventory.json" --history "$W/in/history.json" \
  --allocation "$CK/docs/specs/cloe-v010-w2-matched-allocation-v1.json" \
  --criteria "$CK/docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json" \
  --overlap-output out/overlap.json --selection-output out/selection.json \
  --projection-output out/projection.json --source-root "$I/sources" \
  --catalog-output out/catalog.json --catalog-receipt-output out/catalog-receipt.json | tee printed/select.json
```

Leave `PREV` unset at k = 1 (the consumed exclusions are then the canonical
empty document) and set `PREV=$((K - 1))` after. The step also prints
`iteration` and `cell_exclusions_sha256`. At k = 1 the printed digests must
equal attempt 1's (R2 row above).

Before the first write, `select` refuses with these codes:

- `w2_approval:digests`: the exclusions document is not the one the previous
  `cells` approval names, including an omitted `--cell-exclusions` at
  k > 1.
- `w2_cell_feasibility:iteration`: `--iteration` is not exactly one more than
  the document's `iterations`, or is 5 or more.
- `w2_selection:exclusions`: the document is malformed.
- `w2_selection:unfilled_slot`: the exclusions leave a slot with no
  candidate.
- `w2_custody:eligible_census`: fewer than 12 eligible candidates.

Each of these stops W2 before the seal. Record it and report it; do not
retry with another document.

### R3.k and R4.k: setup and witness

Run steps 3 and 4 as written above, from `$I`, with these changes:

- the approvals are `../approvals/iter-$K/select.json` (and
  `../approvals/iter-$K/setup.json` for `witness`);
- `--source-root "$I/sources"` and `--work-root "$I/work"`;
- the databases are `--database graph_gen1=w2_i${K}_setup_graph_gen1`, and
  so on for the other three.

### R4b.k: step 4b, cells

```sh
custody cells --approval "$A/select.json" --approval "$A/setup.json" --approval "$A/witness.json" \
  --iteration "$K" ${PREV:+--cell-exclusions ../iter-$PREV/out/cell-exclusions.json} \
  --destinations out/destinations.json --setup-record out/setup-record.json --catalog out/catalog.json \
  --criteria "$CK/docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json" \
  --allocation "$CK/docs/specs/cloe-v010-w2-matched-allocation-v1.json" \
  --projection out/projection.json --selection out/selection.json --inventory "$W/in/inventory.json" \
  --exposure out/exposure.json --work-root "$I/work" --source-root "$I/sources" --psql "$PSQL" \
  --record-output out/cell-feasibility.json --exclusions-output out/cell-exclusions.json | tee printed/cells.json
```

- **Before any live read.** The step checks every document against its
  approval: the setup record and destinations against `setup`, the
  selection and catalog against `select`, and the exposure against
  `witness`. It checks that the projection receipt names the approved
  selection and is the receipt the setup record names, that the inventory is
  the one the selection names, and that the criteria and allocation are the
  binding's pins. Any mismatch refuses `w2_approval:digests`. The consumed
  exclusions must follow `--iteration` (`w2_cell_feasibility:iteration`) and
  must be the document the selection names (`w2_selection:exclusions`).
- **Then.** It reopens the setup and recomputes every destination; one that
  differs from the approved value refuses `w2_cell_feasibility:setup`. Then
  it runs the nonce check, the 72-route probe, reachability and attribution.
- **Writes.** It writes the record. Only an `infeasible` verdict also writes
  `out/cell-exclusions.json`.
- **Prints.** One line: `cell_exclusions_sha256`, `cell_feasibility_sha256`,
  `census`, `iteration` and `verdict`. `cell_exclusions_sha256` names the next
  document when `infeasible` and the consumed one when `feasible`.
- **Approval.** The maintainer writes `approvals/iter-k/cells.json` naming
  the two digests. A `feasible` approval is consumed by the seal; an
  `infeasible` one by `select` at k+1.
- **Refusals.** `w2_cell_feasibility:{setup,nonce,probe,reachability}` and
  `w2_cell_exclusions:{not_sticky,no_progress,shape}` stop W2 before the
  seal. Record and report the code; do not rerun `cells` to get a different
  answer.

### Iteration recovery (infeasible k < 4)

After the maintainer has written `approvals/iter-k/cells.json`:

1. Record the printed line (`$I/printed/cells.json`).
2. Keep `$I/out`, `$I/printed` and the iteration's approvals as evidence.
   They hold no stores.
3. Retire the stores:

   ```sh
   rm -rf "$I/work" "$I/sources"
   for name in graph_gen1 lexical_gen1 graph_gen2 lexical_gen2; do
     PGPASSWORD="$(head -n1 "$W/pg-password")" psql -X -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
       -c "DROP DATABASE w2_i${K}_setup_$name"
   done
   ```

4. Check the census. It must print nothing:

   ```sh
   PGPASSWORD="$(head -n1 "$W/pg-password")" psql -XAt -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
     -c "SELECT datname FROM pg_database WHERE datname LIKE 'w2\_i${K}\_%'"
   ls -d "$I/work" "$I/sources" 2>/dev/null
   ```

5. Set `PREV=$K` and `K=$((K + 1))`, create the new iteration's layout and
   databases, and continue at R2.k+1.

No retired iteration's stores may survive into step 8.

### R5: attempt-2 seal

Let `F` be the feasible iteration and `O="$W/iter-$F/out"`. Attest
`outcome_exposure` first, then:

```sh
cd "$W"
custody seal --approval approvals/intake.json --approval "approvals/iter-$F/select.json" \
  --approval "approvals/iter-$F/setup.json" --approval "approvals/iter-$F/witness.json" \
  --approval "approvals/iter-$F/cells.json" \
  --pending-ledger in/pending-ledger.json --pair-ledger out/pair-ledger.json \
  --disposition in/disposition.json --inventory in/inventory.json --history in/history.json \
  --overlap "$O/overlap.json" --selection "$O/selection.json" --projection "$O/projection.json" \
  --allocation "$CK/docs/specs/cloe-v010-w2-matched-allocation-v1.json" \
  --criteria "$CK/docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json" \
  --label-map in/label-map.json --attestation out/attestation.json --calibration in/calibration.json \
  --catalog "$O/catalog.json" --catalog-receipt "$O/catalog-receipt.json" --destinations "$O/destinations.json" \
  --setup-receipt "$O/setup-receipt.json" --exposure "$O/exposure.json" --witness-receipt "$O/witness-receipt.json" \
  --cell-feasibility "$O/cell-feasibility.json" \
  ${PREV:+--cell-exclusions "$W/iter-$PREV/out/cell-exclusions.json"} \
  --prior-cells "$W/iter-1/out/cell-feasibility.json" --prior-cells-approval approvals/iter-1/cells.json ... \
  --prior-binding <attempt-1 custody root>/binding.json --prior-scorecard <attempt-1 scorecard> \
  --outcome-run design-planner=in/<run record> --outcome-run design-plan-reviewer=in/<run record> \
  --outcome-run design-producer=in/<run record> --outcome-run design-work-reviewer=in/<run record> \
  --outcome-run design-closeout=in/<run record> \
  --member-journal <member>=in/<journal> ... --dispatch-run <role>=in/<run record> ... \
  --prompter-review in/prompter-review --prompter <prompter> --attempt-id rc010-w2-heldout-2 \
  --custody-root "$W/custody" | tee printed/seal.json
```

- **Consumed exclusions.** `--cell-exclusions` is the document iteration F
  consumed. Omit it at F = 1; absent means the canonical empty document.
- **Earlier iterations.** Pass `--prior-cells` and `--prior-cells-approval`
  once for each earlier iteration j = 1 to F-1, in order. At F = 1 pass
  neither. Approval j must name record j's digest and the exclusions
  document that iteration j handed on (`w2_approval:{missing,unexpected,
  digests}`).
- **Attempt 1.** `--prior-binding` and `--prior-scorecard` are attempt 1's
  retained `binding.json` and scorecard, read as files only. A missing
  argument, or both files with the same bytes, refuses `w2_seal:prior_attempt`.
- **Outcome runs.** Pass `--outcome-run ROLE=PATH` once for each
  design-dispatch role, at least once each, as `--dispatch-run` takes its
  runs. The spec writes this pair as `ROLE PATH`. A missing or unknown role,
  or a repeated run, refuses `w2_seal:outcome_parties`.
- **Output.** The custody root receives ten documents and then
  `binding.json` (binding v3, custody record v2). The step prints only
  `binding_sha256`. Write `approvals/seal.json`.
- **Seal refusals.** `w2_seal:{cell_feasibility,gold_reachability,
  binding_version,outcome_parties,prior_attempt}` and
  `matched_custody:*` stop W2. Record the code and move a partial custody root
  aside, as in "Partial seal output". Seal again only for a missing or wrong
  custodian argument (`prior_attempt`, `outcome_parties`, `w2_approval:*`).

### R6 to R9 in attempt 2

Run steps 6 to 9 as written above, with the final iteration's paths:

- **Step 6.** `--approval "approvals/iter-$F/setup.json"`,
  `--setup-record "$O/setup-record.json"`, `--destinations
  "$O/destinations.json"`, `--projection "$O/projection.json"`,
  `--work-root "$W/iter-$F/work"`, `--source-root "$W/iter-$F/sources"` and
  `--attempt-id rc010-w2-heldout-2`.
- **Step 7.** `--work-root "$W/iter-$F/work"` for both `grant` and `rank`.
  The receipt directory is `$W/iter-$F/work/rank-native-receipts`.
- **Step 8.** Remove `"$W/iter-$F/work"`, `"$W/control"` and
  `"$W/request"`. Drop the four `w2_i${F}_setup_*` and the four
  `w2_control_*` databases. Pass the same names to `release`:
  `--removed-root "$W/iter-$F/work"` and
  `--dropped-database w2_i${F}_setup_graph_gen1` and so on. Retired
  iterations are already gone, so the `w2\_%` census must print nothing.
  After `release`, retire `$W/iter-$F/sources`.
- **Step 9.** Unchanged.

### Anchor guard

At R7, before `grant`, the custodian states the guard's digest to the
maintainer:

```sh
shasum -a 256 /resolved/anchor-guard
```

The same file must be passed to `rank` and to `grade`. Each runs it twice:
`before rank` and `after rank`, then `before grade` and `after grade`. The
after run happens even when the step refuses. A failing before run refuses
`w2_custody:anchor_guard_before`, and nothing is launched. A failing after run
refuses `w2_custody:anchor_guard_after`; see the recovery entry below. If the
digest changes between R7 and R9, stop and report.

### Host form for the rehearsal (R0b)

Run the rehearsal on the host, from a directory outside the checkout, with
the same interpreter rules as `custody`. Add the test-support root, and put a
directory first on `PATH` whose `docker` is a real binary (see "Host form"):

```sh
cd "$(mktemp -d)"
env -u PYTHONOPTIMIZE \
  PYTHONPATH="$CK/tools:$CK/src/main/python:$CK/src/test/support/python" \
  PATH="/resolved/dir-with-real-docker:$(dirname "$PSQL"):$PATH" \
  "$PY" -B -m pytest --noconftest --import-mode=importlib -c /dev/null -p no:cacheprovider -q \
  "$CK/src/test/int/python/tools/retrieval_evaluation_w2_custody_main.int.test.py"
```

`$PY` needs `pytest` and the `psycopg` extra. The rehearsal starts its own
disposable PostgreSQL service from the server binaries that `pg_config
--bindir` names, or else from the directory of the `initdb` on `PATH`.
Its rows are `w2_feasible_world.feasible_rows`: generated data whose
iteration 1 is infeasible through slot 10's candidate A and whose iteration 2
is feasible. It ends by checking that no `w2c_` database and no study-label
container remain.

## Attempt 3 (W2 supplement)

Attempt 3 follows "Run order (attempt 3)" of the
[W2 supplement spec](../specs/cloe-w2-supplement-v1.md) under ADR 0242 and
ADR 0243 (allocation v2). Its attempt identifier is `rc010-w2-heldout-3`. It
is used once: whatever R5 to R9 yield, there is no attempt 4, and after an
infeasible or unfilled attempt 3 no further authoring, criterion, floor,
cell, allocation or iteration-cap change happens under delegation (spec,
"Stop rules"). The prompter runs every step as custodian and approves each
step by digest under delegation (ADR 0242 decision 6). The steps before R0
are the supplement steps S1 to S6 and the two pin commits P1 and P2.

### Run order

| Step | What the custodian runs | Commit | Approval |
|---|---|---|---|
| G0 | Preconditions (spec "Preconditions (G0)"). Item 6 is "yes": the maintainer ratified allocation v2 on 2026-12-13. | W2-SUPP-DESIGN3 | Prompter |
| S1 | Nothing: W2-SUPP-0 to 6 are committed. The binding and selection allocation pins equal the v2 digest; `feeds_metadata_route` passes. | build | Prompter |
| S2 | Authoring, `lint`, then `probe` rounds (at most three per set), each writing a receipt. | W2-SUPP-6 | The receipts |
| S3 | `ledger`, then `screen-inputs`, then `census`. | W2-SUPP-6 | The P1 commit |
| P1 | Pin commit 1 (below). | P1 | The commit itself |
| S4 | Gate F: the attestation CLI, then `precheck`. Aggregates only. | P1 | Run record |
| S5 | `council-cases`, `label-map`, the council, the second-round review, then `compose`. | P1 | The P2 commit |
| P2 | Pin commit 2 (below). | P2 | The commit itself |
| S6 | `custody intake` on the composed disposition. Aggregates and eligibility. | P2 | Run record |
| R0 | Name the frozen candidate once for W2, W4 and W5, then re-pin (spec "Re-pins"). | frozen | Prompter |
| R0b | The generated rehearsal (host form above). It now seals custody record v3 with both prior attempts and the generated supplement inputs. | frozen | Prompter |
| R1 | `custody intake`. Its aggregates, `pair_ledger_sha256` and `source_attestation_sha256` must equal S6's, or W2 stops. | frozen | `approvals/intake.json` |
| R2.k to R4b.k | As in attempt 2, over allocation v2. k = 1 consumes the canonical empty exclusions; there is no RD step. | frozen | `approvals/iter-k/*.json` |
| R5 | The custodian attests `outcome_exposure`, then runs the attempt-3 `seal`. | frozen | `approvals/seal.json` |
| R6 to R9 | As in attempt 2, with `--attempt-id rc010-w2-heldout-3`. A separate docs phase records the result. | frozen | As in attempt 2 |

Case exposure closes at R5. After the seal, any exposure, or any change to a
tool or a document, stops W2.

**Where the commit and tree are recorded** (spec, ruling R7). The v1
approval record has no commit or tree field, so:

- **S3 and S5:** in the P1 and P2 commit messages, which are those steps'
  approvals;
- **S2, S4 and S6:** in the custodian's run record, next to each printed
  line;
- **every R step:** in the run record, next to each v1 approval record.

Record `git rev-parse HEAD HEAD^{tree}` from the clean checkout before each
step.

### Supplement shell setup

Use the shell setup above. Add the supplement CLI and the attestation CLI,
and a private supplement directory:

```sh
supp() {
  env -u PYTHONOPTIMIZE PYTHONPATH="$CK/tools:$CK/src/main/python" \
    "$PY" -B "$CK/tools/retrieval_evaluation_w2_replacement.py" "$@"
}
attest_cli() {
  env -u PYTHONOPTIMIZE PYTHONPATH="$CK/tools:$CK/src/main/python" \
    "$PY" -B "$CK/tools/retrieval_evaluation_w2_source_attestation.py" "$@"
}
S="$W/supp"; mkdir -p "$S/in" "$S/out" "$S/printed"
ALLOC2="$CK/docs/specs/cloe-v010-w2-matched-allocation-v2.json"
CATALOG="$CK/src/test/fixtures/retrieval_evaluation/mixed-v1/tasks/catalog-v1.json"
```

Attempt 2's retained files go in `$S/in` as `base-*`: its pending ledger
(`base-pending-ledger.json`), inventory, screen inputs and body root, final
cell exclusions, attestation, label map and disposition. Every command reads
them at their `BASE_*` pins. Every subcommand prints one line of digests and
counts, or one refusal `retrieval_evaluation_w2_replacement refused: <code>`.
Keep every printed line, refusals included.

### S2: authoring and lint

Authors write each set (A and B) as one `cloe-w2-replacement-draft-set-v1`
file (`{schema, set, drafts}`, slots 1, 4 and 10 in that order), in isolated
author runs under the spec's "Authoring brief". The custodian keeps the brief
it gave them; R5 hashes it. Lint each set against the other:

```sh
supp lint --set A --drafts "$S/in/drafts-A.json" --other-drafts "$S/in/drafts-B.json" \
  --base-pending-ledger "$S/in/base-pending-ledger.json" --base-inventory "$S/in/base-inventory.json" \
  --exclusions "$S/in/base-cell-exclusions.json" --base-screen-inputs "$S/in/base-screen-inputs.json" \
  --base-body-root "$S/in/base-bodies" --allocation "$ALLOC2" --echo-catalog "$CATALOG" \
  --history "$S/in/history.json" --catalog "$CATALOG" \
  | tee "$S/printed/lint-A.json"
```

Run it again with `--set B` and the two files swapped. `lint` prints its
result and refuses `w2_replacement:lint` unless the verdict is `pass`. Only
check names and slots go back to the authors. Then run the probe rounds as
below.

**Base pair values (W2-SUPP-6).** `lint` and `ledger` read the base as one
reader, which recomputes every base pair value from the base inventory's
questions and the questions of the catalog the history names (spec,
"Inventory, ledger and census", Base pair values). `--history` is attempt 2's
history, the one the base pending ledger names. `--catalog` is the same
public mixed-v1 file as `--echo-catalog`. If either command refuses
`w2_replacement:ledger_catalog` (the catalog is not the history's, or a
historical commitment names no task in it) or `w2_replacement:ledger_values`
(a base value differs from the recomputed one), stop. Report the code, the
commit and the repository interpreter's Unicode version
(`unicodedata.unidata_version`, whose tables NFKC and casefold use) to the
prompter, with aggregates only, and change no input.

**Probe receipts from an earlier commit (W2-SUPP-6).** W2-SUPP-6 changed
files in the probe tool set, so `probe_tool_sha256` changed. A receipt
written at an earlier commit carries the old digest, and `ledger` refuses it.
Probe roots and rounds persist and are capped at three per set. If any
receipt was written before W2-SUPP-6, report it to the prompter before any
further probe round.

### S2: probe rounds

W2-SUPP-2 built this step for run-order S2 (spec, "Probe"). Run the probe
from a clean checkout of the commit S2 names, with the same host form as
`custody`. The allocation must be the bound allocation v2: its digest must
equal both the binding's and the selection's pin, and slot 1's and slot 10's
plans must be as the spec states; anything else refuses
`w2_replacement:allocation`. The planned census is the bound allocation's
(46 under v2), and a step 4b record with another census refuses
`w2_replacement:census`.

The inputs are the draft set (`cloe-w2-replacement-draft-set-v1`:
`{schema, set, drafts}`, with one row each for slots 1, 4 and 10 in that
order), attempt 2's inventory and final selection, allocation v2 and the
criteria. This is the only draft-set format (prompter ruling (d),
W2-SUPP-3): `lint` and `ledger` take the same file for each set, under the
set label of the option that names it (`--drafts`/`--other-drafts` with
`--set` for `lint`, `--set-a`/`--set-b` for `ledger`). Write each set once and
give that file to all three; the earlier inventory envelope
(`{schema, candidates}`) is refused (`w2_replacement:drafts`). Each set has one persistent probe root, a mode-0700 directory
outside the checkout that does not overlap the custody root. The custody root
is compared but never read. The probe root holds only that set's receipts:
before round n it must hold exactly `probe-receipt-<set>-1.json` to
`probe-receipt-<set>-<n-1>.json`, as regular files. Any other entry, including
a receipt of the other set, refuses `w2_custody:roots`; a missing earlier
round, or a round already written, refuses `w2_replacement:receipt_round`.
Each earlier receipt must read as a receipt of its own set and round, or the
run refuses `w2_replacement:probe_receipt`. All three checks run before the
database census. Create the root once, before round 1:

```sh
probe() {
  env -u PYTHONOPTIMIZE PYTHONPATH="$CK/tools:$CK/src/main/python" \
    "$PY" -B "$CK/tools/retrieval_evaluation_w2_replacement_probe.py" "$@"
}
mkdir -m 700 "$W/probe-A"
probe probe --set A --round 1 --drafts "$S/in/drafts-A-1.json" --base-inventory "$S/in/base-inventory.json" \
  --base-selection "$S/in/base-final-selection.json" --allocation "$ALLOC2" \
  --criteria "$CK/docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json" \
  --probe-root "$W/probe-A" --custody-root "$W/custody" \
  --maintenance-database postgres $PG | tee "$S/printed/probe-A-1.txt"
PGPASSWORD="$(head -n1 "$W/pg-password")" psql -XAt -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
  -c "SELECT datname FROM pg_database WHERE datname LIKE 'w2probe\_%'"   # must print nothing
```

**File names across S2 to R5.** Every path is absolute under `$S` (or
`$CK`, `$W`). Keep each round's draft set as `$S/in/drafts-<set>-<n>.json`,
never edited after its round, and each printed probe line as
`$S/printed/probe-<set>-<n>.txt`. `$S/in/base-final-selection.json` is attempt
2's final selection. Once a set's last round is run, copy that round's file
byte for byte to `$S/in/drafts-<set>.json`: `lint` (rerun) and `ledger` take
that file, and `ledger` refuses `w2_replacement:probe_receipt` unless the
final receipt's drafts are exactly its commitments in slot order. R5's
`--probe-lines` file `$S/printed/probe-lines` is every
`$S/printed/probe-*.txt` concatenated in run order.

The probe creates the four `w2probe_*` databases itself and refuses
`w2_replacement:databases` if any database whose name starts with `w2probe`
already exists. If the census itself cannot list the databases (endpoint
unreachable, authentication or `psql` failure) it refuses
`w2_replacement:endpoint` instead, before anything is created; a failed
`CREATE DATABASE` refuses `w2_replacement:psql` after teardown. It writes no
approval or custody record, and it takes no `--approval` (`usage`). It always
drops its databases and removes its `sources` and `work` scratch roots. A
teardown that leaves anything behind, or loses a kept receipt, refuses
`w2_replacement:teardown`, and that code replaces any other refusal.

**Receipt.** After a clean teardown, and only when the step 4b record was
classified, the probe writes `probe-receipt-<set>-<round>.json` (mode 0600,
exclusive) in the probe root: `cloe-w2-replacement-probe-receipt-v1` with
`schema`, `set`, `round`, `probe_tool_sha256`, `allocation_sha256`, `census`
and `verdict` (the step 4b record's), `cohort` (the nine kept commitments)
and `drafts` (`{slot, commitment, verdict, routes}` for slots 1, 4 and 10).
`routes` lists the step 4b record routes each draft owns, as
`{index, arm, planned_floor}` (prompter ruling (b), W2-SUPP-3): the draft of
slot s must own exactly routes 6(s − 1) to 6s − 1, or the probe refuses
`w2_replacement:record` without writing a receipt, so no round is used.
`ledger` refuses a final set unless every draft's `routes` are exactly its
slot's six planned routes with the allocation's floors
(`w2_replacement:probe_receipt`). The printed line names its
`receipt_sha256`. A round whose record `verdict` is
`infeasible` cannot be final for `ledger`, even when every draft is
`feasible` (the record failed only on retained rows). Record the line and
report it to the prompter before another round of that set. The probe
writes and syncs `.probe-receipt-<set>-<round>.json.partial` first, then
hard-links it to the receipt name and removes the partial name, so a receipt
name never holds partial bytes. A refused run writes no receipt, so it uses no
round. Keep every receipt: `ledger`
(S3, same commit) reads all of them and takes the highest of rounds 1 to n as
final.

- **What to keep.** Keep every printed line, refusals included. A slot has at
  most three rounds per set.
- **What authors see.** Forward only the line's `authors` field to authors
  (slot, `pass` or `fail`, class). The other fields (`drafts`, with their
  `routes`, `census` and `verdict`) are for the custodian only.
- **`w2_replacement:record` from route ownership.** The record's task order
  does not match the probe cohort's slot order. This is a tool fault, not a
  draft failure: no round was used. Keep the line, do not rerun, and report
  the code to the prompter.
- **A refusal other than teardown.** The line carries no per-draft class.
  Record the code. The prompter decides what, if anything, goes to the
  authors.
- **`w2_replacement:teardown`.** Keep the line. List the leftovers with the
  census command above and with `ls -A` on the probe root. Then drop each
  `w2probe_*` database by hand with `DROP DATABASE ... WITH (FORCE)` and remove
  every probe-root entry other than the set's receipts (normally `sources` and
  `work`), never a receipt, before the next round.
- **`w2_custody:roots` from a leftover `.probe-receipt-*.partial`.** The run
  that wrote it stopped after its teardown. If the matching
  `probe-receipt-<set>-<round>.json` exists, it is complete: remove only the
  partial name. Otherwise that round wrote no receipt: remove the partial name
  and rerun the round. Keep whatever that run printed.
- **`w2_replacement:probe_receipt`.** An earlier receipt is damaged or is not
  its own set's and round's. Do not edit or remove it. Stop the set and
  report the code to the prompter.

### S3: ledger, screen inputs and census

Run all three at the commit S2 ran on (W2-SUPP-6 or later), the commit the
probe ran on: `ledger` recomputes `probe_tool_sha256` and requires every final
receipt to carry it.

```sh
supp ledger --set-a "$S/in/drafts-A.json" --set-b "$S/in/drafts-B.json" \
  --base-pending-ledger "$S/in/base-pending-ledger.json" --base-inventory "$S/in/base-inventory.json" \
  --exclusions "$S/in/base-cell-exclusions.json" --base-screen-inputs "$S/in/base-screen-inputs.json" \
  --base-body-root "$S/in/base-bodies" --allocation "$ALLOC2" --echo-catalog "$CATALOG" \
  --history "$S/in/history.json" --catalog "$CATALOG" \
  --probe-receipt "$W/probe-A/probe-receipt-A-1.json" ... --probe-receipt "$W/probe-B/probe-receipt-B-1.json" ... \
  --inventory-output "$S/out/inventory.json" --ledger-output "$S/out/pending-ledger.json" \
  | tee "$S/printed/ledger.json"
supp screen-inputs --base-pending-ledger "$S/in/base-pending-ledger.json" \
  --base-screen-inputs "$S/in/base-screen-inputs.json" --base-body-root "$S/in/base-bodies" \
  --pending-ledger "$S/out/pending-ledger.json" --inventory "$S/out/inventory.json" \
  --screen-inputs-output "$S/out/screen-inputs.json" --body-root-output "$S/out/bodies" \
  | tee "$S/printed/screen-inputs.json"
supp census --pending-ledger "$S/out/pending-ledger.json" --inventory "$S/out/inventory.json" \
  --history "$S/in/history.json" --screen-inputs "$S/out/screen-inputs.json" --body-root "$S/out/bodies" \
  --pending-ledger-sha256 <ledger's printed pending_ledger_sha256> | tee "$S/printed/census.json"
```

Pass every receipt of both sets, every round. `ledger` re-runs `lint` on both
sets, takes each set's highest round as final, and refuses
`w2_replacement:{lint,probe_receipt}` or a census refusal before writing. It
keeps every base pair value byte for byte and computes every new pair's value
(W2-SUPP-6); `w2_replacement:ledger_values` or
`w2_replacement:ledger_catalog` stops S3 as at S2. Its printed line also
names `history_sha256` and `catalog_sha256`.

**A refused `screen-inputs` run can leave a partial `--body-root-output`
root** (W2-SUPP-1 review finding 5). The tool checks that both outputs are
absent before reading any input, but a refusal after it starts copying bodies
leaves the partly written root behind, and the next run then refuses because
the output exists. Record the refusal and the root's listing in the run
record, then remove that partial root (and the screen-inputs output, if it
was written) before rerunning. Remove nothing else.

S3's approval is the P1 commit. Its message names the commit (W2-SUPP-6 or
later) and tree that S3 ran on and every printed digest.

### P1: pin commit 1

P1 is a value-only commit made after S3 on top of the commit S3 ran on. It
edits exactly these constants and nothing else:

| File | Constant | Value |
|---|---|---|
| `tools/retrieval_evaluation_w2_source_attestation.py` | `APPROVED_PENDING_LEDGER_SHA256` | `ledger`'s printed `pending_ledger_sha256` |
| same | `APPROVED_SCREEN_INPUTS_SHA256` | `screen-inputs`' printed `screen_inputs_sha256` |
| same | `BODY_SCREEN_PAIRS` | `census`'s printed `basis.body_screen` (an integer) |
| `tools/retrieval_evaluation_matched_custody.py` | `APPROVED_PENDING_LEDGER_SHA256`, `APPROVED_SCREEN_INPUTS_SHA256`, `BODY_SCREEN_PAIRS` | the same three values |
| same | `BASE_SOURCE_ATTESTATION_SHA256` | `source_attestation_sha256` in attempt 2's retained `intake` approval record |
| `tools/retrieval_evaluation_w2_supplement_compose.py` | `BASE_SOURCE_ATTESTATION_SHA256` | the same value |
| `src/test/unit/python/tools/retrieval_evaluation_w2_supplement_pins.unit.test.py` | the eight rows of `P1` | the values above |

- **Tests.** Only the pin-state test asserts these values; its `P1` rows are
  the only test edit. Every other test reads the pins through generated
  worlds and must pass unchanged, including the pin-state test's
  copy-agreement and base-value tests and `matched_binding`'s
  `test_custody_pins_equal_the_w2_construction_constants`. There are no
  test-support copies (the spec's "their test-support copies" names none
  that exist). Run the W2 unit selectors (`retrieval_evaluation_w2_*` and
  `retrieval_evaluation_matched_*`, without `mixed_terminal`) before
  committing.
- **Untouched.** The `BASE_*` constants in `matched_custody`,
  `w2_replacement_pool` and `w2_supplement_compose`, and every probe tool file,
  so `probe_tool_sha256` is unchanged.
- **Commit message.** "W2-SUPP-P1", the commit and tree S3 ran on,
  every S3 input and output digest (the draft sets, every receipt, the base
  files, the new inventory, ledger, screen inputs and body root, and the
  census line), and the digest of attempt 2's `intake` approval record.

### S4: Gate F, attestation and precheck

Run at the P1 commit. The full `intake` needs a council disposition, which
exists only after S5, so S4 is the attestation CLI and `precheck`; the intake
on the composed disposition is S6.

```sh
attest_cli --pending-ledger "$S/out/pending-ledger.json" --inventory "$S/out/inventory.json" \
  --history "$S/in/history.json" --screen-inputs "$S/out/screen-inputs.json" --body-root "$S/out/bodies" \
  --output "$S/out/attestation.json" | tee "$S/printed/attestation.json"
supp precheck --pending-ledger "$S/out/pending-ledger.json" --inventory "$S/out/inventory.json" \
  --history "$S/in/history.json" --screen-inputs "$S/out/screen-inputs.json" --body-root "$S/out/bodies" \
  --attestation "$S/out/attestation.json" --base-pending-ledger "$S/in/base-pending-ledger.json" \
  --base-attestation "$S/in/base-attestation.json" | tee "$S/printed/precheck.json"
```

`precheck` prints `carried` (801), `added` (6) and the two ledger and two
attestation digests. A carried status that differs refuses
`w2_replacement:carried` and stops W2 (spec, "Stop rules": carried records).
Only aggregates leave the custodian.

### S5: council and compose

Run at the P1 commit.

```sh
supp council-cases --pending-ledger "$S/out/pending-ledger.json" \
  --base-pending-ledger "$S/in/base-pending-ledger.json" --inventory "$S/out/inventory.json" \
  --history "$S/in/history.json" --screen-inputs "$S/out/screen-inputs.json" --catalog "$CATALOG" \
  --historical-index "$S/in/historical-index.json" --body-root "$S/out/bodies" \
  --council-cases-output "$S/out/council-cases.json" --label-map-output "$S/out/label-map.json" \
  | tee "$S/printed/council-cases.json"
supp label-map --pending-ledger "$S/out/pending-ledger.json" \
  --base-pending-ledger "$S/in/base-pending-ledger.json" --inventory "$S/out/inventory.json" \
  --history "$S/in/history.json" --screen-inputs "$S/out/screen-inputs.json" --catalog "$CATALOG" \
  --historical-index "$S/in/historical-index.json" --body-root "$S/out/bodies" \
  --council-cases "$S/out/council-cases.json" --label-map "$S/out/label-map.json" \
  | tee "$S/printed/label-map.json"
```

- **The council.** The three ADR 0239 members, at high effort, judge the 339
  `judged_pairs` from one instructions text, each with its own journal. A
  pair settles in round 1 only when all three judge it distinct on both
  questions at 0.95 or more (`round1_unanimous_ge_0.95`).
- **Second-round review** (prompter ruling, W2-SUPP-3). The prompter
  referees every second-round pair (`round2+prompter`). Only a pair whose
  residual uncertainty is 5 % or more is referred to the maintainer
  (`referred+maintainer`), as a packet with the two cases, the votes and the
  reasons and no cohort or outcome marker. The prompter writes one
  supplement review file; a referral adds the maintainer's review file, and
  the maintainer then becomes a custody `referee` party at R5. The rule is
  exact (prompter ruling (d), W2-SUPP-5): the `maintainer` party and its
  review are recorded if and only if the composed disposition's
  `round2+maintainer` or `referred+maintainer` count, carried plus judged,
  is above 0. The supplement review is a new document: it may not be the
  base council's prompter review file (prompter ruling (a)).
- **The pairs file.** The custodian writes the supplement council's
  `cloe-w2-supplement-council-pairs-v1` file (spec, "Compose") from the
  members' and referees' results.

```sh
supp compose --pending-ledger "$S/out/pending-ledger.json" --inventory "$S/out/inventory.json" \
  --history "$S/in/history.json" --screen-inputs "$S/out/screen-inputs.json" --body-root "$S/out/bodies" \
  --attestation "$S/out/attestation.json" --base-pending-ledger "$S/in/base-pending-ledger.json" \
  --base-attestation "$S/in/base-attestation.json" --base-disposition "$S/in/base-disposition.json" \
  --base-label-map "$S/in/base-label-map.json" --council-cases "$S/out/council-cases.json" \
  --label-map "$S/out/label-map.json" --supplement-pairs "$S/out/supplement-pairs.json" \
  --disposition-output "$S/out/disposition.json" --pairs-index-output "$S/out/pairs-index.json" \
  | tee "$S/printed/compose.json"
```

`compose` prints the bound digests (among them `disposition_sha256`,
`pairs_index_sha256`, `supplement_pairs_sha256` and `council_cases_sha256`),
the `carried` and `judged` count objects, `pairs` and `semantic_eligible`.
Fewer than 12 semantically eligible candidates, or a slot with none, stops
W2. S5's approval is the P2 commit.

### P2: pin commit 2

P2 is a value-only commit made after S5 on top of P1. It edits exactly:

| File | Constant | Value |
|---|---|---|
| `tools/retrieval_evaluation_w2_council_intake.py` | `APPROVED_DISPOSITION_SHA256` | `compose`'s printed `disposition_sha256` |
| same | `APPROVED_COUNCIL_CASES_SHA256` | `council-cases`' printed `council_cases_sha256` |
| `tools/retrieval_evaluation_matched_custody.py` | `APPROVED_DISPOSITION_SHA256`, `APPROVED_COUNCIL_CASES_SHA256` | the same two values |
| same | `APPROVED_COUNCIL_PAIRS_SHA256` | `compose`'s printed `pairs_index_sha256` |
| same | `SUPPLEMENT_COUNCIL_PAIRS_SHA256` | `compose`'s printed `supplement_pairs_sha256` |
| same | `SUPPLEMENT_COUNCIL_COUNTS` | `{"carried": …, "judged": …}`, exactly `compose`'s two printed count objects |
| same | `PRIOR_SELECTION_SHA256` | the digest of attempt 1's retained selection document |
| `src/test/unit/python/tools/retrieval_evaluation_w2_supplement_pins.unit.test.py` | the eight rows of `P2` | the values above |

- **Tests.** As at P1: only the pin-state test's `P2` rows change; every other
  test, including the copy-agreement and base-value tests, passes unchanged.
- **Untouched.** `BASE_DISPOSITION_SHA256`, `BASE_COUNCIL_PAIRS_SHA256` and
  `BASE_COUNCIL_CASES_SHA256` keep attempt 2's values, which custody record
  v3's `council` section and attempt 1's custody record v1 are read against;
  `COUNCIL_COUNTS` stays 1096/44/0/2.
- **Commit message.** "W2-SUPP-P2", the P1 commit and tree S5 ran on, every
  S5 input and output digest (case file, label map, instructions, member and
  supplement journals, supplement review and any maintainer review, pairs
  file, disposition, pairs index) and the counts.

### S6: intake on the composed disposition

Run `custody intake` at the P2 commit, with the S3 outputs, the composed
disposition and the new label map, into fresh outputs under `$S/out/s6`:

```sh
mkdir -p "$S/out/s6"
custody intake --pending-ledger "$S/out/pending-ledger.json" --inventory "$S/out/inventory.json" \
  --history "$S/in/history.json" --screen-inputs "$S/out/screen-inputs.json" --body-root "$S/out/bodies" \
  --disposition "$S/out/disposition.json" --label-map "$S/out/label-map.json" \
  --attestation-output "$S/out/s6/attestation.json" --pair-ledger-output "$S/out/s6/pair-ledger.json" \
  | tee "$S/printed/s6-intake.json"
```

Record the aggregates, `eligible` and the two digests. Fewer than 12 eligible
candidates refuses `w2_custody:eligible_census` and stops W2.

### R0 to R9 for `rc010-w2-heldout-3`

- **R0.** Name the frozen candidate (at or after P2) once for W2, W4 and W5,
  then re-pin as the spec's "Re-pins" says. Use it for every R step.
- **R0b.** Run the rehearsal in the host form above. It seals custody record
  v3 with both prior attempts and the generated supplement inputs, and its
  grade role applies every custody v3 pin through
  `w2_grade_pin_bootstrap.py`.
- **R1.** Step 1 `intake` with the S6 inputs into `$W/out`. Its aggregates,
  `pair_ledger_sha256` and `source_attestation_sha256` must equal S6's, or W2
  stops.
- **R2.k to R4b.k.** As in attempt 2, except: `--allocation "$ALLOC2"`
  everywhere; the inputs are the S3 inventory and ledger, the composed
  disposition and the new label map; k = 1 leaves `PREV` unset (the canonical
  empty exclusions); there is no RD step. The planned census is allocation
  v2's 46.
- **R5.** Attest `outcome_exposure`, then seal as below.
- **R6 to R9.** As in attempt 2 ("R6 to R9 in attempt 2"), with
  `--attempt-id rc010-w2-heldout-3`.

### R5: attempt-3 seal

With `F` the feasible iteration and `O="$W/iter-$F/out"`, the attempt-2 seal
command above changes as follows:

```sh
custody seal ...the attempt-2 approvals, documents and options, with --allocation "$ALLOC2"... \
  --pending-ledger "$S/out/pending-ledger.json" --inventory "$S/out/inventory.json" \
  --disposition "$S/out/disposition.json" --label-map "$S/out/label-map.json" \
  --base-pending-ledger "$S/in/base-pending-ledger.json" --base-disposition "$S/in/base-disposition.json" \
  --pairs-index "$S/out/pairs-index.json" --supplement-pairs "$S/out/supplement-pairs.json" \
  --prior-selection <attempt-1 selection document> \
  --dispatch-run supplement-author=in/<run record> --dispatch-run supplement-author-review=in/<run record> \
  --dispatch-run supplement-direct-author=in/<run record> \
  --dispatch-run supplement-direct-author-review=in/<run record> \
  --outcome-run supplement-design-planner=in/<run record> ... --outcome-run supplement-design-closeout=in/<run record> \
  --supplement-journal <member>="$S/in/<supplement journal>" ... \
  --supplement-review "$S/in/supplement-review" ${MAINTAINED:+--maintainer-review "$S/in/maintainer-review" --maintainer <maintainer>} \
  --historical-index "$S/in/historical-index.json" --brief "$S/in/brief" --probe-lines "$S/printed/probe-lines" \
  --probe-receipt "$W/probe-A/probe-receipt-A-1.json" ... --probe-receipt "$W/probe-B/probe-receipt-B-1.json" ... \
  --attempt2-result <attempt-2 result> --attempt2-cells <attempt-2 final cell record> \
  --attempt2-exclusions <attempt-2 final exclusions> \
  --attempt-id rc010-w2-heldout-3 --custody-root "$W/custody" | tee printed/seal.json
```

- **Dispatch and outcome runs.** The four supplement author roles join the
  attempt-2 author roles, each required, and the A side
  (`supplement-author`, its review) and B side (`supplement-direct-*`) must
  be different runs. The five `supplement-design-*` roles join the five
  `design-*` outcome roles. No author run may appear as an outcome run
  (`w2_seal:outcome_authors`).
- **Supplement inputs.** `--supplement-journal` names exactly the council
  members, with journals that differ from each other and from the base
  journals. `--maintainer-review` and `--maintainer` are given if and only if
  the composed disposition has a pair, carried or judged, with a
  `round2+maintainer` or `referred+maintainer` basis (`w2_seal:maintainer`;
  W2-SUPP-5). `--supplement-review` must be a different document from
  `--prompter-review`, the base council's review; the same bytes refuse
  `w2_seal:prompter_review_reused`. Pass every probe
  receipt of both sets; the finals must be feasible and their drafts must be
  the six added candidates. `--probe-lines` is one file holding every printed
  probe line of both sets in run order (`$S/printed/probe-*.txt`, concatenated),
  and `--brief` the authoring brief. Every one of these is hashed,
  never parsed, except the receipts, the pairs index, the supplement pairs,
  the base ledger, the base disposition and the attempt-1 selection.
- **Prior attempts.** `--prior-binding` and `--prior-scorecard` are attempt
  1's, as in attempt 2. `--attempt2-result`, `--attempt2-cells` and
  `--attempt2-exclusions` are attempt 2's retained result, its final
  (iteration 2) cell feasibility record and its final exclusions, hashed and
  never parsed; the three must differ from each other and from attempt 1's
  files (`w2_seal:prior_attempt`). The record's second row is fixed:
  `iterations: 2`, null binding and scorecard, `terminal_stopped_pre_seal`,
  `stop_code: w2_selection:unfilled_slot` and
  `stop_step: R2.3 (select, iteration 3)`. The row's
  `terminal_stopped_pre_seal` is the custody vocabulary. The retained result
  record's `outcome: stopped_before_seal` is the custodian's prose label for
  the same stop (prompter ruling (b)).
- **Retained result files** (prompter ruling (c)). The custodian supplies
  these two retained files from outside the repository. Before sealing,
  check each with `shasum -a 256` against the digest below, and stop if
  either differs.
  - **Attempt 2 result:** `RC010-W2-HELDOUT-2-RESULT.json`, digest
    `sha256:695b49075203580d95506a2746d0839cdc52b0c4f3f65447f355815a3f47507f`.
    This is `--attempt2-result`. The sealed row 2 `result_sha256` must equal
    this digest; check it in the written custody record after the seal.
  - **Attempt 1 disposition:** `RC010-W2-HELDOUT-1-DISPOSITION.json`, digest
    `sha256:9e37c047884a1b2f2c00f3dd5c1f09d1061c32ae8616348bf23a95b22b3a6f75`.
    Row 1 has no slot for it: the spec gives row 1 only its binding and
    scorecard digests. The seal does not take this file. Record its
    confirmed digest in the R5 run record.
- **Output.** Ten documents and `binding.json` (binding v3 over custody
  record v3). The step prints only `binding_sha256`. Write
  `approvals/seal.json`.
- **Refusals before any input is read.** `w2_seal:{custody_version,
  screen_inputs_unpinned, base_attestation_unpinned,
  supplement_pairs_unpinned, supplement_counts_unpinned,
  prior_selection_unpinned, base_attestation_pin}`: a pin commit is missing or
  inconsistent. Stop and report; never edit a pin at the frozen candidate.
- **Other refusals.** `w2_seal:{base_disposition, supplement_pairs,
  supplement_journals, maintainer, prompter_review_reused, probe_receipts,
  prior_selection, prior_attempt, outcome_parties, outcome_authors,
  council_counts}`,
  `w2_replacement:{pairs_index, probe_receipt, compose_census, judged_pairs,
  members}` and `matched_custody:*` stop W2. Move a partial custody root
  aside, as in "Partial seal output". Seal again only for a missing or wrong
  custodian file argument (`prior_attempt`, `outcome_parties`,
  `supplement_journals`, `maintainer`, `prompter_review_reused`,
  `w2_approval:*`).

### Attempt-3 stop rules

Each of these stops W2 for a maintainer decision (spec, "Stop rules"): a G0
answer is "no"; after three rounds a slot lacks a passing A or B draft; an
author run is not isolated; a carried record, status or verdict differs; the
council members differ from ADR 0239's; fewer than 12 eligible candidates,
or a slot with none; R1 does not reproduce S6; R2 refuses or R4b.4 is
`infeasible`; a W4 or W5 one-use step was spent on `cc81f406`. Attempt 3 is
used once. No attempt 4 follows, whatever its outcome.

## Recovery

Record every refusal code with the printed lines before you recover.

- **`w2_study_engine:prior_resources`** (step 7 or 9). A labelled role was left
  behind, for example by a `SIGKILL` of the launcher or a `docker create` that
  failed after creating the container. List them with
  `docker ps -a --filter label=org.common-lore-index.phase=rc010-w2-owned-sealed-study`.
  Inspect each one, record its ID and state, then remove only those
  containers with `docker rm -f -v <id>`. Never remove the database container,
  which carries the database label instead. Then rerun the same step.
- **Grant consumed, attempts root still empty** (a step 7 refusal after the
  grant entered the ledger but before the role reserved the attempt). The
  grant is used up, because the ledger is keyed by grant digest. Issue a new
  grant into the same ledger and attempts roots with a new `--grant-serial`
  and a new output file. The maintainer writes a new `approvals/grant.json`
  naming the new `grant_sha256`; the old record is retained, not reused.
- **Attempts root not empty after a refusal.** The role reserved the attempt,
  so it is used up. A new seal is required (steps 5 to 9 again, with a new
  attempt identifier and fresh step 6 roots).
- **Step 2 refusal.** A refusal at `w2_custody:projection` or later can leave
  a partly filled `$W/sources` (and, on a failing output write, some output
  documents). Move the source root and any written step 2 outputs aside (they
  are evidence), then rerun `select` with a new source root path and new
  output paths. Nothing else is affected.
- **Step 6 refusal.** Keep the request, inputs and control roots and the four
  control databases as evidence. Rerun into fresh empty request and inputs
  roots, a new control root path and four new empty control databases. If
  `$W/work/rank-native-receipts` exists after the refusal (possible only when
  writing the two outputs failed), record that and remove that empty
  directory before rerunning. The kept roots and databases can hold stores
  built from case sources, and the step 8 teardown counts only the three
  roots and eight databases of the run that passed. Once the maintainer has
  recorded the refusal, and before step 8, remove each kept request, inputs
  and control root and drop each kept control database; the `w2\_%` census in
  step 8 must then print nothing.
- **Partial seal output.** A step 5 failure partway leaves a custody root
  without `binding.json`, so nothing carries the pin. Move the partial root
  aside (it is evidence) and seal again into a new custody root path.
- **Used grade root.** A grade role that refuses after it claimed the grade
  root (`claim.json` exists) uses up that root and its release. Issue a new
  release over a new grade root and a new release root. That needs a new step
  8 approval. The rank and its exit stay valid. A refusal before the role ran
  uses up nothing; rerun with the same roots.
- **Witness refusal at step 4.** Read the code against the W2-BUILD-7 entries
  in the spec before treating it as a defect. A graph-destination route that
  selects `mailbox` is refused for v0.1.0 by design (prompter ruling (c)).
- **Attempt-3 supplement refusals** (S2 to S6, P1, P2, the attempt-3 seal).
  See "Attempt 3 (W2 supplement)". A refused `screen-inputs` run can leave a
  partial `--body-root-output` root: record it, remove it, then rerun (S3).
  Never edit a pin at the frozen candidate; a `w2_seal:*_unpinned` refusal
  means a pin commit is missing.
- **Attempt-2 refusals** (`select` at k > 1, `cells`, the attempt-2 seal).
  See "Attempt 2". A step 4b or iteration refusal stops W2 before the seal.
  Record it and report it; do not rerun `cells`, or `select` with another
  exclusions document. After an `infeasible` verdict, follow "Iteration
  recovery (infeasible k < 4)", not a retry.
- **After-guard failure** (`w2_custody:anchor_guard_after`, step 7 or 9). The
  guard runs after the launch whether it succeeded or refused, so the exit may
  or may not be published, and the launch's own refusal code (if any) is not
  printed. Stop and report to the maintainer; do not continue to the next
  step or apply any other recovery.
