"""W5 recovery R5b3: the diagnostic plan, envelope, review and approval; the custody refusal; the run root.

Spec sections 5.2, 5.4 and 5.6 and the R5b2 rulings (open item "plan sources"). Generated records only. The shared
fixtures live in ``w5_preflight_diagnostic_plan_fixtures`` and the ``prepare_run`` tests in
``w5_preflight_diagnostic_prepare.unit.test.py`` (split in W5REC-R9 for the 400-line limit). W5REC-R9 adds the v2
runtime block: a database image, a distinct guest image and the image store (O2 findings B1 and m18).
"""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_rank_plan import ranking_plan_identity
from src.test.unit.python.tools.w5_preflight_diagnostic_plan_fixtures import (
    ATTEMPT_1_PUBLICATION_INPUTS, CAPSULES, COMMITMENT, DATABASE_IMAGE, EVALUATOR, GUEST_IMAGE, HEAD, MARKERS, PIN,
    Records, attempt_1_envelope, custody, refused, runtime_block,
)
from w5_heldout_rank_plan import read_pinned_envelope
from w5_heldout_reviewed_runtime import read_runtime_pins
from w5_preflight_diagnostic_engine import call_set_sha256
from w5_preflight_diagnostic_grants import grants_sha256
from w5_preflight_diagnostic_output import diagnostic_record
from w5_preflight_diagnostic_plan import (
    ADMISSION_SCOPE, ATTEMPT_1_PINS, ENVELOPE_SCHEMA, IMAGE_STORES, bind_attempt_1, create_run_root,
    private_markers_sha256, read_custody_directory, record_matches_plan, verify_computed,
)
from w5_preflight_diagnostic_render import init_program_sha256


def test_bound_records_give_the_authority_and_the_triple_sources() -> None:
    authority = Records().bind()
    assert authority.index == 1 and authority.commitment == COMMITMENT and (authority.commit, authority.tree) == HEAD
    # Spec 5.2: two digests come from the plan, one from the envelope.
    assert authority.publication_inputs == {"attempt_1_sha256": ATTEMPT_1_PUBLICATION_INPUTS,
                                            "head_sha256": "6" * 64, "item_7_check_sha256": "e" * 64}
    assert authority.gate_references() == {"diagnostic_plan": "sha256:" + authority.plan_sha256,
                                           "matched_protocol": PIN["protocol"]}


@pytest.mark.parametrize("record", ["envelope", "review", "plan", "approval"])
def test_each_record_is_closed_and_canonical(record: str) -> None:
    records = Records()
    value = json.loads(getattr(records, record))
    with_extra = canonical_bytes(value | {"extra": 1})
    pretty = json.dumps(value, indent=1, sort_keys=True).encode()
    for raw in (with_extra, pretty, canonical_bytes(value | {"schema": value["schema"] + "x"})):
        changed = Records()
        setattr(changed, record, raw)
        with pytest.raises(ValueError):
            changed.bind()


@pytest.mark.parametrize(("change", "code"), [
    ({"approval": {"index": 2}}, "w5_diagnostic_approval_index"),
    ({"approval": {"plan_sha256": "0" * 64}}, "w5_diagnostic_approval_plan"),
    ({"approval": {"verdict": "reject"}}, "w5_diagnostic_approval_plan"),
    ({"review": {"verdict": "fail"}}, "w5_diagnostic_review_target"),
    ({"plan": {"head": {"commit": "f" * 40, "tree": HEAD[1]}}}, "w5_diagnostic_plan_head"),
    ({"plan": {"cohort_sha256": "0" * 64}}, "w5_diagnostic_plan_cohort"),
    ({"plan": {"catalog_identity": "d" * 64}}, "w5_diagnostic_plan_catalog"),
    ({"plan": {"attempt_ids": {"document": "w5-diag-same", "query": "w5-diag-same"}}}, "w5_diagnostic_plan_attempts"),
    ({"plan": {"index": 5}}, "w5_diagnostic_plan_index"),
    ({"envelope": {"measurement_network": "bridge"}}, "w5_diagnostic_envelope_network"),
    ({"envelope": {"measurement_network": "host"}}, "w5_diagnostic_envelope_network"),
    ({"envelope": {"admission": {"phase": "w5-matched", "scope": ADMISSION_SCOPE}}}, "w5_diagnostic_envelope_admission"),
    ({"envelope": {"diagnostic_program": {"tools/w5_native_role_host.py": "7" * 64}}},
     "w5_diagnostic_envelope_program"),
    ({"envelope": {"pins": {name: PIN[name] for name in ATTEMPT_1_PINS[1:]}}}, "w5_diagnostic_envelope_pins"),
])
def test_a_record_off_its_binding_refuses(change: dict[str, Any], code: str) -> None:
    refused(code, Records(change=change).bind)


