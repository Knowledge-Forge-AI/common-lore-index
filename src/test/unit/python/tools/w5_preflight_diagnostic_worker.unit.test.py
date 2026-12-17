"""W5 recovery R5a: the frozen worker accepts both single-mode requests, and the verifier child (spec section 5.1).

The real ``run_worker`` and the real ``SemanticGeneratorKernel`` run on generated records; only the artifact check
and the ONNX runtime are replaced, by a fake runtime whose token counts come from each record's text. Each response
goes through the unchanged parser inside ``verify_split_response``. If the worker refused either single-mode request,
R5a would stop for a design decision (spec section 5.1); this test is that proof.
"""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import retrieval_semantic_generator_kernel as kernel
import retrieval_semantic_generator_worker as worker
from retrieval_semantic_generator_kernel import QUERY_PREFIX, SemanticMode, SemanticText
from retrieval_semantic_generator_runtime import TokenizedRecord
from retrieval_semantic_provenance import RepresentationValidationError
from retrieval_supplement_primitives import digest_bytes
from w5_preflight_diagnostic_exchange import read_verifier_output
from w5_preflight_diagnostic_requests import split_request_bytes
from w5_preflight_diagnostic_verifier import verify_split_response

PROFILE = "sha256:" + "4" * 64
MEMBERS = ("declaration.json", "report.json", "source-manifest.json", "sources.zip", "terminal.json")


def _tokens(text: str) -> int:
    return 1 + len(text.encode("utf-8")) // 4


class _Runtime:
    load_seconds = 0.0  # the parser requires total >= load + inference, and total is measured wall time

    def tokenize(self, texts: tuple[str, ...], *, max_tokens: int) -> tuple[TokenizedRecord, ...]:
        records = []
        for text in texts:
            before = _tokens(text)
            used = min(before, max_tokens)
            records.append(TokenizedRecord((1,) * max_tokens, (1,) * used + (0,) * (max_tokens - used),
                                           (0,) * max_tokens, before, used, int(before > max_tokens),
                                           before > max_tokens))
        return tuple(records)

    def embed(self, batch: tuple[TokenizedRecord, ...]) -> tuple[tuple[float, ...], ...]:
        return tuple((1.0,) + (0.0,) * (kernel.MODEL_DIMENSIONS - 1) for _ in batch)


def _records() -> tuple[tuple[SemanticText, ...], tuple[SemanticText, ...]]:
    documents = tuple(SemanticText(f"document:sha256:{index:064x}", f"generated public text {index} " * (index + 1),
                                   SemanticMode.DOCUMENT) for index in range(3))
    queries = tuple(SemanticText(f"query:matched-{ordinal:02}", f"generated clue {ordinal}", SemanticMode.QUERY)
                    for ordinal in (1, 4))
    return documents, queries


