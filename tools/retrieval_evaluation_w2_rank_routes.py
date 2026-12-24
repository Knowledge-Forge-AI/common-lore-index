"""Live W2 rank routes: the real store and native routes the rank role binds (W2-BUILD-12).

The routes config ``cloe-w2-matched-rank-routes-v1`` is canonical ASCII JSON written at step 6 into the request root
(``role/routes.json``), beside copies of the setup record and destinations document. Its exact keys are ``schema``,
``work_root``, ``request_root``, ``source_root``, ``interpreter``, ``psql_command``, ``setup_record_sha256``,
``destinations_sha256`` (the destinations document's digest) and ``timeout_seconds``. The grant's role recipe passes
the config path and its digest as the two extra role arguments, so the grant pins the config.

**Native views.** The rank's native worker requires its view root on a read-only mount, while the setup work root is
mounted writable (SQLite Local readers open WAL databases read-only and must still create ``-shm``) and no mount may
nest in another. Step 6 therefore re-materializes each generation's native view from the verified publication into
``<request_root>/native-views/<g>``, which the role mounts read-only, and requires its witness to equal the setup
view's and its live destination to equal the setup destination (``w2_rank_routes:view``). The witness carries no
path, so the destination is unchanged. The worker inputs are staged under ``<request_root>/native-inputs``, and the
worker receipts go to ``<work_root>/rank-native-receipts``, inside the writable work-root mount, so no fourth
case-text root exists and both are torn down with their roots.

**Layouts.** ``layouts`` builds one ``NativeFileLaunchLayout`` per generation from the config and the setup view with
the rank root. Step 6 plans the admitted native command digests with them, and the role launches with the same
layouts, so every native argv path is identical on both sides (same-path mounts).

``live_routes`` runs inside the role: it reopens the setup with ``open_setup`` against the copied documents, and
returns the setup's store routes, a ``MixedNativeRoute`` per generation over the rank view, and
``assert_canary_free`` as the envelope validator. Refusals are bounded ``w2_rank_routes:<code>`` values.

**Password.** The PostgreSQL graph readback passes libpq only a literal config password, and the setup homes name a
``password_file`` (``pgpass.secret``) instead, so ``psql`` and the readback both take the password from
``PGPASSWORD``. ``export_store_password`` sets it from the homes' one password file, which every store route's home
holds under the work root; two different passwords refuse (``w2_rank_routes:password``). The role calls it after
reopening the setup; the custody CLI calls it on the host after its own reopen.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
import os
from pathlib import Path
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_evaluation_canaries import assert_canary_free
from retrieval_evaluation_mixed_ranking import MixedNativeRoute, NativeFileLaunchLayout, stage_native_file_input
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES
from retrieval_evaluation_mixed_schedule import MixedExecutionSchedule
from retrieval_evaluation_views import MaterializedNativeView, materialize_native_search_view
from retrieval_evaluation_w2_rank_engine import NATIVE_ARM, RankAdmission
from retrieval_evaluation_w2_rank_role import RankRoutes
from retrieval_evaluation_w2_setup import SetupResult, open_setup
from retrieval_evaluation_w2_store_roles import NativeStore
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, fail, require, strict_json,
)

ROUTES_SCHEMA = "cloe-w2-matched-rank-routes-v1"
ROUTES_MEMBER = "role/routes.json"
SETUP_RECORD_MEMBER = "role/setup-record.json"
DESTINATIONS_MEMBER = "role/destinations.json"
VIEWS_DIRECTORY = "native-views"
INPUTS_DIRECTORY = "native-inputs"
RECEIPTS_DIRECTORY = "rank-native-receipts"
ROLE_PYTHON = "/usr/local/bin/python3"
ROLE_PSQL = "/usr/bin/psql"
NATIVE_TIMEOUT_SECONDS = 120
ROUTES_FIELDS = ("schema", "work_root", "request_root", "source_root", "interpreter", "psql_command",
                 "setup_record_sha256", "destinations_sha256", "timeout_seconds")
GENERATIONS = (1, 2)
PASSWORD_MEMBER = "pgpass.secret"
MAX_PASSWORD_BYTES = 4096


def _absolute(value: object) -> Path:
    require(type(value) is str and value.isascii() and os.path.isabs(value) and "\0" not in value
            and ".." not in Path(value).parts, "w2_rank_routes:config")
    return Path(str(value))


def routes_config(*, work_root: Path, request_root: Path, source_root: Path, setup_record_raw: bytes,
                  destinations_raw: bytes, interpreter: str = ROLE_PYTHON, psql_command: str = ROLE_PSQL,
                  timeout_seconds: int = NATIVE_TIMEOUT_SECONDS) -> bytes:
    """The canonical routes config bytes."""
    config = {"schema": ROUTES_SCHEMA, "work_root": str(work_root), "request_root": str(request_root),
              "source_root": str(source_root), "interpreter": interpreter, "psql_command": psql_command,
              "setup_record_sha256": digest_bytes(setup_record_raw), "destinations_sha256": digest_bytes(destinations_raw),
              "timeout_seconds": timeout_seconds}
    raw = canonical_bytes(config, ascii_only=True)
    read_routes_config(raw, digest_bytes(raw))
    return raw


def read_routes_config(raw: bytes, expected_sha256: str) -> dict[str, Any]:
    """The routes config, by digest: exact keys, canonical ASCII, absolute paths and a bounded timeout."""
    require(type(raw) is bytes and digest_bytes(raw) == digest_value(expected_sha256, "w2_rank_routes_expected"),
            "w2_rank_routes:digest")
    try:
        config = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), ROUTES_FIELDS, "w2_rank_routes_config")
    except ValueError:
        fail("w2_rank_routes:config")
    for name in ("work_root", "request_root", "source_root", "interpreter", "psql_command"):
        _absolute(config[name])
    timeout = config["timeout_seconds"]
    require(config["schema"] == ROUTES_SCHEMA and raw == canonical_bytes(config, ascii_only=True)
            and type(timeout) is int and 1 <= timeout <= 3600
            and all(type(config[name]) is str and str(config[name]).startswith("sha256:") and len(config[name]) == 71
                    for name in ("setup_record_sha256", "destinations_sha256")), "w2_rank_routes:config")
    return config


def view_root(request_root: Path, generation: int) -> Path:
    return request_root / VIEWS_DIRECTORY / str(generation)


def rank_view(view: MaterializedNativeView, root: Path) -> MaterializedNativeView:
    """The setup view's witness, paths and mappings at the rank root; only the root differs."""
    return replace(view, view_root=root)


