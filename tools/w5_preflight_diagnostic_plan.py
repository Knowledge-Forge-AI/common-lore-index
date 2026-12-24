"""Plan, envelope, envelope review and approval of the W5 preflight diagnostic (ADR 0244; recovery spec 5.2, 5.4, 5.6).

Four closed canonical-JSON records bind one diagnostic run before any engine call:

- the **envelope** (reviewed at O2): H's commit and tree, the cohort, the digest of attempt 1's reviewed runtime
  envelope and the nine pins that must be byte-identical to it, H's recomputed ``publication_inputs``, the digests
  of the diagnostic program, the runtime (the database and guest images and the engine image store they are pinned
  for, phase, guest and PostgreSQL ids, the database arguments), P's
  network literal (R5b2 ruling S2), the init program, the P and V capsule manifests, P's grants, the private
  markers P's scope refuses (G.10 reading R10), the admission constants and the engine call set;
- its **review**, which names the envelope's digest and passes;
- the **plan**: the index, the cohort and commitment, H, the envelope and review digests, the two worker attempt
  ids, the catalog identity, and the two digests the controller cannot recompute, ``attempt_1_sha256`` and
  ``item_7_check_sha256`` (R5b2 open item "plan sources");
- the operator **approval**, bound to the plan digest and to the index.

``record_matches_plan`` is the check that binds a record's ``publication_inputs`` triple to the plan and the envelope
(spec 5.2). ``read_custody_directory`` is the input-directory refusal (spec 5.2, G.10 reading R6), and
``create_run_root`` the exclusive per-approval run root (spec 5.4). Host-side; standard library plus the shared
digest primitives; it decodes no case row.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
from types import MappingProxyType
from typing import Any

from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import InputCommitment, require_match

PLAN_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-plan-v1"
# W5REC-R9 (O2 finding B1): v2 splits the runtime image into a database image and a guest image; v1 is refused.
ENVELOPE_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-envelope-v2"
REVIEW_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-envelope-review-v1"
APPROVAL_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-approval-v1"
# G.10 reading R9: the packet mirrors ``matched_worker_admission_bytes`` field for field with these values.
ADMISSION_PHASE = "w5-matched-preflight-diagnostic"
ADMISSION_SCOPE = "held_out"
# R5b2 ruling S2: P joins only the disposable diagnostic database's namespace; the controller renders the id.
MEASUREMENT_NETWORK = "container:diagnostic-database"
# Spec 5.2: byte-identical to attempt 1's reviewed runtime envelope.
ATTEMPT_1_PINS = ("protocol", "input_commitment", "release_wheel", "oci_archive", "model", "model_bootstrap",
                  "model_requirements", "model_source_manifest", "worker_closure")
CUSTODY_MEMBER = "evaluator.tar"
CUSTODY_LIMIT = 1024 * 1024
MAX_INDEX = 4
RECORD_LIMIT = 64 * 1024
RUN_ROOT = re.compile(r"\Adiagnostic-[1-4]-[0-9a-f]{12}\Z")
ATTEMPT_ID = re.compile(r"\Aw5-diag-[a-z0-9][a-z0-9-]{0,62}\Z")
_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
_PIN = re.compile(r"\Asha256:[0-9a-f]{64}\Z")
_GIT = re.compile(r"\A[0-9a-f]{40}\Z")
_IMAGE = re.compile(r"\Asha256:[0-9a-f]{64}\Z")
_PHASE = re.compile(r"\A[a-z0-9][a-z0-9-]{0,69}\Z")
_PROGRAM_PATH = re.compile(r"\Atools/(?:w5_preflight_diagnostic_[a-z_]+|run_w5_heldout_preflight_diagnostic)\.py\Z")
_ENVELOPE_FIELDS = ("schema", "commit", "tree", "cohort_sha256", "attempt_1_envelope_sha256", "pins",
                    "publication_inputs_sha256", "diagnostic_program", "runtime", "measurement_network",
                    "init_program_sha256", "capsules", "grants_sha256", "private_markers_sha256", "admission",
                    "engine_call_set_sha256")
_RUNTIME_FIELDS = ("database_image", "guest_image", "image_store", "phase", "guest_uid", "guest_gid",
                   "postgres_uid", "postgres_port", "database_args_sha256")
# O2 finding m18: each image pin is the identifier the engine's image store reports for that image, which is what
# ``docker image inspect --format {{.Id}}`` prints and what a created container's inspected ``Image`` field holds.
# Under the classic store that is the image config digest; under the containerd store it is the image index (or
# manifest) digest. The envelope declares the store the run's engine uses, and every ``Image ==`` check compares the
# inspected value with the pin in that one form.
IMAGE_STORES = ("classic", "containerd")
_PLAN_FIELDS = ("schema", "index", "cohort_sha256", "input_commitment", "head", "envelope_sha256", "review_sha256",
                "attempt_ids", "catalog_identity", "attempt_1_sha256", "item_7_check_sha256")
_COMMITMENT_FIELDS = ("cohort", "evaluation_sha256", "frame_sha256", "cases_sha256", "grading_sha256")


def _hex(value: object, code: str) -> str:
    require_match(type(value) is str and _HEX.fullmatch(value) is not None, code)
    return str(value)


def _pin(value: object, code: str) -> str:
    require_match(type(value) is str and _PIN.fullmatch(value) is not None, code)
    return str(value)


def _positive(value: object, code: str, maximum: int = 2**31 - 1) -> int:
    require_match(type(value) is int and 0 < value <= maximum, code)
    assert isinstance(value, int)
    return int(value)


def _keys(value: object, fields: tuple[str, ...], code: str) -> dict[str, Any]:
    require_match(isinstance(value, dict) and set(value) == set(fields), code)
    assert isinstance(value, dict)
    return value


def _record(raw: object, fields: tuple[str, ...], schema: str, code: str) -> dict[str, Any]:
    """Canonical bounded JSON with exactly ``fields`` and ``schema``; never a superset or a near schema."""
    require_match(type(raw) is bytes and 0 < len(raw) <= RECORD_LIMIT, code)
    assert isinstance(raw, bytes)
    try:
        value = strict_json(raw, maximum_bytes=RECORD_LIMIT)
    except SupplementError:
        require_match(False, code)
        raise AssertionError("unreachable") from None
    record = _keys(value, fields, code)
    require_match(record["schema"] == schema and canonical_bytes(record) == raw, code)
    return record


def sha256_hex(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def private_markers_sha256(markers: tuple[str, ...]) -> str:
    """The envelope's ``private_markers_sha256``: the canonical list P's private-marker scope is built from."""
    require_match(type(markers) is tuple and 0 < len(markers) <= 256 and all(
        type(marker) is str and 0 < len(marker) <= 256 for marker in markers), "w5_diagnostic_private_markers")
    return sha256_hex(canonical_bytes(list(markers)))


@dataclass(frozen=True, slots=True)
class DiagnosticRuntime:
    """The runtime block: the PostgreSQL 16 database runs from ``database_image``; P, W_x, V_x and the init container
    run from ``guest_image`` (O2 finding B1). Both pins are in the form ``image_store`` reports (finding m18)."""

    database_image: str
    guest_image: str
    image_store: str
    phase: str
    guest_uid: int
    guest_gid: int
    postgres_uid: int
    postgres_port: int
    database_args_sha256: str


@dataclass(frozen=True, slots=True)
class DiagnosticAuthority:
    """Everything one approved run is bound to, read from the four records; no case material."""

    index: int
    cohort_sha256: str
    commitment: InputCommitment
    commit: str
    tree: str
    envelope_sha256: str
    review_sha256: str
    plan_sha256: str
    approval_sha256: str
    attempt_1_envelope_sha256: str
    pins: Mapping[str, str]
    publication_inputs_sha256: str
    diagnostic_program: Mapping[str, str]
    runtime: DiagnosticRuntime
    init_program_sha256: str
    capsules: Mapping[str, str]
    grants_sha256: str
    private_markers_sha256: str
    engine_call_set_sha256: str
    document_attempt_id: str
    query_attempt_id: str
    catalog_identity: str
    attempt_1_sha256: str
    item_7_check_sha256: str

    @property
    def publication_inputs(self) -> dict[str, str]:
        """The record's triple (spec 5.2): two values from the plan, one from the envelope."""
        return {"attempt_1_sha256": self.attempt_1_sha256, "head_sha256": self.publication_inputs_sha256,
                "item_7_check_sha256": self.item_7_check_sha256}

    @property
    def artifact_profile_sha256(self) -> str:
        return self.pins["model"].removeprefix("sha256:")

    def gate_references(self) -> dict[str, str]:
        """G.10 reading R9: the diagnostic plan in place of the matched launch plan, and the protocol pin."""
        return {"diagnostic_plan": "sha256:" + self.plan_sha256, "matched_protocol": self.pins["protocol"]}


