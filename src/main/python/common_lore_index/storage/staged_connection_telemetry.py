"""Open source-controlled staged-ingestion connections with optional telemetry."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import psycopg

from common_lore_index.runtime.maintenance import maintenance_activity
from common_lore_index.storage._staged_ingestion_authority import IngestionAuthority

from common_lore_index.storage.backend_ownership import ConnectionRole
from common_lore_index.storage.backend_telemetry import (
    BackendTelemetry,
    ConnectionTelemetryError,
)
from common_lore_index.storage.errors import StorageSchemaError

from common_lore_index.storage.main import LoadSummary
from common_lore_index.storage.readback_credentials import psycopg_connection_params
from common_lore_index.storage.readback_driver import _psycopg_connection_params_from_psql_args

__all__ = [
    "close_owned_connection", "open_owned_connection", "run_with_staged_admission",
    "staged_connection_params",
]


def open_owned_connection(
    connection_factory: Callable[..., Any],
    params: Mapping[str, object],
    *,
    role: ConnectionRole,
    telemetry: BackendTelemetry | None,
) -> Any:
    """Open one source-controlled connection and register it before SQL."""

    try:
        connection = connection_factory(**params)
    except BaseException as error:
        if isinstance(error, Exception):
            _record_connection_failure(telemetry, role)
        raise
    if telemetry is None:
        return connection
    try:
        return telemetry.track(connection, role)
    except ConnectionTelemetryError as error:
        raise StorageSchemaError("backend ownership telemetry failed") from error


def close_owned_connection(connection: Any) -> None:
    """Close one staged connection without exposing telemetry transport errors."""

    try:
        connection.close()
    except ConnectionTelemetryError as error:
        raise StorageSchemaError("backend ownership telemetry failed") from error


def _record_connection_failure(
    telemetry: BackendTelemetry | None,
    role: ConnectionRole,
) -> None:
    if telemetry is None:
        return
    try:
        telemetry.connection_failed(role)
    except ConnectionTelemetryError as error:
        raise StorageSchemaError("backend ownership telemetry failed") from error

def staged_connection_params(psql_args: Sequence[str], *, password: str | None) -> dict[str, str]:
    """Use an explicit configured credential or preserve libpq's ambient authority."""
    return psycopg_connection_params(_psycopg_connection_params_from_psql_args(psql_args), password)


def run_with_staged_admission(
    psql_args: Sequence[str],
    authority: IngestionAuthority,
    backend_telemetry: BackendTelemetry | None,
    runner: Callable[[], LoadSummary],
    *,
    password: str | None = None,
) -> LoadSummary:
    authority.validate()
    if backend_telemetry is not None and authority.execution_mode != "direct":
        raise StorageSchemaError("backend ownership telemetry requires direct mode")
    params = staged_connection_params(psql_args, password=password)
    try:
        with maintenance_activity(
            lambda: open_owned_connection(
                psycopg.connect,
                params,
                role=ConnectionRole.DIRECT_MAINTENANCE_ADMISSION,
                telemetry=backend_telemetry,
            )
        ):
            return runner()
    except psycopg.Error as error:
        raise StorageSchemaError("staged PostgreSQL connection failed") from error
