"""Storage exceptions shared across storage helper modules."""

from __future__ import annotations

__all__ = (
    "StaleExpectedPublication",
    "StorageCommitUnknownError",
    "StorageSchemaError",
)


class StaleExpectedPublication(ValueError):
    """A pinned read observed a different accepted publication."""


class StorageSchemaError(ValueError):
    """Raised when migration resources are missing or malformed."""


class StorageCommitUnknownError(StorageSchemaError):
    """Raised when staged publication commit status is indeterminate."""

    is_commit_unknown: bool = True
