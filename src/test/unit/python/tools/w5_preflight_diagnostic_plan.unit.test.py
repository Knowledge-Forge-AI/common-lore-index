"""W5 recovery R5b3: the diagnostic plan, envelope, review and approval; the custody refusal; the run root.

Spec sections 5.2, 5.4 and 5.6 and the R5b2 rulings (open item "plan sources"). Generated records and generated
ledgers (R4b's builder) only. ``prepare_run`` is step 1 of the controller: every refusal before a container.
"""

from dataclasses import asdict, replace
import hashlib
import io
import json
import os
from pathlib import Path
from typing import Any
import zipfile

import pytest

import run_w5_heldout_preflight_diagnostic as entry
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_rank_plan import ranking_plan_identity
from w5_generated_recovery_ledger import build_generated_ledgers, write_generated_diagnostic
from w5_heldout_rank_plan import read_pinned_envelope
from w5_heldout_reviewed_runtime import _PINS_V2, read_runtime_pins
from w5_preflight_diagnostic_capsule import ENTRIES, build_capsule, capsule_members
from w5_preflight_diagnostic_engine import call_set_sha256
from w5_preflight_diagnostic_grants import grants_sha256
from w5_preflight_diagnostic_output import diagnostic_record
from w5_preflight_diagnostic_plan import (
    ADMISSION_PHASE, ADMISSION_SCOPE, ATTEMPT_1_PINS, MEASUREMENT_NETWORK, bind_attempt_1, bind_diagnostic,
    create_run_root, private_markers_sha256, read_custody_directory, record_matches_plan, verify_computed,
)
from w5_preflight_diagnostic_render import init_program_sha256

_REPO = Path(__file__).resolve().parents[5]
COHORT = "4" * 64
HEAD = ("a" * 40, "b" * 40)
EVALUATOR = b"generated evaluator archive bytes"
MARKERS = ("generated-private-marker",)
PIN = {name: "sha256:" + hashlib.sha256(name.encode()).hexdigest() for name in ATTEMPT_1_PINS}
WORKER_CLOSURE = {"retrieval_evaluation_attempts.py": "sha256:" + "1" * 64}
# ``prepare_run`` checks these two against the checkout and the host configuration before the run root exists.
PIN["worker_closure"] = closure_identity("worker", WORKER_CLOSURE)
PIN["model_bootstrap"] = "sha256:" + hashlib.sha256(
    (_REPO / "tools/w5_model_worker_preimport.py").read_bytes()).hexdigest()
CAPSULES = {"measurement": "a" * 64, "verifier": "b" * 64}
ATTEMPT_1_PUBLICATION_INPUTS = "5" * 64


