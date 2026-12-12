"""Unit tests for the W8 native AMD64 preflight, owned containers, receipts and redaction (no Docker)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[6]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ci import w8_native_amd64 as amd64
from ci import w8_native_amd64_containers as docker
from ci import w8_native_amd64_server as server
from ci.w8_native_amd64_containers import ContainerError

NATIVE = {"uname_machine": "x86_64", "platform_machine": "x86_64", "system": "Linux", "runner_os": "Linux",
          "runner_arch": "X64", "engine_architecture": "x86_64", "binfmt_handlers": ["qemu-aarch64"]}
CONFIG = "sha256:" + "a" * 64
PIN = {"manifest": "sha256:" + "b" * 64, "config": CONFIG, "rootfs": ["sha256:" + "c" * 64]}


class FakeDocker:
    """A tiny in-memory Docker CLI: images, labelled containers and removal."""

    def __init__(self, *, arch: str = "amd64", cached: bool = True, leak: bool = False) -> None:
        self.arch, self.cached, self.leak = arch, cached, leak
        self.containers: dict[str, str] = {}
        self.calls: list[list[str]] = []
        self.counter = 0

    def _image(self) -> list[dict[str, Any]]:
        return [{"Id": CONFIG, "Os": "linux", "Architecture": self.arch, "RootFS": {"Layers": PIN["rootfs"]}}]

    def __call__(self, argv: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        args = argv[5:]
        self.calls.append(args)
        out, code = b"", 0
        if args[:2] == ["image", "inspect"]:
            code = 0 if self.cached else 1
            out = json.dumps(self._image()).encode() if self.cached else b""
        elif args[:2] == ["image", "pull"]:
            self.cached = True
        elif args[0] == "ps":
            label = args[-1].split("=", 2)[-1] if "--filter" in args else None
            out = "\n".join(ident for ident, owner in self.containers.items()
                            if label is None or owner == label).encode()
        elif args[0] == "create":
            self.counter += 1
            ident = f"{self.counter:064x}"
            self.containers[ident] = args[args.index("--label") + 1].split("=", 1)[1]
            out = ident.encode()
        elif args[:2] == ["container", "inspect"]:
            ident = args[2]
            code = 0 if ident in self.containers else 1
            out = json.dumps([{"Id": ident, "Config": {"Labels": {docker.LABEL_KEY: self.containers.get(ident)}}}
                              ]).encode() if code == 0 else b""
        elif args[0] == "logs":
            out = b"log-line\n"
        elif args[0] == "rm" and not self.leak:
            self.containers.pop(args[-1], None)
        elif args[0] == "info":
            out = f"linux {self.arch}".encode()
        return subprocess.CompletedProcess(argv, code, out, b"")


def _engine(fake: FakeDocker, tmp_path: Path) -> docker.Engine:
    return docker.Engine("docker", tmp_path, runner=fake)


def test_native_host_passes_and_each_emulation_or_foreign_signal_refuses() -> None:
    assert amd64.host_refusal(NATIVE) is None
    for key, value, reason in (
        ("uname_machine", "aarch64", "host_not_native_x86_64"), ("platform_machine", "arm64", "host_not_native_x86_64"),
        ("runner_os", "macOS", "host_not_linux"), ("runner_arch", "ARM64", "runner_not_x64"),
        ("engine_architecture", "aarch64", "engine_not_native_amd64"),
        ("engine_architecture", "unavailable:docker_unavailable", "engine_not_native_amd64"),
        ("binfmt_handlers", ["qemu-x86_64"], "x86_64_emulation_registered"),
    ):
        assert amd64.host_refusal(NATIVE | {key: value}) == reason


def test_binfmt_handlers_list_registered_names_only(tmp_path: Path) -> None:
    for name in ("register", "status", "qemu-x86_64", "python3.12"):
        (tmp_path / name).write_text("", encoding="utf-8")
    assert amd64.binfmt_handlers(tmp_path) == ["python3.12", "qemu-x86_64"]
    assert amd64.binfmt_handlers(tmp_path / "absent") == []


def _native_host(monkeypatch: Any, fake: FakeDocker, tmp_path: Path, handlers: list[str]) -> None:
    monkeypatch.setattr(amd64.os, "uname", lambda: SimpleNamespace(machine="x86_64"))
    monkeypatch.setattr(amd64.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(amd64.platform, "system", lambda: "Linux")
    monkeypatch.setattr(amd64, "_engine", lambda _state: _engine(fake, tmp_path))
    monkeypatch.setattr(amd64, "binfmt_handlers", lambda: handlers)


def test_preflight_always_writes_its_observations(tmp_path: Path, monkeypatch: Any) -> None:
    env = {"RUNNER_OS": "Linux", "RUNNER_ARCH": "X64", "CANDIDATE_SHA": "c" * 40}
    _native_host(monkeypatch, FakeDocker(), tmp_path, [])
    receipt = amd64.preflight(tmp_path / "state", tmp_path / "ok", env)
    assert receipt["status"] == "passed" and receipt["identity"]["candidate"] == "c" * 40
    _native_host(monkeypatch, FakeDocker(arch="aarch64"), tmp_path, ["qemu-x86_64"])
    with pytest.raises(amd64.Refused, match="engine_not_native_amd64"):
        amd64.preflight(tmp_path / "state", tmp_path / "bad", env)
    written = json.loads((tmp_path / "bad/preflight-receipt.json").read_text(encoding="utf-8"))
    assert written["status"] == "refused" and written["observed"]["binfmt_handlers"] == ["qemu-x86_64"]
    assert written["observed"]["engine_architecture"].startswith("unavailable:")


def test_guarded_records_one_refusal_and_keeps_an_existing_receipt(tmp_path: Path) -> None:
    def boom() -> dict[str, Any]:
        raise subprocess.TimeoutExpired("docker", 1)

    assert amd64.guarded("server", tmp_path, boom, {}) == 2
    assert json.loads((tmp_path / "server-receipt.json").read_text(encoding="utf-8"))["reason"] == "TimeoutExpired"
    (tmp_path / "local-receipt.json").write_text('{"status": "refused", "reason": "kept"}\n', encoding="utf-8")
    assert amd64.guarded("local", tmp_path, lambda: (_ for _ in ()).throw(amd64.Refused("x")), {}) == 2
    assert json.loads((tmp_path / "local-receipt.json").read_text(encoding="utf-8"))["reason"] == "kept"
    assert amd64.guarded("prepare", tmp_path, lambda: {}, {}) == 0


def test_ensure_image_uses_the_exact_pin_and_pulls_only_on_a_miss(tmp_path: Path) -> None:
    cached = FakeDocker()
    assert docker.ensure_image(_engine(cached, tmp_path), "docker.io/library/python", PIN)["pulled"] is False
    assert not any(call[:2] == ["image", "pull"] for call in cached.calls)
    missing = FakeDocker(cached=False)
    record = docker.ensure_image(_engine(missing, tmp_path), "docker.io/library/python", PIN)
    assert record["pulled"] is True
    assert ["image", "pull", "--platform", "linux/amd64", f"docker.io/library/python@{PIN['manifest']}"] \
        in missing.calls
    with pytest.raises(ContainerError, match="image_platform"):
        docker.ensure_image(_engine(FakeDocker(arch="arm64"), tmp_path), "docker.io/library/python", PIN)
    with pytest.raises(ContainerError, match="image_config"):
        docker.ensure_image(_engine(FakeDocker(), tmp_path), "x", PIN | {"config": "sha256:" + "d" * 64})
    with pytest.raises(ContainerError, match="image_rootfs"):
        docker.ensure_image(_engine(FakeDocker(), tmp_path), "x", PIN | {"rootfs": []})


def test_engine_platform_refuses_a_foreign_engine(tmp_path: Path) -> None:
    assert docker.engine_platform(_engine(FakeDocker(arch="x86_64"), tmp_path))["architecture"] == "x86_64"
    with pytest.raises(ContainerError, match="engine_not_native_amd64"):
        docker.engine_platform(_engine(FakeDocker(arch="aarch64"), tmp_path))


def test_owned_containers_are_label_bound_and_removal_is_proven(tmp_path: Path) -> None:
    fake = FakeDocker()
    owner = docker.OwnedContainers(_engine(fake, tmp_path), "local")
    ident = owner.create("--network", "none", CONFIG)
    create = next(call for call in fake.calls if call[0] == "create")
    assert create[:5] == ["create", "--pull", "never", "--platform", "linux/amd64"]
    assert owner.inspect(ident)["Id"] == ident
    assert owner.remove_all() == {ident: (b"log-line\n", b"")}
    assert fake.containers == {} and ["rm", "-fv", ident] in fake.calls

    leaking = FakeDocker(leak=True)
    owner = docker.OwnedContainers(_engine(leaking, tmp_path), "server")
    owner.create(CONFIG)
    with pytest.raises(ContainerError, match="owned_container_remains"):
        owner.remove_all()

    foreign = FakeDocker()
    owner = docker.OwnedContainers(_engine(foreign, tmp_path), "server")
    foreign.containers["f" * 64] = owner.label
    with pytest.raises(ContainerError, match="unattributed_owned_container"):
        owner.remove_all()


def test_redaction_and_bounded_logs_never_retain_the_secret() -> None:
    secret = "s3cr3t-password"
    record = docker.bounded(f"conn password={secret}\n".encode() * 3, (secret, ""))
    assert secret not in record["text"] and "[redacted]" in record["text"] and record["truncated"] is False
    large = docker.bounded(b"x" * 1000 + secret.encode() + b"y" * 1000, (secret,), limit=100)
    assert large["truncated"] is True and len(large["text"]) < 200 and large["bytes"] == 2000 + len(secret)


def _worker(**changes: Any) -> bytes:
    row = {"architecture": "x86_64", "python": "3.12.16", "version": "0.1.0", "candidate_refresh_generation": 2,
           **{field: True for field in amd64.TRUE_FIELDS}} | changes
    return b"noise\n" + json.dumps(row).encode() + b"\n"


def test_worker_result_requires_native_version_and_every_assertion() -> None:
    assert amd64.worker_result(_worker(), "0.1.0")["architecture"] == "x86_64"
    for changes, reason in (({"architecture": "aarch64"}, "worker_native"), ({"python": "3.13.1"}, "worker_native"),
                            ({"version": "0.0.4"}, "worker_version"), ({"source_blind": False}, "worker_assertions")):
        with pytest.raises(amd64.Refused, match=reason):
            amd64.worker_result(_worker(**changes), "0.1.0")
    with pytest.raises(amd64.Refused, match="worker_output_missing"):
        amd64.worker_result(b"no json\n", "0.1.0")


def test_image_pins_are_the_amd64_policy_and_the_payload_python_config() -> None:
    pins = amd64.image_pins(REPO_ROOT)
    from common_lore_index.runtime.python_payload import PYTHON_31216_AMD64_CONFIG

    assert pins["python312"]["config"] == PYTHON_31216_AMD64_CONFIG
    assert set(pins) == {"postgres", "python312"}
    assert all(pin["manifest"].startswith("sha256:") and pin["rootfs"] for pin in pins.values())


def test_write_json_never_overwrites(tmp_path: Path) -> None:
    amd64.write_json(tmp_path, "a.json", {"b": 1})
    with pytest.raises(FileExistsError):
        amd64.write_json(tmp_path, "a.json", {"b": 2})


def test_server_events_and_owned_inputs(tmp_path: Path) -> None:
    raw = b'{"event": "cloe-w8-python-floor", "machine": "x86_64"}\nnot json\n{broken\n{"other": 1}\n'
    assert server.events(raw) == [{"event": "cloe-w8-python-floor", "machine": "x86_64"}]
    owned = server.owned_inputs(tmp_path)
    assert owned["wrapper"].read_bytes() == server.WRAPPER and owned["wrapper"].stat().st_mode & 0o777 == 0o555
    assert owned["marker"].read_bytes() == server.MARKER
    assert server.REQUIRED_EVENTS[0] == "cloe-w8-python-floor" and len(set(server.REQUIRED_EVENTS)) == 9


def test_local_records_the_reason_of_an_unexpected_failure_such_as_a_timeout(tmp_path: Path, monkeypatch: Any) -> None:
    def timeout(*_args: Any) -> Any:
        raise subprocess.TimeoutExpired("docker", 900)

    monkeypatch.setattr(amd64, "load_prepared", lambda _state: {"inventory_baseline": []})
    monkeypatch.setattr(amd64, "_engine", lambda _state: object())
    monkeypatch.setattr(amd64.docker, "engine_platform", lambda _engine: {"architecture": "x86_64"})
    monkeypatch.setattr(amd64.docker, "OwnedContainers", lambda *_args: object())
    monkeypatch.setattr(amd64, "verified_kit", timeout)
    assert amd64.guarded("local", tmp_path, lambda: amd64.local(tmp_path, tmp_path, tmp_path, {}), {}) == 2
    receipt = json.loads((tmp_path / "local-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "refused" and receipt["reason"] == "TimeoutExpired"
    assert amd64.reason_of(amd64.Refused("kit_digest")) == "kit_digest"
