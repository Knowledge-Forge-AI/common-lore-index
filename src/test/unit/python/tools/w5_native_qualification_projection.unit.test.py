"""Prove the in-tree input projection derives one fresh preparation and refuses every reused or unbound input.

The NATIVE7 projection (bundle ``1f023381``, grant ``e808115e``, evidence ``61905ac4``) was reproduced byte for byte
from the reviewed NATIVE7 inputs and is recorded in the phase commit; those inputs are not in the repository. Here
the database plan, capsule pins and the supervisor envelope are replaced by synthetic stand-ins so the derivation,
the predecessor binding and the refusal codes are proved on a temporary run root and Git checkout.
"""

import ast
from dataclasses import dataclass, replace
import json
import subprocess
from pathlib import Path

import pytest

import w5_native_qualification_projection as projection
from retrieval_supplement_primitives import canonical_bytes, digest_json
from w5_native_qualification_attempt import enc, sha

STARTUP = b"STARTUP = 1\n"
OLD_SOURCE = ("1" * 40, "2" * 40)


@dataclass(frozen=True)
class Plan:
    value: str


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=root,
                          check=True, capture_output=True, text=True).stdout


def _commit(repo: Path, name: str, raw: bytes) -> str:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_bytes(raw)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", name)
    return _git(repo, "rev-parse", "HEAD").strip()


def _old_bundle() -> dict:
    return {name: f"reused-{name}" for name in projection.REUSED} | {
        "sealed_inputs_opened": False, "mode": "synthetic", "native_platform": "linux/arm64",
        "release_wheel_sha256": sha(b"wheel"), "postgres_create_arguments": ["create"],
        "postgres_create_sha256": sha(canonical_bytes(["create"])),
    } | {name: f"carried-{name}" for name in projection.CARRIED_MEMBERS}


@pytest.fixture
def run(tmp_path: Path, monkeypatch):
    root = tmp_path.resolve()
    repo = root / "checkout"
    repo.mkdir()
    _git(repo, "init", "-q")
    wheel_commit = _commit(repo, "src/main/python/pkg.py", b"PKG = 1\n")
    _commit(repo, "tools/host.py", b"HOST = 1\n")
    prior = root / "prior"
    prior.mkdir()
    prior_raw = canonical_bytes(_old_bundle())
    (prior / "bundle.json").write_bytes(prior_raw)
    (prior / projection.WHEEL).write_bytes(b"wheel")
    (root / "owner/source/tools").mkdir(parents=True)
    (root / "owner/source/tools/w5_native_qualification_startup.py").write_bytes(STARTUP)
    pins = {name: f"carried-{name}" for name in projection.CARRIED_MEMBERS} | {
        "owner_source_sha256": "o" * 64, "supervisor_startup_sha256": sha(STARTUP)}
    monkeypatch.setattr(projection, "_capsules", lambda repo, owner, publisher, guest: dict(pins))
    monkeypatch.setattr(projection, "_database", lambda prior, old: (Plan("db"), ("create",), old[
        "postgres_create_sha256"]))
    monkeypatch.setattr(projection, "render_qualification_supervisor",
                        lambda **kwargs: ("--mount", "a", "--mount", "b"))
    monkeypatch.setattr(projection, "native_qualification_commitment", lambda: Plan("cohort"))
    cohort = digest_json({"value": "cohort"})
    catalog = digest_json({"schema": projection.CATALOG_SCHEMA, "cohort": cohort, "scope": projection.PHASE})
    previous_bundle, previous_grant = canonical_bytes({"bundle": "previous"}), canonical_bytes({"grant": "previous"})
    (root / "pred-proj").mkdir()
    (root / "pred-proj/bundle.json").write_bytes(previous_bundle)
    (root / "pred-proj/grant-review-draft.json").write_bytes(previous_grant)
    result = {"phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE7", "candidate": OLD_SOURCE[0],
              "tree": OLD_SOURCE[1], "residual_cloe_w5_containers": 0, "residual_cloe_networks": 0,
              "residual_cloe_volumes": 0, "sealed_study_executed": False, "successor_starts_consumed": 1,
              "bundle_sha256": sha(previous_bundle), "grant_sha256": sha(previous_grant),
              "preparation_identity_sha256": "sha256:" + "9" * 64}
    evidence = {"candidate": OLD_SOURCE[0], "tree": OLD_SOURCE[1], "bundle_sha256": sha(previous_bundle),
                "draft_grant_sha256": sha(previous_grant), "preparation_identity_sha256": "sha256:" + "9" * 64,
                "owner_plan_sha256": digest_json({"value": "db"}), "catalog_identity": catalog,
                "cohort_sha256": cohort}

    def given(result_changes=None, evidence_changes=None, **changes):
        (root / "pred.json").write_bytes(enc(result | (result_changes or {})))
        (root / "pred-evidence.json").write_bytes(enc(evidence | (evidence_changes or {})))
        value = projection.ProjectionInputs(
            run_root=root, prior=prior, prior_bundle_sha256=sha(prior_raw), wheel_source_commit=wheel_commit,
            owner=root / "owner", publisher=root / "publisher", guest=root / "guest",
            predecessor_result=root / "pred.json", predecessor_projection_evidence=root / "pred-evidence.json",
            predecessor_projection=root / "pred-proj", attempt=8, output=root / "projection",
            evidence=root / "evidence/PROJECTION.json")
        return replace(value, **changes)
    return root, repo, given


