"""Prove the in-tree qualification runner and mailbox helper keep the reviewed NATIVE7 boundary checks.

Ports the NATIVE7 successor preparation proof (18 predecessor rejections, 5 preflight refusals, call order) to the
binding-driven runner, and proves the adopted host refuses optimized Python and contains no assert statement.
The passed-predecessor kind is owned by w5_native_qualification_host_predecessor.unit.test.py.
"""

import ast
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

import run_w5_generated_qualification as runner
import w5_native_qualification_mailbox as mailbox_helper
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from w5_generated_supervisor_envelope import _QUALIFICATION_MEMBERS
from w5_generated_supervisor_lifecycle import TERMINAL
from w5_native_qualification_attempt import BINDING_SCHEMA, STAGES, Predecessor, enc, sha
from w5_native_qualification_host_replies import publish_stage_reply
from w5_native_qualification_runtime_offer import render_runtime_offer
from w5_native_qualification_stage_frames import _STAGE_FIELDS, make_stage_frame

TOOLS = Path(runner.__file__).resolve().parent
REPO = TOOLS.parent
PRIOR = "RC010-W5-GENERATED-QUALIFICATION-NATIVE6"
REFUSAL = "matched_input:w5_grade_predecessor_plan"
OLD, NEW = ("1" * 40, "2" * 40), ("3" * 40, "4" * 40)
FOUR = ["publication", "activation", "rank", "model"]
PREDECESSOR = {
    "launcher_exit": 2, "phase": PRIOR, "residual_cloe_w5_containers": 0, "sealed_study_executed": False,
    "residual_cloe_networks": 0, "residual_cloe_volumes": 0, "candidate": OLD[0], "tree": OLD[1],
    "stages_approved": FOUR, "refusal": REFUSAL, "preflight_passed": True, "successor_starts_consumed": 1,
    "terminal_receipt_sha256": None, "bundle_sha256": "a" * 64, "grant_sha256": "b" * 64,
}
PROJECTION = {"candidate": NEW[0], "tree": NEW[1], "bundle_sha256": "c" * 64, "draft_grant_sha256": "d" * 64}
EXPECTED = Predecessor(kind="refused", phase=PRIOR, terminal=Path("/unused"), terminal_receipt=None,
                       projection=Path("/unused"), source=OLD, stages_approved=FOUR, refusal=REFUSAL)
ADOPTED = ("run_w5_generated_qualification.py", "w5_native_qualification_mailbox.py",
           "w5_native_qualification_attempt.py", "w5_native_qualification_supervisor.py",
           "w5_generated_supervisor_lifecycle.py", "w5_generated_supervisor_envelope.py",
           "w5_generated_outer_engine.py", "w5_native_qualification_host_replies.py",
           "w5_native_qualification_runtime_offer.py")


def boundary(reviewed=None, projection=None, predecessor=None):
    runner.verify_successor_boundary(reviewed or {"successor_starts": 1}, PROJECTION | (projection or {}),
                                     PREDECESSOR | (predecessor or {}), "a" * 64, "b" * 64, expected=EXPECTED)


def test_the_refused_predecessor_boundary_accepts_one_fresh_successor() -> None:
    boundary()


REJECTIONS: dict[str, tuple[dict, str]] = {
    "successor_starts=2": (dict(reviewed={"successor_starts": 2}), "successor_starts"),
    "predecessor projection as projection": (dict(projection={"candidate": OLD[0], "tree": OLD[1]}), "successor_source"),
    "earlier result as predecessor": (dict(predecessor={"phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE5",
                                                        "stages_approved": FOUR[:3]}), "predecessor_phase"),
    "predecessor on the new candidate": (dict(predecessor={"candidate": NEW[0], "tree": NEW[1]}), "predecessor_source"),
    "predecessor with a terminal receipt": (dict(predecessor={"terminal_receipt_sha256": "0" * 64}),
                                            "predecessor_terminal_receipt"),
    "residual container": (dict(predecessor={"residual_cloe_w5_containers": 1}), "predecessor_residue"),
    "residual network": (dict(predecessor={"residual_cloe_networks": 1}), "predecessor_residue"),
    "residual volume": (dict(predecessor={"residual_cloe_volumes": 1}), "predecessor_residue"),
    "sealed study executed": (dict(predecessor={"sealed_study_executed": True}), "predecessor_residue"),
    "earlier stage list": (dict(predecessor={"stages_approved": FOUR[:3]}), "predecessor_stages"),
    "grade approved too": (dict(predecessor={"stages_approved": FOUR + ["grade"]}), "predecessor_stages"),
    "stages reordered": (dict(predecessor={"stages_approved": ["publication", "rank", "activation", "model"]}),
                         "predecessor_stages"),
    "other refusal": (dict(predecessor={"refusal": "w5_other"}), "predecessor_refusal"),
    "launcher exit 0": (dict(predecessor={"launcher_exit": 0}), "predecessor_passed"),
    "preflight not passed": (dict(predecessor={"preflight_passed": False}), "predecessor_start"),
    "two starts consumed": (dict(predecessor={"successor_starts_consumed": 2}), "predecessor_start"),
    "other predecessor bundle": (dict(predecessor={"bundle_sha256": "0" * 64}), "predecessor_preparation"),
    "earlier phase": (dict(predecessor={"phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE5"}), "predecessor_phase"),
}


