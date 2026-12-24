"""Generated-fixture adapter for one owned native rank interruption."""

from dataclasses import fields
from hashlib import sha256
import os
from pathlib import Path
import re
import signal

from retrieval_body_study_files import read_member
from retrieval_semantic_bridge_transport import READY_PREFIX
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedRankingTerminal
from w5_host_evidence_backing import host_evidence_identity

_PHASE = "rc010-w5-generated-execution1"
_ID = re.compile(r"[a-f0-9]{64}")
_IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
_RANK_NAME = re.compile(r"/cloe-w5-rank-[a-f0-9]{32}")
# The rank guest writes terminal v2 for every status but ranking_complete (W5 recovery spec section 3.1).
_TERMINAL_V2_KEYS = frozenset({"schema", "mode", "stage", "report", "preflight", "postflight", "detailed_preflight",
                               "floor_conditions", "technical_conditions", "measurement_sha256"})


def interrupt_owned_generated_rank(*, identifier, image, phase, rank_sha256, authority, transport, inspect):
    """Signal only the verified generated rank after its pinned reservation is visible."""
    plan = digest_value(rank_sha256)
    require_match(phase == _PHASE and _ID.fullmatch(identifier) is not None
                  and _IMAGE.fullmatch(image) is not None, "w5_generated_interrupt_scope")
    transport.await_frame(READY_PREFIX, transport.deadline)
    member = f"reservation-{plan}.json"
    reservation = read_member(authority, member, max_bytes=4096)
    expected = canonical_bytes({
        "schema": "cloe-w5-matched-reservation-v1", "plan_sha256": plan,
        "mode": "synthetic", "planned_slots": 72,
    })
    require_match(reservation == expected, "w5_generated_interrupt_reservation")

    def observe():
        item = inspect(identifier)
        state = item["State"]
        labels = item["Config"]["Labels"] or {}
        pid = state.get("Pid")
        require_match(item.get("Id") == identifier and item.get("Image") == image
                      and _RANK_NAME.fullmatch(item.get("Name", "")) is not None
                      and labels.get("org.common-lore-index.phase") == phase
                      and state.get("Running") is True and state.get("Status") == "running"
                      and type(pid) is int and pid > 1, "w5_generated_interrupt_owner")
        return item["Name"], pid

    name, pid = observe()
    pidfd_open = getattr(os, "pidfd_open")
    pidfd_send_signal = getattr(signal, "pidfd_send_signal")
    handle = pidfd_open(pid)
    try:
        proc = Path("/proc") / str(pid)
        status = (proc / "status").read_text(encoding="ascii")
        namespace = (proc / "ns/pid").stat()
        host_namespace = Path("/proc/self/ns/pid").stat()
        pid_namespace = namespace.st_dev, namespace.st_ino
        supervisor_namespace = host_namespace.st_dev, host_namespace.st_ino
        require_match(pid_namespace != supervisor_namespace
                      and any(line.startswith("NSpid:") and line.split()[-1] == "1" for line in status.splitlines())
                      and re.fullmatch(r"python3(?:\.[0-9]+)?", Path(os.readlink(proc / "exe")).name) is not None,
                      "w5_generated_interrupt_pid_identity")
        current = (proc / "ns/pid").stat()
        require_match(observe() == (name, pid) and transport.require_rank() == identifier
                      and (current.st_dev, current.st_ino) == pid_namespace
                      and read_member(authority, member, max_bytes=4096) == reservation,
                      "w5_generated_interrupt_drift")
        pidfd_send_signal(handle, signal.SIGINT)
    finally:
        os.close(handle)
    return sha256(reservation).hexdigest()



def verify_generated_interruption_terminal(*, rank_sha256, authority, grade_authority, attempt,
                                           reservation_sha256, guest_uid, expected_owners):
    """Read the closed rank refusal after the exact role owner removed the container."""
    roots = (authority, grade_authority, attempt)

    def verify_owners():
        require_match(tuple(host_evidence_identity(root, guest_uid) for root in roots) == expected_owners,
                      "w5_generated_interrupt_evidence_owner")

    verify_owners()
    plan = digest_value(rank_sha256)
    reservation = read_member(authority, f"reservation-{plan}.json", max_bytes=4096,
                              expected_sha256="sha256:" + digest_value(reservation_sha256))
    raw = read_member(authority, f"terminal-{plan}.json", max_bytes=8192)
    terminal = strict_json(raw, maximum_bytes=8192)
    require_match(type(terminal) is dict and raw == canonical_bytes(terminal)
                  and set(terminal) == _TERMINAL_V2_KEYS
                  and terminal["schema"] == "cloe-w5-matched-ranking-terminal-v2"
                  and terminal["mode"] == "synthetic" and terminal["stage"] == "runtime"
                  and all(terminal[key] is None
                          for key in ("preflight", "postflight", "detailed_preflight", "measurement_sha256"))
                  and terminal["floor_conditions"] == [] and terminal["technical_conditions"] == [],
                  "w5_generated_interrupt_terminal")
    report = terminal["report"]
    require_match(type(report) is dict and set(report) == {field.name for field in fields(MatchedRankingTerminal)}
                  and report.get("plan_sha256") == plan
                  and report.get("status") == "cleanup_unverified" and report.get("cleanup") == "unverified"
                  and all(type(report[key]) is int for key in ("planned_slots", "ranked_slots", "refused_slots"))
                  and report.get("planned_slots") == 72 and report.get("ranked_slots") == 0
                  and report.get("refused_slots") == 0 and report.get("journal_sha256") is None
                  and report["journal_owner"] is None
                  and type(report.get("elapsed_ns")) is int and report["elapsed_ns"] > 0,
                  "w5_generated_interrupt_terminal_scope")
    require_match(not any(grade_authority.iterdir()) and not any(attempt.iterdir()),
                  "w5_generated_interrupt_output_scope")
    verify_owners()
    return canonical_bytes({
        "schema": "cloe-w5-generated-rank-interruption-witness-v1",
        "reservation_sha256": sha256(reservation).hexdigest(),
        "rank_terminal_sha256": sha256(raw).hexdigest(),
        "observation_journal_created": False,
    })
