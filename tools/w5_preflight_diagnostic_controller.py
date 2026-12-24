"""The host controller's run sequence of the W5 preflight diagnostic (ADR 0244; recovery spec 5.1, 5.4, 9 item 9).

The controller never decodes a case row: it imports no case decoder, and its only reads of P's outputs are the
closed identities file, the request digests (hashing is not parsing) and the section 5.3 measurement. It drives the
engine only through the closed call set of ``w5_preflight_diagnostic_engine``, and only these steps name a response
volume: ``volume_create``, the init container's create, W_x's create, V_x's create and ``volume_remove``.

Sequence (spec 5.4 and G.4 causes in brackets); a failure before the database refuses without a record:

1. preconditions give n; the four records bind to n and to the checkout's H; attempt 1's envelope, H's
   ``publication_inputs`` and every recomputed envelope value (both capsule manifests included), the worker source
   closure and the model bootstrap are checked, then the database image and the on-disk worker sources (W5REC-R9);
   the custody directory is refused unless
   it holds exactly the committed ``evaluator.tar``; the name-only census must be empty; the run root is created
   exclusively;
2. inside the owned diagnostic database: the publication and P's login [publication];
3. P-requests [measurement_guest_requests], then the identities file [admission_identities];
4. for D, then Q: a fresh volume and its init container, W_x [worker_x], V_x [verifier_x], the volume removed;
5. P-measure [measurement_guest_measure], then the closed measurement [measurement_refused];
6. after the database is removed, the census must be empty [cleanup_unverified];
7. the record is built, checked against the plan and envelope, and written through ``record_diagnostic``.

W5REC-R11 (spec 5.3, Appendix K): when the record's cause is ``publication`` or ``cleanup_unverified``, the two
host-observed causes whose code P cannot choose, ``refusal.json`` is written beside ``record.json``. It names each such failed
stage's closed refusal code (``w5_preflight_diagnostic_refusal.refusal_code`` for publication, the constant
``CLEANUP_CODE`` for cleanup) in stage order, so a publication code survives a later cleanup failure, and binds the
record's digest. The record and the ledger member are unchanged.

W5REC-R13 (spec 8.3, Appendix K): P runs its two stages in two one-use containers, and each builds its private
marker scope. The scope id enters every descriptor identity, document record id and the representation report
identity, so a scope id minted per process made P-measure's rebuilt R_D and R_Q differ from P-requests' bytes. The
controller now mints the run's id once per ``_Run`` (``"ptscope1:"`` and 256 random bits from ``secrets``, never
reused and never derived from the markers) and writes it into both stage inputs only; it never reaches the record,
the ledger, ``refusal.json``, W_x or V_x.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
import os
from pathlib import Path
import secrets
import stat
from typing import Any

from retrieval_body_study_files import publish_member, read_member
from retrieval_w5_matched_inputs import require_match
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_native_role_host import HostRuntime
from w5_native_role_inspection import measure_role_backings
from w5_native_role_lifecycle import RoleExit, run_owned_role
from w5_model_worker_preimport import launch_argv
from w5_preflight_diagnostic_capsule import capsule_command
from w5_preflight_diagnostic_identities import MEMBER as IDENTITIES_MEMBER
from w5_preflight_diagnostic_identities import admission_packet, read_admission_identities
from w5_preflight_diagnostic_inputs import (
    COMMITMENT_FIELDS, EXPECTATIONS_MEMBER, INPUT_MEMBER, MEASUREMENT_MEMBER, MODES, OUTPUT_MEMBER, REMOVAL_MEMBER,
    REQUEST_MEMBER, REQUEST_MEMBERS, VERIFIER_MEMBERS, encode_measurement_input, encode_verifier_expectations,
    removal_record,
)
from w5_preflight_diagnostic_output import canonical, diagnostic_record, read_measurement
from w5_preflight_diagnostic_plan import (
    ADMISSION_PHASE, ADMISSION_SCOPE, DiagnosticAuthority, record_matches_plan,
)
from w5_preflight_diagnostic_refusal import CODED_CAUSES, REFUSAL_MEMBER, refusal_code, refusal_record
from w5_preflight_diagnostic_render import (
    check_diagnostic_guest, check_diagnostic_worker, init_arguments, measurement_arguments, verifier_arguments,
    worker_arguments,
)

MEMBER_LIMIT = 4 * 1024 * 1024
# The one code of every cleanup_unverified stage: a removal or census failure can follow P's stages, so its own
# exception never reaches refusal.json and P gains no channel beyond the cause itself (spec Appendix K, K.R2).
CLEANUP_CODE = "matched_input:w5_diagnostic_cleanup"
WORKER_MOUNTS = ("/source", "/control", "/model", "/request", "/admission")


class StageFailed(Exception):
    """A controller-observed stage failed; ``cause`` is its closed G.4 incomplete cause."""

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


@dataclass(frozen=True, slots=True)
class Publication:
    """What the host's publication step returns: the roots P reads, its controls and its login."""

    evaluator: Path
    publications: Path
    controls: Path
    publication_digests: Mapping[str, str]
    postgres_config: Path
    authority_sha256: str


