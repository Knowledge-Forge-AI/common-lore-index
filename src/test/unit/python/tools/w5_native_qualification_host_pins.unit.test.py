"""Prove the in-tree qualification host pins its reviewed sources and loaded modules and refuses optimized Python.

The exact review pins every host source; the reviewed host import census is handed to each loaded-source check before
the supervisor starts and again after it returns. Adopted host modules refuse optimized Python at import and contain
no assert statement. The mailbox helper publishes one exact stage reply under the same checks. W5REC-R3a: after the
post-run check the host re-reads only the persisted rank evidence; a passed terminal requires the journal.
"""

import ast
import os
from pathlib import Path
import subprocess
import sys

import pytest

from common_lore_index_test_support.w5_native_qualification_host_cases import (
    NEW, OLD, PASSED_TERMINAL, PHASE8, write_attempt as _attempt, review_bytes as _review, written as _written,
)
import run_w5_generated_qualification as runner
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from src.test.unit.python.tools.w5_rank_evidence_fixtures import TERMINAL_V1, rank_world
from w5_native_qualification_attempt import enc, sha
from w5_native_qualification_host_replies import publish_stage_reply
import w5_native_qualification_mailbox as mailbox_helper
from w5_native_qualification_runtime_offer import render_runtime_offer
from w5_native_qualification_stage_frames import _STAGE_FIELDS, make_stage_frame
from w5_native_qualification_supervisor import REFUSAL_RESULT

TOOLS = Path(runner.__file__).resolve().parent
REPO = TOOLS.parent
ADOPTED = ("run_w5_generated_qualification.py", "w5_native_qualification_mailbox.py",
           "w5_native_qualification_attempt.py", "w5_native_qualification_host_custody.py",
           "w5_native_qualification_successor_boundary.py", "w5_native_qualification_supervisor.py",
           "w5_generated_supervisor_lifecycle.py", "w5_generated_supervisor_envelope.py",
           "w5_generated_outer_engine.py", "w5_native_qualification_host_replies.py",
           "w5_native_qualification_runtime_offer.py")
GUARDED = ADOPTED[:5]

HOST_REFUSAL = "matched_input:w5_qualification_host_loaded_source_unpinned:" + runner.RUNNER


def _startable(root: Path, monkeypatch, events: list) -> dict:
    """A refused-predecessor attempt whose inputs agree, with every host seam before the supervisor faked."""
    from types import SimpleNamespace

    binding, digest = _attempt(root)
    (root / "proj/rank-evidence").mkdir(mode=0o700)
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


def _supervised(events: list, calls: dict, result=None, persist=None):
    def supervisor(**kwargs):
        calls.update(kwargs)
        events.append("supervisor")
        if persist is not None:
            persist(kwargs["inputs"]["rank-evidence"])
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


def _post_run(root: Path, monkeypatch, terminal, persist) -> tuple[list, dict]:
    events: list = []
    started = _startable(root, monkeypatch, events)
    monkeypatch.setattr(runner, "run_owned_qualification_supervisor", _supervised(events, {}, terminal, persist))
    monkeypatch.setattr(runner, "write_result", lambda run_root, phase, terminal, *, failure_point, approved:
                        events.append(("write", run_root, phase, terminal, failure_point, approved)))
    return events, started


def test_main_hands_the_host_pins_to_the_post_run_loaded_source_check(tmp_path: Path, monkeypatch, capsys) -> None:
    root = tmp_path.resolve()
    persisted = []
    world = rank_world(root / "rank-scratch", terminal=TERMINAL_V1)
    events, started = _post_run(root, monkeypatch, PASSED_TERMINAL, lambda path: persisted.append(world.persist(path)))
    runner.main(started["argv"])
    assert [event if type(event) is str else event[0] for event in events] == [
        "protect", "verify", "verify", "supervisor", "protect", "verify", "write"]
    verified = [event for event in events if type(event) is tuple and event[0] == "verify"]
    assert len(verified) == 3 and all(event[1] is started["pins"] for event in verified)
    assert events[-1] == ("write", root, PHASE8, PASSED_TERMINAL, None, [])
    assert f'{{"rank_evidence": "{persisted[0].manifest_sha256}"}}' in capsys.readouterr().out.splitlines()