def _envelope(raw: bytes) -> dict[str, Any]:
    record = _record(raw, _ENVELOPE_FIELDS, ENVELOPE_SCHEMA, "w5_diagnostic_envelope")
    require_match(all(type(record[name]) is str and _GIT.fullmatch(record[name]) is not None
                      for name in ("commit", "tree")), "w5_diagnostic_envelope_source")
    for name in ("cohort_sha256", "attempt_1_envelope_sha256", "publication_inputs_sha256", "init_program_sha256",
                 "grants_sha256", "private_markers_sha256", "engine_call_set_sha256"):
        _hex(record[name], "w5_diagnostic_envelope_digest")
    pins = _keys(record["pins"], ATTEMPT_1_PINS, "w5_diagnostic_envelope_pins")
    for name in ATTEMPT_1_PINS:
        _pin(pins[name], "w5_diagnostic_envelope_pins")
    program = record["diagnostic_program"]
    require_match(isinstance(program, dict) and bool(program) and all(
        type(path) is str and _PROGRAM_PATH.fullmatch(path) is not None for path in program),
        "w5_diagnostic_envelope_program")
    for value in program.values():
        _hex(value, "w5_diagnostic_envelope_program")
    runtime = _keys(record["runtime"], _RUNTIME_FIELDS, "w5_diagnostic_envelope_runtime")
    require_match(all(type(runtime[name]) is str and _IMAGE.fullmatch(runtime[name]) is not None
                      for name in ("database_image", "guest_image"))
                  and runtime["database_image"] != runtime["guest_image"] and runtime["image_store"] in IMAGE_STORES
                  and type(runtime["phase"]) is str and _PHASE.fullmatch(runtime["phase"]) is not None,
                  "w5_diagnostic_envelope_runtime")
    for name in ("guest_uid", "guest_gid", "postgres_uid"):
        _positive(runtime[name], "w5_diagnostic_envelope_runtime")
    _positive(runtime["postgres_port"], "w5_diagnostic_envelope_runtime", 65535)
    _hex(runtime["database_args_sha256"], "w5_diagnostic_envelope_runtime")
    require_match(record["measurement_network"] == MEASUREMENT_NETWORK, "w5_diagnostic_envelope_network")
    capsules = _keys(record["capsules"], ("measurement", "verifier"), "w5_diagnostic_envelope_capsules")
    for value in capsules.values():
        _hex(value, "w5_diagnostic_envelope_capsules")
    require_match(record["admission"] == {"phase": ADMISSION_PHASE, "scope": ADMISSION_SCOPE},
                  "w5_diagnostic_envelope_admission")
    return record


