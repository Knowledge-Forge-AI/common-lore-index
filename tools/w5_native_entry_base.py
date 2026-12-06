"""Connect the fixed native rank and grade views to the maintained study runners."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import os
from pathlib import Path
import pwd
from typing import Literal

from retrieval_body_study_journal_io import root_identity
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_guest_mount_policy import verify_guest_mounts
from w5_native_custody_base import ConfigurationGrant, RoleCustody
from w5_native_role_inspection import BASE_ENV, ROLE_MOUNTS


CONTROLS = Path("/controls")
CONFIGURATION = Path("/postgres-config")
EVALUATOR = Path("/evaluator")
ATTEMPT = Path("/attempt")
RANK_AUTHORITY = Path("/rank-authority")
PUBLICATIONS = Path("/publications")
WORKER_AUTHORITY = Path("/worker-authority")
WORKER_EXCHANGE = Path("/sandbox-scratch/test-scratch")
GRADER = Path("/grader")
GRADE_AUTHORITY = Path("/grade-authority")
ASSESSMENT = Path("/assessment")


@dataclass(frozen=True, slots=True)
class EntryPolicy:
    role: Literal["rank", "grade"]
    configuration: ConfigurationGrant
    publication_binding_sha256: str
    assessment_owner: tuple[int, int] | None = None
    rank_custody_sha256: str | None = None

    def verify(self, expected_sha256: str, role: str) -> None:
        digest_value(self.publication_binding_sha256)
        encoded = canonical_bytes(asdict(self))
        require_match(self.role == role and (self.assessment_owner is not None) == (role == "grade")
                      and (self.rank_custody_sha256 is not None) == (role == "grade")
                      and sha256(encoded).hexdigest() == digest_value(expected_sha256), "w5_entry_policy")


def observe_role(role: str, command: tuple[str, ...]) -> RoleCustody:
    readable, writable = ROLE_MOUNTS[role]
    require_match(os.getuid() == os.geteuid() > 0 and os.getgid() == os.getegid() > 0
                  and set(os.getgroups()) <= {os.getgid()},
                  "w5_entry_credentials")
    require_match(set(os.environ) <= BASE_ENV | {"HOSTNAME", "LC_CTYPE"}
                  and os.environ.get("HOSTNAME") == os.uname().nodename
                  and os.environ.get("LC_CTYPE") in (None, "C.UTF-8")
                  and os.environ.get("HOME") == "/nonexistent",
                  "w5_entry_environment")
    try:
        home = pwd.getpwuid(os.getuid()).pw_dir
    except KeyError:
        home = "/nonexistent"
    require_match(not os.path.lexists("/nonexistent") and not os.path.lexists(f"{home}/.pgpass")
                  and not os.path.lexists(f"{home}/.pg_service.conf"), "w5_entry_alternate_credentials")
    with Path("/proc/self/cmdline").open("rb") as stream:
        raw_command = stream.read(128 * 1024 + 1)
    require_match(0 < len(raw_command) <= 128 * 1024 and raw_command.endswith(b"\0"), "w5_entry_command")
    actual = tuple(os.fsdecode(arg) for arg in raw_command[:-1].split(b"\0"))[1:]
    require_match(type(command) is tuple and len(command) >= 6 and actual == command, "w5_entry_command")
    verify_guest_mounts(Path("/proc/self/mountinfo").read_text(), readable, writable)
    blocked = set().union(*(set(allowed) | set(outputs) for other, (allowed, outputs) in ROLE_MOUNTS.items()
                           if other != role)) - (readable | writable)
    require_match(not any(os.path.lexists(target) for target in (*blocked, "/var/run/docker.sock")),
                  "w5_entry_cross_role_visibility")
    owners = {name: root_identity(Path(name)) for name in sorted(readable | writable)}
    return RoleCustody(owners, command, CONFIGURATION, command[-1])
