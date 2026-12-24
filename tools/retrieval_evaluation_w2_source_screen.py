"""W2 source screen: the per-case source model and the ADR 0240 decision 4 pair checks (W2-BUILD-2).

The custodian's body-screen inputs ``cloe-w2-body-screen-inputs-v1`` are
``{"schema", "pending_ledger_sha256", "cases": {commitment: {"records": [...], "gold_locators": [...] | null}}}``.
Each record is exactly ``{"binding", "path", "eligible", "body"}``: a mixed-v1 binding alias, the record's
source-relative path, whether it belongs to the case's eligible body set (only ``core`` or ``companion``), and the body
file's path under an explicit body root, or ``null`` when the custodian could not read it. Each gold locator is
exactly ``{"binding", "path"}``; a ``null`` list or a ``null`` entry is a missing gold locator.

**Basis.** The three bases are disjoint by construction, because a screened body is an eligible record's body:

- ``body_screen``: both sides have at least one screened body (an eligible record whose body is readable, non-empty,
  at most 256 KiB and NUL-free UTF-8, the prior screen's gate). These are the pairs the prior screen measured.
- ``identity_screen``: both sides have eligible records, but at least one side has no screened body.
- ``no_source_records``: at least one side has no eligible record.

**Checks.** Content-digest checks feed ``exact``; path, gold-locator and trigram checks feed ``near_source``.

- ``body_screen``: the prior screen, ported: exact body digest and trigram similarity over the screened bodies.
- ``identity_screen``: exact and normalized content digests, ``(binding, path)`` identity and gold-locator identity
  over every record of both cases, plus trigram similarity over every available (screenable) body in any binding.
- ``no_source_records``: the same without trigram similarity.

Empty bodies are not compared by digest. Trigram similarity is the Jaccard index of word-token trigrams (NFKC,
case-folded) at the prior screen's 0.8 threshold. A status is ``overlap`` when one of its checks matches. When any
check that applies to the pair's basis cannot be computed (an unreadable record or a missing gold locator), every
status that is not ``overlap`` is ``unresolved``. Otherwise it is ``distinct``. ``(binding, path)`` and gold-locator
identity apply only to ``identity_screen`` and ``no_source_records`` pairs.

**Generated records (ADR 0240 amendment of 2026-12-13).** A record whose path has a component exactly equal to
``generated`` is a build output outside the pinned fixture tree. It must be declared ``eligible: false`` with
``body: null`` (otherwise ``w2_attestation:generated_record``). It is excluded from the readability requirement, from
body screening and from content (exact, normalized and trigram) comparison, but it still takes part in
``(binding, path)`` identity, and gold locators are unaffected. Every other record keeps the rules above.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import os
from pathlib import Path
import re
import stat
from typing import Any
import unicodedata

from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_supplement_primitives import check_keys, digest_bytes, fail, require, safe_relative_path, strict_json

SCREEN_INPUTS_SCHEMA = "cloe-w2-body-screen-inputs-v1"
BASES: tuple[str, ...] = ("body_screen", "identity_screen", "no_source_records")
STATUSES: tuple[str, ...] = ("distinct", "overlap", "unresolved")
BINDINGS: tuple[str, ...] = ("companion", "core", "feeds", "mailbox")
BODY_BINDINGS: tuple[str, ...] = ("companion", "core")
MAX_SCREEN_BODY_BYTES = 256 * 1024
MAX_RECORD_BYTES = 16 * 1024 * 1024
MAX_RECORDS_PER_CASE = 4096
SHINGLE_TOKENS = 3
THRESHOLD_NUMERATOR = 4
THRESHOLD_DENOMINATOR = 5
GENERATED_COMPONENT = "generated"
SCREEN_PARAMETERS: dict[str, Any] = {
    "bindings": list(BINDINGS),
    "body_bindings": list(BODY_BINDINGS),
    "generated_component": GENERATED_COMPONENT,
    "max_record_bytes": MAX_RECORD_BYTES,
    "max_screen_body_bytes": MAX_SCREEN_BODY_BYTES,
    "normalization": "utf8_nfkc_casefold_collapsed_whitespace",
    "shingle_tokens": SHINGLE_TOKENS,
    "similarity": "jaccard",
    "threshold": {"denominator": THRESHOLD_DENOMINATOR, "numerator": THRESHOLD_NUMERATOR},
    "tokenizer": "utf8_nfkc_casefold_word",
}

_WORD = re.compile(r"\w+")


def screen_text(raw: bytes) -> str | None:
    """The prior screen's body gate: non-empty, at most 256 KiB, NUL-free, strict UTF-8."""
    if not raw or len(raw) > MAX_SCREEN_BODY_BYTES or b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def shingles(text: str) -> frozenset[str]:
    """Token trigrams of the NFKC, case-folded word tokens (a shorter token run is one shingle)."""
    tokens = _WORD.findall(unicodedata.normalize("NFKC", text).casefold())
    if len(tokens) < SHINGLE_TOKENS:
        return frozenset({" ".join(tokens)}) if tokens else frozenset()
    return frozenset(" ".join(tokens[index:index + SHINGLE_TOKENS])
                     for index in range(len(tokens) - SHINGLE_TOKENS + 1))