@pytest.mark.parametrize("label", list(REJECTIONS))
def test_successor_boundary_rejects_each_recorded_predecessor_fault(label: str) -> None:
    changes, code = REJECTIONS[label]
    with pytest.raises(ValueError, match="matched_input:w5_qualification_host_" + code + "$"):
        boundary(**changes)


def test_the_boundary_census_matches_the_native7_proof_and_reuse_is_refused() -> None:
    assert len(REJECTIONS) == 18
    with pytest.raises(ValueError, match="w5_qualification_host_successor_bundle"):
        boundary(projection={"bundle_sha256": "a" * 64})
    with pytest.raises(ValueError, match="w5_qualification_host_successor_grant"):
        boundary(projection={"draft_grant_sha256": "b" * 64})


def test_a_passed_predecessor_is_refused_with_its_own_code() -> None:
    passed = {"launcher_exit": 0, "outcome": "passed", "stages_approved": FOUR + ["grade"],
              "terminal_receipt_sha256": "e" * 64}
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_passed$"):
        boundary(predecessor=passed)


# The attempt fixture can bind a passed NATIVE7-shaped predecessor; its boundary is proved in the predecessor owner.
SEVEN = "RC010-W5-GENERATED-QUALIFICATION-NATIVE7"
FIVE = list(STAGES)
RECEIPT_NAME = f"evidence/{SEVEN}-TERMINAL.json"
RECEIPT = {"bundle_sha256": "a" * 64, "cleanup_verified": True, "generated_only": True, "schema": TERMINAL,
           "terminal_bytes": 1913, "terminal_sha256": "f" * 64}
INTENT_NAME = f"private/{SEVEN}-INTENT.json"
INTENT_RAW = b'{"generated": "intent"}\n'


def _inputs(root: Path, litter: str) -> dict:
    inputs = {"bundle": root / "proj/bundle.json", "approval": root / "proj/approval"}
    for name in ("owner", "publisher", "guest", "worker", "artifacts"):
        inputs[name] = root / name
        (root / name / "source/tools").mkdir(parents=True)
    inputs["approval"].mkdir(parents=True)
    if litter == "approval-file":
        (inputs["approval"] / "x.json").write_bytes(b"{}")
    elif litter:
        (root / litter).mkdir(parents=True)
    return inputs


