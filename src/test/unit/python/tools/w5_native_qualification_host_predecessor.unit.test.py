"""Prove the successor boundary accepts exactly one reviewed predecessor kind and refuses every ambiguous record.

The refused kind keeps the NATIVE7 checks (owned by w5_native_qualification_host_runner.unit.test.py) and now also
refuses a record missing a refused field or carrying any passed marker. The passed kind mirrors the NATIVE7 RESULT and
TERMINAL key shapes; its digests are synthetic. Its INTENT is the runner's own encoding (``intent_record``) of the
result's candidate, tree, bundle, grant, exact review and preparation identity.

An identity-rewritten predecessor (a binding naming ``published_commit``) is proven over a temporary Git repository:
the recorded commit stays off HEAD's history and a distinct published commit carries the same tree.

The failure-qualified kind (FAILPOINT-TERMINAL1) binds a runner-written FAILURE-QUALIFIED record and never satisfies a
passed or refused predecessor, nor the operational caller.
"""

from collections.abc import Callable
import dataclasses
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

import run_w5_generated_qualification as runner
from w5_generated_supervisor_lifecycle import TERMINAL
from w5_native_qualification_attempt import (
    FAILURE_STAGES, INTENT_FIELDS, STAGES, Predecessor, enc, failure_qualified_record, intent_record,
    predecessor_ancestor, sha,
)

PRIOR = "RC010-W5-GENERATED-QUALIFICATION-NATIVE6"
REFUSAL = "matched_input:w5_grade_predecessor_plan"
OLD = ("1" * 40, "2" * 40)
NEW = ("3" * 40, "4" * 40)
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


def boundary(predecessor=None):
    runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, PREDECESSOR | (predecessor or {}),
                                     "a" * 64, "b" * 64, expected=EXPECTED)


@pytest.mark.parametrize("marker", sorted(runner.PASSED_MARKERS))
def test_a_refused_record_carrying_any_passed_marker_is_ambiguous(marker: str) -> None:
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_ambiguous$"):
        boundary(predecessor={marker: True})


def test_a_refused_record_must_carry_every_refused_field_and_no_receipt() -> None:
    for name in sorted(runner.REFUSED_RESULT_FIELDS):
        record = {key: value for key, value in PREDECESSOR.items() if key != name}
        with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
            runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, record, "a" * 64, "b" * 64,
                                             expected=EXPECTED)
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, PREDECESSOR, "a" * 64, "b" * 64,
                                         expected=EXPECTED, terminal_receipt=("evidence/x.json", b"{}"))
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, PREDECESSOR, "a" * 64, "b" * 64,
                                         expected=EXPECTED, intent=(f"private/{PRIOR}-INTENT.json", b"{}"))
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_residue$"):
        boundary(predecessor={"residual_cloe_networks": False})


# The passed predecessor mirrors the NATIVE7 RESULT and TERMINAL shapes (key names only; digests are synthetic).
SEVEN = "RC010-W5-GENERATED-QUALIFICATION-NATIVE7"
FIVE = list(STAGES)
RECEIPT_NAME = f"evidence/{SEVEN}-TERMINAL.json"
RECEIPT = {"bundle_sha256": "a" * 64, "cleanup_verified": True, "generated_only": True, "schema": TERMINAL,
           "terminal_bytes": 1913, "terminal_sha256": "f" * 64}
NATIVE7_RESULT_KEYS = {
    "bundle_sha256", "candidate", "cleanup_verified", "exact_review_sha256", "generated_only_exceptions",
    "grant_sha256", "launcher_exit", "outcome", "phase", "preparation_identity_sha256", "residual_cloe_networks",
    "residual_cloe_volumes", "residual_cloe_w5_containers", "sealed_study_executed", "sealed_study_preconditions",
    "stages_approved", "successor_starts_consumed", "terminal_evidence", "terminal_evidence_sha256",
    "terminal_sha256", "tree",
}
PASSED = {
    "bundle_sha256": "a" * 64, "candidate": OLD[0], "cleanup_verified": True, "exact_review_sha256": "e" * 64,
    "generated_only_exceptions": ["generated exception"], "grant_sha256": "b" * 64, "launcher_exit": 0,
    "outcome": "passed", "phase": SEVEN, "preparation_identity_sha256": "sha256:" + "9" * 64,
    "residual_cloe_networks": 0, "residual_cloe_volumes": 0, "residual_cloe_w5_containers": 0,
    "sealed_study_executed": False, "sealed_study_preconditions": ["generated precondition"], "stages_approved": FIVE,
    "successor_starts_consumed": 1, "terminal_evidence": RECEIPT_NAME, "terminal_sha256": "f" * 64, "tree": OLD[1],
}
PASSED_EXPECTED = Predecessor(kind="passed", phase=SEVEN, terminal=Path("/unused"), terminal_receipt=Path("/unused"),
                              projection=Path("/unused"), source=OLD, stages_approved=FIVE, refusal=None,
                              intent=Path("/unused"))