@dataclass(frozen=True, slots=True)
class Worker:
    """The staged model mounts W_x reuses read-only, and the closure the packet and V_x expect."""

    mounts: Mapping[str, Path]
    bootstrap: bytes
    source_manifest_sha256: str
    requirements_sha256: str
    source_closure: Mapping[str, str]


@dataclass(slots=True)
class DiagnosticHost:
    """The host steps the controller composes; ``bind_host`` in the entry point binds the frozen functions."""

    own_database: Callable[[Callable[[str], bytes]], bytes]
    publish: Callable[[str, Path], Publication]
    stage_worker: Callable[[Path], Worker]
    stage_capsule: Callable[[Path, str], None]
    private_markers: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class GuestOwner:
    """The guest uid and gid a fresh root is owned by (``HostRuntime``'s two fields ``guest_root`` reads)."""

    uid: int
    gid: int


def guest_root(parent: Path, name: str, runtime: HostRuntime | GuestOwner) -> Path:
    """A fresh private directory owned by the guest, as ``allocate_generated_role_roots`` makes them."""
    path = parent / name
    path.mkdir(mode=0o700)
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        if (info.st_uid, info.st_gid) != (runtime.uid, runtime.gid):
            os.fchown(descriptor, runtime.uid, runtime.gid)
        info = os.fstat(descriptor)
        require_match((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (runtime.uid, runtime.gid, 0o700),
                      "w5_diagnostic_guest_root")
    finally:
        os.close(descriptor)
    return path


def _publish(root: Path, runtime: HostRuntime, members: Mapping[str, bytes]) -> None:
    publish = bind_guest_member_publisher(root, guest_uid=runtime.uid, guest_gid=runtime.gid, maximum=MEMBER_LIMIT)
    for name, raw in members.items():
        publish(name, raw)


class _Run:
    """One approved run: its engine, host, runtime, run root and the stages that have succeeded."""

    def __init__(self, authority: DiagnosticAuthority, *, engine: Mapping[str, Callable[..., Any]],
                 host: DiagnosticHost, root: Path, database: str) -> None:
        settings = authority.runtime
        self.authority, self.engine, self.host, self.root, self.database = authority, engine, host, root, database
        # O2 finding B1: every guest (P, W_x, V_x, init) runs from the guest image; only the database uses its own.
        self.runtime = HostRuntime(settings.guest_image, settings.phase, settings.guest_uid, settings.guest_gid, database)
        self.runtime.validate()
        # The closed code of a host-side staging failure that ``run_stages`` reports as ``publication``.
        self.refusal: str | None = None
        # W5REC-R13: the run's one privacy scope id, the same in both of P's stage inputs (spec 5.1, Appendix K).
        self.privacy_scope_id = "ptscope1:" + secrets.token_hex(32)

    def container(self, kind: str, args: tuple[str, ...], check: Callable[[Mapping[str, Any], str], None],
                  cause: str) -> None:
        """Create, check, start, wait and remove one one-use container; any failure or nonzero exit is ``cause``."""
        try:
            _name, identifier = self.engine["create"](kind, args)
            exit_ = run_owned_role(
                identifier, image=self.runtime.image, phase=self.runtime.phase, inspect=self.engine["inspect"],
                preflight=lambda row: check(row, identifier), start=self.engine["start"], wait=self.engine["wait"],
                stop=self.engine["stop"], remove=self.engine["remove"], census=self.engine["ids"],
            )
            require_match(type(exit_) is RoleExit and exit_.permits_terminal_verification, "w5_diagnostic_stage_exit")
        except Exception:
            raise StageFailed(cause) from None

    def measurement(self, stage: str, publication: Publication, source: Path,
                    relayed: Mapping[str, bytes], digests: Mapping[str, str] | None) -> Path:
        authority, runtime = self.authority, self.runtime
        cause = "measurement_guest_requests" if stage == "requests" else "measurement_guest_measure"
        try:
            parent = self.root / f"measurement-{stage}"
            parent.mkdir(mode=0o700)
            mounts = {"/source": source, "/controls": publication.controls,
                      "/evaluator": publication.evaluator, "/publications": publication.publications,
                      "/postgres-config": publication.postgres_config,
                      "/input": guest_root(parent, "input", runtime), "/output": guest_root(parent, "output", runtime)}
            stage_input = encode_measurement_input(
                stage=stage, plan_sha256=authority.plan_sha256,
                attempt_ids={"document": authority.document_attempt_id, "query": authority.query_attempt_id},
                artifact_profile_sha256=authority.artifact_profile_sha256,
                input_commitment={name: getattr(authority.commitment, name) for name in COMMITMENT_FIELDS},
                authority_sha256=publication.authority_sha256, publication=publication.publication_digests,
                private_markers=self.host.private_markers, privacy_scope_id=self.privacy_scope_id,
                request_sha256=digests,
            )
            _publish(mounts["/input"], runtime, {INPUT_MEMBER: stage_input, **relayed})
            command = capsule_command(authority.capsules["measurement"], stage)
            args = measurement_arguments(runtime, command, mounts, database=self.database)
        except Exception:
            raise StageFailed(cause) from None
        self.container(f"measurement-{stage}", args, lambda row, identifier: check_diagnostic_guest(
            row, kind="measurement", identifier=identifier, runtime=runtime, command=command, mounts=mounts,
            network="container:" + self.database, volume=None), cause)
        return mounts["/output"]

    def mode(self, mode: str, request: bytes, packet: bytes, worker: Worker, verifier_source: Path) -> bytes:
        """One response's life: volume, init, W_x, V_x, removal; returns V_x's opaque output bytes.

        A failed stage still removes the volume, unread, so its cause is not masked; a volume that cannot be removed
        stays for the final census, which makes the run ``cleanup_unverified``.
        """
        parent = self.root / f"mode-{mode}"
        parent.mkdir(mode=0o700)
        try:
            volume = self.engine["volume_create"](mode)
        except Exception:
            raise StageFailed("worker_" + mode) from None
        try:
            return self._response(mode, volume, parent, request, packet, worker, verifier_source)
        except StageFailed:
            try:
                self.engine["volume_remove"](volume)
            except Exception:
                pass
            raise

    def _response(self, mode: str, volume: str, parent: Path, request: bytes, packet: bytes, worker: Worker,
                  verifier_source: Path) -> bytes:
        runtime, engine = self.runtime, self.engine
        attempt = self.authority.document_attempt_id if mode == "document" else self.authority.query_attempt_id
        init = init_arguments(runtime, volume=volume)
        self.container("init-" + mode, init, lambda row, identifier: check_diagnostic_guest(
            row, kind="init", identifier=identifier, runtime=runtime, command=init[init.index("-I"):], mounts={},
            network="none", volume=volume), "worker_" + mode)
        try:
            mounts = {name: worker.mounts[name] for name in ("/source", "/control", "/model")}
            mounts |= {name: guest_root(parent, name[1:], runtime) for name in ("/request", "/admission")}
            placeholder = guest_root(parent, "response-placeholder", runtime)
            _publish(mounts["/request"], runtime, {"request.json": request})
            _publish(mounts["/admission"], runtime, {"admission.json": packet})
            command = launch_argv(worker.bootstrap, "sha256:" + worker.source_manifest_sha256,
                                  "sha256:" + sha256(packet).hexdigest(), "sha256:" + worker.requirements_sha256)
            args = worker_arguments(runtime, command, mounts, placeholder=placeholder, volume=volume)
            backings = measure_role_backings("model", {**mounts, "/response": placeholder})
        except Exception:
            raise StageFailed("worker_" + mode) from None
        self.container("worker-" + mode, args, lambda row, identifier: check_diagnostic_worker(
            row, volume=volume, placeholder=placeholder, identifier=identifier, runtime=runtime, command=command,
            mounts=mounts, expected_backings=backings), "worker_" + mode)
        cause = "verifier_" + mode
        try:
            child = {"/source": verifier_source, "/request": guest_root(parent, "verifier-request", runtime),
                     "/output": guest_root(parent, "verifier-output", runtime)}
            expectations = encode_verifier_expectations(
                mode=mode, attempt_id=attempt, request_sha256="sha256:" + sha256(request).hexdigest(),
                controller_admission_sha256="sha256:" + sha256(packet).hexdigest(),
                artifact_profile_identity=self.authority.pins["model"], source_closure=worker.source_closure)
            _publish(child["/request"], runtime, {REQUEST_MEMBER: request, EXPECTATIONS_MEMBER: expectations})
            command = capsule_command(self.authority.capsules["verifier"], mode)
            args = verifier_arguments(runtime, command, child, volume=volume)
        except Exception:
            raise StageFailed(cause) from None
        self.container("verifier-" + mode, args, lambda row, identifier: check_diagnostic_guest(
            row, kind="verifier", identifier=identifier, runtime=runtime, command=command, mounts=child,
            network="none", volume=volume), cause)
        try:
            output = read_member(child["/output"], OUTPUT_MEMBER, max_bytes=MEMBER_LIMIT)
            removal = read_member(child["/output"], REMOVAL_MEMBER, max_bytes=4096)
            require_match(removal == removal_record(mode=mode, attempt_id=attempt), "w5_diagnostic_verifier_removal")
            engine["volume_remove"](volume)
        except Exception:
            raise StageFailed(cause) from None
        return output


def run_stages(run: _Run, publication: Publication) -> tuple[str | None, object]:
    """Steps 3 to 5 inside the owned database; returns ``(incomplete cause or None, measurement or None)``."""
    host, authority = run.host, run.authority
    try:
        sources = {kind: guest_root(run.root, f"{kind}-source", run.runtime) for kind in ("measurement", "verifier")}
        for kind, root in sources.items():
            host.stage_capsule(root, kind)
    except Exception as error:
        run.refusal = refusal_code(error)
        return "publication", None
    try:
        output = run.measurement("requests", publication, sources["measurement"], {}, None)
        requests = {mode: read_member(output, REQUEST_MEMBERS[mode], max_bytes=MEMBER_LIMIT) for mode in MODES}
        raw_identities = read_member(output, IDENTITIES_MEMBER, max_bytes=4096)
    except StageFailed as failed:
        return failed.cause, None
    except Exception:
        return "measurement_guest_requests", None
    try:
        identities = read_admission_identities(raw_identities, document=requests["document"], query=requests["query"],
                                               artifact_profile_sha256=authority.artifact_profile_sha256)
    except Exception:
        return "admission_identities", None
    try:
        worker = host.stage_worker(run.root)
    except Exception:
        return "worker_document", None
    outputs = {}
    try:
        for mode in MODES:
            packet = admission_packet(
                identities[mode], phase=ADMISSION_PHASE, scope=ADMISSION_SCOPE,
                operator_authority_sha256="sha256:" + authority.approval_sha256,
                gate_references=authority.gate_references(), candidate_closure_digests=worker.source_closure)
            outputs[mode] = run.mode(mode, requests[mode], packet, worker, sources["verifier"])
        digests = {mode: sha256(requests[mode]).hexdigest() for mode in MODES}
        relayed = {VERIFIER_MEMBERS[mode]: outputs[mode] for mode in MODES}
        output = run.measurement("measure", publication, sources["measurement"], relayed, digests)
        raw = read_member(output, MEASUREMENT_MEMBER, max_bytes=MEMBER_LIMIT)
    except StageFailed as failed:
        return failed.cause, None
    except Exception:
        return "measurement_guest_measure", None
    try:
        measurement = dict(read_measurement(raw))
        require_match(measurement["commitment_sha256"] == authority.commitment.evaluation_sha256,
                      "w5_diagnostic_measurement_commitment")
        return None, measurement
    except Exception:
        return "measurement_refused", None


def run_diagnostic(authority: DiagnosticAuthority, *, engine: Mapping[str, Callable[..., Any]], host: DiagnosticHost,
                   root: Path) -> dict[str, Any]:
    """Steps 2 to 7 once the run root exists; returns the checked record, not yet written."""
    outcome: dict[str, Any] = {}
    # Closed refusal codes of the host-observed stages (CODED_CAUSES) that failed, first code per stage.
    refusals: dict[str, str] = {}

    def body(database: str) -> bytes:
        run = _Run(authority, engine=engine, host=host, root=root, database=database)
        try:
            publication = host.publish(database, root)
        except Exception as error:
            refusals["publication"] = refusal_code(error)
            outcome["result"] = ("publication", None)
            return b"incomplete"
        outcome["result"] = run_stages(run, publication)
        if run.refusal is not None:
            refusals["publication"] = run.refusal
        return b"complete" if outcome["result"][0] is None else b"incomplete"

    try:
        host.own_database(body)
    except Exception as error:
        # The database could not be owned, published into or removed; a finished run whose removal failed is
        # cleanup_unverified, anything earlier is the publication stage.
        stage = "cleanup_unverified" if "result" in outcome else "publication"
        # A removal failure may follow P's stages, so its code is the constant CLEANUP_CODE (spec K.R2).
        refusals.setdefault(stage, refusal_code(error) if stage == "publication" else CLEANUP_CODE)
        outcome["result"] = (stage, None)
    cause, measurement = outcome["result"]
    try:
        containers, volumes = engine["census"]()
        require_match(not containers and not volumes, "w5_diagnostic_cleanup")
    except Exception:
        refusals.setdefault("cleanup_unverified", CLEANUP_CODE)
        cause, measurement = "cleanup_unverified", None
    record = diagnostic_record(
        measurement, index=authority.index, cohort_sha256=authority.cohort_sha256,
        commitment_sha256=authority.commitment.evaluation_sha256, plan_sha256=authority.plan_sha256,
        envelope_sha256=authority.envelope_sha256, head_commit=authority.commit, head_tree=authority.tree,
        query_attempt_id=authority.query_attempt_id, publication_inputs=authority.publication_inputs,
        incomplete_cause=cause)
    record_matches_plan(record, authority)
    raw = canonical(record)
    publish_member(root, "record.json", raw)
    if cause in CODED_CAUSES:
        stages = [(stage, refusals[stage]) for stage in CODED_CAUSES if stage in refusals]
        try:
            publish_member(root, REFUSAL_MEMBER, refusal_record(sha256(raw).hexdigest(), cause, stages))
        except Exception:
            pass  # Best effort: the record must still reach the ledger, so a missing sibling never blocks it.
    return record
