"""Prove where the owner persists the rank journal: after the rank guest exits, before any teardown (R3a).

ADR 0244, W5 recovery spec section 3.3. The real ``run_native_supervisor`` runs with only the role launch, the
separate-role handoff and the rank-exit witness faked; the fake rank guest writes a generated journal and terminal.
The Docker study requires an evidence root for a held-out run and refuses one for the synthetic rehearsal, and the
owner chain hands the root through to the supervisor unchanged.
"""

import ast
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.test.unit.python.tools.w5_rank_evidence_fixtures import (
    PLAN, TERMINAL_V1, TERMINAL_V2, identity, private, terminal_bytes, write_journal, write_private,
)
import w5_docker_native_study as study
import w5_generated_supervisor_envelope as envelope
import w5_native_sequential_supervisor as supervisor
from w5_native_role_lifecycle import RoleCleanupUnverified, RoleOwnershipUnverified
from w5_rank_evidence_custody import JOURNAL, MANIFEST, RANK_EVIDENCE_TARGET, read_rank_evidence

TOOLS = Path(supervisor.__file__).resolve().parent


class _Plan:
    mode, split_runtime = "synthetic", object()

    def identity(self) -> str:
        return PLAN


def _world(tmp_path: Path, monkeypatch, *, guest=None, evidence: Path | None = None):
    """Empty guest roots and a fresh evidence root; ``guest`` is what the rank role does before it returns."""
    base = tmp_path.resolve()
    base.mkdir(exist_ok=True)
    roots = supervisor.NativeStudyRoots(private(base / "rank-authority"), private(base / "grade-authority"),
                                        private(base / "attempt"))
    evidence = private(base / "rank-evidence") if evidence is None else evidence
    events: list = []

    def run_role(launch, template, plan, *, approved_sha256, image, phase, drive):
        assert approved_sha256 == PLAN and not os.listdir(evidence)
        events.append("rank-exited")
        return (guest or _complete)(roots, events)

    def issue(exit_, **kwargs):
        events.append(("issue", sorted(os.listdir(evidence))))
        return "rank-exit"

    def handoff(*, bind_rank, start_and_close_rank, **kwargs):
        events.append(("closed", start_and_close_rank(bind_rank())))
        return "study"

    monkeypatch.setattr(supervisor, "MatchedLaunchPlan", _Plan)
    monkeypatch.setattr(supervisor, "_run_role", run_role)
    monkeypatch.setattr(supervisor, "issue_rank_exit_evidence", issue)
    monkeypatch.setattr(supervisor, "run_separate_roles", handoff)
    kwargs = dict.fromkeys((
        "owned_runtime", "rank_template", "load_grade_template", "launch", "drive_rank", "exact_container_absent",
        "verify_worker_cleanup", "open_database_supervisor", "database_route", "catalog_identity",
        "verify_owned_database", "verify_observer", "observe_grade_database_sha256", "await_grade_authorization",
        "load_grade_plan", "reviewed_grade_owner"))
    kwargs |= {"runtime": SimpleNamespace(uid=os.getuid(), image="sha256:" + "e" * 64, phase="generated"),
               "roots": roots, "rank_plan": _Plan(), "rank_approval_sha256": PLAN, "reviewed_grade_source": "d" * 64}
    return SimpleNamespace(roots=roots, evidence=evidence, events=events, kwargs=kwargs)


def _complete(roots, events, terminal=TERMINAL_V1):
    digest = write_journal(roots.attempt)
    write_private(roots.rank_authority / f"terminal-{PLAN}.json", terminal_bytes(PLAN, digest, schema=terminal))
    return SimpleNamespace(), ("f" * 64, "image", "phase")


