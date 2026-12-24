"""W5REC-R7 end to end: G carries a genuine F5 witness from the guest to FLOOR-QUALIFIED (spec 9 item 11; F4).

W5 recovery spec sections 3.3, 3.4, 8.3 and 9 item 11; Appendix F, closeout finding F4. The witness comes from the real
sequential supervisor and the real R3b witness over a genuine ``F5`` floor (``supervise_floor``). The guest's output is
the inner module's frame and the unchanged startup's TERMINAL line (``startup_output``); a fake outer engine holds the
transcript and persists the copies into ``rank-evidence``; the real host supervisor, stage driver and runner
(reservation, approvals, teardown re-read, ``accept_rank_terminal``) read it. Only Docker and the mailbox reply files
are doubles. No Docker is used.
"""

from contextlib import contextmanager
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from common_lore_index_test_support.w5_native_qualification_host_cases import (
    NEW, PHASE8, review_bytes, write_attempt, written,
)
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from src.test.unit.python.tools.w5_generated_floor_fixtures import PIN, F5Run, OuterEngine, startup_output
from src.test.unit.python.tools.w5_rank_floor_fixtures import supervise_floor
import run_w5_generated_qualification as runner
from w5_native_qualification_attempt import FLOOR_STAGES, sha
from w5_native_qualification_floor import verify_floor_qualified_record
from w5_native_rank_exit_witness import parse_rank_terminal_witness

BUNDLE = "c" * 64
HOST = "w5_qualification_host_"


def _floor_attempt(root: Path, run: F5Run, monkeypatch, record: bytes, *, declared: bool = True):
    """A refused-predecessor attempt on the run's commitment; ``declared`` writes the reviewed expected floor."""
    binding, digest = write_attempt(root)
    projection_dir = root / "proj"
    (projection_dir / "rank-evidence").mkdir(mode=0o700)
    (projection_dir / "approval").chmod(0o700)  # the rendered envelope's private outer authority mount
    (projection_dir / "startup.py").write_bytes(b"# generated startup\n")
    grant = b'{"generated": "grant"}\n'
    (projection_dir / "grant-review-draft.json").write_bytes(grant)
    for name in ("owner", "publisher"):
        (root / name / "source-manifest.json").write_bytes(f'{{"{name}": true}}\n'.encode())
    for name in ("worker", "artifacts"):
        (root / "prior" / name).mkdir()
    for name in ("sdk.tar", "postgres.tar", runner.WHEEL):
        (root / "prior" / name).write_bytes(b"generated " + name.encode())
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
        "supervisor_startup_sha256": sha((projection_dir / "startup.py").read_bytes()),
        "owner_source_sha256": sha((root / "owner/source-manifest.json").read_bytes()),
        "publisher_source_sha256": sha((root / "publisher/source-manifest.json").read_bytes()),
        "release_wheel_sha256": sha((root / "prior" / runner.WHEEL).read_bytes()), "roles": roles,
        "rank_auxiliary_sha256": sha((root / "guest/rank/controls/rank-auxiliary.json").read_bytes())}
        | ({"qualification_expected_floor": True} if declared else {}))
    (projection_dir / "bundle.json").write_bytes(bundle)
    projection = runner.load(root / "evidence/projection.json") | {
        "bundle_sha256": sha(bundle), "draft_grant_sha256": sha(grant), "owner_plan_sha256": PIN,
        "cohort_sha256": run.commitment} | ({"qualification_expected_floor": True} if declared else {})
    (root / "evidence/projection.json").unlink()
    (root / "evidence/projection.json").write_bytes(runner.enc(projection))
    review = review_bytes(root, digest, "refused", grant_sha256=sha(grant),
                          **({"qualification_expected_floor": True} if declared else {}), host_source_sha256s={name: sha((runner.SOURCE / name).read_bytes())
                                               for name in runner.HOST_SOURCES})
    (root / "private/review.json").write_bytes(review)

    def fake_git(source, *args):
        if args == ("show", "-s", "--format=%H %T"):
            return f"{NEW[0]} {NEW[1]}\n".encode()
        if len(args) == 2 and args[0] == "show" and args[1].startswith("HEAD:"):
            return (runner.SOURCE / args[1].removeprefix("HEAD:")).read_bytes()
        if args[:2] == ("merge-base", "--is-ancestor"):
            return b""
        pytest.fail(f"unexpected git call {args}")

    pins = {runner.RUNNER: "0" * 64}
    monkeypatch.setattr(runner, "protect", lambda binding, source: None)
    monkeypatch.setattr(runner, "verify_successor_boundary", lambda *a, **k: None)
    monkeypatch.setattr(runner, "git", fake_git)
    monkeypatch.setattr(runner, "host_module_file", lambda name: runner.SOURCE / name)
    monkeypatch.setattr(runner, "read_host_closure", lambda source: pins)
    monkeypatch.setattr(runner, "verify_loaded_sources", lambda source, *, pins: None)
    monkeypatch.setattr(runner, "shutil", SimpleNamespace(which=lambda name: "/usr/local/bin/docker"))
    engines: list[OuterEngine] = []
    line = startup_output(record, sha(bundle))  # the inner module's frame, then the startup's TERMINAL line

    def bind_engine(path):
        binding_value = runner.read_attempt_binding(binding, digest)
        inputs = runner.input_roots(binding_value)
        engine = OuterEngine(root, inputs, bundle=sha(bundle), grant=sha(grant), image="sha256:" + "e" * 64,
                             source=NEW, cohort=run.commitment, owner_plan=PIN, launch="sha256:" + run.digest,
                             after="model", final=line, persist=run.copy_to)
        engines.append(engine)
        return engine.bound()

    # Mailbox replies: the operator's selections and the reply publishers are the only other doubles.
    def wait_for_reply(directory, identity_value, name, deadline, check_live):
        check_live()
        stage = name.removesuffix("-selection.json")
        observed = digest_bytes((directory / f"{stage}-observation.json").read_bytes())
        if stage == "publication":
            return {"observation_sha256": observed, **dict.fromkeys(
                ("runtime_envelope_sha256", "review_receipt_sha256", "review_result_sha256",
                 "activation_template_sha256"), PIN)}
        return {"request_sha256": observed}

    real_read_pinned_root = runner.read_pinned_root
    mailbox = root / "private/mailbox"

    @contextmanager
    def read_pinned_root(directory, *, expected_identity):
        if directory != mailbox:
            with real_read_pinned_root(directory, expected_identity=expected_identity) as read:
                yield read
            return
        yield lambda name, **kwargs: b"{}"

    monkeypatch.setattr(runner, "bind_qualification_outer_engine", bind_engine)
    monkeypatch.setattr(runner, "wait_for_reply", wait_for_reply)
    monkeypatch.setattr(runner, "read_pinned_root", read_pinned_root)
    monkeypatch.setattr(runner, "ReviewedPublication", lambda *members: members)
    monkeypatch.setattr(runner, "publish_publication_reply", lambda *args, **kwargs: PIN)
    monkeypatch.setattr(runner, "publish_stage_reply", lambda *args, **kwargs: PIN)
    argv = ["--binding", str(binding), "--binding-sha256", digest, "--review", str(root / "private/review.json"),
            "--review-sha256", sha(review), "--mailbox", str(root / "private/mailbox")]
    return argv, engines, sha(bundle)