def _hex(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


COMMITMENT = InputCommitment("generated-cohort", hashlib.sha256(EVALUATOR).hexdigest(), _hex("frame"), _hex("cases"),
                             _hex("grading"))
PIN["input_commitment"] = digest_json(asdict(COMMITMENT))


def attempt_1_envelope(**changes: str) -> bytes:
    pins = {name: PIN.get(name, "sha256:" + _hex("attempt-1-" + name)) for name in _PINS_V2}
    pins["publication_inputs"] = "sha256:" + ATTEMPT_1_PUBLICATION_INPUTS
    pins |= changes
    return canonical_bytes({"schema": "cloe-w5-heldout-runtime-v2", "commit": "c" * 40, "tree": "d" * 40,
                            "cohort_sha256": "sha256:" + COHORT, "pins": pins})


class Records:
    """A consistent envelope, review, plan and approval; ``change`` edits one record before encoding."""

    def __init__(self, *, index: int = 1, change: dict[str, Any] | None = None) -> None:
        change = change or {}
        self.envelope_value = {
            "schema": "cloe-w5-heldout-preflight-diagnostic-envelope-v1", "commit": HEAD[0], "tree": HEAD[1],
            "cohort_sha256": COHORT, "attempt_1_envelope_sha256": hashlib.sha256(attempt_1_envelope()).hexdigest(),
            "pins": dict(PIN), "publication_inputs_sha256": "6" * 64,
            "diagnostic_program": {"tools/w5_preflight_diagnostic_plan.py": "7" * 64},
            "runtime": {"image": "sha256:" + "8" * 64, "phase": "w5-diagnostic-generated", "guest_uid": 1000,
                        "guest_gid": 1000, "postgres_uid": 999, "postgres_port": 5432,
                        "database_args_sha256": "9" * 64},
            "measurement_network": MEASUREMENT_NETWORK, "init_program_sha256": init_program_sha256(),
            "capsules": dict(CAPSULES), "grants_sha256": grants_sha256(),
            "private_markers_sha256": private_markers_sha256(MARKERS),
            "admission": {"phase": ADMISSION_PHASE, "scope": ADMISSION_SCOPE},
            "engine_call_set_sha256": call_set_sha256(),
        } | change.get("envelope", {})
        self.envelope = canonical_bytes(self.envelope_value)
        self.review = canonical_bytes({
            "schema": "cloe-w5-heldout-preflight-diagnostic-envelope-review-v1",
            "envelope_sha256": hashlib.sha256(self.envelope).hexdigest(), "review_result_sha256": "c" * 64,
            "verdict": "pass"} | change.get("review", {}))
        self.plan = canonical_bytes({
            "schema": "cloe-w5-heldout-preflight-diagnostic-plan-v1", "index": index, "cohort_sha256": COHORT,
            "input_commitment": asdict(COMMITMENT), "head": {"commit": HEAD[0], "tree": HEAD[1]},
            "envelope_sha256": hashlib.sha256(self.envelope).hexdigest(),
            "review_sha256": hashlib.sha256(self.review).hexdigest(),
            "attempt_ids": {"document": "w5-diag-document-1", "query": "w5-diag-query-1"},
            "catalog_identity": "sha256:" + "d" * 64, "attempt_1_sha256": ATTEMPT_1_PUBLICATION_INPUTS,
            "item_7_check_sha256": "e" * 64} | change.get("plan", {}))
        self.approval = canonical_bytes({
            "schema": "cloe-w5-heldout-preflight-diagnostic-approval-v1",
            "plan_sha256": hashlib.sha256(self.plan).hexdigest(), "index": index,
            "verdict": "approve"} | change.get("approval", {}))

    def bind(self, *, head: tuple[str, str] = HEAD, index: int = 1):
        return bind_diagnostic(envelope_raw=self.envelope, review_raw=self.review, plan_raw=self.plan,
                               approval_raw=self.approval, head=head, index=index)


def _refused(code: str, call, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(ValueError) as caught:
        call(*args, **kwargs)
    assert str(caught.value) == "matched_input:" + code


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
    _refused(code, Records(change=change).bind)


def test_the_approval_is_bound_to_the_index_the_preconditions_give() -> None:
    _refused("w5_diagnostic_approval_index", Records().bind, index=2)
    assert Records(index=2).bind(index=2).index == 2


def test_the_head_is_the_running_checkout() -> None:
    _refused("w5_diagnostic_plan_head", Records().bind, head=("f" * 40, HEAD[1]))


def test_attempt_1_pins_are_byte_identical_and_its_pin_is_the_plans() -> None:
    authority = Records().bind()
    raw = attempt_1_envelope()
    bind_attempt_1(authority, attempt_1_envelope_raw=raw, attempt_1_pins=read_runtime_pins(raw).pins)
    for name in ATTEMPT_1_PINS:
        changed = attempt_1_envelope(**{name: "sha256:" + "0" * 64})
        bound = replace(authority, attempt_1_envelope_sha256=hashlib.sha256(changed).hexdigest())
        _refused("w5_diagnostic_attempt_1_pins", bind_attempt_1, bound, attempt_1_envelope_raw=changed,
                 attempt_1_pins=read_runtime_pins(changed).pins)
    other = attempt_1_envelope(publication_inputs="sha256:" + "0" * 64)
    _refused("w5_diagnostic_attempt_1_publication_inputs", bind_attempt_1,
             replace(authority, attempt_1_envelope_sha256=hashlib.sha256(other).hexdigest()),
             attempt_1_envelope_raw=other, attempt_1_pins=read_runtime_pins(other).pins)
    _refused("w5_diagnostic_attempt_1_envelope", bind_attempt_1, authority, attempt_1_envelope_raw=other,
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
        _refused("w5_diagnostic_envelope_" + name, verify_computed, authority, computed | {name: "0" * 64})
    _refused("w5_diagnostic_envelope_computed", verify_computed, authority, computed | {"extra": "0"})
    _refused("w5_diagnostic_envelope_capsules", verify_computed, authority,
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
        _refused("w5_diagnostic_record_publication_inputs_plan", record_matches_plan, changed, authority)
    for change in ({"head_commit": "f" * 40}, {"plan_sha256": "0" * 64}, {"index": 2},
                   {"query_attempt_id": "w5-diag-other"}):
        _refused("w5_diagnostic_record_plan", record_matches_plan, _record(authority, **change), authority)


def test_other_readers_refuse_the_diagnostic_records() -> None:
    records = Records()
    with pytest.raises(ValueError):
        ranking_plan_identity(records.plan, mode="held_out")
    for raw in (records.envelope, records.plan):
        with pytest.raises(ValueError):
            read_runtime_pins(raw)
        with pytest.raises(ValueError):
            read_pinned_envelope(raw, hashlib.sha256(raw).hexdigest(), "w5_test")


def _custody(base: Path, **members: bytes) -> Path:
    path = base / "custody"
    path.mkdir(mode=0o700)
    for name, raw in members.items():
        (path / name).write_bytes(raw)
    return path.resolve()


def test_the_custody_directory_holds_exactly_the_committed_evaluator(tmp_path: Path) -> None:
    path = _custody(tmp_path, **{"evaluator.tar": EVALUATOR})
    assert read_custody_directory(path, COMMITMENT) == (path.lstat().st_dev, path.lstat().st_ino)


@pytest.mark.parametrize(("members", "code"), [
    ({"evaluator.tar": EVALUATOR, "grade.tar": b"grade"}, "w5_diagnostic_custody_grade"),
    ({"grade.tar": b"grade"}, "w5_diagnostic_custody_grade"),
    ({"evaluator.tar": EVALUATOR, "notes.txt": b"x"}, "w5_diagnostic_custody_members"),
    ({}, "w5_diagnostic_custody_members"),
    ({"evaluator.tar": b"other bytes"}, "w5_diagnostic_custody_digest"),
])
def test_the_custody_refusals(tmp_path: Path, members: dict[str, bytes], code: str) -> None:
    _refused(code, read_custody_directory, _custody(tmp_path, **members), COMMITMENT)


def test_the_custody_directory_must_be_private_and_single_link(tmp_path: Path) -> None:
    path = _custody(tmp_path, **{"evaluator.tar": EVALUATOR})
    path.chmod(0o755)
    _refused("w5_diagnostic_custody_private", read_custody_directory, path, COMMITMENT)
    path.chmod(0o700)
    os.link(path / "evaluator.tar", tmp_path / "second-link")
    _refused("w5_diagnostic_custody_member", read_custody_directory, path, COMMITMENT)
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
    _refused("w5_diagnostic_run_root_exists", create_run_root, runs, index=1, approval_sha256="f" * 64)
    assert create_run_root(runs, index=1, approval_sha256="e" * 64).name == "diagnostic-1-" + "e" * 12
    runs.chmod(0o755)
    _refused("w5_diagnostic_runs_root", create_run_root, runs, index=2, approval_sha256="d" * 64)


class Census:
    def __init__(self, containers: frozenset[str] = frozenset(), volumes: frozenset[str] = frozenset()) -> None:
        self.found = (containers, volumes)
        self.calls = 0

    def __call__(self) -> tuple[frozenset[str], frozenset[str]]:
        self.calls += 1
        return self.found


class Host:
    """Generated ledgers, records on disk, the custody directory and a fake checkout for ``prepare_run``."""

    def __init__(self, base: Path, *, records: Records | None = None, index: int = 1) -> None:
        base = base.resolve()
        roots = {name: base / name for name in ("reservation", "recovery", "runs", "records")}
        for root in roots.values():
            root.mkdir(mode=0o700)
        built = build_generated_ledgers(roots["reservation"], roots["recovery"], cohort_sha256="sha256:" + COHORT)
        self.ledgers = {"reservation_root": roots["reservation"], "recovery_root": roots["recovery"],
                        "reservation_identity": built.reservation_identity,
                        "recovery_identity": built.recovery_identity, "cohort_sha256": "sha256:" + COHORT}
        for _ in range(index - 1):
            write_generated_diagnostic(roots["reservation"], roots["recovery"], **{
                key: value for key, value in self.ledgers.items() if not key.endswith("_root")})
        records = records or Records(index=index)
        raw = {"envelope": records.envelope, "review": records.review, "plan": records.plan,
               "approval": records.approval, "attempt_1_envelope": attempt_1_envelope()}
        for name, value in raw.items():
            (roots["records"] / name).write_bytes(value)
        custody = _custody(base, **{"evaluator.tar": EVALUATOR})
        paths = {"custody": custody, "runs_root": roots["runs"], "reservation_root": roots["reservation"],
                 "recovery_root": roots["recovery"], "model_root": base / "model",
                 "docker": Path("/usr/local/bin/docker"), "socket": base / "docker.sock",
                 "psql": Path("/usr/bin/psql"), "nsenter": Path("/usr/bin/nsenter")}
        self.config = canonical_bytes({
            "schema": entry.HOST_SCHEMA, "cohort_sha256": "sha256:" + COHORT,
            "records": {name: str(roots["records"] / name) for name in raw},
            **{name: str(path) for name, path in paths.items()},
            "reservation_identity": list(built.reservation_identity),
            "recovery_identity": list(built.recovery_identity),
            "worker_source_closure": dict(WORKER_CLOSURE),
            "private_markers": list(MARKERS), "database": {"args": ["--pull", "never"], "environment": []},
        })
        self.runs = roots["runs"]

    def prepare(self, census: Census, monkeypatch: pytest.MonkeyPatch, *, computed: dict | None = None,
                config: bytes | None = None):
        monkeypatch.setattr(entry, "recompute", lambda repo, authority, markers: computed or _computed())
        return entry.prepare_run(entry.read_host_inputs(config or self.config), engine={"census": census}, repo=_REPO,
                                 source=lambda repo: HEAD)


def _computed(**changes: Any) -> dict[str, Any]:
    return {"publication_inputs_sha256": "6" * 64,
            "diagnostic_program": {"tools/w5_preflight_diagnostic_plan.py": "7" * 64},
            "init_program_sha256": init_program_sha256(), "grants_sha256": grants_sha256(),
            "private_markers_sha256": private_markers_sha256(MARKERS), "engine_call_set_sha256": call_set_sha256(),
            "capsules": dict(CAPSULES)} | changes


def test_prepare_run_binds_everything_before_any_container(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path)
    census = Census()
    prepared = host.prepare(census, monkeypatch)
    assert census.calls == 1 and prepared.authority.index == 1
    assert [path.name for path in host.runs.iterdir()] == [prepared.root.name]


def test_prepare_run_takes_the_next_index_and_refuses_a_replay(tmp_path: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path, index=2)
    assert host.prepare(Census(), monkeypatch).authority.index == 2
    # The same approval again (a killed controller's or a replay): the run root exists, nothing else runs.
    _refused("w5_diagnostic_run_root_exists", host.prepare, Census(), monkeypatch)


def test_prepare_run_refuses_an_approval_for_another_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path, records=Records(index=1), index=2)
    _refused("w5_diagnostic_approval_index", host.prepare, Census(), monkeypatch)
    assert not any(host.runs.iterdir())


def test_prepare_run_refuses_stale_diagnostic_resources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for found in ((frozenset({"cloe-w5-diag-worker-query-" + "0" * 32}), frozenset()),
                  (frozenset(), frozenset({"cloe-w5-diag-response-query-" + "0" * 32}))):
        base = tmp_path / str(len(list(tmp_path.iterdir())))
        base.mkdir()
        host = Host(base)
        _refused("w5_diagnostic_stale_resources", host.prepare, Census(*found), monkeypatch)
        assert not any(host.runs.iterdir())


@pytest.mark.parametrize(("change", "code"), [
    ({"publication_inputs_sha256": "0" * 64}, "w5_diagnostic_envelope_publication_inputs_sha256"),
    # R5b3 closeout F1: a capsule manifest off its pin refuses before any container, not inside the run.
    ({"capsules": CAPSULES | {"measurement": "0" * 64}}, "w5_diagnostic_envelope_capsules"),
])
def test_prepare_run_refuses_a_recomputed_value_off_the_envelope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                  change: dict[str, Any], code: str) -> None:
    host = Host(tmp_path)
    census = Census()
    _refused(code, host.prepare, census, monkeypatch, computed=_computed(**change))
    assert census.calls == 0 and not any(host.runs.iterdir())


def test_prepare_run_refuses_a_worker_closure_off_its_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R5b3 closeout F3: the worker closure is checked before the run root, so the approval is not used up."""
    host = Host(tmp_path)
    census = Census()
    value = json.loads(host.config)
    config = canonical_bytes(value | {"worker_source_closure": {"other.py": "sha256:" + "2" * 64}})
    _refused("w5_diagnostic_worker_closure", host.prepare, census, monkeypatch, config=config)
    assert census.calls == 0 and not any(host.runs.iterdir())


def test_prepare_run_refuses_a_model_bootstrap_off_its_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path)
    census = Census()
    monkeypatch.setattr(entry, "MODEL_BOOTSTRAP", "tools/w5_preflight_diagnostic_plan.py")
    _refused("w5_diagnostic_model_bootstrap", host.prepare, census, monkeypatch)
    assert census.calls == 0 and not any(host.runs.iterdir())


def test_the_recomputed_capsule_pins_are_the_stored_archives_of_this_checkout() -> None:
    """F1: ``recompute`` carries both capsule manifests; the archive is stored, so no zlib build can move the pin."""
    for kind in ENTRIES:
        archive, _manifest = build_capsule(kind, capsule_members(_REPO, kind))
        with zipfile.ZipFile(io.BytesIO(archive)) as packed:
            assert {info.compress_type for info in packed.infolist()} == {zipfile.ZIP_STORED}


def test_the_host_configuration_is_closed(tmp_path: Path) -> None:
    host = Host(tmp_path)
    value = json.loads(host.config)
    for changed in (value | {"extra": 1}, value | {"cohort_sha256": COHORT},
                    value | {"custody": "relative/path"}, value | {"private_markers": []},
                    value | {"work_root": str(tmp_path)}):
        with pytest.raises(ValueError):
            entry.read_host_inputs(canonical_bytes(changed))


def test_main_refuses_before_any_engine_call_on_a_bad_configuration(tmp_path: Path) -> None:
    path = tmp_path / "host.json"
    path.write_bytes(b"{}")
    assert entry.main([str(path)], bind_engine=pytest.fail) == 2
    assert entry.main([], bind_engine=pytest.fail) == 2
