"""W5REC-R7: the generated diagnostic qualification wiring for NATIVE10-C (spec sections 5.2, 5.4, 8.3, 9 item 11).

``prepare_generated_diagnostic`` builds fresh generated ledgers with R4b's builder, a custody directory holding only
the committed ``evaluator.tar`` and the host configuration ``read_host_inputs`` accepts. The generated attempt-1
envelope carries the diagnostic envelope's nine attempt-1 pins. The real ``main`` then binds all of it in
``prepare_run`` and records diagnostic 1 in the generated ledger; only the engine, the host steps, the recomputed
checkout values and the controller run are fakes. Generated data only.
"""

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import stat
from typing import Any

import pytest

import run_w5_heldout_preflight_diagnostic as entry
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import canonical_bytes
from w5_generated_diagnostic_qualification import (
    HOST_CONFIGURATION, ROOTS, diagnostic_commitment, generated_attempt_1_envelope, generated_attempt_1_sha256,
    prepare_generated_diagnostic,
)
from src.test.unit.python.tools.w5_preflight_diagnostic_plan_fixtures import (
    DATABASE_ARGS, PIN as PLAN_PIN, WORKER_CLOSURE, model_root, runtime_block, worker_sources,
)
from w5_generated_recovery_ledger import generated_diagnostic
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_heldout_reviewed_runtime import read_runtime_pins
from w5_native_qualification_authority import native_qualification_commitment
from w5_preflight_diagnostic_engine import call_set_sha256
from w5_preflight_diagnostic_grants import grants_sha256
from w5_preflight_diagnostic_plan import (
    ADMISSION_PHASE, ADMISSION_SCOPE, ATTEMPT_1_PINS, CUSTODY_MEMBER, ENVELOPE_SCHEMA, MEASUREMENT_NETWORK,
    private_markers_sha256, read_custody_directory,
)
from w5_preflight_diagnostic_render import init_program_sha256
from w5_preflight_diagnostic_state import diagnostic_preconditions
from w5_recovery_ledger import load_recovery_ledger
from w5_synthetic_matched_archives import make_native_qualification_archives, synthetic_tar

_REPO = Path(__file__).resolve().parents[5]
HEAD = ("a" * 40, "b" * 40)
MARKERS = ("generated-private-marker",)
COMMITMENT, COHORT = diagnostic_commitment()
PIN = {name: "sha256:" + hashlib.sha256(name.encode()).hexdigest() for name in ATTEMPT_1_PINS} | {
    "input_commitment": COHORT, "worker_closure": closure_identity("worker", WORKER_CLOSURE),
    "model_bootstrap": "sha256:" + hashlib.sha256((_REPO / "tools/w5_model_worker_preimport.py").read_bytes()).hexdigest(),
} | {name: PLAN_PIN[name] for name in ("model", "model_source_manifest", "model_requirements")}
CAPSULES = {"measurement": "a" * 64, "verifier": "b" * 64}
COMPUTED = {"publication_inputs_sha256": "6" * 64,
            "diagnostic_program": {"tools/w5_preflight_diagnostic_plan.py": "7" * 64},
            "init_program_sha256": init_program_sha256(), "grants_sha256": grants_sha256(),
            "private_markers_sha256": private_markers_sha256(MARKERS), "engine_call_set_sha256": call_set_sha256(),
            "capsules": dict(CAPSULES)}


