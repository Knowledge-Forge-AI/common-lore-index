"""Prove the generated qualification frames, digest pins and ordered stage approvals."""

import json
import os
from dataclasses import asdict
from itertools import count
from pathlib import Path

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json
from w5_heldout_authority_channel import private_authority_backing, read_rank_approval
from w5_heldout_native_owner import HeldOutRankObservation
from w5_native_qualification_activation import materialize_activation
from w5_native_qualification_live_stages import bind_host_stage_driver
from w5_native_qualification_observation import OBSERVATION, read_publication_frame
from w5_native_qualification_pin import await_pin, deliver_pin
from w5_native_qualification_stage_authority import bind_stage_authority
from w5_native_qualification_stage_frames import (
    _STAGE_FIELDS, SUPERVISOR_REFUSAL, make_stage_frame, read_stage_frame, read_supervisor_refusal, verify_stage_reply,
)
from w5_native_qualification_startup import refusal_code
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint

PIN = digest_bytes(b"generated publication")
REPLY = "cloe-w5-native-qualification-stage-reply-v1"


def generated_plan():
    from retrieval_public_text_sources import closure_identity
    from retrieval_semantic_generator_worker_contracts import WORKER_SOURCE_FILES
    from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
    from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
    from w5_native_qualification_authority import native_qualification_commitment

    closure = {name: digest_bytes(name.encode()) for name in WORKER_SOURCE_FILES}
    source = closure_identity("worker", closure).removeprefix("sha256:")
    runtime = MatchedRuntimeWitness("1" * 64, "2" * 64, source, "3" * 64, "4" * 64, "5" * 64, "6" * 64)
    split = SplitRuntimeAuthority(PostgresAuthority("1" * 64, "rank_generated"),
                                  PostgresAuthority("2" * 64, "grade_generated"), "3" * 64)
    plan = MatchedLaunchPlan(native_qualification_commitment(), "held_out", "7" * 64, "8" * 64, runtime,
                             (1, 1), (1, 2), (1, 3), (1, 4), split_runtime=split)
    return plan, closure


def _private(root: Path) -> Path:
    path = root.resolve() / "private"
    path.mkdir(mode=0o700)
    return path


def _reply(stage: str, request: bytes) -> bytes:
    return canonical_bytes({"schema": REPLY, "stage": stage, "request_sha256": digest_bytes(request), "approved": True})


@pytest.mark.parametrize("stage", tuple(_STAGE_FIELDS))
def test_stage_frames_round_trip_and_bind_publication_order(stage: str) -> None:
    observed = dict.fromkeys(_STAGE_FIELDS[stage], PIN)
    raw = make_stage_frame(stage, publication_sha256=PIN, previous_sha256=PIN, observed=observed)
    assert read_stage_frame(raw, stage=stage, publication_sha256=PIN, previous_sha256=PIN)["observed"] == observed
    other = digest_bytes(b"other")
    for kwargs in ({"stage": "grade" if stage != "grade" else "rank", "publication_sha256": PIN, "previous_sha256": PIN},
                   {"stage": stage, "publication_sha256": other, "previous_sha256": PIN},
                   {"stage": stage, "publication_sha256": PIN, "previous_sha256": other}):
        with pytest.raises(ValueError, match="w5_qualification_stage_frame_binding"):
            read_stage_frame(raw, **kwargs)
    with pytest.raises(ValueError, match="w5_qualification_stage_observation"):
        make_stage_frame(stage, publication_sha256=PIN, previous_sha256=PIN, observed=dict.fromkeys(observed, "plain"))
    verify_stage_reply(_reply(stage, raw), stage=stage, request=raw)
    with pytest.raises(ValueError, match="w5_qualification_stage_reply_binding"):
        verify_stage_reply(_reply(stage, raw + b" "), stage=stage, request=raw)


def test_publication_observation_accepts_only_the_exact_source_and_owner() -> None:
    source = ("a" * 40, "b" * 40)
    row = {"schema": OBSERVATION, "source": list(source), "owner_plan_sha256": PIN, "cohort_sha256": PIN,
           "recipe_sha256": PIN, "catalog_sha256": PIN, "endpoint_sha256": PIN, "route_sha256": PIN}
    raw = canonical_bytes(row)
    assert read_publication_frame(raw, source=source, owner_plan_sha256=PIN, cohort_sha256=PIN) == row
    for changed in ({"source": source[::-1]}, {"owner_plan_sha256": digest_bytes(b"other")}):
        with pytest.raises(ValueError, match="w5_qualification_publication_frame_binding"):
            read_publication_frame(raw, **({"source": source, "owner_plan_sha256": PIN, "cohort_sha256": PIN} | changed))
    with pytest.raises(ValueError, match="w5_qualification_publication_frame_binding"):
        read_publication_frame(canonical_bytes(row | {"route_sha256": "plain"}), source=source,
                               owner_plan_sha256=PIN, cohort_sha256=PIN)


