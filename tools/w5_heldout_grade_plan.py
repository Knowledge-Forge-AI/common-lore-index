#!/usr/bin/env python3
"""Recompute the held-out grade-plan digest on the custody side (G4).

``compute_grade_plan`` is pure. It first rebuilds the approved rank plan with ``compute_rank_plan`` (from the v2
envelope and the v4 rank observation), then the grade plan with the same constructors the control issuer uses:
the rank exit evidence for the verified terminal, the grade configuration grant (whose member digest must equal
the split runtime's grade configuration), the grade publication binding and entry policy (assessment owner and
rank custody witness), the grade command template (which must have the envelope's ``grade_command_shape``), the
grader runtime witness (``grade_source`` and ``oci_archive`` pins; grade and rank sources must differ) and the
grade configuration binding over the journal's publication pair. It reads only the envelope, the rank
observation and the v3 grade observation; the host keeps checking the digest the maintainer supplies
(``w5_generated_grade_release_approval`` and ``w5_heldout_grade_approval_plan``).

Ranking retirement (CALLER6, finding d): ``compute_grade_plan`` also takes the maintainer-approved retirement
digest (the CLI recomputes it with ``compute_rank_approval`` from the rank observation; the host passes the one
the maintainer approved; both run this function, so they agree). It recomputes the v3 observation's retirement
witness from that digest, the observed terminal and the rank plan's ranking login, refuses a different witness
(``w5_heldout_grade_plan_retirement_witness``) and refuses unless the login is disabled and its sessions are
exhausted (``w5_heldout_grade_plan_retirement``). The grade-plan identity itself is unchanged. The booleans are
host-observed; the witness binds them to this run, it does not prove them independently.

The CLI first reads the digest-pinned envelope and requires this checkout to be its clean commit and tree
(``w5_heldout_grade_plan_checkout``, or ``_checkout_dirty``) before reading anything else from it. It then reads
the two observations and, from this checkout, the role bootstrap (covered by the ``rank_command_shape`` and
``grade_command_shape`` pins) and the operational program closure (covered by the ``publication_inputs`` pin). It
requires the grade observation to name the rank observation's digest, writes ``grade-approval.json``
exclusively and prints ``grade_plan_sha256=``; every refusal is one bounded code and writes nothing.
Cohort-neutral: no test support and no qualification module is imported.
"""

import argparse
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path
import sys

from retrieval_body_study_files import publish_pinned_root_member, read_member
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json, strict_json
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, MatchedGradePlan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_publications import GradeConfigurationBinding
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_checkout_identity import checkout_source, require_checkout
from w5_heldout_grade_disclosure import GradeDisclosure, read_grade_observation, retirement_witness_sha256
from w5_heldout_publication_inputs import read_publication_program
from w5_heldout_rank_disclosure import RankDisclosure, read_rank_observation
from w5_heldout_rank_plan import (
    compute_rank_approval, compute_rank_plan, read_pinned_envelope, require_v2_envelope,
)
from w5_heldout_reviewed_runtime import ReviewedRuntime, RuntimePins
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_custody_base import ConfigurationGrant
from w5_native_entry_base import EntryPolicy
from w5_publication_controls_binding import PublicationControlBinding
from w5_role_command_envelope import (
    BOOTSTRAP_MAX_BYTES, reviewed_command_shape_sha256, role_command_template, role_command_template_sha256,
)

GRADE_APPROVAL_SCHEMA = "cloe-w5-heldout-grade-approval-v1"
ROLE_BOOTSTRAP = Path(__file__).resolve().parent / "w5_role_source_bootstrap.py"
REPO = Path(__file__).resolve().parents[1]
_ENVELOPE_LIMIT = 8192
_OBSERVATION_LIMIT = 256 * 1024
_GRADE_OBSERVATION_LIMIT = 64 * 1024


def _bare(pin: str) -> str:
    return digest_value(pin.removeprefix("sha256:"))


