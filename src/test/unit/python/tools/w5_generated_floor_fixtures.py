"""Generated ``F5`` floors for the W5 recovery R7 tests; synthetic archives only, no Docker.

``F5Run`` is R3b's ``FloorRun`` with a ready fit and two lexical entries for the first file, so the real held-out
``run_matched_ranking`` ends ``inconclusive_floor`` with exactly ``F5_multi_entry_file`` (the condition NATIVE10-A's
generated cohort is built to raise). ``floor_qualified_record`` drives the real sequential supervisor and R3b
witness, then the host's ``accept_floor_terminal``, and returns the runner-written FLOOR-QUALIFIED bytes.

``startup_output`` is what G's guest prints for a witness: the inner module's rank-terminal frame, then the unchanged
startup's TERMINAL line. ``OuterEngine`` is the closed outer engine the real host supervisor and stage driver read it
from; it prints those lines after one chosen stage's delivery and exits.
"""

from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
from pathlib import Path
from typing import Any

from common_lore_index_test_support.retrieval_w5_matched_fixture import ready_fit
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
from src.test.unit.python.tools.w5_rank_evidence_fixtures import identity
from src.test.unit.python.tools.w5_rank_floor_fixtures import FloorRun, supervise_floor
from w5_generated_supervisor_envelope import _QUALIFICATION_MEMBERS, _QUALIFICATION_PHASE, RANK_EVIDENCE, TMPFS
from w5_native_qualification_attempt import FLOOR_STAGES
from w5_native_qualification_floor import accept_floor_terminal
from w5_native_qualification_observation import OBSERVATION
from w5_native_qualification_stage_frames import (
    _STAGE_FIELDS, make_stage_frame, rank_terminal_line, read_rank_terminal_frame, write_rank_terminal_frame,
)
from w5_rank_evidence_custody import RankEvidence, copy_rank_evidence

PIN = "sha256:" + "9" * 64
IDENTIFIER = "a" * 64


class F5Run(FloorRun):
    """A ready fit and two lexical entries for the first file: ``inconclusive_floor`` with exactly ``F5``."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path, make_fit=ready_fit)
        capture = self.generated.postgres.capture
        rows = list(capture.files)
        rows[0] = replace(rows[0], lexical_entries=2)
        self.generated.postgres.capture = replace(capture, files=tuple(rows))

    @property
    def commitment(self) -> str:
        return digest_json(asdict(self.plan.commitment))

    def copy_to(self, root: Path) -> RankEvidence:
        """The owner's persisted copies, as the guest writes them into the ``rank-evidence`` input."""
        return copy_rank_evidence(evidence_root=root, evidence_identity=identity(root), attempt=self.attempt,
                                  attempt_identity=identity(self.attempt), authority=self.authority,
                                  authority_identity=identity(self.authority), plan_sha256=self.digest)


def rank_terminal(record: bytes, bundle_sha256: str) -> dict[str, Any]:
    """The host's reading of the startup's rank-terminal frame for ``record``."""
    line = rank_terminal_line(record, bundle_sha256=bundle_sha256)
    assert line is not None
    frame = read_rank_terminal_frame(line, bundle_sha256=bundle_sha256)
    assert frame is not None
    return frame


def floor_qualified_record(tmp_path: Path, monkeypatch: Any, *, bundle_sha256: str) -> tuple[bytes, F5Run]:
    """A genuine FLOOR-QUALIFIED record for ``bundle_sha256`` and the run behind it."""
    run = F5Run(tmp_path)
    record = supervise_floor(run, monkeypatch)
    raw = accept_floor_terminal(
        rank_terminal(record, bundle_sha256), bundle_sha256=bundle_sha256, approved=list(FLOOR_STAGES),
        expected_floor=True, rank_plan_sha256="sha256:" + run.digest, rank_observation_sha256="7" * 64,
        evidence_root=run.evidence, evidence_identity=identity(run.evidence), commitment_sha256=run.commitment)
    return raw, run


# The startup's TERMINAL statement, verbatim; ``test_the_startup_is_unchanged_and_prints_this_terminal`` pins it.
STARTUP_TERMINAL = (
    'print(json.dumps({"schema": "cloe-w5-generated-supervisor-terminal-v1", "bundle_sha256": bundle_pin,\n'
    '                      "terminal_sha256": sha256(terminal).hexdigest(), "terminal_bytes": len(terminal)}), '
    'flush=True)')


def startup_output(record: bytes, bundle: str, *, terminal: bytes | None = None) -> bytes:
    """The frame the inner module writes, then the line the startup prints for the returned ``terminal`` bytes."""
    stream = io.BytesIO()
    write_rank_terminal_frame(record, bundle_sha256=bundle, stream=stream)
    terminal = record if terminal is None else terminal
    return stream.getvalue() + (json.dumps({
        "schema": "cloe-w5-generated-supervisor-terminal-v1", "bundle_sha256": bundle,
        "terminal_sha256": sha256(terminal).hexdigest(), "terminal_bytes": len(terminal)}) + "\n").encode()


def publication_line(source, cohort, owner_plan) -> bytes:
    return canonical_bytes({"schema": OBSERVATION, "source": list(source), "cohort_sha256": cohort,
                            "owner_plan_sha256": owner_plan, "recipe_sha256": PIN, "catalog_sha256": PIN,
                            "endpoint_sha256": PIN, "route_sha256": PIN}) + b"\n"


