"""W2 setup: the 12 live destinations, the six byte measurements and the role epochs (W2-BUILD-6; ADR 0240 d. 7).

**Sources.** ``read_projected_sources`` checks the W2-BUILD-3 projection receipt by digest, then reads the projected
tree ``<root>/<generation>/<alias>/...``: exactly generations 1 and 2, each with exactly the four alias directories,
only directories and regular files, no links. It recomputes ``source_commitment_sha256`` and ``generation_counts``
exactly as the projection did (``w2_setup:source_tree``). No store reads the custodian's tree: setup writes the
verified bytes into its own working copies under ``work_root``.

**Build.** ``build_setup`` takes an absolute, resolved ``work_root`` that is absent or empty (created mode 0700,
after the source and declared-alias checks) and four empty, distinct PostgreSQL databases that the custodian
created. Per generation ``g`` it writes one working copy and three store homes (``..._w2_store_roles``) declaring
the aliases with files in tree ``g``. Generation 1 stores publish tree 1 once. Generation 2 stores first publish
each alias's generation-1 files (its generation-2 files if it has none at 1), then setup replaces the working copy
with tree 2 and publishes again. Each lexical generation is built once, after its store's last publication. Every
pin must report its generation (``w2_setup:generation``); the 12 destinations are distinct (``..._census``).

**Measurements.** ``{sqlite,postgres}_projection_gen{g}`` are the captured projections' ``aggregate_input_bytes_read``
and ``postgres_lexical_gen{g}`` the lexical build's ``aggregate_input_bytes``, ints in [1, 2**63 - 1].

**Documents.** The destinations document is ``cloe-w2-matched-destinations-v1`` (W2-BUILD-5's reader). The setup
record ``cloe-w2-matched-setup-v1`` is ``{schema, source_projection_sha256, destinations_sha256, measurements,
role_epochs}`` in canonical ASCII; it carries the measurements and role epochs from step 3 to step 6. The step
receipt's only output is ``destinations_sha256`` (the 12 sorted rows, the freeze rule).

**Reopen.** Pins hold in-process readbacks, so a later step calls ``open_setup``: it reopens every store under
``work_root``, re-verifies every pin, rebuilds the captured projections, re-verifies the native views on disk, and
requires the destinations document, the role epochs and the four projection measurements to be equal
(``w2_setup:reopen_destinations``, ``w2_setup:reopen_record``). The lexical measurements cannot be re-measured and
are taken from the record.

**Setup-cost receipt.** ``setup_cost_receipt`` emits ``cloe-w2-matched-setup-cost-v1`` after the admission is
projected. It refuses a missing or mismatched admission digest (``w2_setup_cost:admission``), a ``SOURCE_MEMBER``
other than the binding (``:binding``), a candidate closure other than the live one (``:closure``), a setup record
that does not name the destinations document (``:setup_record``), documents that differ from the ``open_setup``
result (``:reopened``) and a member that does not name its setup destination (``:members``). Its
``destinations_sha256`` is the 216 slot destinations' digest in schedule order (the release rule).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import product
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
from typing import Any

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.retrieval.projection_build import build_captured_text_projection
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_mixed_homes import write_mixed_v1_postgres_home, write_mixed_v1_sqlite_home
from retrieval_evaluation_mixed_policy import MIXED_V1_BODY_BINDINGS, build_mixed_v1_projection_policy
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER
from retrieval_evaluation_mixed_schedule import decode_mixed_execution_schedule, decode_scheduled_mixed_request
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES, write_exclusive
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_w2_selection import (
    ALIASES, GENERATIONS, MAX_PROJECTION_BYTES, MAX_SOURCE_BYTES, PROJECTION_SCHEMA, SLOTS,
)
from retrieval_evaluation_w2_store_roles import (
    ROLE_ROUTES, STORE_KINDS, NativeStore, build_lexical, check_boundary, load_state, native_view, publish,
    role_epoch, route_role, store_pin,
)
from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, fail, is_digest, require, safe_id, strict_json,
)

SETUP_SCHEMA = "cloe-w2-matched-setup-v1"
SETUP_COST_SCHEMA = "cloe-w2-matched-setup-cost-v1"
ADMISSION_SCHEMA = "cloe-mixed-held-out-admission-v1"
SETUP_FIELDS: tuple[str, ...] = ("schema", "source_projection_sha256", "destinations_sha256", "measurements",
                                 "role_epochs")
MEASUREMENTS: tuple[str, ...] = tuple(f"{view}_gen{generation}" for view, generation in product(
    ("sqlite_projection", "postgres_projection", "postgres_lexical"), GENERATIONS))
ROLE_KEYS: tuple[str, ...] = tuple(f"{arm}/{generation}" for arm, generation in product(ROLE_ROUTES, GENERATIONS))
DATABASE_KEYS: tuple[str, ...] = ("graph_gen1", "lexical_gen1", "graph_gen2", "lexical_gen2")
BYTE_MAX = 2**63 - 1
_RECEIPT_FIELDS = ("schema", "selection_sha256", "source_commitment_sha256", "generation_counts", "selected_cases")
_DATABASE = re.compile(r"[a-z_][a-z0-9_]{0,62}")
_LOGIN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
_HOST = re.compile(r"[A-Za-z0-9._/:-]{1,255}")
_FTS = "postgres_native_fts:postgresql"
_NATIVE = "native_tools_baseline"


@dataclass(frozen=True, slots=True)
class SetupPostgres:
    """The custodian's PostgreSQL endpoint and the four empty databases it created for setup."""

    host: str
    port: int
    user: str
    databases: Mapping[str, str]
    password: str | None = field(default=None, repr=False)
    psql_command: str = field(default="psql", repr=False)

    def __post_init__(self) -> None:
        names = dict(self.databases)
        require(type(self.host) is str and _HOST.fullmatch(self.host) is not None
                and type(self.port) is int and 0 < self.port < 65536
                and type(self.user) is str and _LOGIN.fullmatch(self.user) is not None
                and set(names) == set(DATABASE_KEYS) and len(set(names.values())) == len(DATABASE_KEYS)
                and all(type(name) is str and _DATABASE.fullmatch(name) is not None for name in names.values())
                and (self.password is None or type(self.password) is str)
                and type(self.psql_command) is str and bool(self.psql_command), "w2_setup:postgres")