def _records(attempt_1: bytes, **envelope_changes: Any) -> dict[str, bytes]:
    """The custodian and operator records for diagnostic 1 on the generated cohort (generated values)."""
    bare = COHORT.removeprefix("sha256:")
    envelope = canonical_bytes({
        "schema": ENVELOPE_SCHEMA, "commit": HEAD[0], "tree": HEAD[1],
        "cohort_sha256": bare, "attempt_1_envelope_sha256": hashlib.sha256(attempt_1).hexdigest(),
        "pins": dict(PIN), "publication_inputs_sha256": COMPUTED["publication_inputs_sha256"],
        "diagnostic_program": COMPUTED["diagnostic_program"],
        # W5REC-R9: v2, a PostgreSQL database image and a distinct Python guest image (O2 finding B1).
        "runtime": runtime_block(),
        "measurement_network": MEASUREMENT_NETWORK, "init_program_sha256": COMPUTED["init_program_sha256"],
        "capsules": dict(CAPSULES), "grants_sha256": COMPUTED["grants_sha256"],
        "private_markers_sha256": COMPUTED["private_markers_sha256"],
        "admission": {"phase": ADMISSION_PHASE, "scope": ADMISSION_SCOPE},
        "engine_call_set_sha256": COMPUTED["engine_call_set_sha256"]} | envelope_changes)
    review = canonical_bytes({"schema": "cloe-w5-heldout-preflight-diagnostic-envelope-review-v1",
                              "envelope_sha256": hashlib.sha256(envelope).hexdigest(),
                              "review_result_sha256": "c" * 64, "verdict": "pass"})
    plan = canonical_bytes({
        "schema": "cloe-w5-heldout-preflight-diagnostic-plan-v1", "index": 1, "cohort_sha256": bare,
        "input_commitment": asdict(COMMITMENT), "head": {"commit": HEAD[0], "tree": HEAD[1]},
        "envelope_sha256": hashlib.sha256(envelope).hexdigest(), "review_sha256": hashlib.sha256(review).hexdigest(),
        "attempt_ids": {"document": "w5-diag-document-1", "query": "w5-diag-query-1"},
        "catalog_identity": "sha256:" + "d" * 64, "attempt_1_sha256": generated_attempt_1_sha256(COHORT),
        "item_7_check_sha256": "e" * 64})
    approval = canonical_bytes({"schema": "cloe-w5-heldout-preflight-diagnostic-approval-v1",
                                "plan_sha256": hashlib.sha256(plan).hexdigest(), "index": 1, "verdict": "approve"})
    return {"envelope": envelope, "review": review, "plan": plan, "approval": approval,
            "attempt_1_envelope": attempt_1}


def _prepare(tmp_path: Path, base: Path | None = None, **envelope_changes: Any):
    parent = tmp_path.resolve()
    records = parent / "records"
    records.mkdir(mode=0o700, exist_ok=True)
    if not (parent / "model").exists():
        model_root(parent)
    attempt_1 = generated_attempt_1_envelope({name: PIN[name] for name in ATTEMPT_1_PINS}, cohort_sha256=COHORT)
    for name, raw in _records(attempt_1, **envelope_changes).items():
        (records / name).write_bytes(raw)
    return prepare_generated_diagnostic(
        base or parent / "diagnostic", records={name: records / name for name in entry._RECORDS},
        worker_source_closure=WORKER_CLOSURE, private_markers=MARKERS, database_args=DATABASE_ARGS,
        database_environment=(), model_root=parent / "model", docker=Path("/usr/local/bin/docker"),
        socket=parent / "docker.sock", psql=Path("/usr/bin/psql"), nsenter=Path("/usr/bin/nsenter"))


def test_the_cohort_is_the_generated_native_qualification_cohort() -> None:
    assert COMMITMENT == native_qualification_commitment() and COHORT.startswith("sha256:")


def test_prepare_builds_fresh_ledgers_custody_and_the_host_configuration(tmp_path: Path) -> None:
    path, raw, ledgers = _prepare(tmp_path)
    base = tmp_path.resolve() / "diagnostic"
    assert path == base / HOST_CONFIGURATION and path.read_bytes() == raw
    assert sorted(os.listdir(base)) == sorted([*ROOTS, HOST_CONFIGURATION])
    for name in ("", *ROOTS):
        assert stat.S_IMODE((base / name).lstat().st_mode) == 0o700
    assert stat.S_IMODE(path.lstat().st_mode) == 0o600
    inputs = entry.read_host_inputs(raw)
    assert inputs.cohort_sha256 == COHORT and inputs.paths["custody"] == base / "custody"
    assert (inputs.reservation_identity, inputs.recovery_identity) == (ledgers.reservation_identity,
                                                                       ledgers.recovery_identity)
    # Section 5.4: the generated ledgers meet every precondition, so this is diagnostic 1.
    assert diagnostic_preconditions(reservation_root=base / "reservation", recovery_root=base / "recovery",
                                    reservation_identity=ledgers.reservation_identity,
                                    recovery_identity=ledgers.recovery_identity, cohort_sha256=COHORT) == 1
    # Section 5.2: custody holds exactly the committed evaluator archive, never grade.tar.
    assert os.listdir(base / "custody") == [CUSTODY_MEMBER] and "grade.tar" not in os.listdir(base / "custody")
    assert (base / "custody" / CUSTODY_MEMBER).read_bytes() == synthetic_tar(
        make_native_qualification_archives().evaluator)
    read_custody_directory(base / "custody", COMMITMENT)
    assert os.listdir(base / "runs") == []