def test_pins_are_delivered_once_and_read_from_a_private_root(tmp_path: Path) -> None:
    root = _private(tmp_path)
    deliver_pin(PIN, stage="rank", root=root)
    assert await_pin(timeout=1, stage="rank", root=root) == PIN
    with pytest.raises(FileExistsError):
        deliver_pin(PIN, stage="rank", root=root)
    assert sorted(os.listdir(root)) == ["rank-approval.sha256"]
    for pin, stage, code in (("a" * 64, "rank", "pin_digest"), (PIN, "supervisor", "pin_stage")):
        with pytest.raises(ValueError, match=code):
            deliver_pin(pin, stage=stage, root=root)
    for timeout in (0, 301, 1.0):
        with pytest.raises(ValueError, match="w5_qualification_pin_timeout"):
            await_pin(timeout=timeout, root=root)


def test_pin_reader_refuses_open_roots_loose_files_and_times_out(tmp_path: Path) -> None:
    root = _private(tmp_path)
    ticks = count()
    with pytest.raises(TimeoutError, match="w5_qualification_pin_timeout"):
        await_pin(timeout=1, stage="model", root=root, clock=lambda: next(ticks), pause=lambda _: None)
    (root / "model-approval.sha256").write_bytes(PIN.encode())
    os.chmod(root / "model-approval.sha256", 0o644)
    with pytest.raises(ValueError, match="w5_qualification_pin_file"):
        await_pin(timeout=1, stage="model", root=root)
    os.chmod(root, 0o755)
    with pytest.raises(ValueError, match="w5_qualification_pin_directory"):
        deliver_pin(PIN, stage="grade", root=root)


@pytest.mark.parametrize("fault", ("", "ledger-drift", "receipt", "limit", "envelope", "template"))
def test_activation_binds_the_private_ledger_and_reveals_only_digests(tmp_path: Path, fault: str) -> None:
    envelope, review, cohort = b"generated-runtime", b"generated-review", digest_bytes(b"generated-cohort")
    root = _private(tmp_path)
    ledger = root / "ledger"
    ledger.mkdir(mode=0o700)
    identity = ledger.stat()
    sent = []

    def exchange(stage: str, frame: bytes) -> bytes:
        observed = strict_json(frame)
        assert observed["publication_sha256"] == PIN
        assert set(observed["observed"]) == {"runtime_envelope_sha256", "review_receipt_sha256", "decision_sha256"}
        if fault == "ledger-drift":
            ledger.rename(root / "predecessor")
            ledger.mkdir(mode=0o700)
        sent.append(observed)
        return _reply(stage, cohort.encode() if fault == "receipt" else frame)

    template = {"schema": "cloe-w5-native-qualification-activation-template-v1",
                "runtime_envelope_sha256": digest_bytes(envelope), "review_receipt_sha256": digest_bytes(review),
                "cohort_sha256": cohort, "max_attempts": 2 if fault == "limit" else 1}
    if fault == "envelope":
        template["runtime_envelope_sha256"] = cohort
    request = canonical_bytes(template) + (b" " if fault == "template" else b"")
    if not fault:
        decision, digest, _ = materialize_activation(request, envelope=envelope, review=review, cohort=cohort,
                                                     ledger=ledger, publication=PIN, exchange=exchange)
        assert sent[0]["observed"]["decision_sha256"] == digest == digest_bytes(decision)
        assert (strict_json(decision)["ledger_device"], strict_json(decision)["ledger_inode"]) == (
            identity.st_dev, identity.st_ino)
        return
    with pytest.raises(ValueError):
        materialize_activation(request, envelope=envelope, review=review, cohort=cohort,
                               ledger=ledger, publication=PIN, exchange=exchange)
    assert bool(sent) is (fault in ("ledger-drift", "receipt"))


