"""Shared bindings for the in-tree W5 native qualification runner test owners (refused and passed predecessors).

The attempt fixture writes a complete binding over real run-root members; the review fixture is the exact review a
runner test reads. Digests are synthetic. Owners: the host runner, host pins and host results unit tests.
"""

from pathlib import Path

from retrieval_supplement_primitives import canonical_bytes
from w5_generated_supervisor_lifecycle import TERMINAL
from w5_native_qualification_attempt import BINDING_SCHEMA, STAGES, enc, load, sha

PRIOR = "RC010-W5-GENERATED-QUALIFICATION-NATIVE6"
REFUSAL = "matched_input:w5_grade_predecessor_plan"
OLD, NEW = ("1" * 40, "2" * 40), ("3" * 40, "4" * 40)
FOUR = ["publication", "activation", "rank", "model"]
# The attempt fixture can bind a passed NATIVE7-shaped predecessor; its boundary is proved in the predecessor owner.
SEVEN = "RC010-W5-GENERATED-QUALIFICATION-NATIVE7"
FIVE = list(STAGES)
RECEIPT_NAME = f"evidence/{SEVEN}-TERMINAL.json"
RECEIPT = {"bundle_sha256": "a" * 64, "cleanup_verified": True, "generated_only": True, "schema": TERMINAL,
           "terminal_bytes": 1913, "terminal_sha256": "f" * 64}
INTENT_NAME = f"private/{SEVEN}-INTENT.json"
INTENT_RAW = b'{"generated": "intent"}\n'
PASSED_TERMINAL = {"schema": TERMINAL, "bundle_sha256": "c" * 64, "terminal_sha256": "f" * 64, "terminal_bytes": 9}
PHASE8 = "RC010-W5-GENERATED-QUALIFICATION-NATIVE8"


def write_attempt(root: Path, kind: str = "refused", published: str | None = None) -> tuple[Path, str]:
    (root / "private").mkdir(mode=0o700)
    (root / "private/mailbox").mkdir(mode=0o700)
    for name in ("proj/approval", "prior-proj", "owner", "publisher", "guest", "prior", "evidence"):
        (root / name).mkdir(parents=True)
    (root / "evidence/predecessor.json").write_bytes(b"{}")
    (root / RECEIPT_NAME).write_bytes(enc(RECEIPT))
    for name in ("prior-proj/bundle.json", "prior-proj/grant-review-draft.json"):
        (root / name).write_bytes(b"{}")
    bundle = canonical_bytes({"mode": "generated-native-qualification", "slots": 72, "candidate_commit": NEW[0],
                              "candidate_tree": NEW[1]})
    (root / "proj/bundle.json").write_bytes(bundle)
    (root / "evidence/projection.json").write_bytes(enc({
        "candidate": NEW[0], "tree": NEW[1],
        "native_start": False, "sealed_inputs_opened": False, "bundle_sha256": sha(bundle),
        "draft_grant_sha256": "d" * 64, "predecessor_terminal_sha256": sha(b"{}"),
        "preparation_identity_sha256": "sha256:" + "9" * 64}))
    prior = {"kind": "refused", "phase": SEVEN, "terminal": "evidence/predecessor.json", "terminal_receipt": None,
             "intent": None, "projection": "prior-proj", "source": list(OLD), "stages_approved": FOUR,
             "refusal": REFUSAL}
    if kind == "passed":
        (root / INTENT_NAME).write_bytes(INTENT_RAW)
        prior |= {"kind": "passed", "terminal_receipt": RECEIPT_NAME, "stages_approved": FIVE, "refusal": None,
                  "intent": INTENT_NAME}
    if published is not None:
        prior["published_commit"] = published
    raw = enc({
        "schema": BINDING_SCHEMA, "phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE8", "run_root": str(root),
        "mailbox": "private/mailbox", "projection": "proj", "projection_evidence": "evidence/projection.json",
        "inputs": {"owner": "owner", "publisher": "publisher", "guest": "guest", "prior": "prior"},
        "predecessor": prior, "protected_checkouts": [],
    })
    (root / "private/binding.json").write_bytes(raw)
    return root / "private/binding.json", sha(raw)


def review_bytes(root: Path, digest: str, kind: str, **changes) -> bytes:
    projection = load(root / "evidence/projection.json")
    return canonical_bytes({
        "verdict": "pass", "attempt_binding_sha256": digest, "bundle_sha256": projection["bundle_sha256"],
        "grant_sha256": "d" * 64, "predecessor_terminal_sha256": sha(b"{}"),
        "preparation_identity_sha256": projection["preparation_identity_sha256"], "successor_starts": 1,
        "predecessor_intent_sha256": None if kind == "refused" else sha(INTENT_RAW), "host_source_sha256s": {},
        "qualification_failure_point": projection.get("qualification_failure_point")}
        | changes)


def written(root: Path) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