def _request(records: tuple[SemanticText, ...], attempt_id: str) -> bytes:
    publications = SimpleNamespace(inputs=SimpleNamespace(commitment=SimpleNamespace(evaluation_sha256="1" * 64)))
    return split_request_bytes(records, attempt_id=attempt_id, plan_identity="2" * 64,
                               publications=publications,  # type: ignore[arg-type]
                               publication_identity="sha256:" + "3" * 64, report_identity="sha256:" + "5" * 64,
                               artifact_profile_identity=PROFILE)


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request_raw: bytes) -> tuple[dict[str, bytes], str, dict]:
    request = json.loads(request_raw)
    root = tmp_path / request["attempt_id"]
    root.mkdir()
    (root / "request.json").write_bytes(request_raw)
    closure = worker._source_digests(worker._source_files())
    admission = {
        "schema": worker.CONTROLLER_ADMISSION_SCHEMA, "phase": "unit-w5-diagnostic",
        "operator_authority_sha256": "sha256:" + "a" * 64, "gate_references": {"unit": "sha256:" + "b" * 64},
        "bounded_component_execution_admitted": True, "request_sha256": digest_bytes(request_raw),
        **{name: request[name] for name in ("input_identity", "representation_report_identity",
                                            "publication_identity", "artifact_profile_identity")},
        "candidate_closure_digests": closure, "scope": "generated single-mode diagnostic request",
    }
    admission_raw = json.dumps(admission, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    (root / "admission.json").write_bytes(admission_raw)
    (root / "artifacts" / "model").mkdir(parents=True)
    monkeypatch.setattr(worker, "verify_artifact_directory", lambda _root: SimpleNamespace(source_identity_sha256=PROFILE))
    monkeypatch.setattr(kernel, "verify_artifacts", lambda _profile, model_dir: (model_dir / "m", model_dir / "t"))
    worker.run_worker(root / "request.json", root / "artifacts", root / "output", admission_path=root / "admission.json",
                      expected_admission_sha256=digest_bytes(admission_raw),
                      runtime_factory=lambda *_args: _Runtime())
    directory = root / "output" / request["attempt_id"]
    return {name: (directory / name).read_bytes() for name in MEMBERS}, digest_bytes(admission_raw), closure


def _verify(mode: str, request_raw: bytes, members: dict[str, bytes], admission: str, closure: dict, **change: Any):
    options = {"mode": mode, "request_raw": request_raw, "members": members,
               "expected_request_sha256": digest_bytes(request_raw), "expected_controller_admission_sha256": admission,
               "expected_artifact_profile_identity": PROFILE, "expected_source_closure": closure} | change
    return verify_split_response(**options)


@pytest.mark.parametrize("mode", ("document", "query"))
def test_the_frozen_worker_accepts_each_single_mode_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str,
) -> None:
    documents, queries = _records()
    records = documents if mode == "document" else queries
    request_raw = _request(records, f"w5-diagnostic-{mode}-1")
    members, admission, closure = _run(tmp_path, monkeypatch, request_raw)
    raw = _verify(mode, request_raw, members, admission, closure)
    result = read_verifier_output(raw, mode=mode)
    assert [(item.record_id, item.mode, item.token_count_before_limit) for item in result.records] == [
        (item.record_id, mode, _tokens((QUERY_PREFIX if mode == "query" else "") + item.text)) for item in records]
    assert result.model_input_bytes == sum(len(((QUERY_PREFIX if mode == "query" else "") + item.text).encode())
                                           for item in records)
    assert result.partial is False and result.request_sha256 == digest_bytes(request_raw)
    assert b"vector" not in raw and b"generated" not in raw and b"elapsed" not in raw
    with pytest.raises(ValueError, match="w5_diagnostic_verifier_output$"):
        read_verifier_output(raw, mode="query" if mode == "document" else "document")


def test_a_truncated_single_mode_response_is_partial_and_verified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    long = (SemanticText("document:sha256:" + "f" * 64, "generated long public text " * 120, SemanticMode.DOCUMENT),)
    request_raw = _request(long, "w5-diagnostic-long-1")
    members, admission, closure = _run(tmp_path, monkeypatch, request_raw)
    result = read_verifier_output(_verify("document", request_raw, members, admission, closure), mode="document")
    assert result.partial is True and result.records[0].truncated and result.records[0].token_count_before_limit > 512


def _relink(members: dict[str, bytes], report: dict) -> dict[str, bytes]:
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"
    terminal = json.loads(members["terminal.json"])
    terminal["report_sha256"] = digest_bytes(canonical)
    return members | {"report.json": canonical, "terminal.json": json.dumps(
        terminal, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"}


def test_the_verifier_refuses_mixed_modes_reordering_cost_drift_and_a_wrong_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    documents, queries = _records()
    mixed = _request((*documents, *queries), "w5-diagnostic-mixed-1")
    members, admission, closure = _run(tmp_path, monkeypatch, mixed)
    for mode in ("document", "query"):
        with pytest.raises(ValueError, match="w5_diagnostic_verifier_single_mode$"):
            _verify(mode, mixed, members, admission, closure)
    request_raw = _request(documents, "w5-diagnostic-document-2")
    members, admission, closure = _run(tmp_path, monkeypatch, request_raw)
    with pytest.raises(RepresentationValidationError):
        _verify("document", request_raw, members, "sha256:" + "9" * 64, closure)
    with pytest.raises(ValueError, match="w5_diagnostic_verifier_request$"):
        _verify("document", request_raw, members, admission, closure, expected_request_sha256="sha256:" + "8" * 64)
    with pytest.raises(ValueError, match="w5_diagnostic_verifier_response$"):
        _verify("document", request_raw, members, admission, closure,
                expected_artifact_profile_identity="sha256:" + "7" * 64)
    report = json.loads(members["report.json"])
    reordered = dict(report, embeddings=list(reversed(report["embeddings"])))
    with pytest.raises(ValueError):
        _verify("document", request_raw, _relink(members, reordered), admission, closure)
    drifted = dict(report, cost=dict(report["cost"], model_input_bytes=report["cost"]["model_input_bytes"] + 1))
    with pytest.raises(ValueError):
        _verify("document", request_raw, _relink(members, drifted), admission, closure)