def test_preflight_walks_every_input_root(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    report = runner.preflight_input_roots(_inputs(root, ""), root)
    assert report["roots"] == {"bundle_dir": "proj", "owner": "owner", "publisher": "publisher", "guest": "guest",
                               "worker": "worker", "artifacts": "artifacts", "approval": "proj/approval"}
    assert report["approval_empty"] is True and report["forbidden_directories"] == []


@pytest.mark.parametrize("litter, code", (
    ("owner/source/tools/.claude/.cc-writes", "w5_preflight_forbidden_directory"),
    ("publisher/.serena", "w5_preflight_forbidden_directory"), ("guest/.cc-writes", "w5_preflight_forbidden_directory"),
    ("proj/.claude", "w5_preflight_forbidden_directory"), ("approval-file", "w5_preflight_approval_not_empty"),
))
def test_preflight_refuses_tool_litter_and_an_occupied_approval_root(tmp_path: Path, litter: str, code: str) -> None:
    root = tmp_path.resolve()
    with pytest.raises(RuntimeError, match=code):
        runner.preflight_input_roots(_inputs(root, litter), root)


def _attempt(root: Path, kind: str = "refused", published: str | None = None) -> tuple[Path, str]:
    (root / "private").mkdir(mode=0o700)
    (root / "private/mailbox").mkdir(mode=0o700)
    for name in ("proj/approval", "prior-proj", "owner", "publisher", "guest", "prior", "evidence"):
        (root / name).mkdir(parents=True)
    (root / "evidence/predecessor.json").write_bytes(b"{}")
    (root / RECEIPT_NAME).write_bytes(enc(RECEIPT))
    for name in ("prior-proj/bundle.json", "prior-proj/grant-review-draft.json"):
        (root / name).write_bytes(b"{}")
    bundle = canonical_bytes({"mode": "generated-native-qualification", "slots": 72, "candidate_commit": NEW[0],
                              "candidate_tree": NEW[1]})
    (root / "proj/bundle.json").write_bytes(bundle)
    (root / "evidence/projection.json").write_bytes(enc({
        "candidate": NEW[0], "tree": NEW[1],
        "native_start": False, "sealed_inputs_opened": False, "bundle_sha256": sha(bundle),
        "draft_grant_sha256": "d" * 64, "predecessor_terminal_sha256": sha(b"{}"),
        "preparation_identity_sha256": "sha256:" + "9" * 64}))
    prior = {"kind": "refused", "phase": SEVEN, "terminal": "evidence/predecessor.json", "terminal_receipt": None,
             "intent": None, "projection": "prior-proj", "source": list(OLD), "stages_approved": FOUR,
             "refusal": REFUSAL}
    if kind == "passed":
        (root / INTENT_NAME).write_bytes(INTENT_RAW)
        prior |= {"kind": "passed", "terminal_receipt": RECEIPT_NAME, "stages_approved": FIVE, "refusal": None,
                  "intent": INTENT_NAME}
    if published is not None:
        prior["published_commit"] = published
    raw = enc({
        "schema": BINDING_SCHEMA, "phase": "RC010-W5-GENERATED-QUALIFICATION-NATIVE8", "run_root": str(root),
        "mailbox": "private/mailbox", "projection": "proj", "projection_evidence": "evidence/projection.json",
        "inputs": {"owner": "owner", "publisher": "publisher", "guest": "guest", "prior": "prior"},
        "predecessor": prior, "protected_checkouts": [],
    })
    (root / "private/binding.json").write_bytes(raw)
    return root / "private/binding.json", sha(raw)


@pytest.mark.parametrize("named", ("other", None))
def test_the_exact_review_must_name_the_attempt_binding(tmp_path: Path, monkeypatch, named) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root)
    review = canonical_bytes({"verdict": "pass"} | ({} if named is None else {"attempt_binding_sha256": "0" * 64}))
    (root / "private/review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    with pytest.raises(ValueError, match="w5_qualification_host_review_binding$"):
        runner.main(argv)


def _review(root: Path, digest: str, kind: str, **changes) -> bytes:
    projection = runner.load(root / "evidence/projection.json")
    return canonical_bytes({
        "verdict": "pass", "attempt_binding_sha256": digest, "bundle_sha256": projection["bundle_sha256"],
        "grant_sha256": "d" * 64, "predecessor_terminal_sha256": sha(b"{}"),
        "preparation_identity_sha256": projection["preparation_identity_sha256"], "successor_starts": 1,
        "predecessor_intent_sha256": None if kind == "refused" else sha(INTENT_RAW), "host_source_sha256s": {},
        "qualification_failure_point": projection.get("qualification_failure_point")}
        | changes)


@pytest.mark.parametrize("kind, changes", (
    ("refused", {"predecessor_intent_sha256": sha(INTENT_RAW)}), ("passed", {"predecessor_intent_sha256": None}),
    ("passed", {"predecessor_intent_sha256": "0" * 64}), ("refused", {"predecessor_intent_sha256": "absent"}),
))
def test_the_exact_review_must_pin_the_bound_predecessor_intent(tmp_path: Path, monkeypatch, kind, changes) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root, kind)
    review = _review(root, digest, kind, **changes)
    if changes["predecessor_intent_sha256"] == "absent":
        review = canonical_bytes({k: v for k, v in json.loads(review).items() if k != "predecessor_intent_sha256"})
    (root / "private/review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    with pytest.raises(ValueError, match="w5_qualification_host_review_predecessor_intent$"):
        runner.main(argv)


@pytest.mark.parametrize("kind", ("refused", "passed"))
def test_main_hands_the_bound_predecessor_kind_and_receipt_to_the_boundary(tmp_path: Path, monkeypatch, kind) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root, kind)
    review = _review(root, digest, kind)
    (root / "private/review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    seen: dict[str, object] = {}

    def boundary_seen(*args, expected, terminal_receipt=None, intent=None):
        seen.update(predecessor_bundle=args[3], kind=expected.kind, terminal_receipt=terminal_receipt, intent=intent)
        raise LookupError("boundary reached")
    monkeypatch.setattr(runner, "verify_successor_boundary", boundary_seen)
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    with pytest.raises(LookupError, match="boundary reached"):
        runner.main(argv)
    assert seen["kind"] == kind and seen["predecessor_bundle"] == sha(b"{}")
    assert seen["terminal_receipt"] == (None if kind == "refused" else (RECEIPT_NAME, enc(RECEIPT)))
    assert seen["intent"] == (None if kind == "refused" else (INTENT_NAME, INTENT_RAW))


PUBLISHED = "5" * 40


@pytest.mark.parametrize("published, changes", (
    (PUBLISHED, None), (PUBLISHED, {"predecessor_published_commit": None}),
    (PUBLISHED, {"predecessor_published_commit": "6" * 40}), (None, {"predecessor_published_commit": PUBLISHED}),
))
def test_the_exact_review_must_name_the_bound_published_commit(tmp_path: Path, monkeypatch, published,
                                                               changes) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root, "passed", published)
    review = _review(root, digest, "passed", **(changes or {}))
    (root / "private/review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    monkeypatch.setattr(runner, "verify_successor_boundary", lambda *a, **k: pytest.fail("boundary reached"))
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    with pytest.raises(ValueError, match="w5_qualification_host_review_predecessor_published$"):
        runner.main(argv)


@pytest.mark.parametrize("published", (None, PUBLISHED))
def test_main_checks_ancestry_from_the_proven_predecessor_commit(tmp_path: Path, monkeypatch, published) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root, "passed", published)
    review = _review(root, digest, "passed",
                     **({} if published is None else {"predecessor_published_commit": published}))
    (root / "private/review.json").write_bytes(review)
    seen: dict[str, object] = {}
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    monkeypatch.setattr(runner, "verify_successor_boundary", lambda *a, **k: None)
    monkeypatch.setattr(runner, "verify_host_sources", lambda host: {})

    def fake_git(root, *args):
        if args[0] == "show":
            return f"{NEW[0]} {NEW[1]}\n".encode()
        seen["git"] = args
        raise LookupError("ancestry reached")
    monkeypatch.setattr(runner, "git", fake_git)
    if published is not None:
        def proven(source, predecessor, head):
            seen["proven"] = (source, predecessor.source, predecessor.published_commit, head)
            return "7" * 40
        monkeypatch.setattr(runner, "predecessor_ancestor", proven)
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    with pytest.raises(LookupError, match="ancestry reached"):
        runner.main(argv)
    if published is None:
        assert seen == {"git": ("merge-base", "--is-ancestor", OLD[0], NEW[0])}
    else:
        assert seen == {"git": ("merge-base", "--is-ancestor", "7" * 40, NEW[0]),
                        "proven": (runner.SOURCE, OLD, PUBLISHED, NEW[0])}