def test_one_fresh_preparation_is_projected_and_bound_to_its_predecessor(run) -> None:
    root, repo, given = run
    report = projection.project_supervisor_inputs(repo, given())
    head, tree = _git(repo, "show", "-s", "--format=%H %T").split()
    bundle = json.loads((root / "projection/bundle.json").read_bytes())
    assert (bundle["candidate_commit"], bundle["candidate_tree"]) == (head, tree)
    assert bundle["preparation_identity_sha256"] == digest_json({
        "attempt": 8, "predecessor_terminal": "sha256:" + sha((root / "pred.json").read_bytes()), "source": [head, tree]})
    assert all(bundle[name] == f"reused-{name}" for name in projection.REUSED
               if name not in {"sealed_inputs_opened", "native_platform"})
    assert (bundle["sealed_inputs_opened"], bundle["native_platform"]) == (False, "linux/arm64")
    grant = json.loads((root / "projection/grant-review-draft.json").read_bytes())
    assert grant["bundle_sha256"] == "sha256:" + report["bundle_sha256"] and grant["preparation_starts"] == {
        "supervisor": 1, "database": 1, "publisher": 1, "rank": 0, "model": 0, "grade": 0}
    assert (root / "projection/startup.py").read_bytes() == STARTUP
    assert list((root / "projection/approval").iterdir()) == []
    evidence = json.loads((root / "evidence/PROJECTION.json").read_bytes())
    assert set(evidence) == {"candidate", "tree", "bundle_sha256", "draft_grant_sha256", "owner_plan_sha256",
                             "catalog_identity", "cohort_sha256", "rendered_mount_count",
                             "preparation_identity_sha256", "predecessor_terminal_sha256", "predecessor_phase",
                             "predecessor_candidate", "review_draft", "native_start", "sealed_inputs_opened"}
    assert evidence["rendered_mount_count"] == 2 and evidence["predecessor_candidate"] == list(OLD_SOURCE)
    assert report["evidence_sha256"] == sha((root / "evidence/PROJECTION.json").read_bytes())


@pytest.mark.parametrize("point", ["before_observer", "after_observer"])
def test_a_reviewed_failure_point_is_carried_only_by_the_approved_bundle(run, point) -> None:
    root, repo, given = run
    report = projection.project_supervisor_inputs(repo, given(failure_point=point))
    raw = (root / "projection/bundle.json").read_bytes()
    assert json.loads(raw)["qualification_failure_point"] == point and sha(raw) == report["bundle_sha256"]
    grant = json.loads((root / "projection/grant-review-draft.json").read_bytes())
    assert grant["bundle_sha256"] == "sha256:" + sha(raw)
    assert json.loads((root / "evidence/PROJECTION.json").read_bytes())["qualification_failure_point"] == point
    assert "qualification_failure_point" in report["fields_changed_from_predecessor"]