INTENT_NAME = f"private/{SEVEN}-INTENT.json"
INTENT = dict(candidate=OLD[0], tree=OLD[1], bundle_sha256="a" * 64, grant_sha256="b" * 64,
              review_sha256="e" * 64, command_sha256="7" * 64, preparation_identity_sha256="sha256:" + "9" * 64)


def passed_boundary(reviewed=None, projection=None, predecessor=None, drop=(), receipt=None, raw=None,
                    name=RECEIPT_NAME, expected=PASSED_EXPECTED, missing=False, intent=None, intent_raw=None,
                    intent_name=""):
    raw = enc(RECEIPT | (receipt or {})) if raw is None else raw
    record = {key: value for key, value in (PASSED | {"terminal_evidence_sha256": sha(raw)} | (predecessor or {})).items()
              if key not in drop}
    # By default the intent attests whatever record is under test, so each later check is reached on its own.
    attested = {name: record.get(name, INTENT[name]) for name in ("candidate", "tree", "bundle_sha256",
                                                                   "grant_sha256", "preparation_identity_sha256")}
    attested["review_sha256"] = record.get("exact_review_sha256", INTENT["review_sha256"])
    intent_raw = intent_record(**(INTENT | attested | (intent or {}))) if intent_raw is None else intent_raw
    intent_name = f"private/{record.get('phase', SEVEN)}-INTENT.json" if intent_name == "" else intent_name
    runner.verify_successor_boundary(reviewed or {"successor_starts": 1}, PROJECTION | (projection or {}), record,
                                     "a" * 64, "b" * 64, expected=expected,
                                     terminal_receipt=None if missing else (name, raw),
                                     intent=None if intent_name is None else (intent_name, intent_raw))


def test_the_passed_predecessor_boundary_accepts_one_fresh_successor_after_a_source_change() -> None:
    assert set(PASSED) | {"terminal_evidence_sha256"} == NATIVE7_RESULT_KEYS
    assert NATIVE7_RESULT_KEYS == runner.PASSED_RESULT_FIELDS | set(runner.PASSED_RESULT_OPTIONAL)
    passed_boundary()
    passed_boundary(drop=tuple(runner.PASSED_RESULT_OPTIONAL))