def _plan(raw: bytes) -> dict[str, Any]:
    record = _record(raw, _PLAN_FIELDS, PLAN_SCHEMA, "w5_diagnostic_plan")
    _positive(record["index"], "w5_diagnostic_plan_index", MAX_INDEX)
    for name in ("cohort_sha256", "envelope_sha256", "review_sha256", "attempt_1_sha256", "item_7_check_sha256"):
        _hex(record[name], "w5_diagnostic_plan_digest")
    head = _keys(record["head"], ("commit", "tree"), "w5_diagnostic_plan_head")
    require_match(all(type(head[name]) is str and _GIT.fullmatch(head[name]) is not None for name in head),
                  "w5_diagnostic_plan_head")
    attempts = _keys(record["attempt_ids"], ("document", "query"), "w5_diagnostic_plan_attempts")
    require_match(all(type(value) is str and ATTEMPT_ID.fullmatch(value) is not None for value in attempts.values())
                  and attempts["document"] != attempts["query"], "w5_diagnostic_plan_attempts")
    # The operational provisioning's form (``w5_heldout_operational_provisioning.py:178``): ``sha256:`` + 64 hex.
    _pin(record["catalog_identity"], "w5_diagnostic_plan_catalog")
    _keys(record["input_commitment"], _COMMITMENT_FIELDS, "w5_diagnostic_plan_commitment")
    return record


