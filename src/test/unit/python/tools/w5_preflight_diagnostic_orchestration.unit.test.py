"""W5 recovery R5b3: container rendering, the ``check_owned_role`` variant and the controller sequence.

Spec sections 5.1 and 5.4, R5b2 ruling S2 and open items "W_x rendering", "Response-volume ownership" and "Killed
controller". The fake engine and guests live in ``w5_preflight_diagnostic_orchestration_fixtures`` (split in
W5REC-R9 for the 400-line limit). W5REC-R9 (O2 finding B1): every guest is created from the guest image.
"""

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from src.test.unit.python.tools.w5_preflight_diagnostic_orchestration_fixtures import (
    DATABASE, DATABASE_IMAGE, GID, UID, FakeEngine, FakeHost, GUEST_IMAGE, Guests, INIT_PROGRAM, INPUT_MEMBER,
    _private, _run, authority, canonical, check_create_arguments, controller, runtime, synthesize,
)
from w5_native_role_host import role_create_arguments
from w5_native_role_inspection import measure_role_backings
from w5_preflight_diagnostic_inputs import VERIFIER_MEMBERS
from w5_preflight_diagnostic_render import (
    check_diagnostic_guest, check_diagnostic_worker, init_arguments, measurement_arguments, verifier_arguments,
    worker_arguments,
)


def test_a_complete_run_relays_only_the_closed_inputs_and_cleans_up(tmp_path: Path) -> None:
    record, engine, guests, root = _run(tmp_path)
    assert record["measurement"] is not None and record.get("incomplete_cause") is None
    assert record["publication_inputs"] == authority().publication_inputs
    assert json.loads((root / "record.json").read_bytes()) == record
    assert [kind for kind, _args in engine.created] == [
        "measurement-requests", "init-document", "worker-document", "verifier-document", "init-query",
        "worker-query", "verifier-query", "measurement-measure"]
    assert engine.census() == (frozenset(), frozenset())
    # Each response volume is attached to its own init container, worker and verifier only, never to P.
    assert sorted(engine.attachments.values()) == [["init-document", "worker-document", "verifier-document"],
                                                   ["init-query", "worker-query", "verifier-query"]]
    # P-measure receives the controller's own request digests and the verifier outputs, nothing else.
    assert guests.seen["relayed"] == sorted([INPUT_MEMBER, *VERIFIER_MEMBERS.values()])
    assert guests.seen["requests"]["request_sha256"] is None
    assert guests.seen["requests"]["private_markers"] == ["generated-private-marker"]


def test_both_p_stages_get_the_runs_one_fresh_privacy_scope_id(tmp_path: Path) -> None:
    """W5REC-R13: the controller mints one scope id per run; both P stages get it, and the next run gets another."""
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
    _record, _engine, guests, root = _run(tmp_path / "first")
    scope_id = guests.seen["requests"]["privacy_scope_id"]
    assert re.fullmatch(r"ptscope1:[0-9a-f]{64}", scope_id)
    assert guests.seen["measure"]["privacy_scope_id"] == scope_id
    # It reaches only P's two stage inputs: never the record, nor anything else the run root keeps beside them.
    assert scope_id.encode() not in (root / "record.json").read_bytes()
    kept = [path for path in root.rglob("*") if path.is_file() and path.name != INPUT_MEMBER]
    assert kept and not any(scope_id.encode() in path.read_bytes() for path in kept)
    _record, _engine, again, _root = _run(tmp_path / "second")
    assert again.seen["requests"]["privacy_scope_id"] != scope_id


def test_every_guest_runs_from_the_guest_image_never_the_database_image(tmp_path: Path) -> None:
    """O2 finding B1: P, W_x, V_x and the init containers are created from the guest image; the PostgreSQL 16
    database image (the envelope's other pin) is never a guest's image."""
    _record, engine, _guests, _root = _run(tmp_path)
    assert authority().runtime.guest_image == GUEST_IMAGE != authority().runtime.database_image == DATABASE_IMAGE
    assert len(engine.created) == 8
    for kind, args in engine.created:
        assert GUEST_IMAGE in args and DATABASE_IMAGE not in args, kind
    # Each create's inspected ``Image`` (synthesized from its argv) is the guest pin the checks compare with.
    assert {synthesize("e" * 64, "n", args, {})["Image"] for kind, args in engine.created
            if not kind.startswith(("init", "worker", "verifier"))} == {GUEST_IMAGE}


