"""Measurement guest P: the section 5.3 disclosures of the W5 preflight diagnostic (ADR 0244).

None of these is a condition or part of the classification ``C``; they are counts the rank-blind review reads.

**The exclusion join (section 5.3).** A ``PairExclusion(canonical_key, source_binding_id, reason)`` names a node and a
binding, not a file. Every exclusion is joined to files by admission's own span-row selection: for each verified
representation with that canonical key and binding, ``select_span_row(representation, rows, run_id=pin.run_id)``
(``retrieval_public_text_admission.py:120``) over the span rows the preparation used gives one path, and the
exclusion covers ``(alias, path)`` where ``alias`` holds that binding id in the publication pair. For an exclusion
recorded for an admitted pair (``retrieval_public_text_descriptors.py:357,375``) that is exactly the pair's
``source_relative_path``, because admission took the path from the same call (``admission.py:176-179``). For one
recorded before admission it is the path selection picks, which gates G1-G3 never reach. A representation with no
selectable span row (gate G4, ``public_text_selected_evidence_missing``) yields no path, and a path outside the file
universe is no file of it: such an exclusion covers none. One that maps to several files covers each. The inputs are
the representation report and span rows of P's single rank-text read, so the join needs no new access.
"""

from collections import Counter
from collections.abc import Iterable
from hashlib import sha256
from typing import Any

from retrieval_public_text_admission import select_span_row
from retrieval_public_text_contracts import MAINTAINED_REASON_PREFIXES, PAIR_REASONS, PairExclusion, SpanRow
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_publications import MatchedPublications
from w5_preflight_diagnostic_output import EXCLUSION_CATEGORIES, FIT_COLUMNS, G4_CATEGORY, LEXICAL_ROWS, MAX_EXCLUSIONS
from w5_preflight_diagnostic_requests import MeasuredText

FileKey = tuple[str, str]


def exclusion_category(reason: str) -> str:
    """The closed category of a pair reason: itself, or the prefix of a maintained ``prefix:value`` reason."""
    if reason in PAIR_REASONS:
        return reason
    prefix, _, _ = reason.partition(":")
    require_match(prefix in MAINTAINED_REASON_PREFIXES, "w5_diagnostic_exclusion_reason")
    return prefix


def exclusion_files(
    publications: MatchedPublications, exclusions: Iterable[PairExclusion], text: MeasuredText,
) -> dict[PairExclusion, frozenset[FileKey]]:
    """The section 5.3 join: the universe files each exclusion covers (possibly none, possibly several)."""
    universe = {(item.binding, item.path) for item in publications.inputs.files}
    aliases = {binding: alias for alias, binding in publications.binding_ids.items()}
    rows: dict[str, list[SpanRow]] = {}
    for row in text.rows:
        rows.setdefault(row.canonical_key, []).append(row)
    joined: dict[PairExclusion, frozenset[FileKey]] = {}
    for exclusion in exclusions:
        require_match(type(exclusion) is PairExclusion, "w5_diagnostic_exclusion")
        files = set()
        for representation in text.representations:
            if (representation.canonical_key, representation.source_binding_id) != (
                    exclusion.canonical_key, exclusion.source_binding_id):
                continue
            selected = select_span_row(representation, rows.get(representation.canonical_key, ()),
                                       run_id=text.run_id)
            alias = aliases.get(exclusion.source_binding_id)
            if selected is not None and alias is not None and (alias, selected[1]) in universe:
                files.add((alias, selected[1]))
        joined[exclusion] = frozenset(files)
    return joined


def _row(entries: int) -> str:
    return LEXICAL_ROWS[min(entries, 2)]


def lexical_entries(publications: MatchedPublications) -> dict[FileKey, int]:
    """Lexical projection entries per universe file, from the PostgreSQL capture readback."""
    aliases = {binding: alias for alias, binding in publications.binding_ids.items()}
    entries = {(aliases[row.file.binding_id], row.file.source_relative_path): row.lexical_entries
               for row in publications.postgres_capture.files}
    require_match(set(entries) == {(item.binding, item.path) for item in publications.inputs.files}
                  and len(entries) == len(publications.postgres_capture.files), "w5_diagnostic_lexical_census")
    return entries