@pytest.mark.parametrize("point", ["fixture_control", "interrupt_after_reservation", ""])
def test_an_unreviewed_failure_point_is_refused_before_writing(run, point) -> None:
    root, repo, given = run
    with pytest.raises(ValueError, match="w5_projection_failure_point"):
        projection.project_supervisor_inputs(repo, given(failure_point=point))
    assert not (root / "projection").exists()


@pytest.mark.parametrize("changes, code", (
    (dict(result_changes={"residual_cloe_networks": 1}), "predecessor_residue"),
    (dict(result_changes={"successor_starts_consumed": 2}), "predecessor_residue"),
    (dict(result_changes={"tree": "5" * 40}), "predecessor_source"),
    (dict(result_changes={"candidate": None, "tree": None}, evidence_changes={"candidate": None, "tree": None}),
     "predecessor_source"),
    (dict(result_changes={"phase": None}), "predecessor_source"),
    (dict(result_changes={"bundle_sha256": "0" * 64}), "predecessor_preparation"),
    (dict(evidence_changes={"draft_grant_sha256": "0" * 64}), "predecessor_preparation"),
    (dict(result_changes={"preparation_identity_sha256": "sha256:" + "8" * 64}), "predecessor_identity"),
    (dict(evidence_changes={"cohort_sha256": "sha256:" + "0" * 64}), "predecessor_scope"),
    (dict(prior_bundle_sha256="0" * 64), "prior_bundle"),
    (dict(attempt=0), "inputs"),
))
def test_an_unbound_predecessor_or_prior_is_refused_before_writing(run, changes, code) -> None:
    root, repo, given = run
    with pytest.raises(ValueError, match="w5_projection_" + code + "$"):
        projection.project_supervisor_inputs(repo, given(**changes))
    assert not (root / "projection").exists() and not (root / "evidence/PROJECTION.json").exists()


def test_a_reused_bundle_or_grant_or_an_occupied_output_is_refused(run) -> None:
    root, repo, given = run
    first = projection.project_supervisor_inputs(repo, given())
    spent = root / "spent.json"
    spent.write_bytes(enc({"bundle_sha256": first["bundle_sha256"], "draft_grant_sha256": "0" * 64}))
    with pytest.raises(ValueError, match="w5_projection_bundle_reused$"):
        projection.project_supervisor_inputs(repo, given(output=root / "p2", evidence=root / "e2.json",
                                                         spent_projection_evidence=(spent,)))
    spent.write_bytes(enc({"bundle_sha256": "0" * 64, "draft_grant_sha256": first["draft_grant_sha256"]}))
    with pytest.raises(ValueError, match="w5_projection_grant_reused$"):
        projection.project_supervisor_inputs(repo, given(output=root / "p2", evidence=root / "e2.json",
                                                         spent_projection_evidence=(spent,)))
    with pytest.raises(ValueError, match="w5_projection_inputs$"):
        projection.project_supervisor_inputs(repo, given())


def test_a_dirty_candidate_or_a_changed_wheel_source_is_refused(run) -> None:
    root, repo, given = run
    (repo / "untracked.txt").write_bytes(b"x")
    with pytest.raises(ValueError, match="w5_projection_source_dirty$"):
        projection.project_supervisor_inputs(repo, given())
    (repo / "untracked.txt").unlink()
    _commit(repo, "src/main/python/pkg.py", b"PKG = 2\n")
    with pytest.raises(ValueError, match="w5_projection_wheel_source$"):
        projection.project_supervisor_inputs(repo, given())
    assert not (root / "projection").exists()


def test_the_projection_contains_no_assert_statement() -> None:
    tree = ast.parse(Path(projection.__file__).read_bytes())
    assert not [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]