def test_the_journal_is_persisted_after_the_rank_exits_and_before_the_exit_witness(tmp_path: Path, monkeypatch) -> None:
    world = _world(tmp_path, monkeypatch)
    assert supervisor.run_native_supervisor(**world.kwargs, evidence_root=world.evidence) == "study"
    # W5REC-R6b ruling H1: the copy also holds the terminal's bytes.
    assert world.events == ["rank-exited", ("issue", [MANIFEST, "ranking", "terminal.json"]), ("closed", "rank-exit")]
    persisted = read_rank_evidence(world.evidence, expected_identity=identity(world.evidence))
    assert persisted is not None and persisted.plan_sha256 == PLAN
    assert (world.evidence / JOURNAL).read_bytes() == (world.roots.attempt / JOURNAL).read_bytes()


def test_without_an_evidence_root_nothing_is_copied(tmp_path: Path, monkeypatch) -> None:
    world = _world(tmp_path, monkeypatch)
    supervisor.run_native_supervisor(**world.kwargs)
    assert world.events == ["rank-exited", ("issue", []), ("closed", "rank-exit")]


def _raising(error: BaseException, terminal: str | None = TERMINAL_V2):
    def guest(roots, events):
        digest = write_journal(roots.attempt)
        if terminal is not None:
            write_private(roots.rank_authority / f"terminal-{PLAN}.json", terminal_bytes(PLAN, digest, schema=terminal))
        raise error
    return guest


def test_a_raising_rank_role_is_still_copied_and_keeps_its_own_error(tmp_path: Path, monkeypatch) -> None:
    error = ValueError("matched_input:w5_generated_rank_failure")
    world = _world(tmp_path, monkeypatch, guest=_raising(error))
    with pytest.raises(ValueError) as raised:
        supervisor.run_native_supervisor(**world.kwargs, evidence_root=world.evidence)
    assert raised.value is error and str(error) == "matched_input:w5_generated_rank_failure"
    assert not getattr(error, "__notes__", None) and world.events == ["rank-exited"]
    persisted = read_rank_evidence(world.evidence, expected_identity=identity(world.evidence))
    assert persisted is not None and persisted.journal_sha256 is not None and persisted.terminal_sha256 is not None


def test_a_failed_best_effort_copy_only_adds_a_note(tmp_path: Path, monkeypatch) -> None:
    error = ValueError("matched_input:w5_generated_rank_failure")
    # The terminal says there is no journal while one exists, so the copy refuses; the role's error stays primary.
    def guest(roots, events):
        write_journal(roots.attempt)
        write_private(roots.rank_authority / f"terminal-{PLAN}.json", terminal_bytes(PLAN, None))
        raise error
    world = _world(tmp_path, monkeypatch, guest=guest)
    with pytest.raises(ValueError) as raised:
        supervisor.run_native_supervisor(**world.kwargs, evidence_root=world.evidence)
    assert raised.value is error and error.__notes__ == ["w5_supervisor_rank_evidence_unpersisted:ValueError"]
    assert not os.listdir(world.evidence)


def _unverified_attribute() -> ValueError:
    error = ValueError("matched_input:w5_generated_rank_failure")
    error.w5_unverified_role = ("f" * 64, "image", "phase")  # type: ignore[attr-defined]
    return error


@pytest.mark.parametrize("error", (
    RoleCleanupUnverified("f" * 64, "image", "phase", None),
    RoleOwnershipUnverified("f" * 64, "image", "phase"),
    BaseExceptionGroup("cleanup", [ValueError("one"), ValueError("two")]),
    _unverified_attribute(),
    KeyboardInterrupt(),
), ids=("cleanup", "ownership", "group", "unverified-attribute", "interrupt"))
def test_a_guest_that_may_still_run_is_never_copied(tmp_path: Path, monkeypatch, error: BaseException) -> None:
    world = _world(tmp_path, monkeypatch, guest=_raising(error))
    with pytest.raises(type(error)) as raised:
        supervisor.run_native_supervisor(**world.kwargs, evidence_root=world.evidence)
    assert raised.value is error and not getattr(error, "__notes__", None) and not os.listdir(world.evidence)