def _hash(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def compute_grade_plan(
    runtime: RuntimePins | ReviewedRuntime, rank: RankDisclosure, owners: ObservedGuestOwnership,
    grade: GradeDisclosure, *, decision_sha256: str, role_bootstrap: bytes, publication_program: Mapping[str, str],
    retirement_sha256: str, expected_measurement_sha256: str | None = None,
) -> tuple[MatchedGradePlan, tuple[str, ...]]:
    """Rebuild the issued grade plan and its command template from reviewed pins and observed digests."""
    pins = require_v2_envelope(runtime, "w5_heldout_grade_plan_envelope_schema")
    require_match(type(rank) is RankDisclosure and type(grade) is GradeDisclosure and type(role_bootstrap) is bytes,
                  "w5_heldout_grade_plan_scope")
    grade.verify()
    rank_plan, _rank_template = compute_rank_plan(
        runtime, rank, owners, decision_sha256=decision_sha256, rank_bootstrap=role_bootstrap,
        publication_program=publication_program, expected_measurement_sha256=expected_measurement_sha256,
    )
    rank_sha = rank_plan.identity()
    split = rank_plan.split_runtime
    assert split is not None
    terminal = grade.terminal_sha256
    retirement = grade.ranking_retirement
    require_match(retirement_witness_sha256(
        retirement_sha256=_bare(retirement_sha256), terminal_sha256=terminal, rank_login=split.rank.login,
        login_disabled=retirement.login_disabled, sessions_exhausted=retirement.sessions_exhausted,
    ) == retirement.witness_sha256, "w5_heldout_grade_plan_retirement_witness")
    require_match(retirement.login_disabled is True and retirement.sessions_exhausted is True,
                  "w5_heldout_grade_plan_retirement")
    rank_exit = RankExitEvidence(rank_sha, terminal, 0, True)
    configuration = grade.configuration
    require_match(type(configuration) is ConfigurationGrant and configuration.owner == owners.grade_configuration
                  and digest_json(configuration.members) == "sha256:" + split.grade.configuration_sha256,
                  "w5_heldout_grade_plan_configuration")
    configuration.identity()
    _recipe, profile, catalog, route, sqlite_config = rank.publication
    binding = PublicationControlBinding("grade", rank_plan.operator_decision_sha256,
                                        rank_plan.commitment.evaluation_sha256, terminal,
                                        rank_plan.runtime.publication_recipe_sha256, profile, catalog, route,
                                        sqlite_config)
    binding_raw = canonical_bytes(asdict(binding))
    policy = EntryPolicy("grade", configuration, _hash(binding_raw), owners.assessment,
                         digest_value(grade.rank_custody_sha256))
    policy_raw = canonical_bytes(asdict(policy))
    policy.verify(_hash(policy_raw), "grade")
    grade_source = _bare(pins["grade_source"])
    require_match(grade_source != rank_plan.runtime.source_sha256, "w5_heldout_grade_plan_source")
    template = role_command_template(
        role="grade", bootstrap=role_bootstrap, bootstrap_sha256=_hash(role_bootstrap),
        source_sha256="sha256:" + grade_source, policy_sha256=_hash(policy_raw),
        credential=configuration.credential_name, mode=rank_plan.mode,
    )
    require_match(reviewed_command_shape_sha256(template, "grade") == pins["grade_command_shape"],
                  "w5_heldout_grade_plan_command_shape")
    witness = GraderRuntimeWitness(grade_source, _hash(role_bootstrap), _bare(pins["oci_archive"]))
    require_match(witness.runtime_sha256 == rank_plan.runtime.runtime_archive_sha256, "w5_heldout_grade_plan_runtime")
    grade_binding = GradeConfigurationBinding(split.rank.configuration_sha256, split.grade.configuration_sha256,
                                              digest_value(grade.publication_pair_sha256), split)
    require_match(owners.grader not in (rank_plan.attempt_owner, rank_plan.evaluator_owner,
                                        rank_plan.authority_owner, rank_plan.grade_authority_owner),
                  "w5_heldout_grade_plan_owner_alias")
    plan = MatchedGradePlan(
        rank_sha, terminal, rank_plan.operator_decision_sha256,
        replace(witness, command_sha256=role_command_template_sha256(template)),
        owners.grader, rank_plan.grade_authority_owner, grade_binding, rank_exit,
    )
    plan.identity()
    return plan, template


@dataclass(frozen=True, slots=True)
class GradeApproval:
    reply: bytes
    grade_plan_sha256: str


def _canonical_record(raw: bytes, limit: int, code: str):
    record = strict_json(raw, maximum_bytes=limit)
    require_match(raw == canonical_bytes(record), code)
    return record


def compute_grade_approval(
    envelope_raw: bytes, rank_observation_raw: bytes, grade_observation_raw: bytes, *, envelope_sha256: str,
    decision_sha256: str, role_bootstrap: bytes, publication_program: Mapping[str, str],
    expected_measurement_sha256: str | None = None,
) -> GradeApproval:
    """Compute the ``grade-approval.json`` reply from the three pinned inputs."""
    runtime = read_pinned_envelope(envelope_raw, envelope_sha256, "w5_heldout_grade_plan_envelope_digest")
    rank = read_rank_observation(_canonical_record(rank_observation_raw, _OBSERVATION_LIMIT,
                                                   "w5_heldout_grade_plan_rank_observation_wire"))
    require_match(_bare(rank.decision_sha256) == _bare(decision_sha256), "w5_heldout_grade_plan_decision")
    observed = read_grade_observation(
        _canonical_record(grade_observation_raw, _GRADE_OBSERVATION_LIMIT, "w5_heldout_grade_plan_observation_wire"),
        configuration_owner=rank.owners.grade_configuration,
    )
    require_match(observed.rank_observation_sha256 == digest_bytes(rank_observation_raw),
                  "w5_heldout_grade_plan_rank_observation")
    # The retirement digest the maintainer approved, recomputed from the same pinned rank observation.
    rank_approval = compute_rank_approval(envelope_raw, rank_observation_raw, envelope_sha256=envelope_sha256,
                                          decision_sha256=decision_sha256, rank_bootstrap=role_bootstrap,
                                          publication_program=publication_program,
                                          expected_measurement_sha256=expected_measurement_sha256)
    plan, _template = compute_grade_plan(runtime, rank.disclosure, rank.owners, observed.disclosure,
                                         decision_sha256=decision_sha256, role_bootstrap=role_bootstrap,
                                         publication_program=publication_program,
                                         retirement_sha256=rank_approval.retirement_sha256,
                                         expected_measurement_sha256=expected_measurement_sha256)
    grade_sha256 = plan.identity()
    reply = canonical_bytes({"schema": GRADE_APPROVAL_SCHEMA, "observation_sha256": digest_bytes(grade_observation_raw),
                             "grade_plan_sha256": grade_sha256})
    return GradeApproval(reply, grade_sha256)


def _read_pinned(path: Path, expected: str, limit: int) -> bytes:
    require_match(isinstance(path, Path) and path.is_absolute(), "w5_heldout_grade_plan_input_path")
    return read_member(path.parent, path.name, max_bytes=limit, expected_sha256="sha256:" + _bare(expected))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("runtime-envelope", "rank-observation", "grade-observation"):
        parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--decision-sha256", required=True)
    parser.add_argument("--expected-measurement-sha256", default=None)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        envelope = _read_pinned(args.runtime_envelope, args.runtime_envelope_sha256, _ENVELOPE_LIMIT)
        runtime = read_pinned_envelope(envelope, args.runtime_envelope_sha256, "w5_heldout_grade_plan_envelope_digest")
        require_checkout(runtime, REPO, "w5_heldout_grade_plan_checkout", source=checkout_source)
        rank = _read_pinned(args.rank_observation, args.rank_observation_sha256, _OBSERVATION_LIMIT)
        grade = _read_pinned(args.grade_observation, args.grade_observation_sha256, _GRADE_OBSERVATION_LIMIT)
        bootstrap = read_member(ROLE_BOOTSTRAP.parent, ROLE_BOOTSTRAP.name, max_bytes=BOOTSTRAP_MAX_BYTES)
        approval = compute_grade_approval(
            envelope, rank, grade, envelope_sha256=args.runtime_envelope_sha256, decision_sha256=args.decision_sha256,
            role_bootstrap=bootstrap, publication_program=read_publication_program(REPO),
            expected_measurement_sha256=args.expected_measurement_sha256,
        )
        identity = private_authority_backing(args.output).identity
        publish_pinned_root_member(args.output, "grade-approval.json", approval.reply, expected_identity=identity)
    except (ValueError, OSError) as error:
        text = str(error)
        print(text if text.isascii() and len(text) <= 160 and "/" not in text
              else "w5_heldout_grade_plan_" + type(error).__name__.lower(), file=sys.stderr)
        return 1
    print(f"grade_plan_sha256={approval.grade_plan_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