def similar(left: frozenset[str], right: frozenset[str]) -> bool:
    """Jaccard similarity at or above the prior screen's 0.8 threshold, in exact integer arithmetic."""
    union = len(left | right)
    return union > 0 and THRESHOLD_DENOMINATOR * len(left & right) >= THRESHOLD_NUMERATOR * union


def _normalized_digest(raw: bytes) -> str | None:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return digest_bytes(raw) if raw else None
    normalized = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    return digest_bytes(normalized.encode("utf-8")) if normalized else None


@dataclass(frozen=True)
class SourceRecord:
    binding: str
    path: str
    eligible: bool
    raw_digest: str | None
    exact: str | None
    normalized: str | None
    grams: frozenset[str] | None
    generated: bool = False


def is_generated_path(path: str) -> bool:
    """True when a canonical relative path has a ``/``-separated component exactly equal to ``generated``."""
    return GENERATED_COMPONENT in path.split("/")


@dataclass(frozen=True)
class SourceCase:
    records: tuple[SourceRecord, ...]
    gold: frozenset[tuple[str, str]]
    gold_complete: bool

    @property
    def eligible(self) -> bool:
        return any(record.eligible for record in self.records)

    @property
    def readable(self) -> bool:
        return all(record.raw_digest is not None for record in self.records if not record.generated)

    @property
    def screened(self) -> tuple[SourceRecord, ...]:
        return tuple(record for record in self.records if record.eligible and record.grams is not None)

    @property
    def available(self) -> tuple[frozenset[str], ...]:
        return tuple(record.grams for record in self.records if record.grams is not None)

    def values(self, field: str) -> frozenset[Any]:
        return frozenset(value for record in self.records if (value := getattr(record, field)) is not None)

    @property
    def paths(self) -> frozenset[tuple[str, str]]:
        return frozenset((record.binding, record.path) for record in self.records)


def read_body(root: Path, relative: str) -> bytes | None:
    """Read one body file under ``root`` without following links; ``None`` when it is not a readable regular file."""
    parts = relative.split("/")
    leaf = root
    try:
        for part in parts:
            leaf = leaf / part
            if leaf.is_symlink():
                return None
        descriptor = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        status = os.fstat(descriptor)
        if not stat.S_ISREG(status.st_mode) or status.st_size > MAX_RECORD_BYTES:
            return None
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(MAX_RECORD_BYTES + 1)
        return raw if len(raw) <= MAX_RECORD_BYTES else None
    except OSError:
        return None
    finally:
        os.close(descriptor)


