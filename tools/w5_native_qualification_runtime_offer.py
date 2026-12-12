"""Render the exact runtime offer awaiting review of the observed publication."""

from retrieval_public_text_sources import closure_identity
from retrieval_semantic_generator_artifacts import derive_offline_requirements
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, is_digest
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_generated_role_config import CREDENTIAL_MEMBER
from w5_native_qualification_observation import read_publication_frame
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template


def render_runtime_offer(frame, *, bundle, scope, role_bootstrap, protocol):
    """Bind the review to the observed recipe and exact prepared guest command shapes."""
    source = bundle["candidate_commit"], bundle["candidate_tree"]
    cohort = scope["cohort_sha256"]
    require_match(cohort == bundle["cohort_sha256"] and is_digest(protocol), "w5_qualification_offer_scope")
    row = read_publication_frame(frame, source=source, owner_plan_sha256=scope["owner_plan_sha256"],
                                 cohort_sha256=cohort)
    pins = {
        "protocol": protocol, "input_commitment": cohort,
        "release_wheel": "sha256:" + digest_value(bundle["release_wheel_sha256"]),
        "oci_archive": bundle["postgres"]["archive_sha256"],
        "model": bundle["model_artifact_profile_sha256"],
        "model_bootstrap": "sha256:" + digest_value(bundle["model_bootstrap_sha256"]),
        "model_requirements": digest_bytes(derive_offline_requirements().encode()),
        "model_source_manifest": "sha256:" + digest_value(bundle["model_manifest_sha256"]),
        "worker_closure": closure_identity("worker", bundle["model_source_closure"]),
        "publication_recipe": row["recipe_sha256"], "owner_plan": row["owner_plan_sha256"],
    }
    for role in ("rank", "grade"):
        pin = "sha256:" + digest_value(bundle["roles"][role]["source_manifest_sha256"])
        template = role_command_template(
            role=role, bootstrap=role_bootstrap, bootstrap_sha256=bundle["role_bootstrap_sha256"],
            source_sha256=pin, policy_sha256="0"*64, mode="held_out", credential=CREDENTIAL_MEMBER,
        )
        pins[f"{role}_source"] = pin
        pins[f"{role}_command_shape"] = reviewed_command_shape_sha256(template, role)
    require_match(all(is_digest(value) for value in pins.values()), "w5_qualification_offer_pins")
    return canonical_bytes({
        "schema":"cloe-w5-heldout-runtime-v1", "commit":source[0], "tree":source[1],
        "cohort_sha256":cohort, "pins":pins,
    })