PASSED_REJECTIONS: dict[str, tuple[dict, str]] = {
    "successor_starts=2": (dict(reviewed={"successor_starts": 2}), "successor_starts"),
    "unknown key": (dict(predecessor={"host_failure": "x"}), "predecessor_passed_fields"),
    "carried refusal": (dict(predecessor={"refusal": REFUSAL}), "predecessor_passed_fields"),
    "carried preflight": (dict(predecessor={"preflight_passed": True}), "predecessor_passed_fields"),
    "carried receipt digest": (dict(predecessor={"terminal_receipt_sha256": None}), "predecessor_passed_fields"),
    "missing exact review": (dict(drop=("exact_review_sha256",)), "predecessor_passed_fields"),
    "missing preparation identity": (dict(drop=("preparation_identity_sha256",)), "predecessor_passed_fields"),
    "no intent": (dict(intent_name=None), "predecessor_intent"),
    "intent of another phase": (dict(intent_name=f"private/{PRIOR}-INTENT.json"), "predecessor_intent"),
    "substituted intent review": (dict(intent={"review_sha256": "0" * 64}), "predecessor_intent"),
    "substituted intent candidate": (dict(intent={"candidate": NEW[0]}), "predecessor_intent"),
    "substituted intent tree": (dict(intent={"tree": NEW[1]}), "predecessor_intent"),
    "substituted intent bundle": (dict(intent={"bundle_sha256": "c" * 64}), "predecessor_intent"),
    "substituted intent grant": (dict(intent={"grant_sha256": "d" * 64}), "predecessor_intent"),
    "substituted intent identity": (dict(intent={"preparation_identity_sha256": "sha256:" + "8" * 64}),
                                    "predecessor_intent"),
    "intent command not hex": (dict(intent={"command_sha256": "sha256:" + "7" * 64}), "predecessor_intent"),
    "intent not generated": (dict(intent_raw=enc({**INTENT, "generated_only": False})), "predecessor_intent"),
    "intent extra key": (dict(intent_raw=enc({**INTENT, "generated_only": True, "outcome": "passed"})),
                         "predecessor_intent"),
    "intent missing key": (dict(intent_raw=enc({**INTENT})), "predecessor_intent"),
    "intent non-canonical": (dict(intent_raw=json.dumps({**INTENT, "generated_only": True}).encode()),
                             "predecessor_intent"),
    "intent malformed": (dict(intent_raw=b"{"), "predecessor_intent"),
    "missing cleanup": (dict(drop=("cleanup_verified",)), "predecessor_passed_fields"),
    "missing outcome": (dict(drop=("outcome",)), "predecessor_passed_fields"),
    "missing terminal evidence": (dict(drop=("terminal_evidence",)), "predecessor_passed_fields"),
    "upper-case grant": (dict(predecessor={"grant_sha256": "B" * 64}), "predecessor_passed_fields"),
    "boolean residue": (dict(predecessor={"residual_cloe_volumes": False}), "predecessor_passed_fields"),
    "boolean starts": (dict(predecessor={"successor_starts_consumed": True}), "predecessor_passed_fields"),
    "bare preparation identity": (dict(predecessor={"preparation_identity_sha256": "9" * 64}),
                                  "predecessor_passed_fields"),
    "free-text exceptions": (dict(predecessor={"generated_only_exceptions": "x"}), "predecessor_passed_fields"),
    "outcome refused": (dict(predecessor={"outcome": "refused"}), "predecessor_outcome"),
    "launcher exit 2": (dict(predecessor={"launcher_exit": 2}), "predecessor_outcome"),
    "launcher exit False": (dict(predecessor={"launcher_exit": False}), "predecessor_outcome"),
    "cleanup unverified": (dict(predecessor={"cleanup_verified": False}), "predecessor_cleanup"),
    "no receipt": (dict(missing=True), "predecessor_terminal_evidence"),
    "other receipt name": (dict(name="evidence/other.json"), "predecessor_terminal_evidence"),
    "receipt digest": (dict(predecessor={"terminal_evidence_sha256": "0" * 64}), "predecessor_terminal_evidence"),
    "receipt schema": (dict(receipt={"schema": "cloe-w5-generated-supervisor-refusal-v1"}),
                       "predecessor_terminal_receipt"),
    "receipt extra key": (dict(receipt={"outcome": "passed"}), "predecessor_terminal_receipt"),
    "receipt cleanup": (dict(receipt={"cleanup_verified": False}), "predecessor_terminal_receipt"),
    "receipt not generated": (dict(receipt={"generated_only": False}), "predecessor_terminal_receipt"),
    "receipt bundle": (dict(receipt={"bundle_sha256": "0" * 64}), "predecessor_terminal_receipt"),
    "receipt terminal": (dict(receipt={"terminal_sha256": "0" * 64}), "predecessor_terminal_receipt"),
    "receipt empty terminal": (dict(receipt={"terminal_bytes": 0}), "predecessor_terminal_receipt"),
    "receipt text bytes": (dict(receipt={"terminal_bytes": "1913"}), "predecessor_terminal_receipt"),
    "receipt malformed": (dict(raw=b"{"), "predecessor_terminal_receipt"),
    "earlier phase": (dict(predecessor={"phase": PRIOR}), "predecessor_phase"),
    "residual container": (dict(predecessor={"residual_cloe_w5_containers": 1}), "predecessor_residue"),
    "residual network": (dict(predecessor={"residual_cloe_networks": 1}), "predecessor_residue"),
    "residual volume": (dict(predecessor={"residual_cloe_volumes": 1}), "predecessor_residue"),
    "sealed study executed": (dict(predecessor={"sealed_study_executed": True}), "predecessor_residue"),
    "predecessor on another source": (dict(predecessor={"candidate": "5" * 40}), "predecessor_source"),
    "same candidate": (dict(projection={"candidate": OLD[0]}), "successor_source"),
    "same tree": (dict(projection={"tree": OLD[1]}), "successor_source"),
    "four stages": (dict(predecessor={"stages_approved": FOUR}), "predecessor_stages"),
    "four stages bound": (dict(predecessor={"stages_approved": FOUR},
                               expected=dataclasses.replace(PASSED_EXPECTED, stages_approved=FOUR)),
                          "predecessor_stages"),
    "two starts consumed": (dict(predecessor={"successor_starts_consumed": 2}), "predecessor_start"),
    "other predecessor bundle": (dict(predecessor={"bundle_sha256": "0" * 64}, receipt={"bundle_sha256": "0" * 64}),
                                 "predecessor_preparation"),
    "other predecessor grant": (dict(predecessor={"grant_sha256": "0" * 64}), "predecessor_preparation"),
    "reused bundle": (dict(projection={"bundle_sha256": "a" * 64}), "successor_bundle"),
    "reused grant": (dict(projection={"draft_grant_sha256": "b" * 64}), "successor_grant"),
    "refused record bound as passed": (dict(predecessor={"refusal": REFUSAL, "launcher_exit": 2}),
                                       "predecessor_passed_fields"),
    "unknown kind": (dict(expected=dataclasses.replace(PASSED_EXPECTED, kind="aborted")), "predecessor_kind"),
}