def test_the_approval_is_bound_to_the_index_the_preconditions_give() -> None:
    refused("w5_diagnostic_approval_index", Records().bind, index=2)
    assert Records(index=2).bind(index=2).index == 2


def test_the_head_is_the_running_checkout() -> None:
    refused("w5_diagnostic_plan_head", Records().bind, head=("f" * 40, HEAD[1]))


def test_attempt_1_pins_are_byte_identical_and_its_pin_is_the_plans() -> None:
    authority = Records().bind()
    raw = attempt_1_envelope()
    bind_attempt_1(authority, attempt_1_envelope_raw=raw, attempt_1_pins=read_runtime_pins(raw).pins)
    for name in ATTEMPT_1_PINS:
        changed = attempt_1_envelope(**{name: "sha256:" + "0" * 64})
        bound = replace(authority, attempt_1_envelope_sha256=hashlib.sha256(changed).hexdigest())
        refused("w5_diagnostic_attempt_1_pins", bind_attempt_1, bound, attempt_1_envelope_raw=changed,
                 attempt_1_pins=read_runtime_pins(changed).pins)
    other = attempt_1_envelope(publication_inputs="sha256:" + "0" * 64)
    refused("w5_diagnostic_attempt_1_publication_inputs", bind_attempt_1,
             replace(authority, attempt_1_envelope_sha256=hashlib.sha256(other).hexdigest()),
             attempt_1_envelope_raw=other, attempt_1_pins=read_runtime_pins(other).pins)
    refused("w5_diagnostic_attempt_1_envelope", bind_attempt_1, authority, attempt_1_envelope_raw=other,
             attempt_1_pins=read_runtime_pins(other).pins)


def test_every_recomputed_envelope_value_must_equal_its_pin() -> None:
    authority = Records().bind()
    computed = {"publication_inputs_sha256": "6" * 64,
                "diagnostic_program": {"tools/w5_preflight_diagnostic_plan.py": "7" * 64},
                "init_program_sha256": init_program_sha256(), "grants_sha256": grants_sha256(),
                "private_markers_sha256": private_markers_sha256(MARKERS), "engine_call_set_sha256": call_set_sha256(),
                "capsules": dict(CAPSULES)}
    verify_computed(authority, computed)
    for name in computed:
        refused("w5_diagnostic_envelope_" + name, verify_computed, authority, computed | {name: "0" * 64})
    refused("w5_diagnostic_envelope_computed", verify_computed, authority, computed | {"extra": "0"})
    refused("w5_diagnostic_envelope_capsules", verify_computed, authority,
             computed | {"capsules": CAPSULES | {"verifier": "0" * 64}})


def _record(authority, **changes: Any) -> dict[str, Any]:
    options = dict(index=authority.index, cohort_sha256=authority.cohort_sha256,
                   commitment_sha256=authority.commitment.evaluation_sha256, plan_sha256=authority.plan_sha256,
                   envelope_sha256=authority.envelope_sha256, head_commit=authority.commit, head_tree=authority.tree,
                   query_attempt_id=authority.query_attempt_id, publication_inputs=authority.publication_inputs,
                   incomplete_cause="publication") | changes
    return diagnostic_record(None, **options)


def test_a_record_whose_publication_inputs_differ_from_the_plan_refuses() -> None:
    authority = Records().bind()
    record_matches_plan(_record(authority), authority)
    for name in ("attempt_1_sha256", "head_sha256", "item_7_check_sha256"):
        changed = _record(authority, publication_inputs=authority.publication_inputs | {name: "0" * 64})
        refused("w5_diagnostic_record_publication_inputs_plan", record_matches_plan, changed, authority)
    for change in ({"head_commit": "f" * 40}, {"plan_sha256": "0" * 64}, {"index": 2},
                   {"query_attempt_id": "w5-diag-other"}):
        refused("w5_diagnostic_record_plan", record_matches_plan, _record(authority, **change), authority)


def test_other_readers_refuse_the_diagnostic_records() -> None:
    records = Records()
    with pytest.raises(ValueError):
        ranking_plan_identity(records.plan, mode="held_out")
    for raw in (records.envelope, records.plan):
        with pytest.raises(ValueError):
            read_runtime_pins(raw)
        with pytest.raises(ValueError):
            read_pinned_envelope(raw, hashlib.sha256(raw).hexdigest(), "w5_test")


