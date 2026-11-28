"""Exercise bound slot identity with a generated observation stream."""
from dataclasses import replace
from itertools import product
import os
from pathlib import Path
import sys
import time

import pytest

from common_lore_index.retrieval.query_contracts import (
    DEFAULT_ORDERING_POLICY_VERSION, QUERY_CONTRACT_VERSION, CapabilityState, EvaluationLocator, MatchSurface, QueryEnvelope, QueryHit,
    QueryMode, QueryScope, refused_envelope, unavailable_envelope,
)
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_mixed_admission import MixedAdmission, read_completed_mixed_attempt, run_claimed_mixed_attempt
from retrieval_evaluation_mixed_native_delivery import (
    native_command_sha256, receive_native_delivery, receive_native_execution,
)
from retrieval_evaluation_mixed_observation import capture_scheduled_mixed_observation
from retrieval_evaluation_mixed_request import SCHEMA as REQUEST_SCHEMA, MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import SCHEMA, decode_mixed_execution_schedule
from retrieval_evaluation_mixed_terminal import NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, verify_mixed_observation_stream
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


@pytest.mark.parametrize("extra_bytes", (0, 1))
@pytest.mark.parametrize("mixed_native_outcomes", (False, True))
def test_terminal_revalidates_all_exact_generated_observations(
    tmp_path: Path, extra_bytes: int, mixed_native_outcomes: bool,
) -> None:
    destination_by_arm = {arm: digest_bytes(arm.encode()) for arm in W3_DEFAULT_ARMS}
    cases = tuple((f"generated-{index:02d}", 2) for index in range(12))
    entries = []
    requests = []
    expected_destinations = []
    for arm, (task_id, generation), repetition in product(W3_DEFAULT_ARMS, cases, (1, 2, 3)):
        slot = {"task_id": task_id, "arm": arm, "generation": generation, "repetition": repetition}
        destination = destination_by_arm[arm]
        expected_destinations.append(destination)
        key = "native_view_sha256" if arm == "native_tools_baseline" else "publication_sha256"
        request = canonical_bytes({
            **slot, "schema": REQUEST_SCHEMA, "graph_id": "mixed-v1", "selected_bindings": ["core"],
            "source_path_prefix": None, "requested_mode": "literal_captured_text", "intended_match_surface": "captured_text",
            "question": "Find the generated marker.", "query_plan": {"query": "generated keyword"},
            "destination": {key: destination},
        })
        requests.append(request)
        entries.append({**slot, "request_sha256": digest_bytes(request)})
    attempt = "generated-observations"
    manifest = canonical_bytes({"schema": SCHEMA, "attempt_id": attempt, "entries": entries})
    schedule = decode_mixed_execution_schedule(
        manifest, expected_sha256=digest_bytes(manifest), expected_attempt_id=attempt, expected_cases=cases,
    )
    calls: list[int] = []

    def execute(request: MixedExecutionRequest) -> TaskOutcome:
        calls.append(request.repetition)
        mode = QueryMode(request.requested_mode)
        result = QueryEnvelope(
            contract_version=QUERY_CONTRACT_VERSION, requested_mode=mode, effective_mode=mode,
            match_surface=MatchSurface.CAPTURED_TEXT, scope=QueryScope(graph_id=request.graph_id, backend="native_filesystem"),
            ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION, capability_state=CapabilityState.AVAILABLE,
            scope_complete=True,
        ).validate()
        if request.arm == "native_tools_baseline" and request.task_id == cases[0][0] and request.repetition == 1:
            result = replace(result, provenance={"padding": ""})
            prefix = canonical_bytes(result.to_dict(), ascii_only=True) + b"\n"
            target = NATIVE_STDOUT_DELIVERY_LIMIT_BYTES + extra_bytes
            result = replace(result, provenance={"padding": "x" * (target - len(prefix))})
        if mixed_native_outcomes and request.arm == "native_tools_baseline" and request.task_id == cases[1][0]:
            if request.repetition == 1:
                refusal = refused_envelope(requested_mode=mode, scope=result.scope, refusal_code="generated_refusal")
                return ExecutionState.REFUSED, refusal, 4, ByteLayerAccounting()
            state = ExecutionState.UNAVAILABLE if request.repetition == 2 else ExecutionState.FAILED
            return state, unavailable_envelope(requested_mode=mode, scope=result.scope), 4, ByteLayerAccounting()
        return ExecutionState.COMPLETED, result, 4, ByteLayerAccounting()

    journal = admit_attempt(tmp_path, {"attempt_id": attempt, "candidate_closure_digests": {}}, {})
    for raw, destination in zip(requests, expected_destinations, strict=True):
        capture_scheduled_mixed_observation(
            schedule, raw, destination_sha256=destination, declaration_sha256=journal.declaration_sha256,
            journal=journal, execute=execute, validate_envelope=lambda _envelope: None,
        )
    assert calls == [1, 2, 3] * 72 and journal.record_count == 432
    journal.finish("completed")
    raw_journal = (journal.directory / "observations.jsonl").read_bytes()
    terminal = strict_json((journal.directory / "terminal.json").read_bytes())
    lines = raw_journal.splitlines(keepends=True)
    destinations = tuple(expected_destinations)
    evidence = verify_mixed_observation_stream(
        lines, schedule, expected_journal_sha256=terminal["journal_sha256"], expected_destinations=destinations,
    )
    assert evidence.attempt_id == attempt
    assert evidence.observation_count == 216 and evidence.journal_sha256 == digest_bytes(raw_journal)
    frames = [
        canonical_bytes(strict_json(line)["envelope"], ascii_only=True) + b"\n"
        for line in lines[1::2] if strict_json(line)["arm_id"] == "native_tools_baseline"
    ]
    capture_sha256 = digest_bytes(b"".join(frames))
    def verify_stdout(received, expected):
        return verify_mixed_observation_stream(
            lines, schedule, expected_journal_sha256=terminal["journal_sha256"], expected_destinations=destinations,
            native_stdout_frames=received, expected_native_stdout_sha256=expected,
        ).native_stdout

    delivery = verify_stdout(frames, capture_sha256)
    assert delivery is not None and delivery.delivered_frames == 36
    assert delivery.maximum_delivered_bytes == NATIVE_STDOUT_DELIVERY_LIMIT_BYTES + extra_bytes
    noncompleted = int(mixed_native_outcomes)
    assert delivery.over_limit_frames == extra_bytes
    assert delivery.incomplete_executions == 3 * noncompleted
    assert dict(delivery.execution_counts) == {
        "completed": 36 - 3 * noncompleted, "failed": noncompleted, "unavailable": noncompleted,
        "refused": noncompleted, "not_run": 0,
    }
    assert delivery.meets_limit is (extra_bytes == 0)
    for received, expected, reason in (
        (frames[:-1], capture_sha256, "native_stdout_frame"),
        ([frames[0].rstrip(b"\n"), *frames[1:]], capture_sha256, "native_stdout_frame"),
        ([*frames, frames[0]], capture_sha256, "extra_native_stdout"),
        (frames, digest_bytes(b"wrong capture"), "native_stdout_digest"),
        (frames, None, "native_stdout_binding"),
    ):
        with pytest.raises(ValueError, match=reason):
            verify_stdout(received, expected)

    first_observation = strict_json(lines[1])
    forged_grade = canonical_bytes(first_observation | {"grade": "correct"}, ascii_only=True) + b"\n"
    forged_outcome = canonical_bytes(
        first_observation | {"outcome_sha256": digest_bytes(b"other outcome")}, ascii_only=True,
    ) + b"\n"
    hit = QueryHit(
        locator=EvaluationLocator(binding_id="synthetic", source_relative_path="public/example.py"),
        match_surface=MatchSurface.CAPTURED_TEXT, rank=1, score=1.0,
    ).to_dict()
    hit["score"] = 2**4096
    overflow = canonical_bytes(
        first_observation | {"envelope": first_observation["envelope"] | {"hits": [hit]}}, ascii_only=True,
    ) + b"\n"
    for damaged, reason, expected in (
        (lines[:-1], "missing_event", terminal["journal_sha256"]),
        ([lines[2], *lines[1:]], "slot_identity", terminal["journal_sha256"]),
        ([*lines, lines[-1]], "extra_event", terminal["journal_sha256"]),
        ([lines[0].rstrip(b"\n"), *lines[1:]], "record_framing", terminal["journal_sha256"]),
        ([b" " + lines[0], *lines[1:]], "mixed_terminal:noncanonical", terminal["journal_sha256"]),
        ([lines[0], forged_grade, *lines[2:]], "unknown_fields", terminal["journal_sha256"]),
        ([lines[0], forged_outcome, *lines[2:]], "mixed_terminal:outcome", terminal["journal_sha256"]),
        ([lines[0], overflow, *lines[2:]], "mixed_terminal:envelope", terminal["journal_sha256"]),
        (lines, "mixed_terminal:journal", digest_bytes(b"wrong journal bytes")),
    ):
        with pytest.raises(ValueError, match=reason):
            verify_mixed_observation_stream(
                damaged, schedule, expected_journal_sha256=expected, expected_destinations=destinations,
            )
    with pytest.raises(ValueError, match="mixed_terminal:slot_identity"):
        verify_mixed_observation_stream(
            lines, schedule, expected_journal_sha256=terminal["journal_sha256"],
            expected_destinations=(digest_bytes(b"other destination"), *destinations[1:]),
        )

    with pytest.raises(ValueError, match="mixed_terminal:schedule_size"):
        verify_mixed_observation_stream(
            lines, replace(schedule, entries=schedule.entries[:-1]),
            expected_journal_sha256=terminal["journal_sha256"], expected_destinations=destinations[:-1],
        )
    wrong_ordinal = replace(schedule.entries[0], ordinal=1)
    with pytest.raises(ValueError, match="mixed_terminal:schedule_ordinal"):
        verify_mixed_observation_stream(
            lines, replace(schedule, entries=(wrong_ordinal, *schedule.entries[1:])),
            expected_journal_sha256=terminal["journal_sha256"], expected_destinations=destinations,
        )