def test_the_admission_packets_mirror_attempt_1_with_the_pinned_constants(tmp_path: Path) -> None:
    _record, _engine, guests, _root = _run(tmp_path)
    packets = guests.seen["packets"]
    assert len(packets) == 2
    for packet in packets:
        assert packet["phase"] == "w5-matched-preflight-diagnostic" and packet["scope"] == "held_out"
        assert packet["operator_authority_sha256"] == "sha256:" + authority().approval_sha256
        assert packet["gate_references"] == authority().gate_references()
        assert packet["candidate_closure_digests"] == {"retrieval_evaluation_attempts.py": "sha256:" + "8" * 64}


@pytest.mark.parametrize(("fail", "cause"), [
    ("measurement-requests", "measurement_guest_requests"),
    ("worker-document", "worker_document"),
    ("verifier-document", "verifier_document"),
    ("measurement-measure", "measurement_guest_measure"),
])
def test_a_failed_container_is_its_incomplete_cause(tmp_path: Path, fail: str, cause: str) -> None:
    record, engine, _guests, _root = _run(tmp_path, guests=Guests(fail=fail))
    assert record["measurement"] is None and record["incomplete_cause"] == cause
    assert engine.census()[0] == frozenset()


@pytest.mark.parametrize(("fail", "cause"), [("publish", "publication"), ("own_database", "publication"),
                                             ("database_removal", "cleanup_unverified")])
def test_host_failures_are_their_incomplete_causes(tmp_path: Path, fail: str, cause: str) -> None:
    record, engine, _guests, _root = _run(tmp_path, host=FakeHost(fail=fail))
    assert record["incomplete_cause"] == cause and record["measurement"] is None
    if fail != "database_removal":
        assert engine.created == []


def _extra(raw: bytes) -> bytes:
    value = json.loads(raw)
    value["extra"] = "0" * 64
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _first_field(update):
    def change(raw: bytes) -> bytes:
        value = json.loads(raw)
        key = next(name for name in sorted(value["document"]) if name != "request_sha256") \
            if "document" in value else next(iter(value))
        update(value, key)
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return change


@pytest.mark.parametrize("change", [
    _extra,
    _first_field(lambda value, key: value["document"].__setitem__(key, "Z" * 64)),
    _first_field(lambda value, key: value["document"].__setitem__("request_sha256", "0" * 64)),
])
def test_a_refused_identities_file_is_admission_identities(tmp_path: Path, change) -> None:
    record, engine, _guests, _root = _run(tmp_path, guests=Guests(change={"identities": change}))
    assert record["incomplete_cause"] == "admission_identities"
    assert [kind for kind, _args in engine.created] == ["measurement-requests"]


def test_a_wrong_removal_report_is_the_verifier_cause(tmp_path: Path) -> None:
    record, _engine, _guests, _root = _run(tmp_path, guests=Guests(change={"removal": lambda raw: raw + b" "}))
    assert record["incomplete_cause"] == "verifier_document"


def test_a_refused_measurement_is_measurement_refused(tmp_path: Path) -> None:
    record, _engine, _guests, _root = _run(tmp_path, guests=Guests(change={"measurement": _extra}))
    assert record["incomplete_cause"] == "measurement_refused"


def test_a_measurement_for_another_commitment_is_measurement_refused(tmp_path: Path) -> None:
    def other(raw: bytes) -> bytes:
        value = json.loads(raw)
        value["commitment_sha256"] = "0" * 64
        return canonical(value)

    record, _engine, _guests, _root = _run(tmp_path, guests=Guests(change={"measurement": other}))
    assert record["incomplete_cause"] == "measurement_refused"


def test_a_leftover_volume_is_cleanup_unverified(tmp_path: Path) -> None:
    guests = Guests()
    engine = FakeEngine(tmp_path, guests.programs())
    engine.leak = True
    record, _engine, _guests, _root = _run(tmp_path, guests=guests, engine=engine)
    assert record["incomplete_cause"] == "cleanup_unverified" and record["measurement"] is None


def test_a_killed_controller_writes_no_record_and_keeps_its_run_root(tmp_path: Path) -> None:
    guests = Guests()

    def interrupted(paths: dict[str, Path], command: list[str]) -> int:
        raise KeyboardInterrupt

    programs = guests.programs() | {"worker": interrupted}
    engine = FakeEngine(tmp_path, programs)
    root = tmp_path / "run"
    root.mkdir(mode=0o700)
    with pytest.raises(BaseException) as caught:
        controller.run_diagnostic(authority(), engine=engine.callbacks(), host=FakeHost().host(), root=root)
    assert isinstance(caught.value, KeyboardInterrupt) or "KeyboardInterrupt" in repr(caught.value)
    assert not (root / "record.json").exists() and root.is_dir()
    # The volume it was using is left for the documented manual cleanup; the next run's census refuses on it.
    assert engine.census()[1]


