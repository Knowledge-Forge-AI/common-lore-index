"""Prove the in-tree preparation entry point emits exactly the binding and exact-review fields the runner reads."""

import ast
import json
import subprocess
from pathlib import Path

import pytest

import run_w5_generated_qualification as runner
import w5_native_qualification_prepare as prepare
import w5_native_qualification_successor_boundary as successor_boundary
from retrieval_supplement_primitives import canonical_bytes
from w5_native_qualification_attempt import BINDING_SCHEMA, STAGES, enc, read_attempt_binding, sha

OLD = ("1" * 40, "2" * 40)
RECEIPT = "evidence/RC010-W5-GENERATED-QUALIFICATION-NATIVE7-TERMINAL.json"
INTENT = "private/RC010-W5-GENERATED-QUALIFICATION-NATIVE7-INTENT.json"


def _repository(path: Path) -> Path:
    """A temporary checkout holding exactly the runner's host source paths, independent of this checkout's HEAD."""
    for name in sorted(runner.HOST_SOURCES):
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_bytes(f"HOST = {name!r}\n".encode())
    for command in (("init", "-q"), ("add", "-A"),
                    ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "init")):
        subprocess.run(["git", *command], cwd=path, check=True, capture_output=True)
    return path.resolve()


def _draft(root: Path, repo: Path, *, terminal: bytes = b"{}") -> dict:
    (root / "private").mkdir(mode=0o700)
    (root / "private/mailbox").mkdir(mode=0o700)
    (root / "private/protected-baseline.json").write_bytes(b"{}")
    for name in ("proj/approval", "prior-proj", "owner", "publisher", "guest", "prior", "evidence"):
        (root / name).mkdir(parents=True)
    for name in ("proj/bundle.json", "proj/grant-review-draft.json", "prior-proj/bundle.json",
                 "prior-proj/grant-review-draft.json", RECEIPT):
        (root / name).write_bytes(canonical_bytes({"member": name}))
    (root / "evidence/predecessor.json").write_bytes(terminal)
    (root / INTENT).write_bytes(b'{"generated": "intent"}\n')
    (root / "evidence/projection.json").write_bytes(enc({
        "bundle_sha256": sha((root / "proj/bundle.json").read_bytes()),
        "draft_grant_sha256": sha((root / "proj/grant-review-draft.json").read_bytes()),
        "predecessor_terminal_sha256": sha(b"{}"), "preparation_identity_sha256": "sha256:" + "9" * 64,
    }))
    return {
        "schema": BINDING_SCHEMA, "phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE8", "run_root": str(root),
        "mailbox": "private/mailbox", "projection": "proj", "projection_evidence": "evidence/projection.json",
        "inputs": {"owner": "owner", "publisher": "publisher", "guest": "guest", "prior": "prior"},
        "predecessor": {"kind": "passed", "phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE7",
                        "terminal": "evidence/predecessor.json", "terminal_receipt": RECEIPT, "intent": INTENT,
                        "projection": "prior-proj",
                        "source": list(OLD), "stages_approved": list(STAGES), "refusal": None},
        "protected_checkouts": [{"root": str(repo), "baseline": "private/protected-baseline.json"}],
    }


@pytest.fixture
def prepared(tmp_path: Path):
    root = tmp_path.resolve()
    repo = _repository(root / "repo")
    run = root / "run"
    run.mkdir()
    return run, repo, _draft(run, repo)


def test_prepare_writes_the_binding_and_every_mechanical_review_field(prepared) -> None:
    run, repo, draft = prepared
    report = prepare.prepare(draft, repo)
    raw = (run / prepare.BINDING_NAME).read_bytes()
    assert raw == enc(draft) and report["attempt_binding_sha256"] == sha(raw)
    assert read_attempt_binding(run / prepare.BINDING_NAME, sha(raw)).predecessor.kind == "passed"
    fields = json.loads((run / prepare.FIELDS_NAME).read_bytes())
    assert set(fields) == prepare.REVIEW_FIELDS and "verdict" not in fields
    projection = json.loads((run / "evidence/projection.json").read_bytes())
    assert fields == {
        "attempt_binding_sha256": sha(raw), "bundle_sha256": projection["bundle_sha256"],
        "grant_sha256": projection["draft_grant_sha256"], "predecessor_terminal_sha256": sha(b"{}"),
        "preparation_identity_sha256": "sha256:" + "9" * 64, "successor_starts": 1,
        "predecessor_intent_sha256": sha(b'{"generated": "intent"}\n'), "predecessor_published_commit": None,
        "qualification_failure_point": None,
        "host_source_sha256s": {name: sha((repo / name).read_bytes()) for name in sorted(runner.HOST_SOURCES)},
    }
    assert all((run / name).stat().st_mode & 0o777 == 0o600 for name in (prepare.BINDING_NAME, prepare.FIELDS_NAME))
    with pytest.raises(FileExistsError):
        prepare.prepare(draft, repo)


