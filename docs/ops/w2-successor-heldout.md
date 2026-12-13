# W2 matched successor held-out run (custodian runbook)

This runbook takes the custodian through run-order steps 1 to 9 of
[the W2 successor build spec](../specs/cloe-w2-successor-build-v1.md#run-order)
with the custodian CLI `tools/retrieval_evaluation_w2_custody_main.py`
(W2-BUILD-12). The prompter runs every step as custodian; the maintainer
approves between steps. Step F (feasibility), step 0 (freeze) and step 0b
(generated rehearsal, `src/test/int/python/tools/retrieval_evaluation_w2_custody_main.int.test.py`)
come first.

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
SDK_REF='sha256:575e0004d8be9a5a8fa73e3301d1e7033280208b9020c1a3155b5d4866598c42'   # SDK_IMAGE
POSTGRES_IMAGE='postgres:16-alpine@sha256:e013e867e712fec275706a6c51c966f0bb0c93cfa8f51000f85a15f9865a28cb'
SDK_ID=$(docker image inspect "$SDK_REF" --format '{{.Id}}')
POSTGRES_ID=$(docker image inspect "$POSTGRES_IMAGE" --format '{{.Id}}')
docker image inspect "$SDK_ID" "$POSTGRES_ID" --format '{{.Id}} {{.Architecture}}'   # both must say arm64
```

`SDK_REF` must equal `SDK_IMAGE` in `tools/offline_qualification_values.py`
of the frozen candidate.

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
| `select` | `selection_sha256`, `catalog_sha256` | `setup`, `witness`, `seal` |
| `setup` | `setup_record_sha256`, `destinations_sha256` | `witness`, `seal`, `admit` |
| `witness` | `exposure_sha256`, `witness_evidence_sha256` | `seal` |
| `seal` | `binding_sha256` | `admit`, `grant`, `release` |
| `admit` | `admission_sha256`, `setup_cost_sha256`, `stale_controls_sha256` | `grant`, `release` |
| `grant` | `grant_sha256` | `rank` |
| `rank` | `grant_sha256`, `rank_exit_sha256` | `release` |
| `release` | `release_sha256`, `teardown_sha256`, `setup_cost_sha256`, `stale_controls_sha256` | `grade` |
| `grade` | `grade_exit_sha256`, `scorecard_sha256` | the maintainer's acceptance |

From step 3 on, a step prints exactly the digests its approval names, so the
maintainer approves the printed line. Pass a step exactly the approvals the
"Consumed by" column lists for it, each with `--approval`. A missing, extra,
malformed or mismatching record refuses (`w2_approval:{missing,unexpected,
encoding,step,digests}`).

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
PG="--pg-host 127.0.0.1 --pg-port $PGPORT --pg-user postgres --pg-password-file $W/pg-password --psql $(command -v psql)"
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
  --projection out/projection.json --work-root "$W/work" --source-root "$W/sources" --psql "$(command -v psql)" \
  --exposure-output out/exposure.json --evidence-output out/evidence.json \
  --witness-receipt-output out/witness-receipt.json | tee printed/witness.json
```

It prints `exposure_sha256` and `witness_evidence_sha256`. Write
`approvals/witness.json`.

### Step RD: reach diagnosis (attempt 2, iteration 1 only)

Run order RD of [the W2 rerun spec](../specs/cloe-w2-rerun-v1.md) (ADR 0241
decision 4). Run it once, after step 4 of attempt 2's iteration 1 and before
`cells`. Name the attempt-1 held graph task or tasks with one `--task` each.

```sh
custody diagnose --approval approvals/select.json --approval approvals/setup.json \
  --approval approvals/witness.json \
  --destinations out/destinations.json --setup-record out/setup-record.json --catalog out/catalog.json \
  --selection out/selection.json --projection out/projection.json --work-root "$W/work" \
  --psql "$(command -v psql)" \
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
`binding.json`. The step prints only `binding_sha256`, which becomes the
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
  --stale-controls out/stale-controls.json --docker "$(command -v docker)" --sdk-image "$SDK_ID" \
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
  --docker "$(command -v docker)" --postgres-image "$POSTGRES_ID" --database-container "$DB" \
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
  --setup-cost out/setup-cost.json --stale-controls out/stale-controls.json --docker "$(command -v docker)" \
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
  --exit-root "$W/grade-exits" --docker "$(command -v docker)" --anchor-guard /resolved/anchor-guard \
  | tee printed/grade.json
```

The anchor guard runs (`before grade`), then the one-use grade role, the
launcher's read-back and the score, then the guard again (`after grade`),
also when the grade refuses. The
step prints `grade_exit_sha256` and `scorecard_sha256`. A separate docs phase
records the result, and the maintainer accepts the outcome by writing
`approvals/grade.json`.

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
- **After-guard failure** (`w2_custody:anchor_guard_after`, step 7 or 9). The
  guard runs after the launch whether it succeeded or refused, so the exit may
  or may not be published, and the launch's own refusal code (if any) is not
  printed. Stop and report to the maintainer; do not continue to the next
  step or apply any other recovery.
