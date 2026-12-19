"""Fixtures of the W5 preflight diagnostic plan and ``prepare_run`` tests (split in W5REC-R9).

Generated records, generated ledgers (R4b's builder), a generated custody directory and a generated model root only.
W5REC-R9: the envelope is v2 (a database image and a guest image, the image store, O2 findings B1 and m18), the host
database arguments start the database image under the pinned digest, and the model root holds a source capsule whose
manifest, files and worker closure match the envelope pins (finding M6). The artifact profile verifier is replaced
by ``fake_artifacts``; the real one verifies against the frozen production document.
"""

from dataclasses import asdict
import functools
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import run_w5_heldout_preflight_diagnostic as entry
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_inputs import InputCommitment
from w5_generated_recovery_ledger import build_generated_ledgers, write_generated_diagnostic
from w5_heldout_reviewed_runtime import _PINS_V2
from w5_preflight_diagnostic_engine import call_set_sha256
from w5_preflight_diagnostic_grants import grants_sha256
from w5_preflight_diagnostic_plan import (
    ADMISSION_PHASE, ADMISSION_SCOPE, ATTEMPT_1_PINS, ENVELOPE_SCHEMA, MEASUREMENT_NETWORK, bind_diagnostic,
    private_markers_sha256,
)
from w5_preflight_diagnostic_prespend import check_worker_sources
from w5_preflight_diagnostic_render import init_program_sha256

REPO = Path(__file__).resolve().parents[5]
COHORT = "4" * 64
HEAD = ("a" * 40, "b" * 40)
EVALUATOR = b"generated evaluator archive bytes"
MARKERS = ("generated-private-marker",)
DATABASE_IMAGE = "sha256:" + "9" * 64
GUEST_IMAGE = "sha256:" + "8" * 64
DATABASE_ARGS = ("--pull", "never", "--network", "none", "--entrypoint", "/bin/sh", DATABASE_IMAGE, "-c",
                 "exec generated-database")
# The generated worker source capsule: bare names, as the model archive keys them.
SOURCES = {"retrieval_evaluation_attempts.py": b"# generated attempts\n",
           "retrieval_semantic_generator_worker.py": b"# generated worker entry\n"}
SOURCE_DIGESTS = {name: "sha256:" + hashlib.sha256(raw).hexdigest() for name, raw in sorted(SOURCES.items())}
MANIFEST = json.dumps(SOURCE_DIGESTS, sort_keys=True, separators=(",", ":")).encode()
WORKER_CLOSURE = {"retrieval_evaluation_attempts.py": SOURCE_DIGESTS["retrieval_evaluation_attempts.py"]}
REQUIREMENTS = "generated-offline-requirements\n"
PIN = {name: "sha256:" + hashlib.sha256(name.encode()).hexdigest() for name in ATTEMPT_1_PINS}
# ``prepare_run`` checks these against the checkout, the host configuration and the model root before the run root.
PIN["worker_closure"] = closure_identity("worker", WORKER_CLOSURE)
PIN["model_bootstrap"] = "sha256:" + hashlib.sha256((REPO / "tools/w5_model_worker_preimport.py").read_bytes()).hexdigest()
PIN["model_source_manifest"] = "sha256:" + hashlib.sha256(MANIFEST).hexdigest()
PIN["model_requirements"] = "sha256:" + hashlib.sha256(REQUIREMENTS.encode()).hexdigest()
CAPSULES = {"measurement": "a" * 64, "verifier": "b" * 64}
ATTEMPT_1_PUBLICATION_INPUTS = "5" * 64