def layouts(config: Mapping[str, Any], setup: SetupResult) -> dict[int, NativeFileLaunchLayout]:
    """One launch layout per generation over the rank view; the custody side and the role build the same ones."""
    request_root, work_root = Path(config["request_root"]), Path(config["work_root"])
    return {generation: NativeFileLaunchLayout(
        Path(config["interpreter"]), Path(config["source_root"]), request_root / INPUTS_DIRECTORY,
        work_root / RECEIPTS_DIRECTORY, rank_view(setup.native_stores[generation].view, view_root(request_root, generation)),
        float(config["timeout_seconds"]),
    ) for generation in GENERATIONS}


def materialize_views(setup: SetupResult, request_root: Path) -> dict[int, MaterializedNativeView]:
    """Re-materialize both native views under the request root from the verified publications, and verify them."""
    views: dict[int, MaterializedNativeView] = {}
    for generation in GENERATIONS:
        store = setup.native_stores[generation]
        root = view_root(request_root, generation)
        require(not os.path.lexists(root), "w2_rank_routes:view")
        inputs = store.inputs
        view = materialize_native_search_view(root, manifest=inputs.manifest, bundle=inputs.bundle, store=inputs.store,
                                              policy=store.policy, selected_aliases=store.aliases)
        expected = store.view.materialization_witness
        require(expected is not None and view.materialization_witness is not None
                and view.materialization_witness.to_dict() == expected.to_dict()
                and view == rank_view(store.view, root), "w2_rank_routes:view")
        live = NativeStore(store.pin, view, inputs, store.policy, store.aliases).destination(generation)
        require(live == setup.destinations[NATIVE_ARM, generation], "w2_rank_routes:view")
        views[generation] = view
    return views


def stage_inputs(schedule: MixedExecutionSchedule, request_root: Path,
                 views: Mapping[int, MaterializedNativeView]) -> None:
    """Stage each native slot's request and view descriptor under ``native-inputs`` from the published members."""
    root = request_root / INPUTS_DIRECTORY
    root.mkdir(mode=0o700)
    for entry in schedule.entries:
        if entry.arm == NATIVE_ARM:
            raw = read_member(request_root, entry.member, max_bytes=MAX_REQUEST_BYTES,
                              expected_sha256=entry.request_sha256)
            stage_native_file_input(root, entry, raw, views[entry.generation])


def export_store_password(setup: SetupResult) -> None:
    """Set ``PGPASSWORD`` from the setup homes' one PostgreSQL password file, if any home has one."""
    values = {read_member(route.home, PASSWORD_MEMBER, max_bytes=MAX_PASSWORD_BYTES)
              for route in setup.store_routes.values() if os.path.lexists(route.home / PASSWORD_MEMBER)}
    require(len(values) <= 1 and all(value.isascii() and b"\0" not in value and b"\n" not in value
                                     for value in values), "w2_rank_routes:password")
    if values:
        os.environ["PGPASSWORD"] = values.pop().decode("ascii")


def live_routes(config_raw: bytes, expected_sha256: str) -> RankRoutes:
    """Inside the role: reopen the setup and bind the real store and native routes."""
    config = read_routes_config(config_raw, expected_sha256)
    request_root = Path(config["request_root"])
    setup_record = read_member(request_root, SETUP_RECORD_MEMBER, max_bytes=MAX_JSON_BYTES,
                               expected_sha256=config["setup_record_sha256"])
    destinations = read_member(request_root, DESTINATIONS_MEMBER, max_bytes=MAX_JSON_BYTES,
                               expected_sha256=config["destinations_sha256"])
    setup = open_setup(work_root=Path(config["work_root"]), psql_command=config["psql_command"],
                       destinations_raw=destinations, setup_record_raw=setup_record)
    export_store_password(setup)
    natives = {}
    for generation, layout in layouts(config, setup).items():
        store = setup.native_stores[generation]
        natives[generation] = MixedNativeRoute(store.pin, layout.view, store.inputs, store.policy, store.aliases,
                                               layout)
    return RankRoutes(dict(setup.store_routes), natives, assert_canary_free)


def route_provider(config_raw: bytes, expected_sha256: str) -> Any:
    """The role's route provider: the admission is not needed to bind the routes."""

    def provide(_admission: RankAdmission) -> RankRoutes:
        return live_routes(config_raw, expected_sha256)

    return provide