@pytest.mark.parametrize("label", list(PASSED_REJECTIONS))
def test_passed_successor_boundary_rejects_each_malformed_or_ambiguous_predecessor(label: str) -> None:
    changes, code = PASSED_REJECTIONS[label]
    with pytest.raises(ValueError, match="matched_input:w5_qualification_host_" + code + "$"):
        passed_boundary(**changes)


def test_a_passed_record_bound_as_refused_is_refused() -> None:
    record = PASSED | {"terminal_evidence_sha256": sha(enc(RECEIPT))}
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, record, "a" * 64, "b" * 64,
                                         expected=dataclasses.replace(EXPECTED, phase=SEVEN, stages_approved=FIVE))


def test_the_intent_record_is_the_runner_shape_and_attests_the_passed_result() -> None:
    raw = intent_record(**INTENT)
    assert set(json.loads(raw)) == INTENT_FIELDS and raw == enc(json.loads(raw)) and json.loads(raw)["generated_only"]
    passed_boundary(intent_raw=raw)
    reserve = runner.main.__code__.co_consts
    assert "intent_record" in runner.main.__code__.co_names or any(
        "intent_record" in getattr(const, "co_names", ()) for const in reserve)


# Rewritten predecessor: R0 <- X (recorded, tree T, on no branch); R0 <- P (published, tree T) <- H (HEAD, tree T2).
def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


def _commit(repo: Path, tree: str, message: str, *parents: str) -> str:
    return _git(repo, "commit-tree", tree, *[arg for parent in parents for arg in ("-p", parent)], "-m", message)


def _tree(repo: Path, content: str) -> str:
    (repo / "a.txt").write_text(content)
    _git(repo, "add", "a.txt")
    return _git(repo, "write-tree")


@pytest.fixture
def rewritten(tmp_path: Path) -> dict:
    repo = tmp_path.resolve() / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    rows: dict[str, Any] = {"repo": repo, "T0": _tree(repo, "0"), "T": _tree(repo, "1"), "T2": _tree(repo, "2")}
    rows["R0"] = _commit(repo, rows["T0"], "root")
    rows["X"] = _commit(repo, rows["T"], "recorded before the rewrite", rows["R0"])
    rows["P"] = _commit(repo, rows["T"], "published after the rewrite", rows["R0"])
    rows["S"] = _commit(repo, rows["T"], "side commit carrying the tree", rows["R0"])
    rows["H"] = _commit(repo, rows["T2"], "successor head", rows["P"])
    rows["M"] = _commit(repo, rows["T2"], "head that also reaches the recorded commit", rows["H"], rows["X"])
    _git(repo, "update-ref", "HEAD", rows["H"])
    return rows


