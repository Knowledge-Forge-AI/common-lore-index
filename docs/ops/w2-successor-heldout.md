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
starting attempt 2.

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

## Attempt 3: replacement probe (S2)

W2-SUPP-2 builds this step for run-order S2 of the
[W2 supplement spec](../specs/cloe-w2-supplement-v1.md) ("Probe"). W2-SUPP-4
owns the full attempt-3 section and may fold this one into it. Run the probe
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
probe probe --set A --round 1 --drafts in/drafts-A-1.json --base-inventory in/inventory.json \
  --base-selection in/attempt-2-final-selection.json --allocation in/allocation-v2.json \
  --criteria in/criteria.json --probe-root "$W/probe-A" --custody-root "$W/custody" \
  --maintenance-database postgres $PG | tee printed/probe-A-1.txt
PGPASSWORD="$(head -n1 "$W/pg-password")" psql -XAt -h 127.0.0.1 -p "$PGPORT" -U postgres -d postgres \
  -c "SELECT datname FROM pg_database WHERE datname LIKE 'w2probe\_%'"   # must print nothing
```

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
