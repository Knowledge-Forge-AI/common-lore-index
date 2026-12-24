"""Read pinned approval artifacts outside every guest backing."""

from collections.abc import Mapping
from dataclasses import dataclass
import os
from pathlib import Path
import stat

from retrieval_body_study_files import read_pinned_root
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_native_role_inspection import Backing, check_role_backings

_RETIREMENT_LIMIT = 4096
_RETIREMENT_FIELDS = ("schema", "scope_sha256", "endpoint_sha256")


@dataclass(frozen=True, slots=True)
class HeldOutApprovalPins:
    rank_sha256: str
    retirement_sha256: str


@dataclass(frozen=True, slots=True)
class HeldOutRankApproval:
    rank_sha256: str
    retirement_sha256: str
    retirement_raw: bytes
    retirement_scope_raw: bytes


@dataclass(frozen=True, slots=True)
class AuthorityBackings:
    custody: Backing
    guest_identities: tuple[tuple[str, str, tuple[int, int]], ...]


def private_authority_backing(root: Path) -> Backing:
    require_match(root.is_absolute() and root.resolve(strict=True) == root, "w5_authority_root_path")
    info = root.stat(follow_symlinks=False)
    require_match(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
                  and info.st_uid == os.geteuid(), "w5_authority_root_mode")
    ancestors = frozenset((parent.st_dev, parent.st_ino) for parent in (path.stat() for path in root.parents))
    return Backing((info.st_dev, info.st_ino), ancestors)


def bind_authority_backings(
    ledger: Path, approval_root: Path, role_roots: Mapping[str, Mapping[str, Path]], *,
    ledger_identity: tuple[int, int],
) -> AuthorityBackings:
    """Reject approval or ledger aliases with owned guest roots."""
    custody = private_authority_backing(approval_root)
    reservation = private_authority_backing(ledger)
    require_match(reservation.identity == ledger_identity, "w5_authority_ledger_drift")
    require_match(not custody.overlaps(reservation), "w5_authority_ledger_overlap")
    require_match(set(role_roots) == {"rank", "grade", "model"}, "w5_authority_role_census")
    guests = check_role_backings(rank=role_roots["rank"], grade=role_roots["grade"], model=role_roots["model"])
    for role in guests.values():
        for backing in role.values():
            require_match(not (custody.overlaps(backing) or reservation.overlaps(backing)),
                          "w5_authority_guest_overlap")
    identities = tuple((role, target, backing.identity)
                       for role, paths in sorted(guests.items()) for target, backing in sorted(paths.items()))
    return AuthorityBackings(custody, identities)


def read_rank_approval(
    root: Path, *, measured: Backing, expected_rank: str, expected_retirement: str,
) -> HeldOutRankApproval:
    """Read retirement bytes under a digest kept separate from the artifacts."""
    rank = digest_value(expected_rank)
    retirement = digest_value(expected_retirement)
    require_match(private_authority_backing(root) == measured, "w5_authority_root_drift")
    with read_pinned_root(root, expected_identity=measured.identity) as read:
        raw = read("retirement-runtime.json", max_bytes=_RETIREMENT_LIMIT, expected_sha256="sha256:" + retirement)
        wire = check_keys(strict_json(raw, maximum_bytes=_RETIREMENT_LIMIT), _RETIREMENT_FIELDS, "w5_retirement_wire")
        require_match(wire["schema"] == "cloe-w5-retirement-runtime-v1" and raw == canonical_bytes(wire),
                      "w5_authority_retirement_wire")
        scope = read("retirement-scope.json", max_bytes=_RETIREMENT_LIMIT,
                     expected_sha256="sha256:" + digest_value(wire["scope_sha256"]))
    require_match(private_authority_backing(root) == measured, "w5_authority_root_drift")
    return HeldOutRankApproval(rank, retirement, raw, scope)