def _rewritten(rows: dict, published: str | None, source: tuple[str, str] | None = None) -> Predecessor:
    return dataclasses.replace(PASSED_EXPECTED, source=source or (rows["X"], rows["T"]), published_commit=published)


def test_a_rewritten_predecessor_uses_its_published_commit_for_ancestry(rewritten) -> None:
    rows = rewritten
    assert len({rows["X"], rows["P"], rows["S"]}) == 3
    chosen = predecessor_ancestor(rows["repo"], _rewritten(rows, rows["P"]), rows["H"])
    assert chosen == rows["P"]
    _git(rows["repo"], "merge-base", "--is-ancestor", chosen, rows["H"])
    with pytest.raises(subprocess.CalledProcessError):
        _git(rows["repo"], "merge-base", "--is-ancestor", rows["X"], rows["H"])


REWRITE_REFUSALS: dict[str, tuple[Callable[[dict], tuple[Predecessor, str]], str]] = {
    "published equals recorded": (lambda rows: (_rewritten(rows, rows["X"]), rows["H"]),
                                  "predecessor_published_distinct"),
    "recorded object missing": (lambda rows: (_rewritten(rows, rows["P"], ("e" * 40, rows["T"])), rows["H"]),
                                "predecessor_recorded_object"),
    "recorded names a tree": (lambda rows: (_rewritten(rows, rows["P"], (rows["T"], rows["T"])), rows["H"]),
                              "predecessor_recorded_object"),
    "recorded commit on another tree": (lambda rows: (_rewritten(rows, rows["P"], (rows["X"], rows["T2"])),
                                                      rows["H"]), "predecessor_recorded_tree"),
    "published on another tree": (lambda rows: (_rewritten(rows, rows["R0"]), rows["H"]),
                                  "predecessor_published_tree"),
    "published object missing": (lambda rows: (_rewritten(rows, "e" * 40), rows["H"]), "predecessor_published_tree"),
    "published not an ancestor": (lambda rows: (_rewritten(rows, rows["S"]), rows["H"]),
                                  "predecessor_published_ancestor"),
    "recorded commit is itself an ancestor": (lambda rows: (_rewritten(rows, rows["P"]), rows["M"]),
                                              "predecessor_recorded_ancestor"),
}


@pytest.mark.parametrize("label", list(REWRITE_REFUSALS))
def test_a_rewritten_predecessor_refuses_each_unproven_equivalence(rewritten, label: str) -> None:
    build, code = REWRITE_REFUSALS[label]
    expected, head = build(rewritten)
    with pytest.raises(ValueError, match="matched_input:w5_qualification_host_" + code + "$"):
        predecessor_ancestor(rewritten["repo"], expected, head)


def test_the_equivalence_ignores_replace_refs(rewritten) -> None:
    rows, repo = rewritten, rewritten["repo"]
    # Honoured, this replace ref would make the off-history side commit S an ancestor of H.
    _git(repo, "replace", rows["H"], _commit(repo, rows["T2"], "replacement head", rows["S"]))
    assert _git(repo, "merge-base", "--is-ancestor", rows["S"], rows["H"]) == ""
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_published_ancestor$"):
        predecessor_ancestor(repo, _rewritten(rows, rows["S"]), rows["H"])
    # Honoured, this one would give an unrelated commit on another tree the recorded tree.
    fake = _commit(repo, rows["T2"], "unrelated", rows["R0"])
    _git(repo, "replace", fake, rows["P"])
    assert _git(repo, "rev-parse", fake + "^{tree}") == rows["T"]
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_published_tree$"):
        predecessor_ancestor(repo, _rewritten(rows, fake), rows["H"])


