"""Prove the in-tree preparation entry point emits exactly the binding and exact-review fields the runner reads."""

import ast
import json
import subprocess
from pathlib import Path

import pytest

import run_w5_generated_qualification as runner
import w5_native_qualification_prepare as prepare
from retrieval_supplement_primitives import canonical_bytes
from w5_native_qualification_attempt import BINDING_SCHEMA, STAGES, enc, read_attempt_binding, sha

OLD = ("1" * 40, "2" * 40)
RECEIPT = "evidence/RC010-W5-GENERATED-QUALIFICATION-NATIVE7-TERMINAL.json"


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
                        "terminal": "evidence/predecessor.json", "terminal_receipt": RECEIPT, "projection": "prior-proj",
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

    def boundary(reviewed, *args, expected, terminal_receipt=None):
        seen.update(starts=reviewed["successor_starts"], kind=expected.kind, receipt=terminal_receipt[0])
        raise LookupError("boundary reached")
    monkeypatch.setattr(runner, "verify_successor_boundary", boundary)
    with pytest.raises(LookupError, match="boundary reached"):
        runner.main(["--binding", str(run / prepare.BINDING_NAME), "--binding-sha256", report["attempt_binding_sha256"],
                     "--review", str(run / "private/exact-review.json"), "--review-sha256", sha(review),
                     "--mailbox", str(run / "private/mailbox")])
    assert seen == {"starts": 1, "kind": "passed", "receipt": RECEIPT}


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
    keys = _review_keys(ast.parse(Path(runner.__file__).read_bytes()))
    assert keys == prepare.REVIEW_FIELDS | {"verdict"}
