#!/usr/bin/env python3
"""Recompute the held-out rank-plan digest on the custody side, from the reviewed envelope and a v3 observation.

``compute_rank_plan`` is pure: it rebuilds the publication binding, entry policy, rank command template and
launch plan with the same constructors the control issuer uses, taking every reviewed value from the envelope
pins and every per-run value from the observation's digests. It refuses unless the rebuilt command has the
envelope's reviewed shape (which also authenticates the rank bootstrap text), the commitment matches the
envelope's ``input_commitment`` pin and the observed publication recipe matches the ``publication_recipe`` pin.
``bind_rank_plan`` on the owner side still checks the digest this produces; nothing here relaxes it.

The CLI reads only the two digest-pinned files and, deliberately, the rank bootstrap from this checkout
(``tools/w5_role_source_bootstrap.py``); the envelope's ``rank_command_shape`` pin covers that text, so a
different bootstrap refuses. It writes ``retirement-scope.json``, then ``retirement-runtime.json``, then
``rank-pins.json`` (last, so the waiting caller never sees pins without the retirement members), each exclusively.
Cohort-neutral: no test support and no qualification module is imported.
"""

import argparse
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import sys

from retrieval_body_study_files import publish_pinned_root_member, read_member
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_rank_disclosure import RankDisclosure, read_rank_observation
from w5_heldout_reviewed_runtime import read_runtime_pins
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_entry_base import EntryPolicy
from w5_publication_controls_binding import PublicationControlBinding
from w5_retirement_approval_reader_draft import SCHEMA as RETIREMENT_SCOPE_SCHEMA
from w5_role_command_envelope import (
    BOOTSTRAP_MAX_BYTES, reviewed_command_shape_sha256, role_command_template, role_command_template_sha256,
)

RANK_PINS_SCHEMA = "cloe-w5-heldout-rank-pins-v1"
RETIREMENT_RUNTIME_SCHEMA = "cloe-w5-retirement-runtime-v1"
RANK_BOOTSTRAP = Path(__file__).resolve().parent / "w5_role_source_bootstrap.py"
_ENVELOPE_LIMIT = 8192
_OBSERVATION_LIMIT = 256 * 1024


def _bare(pin: str) -> str:
    return digest_value(pin.removeprefix("sha256:"))


def compute_rank_plan(
    pins: Mapping[str, str], disclosure: RankDisclosure, owners: ObservedGuestOwnership, *, decision_sha256: str,
    rank_bootstrap: bytes,
) -> tuple[MatchedLaunchPlan, tuple[str, ...]]:
    """Rebuild the issued held-out rank plan and its command template from reviewed pins and observed digests."""
    require_match(type(disclosure) is RankDisclosure and type(owners) is ObservedGuestOwnership
                  and type(rank_bootstrap) is bytes, "w5_heldout_rank_plan_scope")
    disclosure.verify()
    owners.verify()
    decision = _bare(decision_sha256)
    require_match(digest_json(asdict(disclosure.commitment)) == pins["input_commitment"],
                  "w5_heldout_rank_plan_commitment")
    recipe, profile, catalog, route, sqlite_config = disclosure.publication
    # D1: the per-run recipe digest must equal the envelope pin, exactly as the issuer's rank witness check requires.
    require_match("sha256:" + recipe == pins["publication_recipe"], "w5_heldout_rank_plan_publication_recipe")
    binding = PublicationControlBinding("rank", decision, disclosure.commitment.evaluation_sha256, None,
                                        recipe, profile, catalog, route, sqlite_config)
    binding_raw = canonical_bytes(asdict(binding))
    configuration = disclosure.configuration
    require_match(configuration.owner == owners.rank_configuration, "w5_heldout_rank_plan_owner")
    configuration.identity()
    policy = EntryPolicy("rank", configuration, sha256(binding_raw).hexdigest(), None, None)
    policy_raw = canonical_bytes(asdict(policy))
    policy.verify(sha256(policy_raw).hexdigest(), "rank")
    template = role_command_template(
        role="rank", bootstrap=rank_bootstrap, bootstrap_sha256=sha256(rank_bootstrap).hexdigest(),
        source_sha256=pins["rank_source"], policy_sha256=sha256(policy_raw).hexdigest(),
        credential=configuration.credential_name, mode="held_out",
    )
    require_match(reviewed_command_shape_sha256(template, "rank") == pins["rank_command_shape"],
                  "w5_heldout_rank_plan_command_shape")
    witness = MatchedRuntimeWitness(
        _bare(pins["rank_source"]), role_command_template_sha256(template), _bare(pins["worker_closure"]),
        _bare(pins["model"]), _bare(pins["model_requirements"]), _bare(pins["oci_archive"]), recipe,
    )
    plan = MatchedLaunchPlan(
        disclosure.commitment, "held_out", decision, _bare(pins["protocol"]), witness, owners.attempt,
        owners.evaluator, owners.rank_authority, owners.grade_authority,
        split_runtime=disclosure.split(_bare(pins["release_wheel"])),
    )
    plan.identity()
    return plan, template


