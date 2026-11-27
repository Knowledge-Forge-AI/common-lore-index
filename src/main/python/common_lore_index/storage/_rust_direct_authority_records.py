"""Validated values for PostgreSQL Rust publication authority."""

from __future__ import annotations

from dataclasses import dataclass
import re

from common_lore_index.storage._rust_direct_authority_sql import _GEN_COLS
from common_lore_index.storage.authority import (
    PublicationGenerations,
    _GENERATION_PATTERNS,
)
from common_lore_index.storage.errors import StorageSchemaError
from common_lore_index.storage.repository_identity import validate_repository_identity

RUST_DIRECT_AUTHORITY_KIND = "rust-direct-v1"
_BIGINT_MAX = 2**63 - 1
_GRAPH_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}\Z")
_BINDING_ID_RE = re.compile(r"bind1:[0-9a-f]{64}\Z")
_WITNESSED_IDENTITY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_CENSUS_SHA256_RE = re.compile(r"sha256:[0-9a-f]{64}\Z")


class RustDirectAuthorityError(StorageSchemaError):
    """Sanitized categorical refusal for Rust direct authority operations."""

    def __init__(self, code: str, detail: str) -> None:
        self.code, self.detail = code, detail
        super().__init__(f"{code}: {detail}")


@dataclass(frozen=True)
class CompletedRunCensus:
    completed_run_count: int
    max_completed_run_id: int
    completed_run_census_sha256: str

    def validate(self) -> CompletedRunCensus:
        c = "invalid_completed_run_census"
        _positive_bigint(self.completed_run_count, "completed_run_count", c)
        _positive_bigint(self.max_completed_run_id, "max_completed_run_id", c)
        _match_text(
            self.completed_run_census_sha256,
            _CENSUS_SHA256_RE,
            "completed_run_census_sha256",
            c,
        )
        return self


@dataclass(frozen=True)
class RustDirectAuthorityClaim:
    repository_id: int
    run_id: int
    graph_id: str
    binding_id: str
    generations: PublicationGenerations
    witnessed_identity: str
    authority_kind: str = RUST_DIRECT_AUTHORITY_KIND

    def validate(self) -> RustDirectAuthorityClaim:
        _validate_authority_fields(self, "invalid_authority_claim")
        return self

    def sql_params(self) -> dict[str, object]:
        self.validate()
        return {
            "repository_id": self.repository_id,
            "authority_kind": self.authority_kind,
            "run_id": self.run_id,
            "graph_id": self.graph_id,
            "binding_id": self.binding_id,
            **dict(zip(_GEN_COLS, self.generations.values(), strict=True)),
            "witnessed_identity": self.witnessed_identity,
        }


@dataclass(frozen=True)
class RustDirectAuthorityRecord:
    repository_id: int
    authority_kind: str
    run_id: int
    graph_id: str
    binding_id: str
    generations: PublicationGenerations
    witnessed_identity: str
    completed_run_count: int
    completed_run_census_sha256: str

    def validate(self) -> RustDirectAuthorityRecord:
        c = "malformed_authority_row"
        _validate_authority_fields(self, c)
        _positive_bigint(self.completed_run_count, "completed_run_count", c)
        _match_text(
            self.completed_run_census_sha256,
            _CENSUS_SHA256_RE,
            "completed_run_census_sha256",
            c,
        )
        return self

    def pin_query(
        self, *, repository_identity: str | None = None
    ) -> RustDirectEligibilityQuery:
        self.validate()
        return RustDirectEligibilityQuery(
            graph_id=self.graph_id,
            binding_id=self.binding_id,
            repository_id=self.repository_id,
            repository_identity=repository_identity,
            authority_kind=self.authority_kind,
            expected_run_id=self.run_id,
            expected_generations=self.generations,
            expected_witnessed_identity=self.witnessed_identity,
            expected_completed_run_count=self.completed_run_count,
            expected_completed_run_census_sha256=self.completed_run_census_sha256,
        ).validate()