def stage_lines(publication_line: bytes, launch: str) -> dict[str, bytes]:
    publication = digest_bytes(publication_line[:-1])
    previous, lines = publication, {}
    for stage in ("activation", "rank", "model", "grade"):
        observed = dict.fromkeys(_STAGE_FIELDS[stage], PIN)
        if "launch_sha256" in observed:
            observed["launch_sha256"] = launch
        raw = make_stage_frame(stage, publication_sha256=publication, previous_sha256=previous, observed=observed)
        previous = digest_bytes(raw)
        lines[stage] = raw + b"\n"
    return lines


class OuterEngine:
    """The closed outer engine: after the ``after`` stage's delivery it prints ``final`` and exits."""

    def __init__(self, root: Path, inputs: dict, *, bundle: str, grant: str, image: str, source, cohort: str,
                 owner_plan: str, launch: str, after: str, final: bytes | None, exit_status: int = 0, persist=None,
                 partial: bool = False) -> None:
        self.mounts = [{"Type": "bind", "Target": "/inputs/" + target, "Source": str(inputs[key]), "ReadOnly": True,
                        "BindOptions": {"Propagation": "rprivate", "ReadOnlyForceRecursive": True}}
                       for key, (target, _directory) in _QUALIFICATION_MEMBERS.items()]
        self.mounts.append({"Type": "bind", "Target": "/rank-evidence", "Source": str(inputs[RANK_EVIDENCE]),
                            "BindOptions": {"Propagation": "rprivate"}})
        self.bundle, self.grant, self.image, self.after, self.final = bundle, grant, image, after, final
        self.exit_status, self.persist, self.partial = exit_status, persist, partial
        self.evidence = inputs[RANK_EVIDENCE]
        self.frame = publication_line(source, cohort, owner_plan)
        self.lines = stage_lines(self.frame, launch)
        self.state: str | None = None
        self.stream, self.name = b"", ""
        self.events: list[str] = []
        self.deliveries: list[str] = []

    def advance(self, stage: str) -> None:
        if stage == self.after and self.final is None:
            self.stream += self.lines[("publication", "activation", "rank", "model", "grade")[
                ("publication", "activation", "rank", "model", "grade").index(stage) + 1]] + b"{}\n"
            return
        if stage == self.after:
            assert self.final is not None
            if self.persist is not None:
                self.persist(self.evidence)
            self.stream += self.final[:-1] if self.partial else self.final
            self.state = "exited"
            return
        order = ("publication", "activation", "rank", "model", "grade")
        following = order[order.index(stage) + 1]
        self.stream += self.lines[following]

    def create(self, arguments) -> str:
        self.name = arguments[list(arguments).index("--name") + 1]
        self.state = "created"
        self.events.append("create")
        return IDENTIFIER

    def inspect(self, value) -> dict:
        assert value == IDENTIFIER
        running = self.state == "running"
        return {
            "Id": value, "Name": "/" + self.name, "Image": self.image, "RestartCount": 0,
            "Mounts": [{"Destination": m["Target"], "Type": "bind", "Source": m["Source"], "RW": "ReadOnly" not in m}
                       for m in self.mounts],
            "Config": {"User": "", "OpenStdin": False, "Tty": False, "Env": ["LANG=C.UTF-8"],
                       "Labels": {"org.common-lore-index.phase": _QUALIFICATION_PHASE},
                       "Entrypoint": ["/usr/local/bin/python"],
                       "Cmd": ["-I", "-B", "/inputs/startup.py", self.bundle, self.grant]},
            "State": {"Status": self.state, "Pid": 12 if running else 0, "Running": running},
            "HostConfig": {
                "Mounts": self.mounts, "Tmpfs": dict(entry.split(":", 1) for entry in TMPFS),
                "NetworkMode": "none", "PortBindings": {}, "PublishAllPorts": False, "Privileged": True,
                "ReadonlyRootfs": True, "CgroupnsMode": "host", "AutoRemove": False,
                "RestartPolicy": {"Name": "no"}, "LogConfig": {"Type": "json-file"},
            },
        }

    def start(self, value) -> None:
        assert value == IDENTIFIER and self.state == "created"
        self.state, self.stream = "running", self.frame
        self.events.append("start")

    def logs(self, value) -> bytes:
        assert value == IDENTIFIER
        return b"" if self.state is None else self.stream

    def wait(self, value, *, timeout) -> int:
        assert value == IDENTIFIER and self.state == "exited"
        self.events.append("wait")
        return self.exit_status

    def stop(self, value) -> None:
        self.state = "exited"

    def remove(self, value) -> None:
        self.state = None
        self.events.append("remove")

    def deliver(self, value, bundle, grant, stage, digest, *, timeout) -> bool:
        assert (value, bundle, grant, self.state) == (IDENTIFIER, self.bundle, self.grant, "running")
        assert digest.startswith("sha256:")
        self.deliveries.append(stage)
        self.advance(stage)
        return True

    def bound(self) -> dict:
        return dict(legacy_census=lambda: set(), image_environment=lambda image: ("LANG=C.UTF-8",),
                    census=lambda: {IDENTIFIER} if self.state else set(), create=self.create, inspect=self.inspect,
                    start=self.start, wait=self.wait, stop=self.stop, logs=self.logs, remove_force=self.remove,
                    deliver_approval_pin=self.deliver, absent=lambda value: value == IDENTIFIER and self.state is None)


def outer_inputs(root: Path) -> dict:
    inputs = {}
    for key, (target, directory) in _QUALIFICATION_MEMBERS.items():
        path = root / target
        if directory:
            path.mkdir(mode=0o700)
        else:
            path.write_text(key)
        inputs[key] = path
    inputs[RANK_EVIDENCE] = root / RANK_EVIDENCE
    inputs[RANK_EVIDENCE].mkdir(mode=0o700)
    return inputs
