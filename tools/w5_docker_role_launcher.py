"""Connect reviewed W5 role templates to the bound local Docker engine."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import subprocess

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_docker_role_engine import bind_role_engine
from w5_host_command_controls import bind_host_verified_controls
from w5_native_postgres_admission import verify_database_container
from w5_native_role_host import bind_host_role_launcher
from w5_native_rank_transport import refuse_rank_failure


@dataclass(frozen=True, slots=True)
class DatabaseAttachment:
    identifier: str
    image: str
    phase: str
    command: tuple[str, ...]
    environment: tuple[str, ...]

    def identity(self):
        return sha256(canonical_bytes(asdict(self))).hexdigest()


def bind_docker_role_interfaces(
    runtime, *, role_roots, bootstrap_sha256, docker, socket, wait_timeout,
    database, database_sha256, run=subprocess.run, diagnose_generated_rank=False,
):
    """Verify the disposable database anew for each host admission check."""
    require_match(type(database) is DatabaseAttachment and database.identifier == runtime.database
                  and database.phase == runtime.phase and database.identity() == digest_value(database_sha256),
                  "w5_docker_database_attachment")
    require_match(type(database.command) is tuple and type(database.environment) is tuple
                  and all(type(value) is str for value in (*database.command, *database.environment)),
                  "w5_docker_database_attachment_shape")

    def verify_database(selected):
        require_match(selected == database.identifier, "w5_docker_database_attachment_scope")
        row = engine["inspect"](selected)
        require_match(type(row.get("RestartCount")) is int, "w5_docker_database_restart_count")
        verify_database_container(row, identifier=selected, image=database.image, phase=database.phase,
                                  command=database.command, environment=database.environment, running=True)
        return True

    require_match(type(diagnose_generated_rank) is bool, "w5_rank_diagnostic_scope")
    engine = bind_role_engine(docker, socket, verify_database=verify_database, wait_timeout=wait_timeout, run=run)
    mounts = {role: dict(paths) for role, paths in role_roots.items()}
    def observe_rank_failure(exit_):
        require_match(exit_.oom_killed is False, "w5_native_rank_out_of_memory")
        require_match(exit_.interrupted is False, "w5_native_rank_interrupted")
        refuse_rank_failure(exit_.identifier, docker=docker, socket=socket, exit_code=exit_.exit_code, timeout=5.0)

    guest = bind_host_verified_controls(
        runtime, role_roots=mounts, bootstrap_sha256=bootstrap_sha256, engine=engine,
        observe_rank_failure=observe_rank_failure if diagnose_generated_rank else None,
    )
    launch_role = bind_host_role_launcher(
        runtime, rank=mounts["rank"], grade=mounts["grade"], model=mounts["model"], **engine,
    )

    def model(role, command, **kwargs):
        require_match(role == "model", "w5_docker_model_role")
        return launch_role(role, command, **kwargs)

    return guest, model, engine["inspect"], lambda identifier: identifier not in engine["census"]()