@dataclass(frozen=True)
class RustDirectEligibilityQuery:
    graph_id: str
    binding_id: str
    repository_id: int | None = None
    repository_identity: str | None = None
    authority_kind: str = RUST_DIRECT_AUTHORITY_KIND
    expected_run_id: int | None = None
    expected_generations: PublicationGenerations | None = None
    expected_witnessed_identity: str | None = None
    expected_completed_run_count: int | None = None
    expected_completed_run_census_sha256: str | None = None
    expected_config_generation: str | None = None

    def validate(self) -> RustDirectEligibilityQuery:
        c = "invalid_eligibility_query"
        if self.repository_id is None and self.repository_identity is None:
            raise RustDirectAuthorityError(
                c, "repository_id or repository_identity is required"
            )
        if self.repository_id is not None:
            _positive_bigint(self.repository_id, "repository_id", c)
        if self.repository_identity is not None:
            _repository_identity(self.repository_identity, c)
        _authority_kind(self.authority_kind, c)
        _match_text(self.graph_id, _GRAPH_ID_RE, "graph_id", c)
        _match_text(self.binding_id, _BINDING_ID_RE, "binding_id", c)
        for label, val in (
            ("expected_run_id", self.expected_run_id),
            ("expected_completed_run_count", self.expected_completed_run_count),
        ):
            if val is not None:
                _positive_bigint(val, label, c)
        if self.expected_generations is not None:
            _generations(self.expected_generations, c)
        if self.expected_config_generation is not None:
            _match_text(
                self.expected_config_generation,
                _GENERATION_PATTERNS["config_generation"],
                "config_generation",
                c,
            )
            if (
                self.expected_generations is not None
                and self.expected_config_generation
                != self.expected_generations.config_generation
            ):
                raise RustDirectAuthorityError(
                    c, "configuration generation does not match the full pin"
                )
        if self.expected_witnessed_identity is not None:
            _match_text(
                self.expected_witnessed_identity,
                _WITNESSED_IDENTITY_RE,
                "witnessed_identity",
                c,
                no_double_dash=True,
            )
        if self.expected_completed_run_census_sha256 is not None:
            _match_text(
                self.expected_completed_run_census_sha256,
                _CENSUS_SHA256_RE,
                "expected_completed_run_census_sha256",
                c,
            )
        return self

    def sql_params(self) -> dict[str, object]:
        self.validate()
        gen_vals = (
            (None, None, None, None)
            if self.expected_generations is None
            else self.expected_generations.values()
        )
        return {
            "repository_id": self.repository_id,
            "repository_identity": self.repository_identity,
            "authority_kind": self.authority_kind,
            "graph_id": self.graph_id,
            "binding_id": self.binding_id,
            "expected_run_id": self.expected_run_id,
            **{f"expected_{k}": v for k, v in zip(_GEN_COLS, gen_vals, strict=True)},
            "expected_config_generation": self.expected_config_generation
            or gen_vals[1],
            "expected_witnessed_identity": self.expected_witnessed_identity,
            "expected_completed_run_count": self.expected_completed_run_count,
            "expected_completed_run_census_sha256": self.expected_completed_run_census_sha256,
        }


@dataclass(frozen=True)
class RustDirectEligibilityResult:
    eligible: bool
    status: str
    repository_id: int | None
    authority: RustDirectAuthorityRecord | None
    current_census: CompletedRunCensus | None


def _validate_authority_fields(
    obj: RustDirectAuthorityClaim | RustDirectAuthorityRecord, code: str
) -> None:
    _positive_bigint(obj.repository_id, "repository_id", code)
    _positive_bigint(obj.run_id, "run_id", code)
    _authority_kind(obj.authority_kind, code)
    _match_text(obj.graph_id, _GRAPH_ID_RE, "graph_id", code)
    _match_text(obj.binding_id, _BINDING_ID_RE, "binding_id", code)
    _generations(obj.generations, code)
    _match_text(
        obj.witnessed_identity,
        _WITNESSED_IDENTITY_RE,
        "witnessed_identity",
        code,
        no_double_dash=True,
    )


def _authority_kind(value: object, code: str) -> str:
    if not isinstance(value, str) or value != RUST_DIRECT_AUTHORITY_KIND:
        raise RustDirectAuthorityError(code, "unsupported Rust authority kind")
    return value


def _positive_bigint(value: object, label: str, code: str) -> int:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 0 < value <= _BIGINT_MAX
    ):
        raise RustDirectAuthorityError(code, f"invalid {label}")
    return value


def _match_text(
    value: object,
    pattern: re.Pattern[str],
    label: str,
    code: str,
    *,
    no_double_dash: bool = False,
) -> str:
    if (
        not isinstance(value, str)
        or pattern.fullmatch(value) is None
        or (no_double_dash and "--" in value)
    ):
        raise RustDirectAuthorityError(code, f"invalid {label}")
    return value


def _generations(value: object, code: str) -> PublicationGenerations:
    if not isinstance(value, PublicationGenerations):
        raise RustDirectAuthorityError(code, "invalid publication generations")
    try:
        return value.validate()
    except ValueError as error:
        raise RustDirectAuthorityError(
            code, "invalid publication generations"
        ) from error


def _repository_identity(value: object, code: str) -> str:
    if not isinstance(value, str) or "\n" in value or "\r" in value:
        raise RustDirectAuthorityError(code, "invalid repository_identity")
    try:
        return validate_repository_identity(value)
    except StorageSchemaError as error:
        raise RustDirectAuthorityError(code, "invalid repository_identity") from error