def test_admission_consumes_failed_request_and_refuses_source_substitution(tmp_path: Path) -> None:
    cases = tuple((f"generated-{index:02d}", 1) for index in range(12))
    slots = [
        {"arm": arm, "task_id": task_id, "generation": generation, "repetition": repetition,
         "request_sha256": digest_bytes(f"{arm}/{task_id}/{repetition}".encode())}
        for arm, (task_id, generation), repetition in product(W3_DEFAULT_ARMS, cases, (1, 2, 3))
    ]
    attempt = "w2-mixed-refused-input"
    schedule = canonical_bytes({"schema": SCHEMA, "attempt_id": attempt, "entries": slots})
    source = {"tools/controller.py": b"frozen synthetic controller"}
    declaration = canonical_bytes({
        "schema": "cloe-mixed-held-out-admission-v1", "attempt_id": attempt,
        "schedule_sha256": digest_bytes(schedule),
        "candidate_closure_digests": {key: digest_bytes(raw) for key, raw in source.items()},
    })
    requests = tmp_path / "requests"
    requests.mkdir(mode=0o700)
    (requests / "requests").mkdir()
    attempts = tmp_path / "attempts"
    attempts.mkdir(mode=0o700)

    def unexpected(*_args):
        pytest.fail("a refused request must not resolve destinations or execute")

    def run(anchor: str, files: dict[str, bytes]) -> Path:
        return run_claimed_mixed_attempt(
            attempts, requests, declaration, schedule, files, MixedAdmission(anchor, cases),
            resolve_destination=unexpected, execute=unexpected, validate_envelope=unexpected,
        )

    anchor = digest_bytes(declaration)
    with pytest.raises(ValueError, match="mixed_admission:digest"):
        run(digest_bytes(b"wrong authority"), source)
    with pytest.raises(ValueError, match="source digest mismatch"):
        run(anchor, {"tools/controller.py": b"wrong source"})
    with pytest.raises(ValueError, match="overlapping_roots"):
        run_claimed_mixed_attempt(
            attempts, attempts, declaration, schedule, source, MixedAdmission(anchor, cases),
            resolve_destination=unexpected, execute=unexpected, validate_envelope=unexpected,
        )
    assert not list(attempts.iterdir())
    with pytest.raises(ValueError, match="io:member_missing"):
        run(anchor, source)
    directory = attempts / attempt
    report = strict_json((directory / "report.json").read_bytes())
    assert report == {"attempt_id": attempt, "status": "failed", "phase": "request"}
    terminal = (directory / "terminal.json").read_bytes()
    assert strict_json(terminal)["observation_count"] == 0
    with pytest.raises(FileExistsError):
        run(anchor, source)
    assert (directory / "terminal.json").read_bytes() == terminal
    with pytest.raises(ValueError, match="attempt_not_completed"):
        read_completed_mixed_attempt(
            directory, declaration, schedule, MixedAdmission(anchor, cases),
            expected_terminal_sha256=digest_bytes(terminal), expected_destinations=(),
        )


