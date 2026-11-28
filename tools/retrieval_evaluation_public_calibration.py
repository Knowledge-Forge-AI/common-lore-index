"""Run the retained W3 comparison from an isolated public fixture mount."""

import os
from pathlib import Path

from common_lore_index_test_support.retrieval_evaluation_fixture import MIXED_V1_FIXTURE_ROOT
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_criteria_v2 import FutureCriteriaProposalV2, derive_future_criteria_proposal_v2
from retrieval_evaluation_harness import execute_calibration_baseline
from retrieval_evaluation_public_calibration_inputs import PublicCalibrationAnchors, read_public_calibration_fixture
from retrieval_evaluation_summary_v2 import BASELINE_REPORT_SCHEMA_V2
from retrieval_evaluation_w3 import declare_w3_calibration_attempt
from retrieval_supplement_primitives import digest_json, digest_value, require


def execute_public_calibration(
    *,
    anchors: PublicCalibrationAnchors,
    expected_candidate_closure_sha256: str,
    attempt_id: str,
    work_dir: Path,
    attempt_root: Path,
    pg_host: str,
    pg_port: int,
    pg_database: str,
    pg_user: str,
    pg_password: str | None = None,
    psql_command: str = "psql",
) -> FutureCriteriaProposalV2:
    """Retain the complete public comparison and derive its reviewable criteria."""
    fixture_root = MIXED_V1_FIXTURE_ROOT
    roots = (work_dir, attempt_root, fixture_root)
    identities = tuple(root_identity(root) for root in roots)
    require(len(set(identities)) == len(roots)
            and not any(left.is_relative_to(right) for left in roots for right in roots if left != right),
            "public_calibration:overlapping_runtime_roots")
    require(bool(os.statvfs(fixture_root).f_flag & os.ST_RDONLY), "public_calibration:fixture_not_read_only")
    require(not any(work_dir.iterdir()), "public_calibration:work_root_not_empty")
    catalog, freeze = read_public_calibration_fixture(fixture_root, anchors=anchors)
    declaration = declare_w3_calibration_attempt(catalog, freeze, attempt_id=attempt_id, pg_port=pg_port)
    expected = digest_value(expected_candidate_closure_sha256, "public_calibration_candidate_closure")
    require(digest_json(declaration.candidate_closure_digests, ascii_only=True) == expected,
            "public_calibration:candidate_closure")
    require(tuple(root_identity(root) for root in roots) == identities, "public_calibration:runtime_root_replaced")
    report = execute_calibration_baseline(
        catalog, freeze, declaration, work_dir=work_dir,
        pg_host=pg_host, pg_port=pg_port, pg_database=pg_database, pg_user=pg_user,
        pg_password=pg_password, psql_command=psql_command,
        attempt_root=attempt_root, report_schema_version=BASELINE_REPORT_SCHEMA_V2,
    )
    require(report["status"] == "completed" and report["held_out_executed"] is False,
            "public_calibration:attempt_not_completed")
    return derive_future_criteria_proposal_v2(
        report, freeze_sha256=freeze.freeze_digest(), catalog_sha256=catalog.catalog_digest(),
        policy_digest=freeze.policy_digest,
    )