@dataclass(frozen=True)
class SetupResult:
    """The live setup: destinations, measurements, role epochs and the routes later steps execute."""

    source_projection_sha256: str
    destinations: Mapping[tuple[str, int], str]
    measurements: Mapping[str, int]
    role_epochs: Mapping[str, str]
    store_routes: Mapping[tuple[str, int], MixedStoreRoute] = field(repr=False)
    native_stores: Mapping[int, NativeStore] = field(repr=False)

    def destinations_document(self) -> bytes:
        return canonical_bytes({"schema": seal_inputs.DESTINATIONS_SCHEMA, "destinations": sorted(
            [arm, generation, value] for (arm, generation), value in self.destinations.items())}, ascii_only=True)

    def setup_record(self) -> bytes:
        return canonical_bytes({
            "schema": SETUP_SCHEMA, "source_projection_sha256": self.source_projection_sha256,
            "destinations_sha256": seal_inputs.destinations_sha256(self.destinations),
            "measurements": dict(self.measurements), "role_epochs": dict(self.role_epochs),
        }, ascii_only=True)


def _read_file(path: Path) -> bytes:
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        fail("w2_setup:source_tree")
    try:
        status = os.fstat(descriptor)
        require(stat.S_ISREG(status.st_mode) and 0 < status.st_size <= MAX_SOURCE_BYTES, "w2_setup:source_tree")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(MAX_SOURCE_BYTES + 1)
    finally:
        os.close(descriptor)
    require(0 < len(raw) <= MAX_SOURCE_BYTES, "w2_setup:source_tree")
    return raw


def _listing(path: Path) -> list[str]:
    require(stat.S_ISDIR(os.lstat(path).st_mode), "w2_setup:source_tree")
    return sorted(os.listdir(path))


