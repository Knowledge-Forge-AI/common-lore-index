#!/usr/bin/env python3
"""W5 carry-forward check: may W2 and W4 carry forward from 43d6659c to H? (W5 recovery spec 8.1; ADR 0244).

Usage: ``w5_recovery_carry_forward_check.py H [--repo DIR] [--output FILE]
[--w4-attestation-sha256 HEX --w4-readback-recomputes yes|no]``.

It extracts ``43d6659c`` and H with ``git archive`` into scratch, verifies both extractions against their trees, and
evaluates items 1, 2, 3, 4(a) to 4(e), 5, 6 and 7 independently (no early exit). It prints one canonical JSON
report (no timestamps, no scratch paths) to stdout, or writes it with exclusive create and mode 0600 to
``--output``, and one PASS/FAIL line per item to stderr.

Exit status: 0 for a custodian pass (every item passes, the W4 attestation is given, this file and every helper
equal their H blobs, the checkout is clean and its HEAD is H); 1 when an item fails; 2 for a usage error or a
refusal (a helper whose bytes differ from the digest pinned below, an unknown revision, an extraction that differs
from its tree, any other error outside an item, or a report that cannot be written); 3 when every item passes but
the run is not a custodian pass.

``checker_sha256`` is the SHA-256 of this file. The helper digests are pinned here, so that one digest, which the O2
reviewer recomputes from ``git show H:tools/w5_recovery_carry_forward_check.py``, covers all checker code.
``item_7_check_sha256`` (W5 recovery spec 5.2, the diagnostic plan's ``item_7_check_sha256``) is the SHA-256 of
the exact report bytes this run writes; it cannot appear inside them, and the report carries item 7's own digest.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

_HERE = Path(__file__).resolve()
_TOOLS = _HERE.parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

SCHEMA = "cloe-w5-recovery-carry-forward-check-v1"
HELPER_SHA256 = {
    "w5_recovery_carry_forward_allowances.py": "46359bd9670a9c79bb174505a1546ba36c4a5ea123a628f67279d0dfd8a6f16b",
    "w5_recovery_carry_forward_ast.py": "e5c91e4a03e0a434dcc53d277e586387b30ba28df64da3feb72f21c671213e90",
    "w5_recovery_carry_forward_bound.py": "0b752bcdc94939742e2b766bb4e028b6b3883a231483f4626123a349776b9d78",
    "w5_recovery_carry_forward_closures.py": "c639ba29b047b7449123eabe4768ed8c40668dbb99a94be406ea62924ed27aeb",
    "w5_recovery_carry_forward_context.py": "db85e668d69c172f23163cb2c2b3d67abc31c1d887fb38b9b9e8543120025989",
    "w5_recovery_carry_forward_frozen.py": "2de535a632af26763eb665f3626706f20095668b794d80e7f45c65bd5932ae04",
    "w5_recovery_carry_forward_git.py": "9f3eeed2bb953a7dcf25d306aca9698eb3b2e6c2715b0dc2f3e34412b7c6a953",
    "w5_recovery_carry_forward_inventory.py": "0cf60705c7f7201dcec95370f04a019ddb795e1db01289c0f2ab43001a95b434",
    "w5_recovery_carry_forward_paths.py": "ddcd4c1f222eb3d915577e8158e57491f093d72bea047a3c4b9fef67574c7317",
    "w5_recovery_carry_forward_profile.py": "1f53f4e0c7043f8d0a26a6f9963df842dd392481b40f8f4498f68d20fba81575",
    "w5_recovery_carry_forward_reach.py": "51c96d60d51f5f449e355767acc040de6d8f62ef361a2f6fc5b933612a6ab7e6",
}
ITEMS = ("1", "2", "3", "4a", "4b", "4c", "4d", "4e", "5", "6", "7")
_HEX = re.compile(r"[0-9a-f]{64}")


def helper_digests() -> dict[str, str]:
    return {name: sha256((_TOOLS / name).read_bytes()).hexdigest() for name in sorted(HELPER_SHA256)}


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"


def evaluate(context) -> dict[str, Any]:
    """Every item, each on its own; an exception inside an item fails that item only."""
    from w5_recovery_carry_forward_bound import item_6
    from w5_recovery_carry_forward_closures import item_3, item_4a, item_4b, item_5, item_7
    from w5_recovery_carry_forward_context import Item
    from w5_recovery_carry_forward_inventory import item_4c_inventory
    from w5_recovery_carry_forward_paths import item_1, item_2, item_4c_paths
    from w5_recovery_carry_forward_reach import item_4d, item_4e

    def item_4c(ctx):
        item = Item("4c")
        item_4c_paths(ctx, item)
        item_4c_inventory(ctx, item)
        return item

    runners = {"1": item_1, "2": item_2, "3": item_3, "4a": item_4a, "4b": item_4b, "4c": item_4c,
               "4d": item_4d, "4e": item_4e, "5": item_5, "6": item_6, "7": item_7}
    reports = {}
    for name in ITEMS:
        try:
            reports[name] = runners[name](context).report()
        except Exception as error:  # noqa: BLE001 - an item that cannot be evaluated fails
            reports[name] = Item(name, [{"code": "item_error", "source": "spec", "error": type(error).__name__,
                                         "message": str(error)[:300]}]).report()
    return reports


def run(head: str, repo: Path, attestation: dict[str, Any] | None, profile=None) -> tuple[dict[str, Any], int]:
    """The report and exit status; ``profile`` is the production profile except in generated-repository tests."""
    from w5_recovery_carry_forward_context import Context
    from w5_recovery_carry_forward_git import Git
    from w5_recovery_carry_forward_profile import PRODUCTION

    git = Git(repo)
    with tempfile.TemporaryDirectory(prefix="w5-carry-forward-") as scratch:
        context = Context(git, PRODUCTION if profile is None else profile, head, Path(scratch))
        items = evaluate(context)
        own = git.blob(context.head, "tools/w5_recovery_carry_forward_check.py")
        helpers = helper_digests()
        helpers_at_head = {name: git.blob(context.head, f"tools/{name}") for name in helpers}
        checkout_head = git.commit("HEAD")
        report = {
            "schema": SCHEMA,
            "checker_sha256": sha256(_HERE.read_bytes()).hexdigest(),
            "helper_sha256": helpers,
            "checker_matches_head": own == _HERE.read_bytes() and all(
                raw is not None and sha256(raw).hexdigest() == helpers[name] for name, raw in helpers_at_head.items()),
            "base": {"commit": context.base, "tree": git.tree(context.base)},
            "head": {"commit": context.head, "tree": git.tree(context.head)},
            "inv4": context.inv4,
            "checkout": {"clean": git.clean(), "head_is_h": checkout_head == context.head},
            "items": items,
            "item_7_sha256": sha256(canonical_bytes(items["7"])).hexdigest(),
            "attestation": attestation,
            "passed": all(items[name]["passed"] for name in ITEMS),
        }
    report["custodian_pass"] = (report["passed"] and attestation is not None and report["checker_matches_head"]
                                and report["checkout"]["clean"] and report["checkout"]["head_is_h"])
    return report, 0 if report["custodian_pass"] else 1 if not report["passed"] else 3


def main(argv: list[str] | None = None, *, profile=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("head")
    parser.add_argument("--repo", type=Path, default=_TOOLS.parent)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--w4-attestation-sha256")
    parser.add_argument("--w4-readback-recomputes", choices=("yes", "no"))
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    from w5_recovery_carry_forward_git import CheckRefused

    given = (args.w4_attestation_sha256 is not None, args.w4_readback_recomputes is not None)
    if given[0] != given[1] or (given[0] and not _HEX.fullmatch(args.w4_attestation_sha256)):
        print("REFUSED w5_carry_forward_attestation", file=sys.stderr)
        return 2
    attestation = None if not given[0] else {"w4_run_record_sha256": args.w4_attestation_sha256,
                                             "w4_readback_recomputes": args.w4_readback_recomputes == "yes"}
    if helper_digests() != HELPER_SHA256:
        print("REFUSED w5_carry_forward_helper_digest", file=sys.stderr)
        return 2
    if args.output is not None and args.output.exists():
        print("REFUSED w5_carry_forward_output_exists", file=sys.stderr)
        return 2
    try:
        report, status = run(args.head, args.repo.resolve(), attestation, profile)
    except CheckRefused as refusal:
        print(f"REFUSED w5_carry_forward:{refusal}", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - outside an item, any error is a refusal (exit 2), never exit 1
        print(f"REFUSED w5_carry_forward_error:{type(error).__name__}", file=sys.stderr)
        return 2
    raw = canonical_bytes(report)
    for name in ITEMS:
        item = report["items"][name]
        codes = sorted({failure["code"] for failure in item["failures"]})
        print(f"{'PASS' if item['passed'] else 'FAIL'} item {name}{'' if item['passed'] else ' ' + ','.join(codes)}",
              file=sys.stderr)
    print(f"{'PASS' if report['passed'] else 'FAIL'} carry-forward; custodian_pass={report['custodian_pass']}; "
          f"report sha256 {sha256(raw).hexdigest()}", file=sys.stderr)
    try:
        if args.output is None:
            sys.stdout.buffer.write(raw)
        else:
            descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(raw)
            except OSError:
                args.output.unlink()  # this run created it exclusively; a partial report is never left behind
                raise
    except OSError as error:
        print(f"REFUSED w5_carry_forward_output:{type(error).__name__}", file=sys.stderr)
        return 2
    return status


if __name__ == "__main__":
    raise SystemExit(main())
