"""W5REC-R7: a floor-qualified G run as the next run's predecessor, and the projection of an expected floor.

W5 recovery spec sections 8.3 and 9 item 11. The binding admits ``floor_qualified`` only with exactly publication,
activation, rank and model approved, a hash-bound FLOOR-QUALIFIED record and the start intent. The successor boundary
re-verifies a genuine record (an ``F5`` floor accepted by the host) and refuses every cross-kind or field forgery.
NATIVE10-A and NATIVE10-B both run on the frozen H, so this kind alone admits a successor on the same candidate and
tree (both equal or both different). The projection writes ``qualification_expected_floor`` and
``expected_measurement_sha256`` and admits a predecessor on the other generated cohort with that cohort's catalog.
"""

import dataclasses
from dataclasses import dataclass, replace
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from common_lore_index_test_support.w5_native_qualification_host_cases import write_attempt
from retrieval_supplement_primitives import canonical_bytes, digest_json
from src.test.unit.python.tools.w5_generated_floor_fixtures import floor_qualified_record
import run_w5_generated_qualification as runner
from w5_native_qualification_attempt import (
    FLOOR_STAGES, STAGES, Predecessor, enc, intent_record, parse_attempt_binding, sha,
)
import w5_native_qualification_prepare as prepare
import w5_native_qualification_projection as projection
import w5_native_qualification_successor_boundary as boundary_rules
from w5_native_qualification_floor import FLOOR_QUALIFIED_FIELDS, verify_floor_qualified_record

# The spec's leg labels (NATIVE10-A, -C, -B) are not phase strings: the operator names each run inside the
# runner's phase pattern, so the floor leg below is NATIVE10 and its successor a later NATIVE<n>.
A = "RC010-W5-GENERATED-QUALIFICATION-NATIVE10"
H = ("3" * 40, "4" * 40)
LATER = ("5" * 40, "6" * 40)
FOUR = list(FLOOR_STAGES)
RECORD_NAME = f"evidence/{A}-FLOOR-QUALIFIED.json"
INTENT_NAME = f"private/{A}-INTENT.json"
HOST = "matched_input:w5_qualification_host_"


@pytest.fixture
def record(tmp_path: Path, monkeypatch) -> bytes:
    raw, _ = floor_qualified_record(tmp_path / "floor", monkeypatch, bundle_sha256="a" * 64)
    return raw


def _result(raw: bytes) -> dict:
    return {
        "launcher_exit": 0, "phase": A, "candidate": H[0], "tree": H[1], "bundle_sha256": "a" * 64,
        "grant_sha256": "b" * 64, "sealed_study_executed": False, "residual_cloe_w5_containers": 0,
        "residual_cloe_networks": 0, "residual_cloe_volumes": 0, "stages_approved": FOUR,
        "successor_starts_consumed": 1, "exact_review_sha256": "e" * 64,
        "preparation_identity_sha256": "sha256:" + "9" * 64, "outcome": "floor_qualified", "cleanup_verified": True,
        "floor_evidence": RECORD_NAME, "floor_evidence_sha256": sha(raw),
        "evidence_manifest_sha256": json.loads(raw)["evidence_manifest_sha256"],
    }


EXPECTED = Predecessor(kind="floor_qualified", phase=A, terminal=Path("/unused"), terminal_receipt=Path("/unused"),
                       projection=Path("/unused"), source=H, stages_approved=FOUR, refusal=None,
                       intent=Path("/unused"))


