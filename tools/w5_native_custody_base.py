"""Bind the role plans to checked guest owners and an exact PostgreSQL file census."""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
import stat

from common_lore_index.ops.config_records import OpsConfig
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_inputs import digest_value, require_match


Owner = tuple[int, int]
EVIDENCE_ROOTS = ("/attempt", "/evaluator", "/publications", "/rank-authority")
CONFIG_TARGET = "/postgres-config"


def direct_member(value: str) -> bool:
    return type(value) is str and value not in ("", ".", "..") and PurePosixPath(value).name == value


@dataclass(frozen=True, slots=True)
class ConfigurationGrant:
    owner: Owner
    members: tuple[tuple[str, str], ...]
    credential_name: str
    credential_sha256: str

    def identity(self) -> str:
        names = (*[name for name, _ in self.members], self.credential_name)
        require_match(1 <= len(self.members) <= 8 and len(set(names)) == len(names)
                      and all(direct_member(name) for name in names), "w5_native_configuration_census")
        for value in (*[digest for _, digest in self.members], self.credential_sha256):
            digest_value(value)
        return sha256(canonical_bytes(asdict(self))).hexdigest()


@dataclass(frozen=True, slots=True)
class RoleCustody:
    owners: Mapping[str, Owner]
    command: tuple[str, ...]
    configuration_root: Path
    credential_path: str

    def command_sha256(self, plan_sha256: str) -> str:
        credential = PurePosixPath(self.credential_path)
        expected = ("--plan-sha256", digest_value(plan_sha256), "--credential-file", self.credential_path)
        require_match(credential.parent == PurePosixPath(CONFIG_TARGET) and direct_member(credential.name)
                      and self.credential_path == str(credential) and self.command[-4:] == expected
                      and "--plan-sha256" not in self.command[:-4]
                      and "--credential-file" not in self.command[:-4], "w5_role_command_arguments")
        template = (*self.command[:-4], "--plan-sha256", "<approved-plan>", "--credential-file", self.credential_path)
        return sha256(canonical_bytes(template)).hexdigest()


@dataclass(frozen=True, slots=True)
class ConfigurationEvidence:
    credential_owner: Owner
    credential_sha256: str
    member_sha256: tuple[str, ...]
    configuration_sha256: str


@dataclass(frozen=True, slots=True)
class RankCustodyEvidence:
    plan_sha256: str
    evidence_owners: tuple[Owner, ...]
    configuration: ConfigurationEvidence


def read_member_digest(root_fd: int, name: str, *, credential: bool) -> tuple[Owner, str]:
    maximum = 8192 if credential else 256 * 1024
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
    with os.fdopen(fd, "rb") as file:
        before = os.fstat(file.fileno())
        require_match(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= maximum,
                      "w5_native_configuration_member")
        if credential:
            require_match(stat.S_IMODE(before.st_mode) in (0o400, 0o600), "w5_native_credential_file")
        raw = file.read(maximum + 1)
        after = os.fstat(file.fileno())
        require_match(before.st_size == len(raw) == after.st_size and before.st_mtime_ns == after.st_mtime_ns
                      and after.st_nlink == 1, "w5_native_configuration_member_drift")
        return (before.st_dev, before.st_ino), sha256(raw).hexdigest()


def verify_configuration(
    observed: RoleCustody, authority: PostgresAuthority, grant: ConfigurationGrant,
    approved_configuration_sha256: str, load_config: Callable[[Path], OpsConfig],
) -> tuple[ConfigurationEvidence, OpsConfig]:
    require_match(type(grant) is ConfigurationGrant and grant.identity() == digest_value(approved_configuration_sha256)
                  and observed.owners.get(CONFIG_TARGET) == grant.owner
                  and len(set(observed.owners.values())) == len(observed.owners)
                  and observed.credential_path == f"{CONFIG_TARGET}/{grant.credential_name}",
                  "w5_native_configuration_grant")
    names = tuple(name for name, _ in grant.members)
    census = {*names, grant.credential_name}
    root = observed.configuration_root
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        def observe():
            status = os.fstat(fd)
            named = root.stat(follow_symlinks=False)
            require_match((status.st_dev, status.st_ino) == (named.st_dev, named.st_ino) == grant.owner
                          and stat.S_ISDIR(named.st_mode) and set(os.listdir(fd)) == census,
                          "w5_native_configuration_census")
            members = tuple((name, read_member_digest(fd, name, credential=False)[1]) for name in names)
            credential_owner, credential_sha256 = read_member_digest(fd, grant.credential_name, credential=True)
            require_match(members == grant.members and credential_sha256 == grant.credential_sha256
                          and digest_json(members) == "sha256:" + authority.configuration_sha256,
                          "w5_native_configuration_digest")
            return ConfigurationEvidence(credential_owner, credential_sha256, tuple(value for _, value in members),
                                         authority.configuration_sha256)

        before = observe()
        config = load_config(root)
        require_match(type(config) is OpsConfig and config.config_files == names and config.config_home == str(root)
                      and config.postgres.user == authority.login
                      and config.postgres.password_file == observed.credential_path
                      and config.postgres.password is None and config.postgres.password_env is None,
                      "w5_native_configuration_effective_credential")
        require_match(observe() == before, "w5_native_configuration_member_drift")
        return before, config
    finally:
        os.close(fd)


def evidence_owners(observed: RoleCustody) -> tuple[Owner, ...]:
    require_match(all(root in observed.owners for root in EVIDENCE_ROOTS), "w5_native_guest_evidence_owners")
    owners = tuple(observed.owners[root] for root in EVIDENCE_ROOTS)
    require_match(all(type(owner) is tuple and len(owner) == 2 and type(owner[0]) is int and type(owner[1]) is int
                      and owner[0] >= 0 and owner[1] > 0 for owner in owners)
                  and len(set(owners)) == len(EVIDENCE_ROOTS), "w5_native_guest_evidence_owners")
    return owners
