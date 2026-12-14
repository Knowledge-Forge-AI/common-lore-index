"""The W2 supplement pin state: the one test the P1 and P2 pin commits edit (W2-SUPP-4; supplement spec, "Build phases").

Every constant that P1 or P2 sets is listed below with its value today. P1 and P2 are value-only edits: each pin commit
changes the module literals the runbook names and the matching rows of ``P1`` or ``P2`` here, and nothing else; every
other test reads the pins through generated worlds, which set their own values (``CohortWorld.pin``,
``cells_fixture.v3_pins``, the intake world's ``generated_census``). The copies that must always agree, and the base
values that never move, are asserted separately and stay green across both pin commits.

The P1 and P2 values are custody data that only the custodian's run produces; until then every ``None`` refuses (the
seal with ``w2_seal:*_unpinned``, custody record v3 with ``matched_custody:*_unpinned``).
"""

from __future__ import annotations

from typing import Any

import pytest

from common_lore_index_test_support import w2_grade_pin_bootstrap as bootstrap
import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_matched_custody as custody
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_w2_council_intake as intake
import retrieval_evaluation_w2_replacement_pool as pool
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_supplement_compose as compose

ATTEMPT_2_LEDGER = "sha256:dcf19d0eb7a688004c303369e7ae2624b1fb4cf893c5899e4bef640484277d39"
ATTEMPT_2_DISPOSITION = "sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1"
ATTEMPT_2_CASES = "sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128"
ATTEMPT_2_PAIRS = "sha256:c41690cc1efc780a55f67594f2b7ddce76ba22e46972193d315d1dd59ddb7600"
ATTEMPT_2_BODY_SCREEN = 825

# P1 (after S3): the new pending ledger, the screen-inputs digest and the body-screen census from ``ledger``,
# ``screen-inputs`` and ``census``; the base attestation digest from attempt 2's ``intake`` approval record.
P1: tuple[tuple[Any, str, Any], ...] = (
    (attestation, "APPROVED_PENDING_LEDGER_SHA256",
     "sha256:714532d46fab5fa8453dd0134d8335ffb41d721bfd57047842d13ead04c1894e"),
    (attestation, "APPROVED_SCREEN_INPUTS_SHA256",
     "sha256:7a8d18fffcea6c0f107251accc4fc58c26776833684925d6a5914d36c9686648"),
    (attestation, "BODY_SCREEN_PAIRS", 730),
    (custody, "APPROVED_PENDING_LEDGER_SHA256",
     "sha256:714532d46fab5fa8453dd0134d8335ffb41d721bfd57047842d13ead04c1894e"),
    (custody, "APPROVED_SCREEN_INPUTS_SHA256",
     "sha256:7a8d18fffcea6c0f107251accc4fc58c26776833684925d6a5914d36c9686648"),
    (custody, "BODY_SCREEN_PAIRS", 730),
    (custody, "BASE_SOURCE_ATTESTATION_SHA256",
     "sha256:cdc03681533c1bea8050afef1e7222d802be75d77085a9e7f27c64aeaddc39f9"),
    (compose, "BASE_SOURCE_ATTESTATION_SHA256",
     "sha256:cdc03681533c1bea8050afef1e7222d802be75d77085a9e7f27c64aeaddc39f9"),
)
# P2 (after S5): the composed disposition, the new case file, the pairs index, the supplement pairs file, the
# supplement counts (``compose``'s printed ``carried`` and ``judged``) and attempt 1's selection document.
P2: tuple[tuple[Any, str, Any], ...] = (
    (intake, "APPROVED_DISPOSITION_SHA256",
     "sha256:f8941edda9cc5822ffa966e75faa400be055d280b7eedcf6d4816f622fc09e6c"),
    (intake, "APPROVED_COUNCIL_CASES_SHA256",
     "sha256:dd585b00e1a7aba7bd727b4a4e444f000906b12ec3a97bc3ffa64614b2d3198e"),
    (custody, "APPROVED_DISPOSITION_SHA256",
     "sha256:f8941edda9cc5822ffa966e75faa400be055d280b7eedcf6d4816f622fc09e6c"),
    (custody, "APPROVED_COUNCIL_CASES_SHA256",
     "sha256:dd585b00e1a7aba7bd727b4a4e444f000906b12ec3a97bc3ffa64614b2d3198e"),
    (custody, "APPROVED_COUNCIL_PAIRS_SHA256",
     "sha256:70b4a7fb37f3e6ce193f8a1a8096398fab14ad36d8182b937d834f577016b7bd"),
    (custody, "SUPPLEMENT_COUNCIL_PAIRS_SHA256",
     "sha256:d79feaa004d4e44d00d17994fccf6b64f2923322a15a1daa1330f43b56f5ae0e"),
    (custody, "SUPPLEMENT_COUNCIL_COUNTS", {
        "carried": {
            "by_basis": {"referred+maintainer": 0, "round1_unanimous_ge_0.95": 762, "round2+maintainer": 0,
                         "round2+prompter": 39},
            "overlap_pairs": 2, "pairs": 801, "referred": 0, "round1_settled": 762, "round2_settled": 39,
        },
        "judged": {
            "by_basis": {"referred+maintainer": 0, "round1_unanimous_ge_0.95": 338, "round2+maintainer": 0,
                         "round2+prompter": 1},
            "overlap_pairs": 0, "pairs": 339, "referred": 0, "round1_settled": 338, "round2_settled": 1,
        },
    }),
    (custody, "PRIOR_SELECTION_SHA256",
     "sha256:5a66d2f5c0ea9c5d0481a04bcefa67e9a7694c2e1569914eda8dd2351dde7ffe"),
)