def floor_boundary(raw: bytes, *, projection_changes=None, result=None, drop=(), receipt=None, name=RECORD_NAME,
                   intent=None, intent_name="", expected=EXPECTED, missing=False):
    value = {key: item for key, item in (_result(raw) | (result or {})).items() if key not in drop}
    attested = dict(candidate=value.get("candidate", H[0]), tree=value.get("tree", H[1]),
                    bundle_sha256=value.get("bundle_sha256", "a" * 64), grant_sha256=value.get("grant_sha256", "b" * 64),
                    review_sha256=value.get("exact_review_sha256", "e" * 64), command_sha256="7" * 64,
                    preparation_identity_sha256=value.get("preparation_identity_sha256", "sha256:" + "9" * 64))
    intent_raw = intent_record(**(attested | (intent or {})))
    intent_name = f"private/{value.get('phase', A)}-INTENT.json" if intent_name == "" else intent_name
    successor = {"candidate": H[0], "tree": H[1], "bundle_sha256": "c" * 64, "draft_grant_sha256": "d" * 64}
    runner.verify_successor_boundary(
        {"successor_starts": 1}, successor | (projection_changes or {}), value, "a" * 64, "b" * 64, expected=expected,
        terminal_receipt=None if missing else (name, raw if receipt is None else receipt),
        intent=None if intent_name is None else (intent_name, intent_raw))


def test_a_floor_qualified_predecessor_admits_one_fresh_successor_on_the_same_or_a_later_h(record: bytes) -> None:
    assert set(json.loads(record)) == FLOOR_QUALIFIED_FIELDS
    assert set(_result(record)) == boundary_rules.FLOOR_RESULT_FIELDS
    floor_boundary(record)  # NATIVE10-B on the frozen H, after NATIVE10-A
    floor_boundary(record, projection_changes={"candidate": LATER[0], "tree": LATER[1]})


def _forged(record: bytes, **changes) -> bytes:
    return enc(json.loads(record) | changes)


REJECTIONS: dict[str, tuple[dict[str, Any], str]] = {
    "same candidate, new tree": (dict(projection_changes={"tree": LATER[1]}), "successor_source"),
    "new candidate, same tree": (dict(projection_changes={"candidate": LATER[0]}), "successor_source"),
    "three stages": (dict(result={"stages_approved": FOUR[:3]}), "predecessor_stages"),
    "five stages bound": (dict(result={"stages_approved": list(STAGES)},
                               expected=dataclasses.replace(EXPECTED, stages_approved=list(STAGES))),
                          "predecessor_stages"),
    "passed outcome": (dict(result={"outcome": "passed"}), "predecessor_outcome"),
    "launcher exit 2": (dict(result={"launcher_exit": 2}), "predecessor_outcome"),
    "cleanup unverified": (dict(result={"cleanup_verified": False}), "predecessor_cleanup"),
    "carried terminal evidence": (dict(result={"terminal_evidence": RECORD_NAME}), "predecessor_floor_fields"),
    "carried failure point": (dict(result={"failure_point": "before_observer"}), "predecessor_floor_fields"),
    "carried refusal": (dict(result={"refusal": "matched_input:w5_grade_predecessor_plan"}),
                        "predecessor_floor_fields"),
    "missing manifest": (dict(drop=("evidence_manifest_sha256",)), "predecessor_floor_fields"),
    "missing review": (dict(drop=("exact_review_sha256",)), "predecessor_floor_fields"),
    "no record": (dict(missing=True), "predecessor_floor_evidence"),
    "other record name": (dict(name="evidence/other.json"), "predecessor_floor_evidence"),
    "record digest": (dict(result={"floor_evidence_sha256": "0" * 64}), "predecessor_floor_evidence"),
    "other manifest": (dict(result={"evidence_manifest_sha256": "0" * 64}), "predecessor_floor_receipt"),
    "other bundle": (dict(result={"bundle_sha256": "0" * 64}), "predecessor_floor_receipt"),
    "no intent": (dict(intent_name=None), "predecessor_intent"),
    "substituted intent bundle": (dict(intent={"bundle_sha256": "c" * 64}), "predecessor_intent"),
    "earlier phase": (dict(result={"phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE9"}), "predecessor_phase"),
    "residual volume": (dict(result={"residual_cloe_volumes": 1}), "predecessor_residue"),
    "reused bundle": (dict(projection_changes={"bundle_sha256": "a" * 64}), "successor_bundle"),
}