def _read_record(value: object, load: Callable[[str], bytes | None]) -> SourceRecord:
    record = check_keys(value, ("binding", "path", "eligible", "body"), "w2_attestation:record")
    binding, eligible, body = record["binding"], record["eligible"], record["body"]
    require(binding in BINDINGS and type(eligible) is bool and (not eligible or binding in BODY_BINDINGS),
            "w2_attestation:record_shape")
    path = safe_relative_path(record["path"])
    if is_generated_path(path):
        require(eligible is False and body is None, "w2_attestation:generated_record")
        return SourceRecord(binding, path, False, None, None, None, None, generated=True)
    raw = load(safe_relative_path(body)) if body is not None else None
    if raw is None:
        return SourceRecord(binding, path, eligible, None, None, None, None)
    text = screen_text(raw)
    return SourceRecord(binding, path, eligible, digest_bytes(raw), digest_bytes(raw) if raw else None,
                        _normalized_digest(raw), shingles(text) if text is not None else None)


def _read_gold(value: object) -> tuple[frozenset[tuple[str, str]], bool]:
    if value is None:
        return frozenset(), False
    if not isinstance(value, list):
        fail("w2_attestation:gold_shape")
    known = set()
    for entry in value:
        if entry is None:
            continue
        locator = check_keys(entry, ("binding", "path"), "w2_attestation:gold")
        require(locator["binding"] in BINDINGS, "w2_attestation:gold_shape")
        known.add((locator["binding"], safe_relative_path(locator["path"])))
    return frozenset(known), None not in value


def read_screen_inputs(raw: bytes, *, ledger_sha256: str, commitments: frozenset[str],
                       body_root: Path) -> dict[str, SourceCase]:
    """The custodian's per-commitment source records and gold locators, with bodies read under ``body_root``."""
    document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES),
                          ("schema", "pending_ledger_sha256", "cases"), "w2_attestation:screen_inputs")
    require(document["schema"] == SCREEN_INPUTS_SCHEMA and document["pending_ledger_sha256"] == ledger_sha256,
            "w2_attestation:screen_inputs_scope")
    cases = document["cases"]
    require(isinstance(cases, dict) and set(cases) == commitments, "w2_attestation:screen_inputs_census")
    load = lru_cache(maxsize=None)(lambda relative: read_body(body_root, relative))
    out = {}
    for commitment in sorted(cases):
        case = check_keys(cases[commitment], ("records", "gold_locators"), "w2_attestation:case")
        records = case["records"]
        require(isinstance(records, list) and len(records) <= MAX_RECORDS_PER_CASE, "w2_attestation:case_shape")
        gold, complete = _read_gold(case["gold_locators"])
        out[commitment] = SourceCase(tuple(_read_record(record, load) for record in records), gold, complete)
    return out


@dataclass(frozen=True)
class PairStatus:
    """One pair's attested basis and source statuses."""

    basis: str
    exact: str
    near_source: str

    def to_dict(self) -> dict[str, str]:
        return {"basis": self.basis, "exact": self.exact, "near_source": self.near_source}


def _status(match: bool, uncomputable: bool) -> str:
    if match:
        return "overlap"
    return "unresolved" if uncomputable else "distinct"


def classify(left: SourceCase, right: SourceCase) -> PairStatus:
    """Apply the ADR 0240 decision 4 basis and status rules to one pair."""
    if left.screened and right.screened:
        exact = bool({record.exact for record in left.screened} & {record.exact for record in right.screened})
        near = any(similar(a.grams, b.grams) for a, b in product(left.screened, right.screened)
                   if a.grams is not None and b.grams is not None)
        return PairStatus("body_screen", _status(exact, False), _status(near, False))
    basis = "identity_screen" if left.eligible and right.eligible else "no_source_records"
    uncomputable = not (left.readable and right.readable and left.gold_complete and right.gold_complete)
    exact = bool(left.values("exact") & right.values("exact") or left.values("normalized") & right.values("normalized"))
    near = bool(left.paths & right.paths or left.gold & right.gold)
    if basis == "identity_screen" and not near:
        near = any(similar(a, b) for a, b in product(left.available, right.available))
    return PairStatus(basis, _status(exact, uncomputable), _status(near, uncomputable))
