"""The successor's rank plan carries the decision's expected measurement digest (W5 recovery R6, ruling H5; spec 7.6).

The issuer stages it, the maintainer recomputes the same plan only when given the same digest, and each plan builder
takes it as one optional keyword argument. The successor entry joins the publication program (spec 5.2 and 8.1
item 7), which only adds members. Fabricated inputs only.
"""

import inspect
import json
from pathlib import Path

import pytest

from src.test.unit.python.tools.w5_heldout_rank_plan_fixtures import Issued
import w5_heldout_grade_plan
import w5_heldout_operational_provisioner
import w5_heldout_publication_inputs as publication
import w5_heldout_rank_plan
import w5_heldout_role_staging
import w5_native_control_issuer

EXPECTED = "e" * 64
REPO = Path(publication.__file__).resolve().parents[1]


def test_the_issued_plan_carries_the_expected_digest_and_the_maintainer_recomputes_it(tmp_path):
    issued = Issued(tmp_path, expected=EXPECTED)
    assert issued.plan.expected_measurement_sha256 == EXPECTED
    assert json.loads(issued.rank_raw)["expected_measurement_sha256"] == EXPECTED
    approval = issued.approve()
    assert approval.rank_sha256 == issued.plan.identity()
    plan, _retirement = issued.bind(approval)
    assert plan == issued.plan
    # A maintainer who omits the digest computes the primary's plan, which the successor's binder refuses.
    issued.expected = None
    omitted = issued.approve()
    assert omitted.rank_sha256 != approval.rank_sha256
    with pytest.raises(ValueError, match="rank_plan_binding"):
        issued.bind(omitted)


def test_the_primary_plan_is_unchanged_without_the_digest(tmp_path):
    issued = Issued(tmp_path)
    assert issued.plan.expected_measurement_sha256 is None
    assert json.loads(issued.rank_raw).get("expected_measurement_sha256") is None


@pytest.mark.parametrize("function", [
    w5_native_control_issuer.issue_rank_controls, w5_heldout_role_staging.stage_heldout_rank,
    w5_heldout_role_staging.stage_rank, w5_heldout_rank_plan.compute_rank_plan,
    w5_heldout_rank_plan.compute_rank_approval, w5_heldout_grade_plan.compute_grade_plan,
    w5_heldout_grade_plan.compute_grade_approval, w5_heldout_operational_provisioner.bind_operational_provisioner,
], ids=lambda function: function.__name__)
def test_each_builder_takes_one_optional_keyword(function):
    """Ruling H5: one optional keyword argument, defaulting to the primary's plan."""
    parameter = inspect.signature(function).parameters["expected_measurement_sha256"]
    assert parameter.default is None
    assert parameter.kind in (inspect.Parameter.KEYWORD_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)


def test_the_successor_entry_only_adds_publication_program_members(monkeypatch):
    assert publication.PROGRAM_ENTRIES == ("run_w5_heldout_primary", "w5_heldout_publisher_child",
                                           "run_w5_heldout_successor")
    current = publication.read_publication_program(REPO)
    monkeypatch.setattr(publication, "PROGRAM_ENTRIES", publication.PROGRAM_ENTRIES[:2])
    primary = publication.read_publication_program(REPO)
    assert set(primary) < set(current) and all(current[member] == digest for member, digest in primary.items())
    added = {member.removeprefix("tools/").removesuffix(".py") for member in set(current) - set(primary)}
    assert {"run_w5_heldout_successor", "w5_heldout_successor_caller", "w5_heldout_successor_owner",
            "w5_recovery_attempt_2_terminal", "w5_recovery_ledger"} <= added
    assert not any(name.startswith(("retrieval_", "w5_native_")) for name in added)
