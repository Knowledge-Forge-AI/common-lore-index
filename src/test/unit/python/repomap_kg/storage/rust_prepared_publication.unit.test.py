"""ADR 0232 prepared-path ownership, reconciliation and readback decoding through database doubles."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg
import pytest

from common_lore_index.graph.rust_keys import rust_item_key
from common_lore_index.storage import (
    postgres_rust_locations, staged_connection_telemetry, staged_ingestion, staged_prepared_refresh,
)
from common_lore_index.storage.errors import StorageCommitUnknownError, StorageSchemaError
from common_lore_index.storage.publication import PortablePublicationBinding
from common_lore_index.storage.publication_phase_witness import PublicationPhase, PublicationPhaseWitness
from common_lore_index.storage.rust_direct_authority import (
    RUST_DIRECT_AUTHORITY_KIND, RustDirectAuthorityClaim, RustDirectEligibilityQuery,
)
from common_lore_index.storage.staged_ingestion import new_direct_authority
from common_lore_index.storage.staged_prepared_refresh import RustPreparedTarget, run_staged_prepared_refresh
from common_lore_index_test_support.rust_pilot_semantic_fixtures import LivePilot, live_pilot
from src.test.unit.python.repomap_kg.storage.scale8_staged_helpers_fixtures import StrictFakeConnection, StrictFakeCursor

_BINDING = "bind1:" + "a" * 64
_TARGET = RustPreparedTarget("rust-fixture", _BINDING, "repo1:rust-fixture")
_GENERATIONS = {
    "source_generation": "sg1:" + "1" * 64, "config_generation": "cg1:" + "2" * 64,
    "extractor_generation": "eg1:" + "3" * 64, "canonicalizer_generation": "kg1:" + "4" * 64,
}
_FINAL_COMMIT = 4  # stage creation, prepared rows, validation, then the publication transaction


class _Publication:
    """Main staged connection: only the repository gates and commits reach it."""

    def __init__(self, gates: tuple[bool, bool] = (False, False), fail_commit: int | None = None) -> None:
        self.gates, self.fail_commit = gates, fail_commit
        self.commits = self.rollbacks = self.closed = 0
        self.executed: list[str] = []

    def execute(self, sql: str, params: Any = None) -> StrictFakeCursor:
        self.executed.append(sql)
        assert "graph_publication_authority" in sql and "execution_route IS NOT NULL" in sql, sql
        return StrictFakeCursor(self.gates)

    def commit(self) -> None:
        self.commits += 1
        if self.commits == self.fail_commit:
            raise psycopg.OperationalError("injected connection loss during the publication commit")

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed += 1


class _Reconciliation(StrictFakeConnection):
    """Reconciliation connection: a matching committed run marker, then the Rust authority check."""

    def __init__(self, rust_row: tuple[bool]) -> None:
        nulls = (None,) * len(PortablePublicationBinding.field_names())
        super().__init__(runs_row=("complete", 41, *_GENERATIONS.values(), *nulls))
        self.rust_row = rust_row
        self.rust_params: list[dict[str, object]] = []

    def execute(self, sql: str, params: Any = None) -> StrictFakeCursor:
        if "public.rust_direct_authority" in sql:
            self.rust_params.append(params)
            return StrictFakeCursor(self.rust_row)
        return super().execute(sql, params)


@dataclass
class _Harness:
    live: LivePilot
    connections: list[Any]
    stage_state: str | None = None
    calls: list[str] = field(default_factory=list)
    claims: list[RustDirectAuthorityClaim] = field(default_factory=list)

    def factory(self, **_params: object) -> Any:
        return self.connections.pop(0)

    def publish(self, witness: PublicationPhaseWitness | None = None, **kwargs: Any) -> Any:
        return run_staged_prepared_refresh(
            ("-d", "fixture"), self.live.witnessed, repository_name="rust-fixture", root_path="graph:rust-fixture",
            authority=new_direct_authority(**_GENERATIONS), repository_identity=_TARGET.repository_identity,
            rust_target=_TARGET, connect=self.factory, publication_witness=witness, **kwargs,
        )


@contextmanager
def _harness(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *connections: Any) -> Iterator[_Harness]:
    with live_pilot(tmp_path, monkeypatch) as live:
        state = _Harness(live, list(connections))

        def record(name: str, result: Any = None) -> Any:
            def step(*_args: object, **_kwargs: object) -> Any:
                state.calls.append(name)
                return result
            return step

        for name, result in (
            ("_ensure_repository", 7), ("_create_run", 41), ("_create_stage", None), ("_execute", None),
            ("_copy_families", None), ("_refresh_canonical_node_evidence_statistics", None),
            ("_refresh_canonical_edge_evidence_statistics", None), ("_mark_prepared", None),
            ("mark_validating", None), ("validate_stage", None), ("mark_validated", None),
            ("execute_final_transaction", None), ("mark_failed_before_publication", None),
            ("_install_connection_signal_handlers", {}),
        ):
            monkeypatch.setattr(staged_ingestion, name, record(name, result))
        monkeypatch.setattr(staged_ingestion, "existing_stage_state", lambda *_a: state.stage_state)
        monkeypatch.setattr(staged_connection_telemetry, "run_with_staged_admission",
                            lambda _args, _authority, _telemetry, runner, **_kw: runner())
        monkeypatch.setattr(staged_prepared_refresh, "write_rust_direct_authority",
                            lambda _connection, claim: state.claims.append(claim))
        yield state


def test_rust_interface_owns_its_stage_identity_and_repository_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _harness(tmp_path, monkeypatch) as state:
        with pytest.raises(StorageSchemaError, match="owns its stage identity"):
            state.publish(stage_id="stage-caller-supplied")
        with pytest.raises(StorageSchemaError, match="does not match the configured repository"):
            run_staged_prepared_refresh(
                ("-d", "fixture"), state.live.witnessed, repository_name="rust-fixture", root_path="graph:x",
                authority=new_direct_authority(**_GENERATIONS), repository_identity="repo1:other",
                rust_target=_TARGET, connect=state.factory,
            )
        assert state.calls == [] and state.claims == []


@pytest.mark.parametrize("gates,message", (
    ((True, False), "retained coordinator publication authority"),
    ((True, True), "retained coordinator publication authority"),
    ((False, True), "retained portable publication history"),
))
def test_refresh_path_refuses_coordinator_or_portable_history_before_a_run(
    gates: tuple[bool, bool], message: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = _Publication(gates)
    with _harness(tmp_path, monkeypatch, connection) as state:
        with pytest.raises(StorageSchemaError, match=message):
            state.publish()
        assert state.calls == ["_install_connection_signal_handlers", "_ensure_repository"]
        assert (connection.commits, connection.rollbacks, connection.closed, state.claims) == (0, 1, 1, [])


def test_rust_publication_never_resumes_an_existing_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connection = _Publication()
    with _harness(tmp_path, monkeypatch, connection) as state:
        state.stage_state = "published"
        with pytest.raises(StorageSchemaError, match="stage was already used"):
            state.publish()
        assert "_create_run" not in state.calls and connection.commits == 0


def test_authority_is_written_after_the_final_transaction_under_one_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = _Publication()
    witness = PublicationPhaseWitness()
    with _harness(tmp_path, monkeypatch, connection) as state:
        summary = state.publish(witness)
        (claim,) = state.claims
        assert (summary.repository_id, summary.run_id, witness.phase) == (7, 41, PublicationPhase.COMMITTED)
        assert state.calls[-1] == "execute_final_transaction" and connection.commits == _FINAL_COMMIT
        assert (claim.repository_id, claim.run_id) == (7, 41)
        assert (claim.graph_id, claim.binding_id, claim.authority_kind) == (
            _TARGET.graph_id, _TARGET.binding_id, RUST_DIRECT_AUTHORITY_KIND)
        assert claim.generations.values() == tuple(_GENERATIONS.values())
        assert claim.witnessed_identity == state.live.controller.run_id


@pytest.mark.parametrize("rust_row", ((True,), (False,)))
def test_commit_unknown_reconciles_only_with_the_matching_rust_authority(
    rust_row: tuple[bool], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    publication, reconciliation = _Publication(fail_commit=_FINAL_COMMIT), _Reconciliation(rust_row)
    witness = PublicationPhaseWitness()
    with _harness(tmp_path, monkeypatch, publication, reconciliation) as state:
        if rust_row == (True,):
            assert state.publish(witness).run_id == 41
            assert (witness.phase, reconciliation.committed) == (PublicationPhase.COMMITTED, 1)
        else:
            with pytest.raises(StorageCommitUnknownError, match="commit is unknown"):
                state.publish(witness)
            # The run marker matched, but without its Rust authority the publication stays unsettled.
            assert (witness.phase, reconciliation.committed) == (PublicationPhase.RECONCILING, 0)
        (claim,) = state.claims
        assert reconciliation.rust_params == [claim.sql_params()]
        assert reconciliation.closed == 1 and publication.closed == 1


def _authority_row(graph: str = "rust-fixture") -> list[object]:
    return [7, RUST_DIRECT_AUTHORITY_KIND, 41, graph, _BINDING, *_GENERATIONS.values(),
            "rp1.0123456789abcdef", 1, "sha256:" + "5" * 64]


_QUERY = RustDirectEligibilityQuery("rust-fixture", _BINDING, repository_identity="repo1:rust-fixture")


@pytest.mark.parametrize("namespace,pointer,item_kind,basis,members,ambiguity", (
    ("rust.module", "/mod:outer", "mod", "complete_tree", "complete", 0),
    ("rust.trait", "/mod:outer/trait:Shape", "trait", "partial_tree_usable_scope", "error_incomplete", 0),
    ("rust.impl", "/impl:1", "impl", "complete_tree", "macro_incomplete", 0),
    ("rust.function", "/fn:run@2", "fn", "partial_tree_usable_scope", None, 2),
))
def test_locator_reads_four_item_kinds_and_preserves_incompleteness_and_ambiguity(
    namespace: str, pointer: str, item_kind: str, basis: str, members: str | None, ambiguity: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[dict[str, object]] = []
    node = ["Shape", basis, members, ambiguity, item_kind]

    def fetch(_connection: object, sql: str, params: dict[str, object]) -> tuple[object, ...]:
        sent.append(params)
        return ("on", "eligible", 41, [["src/lib.rs", 3, 9]], node, _authority_row())

    monkeypatch.setattr(postgres_rust_locations, "_execute_read_only_fetchone", fetch)
    key = rust_item_key(namespace, "src/lib.rs", pointer)
    result = postgres_rust_locations._read_rust_node_locations(object(), _QUERY, key, limit=1)
    assert (result.authority_status, result.run_id, result.has_more) == ("eligible", 41, False)
    assert [(loc.path, loc.start_line, loc.end_line) for loc in result.locations] == [("src/lib.rs", 3, 9)]
    assert result.node is not None
    assert (result.node.completeness_basis, result.node.member_list, result.node.name_ambiguity) == (
        basis, members, ambiguity)
    assert (sent[0]["kind"], sent[0]["pointer"], sent[0]["canonical_key"], sent[0]["window"]) == (
        namespace, pointer, key, 2)


@pytest.mark.parametrize("node_row,authority_row", (
    (["run", "complete_tree", None, 0, "trait"], _authority_row()),
    (["run", "inferred_tree", None, 0, "fn"], _authority_row()),
    (["run", "complete_tree", None, -1, "fn"], _authority_row()),
    (["run", "complete_tree", None, 0, "fn"], _authority_row("rust-other")),
    (["run", "complete_tree", None, 0, "fn"], _authority_row()[:-1] + ["unqualified"]),
))
def test_locator_refuses_mismatched_kind_or_malformed_or_unbound_authority(
    node_row: list[object], authority_row: list[object], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(postgres_rust_locations, "_execute_read_only_fetchone",
                        lambda *_a: ("on", "eligible", 41, [], node_row, authority_row))
    with pytest.raises(StorageSchemaError):
        postgres_rust_locations._read_rust_node_locations(
            object(), _QUERY, rust_item_key("rust.function", "src/lib.rs", "/fn:run"))


@pytest.mark.parametrize("namespace,pointer", (("rust.type", "/struct:S"), ("rust.macro", "/macro:m")))
def test_locator_is_bounded_to_the_four_adr_kinds(namespace: str, pointer: str) -> None:
    with pytest.raises(ValueError, match="invalid Rust location key"):
        postgres_rust_locations._read_rust_node_locations(
            object(), _QUERY, rust_item_key(namespace, "src/lib.rs", pointer))


def test_locator_statement_selects_only_current_observed_matching_item_evidence() -> None:
    sql = " ".join(postgres_rust_locations._LOCATIONS_SQL.split())
    for clause in (
        "n.last_seen_run_id = auth.run_id", "e.run_id = auth.run_id", "link.link_kind = 'observed'",
        "e.raw_kind = 'rust.item' AND raw.kind = 'rust.item'",
        "raw.payload_json -> 'metadata' ->> 'pointer' = %(pointer)s::text",
        "n.canonical_key = %(canonical_key)s::text AND n.kind = %(kind)s::text",
        "current_setting('transaction_read_only') = 'on'", "FROM eligible_rust_authority auth",
    ):
        assert clause in sql, clause
