"""Generated W2-BUILD-12 grade role bootstrap: the shipped grade role with a generated world's custody pins.

The last four arguments are the generated pending-ledger, disposition, council-pairs and council-cases pins; the
arguments before them are the shipped grade role's own. Only the custody module's pins change; the shipped entry
runs unmodified. A real study runs the shipped entry directly.
"""

import sys

import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_w2_grade_role import main

PINS = ("APPROVED_PENDING_LEDGER_SHA256", "APPROVED_DISPOSITION_SHA256", "APPROVED_COUNCIL_PAIRS_SHA256",
        "APPROVED_COUNCIL_CASES_SHA256")

if __name__ == "__main__":
    arguments, pins = sys.argv[1:-len(PINS)], sys.argv[-len(PINS):]
    for name, value in zip(PINS, pins, strict=True):
        setattr(custody, name, value)
    raise SystemExit(main(arguments))