def test_the_controller_never_decodes_a_case_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import retrieval_w5_matched_inputs as inputs

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the controller decoded a case")

    monkeypatch.setattr(inputs, "load_matched_input", refuse)
    record, _engine, _guests, _root = _run(tmp_path)
    assert record["measurement"] is not None


# Rendering and the created-container checks.


def _roots(base: Path, names: tuple[str, ...]) -> dict[str, Path]:
    base.mkdir(mode=0o700, exist_ok=True)
    return {name: _private(base, name.strip("/").replace("/", "-") or "root") for name in names}


def _worker(tmp_path: Path) -> tuple[tuple[str, ...], dict[str, Path], Path, str, tuple[str, ...]]:
    mounts = _roots(tmp_path / "worker", ("/source", "/control", "/model", "/request", "/admission"))
    placeholder = _private(tmp_path / "worker", "placeholder")
    volume = "cloe-w5-diag-response-document-" + "0" * 32
    command = ("-I", "-B", "-c", "print(1)", "sha256:" + "1" * 64, "sha256:" + "2" * 64, "sha256:" + "3" * 64)
    return worker_arguments(runtime(), command, mounts, placeholder=placeholder, volume=volume), mounts, \
        placeholder, volume, command


def test_the_worker_argv_is_the_model_roles_except_the_one_response_element(tmp_path: Path) -> None:
    args, mounts, placeholder, volume, command = _worker(tmp_path)
    frozen = role_create_arguments(runtime(), "model", command, {**mounts, "/response": placeholder})
    differing = [index for index, (left, right) in enumerate(zip(args, frozen, strict=True)) if left != right]
    assert len(differing) == 1 and frozen[differing[0] - 1] == "--mount"
    assert args[differing[0]] == f"type=volume,src={volume},dst=/response,volume-nocopy=true"
    check_create_arguments("worker-document", args)
    with pytest.raises(ValueError):
        check_create_arguments("worker-query", args)
    with pytest.raises(ValueError):
        check_create_arguments("measurement-requests", args)


def _worker_row(tmp_path: Path):
    args, mounts, placeholder, volume, command = _worker(tmp_path)
    row = synthesize("e" * 64, "cloe-w5-diag-worker-document-" + "0" * 32, args, {volume: tmp_path})
    backings = measure_role_backings("model", {**mounts, "/response": placeholder})
    options = dict(volume=volume, placeholder=placeholder, identifier="e" * 64, runtime=runtime(), command=command,
                   mounts=mounts, expected_backings=backings)
    return row, options


def test_the_check_owned_role_variant_accepts_exactly_the_volume_difference(tmp_path: Path) -> None:
    row, options = _worker_row(tmp_path)
    check_diagnostic_worker(row, **options)