@pytest.mark.parametrize("fault", ("", "wrong-order", "replay", "malformed-pin", "delivery", "silent-exit"))
def test_host_stage_driver_relays_one_ordered_stream(fault: str) -> None:
    publication, terminal, ident = b'{"generated":"publication"}', b'{"generated":"terminal"}\n', "a" * 64
    pin = digest_bytes(publication)
    stream, previous, lines = publication + b"\n", pin, []
    for stage in _STAGE_FIELDS:
        raw = make_stage_frame(stage, publication_sha256=pin, previous_sha256=previous,
                               observed=dict.fromkeys(_STAGE_FIELDS[stage], pin))
        previous = digest_bytes(raw)
        lines.append(raw + b"\n")
    stream += lines[1] if fault == "wrong-order" else lines[0]
    deliveries: list[str] = []
    approved: list[str] = []

    def verify(status: str | None) -> str:
        assert status in ("running", None)
        # Stage polls read the state too, so the silent exit only follows the final delivery.
        silent = fault == "silent-exit" and len(deliveries) == len(lines)
        return "exited" if status is None and silent else "running"

    def logs(container: str) -> bytes:
        assert container == ident
        return stream

    def approve(stage, frame, deadline, check_live):
        nonlocal stream
        check_live()
        assert frame["stage"] == stage and deadline == 1
        approved.append(stage)
        if fault == "replay":
            stream += lines[0]
        return "invalid" if fault == "malformed-pin" else pin

    def deliver(container, bundle, grant, stage, delivered, *, timeout):
        nonlocal stream
        assert 0 < timeout <= 10 and (container, bundle, grant, delivered) == (ident, "b" * 64, "c" * 64, pin)
        assert stage == approved[-1]
        deliveries.append(stage)
        index = len(deliveries)
        stream += lines[index] if index < len(lines) else b"" if fault == "silent-exit" else terminal
        return fault != "delivery"

    finish = bind_host_stage_driver(bundle_sha256="b" * 64, grant_sha256="c" * 64, approve=approve, clock=lambda: 0)
    engine = {"logs": logs, "deliver_approval_pin": deliver}
    if fault:
        with pytest.raises(ValueError):
            finish(engine, ident, verify, publication + b"\n", 1)
    else:
        assert finish(engine, ident, verify, publication + b"\n", 1) == (terminal, stream)
    assert deliveries == {"": list(_STAGE_FIELDS), "wrong-order": [], "replay": [], "malformed-pin": [],
                          "delivery": ["activation"], "silent-exit": list(_STAGE_FIELDS)}[fault]


HOST_PUBLICATION = b'{"generated":"publication"}'
HOST_PIN = digest_bytes(HOST_PUBLICATION)
REASON = refusal_code(ValueError("matched_input:w5_grade_predecessor_plan"))


def _refusal(**row: object) -> bytes:
    # Startup prints json.dumps(...) and exits 2; print supplies the newline.
    return json.dumps({"schema": SUPERVISOR_REFUSAL, "reason": REASON} | row).encode() + b"\n"


def _stage_lines() -> list[bytes]:
    previous, lines = HOST_PIN, []
    for stage in _STAGE_FIELDS:
        raw = make_stage_frame(stage, publication_sha256=HOST_PIN, previous_sha256=previous,
                               observed=dict.fromkeys(_STAGE_FIELDS[stage], HOST_PIN))
        previous = digest_bytes(raw)
        lines.append(raw + b"\n")
    return lines


def _drive(sequence: list[bytes], *, exits: bool):
    """Reveal one line per delivered approval; the owner exits once its last line is visible."""
    first = HOST_PUBLICATION + b"\n"
    full, stream = first + b"".join(sequence), [first + b"".join(sequence[:1])]
    approved: list[str] = []
    deliveries: list[str] = []

    def verify(status: str | None) -> str:
        current = "exited" if exits and stream[0] == full else "running"
        if status is not None and status != current:
            raise ValueError("generated supervisor state changed unexpectedly")
        return current

    def approve(stage, frame, deadline, check_live):
        check_live()
        approved.append(stage)
        return HOST_PIN

    def deliver(container, bundle, grant, stage, delivered, *, timeout):
        deliveries.append(stage)
        stream[0] += b"".join(sequence[len(deliveries):len(deliveries) + 1])
        return True

    finish = bind_host_stage_driver(bundle_sha256="b" * 64, grant_sha256="c" * 64, approve=approve,
                                    clock=lambda: 0, pause=lambda _: pytest.fail("driver waited"))
    engine = {"logs": lambda _: stream[0], "deliver_approval_pin": deliver}
    try:
        result = finish(engine, "a" * 64, verify, first, 1)
    except ValueError as error:
        return error, approved, deliveries, full
    return result, approved, deliveries, full


