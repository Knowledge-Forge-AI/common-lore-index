"""Prepare exact rank and grade controls before their independent release."""

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from typing import Literal

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_authority import RankExitEvidence, SplitRuntimeAuthority
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, MatchedGradePlan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from retrieval_w5_matched_publications import GradeConfigurationBinding
from w5_heldout_prepare_primary import PreparedPrimary
from w5_native_custody_base import ConfigurationGrant
from w5_native_entry_base import EntryPolicy
from w5_publication_controls_binding import PublicationControlBinding
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template, role_command_template_sha256


@dataclass(frozen=True, slots=True)
class RoleProgram:
    bootstrap: bytes
    source_manifest_sha256: str


@dataclass(frozen=True, slots=True)
class PublicationFiles:
    recipe: bytes
    sqlite_config: bytes
    profile: bytes
    catalog: bytes
    sqlite_route_sha256: str


def _hash(raw):
    return sha256(raw).hexdigest()


def _prepare_controls(files, *, role, decision, evaluation, terminal, program, configuration,
                      mode, assessment_owner=None, rank_custody_sha256=None):
    binding = PublicationControlBinding(
        role, decision, evaluation, terminal, _hash(files.recipe), _hash(files.profile), _hash(files.catalog),
        digest_value(files.sqlite_route_sha256), _hash(files.sqlite_config),
    )
    binding_raw = canonical_bytes(asdict(binding))
    configuration.identity()
    policy = EntryPolicy(role, configuration, _hash(binding_raw), assessment_owner, rank_custody_sha256)
    policy_raw = canonical_bytes(asdict(policy))
    policy.verify(_hash(policy_raw), role)
    template = role_command_template(
        role=role, bootstrap=program.bootstrap, bootstrap_sha256=_hash(program.bootstrap),
        source_sha256="sha256:" + digest_value(program.source_manifest_sha256), policy_sha256=_hash(policy_raw),
        credential=configuration.credential_name, mode=mode,
    )
    inputs = {
        "publication-recipe.json": files.recipe, "publication-sqlite.json": files.sqlite_config,
        "publication-projection-policy.json": files.profile, "publication-study-catalog.json": files.catalog,
        "publication-binding.json": binding_raw, "entry-policy.json": policy_raw,
    }
    return inputs, template


def _assert_program(root, program, role):
    allowed = {"role-source-manifest.json", "role-runtime.json"}
    if role == "rank":
        allowed.add("rank-auxiliary.json")
    require_match({path.name for path in root.iterdir()} <= allowed, "w5_control_issuer_preexisting_member")
    read_member(root, "role-source-manifest.json", max_bytes=1024 * 1024,
                expected_sha256="sha256:" + digest_value(program.source_manifest_sha256))


def _assert_configuration(configuration, authority):
    require_match(type(configuration) is ConfigurationGrant
                  and digest_json(configuration.members) == "sha256:" + authority.configuration_sha256,
                  "w5_control_issuer_configuration")


def _admitted_mode(prepared: PreparedPrimary | None, decision: str, protocol: str) -> Literal["synthetic", "held_out"]:
    if prepared is None:
        return "synthetic"
    require_match(type(prepared) is PreparedPrimary
                  and prepared.activation.decision_sha256 == "sha256:" + digest_value(decision)
                  and prepared.runtime.pins["protocol"] == "sha256:" + digest_value(protocol),
                  "w5_control_issuer_heldout_approval")
    return "held_out"


def _assert_reviewed_controls(prepared, *, commitment, rank_runtime, release, role, source, template):
    prepared.runtime.verify_rank_witness(rank_runtime)
    observed = {
        "input_commitment": digest_json(asdict(commitment)),
        "release_wheel": "sha256:" + release,
        f"{role}_source": "sha256:" + source,
        f"{role}_command_shape": reviewed_command_shape_sha256(template, role),
    }
    require_match(all(prepared.runtime.pins[name] == digest for name, digest in observed.items()),
                  "w5_control_issuer_reviewed_controls")


