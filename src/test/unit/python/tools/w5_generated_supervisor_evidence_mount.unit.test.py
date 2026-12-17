"""Prove the qualification envelope's one writable bind, ``rank-evidence`` (W5 recovery R3a, spec section 3.3).

The render emits exactly one read-write bind, at ``/rank-evidence`` outside ``/inputs``, only for a fresh, empty,
private host directory; every other member stays a recursively read-only ``/inputs`` bind and the generated-execution
render is unchanged. The realized check accepts exactly that row and refuses any other writable surface. No Docker.
"""

from pathlib import Path

import pytest

import w5_generated_supervisor_envelope as envelope
from w5_generated_supervisor_envelope import (
    MEMBERS, RANK_EVIDENCE, RANK_EVIDENCE_TARGET, TMPFS, _QUALIFICATION_MEMBERS, _QUALIFICATION_PHASE,
)

NAME = "cloe-w5-supervisor-" + "1" * 32
IDENTIFIER = "2" * 64
IMAGE = "sha256:" + "3" * 64
BUNDLE, GRANT = "4" * 64, "5" * 64
ENVIRONMENT = ("LANG=C.UTF-8",)


def _inputs(root: Path, members=_QUALIFICATION_MEMBERS, evidence=True) -> dict[str, Path]:
    inputs = {}
    for key, (target, directory) in members.items():
        path = root / target
        if directory:
            path.mkdir(mode=0o700)
        else:
            path.write_text(key)
        inputs[key] = path
    if evidence:
        inputs[RANK_EVIDENCE] = root / RANK_EVIDENCE
        inputs[RANK_EVIDENCE].mkdir(mode=0o700)
    return inputs


def _render(root: Path, inputs):
    return envelope.render_qualification_supervisor(root=root, inputs=inputs, image=IMAGE, bundle_sha256=BUNDLE,
                                                    grant_sha256=GRANT, name=NAME)


def _mounts(arguments) -> list[str]:
    return [arguments[index + 1] for index, value in enumerate(arguments) if value == "--mount"]