def disclosures(
    publications: MatchedPublications, fit: Any, exclusions: tuple[PairExclusion, ...], text: MeasuredText, *,
    ineligible_bindings: int, truncated: bool,
) -> dict[str, Any]:
    """Every section 5.3 disclosure count; the host re-checks each cross-sum."""
    entries = lexical_entries(publications)
    measured = {key for key, counts in fit.document_tokens.items() if counts}
    table = {row: dict.fromkeys(FIT_COLUMNS, 0) for row in LEXICAL_ROWS}
    for key, count in entries.items():
        table[_row(count)]["with_fit" if key in measured else "without_fit"] += 1
    gap = {key for key, count in entries.items() if count >= 1 and key not in measured}
    joined = exclusion_files(publications, exclusions, text)
    covered = set().union(*joined.values())
    categories = Counter(exclusion_category(item.reason) for item in exclusions)
    require_match(all(value <= MAX_EXCLUSIONS for value in categories.values()), "w5_diagnostic_exclusion_range")
    # R5a ruling 2: a G4 exclusion that maps to no file is a disclosed undercount of ``gap_covered``.
    g4_fileless = sum(1 for item in exclusions if exclusion_category(item.reason) == G4_CATEGORY and not joined[item])
    return {
        "files": len(entries), "eligible_files": len(measured), "public_bindings": len(publications.inputs.public_bindings),
        "bindings_without_eligible": ineligible_bindings, "lexical_table": table,
        "exclusions": {category: categories.get(category, 0) for category in EXCLUSION_CATEGORIES},
        "gap": len(gap), "gap_covered": len(gap & covered), "g4_fileless": g4_fileless,
        "zero_entry_measured": table["zero"]["with_fit"], "zero_entry_unmeasured": table["zero"]["without_fit"],
        "truncated": truncated,
    }


def _digest(value: object) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


def publication_identities(publications: MatchedPublications) -> dict[str, str]:
    """Run-independent content identities of the diagnostic's publications, disclosed in its record.

    ``policy_sha256`` is ``MatchedPublications.policy_sha256``, the full policy digest the pair was bound under
    (``expected_policy_sha256``). ``universe_sha256`` digests the file universe ``(alias, path, sha256)`` of the
    decoded inputs. ``projection_sha256`` digests both capture readbacks' file witnesses ``(alias, path, sha256,
    lexical_entries)``; binding, snapshot, run and generation ids are replaced by the alias or omitted.

    **Residual channel (disclosed for O2 and R5b).** These formulas are R5a's own. P computes all three and the host
    validates them only as 64-hex digests, so, like ``measurement_sha256`` (section 5.3), they are 768 further bits
    the host cannot recompute. Attempt 1's approved rank plan carries no counterpart identity (``MatchedLaunchPlan``
    holds the commitment and runtime witness only), so the R5b ruling 1 (b) removed the section 5.2 comparison with
    it: these digests are disclosed and bound into the record, never compared with attempt 1 (spec Appendix G).
    """
    aliases = {binding: alias for alias, binding in publications.binding_ids.items()}

    def witnesses(capture: Any) -> list[list[object]]:
        return sorted([aliases[row.file.binding_id], row.file.source_relative_path, row.sha256, row.lexical_entries]
                      for row in capture.files)

    return {
        "policy_sha256": _digest({"full_policy_sha256": publications.policy_sha256}),
        "universe_sha256": _digest(sorted([item.binding, item.path, item.sha256]
                                          for item in publications.inputs.files)),
        "projection_sha256": _digest({"sqlite": witnesses(publications.sqlite_capture),
                                      "postgres": witnesses(publications.postgres_capture)}),
    }
