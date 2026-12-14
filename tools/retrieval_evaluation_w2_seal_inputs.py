"""W2 seal inputs: custody files, exposed parties, step receipts and the live checkout (W2-BUILD-5).

**Custody files.** ``read_custody_file`` takes a ``Path`` that is absolute and equal to its ``realpath``, so no
component is a link and no ``..`` remains, then opens it with ``O_NOFOLLOW``, requires a regular file within the size
limit and returns its bytes. A parent swapped between that check and the open is an accepted residual: custody roots
are the custodian's private mode-0700 directories. A path reached through a linked prefix (``/tmp`` on macOS) is
refused, so the custodian passes resolved paths.

**``dispatch_run`` identifier.** A ``case_exposure`` party of kind ``dispatch_run`` is identified by ``sha256:`` and
the lowercase hex SHA-256 of the exact raw bytes of that dispatcher run's retained result record file. The sealer
reads each record itself (at most 16 MiB) and writes the identifier; it never accepts a supplied identifier, and a
record whose whole content is a digest is refused as a precomputed identifier. The roles are custody record v3's
(W2-SUPP-4): at least one ``cohort-author``, one ``direct-author`` and one of each supplement author role are
required. A record is refused twice in one role, and on both sides of either author pair (``SIDES``: the cohort and
direct sides, and the supplement A side, ``supplement-author`` and its review, and B side, the
``supplement-direct-*`` roles), so one run cannot stand for both authors. The precomputed check only catches an
obvious mistake; the protection is that the CLI takes paths, never identifiers.

**Step receipts.** ``cloe-w2-matched-step-receipt-v1`` is ``{schema, step, commit, tree, closure_sha256, outputs}``.
``commit`` and ``tree`` are the clean checkout's 40-hex ``HEAD`` and ``HEAD^{tree}``; ``closure_sha256`` digests the
canonical per-file digest map of ``matched_closure`` (``closure_sha256``). ``outputs`` has fixed keys per step:
``catalog`` (written here), and ``setup`` and ``witness``, which W2-BUILD-6 and W2-BUILD-7 must write. Every
``destinations_sha256`` is the freeze rule: the digest of the canonical bytes of the sorted ``[arm, generation,
digest]`` rows. The destinations document ``cloe-w2-matched-destinations-v1`` holds those 12 rows. The checkout is
always this module's own repository, never an argument.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import product
import os
from pathlib import Path
import re
import stat
import subprocess
from typing import Any

from retrieval_evaluation_matched_custody import REQUIRED_AUTHOR_ROLES
from retrieval_evaluation_matched_custody_supplement import (
    PARTY_KINDS_V3,
    SUPPLEMENT_AUTHOR_ROLES,
    SUPPLEMENT_AUTHOR_SIDES,
)
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_source_closure import source_digests
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_closure import matched_closure
from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    digest_bytes,
    fail,
    is_digest,
    require,
    strict_json,
)

REPO = Path(__file__).resolve().parents[1]
STEP_RECEIPT_SCHEMA = "cloe-w2-matched-step-receipt-v1"
DESTINATIONS_SCHEMA = "cloe-w2-matched-destinations-v1"
STEP_OUTPUTS: dict[str, tuple[str, ...]] = {
    "catalog": ("pair_ledger_sha256", "overlap_receipt_sha256", "selection_sha256", "source_projection_sha256",
                "catalog_sha256"),
    "setup": ("destinations_sha256",),
    "witness": ("catalog_sha256", "destinations_sha256", "exposure_sha256"),
}
DISPATCH_ROLES: tuple[str, ...] = tuple(role for role, kind in PARTY_KINDS_V3.items() if kind == "dispatch_run")
SIDES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("cohort-author", "cohort-author-review"), ("direct-author", "direct-author-review")), SUPPLEMENT_AUTHOR_SIDES)
MAX_RUN_RECORD_BYTES = 16 * 1024 * 1024
MAX_JOURNAL_BYTES = 64 * 1024 * 1024
_GIT_OBJECT = re.compile(r"[0-9a-f]{40}")
_DIGEST_TEXT = re.compile(rb"\A(?:sha256:)?[0-9a-f]{64}\Z", re.IGNORECASE)


def read_custody_file(path: object, maximum: int) -> bytes:
    """The bytes of one regular custody file named by an absolute, link-free ``Path``."""
    require(isinstance(path, Path) and path.is_absolute() and os.path.realpath(path) == str(path),
            "w2_seal:custody_file_path")
    try:
        descriptor = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        fail("w2_seal:custody_file")
    try:
        status = os.fstat(descriptor)
        require(stat.S_ISREG(status.st_mode) and status.st_size <= maximum, "w2_seal:custody_file")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(maximum + 1)
    finally:
        os.close(descriptor)
    require(len(raw) <= maximum, "w2_seal:custody_file")
    return raw


def run_record_identifier(path: object, *, input_code: str, precomputed_code: str) -> str:
    """A dispatch run's identifier: the digest of its retained run record, read here; never a supplied digest."""
    require(isinstance(path, Path), input_code)
    raw = read_custody_file(path, MAX_RUN_RECORD_BYTES)
    require(_DIGEST_TEXT.match(raw.strip()) is None, precomputed_code)
    return digest_bytes(raw)


