"""Build the source-bound native rank or grade command before plan admission."""

from hashlib import sha256
from pathlib import PurePosixPath
import re

from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_inputs import digest_value, require_match

BOOTSTRAP_MAX_BYTES = 32 * 1024
POSTGRES_CONFIG = PurePosixPath("/postgres-config")
PLACEHOLDER = "<approved-plan>"


def role_command_template(*, role, bootstrap, bootstrap_sha256, source_sha256, policy_sha256, mode, credential):
    """Return the plan-independent argv shape that existing custody authenticates."""
    require_match(role in ("rank", "grade") and mode in ("synthetic", "held_out"), "w5_role_command_scope")
    require_match(type(bootstrap) is bytes and 0 < len(bootstrap) <= BOOTSTRAP_MAX_BYTES
                  and b"\0" not in bootstrap and sha256(bootstrap).hexdigest() == digest_value(bootstrap_sha256),
                  "w5_role_command_bootstrap")
    require_match(type(credential) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", credential) is not None,
                  "w5_role_command_credential")
    require_match(type(source_sha256) is str and source_sha256.startswith("sha256:"), "w5_role_command_source")
    digest_value(source_sha256.removeprefix("sha256:"))
    return ("-I", "-B", "-c", bootstrap.decode("utf-8"), role, source_sha256,
            "--policy-sha256", digest_value(policy_sha256), "--mode", mode,
            "--plan-sha256", PLACEHOLDER, "--credential-file", str(POSTGRES_CONFIG / credential))


def role_command_template_sha256(template):
    return sha256(canonical_bytes(template)).hexdigest()


def reviewed_command_shape_sha256(template, role):
    """Hash a held-out command with the postapproval policy slot still open."""
    require_match(
        type(template) is tuple and len(template) == 14 and all(type(part) is str for part in template)
        and template[:3] == ("-I", "-B", "-c") and template[4] == role
        and template[6::2] == ("--policy-sha256", "--mode", "--plan-sha256", "--credential-file")
        and template[9] == "held_out" and template[11] == PLACEHOLDER,
        "w5_docker_heldout_command_shape",
    )
    digest_value(template[7])
    return digest_json((*template[:7], "<bound-policy>", *template[8:]))


def bind_role_command(template, plan_sha256):
    require_match(type(template) is tuple and len(template) == 14
                  and template[-4:-1] == ("--plan-sha256", PLACEHOLDER, "--credential-file"),
                  "w5_role_command_template")
    return (*template[:-3], digest_value(plan_sha256), *template[-2:])
