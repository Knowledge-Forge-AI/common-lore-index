"""Run the generated W5 components under the one disposable database owner."""

from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from common_lore_index.ops.config_local import load_graph_registry_config_home, local_graph_binding
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_docker_native_study import run_docker_native_study
from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_owned_postgres_setup import prepare_owned_generated_postgres
from w5_generated_publication_ownership import give_generated_publications_to_guest
from w5_generated_role_staging import bind_generated_grade_release, stage_generated_rank
from w5_generated_sqlite_lease import hold_generated_sqlite_snapshot
from w5_native_control_issuer import PublicationFiles
from w5_native_database_owner import run_owned_database
from w5_native_role_host import HostRuntime
from w5_postgres_grade_transition import StudyDatabase


@dataclass(frozen=True, slots=True)
class RehearsalDockerd:
    docker: Path
    socket: Path
    phase: str
    sdk_image: str
    database_image: str
    database_command: tuple[str, ...]
    database_command_sha256: str
    database_environment: tuple[str, ...]
    guest_uid: int
    guest_gid: int


def run_generated_rehearsal(
    *, fixture, root, owned_engine, docker_runtime: RehearsalDockerd, publisher,
    catalog_identity, approved_protocol, operator_decision, capsule_programs, release,
    measure_guest_owners, approve_rank, approve_grade, admit_component,
    model_bootstrap, model_pins, worker_source_closure, attempt_id, wait_timeout, controller_timeout,
    interrupt_after_reservation=False,
):
    """Return a grade terminal only after exact runtime cleanup succeeds."""
    runtime = docker_runtime
    require_match(type(runtime) is RehearsalDockerd and set(capsule_programs) == {"rank", "grade"}
                  and capsule_programs["rank"].bootstrap == capsule_programs["grade"].bootstrap,
                  "w5_generated_rehearsal_runtime")
    require_match(type(runtime.guest_uid) is int and runtime.guest_uid > 0
                  and type(runtime.guest_gid) is int and runtime.guest_gid > 0, "w5_generated_rehearsal_runtime")
    digest_value(approved_protocol)
    digest_value(operator_decision)
    setup: tuple[DatabaseAttachment, StudyDatabase, PublicationFiles, Callable[..., object]] | None = None

    def prepare_database(database):
        nonlocal setup
        require_match(setup is None, "w5_generated_rehearsal_setup_replay")
        route, files, admit_rank = prepare_owned_generated_postgres(
            fixture=fixture, root=root, database=database, inspect=owned_engine["inspect"], publisher=publisher,
            catalog_identity=catalog_identity,
        )
        setup = database, route, files, admit_rank

    def run_roles(database):
        require_match(setup is not None and setup[0] == database, "w5_generated_rehearsal_setup")
        assert setup is not None
        _, route, files, admit_rank = setup
        endpoint_digest = database.identity()
        guest = HostRuntime(runtime.sdk_image, runtime.phase, runtime.guest_uid, runtime.guest_gid, database.identifier)
        guest.validate()
        owner = dict(guest_uid=runtime.guest_uid, guest_gid=runtime.guest_gid)
        config = load_graph_registry_config_home(fixture.mounts["rank"]["/publications"] / "sqlite-local")
        graph, = config.graphs
        with hold_generated_sqlite_snapshot(
            fixture.sqlite_database, local_graph_binding(graph), expected_run=fixture.sqlite_run,
            expected_generation=fixture.sqlite_generation, **owner,
        ) as verify_sqlite:
            give_generated_publications_to_guest(fixture.mounts["rank"]["/publications"], **owner)
            owners = measure_guest_owners(guest, fixture.mounts)
            rank, rank_template = stage_generated_rank(
                fixture=fixture, files=files, program=capsule_programs["rank"], owners=owners, release=release,
                decision_sha256=operator_decision, protocol_sha256=approved_protocol, **owner,
            )
            rank_sha = rank.identity()
            require_match(digest_value(approve_rank(rank_sha, endpoint_digest)) == rank_sha, "w5_generated_rehearsal_rank_grant")
            authorize, load_grade_plan, load_grade_template = bind_generated_grade_release(
                fixture=fixture, files=files, program=capsule_programs["grade"], owners=owners, rank=rank,
                rank_approval_sha256=rank_sha, approve_grade=approve_grade, **owner,
            )
            lease = SimpleNamespace(
                runtime=guest, database=database, database_sha256=endpoint_digest, database_route=route,
                postgres_port=publisher.database_port, postgres_uid=publisher.database_uid, role_roots=fixture.mounts,
                rank_plan=rank, rank_approval_sha256=rank_sha, rank_template=rank_template,
            )
            admit_rank()
            result = run_docker_native_study(
                owned_runtime=nullcontext(lease), docker=runtime.docker, socket=runtime.socket,
                bootstrap_sha256=sha256(capsule_programs["rank"].bootstrap).hexdigest(),
                model_bootstrap=model_bootstrap, model_pins=model_pins, wait_timeout=wait_timeout,
                controller_timeout=controller_timeout, worker_source_closure=worker_source_closure,
                attempt_id=attempt_id, issue_admission=lambda ready, request: admit_component(rank, ready, request),
                catalog_identity=catalog_identity, await_grade_authorization=authorize, load_grade_plan=load_grade_plan,
                load_grade_template=load_grade_template, reviewed_grade_source=capsule_programs["grade"].source_manifest_sha256,
                reviewed_grade_owner=owners.grader, interrupt_after_reservation=interrupt_after_reservation,
            )
            require_match(verify_sqlite() is True, "w5_generated_rehearsal_sqlite")
        return result

    return run_owned_database(
        engine=owned_engine, image=runtime.database_image, phase=runtime.phase, args=runtime.database_command,
        approved_args_sha256=runtime.database_command_sha256, environment=runtime.database_environment,
        await_ready=prepare_database, run_rehearsal=run_roles,
    )