def bind_diagnostic(
    *, envelope_raw: bytes, review_raw: bytes, plan_raw: bytes, approval_raw: bytes, head: tuple[str, str],
    index: int,
) -> DiagnosticAuthority:
    """Bind the four records to each other, to the running checkout's H and to the index the preconditions gave."""
    envelope = _envelope(envelope_raw)
    envelope_sha256 = sha256_hex(envelope_raw)
    review = _record(review_raw, ("schema", "envelope_sha256", "review_result_sha256", "verdict"), REVIEW_SCHEMA,
                     "w5_diagnostic_review")
    require_match(review["verdict"] == "pass" and review["envelope_sha256"] == envelope_sha256,
                  "w5_diagnostic_review_target")
    _hex(review["review_result_sha256"], "w5_diagnostic_review_target")
    plan = _plan(plan_raw)
    plan_sha256 = sha256_hex(plan_raw)
    require_match(plan["envelope_sha256"] == envelope_sha256 and plan["review_sha256"] == sha256_hex(review_raw),
                  "w5_diagnostic_plan_envelope")
    require_match((plan["head"]["commit"], plan["head"]["tree"]) == (envelope["commit"], envelope["tree"]) == head,
                  "w5_diagnostic_plan_head")
    require_match(plan["cohort_sha256"] == envelope["cohort_sha256"], "w5_diagnostic_plan_cohort")
    try:
        commitment = InputCommitment(**plan["input_commitment"])
    except (TypeError, ValueError):
        require_match(False, "w5_diagnostic_plan_commitment")
        raise AssertionError("unreachable") from None
    require_match(digest_json(asdict(commitment)) == envelope["pins"]["input_commitment"],
                  "w5_diagnostic_plan_commitment")
    approval = _record(approval_raw, ("schema", "plan_sha256", "index", "verdict"), APPROVAL_SCHEMA,
                       "w5_diagnostic_approval")
    require_match(approval["verdict"] == "approve" and approval["plan_sha256"] == plan_sha256,
                  "w5_diagnostic_approval_plan")
    require_match(type(index) is int and approval["index"] == plan["index"] == index, "w5_diagnostic_approval_index")
    runtime = envelope["runtime"]
    return DiagnosticAuthority(
        index, plan["cohort_sha256"], commitment, envelope["commit"], envelope["tree"], envelope_sha256,
        sha256_hex(review_raw), plan_sha256, sha256_hex(approval_raw), envelope["attempt_1_envelope_sha256"],
        MappingProxyType(dict(envelope["pins"])), envelope["publication_inputs_sha256"],
        MappingProxyType(dict(envelope["diagnostic_program"])), DiagnosticRuntime(**runtime),
        envelope["init_program_sha256"], MappingProxyType(dict(envelope["capsules"])), envelope["grants_sha256"],
        envelope["private_markers_sha256"], envelope["engine_call_set_sha256"], plan["attempt_ids"]["document"],
        plan["attempt_ids"]["query"], plan["catalog_identity"], plan["attempt_1_sha256"], plan["item_7_check_sha256"],
    )


def bind_attempt_1(authority: DiagnosticAuthority, *, attempt_1_envelope_raw: bytes,
                   attempt_1_pins: Mapping[str, str]) -> None:
    """Attempt 1's reviewed envelope: its digest is the envelope's, its nine pins are byte-identical, and its
    ``publication_inputs`` pin is the plan's ``attempt_1_sha256`` (spec 5.2). ``attempt_1_pins`` is
    ``read_runtime_pins(attempt_1_envelope_raw).pins``, normalized ``sha256:`` values.

    Naming (O2 finding m1): the envelope's ``attempt_1_envelope_sha256`` is the SHA-256 of attempt 1's runtime-envelope
    file; the plan's ``attempt_1_sha256`` is the ``publication_inputs`` pin inside that file. They are different
    digests, and swapping them refuses here, before the run root."""
    require_match(type(authority) is DiagnosticAuthority and type(attempt_1_envelope_raw) is bytes
                  and sha256_hex(attempt_1_envelope_raw) == authority.attempt_1_envelope_sha256,
                  "w5_diagnostic_attempt_1_envelope")
    require_match(isinstance(attempt_1_pins, Mapping)
                  and all(attempt_1_pins.get(name) == authority.pins[name] for name in ATTEMPT_1_PINS),
                  "w5_diagnostic_attempt_1_pins")
    require_match(attempt_1_pins.get("publication_inputs") == "sha256:" + authority.attempt_1_sha256,
                  "w5_diagnostic_attempt_1_publication_inputs")