def test_the_custody_directory_holds_exactly_the_committed_evaluator(tmp_path: Path) -> None:
    path = custody(tmp_path, **{"evaluator.tar": EVALUATOR})
    assert read_custody_directory(path, COMMITMENT) == (path.lstat().st_dev, path.lstat().st_ino)


@pytest.mark.parametrize(("members", "code"), [
    ({"evaluator.tar": EVALUATOR, "grade.tar": b"grade"}, "w5_diagnostic_custody_grade"),
    ({"grade.tar": b"grade"}, "w5_diagnostic_custody_grade"),
    ({"evaluator.tar": EVALUATOR, "notes.txt": b"x"}, "w5_diagnostic_custody_members"),
    ({}, "w5_diagnostic_custody_members"),
    ({"evaluator.tar": b"other bytes"}, "w5_diagnostic_custody_digest"),
])
def test_the_custody_refusals(tmp_path: Path, members: dict[str, bytes], code: str) -> None:
    refused(code, read_custody_directory, custody(tmp_path, **members), COMMITMENT)


def test_the_custody_directory_must_be_private_and_single_link(tmp_path: Path) -> None:
    path = custody(tmp_path, **{"evaluator.tar": EVALUATOR})
    path.chmod(0o755)
    refused("w5_diagnostic_custody_private", read_custody_directory, path, COMMITMENT)
    path.chmod(0o700)
    os.link(path / "evaluator.tar", tmp_path / "second-link")
    refused("w5_diagnostic_custody_member", read_custody_directory, path, COMMITMENT)
    (tmp_path / "second-link").unlink()
    (path / "evaluator.tar").unlink()
    (path / "evaluator.tar").symlink_to(tmp_path / "elsewhere")
    with pytest.raises((ValueError, OSError)):
        read_custody_directory(path, COMMITMENT)


def test_the_run_root_is_exclusive_per_approval(tmp_path: Path) -> None:
    runs = tmp_path.resolve() / "runs"
    runs.mkdir(mode=0o700)
    root = create_run_root(runs, index=1, approval_sha256="f" * 64)
    assert root == runs / ("diagnostic-1-" + "f" * 12) and root.is_dir()
    refused("w5_diagnostic_run_root_exists", create_run_root, runs, index=1, approval_sha256="f" * 64)
    assert create_run_root(runs, index=1, approval_sha256="e" * 64).name == "diagnostic-1-" + "e" * 12
    runs.chmod(0o755)
    refused("w5_diagnostic_runs_root", create_run_root, runs, index=2, approval_sha256="d" * 64)


def test_the_runtime_block_names_two_distinct_images_and_the_store() -> None:
    """O2 findings B1 and m18: the database and the guests run from different pins, in the declared store's form."""
    runtime = Records().bind().runtime
    assert (runtime.database_image, runtime.guest_image, runtime.image_store) == (DATABASE_IMAGE, GUEST_IMAGE, "classic")
    assert IMAGE_STORES == ("classic", "containerd") and ENVELOPE_SCHEMA.endswith("-v2")
    assert Records(change={"envelope": {"runtime": runtime_block(image_store="containerd")}}).bind() \
        .runtime.image_store == "containerd"


@pytest.mark.parametrize("runtime", [
    runtime_block(guest_image=DATABASE_IMAGE),
    runtime_block(image_store="overlay2"),
    runtime_block(database_image="sha256:" + "9" * 63),
    runtime_block(guest_image="8" * 64),
    {key: value for key, value in runtime_block().items() if key != "image_store"},
    {key: value for key, value in runtime_block().items() if key not in ("database_image", "guest_image")}
    | {"image": DATABASE_IMAGE},
])
def test_a_single_image_or_unknown_store_runtime_refuses(runtime: dict[str, Any]) -> None:
    refused("w5_diagnostic_envelope_runtime", Records(change={"envelope": {"runtime": runtime}}).bind)


def test_a_v1_envelope_refuses() -> None:
    """The v1 single-image envelope (attempt 1's O1 build) is never read as v2."""
    v1 = {key: value for key, value in runtime_block().items()
          if key not in ("database_image", "guest_image", "image_store")} | {"image": DATABASE_IMAGE}
    records = Records(change={"envelope": {"schema": "cloe-w5-heldout-preflight-diagnostic-envelope-v1",
                                           "runtime": v1}})
    refused("w5_diagnostic_envelope", records.bind)
