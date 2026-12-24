"""Direct PostgreSQL publication of already witnessed staged rows."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from common_lore_index.canonicalization.rust_pilot_family import WitnessedCanonicalization
from common_lore_index.storage.backend_telemetry import BackendTelemetry
from common_lore_index.storage.errors import StorageSchemaError
from common_lore_index.storage.main import LoadSummary
from common_lore_index.storage.rust_direct_authority import (
    RustDirectAuthorityClaim, RustDirectEligibilityQuery, write_rust_direct_authority,
)
from common_lore_index.storage.staged_rows import PreparedStageRows, build_staged_rows
from common_lore_index.storage.staging_observability import StagingMeasurements

if TYPE_CHECKING:
    from common_lore_index.storage.publication_fencing import PublicationHandoff
    from common_lore_index.storage.publication_phase_witness import PublicationPhaseWitness
    from common_lore_index.storage.staged_ingestion import IngestionAuthority

_DEFAULT_STAGE_TTL = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class RustPreparedTarget:
    """Configured graph and source for the explicit Rust publication route."""

    graph_id: str
    binding_id: str
    repository_identity: str

    def validate(self) -> None:
        RustDirectEligibilityQuery(
            graph_id=self.graph_id, binding_id=self.binding_id, repository_identity=self.repository_identity,
        ).validate()


@dataclass(frozen=True, slots=True)
class _RustPreparedAuthority:
    target: RustPreparedTarget
    witnessed: WitnessedCanonicalization
    prepared: PreparedStageRows

    def validate_binding(self, observations: Sequence[object], prepared: PreparedStageRows) -> None:
        if self.prepared is not prepared or observations is not self.witnessed.observations:
            raise StorageSchemaError("Rust authority requires its own witnessed staged rows")

    def check_repository(self, connection: Any, repository_id: int) -> None:
        row = connection.execute(
            "SELECT EXISTS (SELECT 1 FROM public.graph_publication_authority WHERE repository_id = %s), "
            "EXISTS (SELECT 1 FROM public.runs WHERE repository_id = %s "
            "AND execution_route IS NOT NULL)",
            (repository_id, repository_id),
        ).fetchone()
        if row == (False, True):
            raise StorageSchemaError("graph has retained portable publication history")
        if row != (False, False):
            raise StorageSchemaError("graph has retained coordinator publication authority")

    def claim(self, handoff: PublicationHandoff) -> RustDirectAuthorityClaim:
        return RustDirectAuthorityClaim(
            repository_id=handoff.merge.owner.repository_id,
            run_id=handoff.merge.run_id,
            graph_id=self.target.graph_id,
            binding_id=self.target.binding_id,
            generations=handoff.receipt.generations,
            witnessed_identity=self.witnessed._run.run_id,
        )

    def write(self, connection: Any, handoff: PublicationHandoff) -> None:
        if not self.witnessed.verify_live():
            raise StorageSchemaError("Rust pilot witness changed during publication")
        write_rust_direct_authority(connection, self.claim(handoff))

    def matches_reconciled_publication(self, connection: Any, handoff: PublicationHandoff) -> bool:
        claim = self.claim(handoff)
        return connection.execute(
            "SELECT EXISTS (SELECT 1 FROM public.rust_direct_authority "
            "WHERE repository_id = %(repository_id)s AND run_id = %(run_id)s "
            "AND authority_kind = %(authority_kind)s AND graph_id = %(graph_id)s "
            "AND binding_id = %(binding_id)s AND source_generation = %(source_generation)s "
            "AND config_generation = %(config_generation)s AND extractor_generation = %(extractor_generation)s "
            "AND canonicalizer_generation = %(canonicalizer_generation)s "
            "AND witnessed_identity = %(witnessed_identity)s)",
            claim.sql_params(),
        ).fetchone() == (True,)


def run_staged_prepared_refresh(
    psql_args: Sequence[str], witnessed: WitnessedCanonicalization, *,
    repository_name: str, root_path: str, authority: IngestionAuthority,
    repository_identity: str | None = None, git_commit: str | None = None,
    stage_id: str | None = None, stage_ttl: timedelta = _DEFAULT_STAGE_TTL,
    connect: Callable[..., Any] | None = None,
    backend_telemetry: BackendTelemetry | None = None,
    staging_measurements: StagingMeasurements | None = None,
    rust_target: RustPreparedTarget | None = None,
    password: str | None = None, publication_witness: PublicationPhaseWitness | None = None,
) -> LoadSummary:
    from common_lore_index.storage.staged_ingestion import (
        _run_staged_full_refresh_admitted, stage_id_for_authority,
    )
    from common_lore_index.storage.staged_connection_telemetry import run_with_staged_admission

    if type(witnessed) is not WitnessedCanonicalization:
        raise StorageSchemaError("invalid Rust pilot witness")
    if authority.execution_mode != "direct" or not witnessed.verify_live():
        raise StorageSchemaError("Rust pilot witness is not live or direct")
    if stage_ttl <= timedelta(0):
        raise ValueError("staged ingestion expiry must be positive")
    if rust_target is not None:
        if type(rust_target) is not RustPreparedTarget or rust_target.repository_identity != repository_identity:
            raise StorageSchemaError("Rust publication target does not match the configured repository")
        if stage_id is not None:
            raise StorageSchemaError("Rust publication owns its stage identity")
        rust_target.validate()
    resolved_stage_id = stage_id or stage_id_for_authority(authority)
    prepared: PreparedStageRows = build_staged_rows(
        witnessed.observations, repository_name=repository_name, stage_id=resolved_stage_id,
        staging_measurements=staging_measurements, witnessed=witnessed,
    )
    rust_authority = _RustPreparedAuthority(rust_target, witnessed, prepared) if rust_target is not None else None
    original = authority.before_publication

    def before_publication() -> None:
        if not witnessed.verify_live():
            raise StorageSchemaError("Rust pilot witness changed before publication")
        if original is not None:
            original()
        if not witnessed.verify_live():
            raise StorageSchemaError("Rust pilot witness changed during publication callback")

    try:
        fenced = replace(authority, before_publication=before_publication).validate()
    except BaseException:
        prepared.close()
        raise
    try:
        if not witnessed.verify_live():
            raise StorageSchemaError("Rust pilot witness changed before admission")
        return run_with_staged_admission(
            psql_args, fenced, backend_telemetry,
            lambda: _run_staged_full_refresh_admitted(
                psql_args, witnessed.observations, repository_name=repository_name,
                root_path=root_path, authority=fenced, repository_identity=repository_identity,
                git_commit=git_commit, stage_id=resolved_stage_id, stage_ttl=stage_ttl, connect=connect,
                password=password, publication_witness=publication_witness,
                backend_telemetry=backend_telemetry, staging_measurements=staging_measurements,
                prepared_override=prepared, rust_authority=rust_authority,
            ),
            password=password,
        )
    finally:
        prepared.close()


__all__ = ("run_staged_prepared_refresh",)