@pytest.mark.parametrize("label", list(REJECTIONS))
def test_the_floor_boundary_rejects_each_malformed_or_cross_kind_predecessor(record: bytes, label: str) -> None:
    changes, code = REJECTIONS[label]
    if "result" in changes and "floor_evidence_sha256" not in changes["result"]:
        changes = changes | {"result": {"floor_evidence_sha256": sha(record)} | changes["result"]}
    with pytest.raises(ValueError, match=HOST + code + "$"):
        floor_boundary(record, **changes)


@pytest.mark.parametrize("change", (
    {"stages_approved": list(STAGES)}, {"expected_floor": False}, {"generated_only": False},
    {"cleanup_verified": False}, {"schema": "cloe-w5-native-qualification-failure-qualified-v1"}, {"extra": 1},
    {"witness_sha256": "0" * 64}, {"witness_bytes": 1},
))
def test_a_forged_floor_record_is_refused(record: bytes, change: dict) -> None:
    raw = _forged(record, **change)
    with pytest.raises(ValueError, match=HOST + "predecessor_floor_receipt$"):
        floor_boundary(raw, result={"floor_evidence_sha256": sha(raw)})


@pytest.mark.parametrize("path, value", (
    (("witness", "status"), "technical_failure"), (("witness", "floor_conditions"), ["F1_eligible_files"]),
    (("observation", "exposure"), "ranks_produced_unopened"), (("observation", "floor_conditions"), []),
    (("observation", "plan_sha256"), "0" * 64), (("witness", "evidence_manifest_sha256"), "0" * 64),
))
def test_a_floor_record_whose_witness_or_observation_was_rewritten_is_refused(record: bytes, path, value) -> None:
    body = json.loads(record)
    body[path[0]][path[1]] = value
    raw = enc(body)
    with pytest.raises(ValueError, match=HOST + "predecessor_floor_receipt$"):
        verify_floor_qualified_record(raw, {"bundle_sha256": "a" * 64,
                                            "evidence_manifest_sha256": body["evidence_manifest_sha256"]})


@pytest.mark.parametrize("rewrite", (
    lambda rows: [[rows[0][0], "0" * 64], *rows[1:]], lambda rows: rows[:-1], lambda rows: [*rows, rows[-1]],
    lambda rows: [row for row in rows if not row[0].endswith("matched-ranking.json")], lambda rows: [],
), ids=("member digest", "dropped member", "duplicated member", "no journal", "no members"))
def test_floor_record_members_must_re_derive_its_evidence_manifest(record: bytes, rewrite) -> None:
    body = json.loads(record)
    verify_floor_qualified_record(record, {"bundle_sha256": "a" * 64,
                                           "evidence_manifest_sha256": body["evidence_manifest_sha256"]})
    raw = enc(body | {"evidence_members": rewrite(body["evidence_members"])})
    with pytest.raises(ValueError, match=HOST + "predecessor_floor_receipt$"):
        verify_floor_qualified_record(raw, {"bundle_sha256": "a" * 64,
                                            "evidence_manifest_sha256": body["evidence_manifest_sha256"]})


def test_a_floor_record_never_satisfies_another_kind(record: bytes) -> None:
    value = _result(record)
    for kind, code in (("passed", "predecessor_passed_fields"), ("failure_qualified", "predecessor_failure_fields")):
        with pytest.raises(ValueError, match=HOST + code + "$"):
            runner.verify_successor_boundary(
                {"successor_starts": 1}, {"candidate": LATER[0], "tree": LATER[1], "bundle_sha256": "c" * 64,
                                          "draft_grant_sha256": "d" * 64}, value, "a" * 64, "b" * 64,
                expected=dataclasses.replace(EXPECTED, kind=kind), terminal_receipt=(RECORD_NAME, record),
                intent=(INTENT_NAME, b"{}"))
    with pytest.raises(ValueError, match=HOST + "predecessor_fields$"):
        runner.verify_successor_boundary(
            {"successor_starts": 1}, {"candidate": LATER[0], "tree": LATER[1], "bundle_sha256": "c" * 64,
                                      "draft_grant_sha256": "d" * 64}, value, "a" * 64, "b" * 64,
            expected=dataclasses.replace(EXPECTED, kind="refused", refusal="matched_input:w5_x"))


# The attempt binding.


