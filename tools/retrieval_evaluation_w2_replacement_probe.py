"""W2 replacement ``probe``: a draft set through the custody chain's own functions, then a full teardown (W2-SUPP-2).

The W2 supplement spec ("Probe"; ADR 0242, amended by ADR 0243). At run-order S2 the custodian runs ``probe`` once
per draft set and round. The fixed cohort, the allocation checks and the draft classes are
``retrieval_evaluation_w2_replacement_probe_inputs``; the receipt format and the tool digest are
``retrieval_evaluation_w2_replacement_receipt``.

**Order.** Everything that reads no live state comes first, then the roots, then the database census:

1. The draft set, the allocation (v2 under the binding and selection pins; its census is the bound allocation's,
   46 under v2), the probe cohort and the probe selection. ``--approval`` refuses ``usage``: the probe consumes and writes no approval record.
2. The live checkout and closure (``cohort.live_checkout``, read-only), so the printed line names what ran.
3. The catalog, as the tail of ``cohort.chain`` and in its order: the consumed exclusions (the canonical empty
   document, iteration 1), the projection receipt (``selection.projection_receipt``, which reaches the projection
   merge ``_documents``), the criteria pin, ``inventory_rows``, ``catalog_bytes``, ``_tasks`` and ``_allocation``.
   A unit test pins this order and every check code against ``chain``'s own.
4. ``--probe-root`` is the set's persistent, mode-0700 plain root outside the checkout, disjoint from
   ``--custody-root``, which is compared and never read. It may hold only this set's earlier receipts, as regular
   files (``w2_custody:roots``), and they must be exactly rounds 1 to round - 1 (``w2_replacement:receipt_round``:
   a gap, a rerun round or a round already written). Each of them must read as its own set's and round's receipt
   (``receipt.read_receipt``; else ``w2_replacement:probe_receipt``). Any live database whose name starts with
   ``w2probe`` refuses ``w2_replacement:databases`` before anything is created; a census that cannot list the
   databases refuses ``w2_replacement:endpoint``. A failed ``psql`` statement refuses ``w2_replacement:psql``.
5. Under one teardown: ``project`` into ``<probe-root>/sources`` (equal to the receipt), the four ``w2probe_*``
   databases, ``build_setup`` into ``<probe-root>/work``, the witness (``open_setup``, the store password,
   ``witness``), and step 4b (``custody_cells.reopen``, the store password, ``read_projected_sources``, then
   ``cell_feasibility.assess`` over the empty exclusions at iteration 1). The step 4b core (the nonce route probe,
   ``cell_key``, attribution and ``reach_route``) is reached only through ``assess``.
6. **Teardown** always runs, also on an interrupt: ``DROP DATABASE IF EXISTS ... WITH (FORCE)`` for the four
   databases, removal of ``sources`` and ``work``, then the census again. A database whose name starts with
   ``w2probe``, an entry left in the probe root other than the kept receipts, or a failed drop or removal refuses
   ``w2_replacement:teardown``, and that code replaces any refusal from the chain. Otherwise the chain's own refusal
   is raised unchanged.
7. **Receipt** (W2-SUPP-DESIGN3 R7). Only after a clean teardown and a classified record, ``probe`` writes
   ``probe-receipt-<set>-<round>.json`` exclusively, mode 0600, in the probe root. It writes and syncs
   ``.probe-receipt-<set>-<round>.json.partial`` first, hard-links it to the receipt name (which never replaces an
   existing file) and removes the partial name, so the receipt name never holds partial bytes. A refused run writes
   none, so it uses no round. The receipt carries the step 4b record's census and verdict (prompter ruling F3), so
   a round that fails only on retained rows is ``infeasible`` and cannot be final. Each draft row also carries the
   record routes it owns (prompter ruling (b), W2-SUPP-3); ``classify`` refuses ``w2_replacement:record``, before
   any receipt is written, unless the draft of slot s owns exactly the routes of task s. The receipt is kept for
   ``ledger``.

**Bypassed** (spec "Probe"): the pending-ledger, disposition and attestation gates (``council_pairs_pin``, ``reduce``),
the approval records, and selection (``select_v2``), which the fixed cohort replaces. Because the probe writes no
document, it also writes no step receipt and checks no output path.

**Output.** One line: ``set``, ``round``, ``drafts_sha256``, ``commit``, ``tree``, ``closure_sha256``, ``drafts``
(slot, commitment, class and owned routes), ``census`` and ``verdict`` (the step 4b record's), ``cell_feasibility_sha256``,
``teardown`` (live ``w2probe`` databases and probe-root entries other than the kept receipts; both 0, since anything
else refuses), ``receipt_sha256`` and ``authors``. Only ``authors`` (slot, ``pass`` or ``fail``, class) is forwarded to authors. Nothing
printed names a path, a query or case text. A refusal prints only its bounded code.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import contextlib
import os
from pathlib import Path
import shutil
import stat
import sys
from types import SimpleNamespace
from typing import Any

import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_w2_bounded_cli import read_input, run_bounded, write_exclusive
import retrieval_evaluation_w2_cell_feasibility as cell_feasibility
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_cohort_tasks import catalog_bytes
import retrieval_evaluation_w2_custody_cells as custody_cells
import retrieval_evaluation_w2_custody_io as custody_io
from retrieval_evaluation_w2_rank_routes import export_store_password
from retrieval_evaluation_w2_rank_supervisor import bounded_run
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
import retrieval_evaluation_w2_replacement_receipt as receipts
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_setup import DATABASE_KEYS, build_setup, open_setup, read_projected_sources
from retrieval_evaluation_w2_view_witness import witness
from retrieval_supplement_primitives import SupplementError, digest_bytes, fail, require, strict_json

PROGRAM = "retrieval_evaluation_w2_replacement_probe"
DATABASE_PREFIX = "w2probe"
PROBE_DATABASES: dict[str, str] = {key: f"{DATABASE_PREFIX}_{key}" for key in DATABASE_KEYS}
SOURCES, WORK = "sources", "work"
ITERATION = 1
ROUNDS: tuple[str, ...] = ("1", "2", "3")
INPUTS: tuple[str, ...] = ("drafts", "base-inventory", "base-selection", "allocation", "criteria")
PATHS: tuple[str, ...] = (*INPUTS, "probe-root", "custody-root", *custody_io.POSTGRES_PATHS)
TEXTS: tuple[str, ...] = ("set", "round", "maintenance-database", *custody_io.POSTGRES_TEXTS)
TEARDOWN = "w2_replacement:teardown"
ENDPOINT = "w2_replacement:endpoint"
ROOTS = "w2_custody:roots"
RECEIPT_ROUND = "w2_replacement:receipt_round"
PROBE_RECEIPT = receipts.RECEIPT
PSQL_TIMEOUT_SECONDS = 600.0
Census = Callable[[], tuple[str, ...]]
RunSql = Callable[[str], None]


def database_census(arguments: Any) -> Census:
    """The live database names on the custodian's endpoint (``custody_io.database_census``)."""
    return custody_io.database_census(arguments, database=arguments.maintenance_database)