def _hex(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


COMMITMENT = InputCommitment("generated-cohort", hashlib.sha256(EVALUATOR).hexdigest(), _hex("frame"), _hex("cases"),
                             _hex("grading"))
PIN["input_commitment"] = digest_json(asdict(COMMITMENT))


def runtime_block(**changes: Any) -> dict[str, Any]:
    return {"database_image": DATABASE_IMAGE, "guest_image": GUEST_IMAGE, "image_store": "classic",
            "phase": "w5-diagnostic-generated", "guest_uid": 1000, "guest_gid": 1000, "postgres_uid": 999,
            "postgres_port": 5432, "database_args_sha256": hashlib.sha256(canonical_bytes(list(DATABASE_ARGS))).hexdigest(),
            } | changes


def attempt_1_envelope(**changes: str) -> bytes:
    pins = {name: PIN.get(name, "sha256:" + _hex("attempt-1-" + name)) for name in _PINS_V2}
    pins["publication_inputs"] = "sha256:" + ATTEMPT_1_PUBLICATION_INPUTS
    pins |= changes
    return canonical_bytes({"schema": "cloe-w5-heldout-runtime-v2", "commit": "c" * 40, "tree": "d" * 40,
                            "cohort_sha256": "sha256:" + COHORT, "pins": pins})


class Records:
    """A consistent envelope, review, plan and approval; ``change`` edits one record before encoding."""

    def __init__(self, *, index: int = 1, change: dict[str, Any] | None = None) -> None:
        change = change or {}
        self.envelope_value = {
            "schema": ENVELOPE_SCHEMA, "commit": HEAD[0], "tree": HEAD[1],
            "cohort_sha256": COHORT, "attempt_1_envelope_sha256": hashlib.sha256(attempt_1_envelope()).hexdigest(),
            "pins": dict(PIN), "publication_inputs_sha256": "6" * 64,
            "diagnostic_program": {"tools/w5_preflight_diagnostic_plan.py": "7" * 64},
            "runtime": runtime_block(),
            "measurement_network": MEASUREMENT_NETWORK, "init_program_sha256": init_program_sha256(),
            "capsules": dict(CAPSULES), "grants_sha256": grants_sha256(),
            "private_markers_sha256": private_markers_sha256(MARKERS),
            "admission": {"phase": ADMISSION_PHASE, "scope": ADMISSION_SCOPE},
            "engine_call_set_sha256": call_set_sha256(),
        } | change.get("envelope", {})
        self.envelope = canonical_bytes(self.envelope_value)
        self.review = canonical_bytes({
            "schema": "cloe-w5-heldout-preflight-diagnostic-envelope-review-v1",
            "envelope_sha256": hashlib.sha256(self.envelope).hexdigest(), "review_result_sha256": "c" * 64,
            "verdict": "pass"} | change.get("review", {}))
        self.plan = canonical_bytes({
            "schema": "cloe-w5-heldout-preflight-diagnostic-plan-v1", "index": index, "cohort_sha256": COHORT,
            "input_commitment": asdict(COMMITMENT), "head": {"commit": HEAD[0], "tree": HEAD[1]},
            "envelope_sha256": hashlib.sha256(self.envelope).hexdigest(),
            "review_sha256": hashlib.sha256(self.review).hexdigest(),
            "attempt_ids": {"document": "w5-diag-document-1", "query": "w5-diag-query-1"},
            "catalog_identity": "sha256:" + "d" * 64, "attempt_1_sha256": ATTEMPT_1_PUBLICATION_INPUTS,
            "item_7_check_sha256": "e" * 64} | change.get("plan", {}))
        self.approval = canonical_bytes({
            "schema": "cloe-w5-heldout-preflight-diagnostic-approval-v1",
            "plan_sha256": hashlib.sha256(self.plan).hexdigest(), "index": index,
            "verdict": "approve"} | change.get("approval", {}))

    def bind(self, *, head: tuple[str, str] = HEAD, index: int = 1):
        return bind_diagnostic(envelope_raw=self.envelope, review_raw=self.review, plan_raw=self.plan,
                               approval_raw=self.approval, head=head, index=index)


def refused(code: str, call, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(ValueError) as caught:
        call(*args, **kwargs)
    assert str(caught.value) == "matched_input:" + code


def custody(base: Path, **members: bytes) -> Path:
    path = base / "custody"
    path.mkdir(mode=0o700)
    for name, raw in members.items():
        (path / name).write_bytes(raw)
    return path.resolve()


def model_root(base: Path) -> Path:
    """The generated model root: the pinned manifest, the source capsule it names and an artifacts directory."""
    root = base / "model"
    (root / "source").mkdir(parents=True)
    (root / "artifacts").mkdir()
    (root / "worker-source-manifest.json").write_bytes(MANIFEST)
    for name, raw in SOURCES.items():
        (root / "source" / name).write_bytes(raw)
    return root


def fake_artifacts(root: Path) -> SimpleNamespace:
    """The artifact verifier's seam: the pinned profile identity when ``root`` exists, as the real verifier does."""
    if not root.is_dir():
        raise ValueError("matched_input:w5_generated_artifacts_absent")
    return SimpleNamespace(source_identity_sha256=PIN["model"])


worker_sources = functools.partial(check_worker_sources, verify_artifacts=fake_artifacts,
                                   requirements=lambda _profile: REQUIREMENTS)


class Census:
    def __init__(self, containers: frozenset[str] = frozenset(), volumes: frozenset[str] = frozenset()) -> None:
        self.found = (containers, volumes)
        self.calls = 0

    def __call__(self) -> tuple[frozenset[str], frozenset[str]]:
        self.calls += 1
        return self.found


def computed(**changes: Any) -> dict[str, Any]:
    return {"publication_inputs_sha256": "6" * 64,
            "diagnostic_program": {"tools/w5_preflight_diagnostic_plan.py": "7" * 64},
            "init_program_sha256": init_program_sha256(), "grants_sha256": grants_sha256(),
            "private_markers_sha256": private_markers_sha256(MARKERS), "engine_call_set_sha256": call_set_sha256(),
            "capsules": dict(CAPSULES)} | changes


class Host:
    """Generated ledgers, records on disk, custody, a model root and a fake checkout for ``prepare_run``."""

    def __init__(self, base: Path, *, records: Records | None = None, index: int = 1) -> None:
        base = base.resolve()
        roots = {name: base / name for name in ("reservation", "recovery", "runs", "records")}
        for root in roots.values():
            root.mkdir(mode=0o700)
        built = build_generated_ledgers(roots["reservation"], roots["recovery"], cohort_sha256="sha256:" + COHORT)
        self.ledgers: dict[str, Any] = {"reservation_root": roots["reservation"], "recovery_root": roots["recovery"],
                        "reservation_identity": built.reservation_identity,
                        "recovery_identity": built.recovery_identity, "cohort_sha256": "sha256:" + COHORT}
        for _ in range(index - 1):
            write_generated_diagnostic(roots["reservation"], roots["recovery"], **{
                key: value for key, value in self.ledgers.items() if not key.endswith("_root")})
        records = records or Records(index=index)
        raw = {"envelope": records.envelope, "review": records.review, "plan": records.plan,
               "approval": records.approval, "attempt_1_envelope": attempt_1_envelope()}
        for name, value in raw.items():
            (roots["records"] / name).write_bytes(value)
        self.model = model_root(base)
        paths = {"custody": custody(base, **{"evaluator.tar": EVALUATOR}), "runs_root": roots["runs"],
                 "reservation_root": roots["reservation"], "recovery_root": roots["recovery"], "model_root": self.model,
                 "docker": Path("/usr/local/bin/docker"), "socket": base / "docker.sock",
                 "psql": Path("/usr/bin/psql"), "nsenter": Path("/usr/bin/nsenter")}
        self.config = canonical_bytes({
            "schema": entry.HOST_SCHEMA, "cohort_sha256": "sha256:" + COHORT,
            "records": {name: str(roots["records"] / name) for name in raw},
            **{name: str(path) for name, path in paths.items()},
            "reservation_identity": list(built.reservation_identity),
            "recovery_identity": list(built.recovery_identity),
            "worker_source_closure": dict(WORKER_CLOSURE),
            "private_markers": list(MARKERS), "database": {"args": list(DATABASE_ARGS), "environment": []},
        })
        self.runs = roots["runs"]

    def prepare(self, census: Census, monkeypatch: pytest.MonkeyPatch, *, values: dict | None = None,
                config: bytes | None = None, sources=worker_sources):
        monkeypatch.setattr(entry, "recompute", lambda repo, authority, markers: values or computed())
        monkeypatch.setattr(entry, "check_worker_sources", sources)
        return entry.prepare_run(entry.read_host_inputs(config or self.config), engine={"census": census}, repo=REPO,
                                 source=lambda repo: HEAD)
