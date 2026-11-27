# Opt-in Rust syntax in PostgreSQL Server

Use the host `cloe` CLI with an enabled PostgreSQL graph that selects a single
isolated folder. The folder must use the root-relative selection `.`.
Configured exclusions apply. Use a distinct graph when another
publication route owns the existing graph. Rust refresh refuses a graph
with retained coordinator authority or portable publication history.
Provide an explicit PostgreSQL password through the configured credential
source. A configured home also needs ready coordinator maintenance state.

The host needs a local Docker Unix socket, a verified Tree-sitter Rust
profile for its native architecture, and the exact guest below. Prepare the
profile with the existing Rust profile verifier from the two wheel files
listed in [the component lock](../../src/main/python/common_lore_index/extractors/rust_pilot/component_lock.py).
The verifier can be called from the installed Python environment.

```sh
python -c 'import sys; from common_lore_index.extractors.rust_pilot.prepared_profile import prepare_profile; prepare_profile(*sys.argv[1:])' \
  "$RUST_WHEEL_DIR" "$RUST_PROFILE_DIR" aarch64
```

Use `x86_64` for AMD64. Supply the pinned image for the same architecture.
The package checks the image already present in the local Docker store.
Specify `--docker-cli` if the trusted local Docker client is outside the
normal command path.

| Native Docker platform | Python 3.13.18 Trixie slim image |
| --- | --- |
| `linux/arm64` | `docker.io/library/python@sha256:23b1477718ab33f0a4ce93553ba085a09ac7ea65171c7f4af028a9aca223ab5d` |
| `linux/amd64` | `docker.io/library/python@sha256:e123d49d13f666b842ae2b925bf30703910481c67c89edc0a6b42e09d2b2168d` |

```sh
cloe ops refresh-rust-graph "$GRAPH_ID" --cloe-home "$CLOE_HOME" \
  --profile-dir "$RUST_PROFILE_DIR" --docker-socket /var/run/docker.sock
cloe ops rust-locations "$GRAPH_ID" "$CANONICAL_RUST_KEY" \
  --cloe-home "$CLOE_HOME" --run-id "$RUN_ID" --limit 10
```

Refresh emits the completed run ID and file count as JSON. A parser refusal
or source change before publication preserves the previous accepted run.
If finalization encounters a connection failure, use the reported
settlement phase and the configured readback before retrying.

Location readback emits the publication authority, syntax metadata and
bounded observed source spans as JSON. It accepts canonical Rust module,
function, trait and implementation item keys from that graph. A read/status role can read the same graph with its own configured
credential. An eligible publication with a missing item returns an empty location list. An
ineligible publication returns an empty list and a nonzero exit status.
The result describes observed syntax, including partial trees and
ambiguous item names. SQLite Local and the ordinary Server refresh remain
on their existing extraction routes.