@pytest.mark.parametrize("exits", (False, True))
@pytest.mark.parametrize("position", range(5))
def test_host_stage_driver_returns_the_startup_refusal_after_each_stage(position: int, exits: bool) -> None:
    refusal = _refusal()
    result, approved, deliveries, full = _drive([*_stage_lines()[:position], refusal], exits=exits)
    # Position 4 is the terminal read, which returns the exact line and transcript without parsing it.
    assert result == (refusal, full)
    assert approved == deliveries == list(_STAGE_FIELDS)[:position]


def test_supervisor_refusal_reader_accepts_only_the_exact_startup_line() -> None:
    assert read_supervisor_refusal(_refusal()[:-1]) == REASON == "matched_input:w5_grade_predecessor_plan"
    diagnostic = refusal_code(ValueError("host path /private/secret"))
    assert read_supervisor_refusal(_refusal(reason=diagnostic)[:-1]) == diagnostic
    stage = _stage_lines()[0][:-1]
    for other in (stage, b"not json", b"[]", json.dumps({"schema": "other", "reason": REASON}).encode()):
        assert read_supervisor_refusal(other) is None
    for malformed in (_refusal(extra=1), json.dumps({"schema": SUPERVISOR_REFUSAL}).encode() + b"\n",
                      _refusal(reason="host path /private/secret"), _refusal(reason="w5_" + "a" * 121),
                      _refusal(reason=7), canonical_bytes({"schema": SUPERVISOR_REFUSAL, "reason": REASON}) + b"\n"):
        with pytest.raises(ValueError, match="w5_qualification_refusal_frame"):
            read_supervisor_refusal(malformed[:-1])


def test_host_stage_driver_still_refuses_other_frames_and_exits() -> None:
    lines = _stage_lines()
    other = json.dumps({"schema": "other", "reason": REASON}).encode() + b"\n"
    cases: tuple[tuple[list[bytes], bool, str, list[str]], ...] = (
        ([lines[0], other], False, "w5_qualification_stage_frame:unknown_fields", ["activation"]),
        ([lines[0], _refusal(extra=1)], True, "w5_qualification_refusal_frame", ["activation"]),
        ([], True, "generated qualification stage state", []),
        ([lines[0]], True, "generated qualification stage state", []),
        ([lines[0], lines[1][:-1]], True, "generated qualification stage state", ["activation"]),
    )
    for sequence, exits, code, delivered in cases:
        error, _, deliveries, _ = _drive(sequence, exits=exits)
        assert isinstance(error, ValueError) and code in str(error) and deliveries == delivered
    # Undecodable stage lines keep the stage reader's own refusal code.
    error, _, deliveries, _ = _drive([b"{not json}\n"], exits=False)
    with pytest.raises(ValueError) as expected:
        read_stage_frame(b"{not json}", stage="activation", publication_sha256=HOST_PIN, previous_sha256=HOST_PIN)
    assert str(error) == str(expected.value) and "refusal" not in str(error) and deliveries == []


@pytest.mark.parametrize("fault", ("", "out-of-order", "rank", "model", "bad-model-rank", "bare-model-request",
                                   "grade", "replay"))
def test_stage_authority_sequences_rank_model_and_grade(tmp_path: Path, fault: str) -> None:
    from retrieval_semantic_bridge_transport import ReadyEvent

    root, hexpin, sent = _private(tmp_path), "a" * 64, []
    plan, _ = generated_plan()
    rank = HeldOutRankObservation(canonical_bytes(asdict(plan)), Endpoint(hexpin, 1, 2, (3, 4, 5, 6)),
                                  StudyDatabase("fixture", "postgres", 160015), "sha256:" + hexpin, ())
    request = b"generated worker request"

    def exchange(stage: str, frame: bytes) -> bytes:
        assert strict_json(frame)["publication_sha256"] == PIN
        if stage == "model":
            assert strict_json(frame)["observed"]["request_sha256"] == digest_bytes(request)
        sent.append(stage)
        return _reply(stage, PIN.encode() if fault == stage else frame)

    owner = bind_stage_authority(publication_sha256=PIN, activation_request_sha256=PIN, approval_root=root,
                                 exchange=exchange)
    try:
        if fault == "out-of-order":
            owner.grade(hexpin, hexpin, hexpin)
        pins = owner.rank(rank)
        observed = read_rank_approval(root, measured=private_authority_backing(root), expected_rank=pins.rank_sha256,
                                      expected_retirement=pins.retirement_sha256)
        assert observed.rank_sha256 == plan.identity()
        ready = ReadyEvent("a" * 32, "rc010-w5-native-qualification1", "request.json", digest_bytes(request), len(request))
        model_pin = hexpin if fault == "bare-model-request" else ready.request_sha256
        assert owner.model(hexpin if fault == "bad-model-rank" else pins.rank_sha256, model_pin)
        assert owner.grade(hexpin, hexpin, hexpin) == hexpin
        if fault == "replay":
            owner.rank(rank)
    except ValueError:
        assert fault
    else:
        assert not fault
    assert sent == {"": ["rank", "model", "grade"], "out-of-order": [], "rank": ["rank"], "model": ["rank", "model"],
                    "bad-model-rank": ["rank"], "bare-model-request": ["rank"], "grade": ["rank", "model", "grade"],
                    "replay": ["rank", "model", "grade"]}[fault]
    assert bool(list(root.iterdir())) is (fault not in {"out-of-order", "rank"})