def issue_rank_controls(root, *, publish, files, program, configuration, commitment, split, decision,
                        protocol, runtime, attempt_owner, evaluator_owner, authority_owner, grade_authority_owner,
                        prepared_primary: PreparedPrimary | None = None, expected_measurement_sha256: str | None = None):
    """Prepare a plan for a subsequent exact, separately recorded rank grant.

    ``expected_measurement_sha256`` sets the plan's optional field (spec section 3.1): the successor passes its
    decision's expected measurement digest (spec 7.6, ruling H5) and generated qualification its own (W5REC-R7).
    Absent, the plan, its identity and ``rank-plan.json`` are unchanged.
    """
    mode = _admitted_mode(prepared_primary, decision, protocol)
    _assert_program(root, program, "rank")
    require_match(type(runtime) is MatchedRuntimeWitness and type(split) is SplitRuntimeAuthority
                  and _hash(files.recipe) == runtime.publication_recipe_sha256
                  and digest_value(program.source_manifest_sha256) == runtime.source_sha256,
                  "w5_control_issuer_rank_runtime")
    _assert_configuration(configuration, split.rank)
    decision, protocol = digest_value(decision), digest_value(protocol)
    controls, template = _prepare_controls(
        files, role="rank", decision=decision, evaluation=commitment.evaluation_sha256,
        terminal=None, program=program, configuration=configuration, mode=mode,
    )
    plan = MatchedLaunchPlan(
        commitment, mode, decision, protocol, replace(runtime, command_sha256=role_command_template_sha256(template)),
        attempt_owner, evaluator_owner, authority_owner, grade_authority_owner, split_runtime=split,
        expected_measurement_sha256=expected_measurement_sha256,
    )
    plan.identity()
    if prepared_primary is not None:
        _assert_reviewed_controls(prepared_primary, commitment=commitment, rank_runtime=runtime,
                                  release=split.release_artifact_sha256,
                                  role="rank", source=runtime.source_sha256, template=template)
    for name, raw in controls.items():
        publish(name, raw)
    publish("rank-plan.json", canonical_bytes(asdict(plan)))
    return plan, template


def issue_grade_controls(root, *, publish, rank, rank_exit, already_admitted_rank_sha256, observed_terminal_sha256,
                         files, program, configuration,
                         rank_custody_sha256, assessment_owner, grade_owner, grade_binding, runtime,
                         prepared_primary: PreparedPrimary | None = None):
    """Prepare a separate grant candidate after the independently verified rank exit."""
    _assert_program(root, program, "grade")
    require_match(type(rank) is MatchedLaunchPlan and rank.split_runtime is not None
                  and rank.mode == _admitted_mode(prepared_primary, rank.operator_decision_sha256, rank.protocol_sha256)
                  and rank.identity() == digest_value(already_admitted_rank_sha256)
                  and type(runtime) is GraderRuntimeWitness and runtime.source_sha256 == digest_value(program.source_manifest_sha256)
                  and runtime.source_sha256 != rank.runtime.source_sha256
                  and runtime.runtime_sha256 == rank.runtime.runtime_archive_sha256
                  and _hash(files.recipe) == rank.runtime.publication_recipe_sha256
                  and type(grade_binding) is GradeConfigurationBinding
                  and grade_binding.split_runtime == rank.split_runtime
                  and type(rank_exit) is RankExitEvidence, "w5_control_issuer_grade_runtime")
    rank_exit.verify(rank.identity(), observed_terminal_sha256)
    require_match(grade_owner not in (rank.attempt_owner, rank.evaluator_owner, rank.authority_owner, rank.grade_authority_owner),
                  "w5_control_issuer_grade_owner_alias")
    _assert_configuration(configuration, rank.split_runtime.grade)
    controls, template = _prepare_controls(
        files, role="grade", decision=rank.operator_decision_sha256, evaluation=rank.commitment.evaluation_sha256,
        terminal=rank_exit.ranking_terminal_sha256, program=program, configuration=configuration, mode=rank.mode,
        assessment_owner=assessment_owner, rank_custody_sha256=digest_value(rank_custody_sha256),
    )
    plan = MatchedGradePlan(
        rank.identity(), rank_exit.ranking_terminal_sha256, rank.operator_decision_sha256,
        replace(runtime, command_sha256=role_command_template_sha256(template)),
        grade_owner, rank.grade_authority_owner, grade_binding, rank_exit,
    )
    plan.identity()
    if prepared_primary is not None:
        _assert_reviewed_controls(prepared_primary, commitment=rank.commitment, rank_runtime=rank.runtime,
                                  release=rank.split_runtime.release_artifact_sha256,
                                  role="grade", source=runtime.source_sha256, template=template)
    for name, raw in controls.items():
        publish(name, raw)
    publish("rank-plan.json", canonical_bytes(asdict(rank)))
    publish("rank-exit.json", canonical_bytes(asdict(rank_exit)))
    publish("grade-plan.json", canonical_bytes(asdict(plan)))
    return plan, template