def _binding(root: Path, **prior_changes) -> tuple[bytes, str]:
    write_attempt(root)
    (root / RECORD_NAME).write_bytes(b"{}")
    (root / INTENT_NAME).write_bytes(b"{}")
    value = json.loads((root / "private/binding.json").read_bytes())
    value["predecessor"] |= {"kind": "floor_qualified", "phase": A, "terminal_receipt": RECORD_NAME,
                             "intent": INTENT_NAME, "stages_approved": FOUR, "refusal": None} | prior_changes
    raw = enc(value)
    return raw, sha(raw)


def test_the_binding_admits_a_floor_qualified_predecessor_with_exactly_four_stages(tmp_path: Path) -> None:
    raw, digest = _binding(tmp_path.resolve())
    predecessor = parse_attempt_binding(raw, expected_sha256=digest).predecessor
    assert (predecessor.kind, predecessor.stages_approved) == ("floor_qualified", FOUR)
    assert predecessor.terminal_receipt == tmp_path.resolve() / RECORD_NAME
    assert predecessor.intent == tmp_path.resolve() / INTENT_NAME


@pytest.mark.parametrize("changes, code", (
    ({"stages_approved": list(STAGES)}, "binding_predecessor_stages"),
    ({"stages_approved": FOUR[:3]}, "binding_predecessor_stages"),
    ({"refusal": "matched_input:w5_grade_predecessor_plan"}, "binding_predecessor_refusal"),
    ({"terminal_receipt": "evidence/predecessor.json"}, "binding_predecessor_terminal_receipt"),
    ({"intent": None}, "binding_predecessor_intent"),
    ({"kind": "floor"}, "binding_predecessor_kind"),
))
def test_the_binding_refuses_a_floor_qualified_predecessor_off_its_shape(tmp_path: Path, changes, code) -> None:
    raw, digest = _binding(tmp_path.resolve(), **changes)
    with pytest.raises(ValueError, match=HOST + code + "$"):
        parse_attempt_binding(raw, expected_sha256=digest)


# The projection of an expected floor or an expected measurement, and the predecessor's cohort.


@dataclass(frozen=True)
class Plan:
    value: str


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=root,
                          check=True, capture_output=True, text=True).stdout


def _cohort(value: str) -> tuple[str, str]:
    cohort = digest_json({"value": value})
    return cohort, digest_json({"schema": projection.CATALOG_SCHEMA, "cohort": cohort, "scope": projection.PHASE})


