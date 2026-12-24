"""Production constants of the W5 carry-forward check (W5 recovery spec section 8.1; ADR 0244; ADR 0245).

``PRODUCTION`` is the only profile the CLI runs. Tests on generated repositories replace exactly ``base``, ``inv4``
and ``w4_entry_count`` (their commits differ by construction) and keep every other constant.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

MAP = "tools/w5_role_sources/source-map-v1.json"
CENSUS = "tools/w5_native_qualification_host_closure.json"
INVENTORY = "tools/ci/python_retention_inventory.json"
PROTOCOL = "docs/specs/cloe-w5-matched-heldout-v1.md"
RANK_OVERLAYS = "tools/w5_role_sources/rank/"
TEMPLATES = "tools/w5_role_templates/"
W4_ROOTS = ("tools", "src/main/python", "src/test/support/python")
T_ROOTS = ("tools", "src/main/python")
T = tuple(f"retrieval_w5_matched_{name}" for name in (
    "baselines", "postgres", "exact", "publications", "worker_queries", "vector_read", "observer"))
TREATMENT_EXCEPTIONS = ("tools/retrieval_w5_matched_attempt.py", "tools/retrieval_w5_matched_floor.py")
ITEM_2_PATHSPEC = ("src/main", "src/test/support", "src/test/fixtures", "pyproject.toml", "requirements.txt",
                   "requirements-dev.txt", "uv.lock", "poetry.lock", "Pipfile.lock", "tools/ci/pre_review_python.in",
                   "tools/ci/pre_review_python.lock")
# The 43d6659c PUBLICATION_PROGRAM (tools/w5_heldout_publication_inputs.py:44-56); item 7 cross-checks it.
PUBLICATION_PROGRAM = (
    "tools/w5_heldout_catalog_publisher.py", "tools/w5_heldout_publisher_child.py", "tools/w5_heldout_study_inputs.py",
    "tools/w5_study_publication_producer.py", "tools/w5_study_publication_readers.py",
    "tools/w5_study_catalog_producer.py", "tools/w5_generated_publication_staging.py",
    "tools/w5_generated_publication_controls.py", "tools/w5_generated_role_config.py",
    "tools/w5_generated_postgres_publication.py", "tools/w5_generated_postgres_launch.py",
)
ADDED_PROGRAM_ENTRY = "run_w5_heldout_successor"
# 4(c): tools/w5_*.py and tools/run_w5_*.py are allowed except these (and PUBLICATION_PROGRAM).
W5_TOOL_EXCEPTIONS = ("tools/w5_static_import_closure.py", "tools/w5_study_publication_reader_core.py")
BOUNDED_TOOLS = ("tools/retrieval_w5_matched_attempt.py", "tools/retrieval_w5_matched_launch.py",
                 "tools/retrieval_w5_matched_floor.py")
TEST_DIRECTORIES = ("src/test/unit/python/tools/", "src/test/int/python/tools/")
TEST_EXCLUDED_PREFIXES = ("retrieval_evaluation_context", "test_retrieval_evaluation_context", "context_evaluation")

_UNIT, _INT = "src/test/unit/python/", "src/test/int/python/"
_W2 = _UNIT + "tools/retrieval_evaluation_w2_"
# The ADR 0245 allowance: 29 paths, each with its status in `git diff --name-status 43d6659c H`.
ADR_0245_TABLE = MappingProxyType({
    "tools/ci/python_retention_cohorts.py": "M",
    "tools/ci/python_retention_history.py": "M",
    "tools/ci/python_retention_inventory.py": "M",
    "tools/ci/python_retention_rationale_allowance.py": "A",
    **{f"{_UNIT}tools/ci/python_retention_{name}_allowance.unit.test.py": "A"
       for name in ("rationale", "move", "ratchet")},
    **{f"{_W2}{name}.unit.test.py": "M" for name in (
        "cohort_rows", "council_intake", "replacement_lint", "replacement_probe", "replacement_probe_static",
        "replacement_receipt", "route_reach", "supplement_compose")},
    **{f"{_W2}{name}.unit.test.py": "A" for name in (
        "cohort_rows_mapping", "council_intake_cli", "replacement_lint_gold", "replacement_probe_classes",
        "replacement_probe_cli_receipts", "replacement_probe_cli_rounds", "replacement_probe_cli_teardown",
        "replacement_probe_static_allocation", "replacement_receipt_finals", "route_reach_sql",
        "supplement_compose_inputs")},
    f"{_W2}reachability.unit.test.py": "M",
    f"{_INT}repomap_kg/retrieval/w2_reach_diagnosis.int.test.py": "M",
    f"{_INT}repomap_kg/retrieval/w2_reachability.int.test.py": "M",
})
# The ADR 0245 inventory exception and the INV2/INV3 cohort records frozen at their INV4 content.
RECORDED_COHORT = "tools-ci.python_retention"
RECORDED_MEMBER = "tools/ci/python_retention_rationale_allowance.py"
INV_COHORTS = (
    "src-test-unit-python-tools-ci.python_retention_move_allowance.unit.test",
    "src-test-unit-python-tools-ci.python_retention_ratchet_allowance.unit.test",
    "src-test-unit-python-tools-ci.python_retention_rationale_allowance.unit.test",
    "zzzzzzzzzzzz.cloe_rc010_w5rec_inv3.test_owners",
)
INVENTORY_FIELDS = ("cohort_schema", "decompositions", "dynamic_boundaries", "dynamic_schema",
                    "historical_revise10_counts", "metadata", "schema", "version")
# Item 6: owner-only keys the R phases may change (spec 8.1 item 6, with R7 ruling F7), plus the three shared paths.
OWNER_KEYS = tuple(f"tools/{name}.py" for name in (
    "w5_heldout_qualification_owner", "w5_generated_rank_interrupt_probe", "w5_heldout_native_owner",
    "w5_docker_native_study", "w5_native_qualification_owner", "w5_native_qualification_inner",
    "w5_native_sequential_supervisor", "w5_rank_evidence_custody", "w5_native_rank_exit_witness",
    "w5_separated_owner_handoff", "w5_native_control_issuer", "w5_heldout_role_staging",
    "w5_generated_rehearsal_fixture", "w5_generated_role_staging", "w5_generated_study_inputs",
    "w5_generated_floor_cohort", "w5_native_qualification_authority", "w5_native_qualification_live_stages",
    "w5_native_qualification_provision", "w5_native_qualification_stage_frames",
))
# Item 6, "everything else is byte-identical", the files the spec names; "the grading modules" are read as the
# three named modules grade_plan, grade_process and grading (R8 reading, spec Appendix I.4 reading 13).
FROZEN_FILES = tuple(f"tools/{name}.py" for name in (
    "retrieval_w5_matched_grading_handoff", "retrieval_w5_matched_journal", "retrieval_w5_matched_design",
    "w5_guest_mount_policy", "w5_rank_custody_envelope", "w5_role_command_envelope",
    "retrieval_w5_matched_grade_plan", "retrieval_w5_matched_grade_process", "retrieval_w5_matched_grading",
))
MAP_TOP_LEVEL_CHANGES = ("base_head", "manifest_sha256")
MANIFEST_CHANGES = ("rank", "grade", "owner")


@dataclass(frozen=True)
class Profile:
    base: str
    inv4: str
    w4_entry_count: int | None


PRODUCTION = Profile(base="43d6659c2cf4843b4bc9f41ed69999ef3203efbe",
                     inv4="5469426878d37d787c66446d112478eb86ddcd6f", w4_entry_count=149)


def table_added() -> tuple[str, ...]:
    """The 15 table paths with status ``A``; their inventory ``files`` entries are frozen at INV4."""
    return tuple(sorted(path for path, status in ADR_0245_TABLE.items() if status == "A"))
