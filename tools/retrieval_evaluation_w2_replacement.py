"""W2 supplement custodian CLI (W2-SUPP-1; ADR 0242 decision 1; W2 supplement spec; rulings R1 to R9).

Usage: ``retrieval_evaluation_w2_replacement.py <subcommand> --option VALUE ...`` with ``<subcommand>`` one of:

- ``lint`` (``retrieval_evaluation_w2_replacement_lint``): one draft set's failing check names;
- ``ledger``: re-runs ``lint`` for both sets (``w2_replacement:lint`` on any failure), consumes every probe receipt
  of both sets (repeatable ``--probe-receipt``) through the receipt module's ``final_receipts`` and ``check_finals``
  (``retrieval_evaluation_w2_replacement_receipt``, the single owner of the receipt format, which ``probe`` writes
  with), then builds the new inventory, in place (I4), and pending ledger
  (``retrieval_evaluation_w2_replacement_pool``);
- ``screen-inputs`` and ``census`` (``retrieval_evaluation_w2_replacement_screen``): the body-screen inputs and body
  root bound to the new ledger, and the basis counts of its 1,140 pairs with the ledger, inventory and screen-inputs
  digests. ``census`` requires the ledger to match ``--pending-ledger-sha256`` (the one ``ledger`` printed);
- ``council-cases`` and ``label-map`` (``retrieval_evaluation_w2_replacement_council``): the council case file and
  label map, and their verifier;
- ``precheck`` and ``compose`` (``retrieval_evaluation_w2_supplement_compose``, W2-SUPP-3): the S4 carried-status
  precheck over the new attestation inputs, the new attestation, the base pending ledger and attempt 2's attestation;
  and the composed council disposition and its pairs index, which also take the base disposition and label map, the
  new case file and label map and the supplement council's pairs file. Both refuse
  ``w2_replacement:base_attestation_unpinned`` while ``BASE_SOURCE_ATTESTATION_SHA256`` is ``None`` (until
  W2-SUPP-P1), and ``w2_replacement:screen_inputs_unpinned`` while the screen-inputs pin is, before reading any input.

Every draft set, for ``lint`` and ``ledger`` as for ``probe``, is the probe's ``cloe-w2-replacement-draft-set-v1``
(prompter ruling (d), W2-SUPP-3), read under the set label its option names. ``lint`` and ``ledger`` also take
``--history`` and ``--catalog`` (W2-SUPP-6): the base ledger's history and the catalog its ``catalog_sha256`` names,
from which ``pool.read_base`` recomputes every base pair value. The catalog has no pin of its own: it is bound through
the pinned base ledger's ``history_sha256`` and the history's ``catalog_sha256``. In attempt 3 it is the same public
mixed-v1 catalog file as ``--echo-catalog``; a different file refuses ``w2_replacement:ledger_catalog``.

Any other word is ``usage``. Every subcommand runs under the custody interpreter guard (``custody_io.check_interpreter``)
and takes explicit paths. Every pin is read from its module at call time (ruling R9): the base pending ledger against
``pool.BASE_PENDING_LEDGER_SHA256``, the allocation against ``selection.APPROVED_ALLOCATION_SHA256``, the echo catalog
against ``ECHO_CATALOG_SHA256`` (below), and the council inputs against the attestation's
``APPROVED_PENDING_LEDGER_SHA256`` and ``APPROVED_SCREEN_INPUTS_SHA256``, and the base council against
``compose.BASE_SOURCE_ATTESTATION_SHA256``, ``BASE_DISPOSITION_SHA256`` and ``BASE_COUNCIL_CASES_SHA256``; while the
screen-inputs pin is ``None`` (until W2-SUPP-P1) ``council-cases``, ``label-map``, ``precheck`` and ``compose`` refuse
``w2_replacement:screen_inputs_unpinned``. Outputs must
not exist and must not overlap before any input is read; files are written exclusively (0600) and the body root with
mode 0700. The CLI prints one canonical ASCII line of digests and counts (``lint``: its result, which names checks and
slots only), or one bounded refusal on standard error with exit status 2. ``lint`` prints its result and then refuses
with ``w2_replacement:lint`` unless the verdict is ``pass``. No output names a path or case content.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import os
from pathlib import Path
import sys
from typing import Any, NoReturn

from retrieval_evaluation_w2_bounded_cli import directory, read_input, run_bounded, write_exclusive
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_replacement_council as council
import retrieval_evaluation_w2_replacement_lint as replacement_lint
import retrieval_evaluation_w2_replacement_pool as pool
from retrieval_evaluation_w2_replacement_probe_inputs import read_draft_set
import retrieval_evaluation_w2_replacement_receipt as receipt
import retrieval_evaluation_w2_replacement_screen as screen
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_supplement_compose as compose
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, fail, is_digest, require

PROGRAM = "retrieval_evaluation_w2_replacement"
# Canonical ASCII digest of src/test/fixtures/retrieval_evaluation/mixed-v1/tasks/catalog-v1.json (criteria v2's
# ``catalog_sha256``), the echo calibration input (W2 supplement spec, "Lint").
ECHO_CATALOG_SHA256 = "sha256:8da52c1a477a78ba5f467892690e2f59045326d18ba371d693dda157736a80a1"
LINT_PATHS: tuple[str, ...] = ("base-pending-ledger", "base-inventory", "exclusions", "base-screen-inputs",
                               "allocation", "echo-catalog", "history", "catalog")
COUNCIL_PATHS: tuple[str, ...] = ("pending-ledger", "base-pending-ledger", "inventory", "history", "screen-inputs",
                                  "catalog", "historical-index")
PRECHECK_PATHS: tuple[str, ...] = (*attestation.ATTESTATION_OPTIONS, "attestation", "base-pending-ledger",
                                   "base-attestation")
COMPOSE_PATHS: tuple[str, ...] = (*PRECHECK_PATHS, "base-disposition", "base-label-map", "council-cases", "label-map",
                                  "supplement-pairs")


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise SupplementError("usage")


def _arguments(argv: Sequence[str], paths: Sequence[str], texts: Sequence[str] = (),
               repeated: Sequence[str] = ()) -> argparse.Namespace:
    parser = _Parser(prog=PROGRAM, add_help=False, allow_abbrev=False)
    for name in paths:
        parser.add_argument(f"--{name}", required=True, type=Path)
    for name in texts:
        parser.add_argument(f"--{name}", required=True)
    for name in repeated:
        parser.add_argument(f"--{name}", required=True, type=Path, action="append")
    return parser.parse_args(list(argv))


def _read(arguments: argparse.Namespace, *names: str) -> tuple[bytes, ...]:
    return tuple(read_input(getattr(arguments, name.replace("-", "_"))) for name in names)


def _lint_inputs(set_name: str, drafts: bytes, other: bytes, raws: Mapping[str, bytes],
                 base_body_root: Path) -> replacement_lint.LintInputs:
    return replacement_lint.LintInputs(
        set_name=set_name, drafts=drafts, other_drafts=other, base_pending_ledger=raws["base-pending-ledger"],
        base_inventory=raws["base-inventory"], history=raws["history"], catalog=raws["catalog"],
        exclusions=raws["exclusions"],
        base_screen_inputs=raws["base-screen-inputs"], base_body_root=base_body_root, allocation=raws["allocation"],
        echo_catalog=raws["echo-catalog"], expected_base_sha256=pool.BASE_PENDING_LEDGER_SHA256,
        expected_allocation_sha256=selection.APPROVED_ALLOCATION_SHA256, expected_echo_sha256=ECHO_CATALOG_SHA256)


@dataclass(frozen=True)
class LedgerInputs:
    """``ledger``'s inputs: lint's (by option name), both sets, the base body root and every named receipt."""

    raws: Mapping[str, bytes]
    set_a: bytes
    set_b: bytes
    base_body_root: Path
    receipts: Sequence[tuple[str, bytes]]


def checked_ledger(inputs: LedgerInputs) -> tuple[pool.Replacement, dict[str, dict[str, Any]]]:
    """Lint both sets (each against the other), require the probe receipts, then build the ledger (ruling R7)."""
    sets = {"A": inputs.set_a, "B": inputs.set_b}
    for name, other in (("A", "B"), ("B", "A")):
        verdict = replacement_lint.lint(_lint_inputs(name, sets[name], sets[other], inputs.raws,
                                                     inputs.base_body_root))["verdict"]
        require(verdict == "pass", "w2_replacement:lint")
    raws = inputs.raws
    base = pool.read_base(raws["base-pending-ledger"], raws["base-inventory"], history_raw=raws["history"],
                          catalog_raw=raws["catalog"], expected_ledger_sha256=pool.BASE_PENDING_LEDGER_SHA256)
    withdrawn = pool.withdrawn_commitments(base, raws["exclusions"])
    finals = receipt.final_receipts(inputs.receipts)
    drafts = {name: list(read_draft_set(raw, name).commitments) for name, raw in sets.items()}
    receipt.check_finals(
        finals["A"], finals["B"], drafts_a=drafts["A"], drafts_b=drafts["B"],
        retained={commitment: row for commitment, row in base.rows.items() if commitment not in withdrawn},
        allocation_raw=raws["allocation"], expected_allocation_sha256=selection.APPROVED_ALLOCATION_SHA256)
    result = pool.build_ledger(raws["base-pending-ledger"], raws["base-inventory"], raws["exclusions"],
                               inputs.set_a, inputs.set_b, history_raw=raws["history"],
                               catalog_raw=raws["catalog"], expected_base_sha256=pool.BASE_PENDING_LEDGER_SHA256)
    return result, finals


def ledger_step(argv: Sequence[str]) -> dict[str, Any]:
    arguments = _arguments(argv, (*LINT_PATHS, "set-a", "set-b", "base-body-root", "inventory-output",
                                  "ledger-output"), repeated=("probe-receipt",))
    custody_io.outputs_absent([arguments.inventory_output, arguments.ledger_output])
    raws = dict(zip(LINT_PATHS, _read(arguments, *LINT_PATHS), strict=True))
    set_a, set_b = _read(arguments, "set-a", "set-b")
    named = [(path.name, read_input(path)) for path in arguments.probe_receipt]
    result, finals = checked_ledger(LedgerInputs(raws, set_a, set_b, directory(arguments.base_body_root), named))
    write_exclusive(arguments.inventory_output, result.inventory_raw)
    write_exclusive(arguments.ledger_output, result.ledger_raw)
    inputs = [("base_pending_ledger", raws["base-pending-ledger"]), ("base_inventory", raws["base-inventory"]),
              ("exclusions", raws["exclusions"]), ("history", raws["history"]), ("catalog", raws["catalog"]),
              ("set_a", set_a), ("set_b", set_b)]
    return {**pool.ledger_summary(result, inputs),
            **{f"probe_receipt_{name.lower()}_sha256": digest_bytes(canonical_bytes(final, ascii_only=True))
               for name, final in finals.items()},
            "probe_rounds": {name: final["round"] for name, final in finals.items()},
            "probe_tool_sha256": receipt.probe_tool_sha256()}


def screen_inputs_step(argv: Sequence[str]) -> dict[str, Any]:
    arguments = _arguments(argv, ("base-pending-ledger", "base-screen-inputs", "base-body-root", "pending-ledger",
                                  "inventory", "screen-inputs-output", "body-root-output"))
    custody_io.outputs_absent([arguments.screen_inputs_output, arguments.body_root_output])
    base_ledger, base_screen, new_ledger, inventory = _read(
        arguments, "base-pending-ledger", "base-screen-inputs", "pending-ledger", "inventory")
    result = screen.build_screen_inputs(
        base_ledger, base_screen, directory(arguments.base_body_root), new_ledger, inventory,
        expected_base_sha256=pool.BASE_PENDING_LEDGER_SHA256, target=arguments.body_root_output.absolute())
    write_exclusive(arguments.screen_inputs_output, result.raw)
    return {"screen_inputs_sha256": digest_bytes(result.raw), "pending_ledger_sha256": digest_bytes(new_ledger),
            "carried": result.carried, "added": result.added, "bodies_copied": result.bodies_copied,
            "bodies_written": result.bodies_written}


def census_step(argv: Sequence[str]) -> dict[str, Any]:
    arguments = _arguments(argv, ("pending-ledger", "inventory", "history", "screen-inputs", "body-root"),
                           ("pending-ledger-sha256",))
    require(is_digest(arguments.pending_ledger_sha256), "usage")
    ledger, inventory, history, screen_inputs = _read(arguments, "pending-ledger", "inventory", "history",
                                                      "screen-inputs")
    return screen.census(ledger, inventory, history, screen_inputs, directory(arguments.body_root),
                         expected_ledger_sha256=arguments.pending_ledger_sha256)


def lint_step(argv: Sequence[str]) -> dict[str, Any]:
    arguments = _arguments(argv, (*LINT_PATHS, "drafts", "other-drafts", "base-body-root"), ("set",))
    require(arguments.set in pool.SETS, "usage")
    raws = dict(zip(LINT_PATHS, _read(arguments, *LINT_PATHS), strict=True))
    drafts, other = _read(arguments, "drafts", "other-drafts")
    result = replacement_lint.lint(_lint_inputs(arguments.set, drafts, other, raws,
                                                directory(arguments.base_body_root)))
    if result["verdict"] != "pass":
        sys.stdout.write(canonical_bytes(result, ascii_only=True).decode("ascii") + "\n")
        fail("w2_replacement:lint")
    return result


def _council_inputs(arguments: argparse.Namespace) -> council.CouncilInputs:
    screen_pin = attestation.APPROVED_SCREEN_INPUTS_SHA256
    if screen_pin is None:
        fail("w2_replacement:screen_inputs_unpinned")
    raws = dict(zip(COUNCIL_PATHS, _read(arguments, *COUNCIL_PATHS), strict=True))
    return council.CouncilInputs(
        pending_ledger=raws["pending-ledger"], base_pending_ledger=raws["base-pending-ledger"],
        inventory=raws["inventory"], history=raws["history"], screen_inputs=raws["screen-inputs"],
        body_root=directory(arguments.body_root), catalog=raws["catalog"],
        historical_index=raws["historical-index"],
        expected_pending_ledger_sha256=attestation.APPROVED_PENDING_LEDGER_SHA256,
        expected_base_sha256=pool.BASE_PENDING_LEDGER_SHA256, expected_screen_inputs_sha256=screen_pin)


def council_cases_step(argv: Sequence[str]) -> dict[str, Any]:
    arguments = _arguments(argv, (*COUNCIL_PATHS, "body-root", "council-cases-output", "label-map-output"))
    custody_io.outputs_absent([arguments.council_cases_output, arguments.label_map_output])
    case_raw, map_raw = council.council_cases(_council_inputs(arguments))
    write_exclusive(arguments.council_cases_output, case_raw)
    write_exclusive(arguments.label_map_output, map_raw)
    return {"council_cases_sha256": digest_bytes(case_raw), "label_map_sha256": digest_bytes(map_raw),
            "candidates": attestation.CANDIDATES, "historical": attestation.HISTORICAL,
            "judged_pairs": council.JUDGED_PAIRS}


def label_map_step(argv: Sequence[str]) -> dict[str, Any]:
    arguments = _arguments(argv, (*COUNCIL_PATHS, "body-root", "council-cases", "label-map"))
    case_raw, map_raw = _read(arguments, "council-cases", "label-map")
    return council.verify_label_map(_council_inputs(arguments), case_raw, map_raw)


def _precheck_inputs(arguments: argparse.Namespace) -> compose.PrecheckInputs:
    """The pins first (base attestation, then screen inputs), at call time; then the inputs, read once each."""
    base_pin = compose.BASE_SOURCE_ATTESTATION_SHA256
    if base_pin is None:
        fail(compose.UNPINNED)
    if attestation.APPROVED_SCREEN_INPUTS_SHA256 is None:
        fail("w2_replacement:screen_inputs_unpinned")
    new_attestation, base_ledger, base_attestation = _read(arguments, "attestation", "base-pending-ledger",
                                                           "base-attestation")
    return compose.PrecheckInputs(
        attestation_inputs=attestation.inputs_from(arguments), attestation=new_attestation,
        base_pending_ledger=base_ledger, base_attestation=base_attestation,
        expected_base_ledger_sha256=pool.BASE_PENDING_LEDGER_SHA256, expected_base_attestation_sha256=base_pin)


def precheck_step(argv: Sequence[str]) -> dict[str, Any]:
    """S4: the carried-status precheck; aggregates and digests only."""
    arguments = _arguments(argv, PRECHECK_PATHS)
    carried = compose.carried_pairs(_precheck_inputs(arguments))
    return {"carried": len(carried.pairs), "added": len(carried.added),
            "base_pending_ledger_sha256": carried.base.sha256, "pending_ledger_sha256": carried.ledger.sha256,
            "base_source_attestation_sha256": carried.base_attestation_sha256,
            "source_attestation_sha256": carried.attestation_sha256}


def compose_step(argv: Sequence[str]) -> dict[str, Any]:
    """S5: the composed disposition and pairs index, written exclusively; digests and counts only."""
    arguments = _arguments(argv, (*COMPOSE_PATHS, "disposition-output", "pairs-index-output"))
    custody_io.outputs_absent([arguments.disposition_output, arguments.pairs_index_output])
    precheck = _precheck_inputs(arguments)
    base_disposition, base_label_map, cases, label_map, supplement = _read(
        arguments, "base-disposition", "base-label-map", "council-cases", "label-map", "supplement-pairs")
    result = compose.compose(compose.ComposeInputs(
        precheck=precheck, base_disposition=base_disposition, base_label_map=base_label_map, council_cases=cases,
        label_map=label_map, supplement_pairs=supplement,
        expected_base_disposition_sha256=compose.BASE_DISPOSITION_SHA256,
        expected_base_council_cases_sha256=compose.BASE_COUNCIL_CASES_SHA256))
    write_exclusive(arguments.disposition_output, result.raw)
    write_exclusive(arguments.pairs_index_output, result.index_raw)
    return {**result.digests, **result.counts, "pairs": attestation.PAIRS,
            "semantic_eligible": result.semantic_eligible}


STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {
    "lint": lint_step, "ledger": ledger_step, "screen-inputs": screen_inputs_step, "census": census_step,
    "council-cases": council_cases_step, "label-map": label_map_step, "precheck": precheck_step,
    "compose": compose_step,
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand under the interpreter guard and print its bounded output."""
    words = list(sys.argv[1:] if argv is None else argv)

    def action() -> dict[str, Any]:
        custody_io.check_interpreter()
        require(bool(words) and words[0] in STEPS, "usage")
        return STEPS[words[0]](words[1:])

    return run_bounded(PROGRAM, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