@pytest.mark.parametrize("bundle_point, projection_point, refused", (
    ("before_observer", None, True), (None, "after_observer", True), ("before_observer", "after_observer", True),
    ("after_observer", "after_observer", False), (None, None, False),
))
def test_main_refuses_a_bundle_failure_point_that_differs_from_the_projection(
        tmp_path: Path, monkeypatch, bundle_point, projection_point, refused) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root)
    bundle = canonical_bytes({"preparation_identity_sha256": "sha256:" + "9" * 64}
                             | ({} if bundle_point is None else {"qualification_failure_point": bundle_point}))
    (root / "proj/bundle.json").write_bytes(bundle)
    (root / "proj/grant-review-draft.json").write_bytes(b"{}")
    projection = runner.load(root / "evidence/projection.json") | {"bundle_sha256": sha(bundle),
                                                                  "draft_grant_sha256": sha(b"{}")}
    if projection_point is not None:
        projection["qualification_failure_point"] = projection_point
    (root / "evidence/projection.json").write_bytes(enc(projection))
    review = _review(root, digest, "refused", grant_sha256=sha(b"{}"))
    (root / "private/review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    monkeypatch.setattr(runner, "verify_successor_boundary", lambda *a, **k: None)
    monkeypatch.setattr(runner, "verify_host_sources", lambda host: {})
    monkeypatch.setattr(runner, "git", lambda root, *args: f"{NEW[0]} {NEW[1]}\n".encode() if args[0] == "show"
                        else b"")
    monkeypatch.setattr(runner, "input_roots", lambda binding: {
        "bundle": root / "proj/bundle.json", "grant": root / "proj/grant-review-draft.json",
        "approval": root / "proj/approval"})
    monkeypatch.setattr(runner, "preflight_input_roots", lambda inputs, run_root: {})
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    if refused:
        with pytest.raises(ValueError, match="w5_qualification_host_input_failure_point$"):
            runner.main(argv)
    else:
        # A matching point passes the check and reaches the startup input pin, which these inputs omit.
        with pytest.raises(KeyError, match="^'startup'$"):
            runner.main(argv)


def test_main_keeps_the_reviewed_order_before_the_supervisor_starts() -> None:
    source = inspect.getsource(runner.main)
    needles = ("read_attempt_binding(", "protect(binding, SOURCE)", '"review_binding"', '"review_predecessor_intent"',
               '"review_predecessor_published"', "verify_successor_boundary(",
               "verify_host_sources(host)", '"mailbox_not_empty"', '"candidate_source"',
               "predecessor_ancestor(SOURCE, binding.predecessor, head)", '"approval_not_empty"',
               'print(json.dumps({"preflight"', "        preflight_input_roots(inputs, R)",
               "verify_loaded_sources(SOURCE, pins=pins)", "terminal = run_owned_qualification_supervisor(",
               "write_result(R, PHASE, terminal")
    positions = [source.index(needle) for needle in needles]
    assert positions == sorted(positions)
    assert source.index('"review_predecessor_published"') < source.index('"review_failure_point"') < source.index(
        "verify_successor_boundary(")
    assert source.index('"input_preparation_identity"') < source.index('"input_failure_point"') < source.index(
        "terminal = run_owned_qualification_supervisor(")
    # The census is checked again after the supervisor returns, before any result record is written.
    final = source.rindex("verify_loaded_sources(SOURCE, pins=pins)")
    assert source.index("        protect(binding, SOURCE)") < final < source.index("write_result(R, PHASE, terminal")
    assert "pins = verify_host_sources(host)" in source
    # Each approval is recorded only once the reply is published; the driver and owner both get the bundle's point.
    assert source.count("approved.append(") == 2 and source.count("failure_point=failure_point") == 3


def test_main_binds_each_checked_value_exactly_once() -> None:
    # CLOE-RC010-W5-RUNNER-PINS1: a later loop rebinding pins handed the role pins to the loaded-source checks.
    main = ast.parse(inspect.getsource(runner.main)).body[0]
    nested = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp,
              ast.GeneratorExp)
    bound: dict[str, int] = {}

    def visit(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, nested):
                continue
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                bound[child.id] = bound.get(child.id, 0) + 1
            visit(child)
    visit(main)
    assert {"pins", "head", "tree", "bundle", "bundle_sha", "grant_sha", "inputs", "mailbox", "projection"} <= set(bound)
    assert {name: count for name, count in bound.items() if count != 1} == {}


HOST_REFUSAL = "matched_input:w5_qualification_host_loaded_source_unpinned:" + runner.RUNNER


