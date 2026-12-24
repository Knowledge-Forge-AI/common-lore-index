"""W2 supplement pair comparison: the pending ledger's pair values (W2-SUPP-6; W2 supplement spec, "Inventory, ledger
and census").

**Provenance.** Attempt 2's base pending ledger ``cloe-w2-local-pending-overlap-ledger-v1`` was written by a host tool
outside this repository. Its value for every pair is ``comparison(tokens(left), tokens(right))`` over the two pair
members' questions. ``tokens`` and ``comparison`` below reproduce that tool's bodies verbatim (prompter ruling,
W2-SUPP-6); only the type annotations are added. ``historic_pairs[candidate][historic]`` compares the candidate row's
``question`` with the historical catalog task's ``question``; ``internal_pairs["left/right"]`` (sorted descriptors,
combinations) compares two candidate questions. ``paraphrase`` and ``equivalent_gold`` are always ``"pending"``.

**Defect.** W2-SUPP-1 to W2-SUPP-5 required every base pair value to be the same value and gave every new pair that
value. The real base values are not uniform (``token_similarity_per_mille`` varies by pair), and the generated test
world used one constant, so the tests never caught it; the custodian found it at S2. The pool now recomputes every
base value with ``pair_value`` and refuses ``w2_replacement:ledger_values`` on any difference, and computes every new
pair's value the same way.

**Historical questions.** The history (``source_attestation.read_history`` against the base ledger) names its
catalog by ``catalog_sha256``, which must be the catalog's raw-bytes digest or its canonical ASCII digest, the same
acceptance rule as the council's ``read_catalog``. The catalog is read with ``TaskCatalog.from_mapping``, and a
historical commitment names the task whose case pin, ``digest_bytes(canonical_bytes(task.to_dict(),
ascii_only=True))``, has the same hex part, so a prefixed or bare spelling both match. Every historical commitment of
the ledger must name a task. Any other failure, including any catalog validation error, refuses
``w2_replacement:ledger_catalog``.

This module imports no other replacement module, so the pool, lint and council can all import it.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from retrieval_evaluation_schema import TaskCatalog
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_source_attestation import COMMITMENT_PREFIX, PendingLedger, read_history
from retrieval_supplement_primitives import (
    SupplementError,
    canonical_bytes,
    digest_bytes,
    fail,
    is_digest,
    require,
    strict_json,
)

VALUE_KEYS: frozenset[str] = frozenset({"equivalent_gold", "normalized_intent_exact", "paraphrase",
                                        "token_similarity_per_mille"})
PENDING = "pending"
CATALOG = "w2_replacement:ledger_catalog"


def tokens(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


# left, right are token tuples of the two questions
def comparison(left: tuple[str, ...], right: tuple[str, ...]) -> dict[str, Any]:
    a, b = set(left), set(right)
    union = len(a | b)
    return {"normalized_intent_exact": left == right,
            "token_similarity_per_mille": (1000 * len(a & b)) // union if union else 0,
            "paraphrase": "pending", "equivalent_gold": "pending"}


def pair_value(left_question: str, right_question: str) -> dict[str, Any]:
    """The pair value of two questions: ``comparison`` over their ``tokens``."""
    return comparison(tokens(left_question), tokens(right_question))


def is_pending_value(value: object) -> bool:
    """A dict with exactly ``VALUE_KEYS`` whose ``paraphrase`` and ``equivalent_gold`` are the string ``pending``."""
    return (isinstance(value, dict) and set(value) == VALUE_KEYS
            and all(type(value[key]) is str and value[key] == PENDING for key in ("paraphrase", "equivalent_gold")))


def same_value(value: object, expected: dict[str, Any]) -> bool:
    """``value`` is a pending value whose canonical ASCII bytes are ``expected``'s (so ``1`` is not ``true``)."""
    return is_pending_value(value) and canonical_bytes(value, ascii_only=True) == canonical_bytes(expected,
                                                                                                  ascii_only=True)


def _hex(commitment: str) -> str:
    return commitment.removeprefix(COMMITMENT_PREFIX)


def historical_questions(history_raw: bytes, catalog_raw: bytes, ledger: PendingLedger) -> dict[str, str]:
    """Each historical commitment of ``ledger`` (as the ledger spells it) to its catalog task's question."""
    read_history(history_raw, ledger)
    history = strict_json(history_raw, maximum_bytes=MAX_JSON_BYTES)
    catalog_sha256 = history.get("catalog_sha256")
    require(is_digest(catalog_sha256), CATALOG)
    try:
        document = strict_json(catalog_raw, maximum_bytes=MAX_JSON_BYTES)
        digests = {digest_bytes(catalog_raw), digest_bytes(canonical_bytes(document, ascii_only=True))}
        tasks = TaskCatalog.from_mapping(document).tasks
        by_pin = {_hex(digest_bytes(canonical_bytes(task.to_dict(), ascii_only=True))): task.question
                  for task in tasks}
    except (SupplementError, AttributeError, KeyError, TypeError, ValueError):
        fail(CATALOG)
    require(catalog_sha256 in digests and all(_hex(commitment) in by_pin for commitment in ledger.historical), CATALOG)
    return {commitment: by_pin[_hex(commitment)] for commitment in ledger.historical}