def _no_journal(root: Path):
    return lambda path: rank_world(root / "rank-scratch", journal=False, terminal=TERMINAL_V1).persist(path)


def _tampered(root: Path):
    def persist(path: Path) -> None:
        rank_world(root / "rank-scratch", terminal=TERMINAL_V1).persist(path)
        (path / "ranking/matched-ranking.json").chmod(0o644)
    return persist


@pytest.mark.parametrize(("case", "code"), (
    ("empty", "w5_qualification_host_rank_evidence_journal"),
    ("no-journal", "w5_qualification_host_rank_evidence_journal"),
    ("tampered", "w5_rank_evidence_member_mode")))
def test_a_passed_terminal_requires_the_persisted_journal(tmp_path: Path, monkeypatch, case: str, code: str) -> None:
    root = tmp_path.resolve()
    persist = {"empty": None, "no-journal": _no_journal(root), "tampered": _tampered(root)}[case]
    events, started = _post_run(root, monkeypatch, PASSED_TERMINAL, persist)
    with pytest.raises(ValueError, match=code):
        runner.main(started["argv"])
    assert "supervisor" in events and not [event for event in events if event[0] == "write"]


def test_a_refusal_terminal_accepts_an_empty_evidence_root(tmp_path: Path, monkeypatch, capsys) -> None:
    root = tmp_path.resolve()
    refusal = {"schema": REFUSAL_RESULT, "reason": "generated", "exit_status": 2}
    events, started = _post_run(root, monkeypatch, refusal, None)
    runner.main(started["argv"])
    assert events[-1][0] == "write" and events[-1][3] == refusal
    assert '{"rank_evidence": null}' in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("case", ("persisted", "empty", "tampered"))
def test_a_raised_supervisor_describes_the_persisted_copies(tmp_path: Path, monkeypatch, case: str) -> None:
    # Section 3.3: G re-reads the copies after teardown on a raise too; the original error is unchanged.
    root = tmp_path.resolve()
    persisted: list = []
    persist = {"persisted": lambda path: persisted.append(
        rank_world(root / "rank-scratch", terminal=TERMINAL_V1).persist(path)),
        "empty": None, "tampered": _tampered(root)}[case]
    events, started = _post_run(root, monkeypatch, None, persist)
    with pytest.raises(LookupError, match="supervisor reached") as raised:
        runner.main(started["argv"])
    expected = {"persisted": lambda: "w5_rank_evidence:" + persisted[0].manifest_sha256,
                "empty": lambda: "w5_rank_evidence:empty",
                "tampered": lambda: "w5_rank_evidence_unverified:ValueError"}[case]()
    assert raised.value.__notes__ == [expected]
    assert [event if type(event) is str else event[0] for event in events][-2:] == ["supervisor", "protect"]
    assert not [event for event in events if event[0] == "write"]


def test_host_source_census_and_pins_are_exact() -> None:
    assert {name.removeprefix("tools/") for name in runner.HOST_SOURCES} >= {
        "run_w5_generated_qualification.py", "w5_native_qualification_supervisor.py",
        "w5_native_qualification_attempt.py", "w5_native_qualification_live_stages.py",
        "w5_native_qualification_successor_boundary.py", "w5_native_qualification_host_custody.py"}
    assert all((REPO / name).is_file() for name in runner.HOST_SOURCES) and len(runner.HOST_SOURCES) == 15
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


@pytest.mark.parametrize("module", tuple(name.removesuffix(".py") for name in GUARDED))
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


@pytest.mark.parametrize("name", GUARDED)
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
