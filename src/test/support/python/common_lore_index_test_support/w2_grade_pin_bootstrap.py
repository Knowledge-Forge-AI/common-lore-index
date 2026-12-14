"""Generated W2-BUILD-12 grade role bootstrap: the shipped grade role with a generated world's custody pins.

The last argument is one canonical JSON object whose keys are exactly ``PINS`` (W2-SUPP-4: custody record v3 reads
the screen-inputs, base, supplement and prior-selection pins and the integer body-screen census, and the supplement
counts are an object, so the values travel as JSON, not strings); the arguments before it are the shipped grade
role's own. Only the custody module's pins change; the shipped entry runs unmodified. A real study runs the shipped
entry directly.
"""

import json
import sys

import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_w2_grade_role import main

PINS = ("APPROVED_PENDING_LEDGER_SHA256", "APPROVED_DISPOSITION_SHA256", "APPROVED_COUNCIL_PAIRS_SHA256",
        "APPROVED_COUNCIL_CASES_SHA256", "APPROVED_SCREEN_INPUTS_SHA256", "BASE_PENDING_LEDGER_SHA256",
        "BASE_DISPOSITION_SHA256", "BASE_COUNCIL_PAIRS_SHA256", "BASE_COUNCIL_CASES_SHA256",
        "BASE_SOURCE_ATTESTATION_SHA256", "SUPPLEMENT_COUNCIL_PAIRS_SHA256", "SUPPLEMENT_COUNCIL_COUNTS",
        "PRIOR_SELECTION_SHA256", "BODY_SCREEN_PAIRS")

if __name__ == "__main__":
    arguments, pins = sys.argv[1:-1], json.loads(sys.argv[-1])
    if not isinstance(pins, dict) or set(pins) != set(PINS):
        raise SystemExit("w2_grade_pin_bootstrap: the pins must name exactly PINS")
    for name in PINS:
        setattr(custody, name, pins[name])
    raise SystemExit(main(arguments))
