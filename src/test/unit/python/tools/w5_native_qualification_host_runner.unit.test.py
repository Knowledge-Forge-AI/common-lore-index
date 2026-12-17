"""Prove the in-tree qualification runner keeps the reviewed NATIVE7 boundary checks, review binding and order.

Ports the NATIVE7 successor preparation proof (18 predecessor rejections, 5 preflight refusals, call order) to the
binding-driven runner. The passed-predecessor kind is owned by w5_native_qualification_host_predecessor.unit.test.py;
the host pins, optimized-Python refusal and mailbox helper by w5_native_qualification_host_pins.unit.test.py; the
result records by w5_native_qualification_host_results.unit.test.py.
"""

import ast
import inspect
import json
from pathlib import Path

import pytest

from common_lore_index_test_support.w5_native_qualification_host_cases import (
    INTENT_NAME, INTENT_RAW, NEW, OLD, PRIOR, RECEIPT, RECEIPT_NAME, REFUSAL,
    review_bytes as _review, write_attempt as _attempt,
)
import run_w5_generated_qualification as runner
from retrieval_supplement_primitives import canonical_bytes
from w5_generated_supervisor_envelope import _QUALIFICATION_MEMBERS, RANK_EVIDENCE
from w5_native_qualification_attempt import Predecessor, enc, sha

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



def _inputs(root: Path, litter: str) -> dict:
    inputs = {"bundle": root / "proj/bundle.json", "approval": root / "proj/approval",
              "rank-evidence": root / "proj/rank-evidence"}
    for name in ("owner", "publisher", "guest", "worker", "artifacts"):
        inputs[name] = root / name
        (root / name / "source/tools").mkdir(parents=True)
    inputs["approval"].mkdir(parents=True)
    inputs["rank-evidence"].mkdir(mode=0o700)
    if litter == "approval-file":
        (inputs["approval"] / "x.json").write_bytes(b"{}")
    elif litter == "rank-evidence-file":
        (inputs["rank-evidence"] / "evidence-manifest.json").write_bytes(b"{}")
    elif litter:
        (root / litter).mkdir(parents=True)
    return inputs


def test_preflight_walks_every_input_root(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    report = runner.preflight_input_roots(_inputs(root, ""), root)
    assert report["roots"] == {"bundle_dir": "proj", "owner": "owner", "publisher": "publisher", "guest": "guest",
                               "worker": "worker", "artifacts": "artifacts", "approval": "proj/approval",
                               "rank-evidence": "proj/rank-evidence"}
    assert report["approval_empty"] is True and report["forbidden_directories"] == []
    assert report["rank_evidence_empty"] is True


@pytest.mark.parametrize("litter, code", (
    ("owner/source/tools/.claude/.cc-writes", "w5_preflight_forbidden_directory"),
    ("publisher/.serena", "w5_preflight_forbidden_directory"), ("guest/.cc-writes", "w5_preflight_forbidden_directory"),
    ("proj/.claude", "w5_preflight_forbidden_directory"), ("approval-file", "w5_preflight_approval_not_empty"),
    ("rank-evidence-file", "w5_preflight_rank_evidence_not_empty"),
))
def test_preflight_refuses_tool_litter_and_an_occupied_approval_root(tmp_path: Path, litter: str, code: str) -> None:
    root = tmp_path.resolve()
    with pytest.raises(RuntimeError, match=code):
        runner.preflight_input_roots(_inputs(root, litter), root)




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
    (root / "proj/rank-evidence").mkdir(mode=0o700)
    monkeypatch.setattr(runner, "input_roots", lambda binding: {
        "bundle": root / "proj/bundle.json", "grant": root / "proj/grant-review-draft.json",
        "approval": root / "proj/approval", "rank-evidence": root / "proj/rank-evidence"})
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
               '"rank_evidence_not_empty"', 'print(json.dumps({"preflight"', "        preflight_input_roots(inputs, R)",
               "verify_loaded_sources(SOURCE, pins=pins)", "terminal = run_owned_qualification_supervisor(",
               "read_persisted_rank_evidence(", "write_result(R, PHASE, terminal")
    positions = [source.index(needle) for needle in needles]
    assert positions == sorted(positions)
    assert source.index('"review_predecessor_published"') < source.index('"review_failure_point"') < source.index(
        "verify_successor_boundary(")
    assert source.index('"input_preparation_identity"') < source.index('"input_failure_point"') < source.index(
        "terminal = run_owned_qualification_supervisor(")
    # The census is checked again after the supervisor returns, before any result record is written.
    final = source.rindex("verify_loaded_sources(SOURCE, pins=pins)")
    assert source.index("        protect(binding, SOURCE)") < final < source.index("read_persisted_rank_evidence(") \
        < source.index("write_result(R, PHASE, terminal")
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



def test_input_roots_render_exactly_the_qualification_supervisor_members(tmp_path: Path) -> None:
    from w5_native_qualification_attempt import read_attempt_binding

    binding = read_attempt_binding(*_attempt(tmp_path.resolve()))
    inputs = runner.input_roots(binding)
    assert set(inputs) == set(_QUALIFICATION_MEMBERS) | {RANK_EVIDENCE}
    assert inputs["wheel"] == binding.inputs["prior"] / runner.WHEEL
    assert inputs["approval"] == binding.projection / "approval"
    assert inputs[RANK_EVIDENCE] == binding.projection / RANK_EVIDENCE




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