def _refused(code: str, call, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(ValueError) as caught:
        call(*args, **kwargs)
    assert str(caught.value) == "matched_input:" + code


def test_prepare_refuses_an_existing_relative_or_qualification_home_base(tmp_path: Path) -> None:
    parent = tmp_path.resolve()
    (parent / "taken").mkdir()
    _refused("w5_generated_diagnostic_base", _prepare, tmp_path, parent / "taken")
    _refused("w5_generated_diagnostic_base", _prepare, tmp_path, Path("relative"))
    home = parent / "home"
    home.mkdir()
    (home / QUALIFICATION_HOME_MARKER).write_bytes(b"")
    _refused("w5_recovery_qualification_home", _prepare, tmp_path, home / "diagnostic")
    assert sorted(os.listdir(parent)) == ["home", "model", "records", "taken"] and os.listdir(home) == [
        QUALIFICATION_HOME_MARKER]


def test_the_generated_attempt_1_envelope_carries_exactly_the_nine_pins() -> None:
    pins = {name: PIN[name] for name in ATTEMPT_1_PINS}
    raw = generated_attempt_1_envelope(pins, cohort_sha256=COHORT)
    assert raw == generated_attempt_1_envelope(pins, cohort_sha256=COHORT)
    parsed = read_runtime_pins(raw).pins
    assert {name: parsed[name] for name in ATTEMPT_1_PINS} == pins
    assert parsed["publication_inputs"] == "sha256:" + generated_attempt_1_sha256(COHORT)
    other = "sha256:" + "8" * 64
    assert generated_attempt_1_sha256(other) != generated_attempt_1_sha256(COHORT)
    assert json.loads(raw)["cohort_sha256"] == COHORT
    _refused("w5_generated_diagnostic_attempt_1_pins", generated_attempt_1_envelope,
             {name: PIN[name] for name in ATTEMPT_1_PINS[1:]}, cohort_sha256=COHORT)
    _refused("w5_generated_diagnostic_attempt_1_pins", generated_attempt_1_envelope,
             pins | {"publication_inputs": other}, cohort_sha256=COHORT)


class Census:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> tuple[frozenset[str], frozenset[str]]:
        self.calls += 1
        return frozenset(), frozenset()


def test_main_binds_the_prepared_inputs_and_records_diagnostic_1_in_the_generated_ledger(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    path, raw, ledgers = _prepare(tmp_path)
    census = Census()
    seen: dict[str, Any] = {}
    monkeypatch.setattr(entry, "recompute", lambda repo, authority, markers: dict(COMPUTED))
    monkeypatch.setattr(entry, "check_worker_sources", worker_sources)

    def run(authority, *, engine, host, root):
        seen.update(authority=authority, root=root)
        return generated_diagnostic(COHORT, authority.index, head={"commit": HEAD[0], "tree": HEAD[1]},
                                    cause="measurement_refused")

    monkeypatch.setattr(entry, "run_diagnostic", run)
    assert entry.main([str(path)], repo=_REPO, bind_engine=lambda *args, **kwargs: {"census": census},
                      host_binder=lambda *args, **kwargs: None, source=lambda repo: HEAD) == 0
    authority = seen["authority"]
    assert census.calls == 1 and authority.index == 1 and authority.commitment == COMMITMENT
    assert authority.attempt_1_sha256 == generated_attempt_1_sha256(COHORT)
    assert seen["root"].parent == tmp_path.resolve() / "diagnostic/runs"
    assert json.loads(capsys.readouterr().out)["diagnostic"] == 1
    base = tmp_path.resolve() / "diagnostic"
    ledger = load_recovery_ledger(base / "recovery", identity=ledgers.recovery_identity, cohort_sha256=COHORT)
    assert [item.name.index for item in ledger.diagnostics] == [1]
    assert diagnostic_preconditions(reservation_root=base / "reservation", recovery_root=base / "recovery",
                                    reservation_identity=ledgers.reservation_identity,
                                    recovery_identity=ledgers.recovery_identity, cohort_sha256=COHORT) == 2


def test_main_refuses_a_v1_single_image_envelope_before_the_run_root(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """O2 finding B1 on NATIVE10-C's path: the v1 envelope (one image) is refused before any run root or spend."""
    v1 = {key: value for key, value in runtime_block().items()
          if key not in ("database_image", "guest_image", "image_store")} | {"image": runtime_block()["database_image"]}
    path, _raw, _ledgers = _prepare(tmp_path, schema="cloe-w5-heldout-preflight-diagnostic-envelope-v1", runtime=v1)
    census = Census()
    monkeypatch.setattr(entry, "run_diagnostic", pytest.fail)
    assert entry.main([str(path)], repo=_REPO, bind_engine=lambda *args, **kwargs: {"census": census},
                      host_binder=pytest.fail, source=lambda repo: HEAD) == 2
    assert census.calls == 0 and os.listdir(tmp_path.resolve() / "diagnostic/runs") == []
