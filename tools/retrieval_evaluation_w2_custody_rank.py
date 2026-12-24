"""W2 custody steps 6 and 7 (W2-BUILD-12): admit, grant and rank.

- **Step 6, ``admit``.** Every root is checked before the first write: the request and inputs roots are existing,
  empty, mode-0700 and disjoint from each other and from the work, source, control and custody roots
  (``w2_custody:roots``; "Root overlap before consumption"), the control root and the native receipt directory do not
  exist yet. It then authenticates the study against the approved binding and the approved setup documents, reopens
  the setup, plans the native commands with the live layouts, projects the admission with the seal's attempt
  identifier, writes the rank inputs, re-materializes both native views under the request root, stages the native
  inputs, re-plans every native command from the materialized views (``w2_custody:native_plan``), publishes the
  routes config and copies of the setup record and destinations document under ``role/``, emits the setup-cost
  receipt and runs the stale controls on stores of its own. The native receipt directory in the shared work root is
  created only after the stale controls pass. It prints exactly ``admission_sha256``,
  ``setup_cost_sha256`` and ``stale_controls_sha256``.
- **Step 7a, ``grant``.** Mints the one-use grant only after the step 6 approval names the stale-control receipt of
  the same admission (prompter ruling (a)): both control receipts must match their approved digests and name the
  approved admission and binding. Both images must be local arm64 images whose ``.Id`` is the given ID, and the
  database container must carry the database label. The recipe runs the shipped live bootstrap with
  ``container:<database>`` networking, the checkout read-only and the work root writable. It prints exactly
  ``grant_sha256``.
- **Step 7b, ``rank``.** Runs the caller's anchor guard, ``launch_rank`` with the same role, then the guard again,
  also when the launch refuses (a failing after-guard then replaces that refusal with
  ``w2_custody:anchor_guard_after``). It prints exactly ``grant_sha256`` and ``rank_exit_sha256``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_matched_binding import SOURCE_MEMBER, authenticate_matched_study
from retrieval_evaluation_mixed_native_delivery import native_command_sha256
from retrieval_evaluation_mixed_ranking import MixedNativeRoute
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES
from retrieval_evaluation_mixed_schedule import decode_mixed_execution_schedule
from retrieval_evaluation_w2_bounded_cli import read_input, write_exclusive
from retrieval_evaluation_w2_custody_approvals import approved_bytes, approved_value
from retrieval_evaluation_w2_custody_build import approved_setup, field_of, read_custody_root, step_arguments
import retrieval_evaluation_w2_custody_io as custody_io
from retrieval_evaluation_w2_rank_engine import NATIVE_ARM, planned_command_sha256, project_rank_admission
from retrieval_evaluation_w2_rank_exit import rank_grant
from retrieval_evaluation_w2_rank_inputs import DECLARATION, read_rank_inputs, write_rank_inputs
from retrieval_evaluation_w2_rank_launch import RoleSpec, launch_rank, role_recipe
import retrieval_evaluation_w2_rank_routes as rank_routes
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_w2_setup import open_setup, setup_cost_receipt
from retrieval_evaluation_w2_stale_controls import run_stale_controls
from retrieval_supplement_primitives import MAX_JSON_BYTES, digest_bytes, require

LIVE_ROLE_ENTRY = custody_io.REPO / "tools" / "retrieval_evaluation_w2_rank_role_live.py"
ADMIT_INPUTS = ("setup-record", "destinations", "projection")
ADMIT_ROOTS = ("custody-root", "work-root", "source-root", "request-root", "inputs-root")


def _roots(arguments: Any, names: Sequence[str]) -> dict[str, Path]:
    return {name: custody_io.plain_root(getattr(arguments, name.replace("-", "_"))) for name in names}


def admit(argv: Sequence[str]) -> dict[str, Any]:
    """Step 6: project the admission, emit the setup-cost receipt and run the stale controls."""
    arguments, approvals = step_arguments(
        argv, "admit", paths=(*ADMIT_INPUTS, *ADMIT_ROOTS, "control-root", *custody_io.POSTGRES_PATHS),
        texts=("attempt-id", *custody_io.POSTGRES_TEXTS), many_texts=("control-database",),
        outputs=("setup-cost-output", "stale-controls-output"))
    roots = _roots(arguments, ADMIT_ROOTS)
    control_root = custody_io.plain_root(arguments.control_root, exists=False)
    request_root, inputs_root, work_root = roots["request-root"], roots["inputs-root"], roots["work-root"]
    require(custody_io.disjoint([*roots.values(), control_root]), "w2_custody:roots")
    for root in (request_root, inputs_root):
        custody_io.empty_private(root, "w2_custody:roots")
    receipts = work_root / rank_routes.RECEIPTS_DIRECTORY
    require(not receipts.exists() and not receipts.is_symlink(), "w2_custody:roots")
    control = custody_io.postgres(arguments, arguments.control_database)
    documents = {name: read_input(getattr(arguments, name.replace("-", "_"))) for name in ADMIT_INPUTS}
    record, destinations_raw = documents["setup-record"], documents["destinations"]
    destinations = approved_setup(approvals, setup_record_raw=record, destinations_raw=destinations_raw)
    binding_sha256 = approvals["seal"]["binding_sha256"]
    binding_raw, bound = read_custody_root(roots["custody-root"], binding_sha256)
    checkout = custody_io.live_checkout()
    study = authenticate_matched_study(binding_raw, bound, expected_binding_sha256=binding_sha256,
                                       destination_digests=destinations,
                                       live_candidate_digests=checkout.closure_digests)
    reopened = open_setup(work_root=work_root, psql_command=control.psql_command, destinations_raw=destinations_raw,
                          setup_record_raw=record)
    rank_routes.export_store_password(reopened)
    custody_io.export_password(control)
    config_raw = rank_routes.routes_config(work_root=work_root, request_root=request_root,
                                           source_root=custody_io.REPO, setup_record_raw=record,
                                           destinations_raw=destinations_raw)
    layouts = rank_routes.layouts(rank_routes.read_routes_config(config_raw, digest_bytes(config_raw)), reopened)
    natives = {generation: MixedNativeRoute(store.pin, layouts[generation].view, store.inputs, store.policy,
                                            store.aliases, layouts[generation])
               for generation, store in reopened.native_stores.items()}
    planned: dict[int, str] = {}

    def native_command(entry: Any) -> str:
        planned[entry.ordinal] = planned_command_sha256(natives[entry.generation], entry)
        return planned[entry.ordinal]

    admission = project_rank_admission(study, attempt_id=arguments.attempt_id,
                                       candidate_sources=custody_io.candidate_sources(checkout),
                                       native_command=native_command, request_root=request_root)
    write_rank_inputs(inputs_root, admission)
    schedule = decode_mixed_execution_schedule(admission.schedule, expected_sha256=admission.schedule_sha256,
                                               expected_attempt_id=admission.attempt_id,
                                               expected_cases=admission.authority.cases)
    views = rank_routes.materialize_views(reopened, request_root)
    rank_routes.stage_inputs(schedule, request_root, views)
    replanned = {entry.ordinal: native_command_sha256(*_argv_cwd(replace(layouts[entry.generation],
                                                                         view=views[entry.generation]), entry))
                 for entry in schedule.entries if entry.arm == NATIVE_ARM}
    require(replanned == planned and len(planned) > 0, "w2_custody:native_plan")
    for member, raw in ((rank_routes.ROUTES_MEMBER, config_raw), (rank_routes.SETUP_RECORD_MEMBER, record),
                        (rank_routes.DESTINATIONS_MEMBER, destinations_raw)):
        publish_member(request_root, member, raw)
    members = [(entry.member, read_member(request_root, entry.member, max_bytes=MAX_REQUEST_BYTES,
                                          expected_sha256=entry.request_sha256)) for entry in schedule.entries]
    setup_cost = setup_cost_receipt(
        reopened=reopened, setup_record_raw=record, destinations_raw=destinations_raw,
        binding_sha256=binding_sha256, admission_sha256=admission.admission_sha256,
        declaration_raw=admission.declaration, schedule_raw=admission.schedule, members=members)
    stale = run_stale_controls(
        reopened=reopened, setup_record_raw=record, destinations_raw=destinations_raw,
        binding_sha256=binding_sha256, admission_sha256=admission.admission_sha256,
        declaration_raw=admission.declaration, schedule_raw=admission.schedule, members=members,
        source_root=roots["source-root"], projection_receipt_raw=documents["projection"],
        control_root=control_root, control_postgres=control)
    receipts.mkdir(mode=0o700)  # last, so a refusal above leaves the shared work root as it was
    write_exclusive(arguments.setup_cost_output, setup_cost)
    write_exclusive(arguments.stale_controls_output, stale)
    return {"admission_sha256": admission.admission_sha256, "setup_cost_sha256": digest_bytes(setup_cost),
            "stale_controls_sha256": digest_bytes(stale)}


def _argv_cwd(layout: Any, entry: Any) -> tuple[tuple[str, ...], Path]:
    launch = layout.plan(entry)
    return launch.argv, launch.cwd


def live_rank_role(network: str, work_root: Path, request_root: Path) -> RoleSpec:
    """The shipped live bootstrap: checkout read-only, work root writable, routes config path and digest as extras."""
    config = request_root / rank_routes.ROUTES_MEMBER
    raw = read_member(request_root, rank_routes.ROUTES_MEMBER, max_bytes=MAX_JSON_BYTES)
    routes = rank_routes.read_routes_config(raw, digest_bytes(raw))
    require(routes["request_root"] == str(request_root) and routes["work_root"] == str(work_root)
            and routes["source_root"] == str(custody_io.REPO), "w2_custody:routes_config")
    return RoleSpec(network, LIVE_ROLE_ENTRY, (custody_io.REPO / "tools", custody_io.REPO / "src/main/python"),
                    ((custody_io.REPO, False), (work_root, True)), (str(config), digest_bytes(raw)))


RANK_ROOTS = ("inputs-root", "request-root", "attempts-root", "ledger-root", "work-root")


def _rank_role(arguments: Any, roots: Mapping[str, Path], postgres_image: str) -> tuple[RoleSpec, Any]:
    docker = custody_io.docker_cli(arguments.docker)
    network = custody_io.database_container(docker, arguments.database_container, postgres_image)
    require(custody_io.disjoint([*roots.values(), custody_io.REPO]), "w2_custody:roots")
    return live_rank_role(network, roots["work-root"], roots["request-root"]), docker


def grant(argv: Sequence[str]) -> dict[str, Any]:
    """Step 7a: mint the one-use rank grant once the stale controls of this admission were approved."""
    arguments, approvals = step_arguments(
        argv, "grant", paths=(*RANK_ROOTS, "setup-cost", "stale-controls", "docker"),
        texts=("sdk-image", "postgres-image", "database-container", "grant-serial"), outputs=("grant-output",))
    roots = _roots(arguments, RANK_ROOTS)
    admission_sha256, binding_sha256 = approvals["admit"]["admission_sha256"], approvals["seal"]["binding_sha256"]
    controls = [approved_bytes(approvals, "admit", field, read_input(path)) for field, path in (
        ("setup_cost_sha256", arguments.setup_cost), ("stale_controls_sha256", arguments.stale_controls))]
    for raw in controls:
        approved_value(approvals, "admit", "admission_sha256", field_of(raw, "admission_sha256"))
        approved_value(approvals, "seal", "binding_sha256", field_of(raw, "binding_sha256"))
    destinations_sha256 = field_of(controls[0], "destinations_sha256")
    require(destinations_sha256 == field_of(controls[1], "destinations_sha256"), "w2_custody:controls")
    declaration = read_member(roots["inputs-root"], DECLARATION, max_bytes=MAX_JSON_BYTES,
                              expected_sha256=admission_sha256)
    anchors = (admission_sha256, field_of(declaration, "schedule_sha256"), destinations_sha256)
    admission = read_rank_inputs(roots["inputs-root"], admission_sha256=anchors[0], schedule_sha256=str(anchors[1]),
                                 destinations_sha256=str(anchors[2]))
    require(digest_bytes(admission.source_files[SOURCE_MEMBER]) == binding_sha256, "w2_custody:binding")
    custody_io.empty_private(roots["attempts-root"], "w2_custody:roots")
    role, docker = _rank_role(arguments, roots, arguments.postgres_image)
    sdk, postgres = (custody_io.local_image(docker, image) for image in (arguments.sdk_image, arguments.postgres_image))
    recipe = role_recipe(role, sdk_image=sdk, inputs_root=roots["inputs-root"], request_root=roots["request-root"],
                         attempts_root=roots["attempts-root"], anchors=(anchors[0], str(anchors[1]), str(anchors[2])))
    checkout = custody_io.live_checkout()
    raw = rank_grant(
        grant_serial=arguments.grant_serial, binding_sha256=binding_sha256, attempt_id=admission.attempt_id,
        admission_sha256=anchors[0], schedule_sha256=anchors[1], destinations_sha256=anchors[2],
        commit=checkout.commit, tree=checkout.tree, closure_sha256=seal_inputs.closure_sha256(checkout.closure_digests),
        sdk_image=sdk, postgres_image=postgres, role_recipe_sha256=recipe.sha256,
        ledger_root_identity=list(root_identity(roots["ledger-root"])),
        attempts_root_identity=list(root_identity(roots["attempts-root"])))
    write_exclusive(arguments.grant_output, raw)
    return {"grant_sha256": digest_bytes(raw)}


def rank(argv: Sequence[str]) -> dict[str, Any]:
    """Step 7b: anchor guard, one supervised rank, anchor guard; prints the grant and rank exit digests."""
    arguments, approvals = step_arguments(
        argv, "rank", paths=(*RANK_ROOTS, "exit-root", "grant", "docker", "anchor-guard"),
        texts=("postgres-image", "database-container"))
    roots = _roots(arguments, (*RANK_ROOTS, "exit-root"))
    grant_raw = approved_bytes(approvals, "grant", "grant_sha256", read_input(arguments.grant))
    require(field_of(grant_raw, "postgres_image") == arguments.postgres_image, "w2_custody:image")
    custody_io.anchor_guard(arguments.anchor_guard, "before", "rank")
    try:
        role, docker = _rank_role(arguments, roots, arguments.postgres_image)
        raw = launch_rank(grant_raw=grant_raw, expected_grant_sha256=approvals["grant"]["grant_sha256"],
                          inputs_root=roots["inputs-root"], request_root=roots["request-root"],
                          attempts_root=roots["attempts-root"], ledger_root=roots["ledger-root"],
                          exit_root=roots["exit-root"], role=role, run_docker=docker,
                          checkout=custody_io.live_checkout())
    finally:
        custody_io.anchor_guard(arguments.anchor_guard, "after", "rank")
    return {"grant_sha256": digest_bytes(grant_raw), "rank_exit_sha256": digest_bytes(raw)}


STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {"admit": admit, "grant": grant, "rank": rank}