@pytest.fixture
def run(tmp_path: Path, monkeypatch):
    root = tmp_path.resolve()
    repo = root / "checkout"
    (repo / "src/main/python").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "src/main/python/pkg.py").write_bytes(b"PKG = 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pkg")
    wheel_commit = _git(repo, "rev-parse", "HEAD").strip()
    old = {name: f"reused-{name}" for name in projection.REUSED} | {
        "postgres": {"archive_sha256": "sha256:" + "a" * 64}, "model_artifact_profile_sha256": "sha256:" + "b" * 64,
        "sealed_inputs_opened": False, "mode": "synthetic", "native_platform": "linux/arm64",
        "release_wheel_sha256": sha(b"wheel"), "postgres_create_arguments": ["create"],
        "postgres_create_sha256": sha(canonical_bytes(["create"])),
    } | {name: f"carried-{name}" for name in projection.CARRIED_MEMBERS}
    prior = root / "prior"
    prior.mkdir()
    (prior / "bundle.json").write_bytes(canonical_bytes(old))
    (prior / projection.WHEEL).write_bytes(b"wheel")
    for role, raw in projection.prior_receipts(old, sha(b"wheel")).items():
        (root / "guest" / role / "controls").mkdir(parents=True)
        (root / "guest" / role / "controls/role-runtime.json").write_bytes(raw)
    (root / "owner/source/tools").mkdir(parents=True)
    (root / "owner/source/tools/w5_native_qualification_startup.py").write_bytes(b"STARTUP = 1\n")
    pins = {name: f"carried-{name}" for name in projection.CARRIED_MEMBERS} | {
        "owner_source_sha256": "o" * 64, "supervisor_startup_sha256": sha(b"STARTUP = 1\n")}
    monkeypatch.setattr(projection, "_capsules", lambda repo, owner, publisher, guest: dict(pins))
    monkeypatch.setattr(projection, "_database", lambda prior, old: (Plan("db"), ("create",), old[
        "postgres_create_sha256"]))
    monkeypatch.setattr(projection, "render_qualification_supervisor", lambda **kwargs: ("--mount", "a"))
    monkeypatch.setattr(projection, "native_qualification_commitment", lambda: Plan("native"))
    monkeypatch.setattr(projection, "floor_qualification_commitment", lambda: Plan("floor"))
    (root / "pred-proj").mkdir()
    (root / "pred-proj/bundle.json").write_bytes(b'{"bundle":"previous"}')
    (root / "pred-proj/grant-review-draft.json").write_bytes(b'{"grant":"previous"}')
    previous = (sha(b'{"bundle":"previous"}'), sha(b'{"grant":"previous"}'))
    result = {"phase": A, "candidate": "1" * 40, "tree": "2" * 40, "residual_cloe_w5_containers": 0,
              "residual_cloe_networks": 0, "residual_cloe_volumes": 0, "sealed_study_executed": False,
              "successor_starts_consumed": 1, "bundle_sha256": previous[0], "grant_sha256": previous[1],
              "preparation_identity_sha256": "sha256:" + "9" * 64}

    def given(cohort: str = "native", evidence_changes=None, **changes):
        cohort_sha, catalog = _cohort(cohort)
        (root / "pred.json").write_bytes(enc(result))
        (root / "pred-evidence.json").write_bytes(enc({
            "candidate": "1" * 40, "tree": "2" * 40, "bundle_sha256": previous[0], "draft_grant_sha256": previous[1],
            "preparation_identity_sha256": "sha256:" + "9" * 64, "owner_plan_sha256": digest_json({"value": "db"}),
            "catalog_identity": catalog, "cohort_sha256": cohort_sha} | (evidence_changes or {})))
        return replace(projection.ProjectionInputs(
            run_root=root, prior=prior, prior_bundle_sha256=sha(canonical_bytes(old)), wheel_source_commit=wheel_commit,
            owner=root / "owner", publisher=root / "publisher", guest=root / "guest",
            predecessor_result=root / "pred.json", predecessor_projection_evidence=root / "pred-evidence.json",
            predecessor_projection=root / "pred-proj", attempt=10, output=root / "projection",
            evidence=root / "evidence/PROJECTION.json"), **changes)
    return root, repo, given


def _written(root: Path) -> tuple[dict, dict]:
    return (json.loads((root / "projection/bundle.json").read_bytes()),
            json.loads((root / "evidence/PROJECTION.json").read_bytes()))


def test_an_expected_floor_selects_the_floor_cohort_and_is_carried_by_bundle_and_evidence(run) -> None:
    root, repo, given = run
    projection.project_supervisor_inputs(repo, given(expected_floor=True))
    bundle, evidence = _written(root)
    floor, catalog = _cohort("floor")
    assert bundle["cohort_sha256"] == evidence["cohort_sha256"] == floor and evidence["catalog_identity"] == catalog
    assert bundle["qualification_expected_floor"] is True and evidence["qualification_expected_floor"] is True
    assert "expected_measurement_sha256" not in bundle and "qualification_failure_point" not in bundle


def test_an_expected_measurement_is_carried_on_the_native_cohort_after_a_floor_predecessor(run) -> None:
    """NATIVE10-B: the native cohort, the diagnostic's digest, and NATIVE10-A (floor cohort) as the predecessor."""
    root, repo, given = run
    projection.project_supervisor_inputs(repo, given("floor", expected_measurement_sha256="5" * 64))
    bundle, evidence = _written(root)
    assert bundle["cohort_sha256"] == _cohort("native")[0] and "qualification_expected_floor" not in bundle
    assert bundle["expected_measurement_sha256"] == evidence["expected_measurement_sha256"] == "5" * 64