def _startable(root: Path, monkeypatch, events: list) -> dict:
    """A refused-predecessor attempt whose inputs agree, with every host seam before the supervisor faked."""
    from types import SimpleNamespace

    binding, digest = _attempt(root)
    (root / "proj/startup.py").write_bytes(b"# generated startup\n")
    grant = b'{"generated": "grant"}\n'
    (root / "proj/grant-review-draft.json").write_bytes(grant)
    for name in ("owner", "publisher"):
        (root / name / "source-manifest.json").write_bytes(f'{{"{name}": true}}\n'.encode())
    for name in ("worker", "artifacts"):
        (root / "prior" / name).mkdir()
    (root / "prior" / runner.WHEEL).write_bytes(b"generated wheel")
    roles = {}
    for role in ("rank", "grade"):
        controls = root / "guest" / role / "controls"
        controls.mkdir(parents=True)
        (controls / "role-source-manifest.json").write_bytes(f'{{"source": "{role}"}}\n'.encode())
        (controls / "role-runtime.json").write_bytes(f'{{"runtime": "{role}"}}\n'.encode())
        roles[role] = {"source_manifest_sha256": sha((controls / "role-source-manifest.json").read_bytes()),
                       "runtime_receipt_sha256": sha((controls / "role-runtime.json").read_bytes())}
    (root / "guest/rank/controls/rank-auxiliary.json").write_bytes(b'{"auxiliary": true}\n')
    bundle = canonical_bytes({
        "preparation_identity_sha256": "sha256:" + "9" * 64, "supervisor_image": "sha256:" + "e" * 64,
        "supervisor_startup_sha256": sha((root / "proj/startup.py").read_bytes()),
        "owner_source_sha256": sha((root / "owner/source-manifest.json").read_bytes()),
        "publisher_source_sha256": sha((root / "publisher/source-manifest.json").read_bytes()),
        "release_wheel_sha256": sha((root / "prior" / runner.WHEEL).read_bytes()), "roles": roles,
        "rank_auxiliary_sha256": sha((root / "guest/rank/controls/rank-auxiliary.json").read_bytes())})
    (root / "proj/bundle.json").write_bytes(bundle)
    projection = runner.load(root / "evidence/projection.json") | {
        "bundle_sha256": sha(bundle), "draft_grant_sha256": sha(grant),
        "owner_plan_sha256": "sha256:" + "a" * 64, "cohort_sha256": "sha256:" + "b" * 64}
    (root / "evidence/projection.json").write_bytes(enc(projection))
    review = _review(root, digest, "refused", grant_sha256=sha(grant), host_source_sha256s={
        name: sha((runner.SOURCE / name).read_bytes()) for name in runner.HOST_SOURCES})
    (root / "private/review.json").write_bytes(review)

    host_pins = {runner.RUNNER: "0" * 64}
    bound: dict[str, object] = {}

    def fake_git(source, *args):
        if args == ("show", "-s", "--format=%H %T"):
            return f"{NEW[0]} {NEW[1]}\n".encode()
        if len(args) == 2 and args[0] == "show" and args[1].startswith("HEAD:"):
            return (runner.SOURCE / args[1].removeprefix("HEAD:")).read_bytes()
        if args[:2] == ("merge-base", "--is-ancestor"):
            return b""
        pytest.fail(f"unexpected git call {args}")

    def loaded(source, *, pins):
        events.append(("verify", pins))
        if pins is not host_pins:
            raise ValueError(HOST_REFUSAL)

    monkeypatch.setattr(runner, "protect", lambda binding, source: events.append("protect"))
    monkeypatch.setattr(runner, "verify_successor_boundary", lambda *a, **k: None)
    monkeypatch.setattr(runner, "git", fake_git)
    monkeypatch.setattr(runner, "host_module_file", lambda name: runner.SOURCE / name)
    monkeypatch.setattr(runner, "read_host_closure", lambda source: host_pins)
    monkeypatch.setattr(runner, "verify_loaded_sources", loaded)
    monkeypatch.setattr(runner, "shutil", SimpleNamespace(
        which=lambda name: "/usr/local/bin/docker" if name == "docker" else None))
    engine, driver = object(), object()

    def bind_engine(path):
        bound["docker"] = path
        return engine

    def bind_driver(**kwargs):
        bound["driver"] = kwargs
        return driver
    monkeypatch.setattr(runner, "bind_qualification_outer_engine", bind_engine)
    monkeypatch.setattr(runner, "bind_host_stage_driver", bind_driver)
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    return {"argv": argv, "binding": binding, "digest": digest, "pins": host_pins, "bound": bound, "engine": engine,
            "driver": driver, "bundle_sha": sha(bundle), "grant_sha": sha(grant), "projection": projection}


def _supervised(events: list, calls: dict, result=None):
    def supervisor(**kwargs):
        calls.update(kwargs)
        events.append("supervisor")
        if result is None:
            raise LookupError("supervisor reached")
        return result
    return supervisor