def read_projected_sources(source_root: Path, receipt_raw: bytes, *,
                           expected_projection_sha256: str) -> dict[tuple[int, str, str], bytes]:
    """The projected tree's bytes keyed ``(generation, alias, path)``, checked against its projection receipt."""
    require(type(receipt_raw) is bytes
            and digest_bytes(receipt_raw) == digest_value(expected_projection_sha256, "w2_setup_projection"),
            "w2_setup:projection_receipt")
    receipt = check_keys(strict_json(receipt_raw, maximum_bytes=MAX_JSON_BYTES), _RECEIPT_FIELDS,
                         "w2_setup:projection_receipt")
    require(receipt["schema"] == PROJECTION_SCHEMA and receipt_raw == canonical_bytes(receipt, ascii_only=True)
            and receipt["selected_cases"] == len(SLOTS) and is_digest(receipt["source_commitment_sha256"]),
            "w2_setup:projection_receipt")
    require(isinstance(source_root, Path) and source_root.is_absolute()
            and os.path.realpath(source_root) == str(source_root), "w2_setup:source_root")
    documents: dict[tuple[int, str, str], bytes] = {}
    try:
        require(_listing(source_root) == sorted(str(generation) for generation in GENERATIONS), "w2_setup:source_tree")
        for generation, alias in product(GENERATIONS, ALIASES):
            require(_listing(source_root / str(generation)) == sorted(ALIASES), "w2_setup:source_tree")
            base = source_root / str(generation) / alias
            pending = [base]
            while pending:
                directory = pending.pop()
                for name in _listing(directory):
                    path = directory / name
                    mode = os.lstat(path).st_mode
                    if stat.S_ISDIR(mode):
                        pending.append(path)
                    else:
                        require(stat.S_ISREG(mode), "w2_setup:source_tree")
                        documents[generation, alias, PurePosixPath(path.relative_to(base)).as_posix()] = _read_file(path)
    except OSError:
        fail("w2_setup:source_tree")
    hashes = [(generation, alias, path, digest_bytes(raw)) for (generation, alias, path), raw in sorted(documents.items())]
    require(sum(map(len, documents.values())) <= MAX_PROJECTION_BYTES
            and receipt["source_commitment_sha256"] == digest_bytes(canonical_bytes(hashes, ascii_only=True))
            and receipt["generation_counts"] == {str(generation): sum(row[0] == generation for row in hashes)
                                                 for generation in GENERATIONS}, "w2_setup:source_tree")
    return documents


def _directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    return path


def _declared(documents: Mapping[tuple[int, str, str], bytes], generation: int) -> tuple[str, ...]:
    aliases = tuple(alias for alias in ALIASES if any(key[:2] == (generation, alias) for key in documents))
    require(bool(set(aliases) & set(MIXED_V1_BODY_BINDINGS)), "w2_setup:declared_aliases")
    return aliases


def _write_tree(target: Path, documents: Mapping[tuple[int, str, str], bytes], plan: Mapping[str, int]) -> None:
    for alias in plan:
        _directory(target / alias)
    for (source_generation, alias, relative), raw in sorted(documents.items()):
        if plan.get(alias) == source_generation:
            parent = target / alias
            for part in PurePosixPath(relative).parent.parts:
                parent = parent / part
                if not parent.is_dir():
                    _directory(parent)
            write_exclusive(parent / PurePosixPath(relative).name, raw)


def _layout(work_root: Path, generation: int) -> dict[str, Path]:
    base = work_root / str(generation)
    return {"base": base, "source": base / "source", "sqlite_graph": base / "sqlite",
            "postgres_graph": base / "postgres", "postgres_lexical": base / "lexical", "native": base / "native"}


