"""Run a generated rehearsal while the exact disposable database is owned."""

from hashlib import sha256
import re
from uuid import uuid4

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_native_postgres_admission import LABEL, verify_database_container
from w5_native_role_lifecycle import RoleOwnershipUnverified, retain_unverified, run_owned_role


def run_owned_database(
    *, engine, image, phase, args, approved_args_sha256, environment,
    await_ready, run_rehearsal, reserve_name=lambda: "cloe-w5-database-" + uuid4().hex,
):
    """Keep database creation, rehearsal and exact removal in one failure scope."""
    require_match(type(args) is tuple and len(args) >= 6 and args[:2] == ("--pull", "never")
                  and args[-3:-1] == (image, "-c")
                  and all(type(arg) is str for arg in args)
                  and sha256(canonical_bytes(args)).hexdigest() == digest_value(approved_args_sha256)
                  and type(phase) is str and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}", phase) is not None,
                  "w5_database_owner_argument_pin")
    name = reserve_name()
    environment = tuple(environment)
    identifier = ""
    try:
        identifier = engine["create_database"](("--name", name, "--label", f"{LABEL}={phase}", *args))
        initial = engine["inspect"](identifier)
        require_match(initial.get("Name") == "/" + name and initial.get("Id") == identifier
                      and initial.get("Image") == image and initial.get("Config", {}).get("Labels", {}).get(LABEL) == phase
                      and initial.get("State", {}).get("Status") == "created"
                      and initial.get("State", {}).get("Running") is False,
                      "w5_database_owner_initial_identity")
    except BaseException as error:
        retain_unverified(error, RoleOwnershipUnverified(identifier, image, phase, name))
    command = args[-2:]
    attachment = DatabaseAttachment(identifier, image, phase, command, environment)
    result = None

    def verify(row, *, running):
        require_match(row.get("Name") == "/" + name, "w5_database_owner_name")
        verify_database_container(row, identifier=identifier, image=image, phase=phase,
                                  command=command, environment=environment, running=running)

    def drive(observed):
        nonlocal result
        require_match(observed == identifier, "w5_database_owner_running_identity")
        verify(engine["inspect"](identifier), running=True)
        await_ready(attachment)
        verify(engine["inspect"](identifier), running=True)
        result = run_rehearsal(attachment)
        require_match(type(result) is bytes and bool(result), "w5_database_owner_rehearsal_terminal")
        verify(engine["inspect"](identifier), running=True)
        engine["stop"](identifier)
        return False

    exit_ = run_owned_role(
        identifier, image=image, phase=phase, candidate_name=name, inspect=engine["inspect"],
        preflight=lambda row: verify(row, running=False), start=engine["start"], stop=engine["stop"],
        wait=engine["wait"], remove=engine["remove"], census=engine["census"], interrupt=drive,
    )
    require_match(exit_.permits_terminal_verification and result is not None, "w5_database_owner_unproven_exit")
    return result