def test_g_carries_a_floor_witness_end_to_end_and_writes_floor_qualified(tmp_path: Path, monkeypatch, capsys) -> None:
    run = F5Run(tmp_path / "floor")
    record = supervise_floor(run, monkeypatch)  # the real sequential supervisor and the R3b owner witness
    root = (tmp_path / "attempt").resolve()
    root.mkdir()
    argv, engines, bundle = _floor_attempt(root, run, monkeypatch, record)
    before = set(written(root))
    runner.main(argv)
    engine, = engines
    assert engine.deliveries == list(FLOOR_STAGES) and engine.events == ["create", "start", "wait", "remove"]
    added = sorted(set(written(root)) - before)
    assert f"evidence/{PHASE8}-FLOOR-QUALIFIED.json" in added and f"private/{PHASE8}-INTENT.json" in added
    assert not any(name.endswith(("-TERMINAL.json", "-FAILURE-QUALIFIED.json", "-REFUSAL.json")) for name in added)
    raw = (root / f"evidence/{PHASE8}-FLOOR-QUALIFIED.json").read_bytes()
    value = json.loads(raw)
    # The host read the copies the guest persisted into rank-evidence, after the outer container was gone.
    assert value["evidence_manifest_sha256"] == parse_rank_terminal_witness(record).evidence_manifest_sha256
    assert canonical_bytes(value["witness"]) == record and value["bundle_sha256"] == bundle
    assert value["observation"]["plan_sha256"] == run.digest
    verify_floor_qualified_record(raw, {"bundle_sha256": bundle,
                                        "evidence_manifest_sha256": value["evidence_manifest_sha256"]})
    printed = [json.loads(item) for item in capsys.readouterr().out.splitlines() if item.startswith("{")]
    assert {"floor_qualified": sha(raw), "stages_approved": list(FLOOR_STAGES)} in printed


def test_g_refuses_a_floor_witness_without_a_declared_floor(tmp_path: Path, monkeypatch) -> None:
    run = F5Run(tmp_path / "floor")
    record = supervise_floor(run, monkeypatch)
    root = (tmp_path / "attempt").resolve()
    root.mkdir()
    argv, engines, bundle = _floor_attempt(root, run, monkeypatch, record, declared=False)
    with pytest.raises(ValueError, match=HOST + "rank_terminal$"):
        runner.main(argv)
    assert engines[0].deliveries == list(FLOOR_STAGES)
    assert not (root / "evidence" / f"{PHASE8}-FLOOR-QUALIFIED.json").exists()


def test_an_expected_floor_never_writes_a_terminal(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    terminal = {"schema": runner.TERMINAL, "bundle_sha256": BUNDLE, "terminal_sha256": "1" * 64, "terminal_bytes": 9}
    with pytest.raises(ValueError, match=HOST + "terminal_stages$"):
        runner.write_result(root, PHASE8, terminal, failure_point=None, approved=list(FLOOR_STAGES))
    assert not (root / "evidence").exists()
    source = Path(runner.__file__).read_text()
    assert source.count('require_host(expected_floor is None or terminal.get("schema") != TERMINAL, "floor_terminal")') == 1
