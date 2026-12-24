"""Generated W2 supplement compose world for W2-SUPP-3 unit tests (ADR 0242; W2 supplement spec, "Compose").

Every input is generated. The base is ``ReplacementWorld``'s council-intake world: its pending ledger, inventory,
history, screen inputs and body root, its attestation v2 (built at the real 825 body-screen census), its label map
(``N01``..``H36``) and its council disposition. Two carried pairs of the base disposition are marked: one
``overlap`` and one ``round2+prompter``, so carried verdicts and bases are not all the default.

The new side runs the real W2-SUPP-1 tools over the world's two passing draft sets: ``ledger``, ``screen-inputs``,
the new attestation (built while ``BODY_SCREEN_PAIRS`` is the generated census, ``body_screen``) and
``council-cases`` with a deterministic label draw. The supplement pairs file judges the 339 pairs of the case file's
``judged_pairs``: ``basis`` cycles through the four judged values, and every 50th pair is an ``overlap``. Its
``council`` is the base disposition's.

Callers that rebuild the new attestation (``verify_attestation``, so ``compose`` and ``precheck``) must set
``attestation.BODY_SCREEN_PAIRS`` to ``body_screen`` first. Tests that need the base attestation pinned patch
``compose.BASE_SOURCE_ATTESTATION_SHA256`` directly; there is no test-support copy. Nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from itertools import count
import json
from pathlib import Path
from typing import Any

from common_lore_index_test_support.w2_council_intake_world import COUNCIL, COUNCIL_CASES, canon, sha
from common_lore_index_test_support.w2_replacement_world import WITHDRAWN_INDICES, ReplacementWorld
import retrieval_evaluation_w2_replacement_council as council
import retrieval_evaluation_w2_replacement_pool as pool
import retrieval_evaluation_w2_replacement_screen as screen
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_supplement_compose as compose

JUDGED_BASES = ("round1_unanimous_ge_0.95", "round2+prompter", "round2+maintainer", "referred+maintainer")
INSTRUCTIONS = sha(b"generated supplement council instructions")


def counter_draw() -> Callable[[], str]:
    numbers: Iterator[int] = count(1)
    return lambda: f"{next(numbers):012x}"


class ComposeWorld:
    """The base council and the supplement council over a generated replacement; edit, then compose."""

    def __init__(self, root: Path) -> None:
        self.replacement = ReplacementWorld(root)
        replacement = self.replacement
        self.base = replacement.world
        base = self.base
        self.result = pool.build_ledger(base.pending_raw, base.inventory_raw, replacement.exclusions,
                                        replacement.set_raw("A"), replacement.set_raw("B"),
                                        history_raw=base.history_raw, catalog_raw=replacement.catalog_raw,
                                        expected_base_sha256=base.ledger)
        self.bodies = root / "new-bodies"
        self.screen_raw = screen.build_screen_inputs(
            base.pending_raw, replacement.screen_raw, base.bodies, self.result.ledger_raw, self.result.inventory_raw,
            expected_base_sha256=base.ledger, target=self.bodies).raw
        self.ledger_sha256 = sha(self.result.ledger_raw)
        self.body_screen = screen.census(self.result.ledger_raw, self.result.inventory_raw, base.history_raw,
                                         self.screen_raw, self.bodies,
                                         expected_ledger_sha256=self.ledger_sha256)["basis"]["body_screen"]
        retained = [descriptor for index, descriptor in enumerate(base.cands) if index not in WITHDRAWN_INDICES]
        self.carried_overlap = base.pid("historical", retained[0], base.hists[0])
        self.carried_round2 = base.ipid(*sorted(index for index in range(24) if index not in WITHDRAWN_INDICES)[1:3])
        base.mark(self.carried_overlap, "overlap", "round2+prompter")
        base.mark(self.carried_round2, "distinct", "round2+prompter")
        self.base_attestation = base.attest().raw
        self.attestation = self.with_census(lambda: attestation.build_attestation(self.attestation_inputs()))
        self.cases_raw, self.label_map_raw = council.council_cases(self.council_inputs(), counter_draw())
        judged = json.loads(self.cases_raw)["judged_pairs"]
        self.supplement: dict[str, Any] = {
            "schema": compose.PAIRS_SCHEMA, "pending_ledger_sha256": self.ledger_sha256,
            "council_cases_sha256": sha(self.cases_raw), "label_map_sha256": sha(self.label_map_raw),
            "instructions_sha256": INSTRUCTIONS, "council": dict(COUNCIL),
            "rows": [{**row, "final": "overlap" if index % 50 == 0 else "distinct",
                      "basis": JUDGED_BASES[index % len(JUDGED_BASES)]} for index, row in enumerate(judged)],
        }

    def with_census(self, action: Callable[[], Any]) -> Any:
        """Run ``action`` while the attestation's ``BODY_SCREEN_PAIRS`` is this world's census."""
        saved = attestation.BODY_SCREEN_PAIRS
        attestation.BODY_SCREEN_PAIRS = self.body_screen
        try:
            return action()
        finally:
            attestation.BODY_SCREEN_PAIRS = saved

    def attestation_inputs(self) -> attestation.AttestationInputs:
        return attestation.AttestationInputs(
            self.result.ledger_raw, self.result.inventory_raw, self.base.history_raw, self.screen_raw, self.bodies,
            self.ledger_sha256, attestation.APPROVED_PROTOCOL_SHA256, sha(self.screen_raw))

    def council_inputs(self) -> council.CouncilInputs:
        replacement = self.replacement
        return council.CouncilInputs(
            pending_ledger=self.result.ledger_raw, base_pending_ledger=self.base.pending_raw,
            inventory=self.result.inventory_raw, history=self.base.history_raw, screen_inputs=self.screen_raw,
            body_root=self.bodies, catalog=replacement.catalog_raw, historical_index=replacement.historical_index(),
            expected_pending_ledger_sha256=self.ledger_sha256, expected_base_sha256=self.base.ledger,
            expected_screen_inputs_sha256=sha(self.screen_raw))

    @property
    def base_disposition(self) -> bytes:
        return canon(self.base.disposition)

    @property
    def base_label_map(self) -> bytes:
        return canon(self.base.label_map)

    @property
    def supplement_raw(self) -> bytes:
        return canon(self.supplement)

    def precheck_inputs(self, **overrides: Any) -> compose.PrecheckInputs:
        built = compose.PrecheckInputs(
            attestation_inputs=self.attestation_inputs(), attestation=self.attestation,
            base_pending_ledger=self.base.pending_raw, base_attestation=self.base_attestation,
            expected_base_ledger_sha256=self.base.ledger,
            expected_base_attestation_sha256=sha(self.base_attestation))
        return replace(built, **overrides)

    def inputs(self, *, precheck: compose.PrecheckInputs | None = None, **overrides: Any) -> compose.ComposeInputs:
        built = compose.ComposeInputs(
            precheck=precheck if precheck is not None else self.precheck_inputs(),
            base_disposition=self.base_disposition, base_label_map=self.base_label_map,
            council_cases=self.cases_raw, label_map=self.label_map_raw, supplement_pairs=self.supplement_raw,
            expected_base_disposition_sha256=sha(self.base_disposition),
            expected_base_council_cases_sha256=COUNCIL_CASES)
        return replace(built, **overrides)

    def labels(self) -> dict[str, str]:
        """The new label map: commitment to label."""
        return {entry["commitment"]: entry["label"] for entry in json.loads(self.label_map_raw)["entries"]}

    def relabelled_map(self, case_raw: bytes) -> bytes:
        """The same labels, re-issued for an edited case file (so only the case file's own check can refuse)."""
        ledger = attestation.read_pending_ledger(self.result.ledger_raw, expected_sha256=self.ledger_sha256,
                                                 expected_protocol_sha256=attestation.APPROVED_PROTOCOL_SHA256)
        return council.label_map_bytes(ledger, sha(case_raw), self.labels())