def verify_computed(authority: DiagnosticAuthority, computed: Mapping[str, object]) -> None:
    """Every envelope value the controller recomputes on its own checkout must equal the pin (spec 5.6)."""
    expected = {
        "publication_inputs_sha256": authority.publication_inputs_sha256,
        "diagnostic_program": dict(authority.diagnostic_program),
        "init_program_sha256": authority.init_program_sha256,
        "grants_sha256": authority.grants_sha256,
        "private_markers_sha256": authority.private_markers_sha256,
        "engine_call_set_sha256": authority.engine_call_set_sha256,
        "capsules": dict(authority.capsules),
    }
    require_match(isinstance(computed, Mapping) and set(computed) == set(expected), "w5_diagnostic_envelope_computed")
    for name, value in expected.items():
        require_match(computed[name] == value, "w5_diagnostic_envelope_" + name)


def record_matches_plan(record: Mapping[str, Any], authority: DiagnosticAuthority) -> None:
    """The record is this run's: its index, cohort, H, plan, envelope and ``publication_inputs`` triple."""
    require_match(isinstance(record, Mapping) and type(authority) is DiagnosticAuthority, "w5_diagnostic_record_plan")
    require_match(record.get("publication_inputs") == authority.publication_inputs,
                  "w5_diagnostic_record_publication_inputs_plan")
    require_match(
        record.get("index") == authority.index and record.get("cohort_sha256") == authority.cohort_sha256
        and record.get("commitment_sha256") == authority.commitment.evaluation_sha256
        and record.get("plan_sha256") == authority.plan_sha256
        and record.get("envelope_sha256") == authority.envelope_sha256
        and record.get("head") == {"commit": authority.commit, "tree": authority.tree}
        and record.get("query_attempt_id_sha256")
        == hashlib.sha256(authority.query_attempt_id.encode("utf-8")).hexdigest(),
        "w5_diagnostic_record_plan")


def read_custody_directory(path: Path, commitment: InputCommitment) -> tuple[int, int]:
    """The input-directory refusal (spec 5.2): a private directory holding exactly ``evaluator.tar``, committed."""
    require_match(isinstance(path, Path) and path.is_absolute() and type(commitment) is InputCommitment,
                  "w5_diagnostic_custody_path")
    try:
        info = path.lstat()
    except OSError:
        require_match(False, "w5_diagnostic_custody_path")
        raise AssertionError("unreachable") from None
    require_match(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700
                  and path.resolve(strict=True) == path, "w5_diagnostic_custody_private")
    names = sorted(os.listdir(path))
    require_match("grade.tar" not in names, "w5_diagnostic_custody_grade")
    require_match(names == [CUSTODY_MEMBER], "w5_diagnostic_custody_members")
    member = path / CUSTODY_MEMBER
    descriptor = os.open(member, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        require_match(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= CUSTODY_LIMIT,
                      "w5_diagnostic_custody_member")
        raw = stream.read(CUSTODY_LIMIT + 1)
    require_match(len(raw) == before.st_size and sha256_hex(raw) == commitment.evaluation_sha256,
                  "w5_diagnostic_custody_digest")
    return info.st_dev, info.st_ino


def create_run_root(runs_root: Path, *, index: int, approval_sha256: str) -> Path:
    """Exclusive ``diagnostic-<n>-<approval12>`` under the custodian's private runs root; a replay refuses."""
    require_match(isinstance(runs_root, Path) and runs_root.is_absolute() and runs_root.resolve(strict=True) == runs_root,
                  "w5_diagnostic_runs_root")
    info = runs_root.lstat()
    require_match(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                  "w5_diagnostic_runs_root")
    name = f"diagnostic-{index}-{_hex(approval_sha256, 'w5_diagnostic_run_root')[:12]}"
    require_match(RUN_ROOT.fullmatch(name) is not None, "w5_diagnostic_run_root")
    root = runs_root / name
    try:
        root.mkdir(mode=0o700)
    except FileExistsError:
        require_match(False, "w5_diagnostic_run_root_exists")
    return root
