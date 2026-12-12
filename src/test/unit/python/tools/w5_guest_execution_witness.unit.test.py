"""Witness the guards that ADR 0066's verified guest execution recipe admits (CI175-FIXES3).

Each admitted ``run_path``, ``exec(compile(...))`` or locked ``import_module`` site runs only after a digest guard.
These tests drive the real guards with tampered bytes and prove the dynamic call is never reached. The startup
tests report the temporary directory as a read-only mount so that refusal comes from the digest comparison, not
from the earlier mount check. The ``main()`` tests only prove that no dynamic call follows a refused precondition;
the ``verify_source`` and ``verify_capsule`` tests prove the digest refusal itself.
"""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest

import w5_generated_supervisor_startup
import w5_model_worker_preimport
import w5_native_qualification_startup
import w5_role_source_bootstrap

STARTUPS = (w5_generated_supervisor_startup, w5_native_qualification_startup)


def _never(*_args: object, **_kwargs: object) -> None:
    raise AssertionError("dynamic execution reached past a refused guard")


def _pin(raw: bytes) -> str:
    return "sha256:" + sha256(raw).hexdigest()


def _read_only_mounts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "fstatvfs", lambda _descriptor: SimpleNamespace(f_flag=os.ST_RDONLY))


@pytest.mark.parametrize("owner", STARTUPS, ids=lambda module: module.__name__)
def test_startup_refuses_a_tampered_verifier_before_run_path(owner: ModuleType, tmp_path: Path,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    _read_only_mounts(monkeypatch)
    inputs = tmp_path.resolve()
    verifier = inputs / "owner/verify-source.py"
    verifier.parent.mkdir()
    (inputs / "owner/source").mkdir()
    verifier.write_bytes(b"def verify_publisher_source(*_args):\n    return None\n")
    monkeypatch.setattr(owner, "INPUTS", inputs)
    monkeypatch.setattr(owner, "run_path", _never)
    monkeypatch.setattr(sys, "executable", str(owner.VENV / "bin/python"))
    bundle = {"owner_verifier_sha256": sha256(b"pinned verifier").hexdigest(), "owner_source_sha256": "0" * 64}
    with pytest.raises(ValueError, match="^generated supervisor input digest$"):
        owner.run_verified(bundle, b"{}", "sha256:" + "0" * 64)


@pytest.mark.parametrize("owner", STARTUPS, ids=lambda module: module.__name__)
def test_startup_guard_refuses_drifted_bytes(owner: ModuleType, tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    _read_only_mounts(monkeypatch)
    program = tmp_path.resolve() / "program.py"
    program.write_bytes(b"deliver_pin = None\n")
    assert owner.verified(program, sha256(b"deliver_pin = None\n").hexdigest(), 64 * 1024) == b"deliver_pin = None\n"
    with pytest.raises(ValueError, match="^generated supervisor input digest$"):
        owner.verified(program, sha256(b"other bytes").hexdigest(), 64 * 1024)
    with pytest.raises(ValueError, match="generated supervisor input pin"):
        owner.verified(program, "not-a-digest", 64 * 1024)


def test_role_source_bootstrap_refuses_a_tampered_manifest() -> None:
    manifest = json.dumps({"entry/rank.py": _pin(b"rank")}, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ValueError, match="w5_role_capsule_manifest"):
        w5_role_source_bootstrap.verify_source(Path("/source"), manifest + b" ", _pin(manifest), "rank")
    with pytest.raises(ValueError, match="w5_role_capsule_manifest"):
        w5_role_source_bootstrap.verify_source(Path("/source"), manifest, _pin(manifest), "owner")


def test_role_source_bootstrap_main_refuses_before_exec(monkeypatch: pytest.MonkeyPatch,
                                                        capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(w5_role_source_bootstrap, "exec", _never, raising=False)
    monkeypatch.setattr(w5_role_source_bootstrap, "compile", _never, raising=False)
    monkeypatch.setattr(sys, "argv", ["bootstrap", "rank", "sha256:" + "0" * 64])
    assert w5_role_source_bootstrap.main() == 2
    assert capsys.readouterr().err == "w5_role_source_preimport_refused\n"


def test_model_worker_refuses_a_tampered_capsule(tmp_path: Path) -> None:
    manifest = json.dumps({w5_model_worker_preimport.ENTRY: _pin(b"worker")}, sort_keys=True,
                          separators=(",", ":")).encode()
    with pytest.raises(ValueError, match="w5_worker_manifest"):
        w5_model_worker_preimport.verify_capsule(tmp_path, manifest, _pin(manifest + b"\n"))
    (tmp_path / "stray.py").write_bytes(b"")
    with pytest.raises(ValueError, match="w5_worker_source_census"):
        w5_model_worker_preimport.verify_capsule(tmp_path, manifest, _pin(manifest))


def test_model_worker_main_refuses_before_locked_imports_or_exec(monkeypatch: pytest.MonkeyPatch,
                                                                 capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(w5_model_worker_preimport, "run_verified_worker", _never)
    monkeypatch.setattr(w5_model_worker_preimport, "prepare_dependencies", _never)
    monkeypatch.setattr(sys, "argv", ["preimport", "sha256:" + "0" * 64])
    assert w5_model_worker_preimport.main() == 2
    assert capsys.readouterr().err == "w5_worker_preimport_refused\n"