def test_main_hands_the_host_pins_to_both_pre_start_loaded_source_checks(tmp_path: Path, monkeypatch) -> None:
    from w5_native_qualification_attempt import read_attempt_binding

    root = tmp_path.resolve()
    events: list = []
    calls: dict = {}
    started = _startable(root, monkeypatch, events)
    monkeypatch.setattr(runner, "run_owned_qualification_supervisor", _supervised(events, calls))
    before = _written(root)
    with pytest.raises(LookupError, match="supervisor reached"):
        runner.main(started["argv"])
    assert [event if type(event) is str else event[0] for event in events] == [
        "protect", "verify", "verify", "supervisor", "protect"]
    assert all(event[1] is started["pins"] for event in events if type(event) is tuple)
    binding = read_attempt_binding(started["binding"], started["digest"])
    projection = started["projection"]
    assert calls["root"] == root and calls["inputs"] == runner.input_roots(binding)
    assert calls["image"] == "sha256:" + "e" * 64 and calls["source"] == NEW
    assert (calls["bundle_sha256"], calls["grant_sha256"]) == (started["bundle_sha"], started["grant_sha"])
    assert (calls["owner_plan"], calls["cohort"]) == (projection["owner_plan_sha256"], projection["cohort_sha256"])
    assert calls["failure_point"] is None and calls["timeout"] == 1200 and calls["name"].startswith("cloe-w5-supervisor-")
    assert calls["engine"] is started["engine"] and calls["finish"] is started["driver"]
    assert callable(calls["reserve_start"]) and callable(calls["approve"])
    assert started["bound"]["docker"] == Path("/usr/local/bin/docker")
    driver = started["bound"]["driver"]
    assert (driver["bundle_sha256"], driver["grant_sha256"], driver["failure_point"]) == (
        started["bundle_sha"], started["grant_sha"], None)
    # Nothing in the run root was written; the fake supervisor never calls reserve_start, so the
    # missing intent record only restates that the fake stopped before reservation.
    assert _written(root) == before and not (root / f"private/{PHASE8}-INTENT.json").exists()


def test_main_hands_the_host_pins_to_the_post_run_loaded_source_check(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path.resolve()
    events: list = []
    calls: dict = {}
    started = _startable(root, monkeypatch, events)
    monkeypatch.setattr(runner, "run_owned_qualification_supervisor", _supervised(events, calls, PASSED_TERMINAL))
    monkeypatch.setattr(runner, "write_result", lambda run_root, phase, terminal, *, failure_point, approved:
                        events.append(("write", run_root, phase, terminal, failure_point, approved)))
    runner.main(started["argv"])
    assert [event if type(event) is str else event[0] for event in events] == [
        "protect", "verify", "verify", "supervisor", "protect", "verify", "write"]
    verified = [event for event in events if type(event) is tuple and event[0] == "verify"]
    assert len(verified) == 3 and all(event[1] is started["pins"] for event in verified)
    assert events[-1] == ("write", root, PHASE8, PASSED_TERMINAL, None, [])


def test_input_roots_render_exactly_the_qualification_supervisor_members(tmp_path: Path) -> None:
    from w5_native_qualification_attempt import read_attempt_binding

    binding = read_attempt_binding(*_attempt(tmp_path.resolve()))
    inputs = runner.input_roots(binding)
    assert set(inputs) == set(_QUALIFICATION_MEMBERS)
    assert inputs["wheel"] == binding.inputs["prior"] / runner.WHEEL
    assert inputs["approval"] == binding.projection / "approval"


def test_host_source_census_and_pins_are_exact() -> None:
    assert {name.removeprefix("tools/") for name in runner.HOST_SOURCES} >= {
        "run_w5_generated_qualification.py", "w5_native_qualification_supervisor.py",
        "w5_native_qualification_attempt.py", "w5_native_qualification_live_stages.py"}
    assert all((REPO / name).is_file() for name in runner.HOST_SOURCES) and len(runner.HOST_SOURCES) == 12
    assert runner.HOST_CLOSURE in runner.HOST_SOURCES
    assert runner.host_module_file(runner.HOST_CLOSURE, {}) == runner.SOURCE / runner.HOST_CLOSURE
    with pytest.raises(ValueError, match="w5_qualification_host_host_source_census"):
        runner.verify_host_sources({name: "0" * 64 for name in sorted(runner.HOST_SOURCES)[1:]})
    first = sorted(runner.HOST_SOURCES)[0]
    with pytest.raises(ValueError, match="host_source_digest:" + first):
        runner.verify_host_sources(dict.fromkeys(runner.HOST_SOURCES, "0" * 64))


def test_the_runner_may_be_main_but_never_also_imported_by_name() -> None:
    main = type(sys)("__main__")
    main.__file__ = str(runner.SOURCE / runner.RUNNER)
    assert runner.host_module_file(runner.RUNNER, {"__main__": main}) == runner.SOURCE / runner.RUNNER
    with pytest.raises(ValueError, match="host_runner_imported_twice"):
        runner.host_module_file(runner.RUNNER, {"__main__": main, "run_w5_generated_qualification": runner})
    with pytest.raises(ValueError, match="host_module_missing:w5_native_qualification_pin"):
        runner.host_module_file("tools/w5_native_qualification_pin.py", {})


@pytest.mark.parametrize("module", ("run_w5_generated_qualification", "w5_native_qualification_mailbox",
                                    "w5_native_qualification_attempt"))
@pytest.mark.parametrize("flag", ("-O", "-OO", "PYTHONOPTIMIZE=1"))
def test_entry_modules_refuse_optimized_python_at_import(tmp_path: Path, module: str, flag: str) -> None:
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONOPTIMIZE"} | {
        "PYTHONPATH": os.pathsep.join(str(REPO / root) for root in ("tools", "src/main/python",
                                                                     "src/test/support/python")),
        "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": str(tmp_path)}
    options = []
    if flag.startswith("-"):
        options.append(flag)
    else:
        environment["PYTHONOPTIMIZE"] = "1"
    result = subprocess.run([sys.executable, *options, "-c", f"import {module}"], env=environment, cwd=tmp_path,
                            capture_output=True, check=False, timeout=60)
    assert result.returncode == 1
    assert result.stderr.rstrip().endswith(b"RuntimeError: generated qualification requires non-optimized Python")