def test_without_either_field_the_bundle_keeps_its_earlier_shape(run) -> None:
    root, repo, given = run
    projection.project_supervisor_inputs(repo, given())
    bundle, evidence = _written(root)
    assert not {"qualification_expected_floor", "expected_measurement_sha256"} & (set(bundle) | set(evidence))


@pytest.mark.parametrize("changes", (
    dict(expected_floor=True, failure_point="before_observer"),
    dict(expected_floor=True, expected_measurement_sha256="5" * 64),
    dict(failure_point="after_observer", expected_measurement_sha256="5" * 64),
    dict(expected_measurement_sha256="sha256:" + "5" * 64),
    dict(expected_measurement_sha256="5" * 63),
    dict(expected_floor=1),
))
def test_an_inconsistent_expected_field_is_refused_before_writing(run, changes) -> None:
    root, repo, given = run
    with pytest.raises(ValueError, match="w5_projection_expected$"):
        projection.project_supervisor_inputs(repo, given(**changes))
    assert not (root / "projection").exists()


@pytest.mark.parametrize("evidence_changes", (
    {"cohort_sha256": _cohort("other")[0], "catalog_identity": _cohort("other")[1]},
    {"cohort_sha256": _cohort("floor")[0], "catalog_identity": _cohort("native")[1]},
    {"cohort_sha256": _cohort("native")[0], "catalog_identity": _cohort("floor")[1]},
    {"owner_plan_sha256": digest_json({"value": "other"})},
))
def test_a_predecessor_off_both_generated_cohorts_or_their_catalogs_is_refused(run, evidence_changes) -> None:
    root, repo, given = run
    with pytest.raises(ValueError, match="w5_projection_predecessor_scope$"):
        projection.project_supervisor_inputs(repo, given(evidence_changes=evidence_changes))
    assert not (root / "projection").exists()


# The prepare step emits the two fields only when the bundle carries them.


def test_prepare_emits_the_expected_fields_only_when_the_bundle_carries_them(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path.resolve()
    write_attempt(root)
    binding = parse_attempt_binding((root / "private/binding.json").read_bytes(),
                                    expected_sha256=sha((root / "private/binding.json").read_bytes()))
    monkeypatch.setattr(prepare, "host_source_sha256s", lambda repo: {})
    (root / "proj/grant-review-draft.json").write_bytes(b'{"grant":"draft"}')
    evidence = json.loads((root / "evidence/projection.json").read_bytes())
    (root / "evidence/projection.json").write_bytes(enc(evidence | {"draft_grant_sha256": sha(b'{"grant":"draft"}')}))
    assert not set(prepare.EXPECTED_FIELDS) & set(prepare.review_fields(binding, root))
    assert prepare.EXPECTED_FIELDS == runner.EXPECTED_FIELDS
    for fields, agree in (({"qualification_expected_floor": True}, True),
                          ({"expected_measurement_sha256": "5" * 64}, True),
                          ({"qualification_expected_floor": True}, False)):
        bundle = json.loads((root / "proj/bundle.json").read_bytes()) | fields
        (root / "proj/bundle.json").write_bytes(canonical_bytes(bundle))
        evidence = {key: value for key, value in json.loads((root / "evidence/projection.json").read_bytes()).items()
                    if key not in prepare.EXPECTED_FIELDS}
        evidence |= {"bundle_sha256": sha((root / "proj/bundle.json").read_bytes())} | (fields if agree else {})
        (root / "evidence/projection.json").write_bytes(enc(evidence))
        if agree:
            emitted = prepare.review_fields(binding, root)
            assert {name: emitted[name] for name in prepare.EXPECTED_FIELDS if name in emitted} == {
                name: bundle[name] for name in prepare.EXPECTED_FIELDS if name in bundle}
        else:
            with pytest.raises(ValueError, match=HOST + "prepare_expected$"):
                prepare.review_fields(binding, root)
        (root / "proj/bundle.json").write_bytes(canonical_bytes({key: value for key, value in bundle.items()
                                                                 if key not in prepare.EXPECTED_FIELDS}))