def sql_runner(arguments: Any) -> RunSql:
    """One ``psql -X`` statement against the maintenance database, with the census's endpoint and environment."""
    endpoint = custody_io.postgres(arguments, [f"{key}={name}" for key, name in PROBE_DATABASES.items()])
    database = arguments.maintenance_database
    require(type(database) is str and custody_io.plain_text(database) and database.isidentifier(), "usage")
    env = {"PATH": "/usr/bin:/bin", "PGPASSWORD": endpoint.password or "", "PGCONNECT_TIMEOUT": "10"}

    def run(statement: str) -> None:
        command = (endpoint.psql_command, "-X", "-A", "-t", "-q", "-v", "ON_ERROR_STOP=1", "-h", endpoint.host,
                   "-p", str(endpoint.port), "-U", endpoint.user, "-d", database, "-c", statement)
        code, _, _ = bounded_run(command, env=env, timeout=PSQL_TIMEOUT_SECONDS, max_stdout=1024)
        require(code == 0, "w2_replacement:psql")

    return run


def probe_names(census: Census, code: str) -> tuple[str, ...]:
    """The live database names that start with ``w2probe``; a census failure refuses ``code``."""
    try:
        names = census()
    except (OSError, RuntimeError, SupplementError):
        fail(code)
    return tuple(sorted(name for name in names if name.startswith(DATABASE_PREFIX)))