def _measurement(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= BYTE_MAX:
        fail("w2_setup:measurement")
    return value


def _open(work_root: Path, *, psql_command: str, create_views: bool, source_projection_sha256: str,
          lexical: Mapping[int, int]) -> SetupResult:
    policy = build_mixed_v1_projection_policy()
    routes: dict[tuple[str, int], MixedStoreRoute] = {}
    natives: dict[int, NativeStore] = {}
    measurements: dict[str, int] = {}
    for generation in GENERATIONS:
        layout = _layout(work_root, generation)
        states = {kind: load_state(layout[kind], psql_command=psql_command, policy=policy) for kind in STORE_KINDS}
        pins = {kind: store_pin(states[kind], psql_command=psql_command, policy=policy) for kind in STORE_KINDS}
        require(all(pin.generation == generation for pin in pins.values()), "w2_setup:generation")
        for kind, pin in pins.items():
            check_boundary(kind, pin, load_graph_registry_config_home(layout[kind]))
        for backend, kind, label in (("sqlite", "sqlite_graph", "sqlite"), ("postgresql", "postgres_graph", "postgres")):
            state, pin = states[kind], pins[kind]
            routes[f"current_graph_baseline:{backend}", generation] = MixedStoreRoute(
                f"current_graph_baseline:{backend}", pin, state.home_root, psql_command=psql_command)
            projection = build_captured_text_projection(state.projection_inputs(), policy)
            routes[f"captured_projection_reference:{backend}", generation] = MixedStoreRoute(
                f"captured_projection_reference:{backend}", pin, state.home_root, psql_command=psql_command,
                projection=projection, expected_projection_sha256=digest_bytes(canonical_bytes(projection.to_dict())))
            measurements[f"{label}_projection_gen{generation}"] = _measurement(projection.aggregate_input_bytes_read)
        routes[_FTS, generation] = MixedStoreRoute(_FTS, pins["postgres_lexical"], layout["postgres_lexical"],
                                                   psql_command=psql_command)
        measurements[f"postgres_lexical_gen{generation}"] = _measurement(lexical.get(generation))
        graph = states["postgres_graph"]
        natives[generation] = NativeStore(pins["postgres_graph"], native_view(
            graph, layout["native"], policy=policy, create=create_views), graph.projection_inputs(), policy)
    destinations = {key: route.destination(key[1]).sha256 for key, route in routes.items()}
    destinations.update({(_NATIVE, generation): store.destination(generation) for generation, store in natives.items()})
    require(set(destinations) == set(product(W3_DEFAULT_ARMS, GENERATIONS))
            and len(set(destinations.values())) == len(destinations), "w2_setup:destination_census")
    epochs = {f"{arm}/{generation}": role_epoch(route_role(routes[arm, generation], generation),
                                                destinations[arm, generation])
              for arm, generation in product(ROLE_ROUTES, GENERATIONS)}
    return SetupResult(source_projection_sha256, destinations, measurements, epochs, routes, natives)


def _work_root(work_root: object, *, existing: bool) -> Path:
    require(isinstance(work_root, Path) and work_root.is_absolute()
            and os.path.realpath(work_root) == str(work_root), "w2_setup:work_root")
    path = Path(str(work_root))
    if existing:
        require(path.is_dir() and not path.is_symlink(), "w2_setup:work_root")
    elif os.path.lexists(path):
        require(path.is_dir() and not path.is_symlink() and not any(path.iterdir()), "w2_setup:work_root")
        path.chmod(0o700)
    else:
        require(path.parent.is_dir(), "w2_setup:work_root")
        path.mkdir(mode=0o700)
    return path


def build_setup(*, source_root: Path, projection_receipt_raw: bytes, expected_projection_sha256: str,
                work_root: Path, postgres: SetupPostgres) -> SetupResult:
    """Build and pin the 12 destinations from the projected sources; nothing is published before every check."""
    require(type(postgres) is SetupPostgres, "w2_setup:postgres")
    documents = read_projected_sources(source_root, projection_receipt_raw,
                                       expected_projection_sha256=expected_projection_sha256)
    declared_by = {generation: _declared(documents, generation) for generation in GENERATIONS}
    root = _work_root(work_root, existing=False)
    command = postgres.psql_command
    lexical: dict[int, int] = {}
    for generation in GENERATIONS:
        layout, declared = _layout(root, generation), declared_by[generation]
        _directory(layout["base"])
        _write_tree(_directory(layout["source"]), documents,
                    {alias: 1 if alias in declared_by[1] else 2 for alias in declared})
        write_mixed_v1_sqlite_home(layout["sqlite_graph"], layout["source"], declared_aliases=declared)
        for kind, aliases in (("postgres_graph", declared),
                              ("postgres_lexical", tuple(a for a in declared if a in MIXED_V1_BODY_BINDINGS))):
            write_mixed_v1_postgres_home(layout[kind], layout["source"], host=postgres.host, port=postgres.port,
                                         database=postgres.databases[f"{kind.partition('_')[2]}_gen{generation}"],
                                         user=postgres.user, password=postgres.password, declared_aliases=aliases)
        for kind in STORE_KINDS:
            publish(layout[kind], psql_command=command)
        if generation == 2:
            for alias in declared:
                shutil.rmtree(layout["source"] / alias)
            _write_tree(layout["source"], documents, dict.fromkeys(declared, 2))
            for kind in STORE_KINDS:
                publish(layout[kind], psql_command=command)
        lexical[generation] = build_lexical(layout["postgres_lexical"])
    return _open(root, psql_command=command, create_views=True,
                 source_projection_sha256=digest_value(expected_projection_sha256, "w2_setup_projection"),
                 lexical=lexical)


def read_setup_record(raw: bytes) -> dict[str, Any]:
    """The setup record's fields: exact keys, canonical ASCII, the six measurements and the six role epochs."""
    record = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), SETUP_FIELDS, "w2_setup:record")
    require(record["schema"] == SETUP_SCHEMA and raw == canonical_bytes(record, ascii_only=True)
            and is_digest(record["source_projection_sha256"]) and is_digest(record["destinations_sha256"]),
            "w2_setup:record")
    for value in check_keys(record["measurements"], MEASUREMENTS, "w2_setup:measurements").values():
        _measurement(value)
    epochs = check_keys(record["role_epochs"], ROLE_KEYS, "w2_setup:role_epochs")
    require(all(is_digest(value) for value in epochs.values()), "w2_setup:role_epochs")
    return record