@pytest.mark.parametrize("size", (NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, NATIVE_STDOUT_DELIVERY_LIMIT_BYTES + 1, 65536, 65537))
def test_native_receiver_measures_the_emitted_frame(tmp_path: Path, size: int) -> None:
    mode = QueryMode.LITERAL_CAPTURED_TEXT
    packet = QueryEnvelope(
        contract_version=QUERY_CONTRACT_VERSION, requested_mode=mode, effective_mode=mode,
        match_surface=MatchSurface.CAPTURED_TEXT, scope=QueryScope(graph_id="mixed-v1", backend="native_filesystem"),
        ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION, capability_state=CapabilityState.AVAILABLE,
        scope_complete=True, provenance={"padding": ""},
    ).validate()
    frame = canonical_bytes(packet.to_dict(), ascii_only=True) + b"\n"
    padded = replace(packet, provenance={"padding": "x" * (size - len(frame))})
    expected = canonical_bytes(padded.to_dict(), ascii_only=True) + b"\n"
    (tmp_path / "frame").write_bytes(expected)
    argv = (sys.executable, "-c", "import sys; from pathlib import Path; sys.stdout.buffer.write(Path('frame').read_bytes())")
    grant = native_command_sha256(argv, tmp_path)
    if size > 65536:
        with pytest.raises(ValueError, match="truncated"):
            receive_native_delivery(argv, tmp_path, expected_command_sha256=grant, timeout_seconds=5)
        return
    result = receive_native_delivery(argv, tmp_path, expected_command_sha256=grant, timeout_seconds=5)
    assert result.command_sha256 == grant
    assert result.stdout == expected
    assert result.stdout_sha256 == digest_bytes(expected)
    assert len(result.stdout) == size
    assert result.within_limit is (size <= NATIVE_STDOUT_DELIVERY_LIMIT_BYTES)