def dispatch_run_parties(runs: Sequence[tuple[str, object]]) -> list[dict[str, Any]]:
    """``case_exposure`` parties for the authoring dispatch runs, each identified by its run record's digest."""
    parties: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for role, path in runs:
        require(role in DISPATCH_ROLES, "w2_seal:dispatch_run_role")
        identifier = run_record_identifier(path, input_code="w2_seal:dispatch_run_input",
                                           precomputed_code="w2_seal:dispatch_run_precomputed")
        require((role, identifier) not in seen, "w2_seal:dispatch_run_reused")
        seen.add((role, identifier))
        parties.append({"role": role, "kind": PARTY_KINDS_V3[role], "identifier": identifier, "tunes_retrieval": False})
    require(all(any(party["role"] == role for party in parties)
                for role in (*REQUIRED_AUTHOR_ROLES, *SUPPLEMENT_AUTHOR_ROLES)), "w2_seal:author_parties")
    for left, right in SIDES:
        require({identifier for role, identifier in seen if role in left}.isdisjoint(
            identifier for role, identifier in seen if role in right), "w2_seal:dispatch_run_reused")
    return parties


def member_journals(journals: Sequence[tuple[str, object]], council: Mapping[str, str]) -> dict[str, dict[str, str]]:
    """``council.members``: the disposition's model and effort and each member journal's digest."""
    named = dict(journals)
    require(len(named) == len(journals) and set(named) == set(council), "w2_seal:member_journals")
    return {name: {"model_effort": council[name],
                   "journal_sha256": digest_bytes(read_custody_file(named[name], MAX_JOURNAL_BYTES))}
            for name in sorted(named)}


def destinations_sha256(destinations: Mapping[tuple[str, int], str]) -> str:
    """The freeze's destination digest rule (``authenticate_matched_study``)."""
    return digest_bytes(canonical_bytes(sorted((arm, generation, value)
                                               for (arm, generation), value in destinations.items())))


def read_destinations(raw: bytes) -> dict[tuple[str, int], str]:
    """The 12 destination digests of ``cloe-w2-matched-destinations-v1``: sorted, distinct ``[arm, generation,
    digest]`` rows over the six W3 default arms and generations 1 and 2."""
    document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), ("schema", "destinations"),
                          "w2_seal:destinations")
    rows = document["destinations"]
    require(document["schema"] == DESTINATIONS_SCHEMA and raw == canonical_bytes(document, ascii_only=True)
            and isinstance(rows, list) and all(isinstance(row, list) and len(row) == 3 and type(row[0]) is str
                                               and type(row[1]) is int for row in rows), "w2_seal:destinations")
    destinations = {(row[0], row[1]): row[2] for row in rows}
    require(rows == sorted(rows, key=lambda row: (row[0], row[1])) and len(destinations) == len(rows)
            and set(destinations) == set(product(W3_DEFAULT_ARMS, (1, 2)))
            and all(is_digest(value) for value in destinations.values())
            and len(set(destinations.values())) == len(rows), "w2_seal:destinations")
    return destinations


def checkout_identity(repo: Path) -> tuple[str, str]:
    """The clean checkout's commit and tree; a dirty or untracked checkout refuses (``w2_seal:checkout_dirty``)."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

    def git(*args: str) -> str:
        try:
            result = subprocess.run(("git", "--no-optional-locks", "-C", str(repo), *args), stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=30, check=False, env=env)
            require(result.returncode == 0, "w2_seal:checkout")
            return result.stdout.decode("ascii")
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            fail("w2_seal:checkout")

    require(git("status", "--porcelain", "--untracked-files=all") == "", "w2_seal:checkout_dirty")
    parts = git("rev-parse", "HEAD", "HEAD^{tree}").split()
    require(len(parts) == 2 and all(_GIT_OBJECT.fullmatch(part) for part in parts), "w2_seal:checkout")
    return parts[0], parts[1]


def closure_digests(repo: Path) -> dict[str, str]:
    """Per-file digests of the live W2 matched closure: the freeze's ``candidate_closure_digests``."""
    return source_digests(matched_closure(repo))


def closure_sha256(digests: Mapping[str, str]) -> str:
    return digest_bytes(canonical_bytes(dict(digests), ascii_only=True))


def step_receipt(step: str, commit: str, tree: str, closure: str, outputs: Mapping[str, str]) -> bytes:
    """A canonical ASCII step receipt for ``step``."""
    require(step in STEP_OUTPUTS and set(outputs) == set(STEP_OUTPUTS[step]), "w2_seal:receipt_outputs")
    return canonical_bytes({"schema": STEP_RECEIPT_SCHEMA, "step": step, "commit": commit, "tree": tree,
                            "closure_sha256": closure, "outputs": dict(outputs)}, ascii_only=True)


def read_step_receipt(raw: bytes, step: str, *, commit: str, tree: str, closure: str) -> dict[str, str]:
    """A step receipt's outputs; it must name this step and the live commit, tree and closure."""
    receipt = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES),
                         ("schema", "step", "commit", "tree", "closure_sha256", "outputs"), "w2_seal:receipt")
    require(receipt["schema"] == STEP_RECEIPT_SCHEMA and receipt["step"] == step
            and raw == canonical_bytes(receipt, ascii_only=True), "w2_seal:receipt")
    outputs = check_keys(receipt["outputs"], STEP_OUTPUTS[step], "w2_seal:receipt_outputs")
    require(all(is_digest(value) for value in outputs.values()), "w2_seal:receipt_outputs")
    require((receipt["commit"], receipt["tree"]) == (commit, tree), "w2_seal:receipt_checkout")
    require(receipt["closure_sha256"] == closure, "w2_seal:receipt_closure")
    return dict(outputs)