def teardown(probe_root: Path, run_sql: RunSql, census: Census, kept: Sequence[str]) -> dict[str, int]:
    """Drop the four databases, remove both scratch roots, then require an empty census and exactly ``kept`` left."""
    failed = False
    for name in PROBE_DATABASES.values():
        try:
            run_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        except Exception:  # every failed drop is a teardown refusal, never a lost residue
            failed = True
    for child in (SOURCES, WORK):
        path = probe_root / child
        try:
            if path.is_symlink() or (os.path.lexists(path) and not path.is_dir()):
                path.unlink()
            elif path.is_dir():
                shutil.rmtree(path)
        except OSError:
            failed = True
    left = probe_names(census, TEARDOWN)
    try:
        entries = set(os.listdir(probe_root))
    except OSError:
        fail(TEARDOWN)
    roots = entries - set(kept)
    require(not failed and not left and not roots and entries >= set(kept), TEARDOWN)
    return {"databases": len(left), "roots": len(roots)}


def catalog(cohort_inputs: probe_inputs.ProbeCohort, allocation_raw: bytes,
            criteria_raw: bytes) -> tuple[bytes, bytes]:
    """The projection receipt and the catalog, as ``cohort.chain`` derives them after selection, in its order."""
    chosen, inventory = cohort_inputs.selection, cohort_inputs.inventory
    cohort.consumed_exclusions(chosen, EMPTY_EXCLUSIONS)
    receipt = selection.projection_receipt(inventory, chosen, expected_selection=digest_bytes(chosen))
    require(digest_bytes(criteria_raw) == binding.APPROVED_CRITERIA_SHA256, "w2_cohort:criteria_pin")
    criteria = strict_json(criteria_raw)
    rows = selection.inventory_rows(inventory)
    raw = catalog_bytes(rows, strict_json(chosen)["selected"], strict_json(allocation_raw))
    tasks = binding._tasks(raw)
    binding._allocation(allocation_raw, criteria, binding.APPROVED_CRITERIA_SHA256, tasks)
    return receipt, raw


def live_chain(arguments: Any, *, cohort_inputs: probe_inputs.ProbeCohort, receipt: bytes, catalog_raw: bytes,
               allocation_raw: bytes, criteria_raw: bytes, probe_root: Path, run_sql: RunSql) -> bytes:
    """``project``, the databases, ``setup``, the witness and step 4b; returns the feasibility record."""
    chosen, inventory = cohort_inputs.selection, cohort_inputs.inventory
    source_root, work_root = probe_root / SOURCES, probe_root / WORK
    projected = selection.project(inventory, chosen, expected_selection=digest_bytes(chosen), target=source_root)
    require(projected == receipt, "w2_custody:projection")
    for name in PROBE_DATABASES.values():
        run_sql(f"CREATE DATABASE {name}")
    endpoint = custody_io.postgres(arguments, [f"{key}={name}" for key, name in PROBE_DATABASES.items()])
    custody_io.export_password(endpoint)
    result = build_setup(source_root=source_root, projection_receipt_raw=projected,
                         expected_projection_sha256=digest_bytes(projected), work_root=work_root, postgres=endpoint)
    record, destinations = result.setup_record(), result.destinations_document()
    psql = endpoint.psql_command
    reopened = open_setup(work_root=work_root, psql_command=psql, destinations_raw=destinations,
                          setup_record_raw=record)
    export_store_password(reopened)
    observed = witness(setup=reopened, destinations_raw=destinations, setup_record_raw=record, catalog_raw=catalog_raw,
                       expected_catalog_sha256=digest_bytes(catalog_raw), criteria_raw=criteria_raw,
                       allocation_raw=allocation_raw, source_root=source_root, projection_receipt_raw=projected)
    documents = {"destinations": destinations, "setup_record": record}
    reopened = custody_cells.reopen(SimpleNamespace(work_root=work_root), documents, psql,
                                    seal_inputs.destinations_sha256(result.destinations))
    export_store_password(reopened)
    sources = read_projected_sources(source_root, projected, expected_projection_sha256=digest_bytes(projected))
    assessed = cell_feasibility.assess(
        setup=reopened, catalog_raw=catalog_raw, allocation_raw=allocation_raw, criteria_raw=criteria_raw,
        exposure_raw=observed.exposure, inventory_raw=inventory, selection_raw=chosen,
        expected_selection=digest_bytes(chosen), documents=sources, consumed_raw=EMPTY_EXCLUSIONS, iteration=ITERATION)
    return assessed.record