@dataclass(frozen=True, slots=True)
class RankApproval:
    """The maintainer's three reply members, in write order, and the digests the caller binds."""

    retirement_scope: bytes
    retirement_runtime: bytes
    rank_pins: bytes
    rank_sha256: str
    retirement_sha256: str


def compute_rank_approval(
    envelope_raw: bytes, observation_raw: bytes, *, decision_sha256: str, rank_bootstrap: bytes,
) -> RankApproval:
    """Compute the rank-pins reply and both retirement members from the two pinned inputs."""
    record = strict_json(observation_raw, maximum_bytes=_OBSERVATION_LIMIT)
    require_match(observation_raw == canonical_bytes(record), "w5_heldout_rank_plan_observation_wire")
    observation = read_rank_observation(record)
    require_match(_bare(observation.decision_sha256) == _bare(decision_sha256), "w5_heldout_rank_plan_decision")
    plan, _template = compute_rank_plan(read_runtime_pins(envelope_raw).pins, observation.disclosure,
                                        observation.owners, decision_sha256=decision_sha256,
                                        rank_bootstrap=rank_bootstrap)
    rank = plan.identity()
    route = observation.database_route
    scope = canonical_bytes({
        "schema": RETIREMENT_SCOPE_SCHEMA, "launch_sha256": rank, "attachment_sha256": observation.attachment_sha256,
        "catalog_identity": observation.catalog_identity, "database": route.database,
        "supervisor": route.supervisor, "server_version_number": route.server_version_number,
    })
    retirement = canonical_bytes({"schema": RETIREMENT_RUNTIME_SCHEMA, "scope_sha256": sha256(scope).hexdigest(),
                                  "endpoint_sha256": observation.endpoint_sha256})
    retirement_sha256 = sha256(retirement).hexdigest()
    pins = canonical_bytes({"schema": RANK_PINS_SCHEMA, "observation_sha256": digest_bytes(observation_raw),
                            "rank_sha256": rank, "retirement_sha256": retirement_sha256})
    return RankApproval(scope, retirement, pins, rank, retirement_sha256)


def _read_pinned(path: Path, expected: str, limit: int) -> bytes:
    require_match(isinstance(path, Path) and path.is_absolute(), "w5_heldout_rank_plan_input_path")
    return read_member(path.parent, path.name, max_bytes=limit, expected_sha256="sha256:" + _bare(expected))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--runtime-envelope", type=Path, required=True)
    parser.add_argument("--runtime-envelope-sha256", required=True)
    parser.add_argument("--rank-observation", type=Path, required=True)
    parser.add_argument("--rank-observation-sha256", required=True)
    parser.add_argument("--decision-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        envelope = _read_pinned(args.runtime_envelope, args.runtime_envelope_sha256, _ENVELOPE_LIMIT)
        observation = _read_pinned(args.rank_observation, args.rank_observation_sha256, _OBSERVATION_LIMIT)
        bootstrap = read_member(RANK_BOOTSTRAP.parent, RANK_BOOTSTRAP.name, max_bytes=BOOTSTRAP_MAX_BYTES)
        approval = compute_rank_approval(envelope, observation, decision_sha256=args.decision_sha256,
                                         rank_bootstrap=bootstrap)
        identity = private_authority_backing(args.output).identity
        for name, raw in (("retirement-scope.json", approval.retirement_scope),
                          ("retirement-runtime.json", approval.retirement_runtime),
                          ("rank-pins.json", approval.rank_pins)):
            publish_pinned_root_member(args.output, name, raw, expected_identity=identity)
    except (ValueError, OSError) as error:
        text = str(error)
        print(text if text.isascii() and len(text) <= 160 and "/" not in text
              else "w5_heldout_rank_plan_" + type(error).__name__.lower(), file=sys.stderr)
        return 1
    print(f"rank_sha256={approval.rank_sha256}")
    print(f"retirement_sha256={approval.retirement_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
