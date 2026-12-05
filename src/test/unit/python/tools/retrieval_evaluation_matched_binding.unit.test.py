"""Verify W2 successor custody and scope refusals with generated inputs."""

from dataclasses import replace

import pytest

from common_lore_index_test_support.retrieval_matched_fixture import ATTEMPT, generated_matched
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_mixed_request_projection import project_matched_admission
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


def test_successor_projects_only_the_bound_scoring_free_requests() -> None:
    fixture = generated_matched()
    verified = fixture.verify()
    projection, bundle = project_matched_admission(
        verified, attempt_id=ATTEMPT, candidate_source_digests=fixture.source_digests,
        command_digests={index: digest_bytes(str(index).encode()) for index in range(36)},
    )
    assert len(projection.members) == 216 and len(verified.memberships) == 45
    assert all(b"GENERATED_ANSWER_KEPT_IN_CUSTODY" not in raw and b"gold_targets" not in raw for _, raw in projection.members)
    assert strict_json(bundle.declaration)["candidate_closure_digests"][SOURCE_MEMBER] == digest_bytes(fixture.binding)
    with pytest.raises(ValueError, match="mixed_schedule:digest"):
        project_matched_admission(
            verified, attempt_id="changed-attempt", candidate_source_digests=fixture.source_digests,
            command_digests={},
        )


@pytest.mark.parametrize(("document", "field", "replacement", "error"), [
    ("calibration", "freeze_sha256", "wrong", "matched_calibration:provenance"),
    ("freeze", "allocation_sha256", "wrong", "matched_study:freeze_chain"),
    ("freeze", "cases_sha256", "wrong", "matched_study:ordered_cases"),
    ("freeze", "mapping_sha256", "wrong", "matched_study:exposure_mapping"),
    ("freeze", "candidate_closure_digests", {}, "matched_study:candidate"),
    ("freshness", "checked_prior_heldout", False, "matched_study:freshness"),
    ("freshness", "paraphrased_intents", 1, "matched_study:freshness"),
])
def test_successor_refuses_rebound_but_semantically_invalid_inputs(
    document: str, field: str, replacement: object, error: str,
) -> None:
    fixture = generated_matched()
    payload = strict_json(fixture.documents[document])
    altered = replace(fixture, documents=fixture.documents | {document: canonical_bytes(payload | {field: replacement})})
    with pytest.raises(ValueError, match=error):
        altered.verify()


def test_independent_binding_and_frozen_calibration_bytes_are_required() -> None:
    fixture = generated_matched()
    allocation = strict_json(fixture.documents["allocation"])
    allocation["targets"][0]["floor"] = 0
    altered = replace(fixture, documents=fixture.documents | {"allocation": canonical_bytes(allocation)})
    with pytest.raises(ValueError, match="matched_study:binding_digest"):
        altered.verify(expected_binding_sha256=digest_bytes(fixture.binding))
    freeze = strict_json(altered.documents["freeze"]) | {"allocation_sha256": digest_bytes(altered.documents["allocation"])}
    with pytest.raises(ValueError, match="matched_study:calibration_anchors"):
        replace(altered, documents=altered.documents | {"freeze": canonical_bytes(freeze)}).verify()
    criteria = strict_json(fixture.documents["criteria"])
    criteria["quality_requirements"][0]["proposed_floor"] = 0
    with pytest.raises(ValueError, match="matched_study:calibration_anchors"):
        replace(fixture, documents=fixture.documents | {"criteria": canonical_bytes(criteria)}).verify()


def test_successor_refuses_legacy_freeze_and_short_cohort() -> None:
    fixture = generated_matched()
    legacy_schema = strict_json(fixture.documents["freeze"]) | {"schema": "cloe-retrieval-freeze-v1"}
    with pytest.raises(ValueError, match="cloe-w2-matched-heldout-freeze-v1:encoding"):
        replace(fixture, documents=fixture.documents | {"freeze": canonical_bytes(legacy_schema)}).verify()
    catalog = strict_json(fixture.documents["catalog"])
    catalog["tasks"].pop()
    short = canonical_bytes(catalog)
    freeze = strict_json(fixture.documents["freeze"]) | {"catalog_sha256": digest_bytes(short)}
    with pytest.raises(ValueError, match="matched_catalog:census"):
        replace(fixture, documents=fixture.documents | {"catalog": short, "freeze": canonical_bytes(freeze)}).verify()


@pytest.mark.parametrize(("field", "value", "error"), [
    ("view_sha256", "wrong", "matched_exposure:view"),
    ("comparator_exposure", "unknown", "matched_exposure:view"),
    ("requested_mode", "graph_investigation", "matched_exposure:route"),
    ("safety_applicable", True, "matched_exposure:safety"),
    ("visible_field_families", ["private_body"], "matched_exposure:visible_view"),
    ("selected_bindings", ["unselected"], "matched_exposure:visible_view"),
    ("eligible_source_sha256s", [], "matched_exposure:eligible_sources"),
    ("denied_reads_verified", False, "matched_exposure:denial_evidence"),
    ("canary_leaks", 1, "matched_exposure:denial_evidence"),
])
def test_successor_refuses_unwitnessed_route_changes(field: str, value: object, error: str) -> None:
    fixture = generated_matched()
    exposure = strict_json(fixture.documents["exposure"])
    exposure["routes"][0][field] = value
    with pytest.raises(ValueError, match=error):
        replace(fixture, documents=fixture.documents | {"exposure": canonical_bytes(exposure)}).verify()