def kept_receipts(probe_root: Path, label: str, round_number: int) -> tuple[str, ...]:
    """The set's earlier receipts in its mode-0700 probe root: exactly rounds 1 to ``round_number`` - 1."""
    names = {receipts.receipt_name(label, number) for number in range(1, receipts.MAX_ROUND + 1)}
    try:
        status = os.lstat(probe_root)
        require(stat.S_ISDIR(status.st_mode) and stat.S_IMODE(status.st_mode) == 0o700, ROOTS)
        entries = tuple(sorted(os.listdir(probe_root)))
        require(all(name in names and stat.S_ISREG(os.lstat(probe_root / name).st_mode) for name in entries), ROOTS)
    except OSError:
        fail(ROOTS)
    require(entries == tuple(receipts.receipt_name(label, number) for number in range(1, round_number)),
            RECEIPT_ROUND)
    for name in entries:
        try:
            raw = (probe_root / name).read_bytes()
        except OSError:
            fail(PROBE_RECEIPT)
        receipts.read_receipt(name, raw)
    return entries


def write_receipt(probe_root: Path, name: str, raw: bytes) -> None:
    """Write and sync ``raw`` under a partial name, then hard-link it to ``name``; an existing ``name`` refuses."""
    partial = probe_root / f".{name}.partial"
    try:
        write_exclusive(partial, raw)
        os.link(partial, probe_root / name, follow_symlinks=False)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(partial)


def _roots(arguments: Any) -> tuple[Path, tuple[str, ...]]:
    probe_root = custody_io.plain_root(arguments.probe_root)
    custody_root = custody_io.plain_root(arguments.custody_root, exists=False)
    require(custody_io.disjoint([probe_root, custody_root]), ROOTS)
    return probe_root, kept_receipts(probe_root, arguments.set, int(arguments.round))


def probe_step(argv: Sequence[str]) -> dict[str, Any]:
    """``probe``: refuse before any write unless every static check passes; tear everything down; print one line."""
    arguments = custody_io.step_parser(paths=PATHS, texts=TEXTS).parse_args(list(argv))
    require(not arguments.approval and arguments.set in probe_inputs.SETS and arguments.round in ROUNDS, "usage")
    raw = {name: read_input(getattr(arguments, name.replace("-", "_"))) for name in INPUTS}
    drafts = probe_inputs.read_draft_set(raw["drafts"], arguments.set)
    allocation = probe_inputs.require_allocation(raw["allocation"])
    cohort_inputs = probe_inputs.probe_cohort(
        base_inventory=raw["base-inventory"], base_selection=raw["base-selection"], drafts=drafts,
        drafts_sha256=digest_bytes(raw["drafts"]), allocation_sha256=allocation.sha256)
    kept = probe_inputs.cohort_commitments(cohort_inputs.selected)
    checkout = cohort.live_checkout()
    receipt, catalog_raw = catalog(cohort_inputs, raw["allocation"], raw["criteria"])
    probe_root, earlier = _roots(arguments)
    census, run_sql = database_census(arguments), sql_runner(arguments)
    require(not probe_names(census, ENDPOINT), "w2_replacement:databases")
    try:
        record = live_chain(arguments, cohort_inputs=cohort_inputs, receipt=receipt, catalog_raw=catalog_raw,
                            allocation_raw=raw["allocation"], criteria_raw=raw["criteria"], probe_root=probe_root,
                            run_sql=run_sql)
    finally:
        torn = teardown(probe_root, run_sql, census, earlier)
    summary, rows = probe_inputs.classify(record, drafts.commitments, allocation.census)
    written = receipts.receipt_bytes(label=drafts.label, round_number=int(arguments.round),
                                     allocation_sha256=allocation.sha256, census=summary["census"],
                                     verdict=summary["verdict"], cohort=kept, rows=rows)
    write_receipt(probe_root, receipts.receipt_name(drafts.label, int(arguments.round)), written)
    return {"set": drafts.label, "round": int(arguments.round), "drafts_sha256": digest_bytes(raw["drafts"]),
            "commit": checkout.commit, "tree": checkout.tree, "closure_sha256": checkout.closure_sha256,
            "drafts": rows, **summary, "cell_feasibility_sha256": digest_bytes(record), "teardown": torn,
            "receipt_sha256": digest_bytes(written), "authors": probe_inputs.authors_view(rows)}


STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {"probe": probe_step}


def main(argv: Sequence[str] | None = None) -> int:
    """``probe`` under the custody interpreter guards; one bounded line on stdout or a refusal code on stderr."""
    words = list(sys.argv[1:] if argv is None else argv)

    def action() -> dict[str, Any]:
        custody_io.check_interpreter()
        require(bool(words) and words[0] in STEPS, "usage")
        return STEPS[words[0]](words[1:])

    return run_bounded(PROGRAM, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
