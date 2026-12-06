"""Decode the command and the independently bound W5 entry-policy control."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Literal

from retrieval_body_study_files import read_member
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_rank_plan import decode_plan_fields, plan_fields, plan_owner
from w5_native_custody_base import ConfigurationGrant
from w5_native_entry_base import EntryPolicy

ENTRY_POLICY = "entry-policy.json"
ENTRY_POLICY_LIMIT = 16 * 1024


@dataclass(frozen=True, slots=True)
class EntryArgs:
    command: tuple[str, ...]
    source_sha256: str
    policy_sha256: str
    mode: Literal["synthetic", "held_out"]
    plan_sha256: str
    credential: str


def decode_entry_args(role, argv, native_command, bootstrap_sha256):
    """Check the eight entry arguments against the original bootstrap invocation."""
    require_match(type(native_command) is tuple and len(native_command) == 14
                  and native_command[:3] == ("-I", "-B", "-c") and native_command[4] == role
                  and role in ("rank", "grade") and tuple(argv) == native_command[6:], "w5_entry_argv")
    require_match(sha256(native_command[3].encode("utf-8")).hexdigest() == digest_value(bootstrap_sha256),
                  "w5_entry_bootstrap")
    require_match(tuple(argv[::2]) == ("--policy-sha256", "--mode", "--plan-sha256", "--credential-file"),
                  "w5_entry_argv_flags")
    source_pin = native_command[5]
    require_match(source_pin.startswith("sha256:"), "w5_entry_source_pin")
    digest_value(source_pin.removeprefix("sha256:"))
    policy, mode, plan, credential = argv[1::2]
    require_match(mode in ("synthetic", "held_out"), "w5_entry_mode")
    path = PurePosixPath(credential)
    require_match(path.as_posix() == credential and path.parent == PurePosixPath("/postgres-config")
                  and path.name not in ("", ".", ".."), "w5_entry_credential_path")
    return EntryArgs(native_command, source_pin, digest_value(policy), mode, digest_value(plan), credential)


def read_entry_policy(root, role, args):
    """Load only the named control and verify its exact canonical representation."""
    raw = read_member(root, ENTRY_POLICY, max_bytes=ENTRY_POLICY_LIMIT)
    require_match(sha256(raw).hexdigest() == args.policy_sha256, "w5_entry_policy_digest")
    fields = decode_plan_fields(raw, EntryPolicy, "w5_entry_policy")
    config = plan_fields(fields["configuration"], ConfigurationGrant, "w5_entry_configuration")
    members = config["members"]
    require_match(type(members) is list and all(type(row) is list and len(row) == 2 for row in members),
                  "w5_entry_configuration_members")
    grant = ConfigurationGrant(plan_owner(config["owner"]), tuple(tuple(row) for row in members),
                               config["credential_name"], config["credential_sha256"])
    grant.identity()
    require_match(grant.credential_name == PurePosixPath(args.credential).name, "w5_entry_credential_binding")
    owner = fields["assessment_owner"]
    rank_custody = fields["rank_custody_sha256"]
    if rank_custody is not None:
        digest_value(rank_custody)
    work = EntryPolicy(fields["role"], grant, digest_value(fields["publication_binding_sha256"]),
                       plan_owner(owner) if owner is not None else None, rank_custody)
    work.verify(args.policy_sha256, role)
    return work