def test_model_admission_releases_one_exact_request_after_the_rank_stage(tmp_path: Path) -> None:
    from dataclasses import replace

    from retrieval_semantic_bridge_transport import READY_PREFIX, READY_SCHEMA, REQUEST_MEMBER, parse_readiness_line
    from retrieval_semantic_generator_worker_contracts import REQUEST_SCHEMA
    from retrieval_w5_matched_rank_plan import decode_ranking_plan
    from w5_native_qualification_model_admission import bind_native_qualification_model_admission

    plan, closure = generated_plan()
    phase, nonce = "rc010-w5-native-qualification1", "0" * 64
    request = canonical_bytes({
        "schema": REQUEST_SCHEMA, "attempt_id": phase, "input_identity": digest_bytes(b"fixture"),
        "representation_report_identity": digest_bytes(b"reports"), "publication_identity": digest_bytes(b"publications"),
        "artifact_profile_identity": "sha256:" + plan.runtime.artifact_profile_sha256,
        "records": [{"record_id": "document:fixture", "text": "A generated test.", "mode": "document"}],
    })
    ready = parse_readiness_line(READY_PREFIX.encode() + canonical_bytes({
        "schema": READY_SCHEMA, "nonce": nonce, "attempt_id": phase,
        "request_relative_path": f"w5-component-{nonce}/{REQUEST_MEMBER}",
        "request_sha256": digest_bytes(request), "request_bytes": len(request),
    }))
    from retrieval_semantic_bridge_transport import ReadyEvent

    assert type(ready) is ReadyEvent
    events = []

    def approve(stage: str, frame: bytes) -> bytes:
        events.append((stage, strict_json(frame)["observed"]))
        return _reply(stage, frame)

    authority = bind_stage_authority(publication_sha256=PIN, activation_request_sha256=PIN,
                                     approval_root=_private(tmp_path), exchange=approve)
    observed = HeldOutRankObservation(canonical_bytes(asdict(plan)), Endpoint("a" * 64, 11, 1, (1, 2, 998, 4)),
                                      StudyDatabase("fixture", "postgres", 160015), "sha256:" + "a" * 64, ())
    pin = authority.rank(observed).rank_sha256
    assert pin == plan.identity() != digest_bytes(observed.rank_raw).removeprefix("sha256:")
    assert decode_ranking_plan(observed.rank_raw, expected_plan_sha256=pin, mode="held_out") == plan
    admission = bind_native_qualification_model_admission(
        attempt_id=phase, worker_source_closure=closure, confirm_model_authorization=authority.model,
    )
    with pytest.raises(ValueError, match="w5_qualification_model_scope"):
        admission(object(), ready, request)
    with pytest.raises(ValueError):
        admission(plan, replace(ready, request_sha256=digest_bytes(b"alternate")), request)
    assert [stage for stage, _ in events] == ["rank"]
    raw = admission(plan, ready, request)
    assert strict_json(raw)["request_sha256"] == ready.request_sha256
    assert events[1] == ("model", {"launch_sha256": "sha256:" + plan.identity(), "request_sha256": ready.request_sha256})
    with pytest.raises(ValueError, match="w5_qualification_model_scope"):
        admission(plan, ready, request)
    assert authority.grade("b" * 64, "c" * 64, "d" * 64) == "b" * 64
    assert [stage for stage, _ in events] == ["rank", "model", "grade"]