def _volume_row(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    host = next(item for item in row["HostConfig"]["Mounts"] if item["Target"] == "/response")
    found = next(item for item in row["Mounts"] if item["Destination"] == "/response")
    return host, found


@pytest.mark.parametrize("change", [
    lambda row, tmp: _volume_row(row)[0].update(Type="bind", Source=str(tmp)),
    lambda row, tmp: _volume_row(row)[0].update(Source="cloe-w5-diag-response-document-" + "1" * 32),
    lambda row, tmp: _volume_row(row)[1].update(Name="cloe-w5-diag-response-document-" + "1" * 32),
    lambda row, tmp: _volume_row(row)[0].update(VolumeOptions={}),
    lambda row, tmp: _volume_row(row)[0].update(ReadOnly=True),
    lambda row, tmp: _volume_row(row)[1].update(RW=False),
    lambda row, tmp: _volume_row(row)[1].update(Driver="other"),
    lambda row, tmp: row["HostConfig"].update(NetworkMode="bridge"),
    lambda row, tmp: row["HostConfig"]["Mounts"].append(
        {"Type": "volume", "Source": "cloe-w5-diag-response-query-" + "1" * 32, "Target": "/extra",
         "VolumeOptions": {"NoCopy": True}}),
    lambda row, tmp: row["HostConfig"].update(CapAdd=["CAP_CHOWN"]),
])
def test_the_variant_refuses_any_other_difference(tmp_path: Path, change) -> None:
    row, options = _worker_row(tmp_path)
    change(row, tmp_path)
    with pytest.raises(ValueError):
        check_diagnostic_worker(row, **options)


def _guest(tmp_path: Path, kind: str):
    command: tuple[str, ...] = ("-I", "-B", "-c", "print(1)", "sha256:" + "1" * 64, "requests")
    if kind == "measurement":
        mounts = _roots(tmp_path / kind, ("/source", "/controls", "/evaluator", "/publications", "/postgres-config",
                                          "/input", "/output"))
        args, volume, network = measurement_arguments(runtime(), command, mounts, database=DATABASE), None, \
            "container:" + DATABASE
    elif kind == "verifier":
        mounts = _roots(tmp_path / kind, ("/source", "/request", "/output"))
        volume = "cloe-w5-diag-response-query-" + "0" * 32
        args, network = verifier_arguments(runtime(), command, mounts, volume=volume), "none"
    else:
        mounts, volume = {}, "cloe-w5-diag-response-query-" + "0" * 32
        args, network = init_arguments(runtime(), volume=volume), "none"
        command = args[args.index("-I"):]
    row = synthesize("e" * 64, "cloe-w5-diag-x-" + "0" * 32, args, {volume: tmp_path} if volume else {})
    return args, row, dict(kind=kind, identifier="e" * 64, runtime=runtime(), command=command, mounts=mounts,
                           network=network, volume=volume)


def test_p_joins_only_the_database_namespace_and_mounts_no_volume(tmp_path: Path) -> None:
    args, row, options = _guest(tmp_path, "measurement")
    check_create_arguments("measurement-requests", args)
    check_diagnostic_guest(row, **options)
    assert args[args.index("--network") + 1] == "container:" + DATABASE
    assert not any(value.startswith("type=volume") for value in args)
    for network in ("bridge", "host", "none", "container:" + "f" * 64):
        changed = copy.deepcopy(row)
        changed["HostConfig"]["NetworkMode"] = network
        with pytest.raises(ValueError):
            check_diagnostic_guest(changed, **options)
    with pytest.raises(ValueError):
        check_diagnostic_guest(row, **options | {"volume": "cloe-w5-diag-response-query-" + "0" * 32})
    bridged = tuple("bridge" if value == "container:" + DATABASE else value for value in args)
    with pytest.raises(ValueError):
        check_create_arguments("measurement-requests", bridged)


def test_the_verifier_runs_as_the_worker_with_no_network_and_its_own_volume(tmp_path: Path) -> None:
    args, row, options = _guest(tmp_path, "verifier")
    check_create_arguments("verifier-query", args)
    check_diagnostic_guest(row, **options)
    assert row["Config"]["User"] == f"{UID}:{GID}" and row["HostConfig"]["NetworkMode"] == "none"
    with pytest.raises(ValueError):
        check_create_arguments("verifier-document", args)
    changed = copy.deepcopy(row)
    changed["Config"]["User"] = "0:0"
    with pytest.raises(ValueError):
        check_diagnostic_guest(changed, **options)


def test_the_init_container_has_only_chown_no_network_and_only_the_volume(tmp_path: Path) -> None:
    args, row, options = _guest(tmp_path, "init")
    check_create_arguments("init-query", args)
    check_diagnostic_guest(row, **options)
    assert row["Config"]["User"] == "0:0" and row["HostConfig"]["CapAdd"] == ["CAP_CHOWN"]
    assert row["HostConfig"]["ReadonlyRootfs"] is True and row["HostConfig"]["CapDrop"] == ["ALL"]
    assert [mount["Type"] for mount in row["Mounts"]] == ["volume"]
    for change in ({"CapAdd": ["CAP_CHOWN", "CAP_DAC_OVERRIDE"]}, {"CapAdd": None}, {"ReadonlyRootfs": False},
                   {"NetworkMode": "bridge"}):
        changed = copy.deepcopy(row)
        changed["HostConfig"].update(change)
        with pytest.raises(ValueError):
            check_diagnostic_guest(changed, **options)


def test_the_init_program_sets_mode_then_owner_and_never_lists_after_chown() -> None:
    lines = INIT_PROGRAM.splitlines()
    assert lines.index("os.chmod(path,0o700)") < lines.index("os.chown(path,uid,gid)")
    assert not any("listdir" in line for line in lines[lines.index("os.chown(path,uid,gid)"):])