def test_a_git_failure_is_not_read_as_a_missing_recorded_object(tmp_path: Path, rewritten) -> None:
    broken = tmp_path.resolve() / "broken"
    broken.mkdir()
    (broken / ".git").write_text("gitdir: " + str(tmp_path.resolve() / "absent") + "\n")
    with pytest.raises(RuntimeError, match="^bounded Git observation failed$"):
        predecessor_ancestor(broken, _rewritten(rewritten, rewritten["P"]), rewritten["H"])


def test_an_absent_published_commit_keeps_the_recorded_commit_without_git(tmp_path: Path) -> None:
    assert PASSED_EXPECTED.published_commit is None and EXPECTED.published_commit is None
    assert predecessor_ancestor(tmp_path / "not-a-repository", PASSED_EXPECTED, NEW[0]) == OLD[0]
    assert predecessor_ancestor(tmp_path / "not-a-repository", EXPECTED, NEW[0]) == OLD[0]


# CLOE-RC010-W5-FAILPOINT-TERMINAL1: a qualified failure, chained into the next NATIVE8 attempt.
ATTEMPT1 = "RC010-W5-GENERATED-QUALIFICATION-NATIVE8"
FQ_NAME = f"evidence/{ATTEMPT1}-FAILURE-QUALIFIED.json"


def _failure_terminal(point: str, **record_changes) -> dict:
    from w5_native_qualification_stage_frames import FAILURE_REFUSALS, read_failure_terminal, failure_terminal_line
    from retrieval_supplement_primitives import canonical_bytes
    record = {"schema": "cloe-w5-heldout-qualification-failure-v1", "point": point,
              "refusal": FAILURE_REFUSALS[point], "reservation_sha256": "1" * 64, "terminal_sha256": "2" * 64,
              "scope": {"catalog_absent": True, "observer_absent": True,
                        "observer_was_login": point == "after_observer", "logins_absent": True}} | record_changes
    terminal = read_failure_terminal(failure_terminal_line(canonical_bytes(record), bundle_sha256="a" * 64,
                                                           failure_point=point), bundle_sha256="a" * 64)
    assert terminal is not None
    return terminal


FQ_TERMINALS = {point: _failure_terminal(point) for point in FAILURE_STAGES}


def failure_receipt(point: str) -> bytes:
    return failure_qualified_record(FQ_TERMINALS[point], list(FAILURE_STAGES[point]))


def failure_result(point: str) -> dict:
    return {
        "bundle_sha256": "a" * 64, "candidate": OLD[0], "cleanup_verified": True, "exact_review_sha256": "e" * 64,
        "grant_sha256": "b" * 64, "launcher_exit": 0, "outcome": "failure_qualified", "phase": ATTEMPT1,
        "preparation_identity_sha256": "sha256:" + "9" * 64, "residual_cloe_networks": 0, "residual_cloe_volumes": 0,
        "residual_cloe_w5_containers": 0, "sealed_study_executed": False, "stages_approved": list(FAILURE_STAGES[point]),
        "successor_starts_consumed": 1, "failure_point": point, "failure_evidence": FQ_NAME,
        "failure_evidence_sha256": sha(failure_receipt(point)),
        "failure_record_sha256": FQ_TERMINALS[point]["failure_record_sha256"], "tree": OLD[1],
    }


def failure_expected(point: str, **changes) -> Predecessor:
    return dataclasses.replace(PASSED_EXPECTED, **({"kind": "failure_qualified", "phase": ATTEMPT1,
                                                    "stages_approved": list(FAILURE_STAGES[point])} | changes))


def failure_boundary(point="before_observer", reviewed=None, projection=None, predecessor=None, drop=(), raw=None,
                     name=FQ_NAME, expected=None, missing=False, intent=None, intent_name=""):
    raw = failure_receipt(point) if raw is None else raw
    record = {key: value for key, value in (failure_result(point) | {"failure_evidence_sha256": sha(raw)}
                                            | (predecessor or {})).items() if key not in drop}
    attested = {name: record.get(name, INTENT[name]) for name in ("candidate", "tree", "bundle_sha256",
                                                                   "grant_sha256", "preparation_identity_sha256")}
    attested["review_sha256"] = record.get("exact_review_sha256", INTENT["review_sha256"])
    intent_raw = intent_record(**(INTENT | attested | (intent or {})))
    intent_name = f"private/{record.get('phase', ATTEMPT1)}-INTENT.json" if intent_name == "" else intent_name
    runner.verify_successor_boundary(reviewed or {"successor_starts": 1}, PROJECTION | (projection or {}), record,
                                     "a" * 64, "b" * 64, expected=expected or failure_expected(point),
                                     terminal_receipt=None if missing else (name, raw),
                                     intent=None if intent_name is None else (intent_name, intent_raw))