def test_the_evidence_root_is_bound_before_any_role_starts(tmp_path: Path, monkeypatch) -> None:
    world = _world(tmp_path / "used", monkeypatch)
    write_private(world.evidence / "litter", b"")
    with pytest.raises(ValueError, match="w5_rank_evidence_root_not_empty"):
        supervisor.run_native_supervisor(**world.kwargs, evidence_root=world.evidence)
    assert world.events == []
    world = _world(tmp_path / "nested", monkeypatch)
    inside = private(world.roots.attempt / "rank-evidence")
    with pytest.raises(ValueError, match="w5_rank_evidence_root_overlap"):
        supervisor.run_native_supervisor(**world.kwargs, evidence_root=inside)
    assert world.events == []


def _study_args(mode: str, evidence_root, monkeypatch) -> dict:
    class Retirement:
        pass

    class Prepared:
        def claim_launch(self) -> bool:
            return True

    monkeypatch.setattr(study, "ApprovedRetirementRuntime", Retirement)
    monkeypatch.setattr(study, "PreparedPrimary", Prepared)
    lease = SimpleNamespace(runtime=None, role_roots={}, rank_plan=SimpleNamespace(mode=mode, split_runtime=object()),
                            rank_approval_sha256=PLAN)
    held = mode == "held_out"
    args = dict.fromkeys((
        "docker", "socket", "bootstrap_sha256", "model_bootstrap", "model_pins", "wait_timeout",
        "worker_source_closure", "attempt_id", "issue_admission", "catalog_identity", "await_grade_authorization",
        "load_grade_plan", "load_grade_template", "reviewed_grade_source", "reviewed_grade_owner"))
    return args | {"owned_runtime": study.nullcontext(lease), "controller_timeout": 1,
                   "retirement_runtime": Retirement() if held else None,
                   "prepared_primary": Prepared() if held else None, "evidence_root": evidence_root}


def test_a_held_out_study_requires_an_evidence_root_and_the_rehearsal_refuses_one(monkeypatch) -> None:
    with pytest.raises(ValueError, match="w5_docker_rank_evidence_required"):
        study.run_docker_native_study(**_study_args("held_out", None, monkeypatch))
    with pytest.raises(ValueError, match="w5_docker_rank_evidence_required"):
        study.run_docker_native_study(**_study_args("held_out", "/rank-evidence", monkeypatch))
    with pytest.raises(ValueError, match="w5_docker_synthetic_rank_evidence"):
        study.run_docker_native_study(**_study_args("synthetic", Path("/rank-evidence"), monkeypatch))


def _keyword(path: str, function: str, callee: str) -> ast.expr:
    """The ``evidence_root=`` argument ``function`` in ``path`` passes to its single ``callee`` call."""
    tree = ast.parse((TOOLS / path).read_bytes())
    body = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == function)
    calls = [node for node in ast.walk(body) if isinstance(node, ast.Call)
             and (getattr(node.func, "id", None) or getattr(node.func, "attr", None)) == callee]
    assert len(calls) == 1, (path, function, callee)
    return next(item.value for item in calls[0].keywords if item.arg == "evidence_root")


@pytest.mark.parametrize(("path", "function", "callee", "value"), (
    ("w5_heldout_native_owner.py", "run_heldout_primary_owner", "_run_custodied_guests", "evidence_root"),
    ("w5_heldout_native_owner.py", "_run_custodied_guests", "run_docker_native_study", "evidence_root"),
    ("w5_docker_native_study.py", "run_docker_native_study", "run_native_supervisor", "evidence_root"),
    ("w5_native_qualification_owner.py", "run_generated_native_qualification", "_run_custodied_guests",
     "evidence_root"),
    ("w5_native_qualification_inner.py", "run_inner_qualification", "dict", "RANK_EVIDENCE"),
    ("w5_heldout_operational_caller.py", "run_operational_primary", "run_heldout_primary_owner", "evidence_root"),
))
def test_the_owner_chain_hands_the_evidence_root_through(path: str, function: str, callee: str, value: str) -> None:
    assert ast.unparse(_keyword(path, function, callee)) == value


def test_the_writable_bind_and_the_owner_path_agree() -> None:
    assert envelope.RANK_EVIDENCE_TARGET == RANK_EVIDENCE_TARGET == "/rank-evidence"
    assert envelope.RANK_EVIDENCE == "rank-evidence"