@pytest.mark.parametrize("name", ADOPTED)
def test_adopted_host_modules_contain_no_assert_statement(name: str) -> None:
    tree = ast.parse((TOOLS / name).read_bytes())
    assert not [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]


@pytest.mark.parametrize("name", ADOPTED[:3])
def test_entry_module_guard_precedes_every_other_import(name: str) -> None:
    body = ast.parse((TOOLS / name).read_bytes()).body
    assert isinstance(body[1], ast.Import) and [alias.name for alias in body[1].names] == ["sys"]
    assert isinstance(body[2], ast.If) and ast.unparse(body[2].test) == "not __debug__ or sys.flags.optimize"
    assert isinstance(body[2].body[0], ast.Raise)


def test_mailbox_helper_publishes_one_exact_stage_reply(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root)
    box = root / "private/mailbox"
    publication = b'{"generated":"publication"}'
    pin = digest_bytes(publication)
    frame = make_stage_frame("activation", publication_sha256=pin, previous_sha256=pin,
                             observed=dict.fromkeys(_STAGE_FIELDS["activation"], pin))
    (box / "publication-observation.json").write_bytes(publication)
    (box / "activation-observation.json").write_bytes(frame)
    checks: list[list[str]] = []
    monkeypatch.setattr(mailbox_helper, "read_host_closure", lambda source: {"tools/host.py": "0" * 64})
    monkeypatch.setattr(mailbox_helper, "verify_loaded_sources", lambda source, pins: checks.append(sorted(pins)))
    monkeypatch.setattr(mailbox_helper, "git", lambda *args: f"{NEW[0]} {NEW[1]}\n".encode())
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--mailbox", str(box), "--stage", "activation",
            "--expected-observation", digest_bytes(frame)]
    with pytest.raises(ValueError, match="w5_qualification_host_mailbox_stage_review"):
        mailbox_helper.main(argv + ["--review-result", str(root / "private/x")])
    checks.clear()
    mailbox_helper.main(argv)
    assert checks == [["tools/host.py"], ["tools/host.py"]]
    assert (box / "activation-selection.json").read_bytes() == canonical_bytes({
        "schema": "cloe-w5-native-qualification-stage-reply-v1", "stage": "activation",
        "request_sha256": digest_bytes(frame), "approved": True})
    outside = root / "outside"
    outside.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="w5_qualification_host_mailbox_path"):
        mailbox_helper.main(argv[:4] + ["--mailbox", str(outside)] + argv[6:])
    unbound = root / "private/other-mailbox"
    unbound.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="w5_qualification_host_mailbox_binding$"):
        mailbox_helper.main(argv[:4] + ["--mailbox", str(unbound)] + argv[6:])
    monkeypatch.setattr(mailbox_helper, "git", lambda *args: f"{OLD[0]} {OLD[1]}\n".encode())
    with pytest.raises(ValueError, match="w5_qualification_host_mailbox_candidate$"):
        mailbox_helper.main(argv)


def test_runtime_offer_and_stage_reply_refuse_out_of_scope_requests(tmp_path: Path) -> None:
    bundle = {"candidate_commit": NEW[0], "candidate_tree": NEW[1], "cohort_sha256": "sha256:" + "c" * 64}
    for scope, protocol in (({"cohort_sha256": "sha256:" + "d" * 64}, "sha256:" + "e" * 64),
                            ({"cohort_sha256": bundle["cohort_sha256"]}, "e" * 64)):
        with pytest.raises(ValueError, match="w5_qualification_offer_scope"):
            render_runtime_offer(b"{}", bundle=bundle, scope=scope, role_bootstrap=b"", protocol=protocol)
    with pytest.raises(ValueError, match="w5_qualification_host_stage"):
        publish_stage_reply(tmp_path.resolve(), "retire", {"stage": "retire"}, review=b"{}")


# CLOE-RC010-W5-FAILPOINT-TERMINAL1: the review names the reviewed point; the runner records exactly one result.
@pytest.mark.parametrize("changes", ({"qualification_failure_point": "before_observer"}, "absent"))
def test_the_exact_review_must_name_the_projected_failure_point(tmp_path: Path, monkeypatch, changes) -> None:
    root = tmp_path.resolve()
    binding, digest = _attempt(root, "passed")
    review = _review(root, digest, "passed", **({} if changes == "absent" else changes))
    if changes == "absent":
        review = canonical_bytes({k: v for k, v in json.loads(review).items() if k != "qualification_failure_point"})
    (root / "private/review.json").write_bytes(review)
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    monkeypatch.setattr(runner, "verify_successor_boundary", lambda *a, **k: pytest.fail("boundary reached"))
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    with pytest.raises(ValueError, match="w5_qualification_host_review_failure_point$"):
        runner.main(argv)