def open_setup(*, work_root: Path, psql_command: str, destinations_raw: bytes, setup_record_raw: bytes) -> SetupResult:
    """Reopen the live setup in a later step and require it to equal the step 3 documents."""
    record = read_setup_record(setup_record_raw)
    expected = seal_inputs.read_destinations(destinations_raw)
    require(record["destinations_sha256"] == seal_inputs.destinations_sha256(expected), "w2_setup:record")
    measurements = record["measurements"]
    result = _open(_work_root(work_root, existing=True), psql_command=psql_command, create_views=False,
                   source_projection_sha256=record["source_projection_sha256"],
                   lexical={generation: measurements[f"postgres_lexical_gen{generation}"] for generation in GENERATIONS})
    require(dict(result.destinations) == expected, "w2_setup:reopen_destinations")
    require(dict(result.role_epochs) == record["role_epochs"] and dict(result.measurements) == measurements,
            "w2_setup:reopen_record")
    return result


def setup_receipt(result: SetupResult, *, commit: str, tree: str, closure: str) -> bytes:
    """The ``setup`` step receipt; its one output is the destination census digest (the freeze rule)."""
    return seal_inputs.step_receipt("setup", commit, tree, closure,
                                    {"destinations_sha256": seal_inputs.destinations_sha256(result.destinations)})


def setup_cost_receipt(*, reopened: SetupResult, setup_record_raw: bytes, destinations_raw: bytes,
                       binding_sha256: str, admission_sha256: object, declaration_raw: bytes, schedule_raw: bytes,
                       members: Sequence[tuple[str, bytes]]) -> bytes:
    """``cloe-w2-matched-setup-cost-v1`` for the projected admission and the ``open_setup`` result."""
    require(type(declaration_raw) is bytes and is_digest(admission_sha256)
            and admission_sha256 == digest_bytes(declaration_raw), "w2_setup_cost:admission")
    require(is_digest(binding_sha256), "w2_setup_cost:binding")
    declaration = check_keys(strict_json(declaration_raw, maximum_bytes=MAX_JSON_BYTES),
                             ("schema", "attempt_id", "schedule_sha256", "candidate_closure_digests"),
                             "w2_setup_cost:declaration")
    closure = declaration["candidate_closure_digests"]
    require(declaration["schema"] == ADMISSION_SCHEMA and declaration_raw == canonical_bytes(declaration)
            and isinstance(closure, dict) and all(is_digest(value) for value in closure.values())
            and NATIVE_LAUNCH_PLAN_MEMBER in closure, "w2_setup_cost:declaration")
    require(closure.get(SOURCE_MEMBER) == binding_sha256, "w2_setup_cost:binding")
    candidate = {name: value for name, value in closure.items() if name not in (SOURCE_MEMBER, NATIVE_LAUNCH_PLAN_MEMBER)}
    require(candidate == seal_inputs.closure_digests(seal_inputs.REPO), "w2_setup_cost:closure")
    record = read_setup_record(setup_record_raw)
    destinations = seal_inputs.read_destinations(destinations_raw)
    require(record["destinations_sha256"] == seal_inputs.destinations_sha256(destinations), "w2_setup_cost:setup_record")
    require(type(reopened) is SetupResult and reopened.setup_record() == setup_record_raw
            and reopened.destinations_document() == destinations_raw, "w2_setup_cost:reopened")
    try:
        entries = strict_json(schedule_raw)["entries"]
        cases = tuple(dict.fromkeys((entry["task_id"], entry["generation"]) for entry in entries))
    except (KeyError, TypeError):
        fail("w2_setup_cost:schedule")
    schedule = decode_mixed_execution_schedule(
        schedule_raw, expected_sha256=declaration["schedule_sha256"],
        expected_attempt_id=safe_id(declaration["attempt_id"], "w2_setup_cost_attempt"), expected_cases=cases)
    require(len(members) == len(schedule.entries), "w2_setup_cost:members")
    ordered = []
    for entry, (name, raw) in zip(schedule.entries, members, strict=True):
        destination = destinations[entry.arm, entry.generation]
        try:
            require(name == entry.member, "w2_setup_cost:members")
            decode_scheduled_mixed_request(entry, raw, destination_sha256=destination)
        except ValueError:
            fail("w2_setup_cost:members")
        ordered.append(destination)
    return canonical_bytes({
        "schema": SETUP_COST_SCHEMA, "binding_sha256": binding_sha256, "admission_sha256": admission_sha256,
        "destinations_sha256": digest_bytes(canonical_bytes(tuple(ordered))),
        "candidate_closure_digests": candidate, "measurements": record["measurements"],
        "role_epochs": record["role_epochs"],
    }, ascii_only=True)