@pytest.mark.parametrize(("changes", "reason"), (
    ({}, None),
    ({"request_sha256": digest_bytes(b"other request")}, "receipt_binding"),
    ({"destination_sha256": digest_bytes(b"other destination")}, "receipt_binding"),
    ({"stdout_sha256": digest_bytes(b"other stdout")}, "receipt_binding"),
    ({"elapsed_ns": True}, "mixed_terminal_elapsed_ns"),
    ({"state": "almost_done"}, "execution_state"),
    ({"byte_accounting": {}}, "mixed_terminal_accounting"),
    (None, "member_missing"),
))
def test_native_execution_binds_metadata_to_the_single_producer(
    tmp_path: Path, changes: dict[str, object] | None, reason: str | None,
) -> None:
    mode = QueryMode.LITERAL_CAPTURED_TEXT
    envelope = QueryEnvelope(
        contract_version=QUERY_CONTRACT_VERSION, requested_mode=mode, effective_mode=mode,
        match_surface=MatchSurface.CAPTURED_TEXT, scope=QueryScope(graph_id="mixed-v1", backend="native_filesystem"),
        ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION, capability_state=CapabilityState.AVAILABLE,
        scope_complete=True,
    ).validate()
    frame = canonical_bytes(envelope.to_dict(), ascii_only=True) + b"\n"
    request, destination = digest_bytes(b"request"), digest_bytes(b"destination")
    account = ByteLayerAccounting(internal_source_io_bytes=42)
    metadata = {
        "request_sha256": request, "destination_sha256": destination,
        "stdout_sha256": digest_bytes(frame), "elapsed_ns": 31, "state": "completed",
        "byte_accounting": account.to_dict(),
    }
    root = tmp_path / "receipt"
    root.mkdir(mode=0o700)
    program = "from pathlib import Path; import sys; Path('launched').touch(exist_ok=False); "
    if changes is not None:
        raw = canonical_bytes(metadata | changes)
        program += f"Path('receipt/metadata.json').write_bytes({raw!r}); "
    argv = (sys.executable, "-I", "-c", program + f"sys.stdout.buffer.write({frame!r})")

    def execute():
        return receive_native_execution(
            argv, tmp_path, root, expected_command_sha256=native_command_sha256(argv, tmp_path),
            request_sha256=request, destination_sha256=destination, timeout_seconds=5,
        )

    if reason is not None:
        with pytest.raises(ValueError, match=reason):
            execute()
        return
    assert execute() == ((ExecutionState.COMPLETED, envelope, 31, account), frame)
    with pytest.raises(ValueError, match="receipt_root_not_empty"):
        execute()