def _failure_terminal(point: str = "before_observer") -> dict:
    from w5_native_qualification_stage_frames import (
        FAILURE_REFUSALS, failure_terminal_line, read_failure_terminal,
    )
    record = canonical_bytes({
        "schema": "cloe-w5-heldout-qualification-failure-v1", "point": point, "refusal": FAILURE_REFUSALS[point],
        "reservation_sha256": "1" * 64, "terminal_sha256": "2" * 64,
        "scope": {"catalog_absent": True, "observer_absent": True, "observer_was_login": point == "after_observer",
                  "logins_absent": True}})
    terminal = read_failure_terminal(failure_terminal_line(record, bundle_sha256="c" * 64, failure_point=point),
                                     bundle_sha256="c" * 64)
    assert terminal is not None
    return terminal


PASSED_TERMINAL = {"schema": TERMINAL, "bundle_sha256": "c" * 64, "terminal_sha256": "f" * 64, "terminal_bytes": 9}
PHASE8 = "RC010-W5-GENERATED-QUALIFICATION-NATIVE8"


def _written(root: Path) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())


@pytest.mark.parametrize("point, approved", (("before_observer", list(STAGES[:3])), ("after_observer", list(STAGES[:4]))))
def test_a_qualified_failure_writes_only_its_failure_qualified_record(tmp_path: Path, capsys, point: str,
                                                                      approved: list) -> None:
    from w5_native_qualification_attempt import FAILURE_QUALIFIED_SCHEMA, verify_failure_qualified_record

    root = tmp_path.resolve()
    terminal = _failure_terminal(point)
    runner.write_result(root, PHASE8, terminal, failure_point=point, approved=approved)
    assert _written(root) == [f"evidence/{PHASE8}-FAILURE-QUALIFIED.json"]
    raw = (root / f"evidence/{PHASE8}-FAILURE-QUALIFIED.json").read_bytes()
    assert raw == enc({
        "schema": FAILURE_QUALIFIED_SCHEMA, "bundle_sha256": "c" * 64, "failure_point": point,
        "stages_approved": approved, "failure_record": terminal["failure_record"],
        "failure_record_sha256": terminal["failure_record_sha256"],
        "failure_record_bytes": terminal["failure_record_bytes"], "cleanup_verified": True, "generated_only": True})
    verify_failure_qualified_record(raw, {"bundle_sha256": "c" * 64, "failure_point": point,
                                          "failure_record_sha256": terminal["failure_record_sha256"]})
    assert json.loads(capsys.readouterr().out) == {"failure_qualified": point, "stages_approved": approved}


WRITE_REFUSALS = {
    "declared point, ordinary terminal": (PASSED_TERMINAL, "before_observer", list(STAGES[:3]), "failure_terminal"),
    "declared point, other point": (_failure_terminal("after_observer"), "before_observer", list(STAGES[:3]),
                                    "failure_terminal"),
    "declared point, model approved too": (_failure_terminal(), "before_observer", list(STAGES[:4]),
                                           "failure_terminal"),
    "declared point, rank missing": (_failure_terminal(), "before_observer", list(STAGES[:2]), "failure_terminal"),
    "declared point, all five": (_failure_terminal("after_observer"), "after_observer", list(STAGES),
                                 "failure_terminal"),
    "undeclared failure terminal": (_failure_terminal(), None, list(STAGES[:3]), "terminal_stages"),
    "undeclared failure terminal, all five": (_failure_terminal(), None, list(STAGES), "terminal_stages"),
    "terminal after four approvals": (PASSED_TERMINAL, None, list(STAGES[:4]), "terminal_stages"),
    "terminal without publication": (PASSED_TERMINAL, None, list(STAGES[1:]), "terminal_stages"),
}


@pytest.mark.parametrize("label", list(WRITE_REFUSALS))
def test_any_other_result_is_refused_without_writing(tmp_path: Path, label: str) -> None:
    terminal, point, approved, code = WRITE_REFUSALS[label]
    root = tmp_path.resolve()
    with pytest.raises(ValueError, match="w5_qualification_host_" + code + "$"):
        runner.write_result(root, PHASE8, terminal, failure_point=point, approved=approved)
    assert _written(root) == []


def test_a_terminal_is_written_only_after_all_five_approvals(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    runner.write_result(root, PHASE8, PASSED_TERMINAL, failure_point=None, approved=list(STAGES))
    assert _written(root) == [f"evidence/{PHASE8}-TERMINAL.json"]
    assert (root / f"evidence/{PHASE8}-TERMINAL.json").read_bytes() == enc(
        PASSED_TERMINAL | {"cleanup_verified": True, "generated_only": True})


@pytest.mark.parametrize("point", (None, "before_observer"))
def test_a_refusal_is_still_recorded_and_exits_two(tmp_path: Path, point) -> None:
    root = tmp_path.resolve()
    refusal = {"schema": runner.REFUSAL_RESULT, "reason": REFUSAL, "exit_status": 2}
    with pytest.raises(SystemExit) as raised:
        runner.write_result(root, PHASE8, refusal, failure_point=point, approved=list(STAGES[:2]))
    assert raised.value.code == 2 and _written(root) == [f"evidence/{PHASE8}-REFUSAL.json"]
    assert (root / f"evidence/{PHASE8}-REFUSAL.json").read_bytes() == enc(refusal | {"generated_only": True})