def test_the_emitted_fields_plus_a_verdict_reach_the_successor_boundary(prepared, monkeypatch) -> None:
    run, repo, draft = prepared
    report = prepare.prepare(draft, repo)
    review = canonical_bytes(json.loads((run / prepare.FIELDS_NAME).read_bytes()) | {"verdict": "pass"})
    (run / "private/exact-review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    seen: dict[str, object] = {}

    def boundary(reviewed, *args, expected, terminal_receipt=None, intent=None):
        seen.update(starts=reviewed["successor_starts"], kind=expected.kind, receipt=terminal_receipt[0],
                    intent=intent[0])
        raise LookupError("boundary reached")
    monkeypatch.setattr(runner, "verify_successor_boundary", boundary)
    with pytest.raises(LookupError, match="boundary reached"):
        runner.main(["--binding", str(run / prepare.BINDING_NAME), "--binding-sha256", report["attempt_binding_sha256"],
                     "--review", str(run / "private/exact-review.json"), "--review-sha256", sha(review),
                     "--mailbox", str(run / "private/mailbox")])
    assert seen == {"starts": 1, "kind": "passed", "receipt": RECEIPT, "intent": INTENT}


def test_a_bound_published_commit_is_emitted_and_reaches_the_boundary(prepared, monkeypatch) -> None:
    run, repo, draft = prepared
    published = "3" * 40
    draft["predecessor"]["published_commit"] = published
    report = prepare.prepare(draft, repo)
    fields = json.loads((run / prepare.FIELDS_NAME).read_bytes())
    assert set(fields) == prepare.REVIEW_FIELDS and fields["predecessor_published_commit"] == published
    review = canonical_bytes(fields | {"verdict": "pass"})
    (run / "private/exact-review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    seen: dict[str, object] = {}

    def boundary(reviewed, *args, expected, terminal_receipt=None, intent=None):
        seen.update(published=expected.published_commit, source=expected.source)
        raise LookupError("boundary reached")
    monkeypatch.setattr(runner, "verify_successor_boundary", boundary)
    with pytest.raises(LookupError, match="boundary reached"):
        runner.main(["--binding", str(run / prepare.BINDING_NAME), "--binding-sha256", report["attempt_binding_sha256"],
                     "--review", str(run / "private/exact-review.json"), "--review-sha256", sha(review),
                     "--mailbox", str(run / "private/mailbox")])
    assert seen == {"published": published, "source": OLD}


def test_prepare_refuses_a_dirty_host_source_without_writing(prepared) -> None:
    run, repo, draft = prepared
    name = sorted(runner.HOST_SOURCES)[0]
    (repo / name).write_bytes(b"HOST = 'drift'\n")
    with pytest.raises(ValueError, match="w5_qualification_host_prepare_host_source:" + name + "$"):
        prepare.prepare(draft, repo)
    assert not (run / prepare.BINDING_NAME).exists() and not (run / prepare.FIELDS_NAME).exists()


def test_prepare_refuses_a_predecessor_or_projection_the_evidence_does_not_name(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    repo = _repository(root / "repo")
    (root / "run").mkdir()
    draft = _draft(root / "run", repo, terminal=b'{"phase": "other"}')
    with pytest.raises(ValueError, match="w5_qualification_host_prepare_predecessor_terminal$"):
        prepare.prepare(draft, repo)
    (root / "run/evidence/predecessor.json").write_bytes(b"{}")
    (root / "run/proj/bundle.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_qualification_host_prepare_projection$"):
        prepare.prepare(draft, repo)


def test_prepare_refuses_a_binding_the_runner_would_refuse(prepared) -> None:
    _run, repo, draft = prepared
    draft["predecessor"]["refusal"] = "matched_input:w5_other"
    with pytest.raises(ValueError, match="w5_qualification_host_binding_predecessor_refusal$"):
        prepare.prepare(draft, repo)


def test_prepare_refuses_an_empty_protected_checkout_list_without_writing(prepared) -> None:
    run, repo, draft = prepared
    draft["protected_checkouts"] = []
    with pytest.raises(ValueError, match="w5_qualification_host_protected_empty$"):
        prepare.prepare(draft, repo)
    assert not (run / prepare.BINDING_NAME).exists() and not (run / prepare.FIELDS_NAME).exists()


def test_a_failed_binding_readback_leaves_no_record_and_can_be_rerun(prepared, monkeypatch) -> None:
    run, repo, draft = prepared

    def refuse(path, expected_sha256):
        raise ValueError("matched_input:w5_qualification_host_binding_path")
    monkeypatch.setattr(prepare, "read_attempt_binding", refuse)
    with pytest.raises(ValueError, match="w5_qualification_host_binding_path$"):
        prepare.prepare(draft, repo)
    assert not (run / prepare.BINDING_NAME).exists() and not (run / prepare.FIELDS_NAME).exists()
    monkeypatch.undo()
    assert prepare.prepare(draft, repo)["run_root"] == str(run)


def _declare(run: Path, bundle_point, evidence_point) -> None:
    """Rewrite the projected bundle and its evidence with the given failure points (None leaves the key out)."""
    bundle = {"member": "proj/bundle.json"} | ({} if bundle_point is None else
                                               {"qualification_failure_point": bundle_point})
    (run / "proj/bundle.json").write_bytes(canonical_bytes(bundle))
    evidence = json.loads((run / "evidence/projection.json").read_bytes())
    evidence["bundle_sha256"] = sha((run / "proj/bundle.json").read_bytes())
    evidence.pop("qualification_failure_point", None)
    if evidence_point is not None:
        evidence["qualification_failure_point"] = evidence_point
    (run / "evidence/projection.json").write_bytes(enc(evidence))


@pytest.mark.parametrize("point", ("before_observer", "after_observer"))
def test_a_projected_failure_point_is_emitted_and_reaches_the_boundary(prepared, monkeypatch, point) -> None:
    run, repo, draft = prepared
    _declare(run, point, point)
    report = prepare.prepare(draft, repo)
    fields = json.loads((run / prepare.FIELDS_NAME).read_bytes())
    assert set(fields) == prepare.REVIEW_FIELDS and fields["qualification_failure_point"] == point
    review = canonical_bytes(fields | {"verdict": "pass"})
    (run / "private/exact-review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)

    def boundary(reviewed, *args, expected, terminal_receipt=None, intent=None):
        raise LookupError("boundary reached")
    monkeypatch.setattr(runner, "verify_successor_boundary", boundary)
    with pytest.raises(LookupError, match="boundary reached"):
        runner.main(["--binding", str(run / prepare.BINDING_NAME), "--binding-sha256", report["attempt_binding_sha256"],
                     "--review", str(run / "private/exact-review.json"), "--review-sha256", sha(review),
                     "--mailbox", str(run / "private/mailbox")])


@pytest.mark.parametrize("bundle_point, evidence_point", (
    ("before_observer", None), (None, "before_observer"), ("before_observer", "after_observer"),
))
def test_prepare_refuses_a_failure_point_the_bundle_and_evidence_disagree_on(prepared, bundle_point,
                                                                              evidence_point) -> None:
    run, repo, draft = prepared
    _declare(run, bundle_point, evidence_point)
    with pytest.raises(ValueError, match="w5_qualification_host_prepare_failure_point$"):
        prepare.prepare(draft, repo)
    assert not (run / prepare.BINDING_NAME).exists() and not (run / prepare.FIELDS_NAME).exists()


def _review_keys(tree: ast.AST) -> set[str]:
    keys = set()
    for node in ast.walk(tree):
        key = None
        if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "reviewed"
                and isinstance(node.slice, ast.Constant)):
            key = node.slice.value
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "reviewed"
                and isinstance(node.args[0], ast.Constant)):
            key = node.args[0].value
        if key is not None:
            assert isinstance(key, str)
            keys.add(key)
    return keys


def test_the_emitted_fields_are_exactly_what_the_runner_reads_except_the_verdict() -> None:
    # The runner reads the review itself and through its successor-boundary module (CI175-FIXES1 split).
    sources = tuple(module.__file__ for module in (runner, successor_boundary))
    assert all(source is not None for source in sources)
    keys = set().union(*(_review_keys(ast.parse(Path(source).read_bytes()))
                         for source in sources if source is not None))
    # R7: the two expected fields are emitted (and read) only when the bundle carries them.
    assert keys == prepare.REVIEW_FIELDS | {"verdict"} | set(prepare.EXPECTED_FIELDS)


def _preparation(run: Path) -> dict:
    for name in ("installed", "prior", "pred-proj"):
        (run / name).mkdir()
    for name in ("rank-runtime.json", "grade-runtime.json", "pred.json", "pred-evidence.json", "spent.json"):
        (run / name).write_bytes(b"{}")
    return {"schema": prepare.PREPARATION_SCHEMA, "run_root": str(run), "map_sha256": "f" * 64,
            "installed": "installed", "rank_runtime_receipt": "rank-runtime.json",
            "grade_runtime_receipt": "grade-runtime.json", "prior": "prior", "prior_bundle_sha256": "a" * 64,
            "wheel_source_commit": "1" * 40, "attempt": 8, "spent_projection_evidence": ["spent.json"],
            "predecessor": {"result": "pred.json", "projection_evidence": "pred-evidence.json",
                            "projection": "pred-proj"},
            "outputs": {"guest": "out/guest", "owner": "out/owner", "publisher": "out/publisher",
                        "projection": "out/projection", "evidence": "out/projection.json"}}


def test_the_preparation_draft_builds_every_input_from_this_checkout(tmp_path: Path, monkeypatch) -> None:
    run = tmp_path.resolve()
    (run / "out").mkdir()
    calls: list[tuple] = []

    def builder(name):
        def build(repo, map_raw, *, expected_map_sha256, installed, output, runtime_receipt=None):
            calls.append((name, repo, expected_map_sha256, installed, output, runtime_receipt))
            return {"built": name}
        return build
    for name in ("rank", "grade", "owner", "publisher"):
        monkeypatch.setattr(prepare, f"build_{name}_capsule", builder(name))
    def project(checkout, given):
        calls.append(("projection", checkout, given))
        return {"built": "projection"}

    monkeypatch.setattr(prepare, "project_supervisor_inputs", project)
    report = prepare.prepare_inputs(_preparation(run), source_checkout=run / "checkout")
    assert report == {name: {"built": name} for name in ("rank", "grade", "owner", "publisher", "projection")} | {
        "reproduction_only": True}
    assert [call[0] for call in calls] == ["rank", "grade", "owner", "publisher", "projection"]
    assert {call[1] for call in calls[:4]} == {prepare.SOURCE} and calls[4][1] == run / "checkout"
    assert calls[0][4] == run / "out/guest/rank" and calls[0][5] == b"{}" and calls[2][3] == run / "installed"
    given = calls[4][2]
    assert (given.output, given.evidence, given.attempt, given.spent_projection_evidence) == (
        run / "out/projection", run / "out/projection.json", 8, (run / "spent.json",))
    assert given.failure_point is None


def test_the_preparation_draft_may_name_a_reviewed_failure_point(tmp_path: Path, monkeypatch) -> None:
    run = tmp_path.resolve()
    (run / "out").mkdir()
    seen: list = []
    for name in ("rank", "grade", "owner", "publisher"):
        monkeypatch.setattr(prepare, f"build_{name}_capsule", lambda *a, **k: {})

    def project(checkout, given):
        seen.append(given)
        return {}
    monkeypatch.setattr(prepare, "project_supervisor_inputs", project)
    prepare.prepare_inputs(_preparation(run) | {prepare.FAILURE_POINT_FIELD: "after_observer"})
    assert [(given.failure_point, given.prior_successor_sha256) for given in seen] == [("after_observer", None)]


def test_the_preparation_draft_forwards_a_reviewed_prior_successor(tmp_path: Path, monkeypatch) -> None:
    run = tmp_path.resolve()
    (run / "out").mkdir()
    seen: list = []
    for name in ("rank", "grade", "owner", "publisher"):
        monkeypatch.setattr(prepare, f"build_{name}_capsule", lambda *a, **k: {})

    def project(checkout, given):
        seen.append(given)
        return {}
    monkeypatch.setattr(prepare, "project_supervisor_inputs", project)
    prepare.prepare_inputs(_preparation(run) | {prepare.PRIOR_SUCCESSOR_FIELD: "e" * 64})
    assert [(given.failure_point, given.prior_successor_sha256) for given in seen] == [(None, "e" * 64)]


@pytest.mark.parametrize("change, code", (
    (lambda draft: draft.update(schema="other"), "prepare_draft_fields"),
    (lambda draft: draft.pop("attempt"), "prepare_draft_fields"),
    (lambda draft: draft.update(fixture_control={}), "prepare_draft_fields"),
    (lambda draft: draft.update(interrupt_after_reservation=True), "prepare_draft_fields"),
    (lambda draft: draft.update(run_root="relative"), "prepare_run_root"),
    (lambda draft: draft["outputs"].update(owner="installed"), "prepare_output_owner"),
    (lambda draft: draft["outputs"].update(owner="../owner"), "prepare_output_owner"),
    (lambda draft: draft.update(installed="absent"), "prepare_input_installed"),
    (lambda draft: draft.update(prior="/prior"), "prepare_input_prior"),
))
def test_the_preparation_draft_refuses_before_building(tmp_path: Path, monkeypatch, change, code) -> None:
    run = tmp_path.resolve()
    (run / "out").mkdir()
    draft = _preparation(run)
    change(draft)
    monkeypatch.setattr(prepare, "build_rank_capsule", lambda *a, **k: pytest.fail("built"))
    with pytest.raises(ValueError, match="w5_qualification_host_" + code + "$"):
        prepare.prepare_inputs(draft)
    assert list((run / "out").iterdir()) == []


def test_the_source_checkout_override_is_only_for_preparation(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="w5_qualification_host_prepare_source_checkout$"):
        prepare.main(["--binding-draft", str(tmp_path / "draft.json"), "--source-checkout", str(tmp_path)])