@pytest.mark.parametrize(("module", "name", "value"), [*P1, *P2],
                         ids=[f"{module.__name__.rsplit('_', 1)[-1]}.{name}" for module, name, _ in (*P1, *P2)])
def test_each_p1_and_p2_pin_holds_its_current_value(module: Any, name: str, value: Any) -> None:
    assert getattr(module, name) == value


def test_the_copies_of_each_moving_pin_agree() -> None:
    """True before P1, between P1 and P2, and after P2: a pin commit edits every copy together."""
    for name in ("APPROVED_PENDING_LEDGER_SHA256", "APPROVED_SCREEN_INPUTS_SHA256", "BODY_SCREEN_PAIRS"):
        assert getattr(custody, name) == getattr(attestation, name)
    for name in ("APPROVED_DISPOSITION_SHA256", "APPROVED_COUNCIL_CASES_SHA256"):
        assert getattr(custody, name) == getattr(intake, name)
    assert custody.BASE_SOURCE_ATTESTATION_SHA256 == compose.BASE_SOURCE_ATTESTATION_SHA256
    # The selection imports its ledger and disposition pins; it holds no copy.
    assert (selection.APPROVED_PENDING_LEDGER_SHA256, selection.APPROVED_DISPOSITION_SHA256) == (
        attestation.APPROVED_PENDING_LEDGER_SHA256, intake.APPROVED_DISPOSITION_SHA256)


def test_the_base_values_never_move() -> None:
    """Attempt 2's values, which attempt 1's custody record v1 and the v3 ``council`` section are read against."""
    assert custody.BASE_PENDING_LEDGER_SHA256 == pool.BASE_PENDING_LEDGER_SHA256 == ATTEMPT_2_LEDGER
    assert custody.BASE_DISPOSITION_SHA256 == compose.BASE_DISPOSITION_SHA256 == ATTEMPT_2_DISPOSITION
    assert custody.BASE_COUNCIL_CASES_SHA256 == compose.BASE_COUNCIL_CASES_SHA256 == ATTEMPT_2_CASES
    assert custody.BASE_COUNCIL_PAIRS_SHA256 == ATTEMPT_2_PAIRS
    assert custody.BASE_BODY_SCREEN_PAIRS == ATTEMPT_2_BODY_SCREEN
    assert custody.COUNCIL_COUNTS == {"round1_settled": 1096, "round2_settled": 44, "referred": 0, "overlap_pairs": 2}
    assert custody.ALLOCATION_SHA256 == binding.APPROVED_ALLOCATION_SHA256 == cell_record.ALLOCATION_SHA256
    assert custody.BASE_ALLOCATION_SHA256 == binding.LEGACY_ALLOCATION_SHA256


def test_the_grade_bootstrap_carries_every_custody_pin_a_v3_record_reads() -> None:
    """The generated grade role's pins (``w2_grade_pin_bootstrap.PINS``) are custody attributes, and include every
    P1 and P2 custody pin and every base pin the v3 ``council`` and ``supplement`` sections read."""
    assert all(hasattr(custody, name) for name in bootstrap.PINS) and len(set(bootstrap.PINS)) == len(bootstrap.PINS)
    moving = {name for module, name, _ in (*P1, *P2) if module is custody}
    assert moving <= set(bootstrap.PINS)
    assert {"BASE_PENDING_LEDGER_SHA256", "BASE_DISPOSITION_SHA256", "BASE_COUNCIL_PAIRS_SHA256",
            "BASE_COUNCIL_CASES_SHA256"} <= set(bootstrap.PINS)