@pytest.mark.parametrize(("program", "reason"), (
    ("pass", "framing"),
    ("print('[]')", "envelope"),
    ("print('{}'); print('{}')", "framing"),
    ("print('{}', end='')", "framing"),
    ("print('{}')", "envelope"),
    ("print('x' * 65537)", "truncated"),
    ("raise SystemExit(1)", "producer_failed"),
))
def test_native_receiver_rejects_incomplete_transport(tmp_path: Path, program: str, reason: str) -> None:
    argv = (sys.executable, "-c", program)
    grant = native_command_sha256(argv, tmp_path)
    with pytest.raises(ValueError, match=reason):
        receive_native_delivery(argv, tmp_path, expected_command_sha256=grant, timeout_seconds=5)


def test_native_receiver_rejects_changed_command_and_times_out(tmp_path: Path) -> None:
    argv = (sys.executable, "-c", "import time; time.sleep(30)")
    with pytest.raises(ValueError, match="delivery:command"):
        receive_native_delivery(argv, tmp_path, expected_command_sha256=digest_bytes(b"other"), timeout_seconds=5)
    with pytest.raises(ValueError, match="delivery:timeout"):
        receive_native_delivery(
            argv, tmp_path, expected_command_sha256=native_command_sha256(argv, tmp_path), timeout_seconds=0.1,
        )


def test_native_receiver_binds_cwd_before_launch_and_reaps_after_eof(tmp_path: Path) -> None:
    pid_path = tmp_path / "pid"
    program = (
        "import os, time; from pathlib import Path; "
        "Path('pid').write_text(str(os.getpid())); os.close(1); time.sleep(30)"
    )
    argv = (sys.executable, "-c", program)
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ValueError, match="delivery:command"):
        receive_native_delivery(argv, tmp_path, expected_command_sha256=native_command_sha256(argv, other),
                                timeout_seconds=2)
    assert not pid_path.exists()
    with pytest.raises(ValueError, match="delivery:timeout"):
        receive_native_delivery(argv, tmp_path, expected_command_sha256=native_command_sha256(argv, tmp_path),
                                timeout_seconds=1)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_path.read_text()), 0)


def test_native_receiver_rejects_noncanonical_valid_envelope(tmp_path: Path) -> None:
    mode = QueryMode.LITERAL_CAPTURED_TEXT
    packet = QueryEnvelope(
        contract_version=QUERY_CONTRACT_VERSION, requested_mode=mode, effective_mode=mode,
        match_surface=MatchSurface.CAPTURED_TEXT, scope=QueryScope(graph_id="mixed-v1", backend="native_filesystem"),
        ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION, capability_state=CapabilityState.AVAILABLE,
        scope_complete=True,
    ).validate()
    raw = canonical_bytes(packet.to_dict(), ascii_only=True) + b" \n"
    argv = (sys.executable, "-c", f"import sys; sys.stdout.buffer.write({raw!r})")
    with pytest.raises(ValueError, match="native_stdout_frame"):
        receive_native_delivery(argv, tmp_path, expected_command_sha256=native_command_sha256(argv, tmp_path),
                                timeout_seconds=5)


def test_native_receiver_closes_descendants_after_leader_exit(tmp_path: Path) -> None:
    child = "from pathlib import Path; import time; time.sleep(0.5); Path('survived').touch()"
    program = (
        "import subprocess, sys; "
        f"subprocess.Popen([sys.executable, '-c', {child!r}], stdout=subprocess.DEVNULL)"
    )
    argv = (sys.executable, "-c", program)
    with pytest.raises(ValueError, match="delivery:framing"):
        receive_native_delivery(argv, tmp_path, expected_command_sha256=native_command_sha256(argv, tmp_path),
                                timeout_seconds=5)
    time.sleep(0.65)
    assert not (tmp_path / "survived").exists()


def test_native_receiver_checks_launch_shape_before_starting(tmp_path: Path) -> None:
    argv = (sys.executable, "-c", "from pathlib import Path; Path('started').touch()")
    command = native_command_sha256(argv, tmp_path)
    for arguments, directory, timeout, reason in (
        (("relative-program",), tmp_path, 5, "executable"),
        ((sys.executable, "\0"), tmp_path, 5, "argv"),
        (argv, tmp_path / "missing", 5, "cwd"),
        (argv, tmp_path, True, "timeout_bound"),
    ):
        with pytest.raises(ValueError, match=reason):
            receive_native_delivery(arguments, directory, expected_command_sha256=command, timeout_seconds=timeout)
    assert not (tmp_path / "started").exists()