@pytest.mark.parametrize("point", sorted(FAILURE_STAGES))
def test_the_failure_qualified_boundary_accepts_one_fresh_successor_after_either_point(point: str) -> None:
    failure_boundary(point)
    failure_boundary(point, predecessor={"generated_only_exceptions": ["x"], "sealed_study_preconditions": ["y"]})


def _receipt(point: str = "before_observer", **changes) -> bytes:
    value = json.loads(failure_receipt(point)) | changes
    return enc(value)


FAILURE_REJECTIONS: dict[str, tuple[dict, str]] = {
    "successor_starts=2": (dict(reviewed={"successor_starts": 2}), "successor_starts"),
    "unknown key": (dict(predecessor={"host_failure": "x"}), "predecessor_failure_fields"),
    "passed marker": (dict(predecessor={"terminal_evidence": RECEIPT_NAME}), "predecessor_failure_fields"),
    "carried refusal": (dict(predecessor={"refusal": REFUSAL}), "predecessor_failure_fields"),
    "missing failure point": (dict(drop=("failure_point",)), "predecessor_failure_fields"),
    "missing record digest": (dict(drop=("failure_record_sha256",)), "predecessor_failure_fields"),
    "missing exact review": (dict(drop=("exact_review_sha256",)), "predecessor_failure_fields"),
    "upper-case record digest": (dict(predecessor={"failure_record_sha256": "A" * 64}), "predecessor_failure_fields"),
    "boolean residue": (dict(predecessor={"residual_cloe_volumes": False}), "predecessor_failure_fields"),
    "outcome passed": (dict(predecessor={"outcome": "passed"}), "predecessor_outcome"),
    "launcher exit 2": (dict(predecessor={"launcher_exit": 2}), "predecessor_outcome"),
    "cleanup unverified": (dict(predecessor={"cleanup_verified": False}), "predecessor_cleanup"),
    "no receipt": (dict(missing=True), "predecessor_failure_evidence"),
    "other receipt name": (dict(name="evidence/other.json"), "predecessor_failure_evidence"),
    "receipt digest": (dict(predecessor={"failure_evidence_sha256": "0" * 64}), "predecessor_failure_evidence"),
    "receipt schema": (dict(raw=_receipt(schema="cloe-w5-generated-supervisor-terminal-v1")),
                       "predecessor_failure_receipt"),
    "receipt non-canonical": (dict(raw=failure_receipt("before_observer").rstrip()), "predecessor_failure_receipt"),
    "receipt malformed": (dict(raw=b"{"), "predecessor_failure_receipt"),
    "receipt extra key": (dict(raw=_receipt(outcome="passed")), "predecessor_failure_receipt"),
    "receipt cleanup": (dict(raw=_receipt(cleanup_verified=False)), "predecessor_failure_receipt"),
    "receipt not generated": (dict(raw=_receipt(generated_only=False)), "predecessor_failure_receipt"),
    "receipt bundle": (dict(raw=_receipt(bundle_sha256="0" * 64)), "predecessor_failure_receipt"),
    "receipt record digest": (dict(raw=_receipt(failure_record_sha256="0" * 64),
                                   predecessor={"failure_record_sha256": "0" * 64}), "predecessor_failure_receipt"),
    "receipt record length": (dict(raw=_receipt(failure_record_bytes=1)), "predecessor_failure_receipt"),
    "receipt other point": (dict(raw=failure_receipt("after_observer")), "predecessor_failure_receipt"),
    "result other point": (dict(predecessor={"failure_point": "after_observer"}), "predecessor_failure_receipt"),
    "receipt stages": (dict(raw=_receipt(stages_approved=list(STAGES[:4]))), "predecessor_failure_receipt"),
    "receipt wrong refusal": (dict(raw=_receipt(failure_record=FQ_TERMINALS["after_observer"]["failure_record"]
                                                | {"point": "before_observer"})), "predecessor_failure_receipt"),
    "no intent": (dict(intent_name=None), "predecessor_intent"),
    "intent of another phase": (dict(intent_name=f"private/{SEVEN}-INTENT.json"), "predecessor_intent"),
    "substituted intent review": (dict(intent={"review_sha256": "0" * 64}), "predecessor_intent"),
    "earlier phase": (dict(predecessor={"phase": SEVEN}), "predecessor_phase"),
    "residual container": (dict(predecessor={"residual_cloe_w5_containers": 1}), "predecessor_residue"),
    "sealed study executed": (dict(predecessor={"sealed_study_executed": True}), "predecessor_residue"),
    "predecessor on another source": (dict(predecessor={"candidate": "5" * 40}), "predecessor_source"),
    "same candidate": (dict(projection={"candidate": OLD[0]}), "successor_source"),
    "same tree": (dict(projection={"tree": OLD[1]}), "successor_source"),
    "all five stages recorded": (dict(predecessor={"stages_approved": FIVE}), "predecessor_stages"),
    "binding names the other point's stages": (dict(expected=failure_expected("after_observer")),
                                               "predecessor_stages"),
    "two starts consumed": (dict(predecessor={"successor_starts_consumed": 2}), "predecessor_start"),
    "other predecessor grant": (dict(predecessor={"grant_sha256": "0" * 64}), "predecessor_preparation"),
    "reused bundle": (dict(projection={"bundle_sha256": "a" * 64}), "successor_bundle"),
    "reused grant": (dict(projection={"draft_grant_sha256": "b" * 64}), "successor_grant"),
}


