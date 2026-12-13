"""Maintainer approval records for the W2 custody CLI (W2-BUILD-12; prompter ruling (e) of 2026-12-13).

The custodian writes one small JSON record per approved step, ``cloe-w2-custody-approval-v1``:
``{"schema": ..., "step": <step>, "approved": {<field>: "sha256:<64 hex>", ...}}``. The CLI never writes one. A
record is strict JSON of at most 64 KiB, read as a regular file without following a final link; its ``approved``
keys must be exactly the digest fields ``APPROVAL_FIELDS`` names for its step, which for steps 3 to 9 are exactly
the digests that step prints (ruling (d)).

Each subcommand requires exactly the approvals ``PREREQUISITES`` lists, one record per step: a missing one refuses
with ``w2_approval:missing``, an extra or repeated one with ``w2_approval:unexpected``, a malformed one with
``w2_approval:encoding`` and an unknown step with ``w2_approval:step``. A subcommand then checks every document it
consumes against the approved digest (``w2_approval:digests``), or uses the approved digest as the expected pin of a
reader that refuses on its own. The ``grade`` record is the maintainer's acceptance of step 9 and no step consumes it.

**Step 4b and iteration (W2-RERUN-5).** ``cells`` consumes ``select``, ``setup`` and ``witness`` and its record names
``cell_feasibility_sha256`` and ``cell_exclusions_sha256``. ``select`` at iteration ``k > 1`` consumes ``intake`` and
the previous iteration's ``cells`` (``ITERATED_PREREQUISITES``), whose ``cell_exclusions_sha256`` names the exclusions
it takes. The ``seal`` consumes the final, feasible ``cells``. The seal also reads the ``cells`` records of the earlier
iterations one by one (``read_step_approval``), and ``prior_cells`` requires them to pin every earlier record and the
exclusions document each one handed on (``w2_approval:{missing,unexpected,digests}``). The read-only ``diagnose``
gates its own approvals and is in none of these tables.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Any

from retrieval_evaluation_w2_bounded_cli import read_input
from retrieval_supplement_primitives import SupplementError, check_keys, digest_bytes, is_digest, require, strict_json

APPROVAL_SCHEMA = "cloe-w2-custody-approval-v1"
MAX_APPROVAL_BYTES = 64 * 1024
APPROVAL_FIELDS: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "intake": ("pair_ledger_sha256", "source_attestation_sha256"),
    "select": ("selection_sha256", "catalog_sha256"),
    "setup": ("setup_record_sha256", "destinations_sha256"),
    "witness": ("exposure_sha256", "witness_evidence_sha256"),
    "cells": ("cell_feasibility_sha256", "cell_exclusions_sha256"),
    "seal": ("binding_sha256",),
    "admit": ("admission_sha256", "setup_cost_sha256", "stale_controls_sha256"),
    "grant": ("grant_sha256",),
    "rank": ("grant_sha256", "rank_exit_sha256"),
    "release": ("release_sha256", "teardown_sha256", "setup_cost_sha256", "stale_controls_sha256"),
    "grade": ("grade_exit_sha256", "scorecard_sha256"),
})
PREREQUISITES: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "intake": (),
    "select": ("intake",),
    "setup": ("select",),
    "witness": ("select", "setup"),
    "cells": ("select", "setup", "witness"),
    "seal": ("intake", "select", "setup", "witness", "cells"),
    "admit": ("seal", "setup"),
    "grant": ("seal", "admit"),
    "rank": ("grant",),
    "release": ("seal", "admit", "rank"),
    "grade": ("release",),
})
ITERATED_PREREQUISITES: Mapping[str, tuple[str, ...]] = MappingProxyType({"select": ("intake", "cells")})


def read_approval(raw: bytes) -> tuple[str, dict[str, str]]:
    """One record's step and approved digests; every shape error is ``w2_approval:encoding`` or ``:step``."""
    try:
        require(type(raw) is bytes and len(raw) <= MAX_APPROVAL_BYTES, "w2_approval:encoding")
        record = check_keys(strict_json(raw, maximum_bytes=MAX_APPROVAL_BYTES), ("schema", "step", "approved"),
                            "w2_approval_record")
    except (SupplementError, ValueError):
        raise SupplementError("w2_approval:encoding") from None
    require(record["schema"] == APPROVAL_SCHEMA and type(record["step"]) is str
            and type(record["approved"]) is dict, "w2_approval:encoding")
    step = record["step"]
    require(step in APPROVAL_FIELDS, "w2_approval:step")
    approved: dict[str, Any] = record["approved"]
    require(set(approved) == set(APPROVAL_FIELDS[step]) and all(is_digest(value) for value in approved.values()),
            "w2_approval:encoding")
    return step, dict(approved)


def _read(path: Path) -> tuple[str, dict[str, str]]:
    try:
        raw = read_input(path)
    except (OSError, SupplementError):
        raise SupplementError("w2_approval:encoding") from None
    return read_approval(raw)


def require_approvals(paths: Sequence[Path], step: str, *, iteration: int = 1) -> dict[str, dict[str, str]]:
    """The approved digests of exactly ``step``'s prerequisite steps (its iterated set when ``iteration > 1``)."""
    needed = ITERATED_PREREQUISITES[step] if iteration > 1 and step in ITERATED_PREREQUISITES else PREREQUISITES[step]
    found: dict[str, dict[str, str]] = {}
    for path in paths:
        name, approved = _read(path)
        require(name in needed and name not in found, "w2_approval:unexpected")
        found[name] = approved
    require(set(found) == set(needed), "w2_approval:missing")
    return found


def read_step_approval(path: Path, step: str) -> dict[str, str]:
    """One record that must be ``step``'s (``w2_approval:unexpected`` otherwise)."""
    name, approved = _read(path)
    require(name == step, "w2_approval:unexpected")
    return approved


def prior_cells(records: Sequence[bytes], paths: Sequence[Path], consumed_sha256: str) -> None:
    """Earlier iterations' records against their ``cells`` approvals, in iteration order.

    Approval ``j`` must name record ``j``'s digest and the exclusions document that record handed on: record ``j + 1``'s
    ``prior_exclusions_sha256``, or for the last earlier record the final selection's consumed document.
    """
    require(len(paths) >= len(records), "w2_approval:missing")
    require(len(paths) == len(records), "w2_approval:unexpected")
    approved = [read_step_approval(path, "cells") for path in paths]
    if not records:
        return
    handed: list[object] = []
    for raw in records[1:]:
        try:
            record = strict_json(raw)
        except SupplementError:
            record = None
        handed.append(record.get("prior_exclusions_sha256") if isinstance(record, dict) else None)
    handed.append(consumed_sha256)
    for raw, record, following in zip(records, approved, handed, strict=True):
        require(digest_bytes(raw) == record["cell_feasibility_sha256"]
                and following == record["cell_exclusions_sha256"], "w2_approval:digests")


def approved_bytes(approvals: Mapping[str, Mapping[str, str]], step: str, field: str, raw: bytes) -> bytes:
    """``raw`` itself, after its digest is required to be the one ``step``'s approval names for ``field``."""
    require(type(raw) is bytes and digest_bytes(raw) == approvals[step][field], "w2_approval:digests")
    return raw


def approved_value(approvals: Mapping[str, Mapping[str, str]], step: str, field: str, value: object) -> None:
    """A computed digest must be the one ``step``'s approval names for ``field``."""
    require(value == approvals[step][field], "w2_approval:digests")