def test_the_render_has_exactly_one_writable_bind_outside_inputs(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    inputs = _inputs(root)
    mounts = _mounts(_render(root, inputs))
    writable = [mount for mount in mounts if ",readonly," not in mount]
    assert writable == [f"type=bind,src={inputs[RANK_EVIDENCE]},dst=/rank-evidence,bind-propagation=rprivate"]
    assert len(mounts) == len(_QUALIFICATION_MEMBERS) + 1
    assert all(mount.endswith(",readonly,bind-propagation=rprivate,bind-recursive=readonly") and ",dst=/inputs/" in mount
               for mount in mounts if mount not in writable)


def test_the_generated_execution_render_has_no_writable_bind(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    inputs = _inputs(root, MEMBERS, evidence=False)
    arguments = envelope.render_supervisor(root=root, inputs=inputs, image=IMAGE, bundle_sha256=BUNDLE,
                                           grant_sha256=GRANT, name=NAME)
    mounts = _mounts(arguments)
    assert len(mounts) == len(MEMBERS) and all(",readonly," in mount for mount in mounts)
    with pytest.raises(ValueError, match="invalid generated supervisor envelope"):
        envelope.render_supervisor(root=root, inputs=inputs | {RANK_EVIDENCE: root / "x"}, image=IMAGE,
                                   bundle_sha256=BUNDLE, grant_sha256=GRANT, name=NAME)


@pytest.mark.parametrize(("fault", "message"), (
    ("missing", "invalid qualification rank evidence mount"),
    ("mode", "invalid qualification rank evidence mount"),
    ("file", "invalid qualification rank evidence mount"),
    ("occupied", "rank evidence mount occupied"),
    ("outside", "escaped its run root"),
    ("inside-input", "overlapping generated supervisor source mounts"),
))
def test_the_render_refuses_an_unusable_evidence_directory(tmp_path: Path, fault: str, message: str) -> None:
    root = (tmp_path / "run").resolve()
    root.mkdir()
    inputs = _inputs(root)
    evidence = inputs[RANK_EVIDENCE]
    if fault == "missing":
        del inputs[RANK_EVIDENCE]
    elif fault == "mode":
        evidence.chmod(0o755)
    elif fault == "file":
        evidence.rmdir()
        evidence.write_bytes(b"")
    elif fault == "occupied":
        (evidence / "litter").write_bytes(b"")
    elif fault == "outside":
        inputs[RANK_EVIDENCE] = tmp_path.resolve() / "outside"
        inputs[RANK_EVIDENCE].mkdir(mode=0o700)
    elif fault == "inside-input":
        inputs[RANK_EVIDENCE] = inputs["owner"] / "rank-evidence"
        inputs[RANK_EVIDENCE].mkdir(mode=0o700)
    with pytest.raises(ValueError, match=message):
        _render(root, inputs)


def _row(inputs, *, change=None):
    mounts = [{"Type": "bind", "Target": "/inputs/" + target, "Source": str(inputs[key]), "ReadOnly": True,
               "BindOptions": {"Propagation": "rprivate", "ReadOnlyForceRecursive": True}}
              for key, (target, _) in _QUALIFICATION_MEMBERS.items()]
    mounts.append({"Type": "bind", "Target": RANK_EVIDENCE_TARGET, "Source": str(inputs[RANK_EVIDENCE]),
                   "BindOptions": {"Propagation": "rprivate"}})
    if change is not None:
        change(mounts)
    return {
        "Id": IDENTIFIER, "Name": "/" + NAME, "Image": IMAGE, "RestartCount": 0,
        "Mounts": [{"Destination": m["Target"], "Type": "bind", "Source": m["Source"], "RW": not m.get("ReadOnly")}
                   for m in mounts],
        "Config": {"User": "", "OpenStdin": False, "Tty": False, "Env": list(ENVIRONMENT),
                   "Labels": {"org.common-lore-index.phase": _QUALIFICATION_PHASE},
                   "Entrypoint": ["/usr/local/bin/python"], "Cmd": ["-I", "-B", "/inputs/startup.py", BUNDLE, GRANT]},
        "State": {"Status": "exited", "Pid": 0, "Running": False},
        "HostConfig": {
            "Mounts": mounts, "Tmpfs": dict(entry.split(":", 1) for entry in TMPFS), "NetworkMode": "none",
            "PortBindings": {}, "PublishAllPorts": False, "Privileged": True, "ReadonlyRootfs": True,
            "CgroupnsMode": "host", "AutoRemove": False, "RestartPolicy": {"Name": "no"},
            "LogConfig": {"Type": "json-file"},
        },
    }


def _verify(row, inputs):
    return envelope.verify_qualification_supervisor(
        row, name=NAME, identifier=IDENTIFIER, image=IMAGE, inputs=inputs, bundle_sha256=BUNDLE,
        grant_sha256=GRANT, status="exited", environment=ENVIRONMENT)


def test_the_realized_check_accepts_the_exact_writable_row_even_after_the_copy(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    inputs = _inputs(root)
    _verify(_row(inputs), inputs)
    _verify(_row(inputs, change=lambda mounts: mounts[-1].update(ReadOnly=False)), inputs)
    # The verifier runs at created, running and exited; the persisted copies never make the row refuse.
    (inputs[RANK_EVIDENCE] / "evidence-manifest.json").write_bytes(b"{}")
    _verify(_row(inputs), inputs)


def _second_writable(inputs):
    def change(mounts):
        mounts.append({"Type": "bind", "Target": "/scratch", "Source": str(inputs["owner"].parent / "scratch"),
                       "BindOptions": {"Propagation": "rprivate"}})
    return change


@pytest.mark.parametrize("fault", (
    "second-writable", "read-only-evidence", "missing-evidence", "wrong-target", "wrong-source", "propagation",
    "writable-input"))
def test_the_realized_check_refuses_any_other_writable_surface(tmp_path: Path, fault: str) -> None:
    root = tmp_path.resolve()
    inputs = _inputs(root)
    other = root / "other"
    other.mkdir(mode=0o700)
    change = {
        "second-writable": _second_writable(inputs),
        "read-only-evidence": lambda mounts: mounts[-1].update(
            ReadOnly=True, BindOptions={"Propagation": "rprivate", "ReadOnlyForceRecursive": True}),
        "missing-evidence": lambda mounts: mounts.pop(),
        "wrong-target": lambda mounts: mounts[-1].update(Target="/inputs/rank-evidence"),
        "wrong-source": lambda mounts: mounts[-1].update(Source=str(other)),
        "propagation": lambda mounts: mounts[-1].update(BindOptions={"Propagation": "rshared"}),
        "writable-input": lambda mounts: mounts[0].update(ReadOnly=False),
    }[fault]
    with pytest.raises(ValueError, match="generated (qualification supervisor realized mounts|supervisor mount mismatch)"):
        _verify(_row(inputs, change=change), inputs)