@pytest.mark.parametrize("label", list(FAILURE_REJECTIONS))
def test_failure_qualified_boundary_rejects_each_malformed_or_ambiguous_predecessor(label: str) -> None:
    changes, code = FAILURE_REJECTIONS[label]
    with pytest.raises(ValueError, match="matched_input:w5_qualification_host_" + code + "$"):
        failure_boundary(**changes)


@pytest.mark.parametrize("point", sorted(FAILURE_STAGES))
def test_a_qualified_failure_never_satisfies_a_passed_or_refused_predecessor(point: str) -> None:
    record = failure_result(point)
    receipt = (FQ_NAME, failure_receipt(point))
    intent = (f"private/{ATTEMPT1}-INTENT.json", intent_record(**INTENT))
    # Bound as passed, its own field set fails the passed shape before any receipt is read.
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_passed_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, record, "a" * 64, "b" * 64,
                                         expected=dataclasses.replace(failure_expected(point), kind="passed"),
                                         terminal_receipt=receipt, intent=intent)
    # Even a RESULT forged to the passed shape cannot use a FAILURE-QUALIFIED record as its terminal receipt.
    forged = PASSED | {"phase": ATTEMPT1, "terminal_evidence": FQ_NAME, "terminal_evidence_sha256": sha(receipt[1])}
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_terminal_receipt$"):
        runner.verify_passed_record(forged, receipt, intent)
    # Bound as refused, it lacks the refused fields.
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_fields$"):
        runner.verify_successor_boundary({"successor_starts": 1}, PROJECTION, record, "a" * 64, "b" * 64,
                                         expected=dataclasses.replace(EXPECTED, phase=ATTEMPT1,
                                                                      stages_approved=list(FAILURE_STAGES[point])))


def test_a_passed_record_bound_as_failure_qualified_is_refused() -> None:
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_failure_fields$"):
        passed_boundary(expected=failure_expected("before_observer", phase=SEVEN))


@pytest.mark.parametrize("point", sorted(FAILURE_STAGES))
def test_the_operational_caller_refuses_the_failure_record_and_result(point: str) -> None:
    from w5_heldout_operational_caller import refuse_non_operational

    for value in (json.loads(failure_receipt(point)), failure_result(point)):
        with pytest.raises(ValueError, match="w5_heldout_(non_operational_input|successor_unsupported)"):
            refuse_non_operational(value, "input")
