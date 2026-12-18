"""Run the operational W5 held-out primary from private authorization inputs only.

The operational caller requires a v2 reviewed envelope (``publication_inputs`` instead of a run-output recipe
pin). It publishes the v4 rank observation and the v2 grade observation, both digests only; the maintainer
recomputes the rank and grade plans from them with ``w5_heldout_rank_plan`` and ``w5_heldout_grade_plan``.
After the verified teardown it re-reads only the rank evidence the supervisor persisted (spec section 3.3). Every
spent attempt outside the grade path is published to the outbox and raised as ``RankTerminalObserved`` (W5REC-R4a
and the R6 rulings, section 3.4 and Appendix H; ``w5_rank_terminal_copied``).
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
import hashlib
import os
from pathlib import Path
import re
from time import monotonic, sleep
from typing import Any

from retrieval_body_study_files import publish_pinned_root_member, read_member, read_pinned_root
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_heldout_activation_decision import PrimaryActivation, bind_primary_activation
from w5_heldout_authority_channel import HeldOutApprovalPins, private_authority_backing
from w5_heldout_cohort_markers import NATIVE_QUALIFICATION_COHORT, QUALIFICATION_HOME_MARKER
from w5_heldout_grade_disclosure import GradeDisclosure, grade_observation_record
from w5_heldout_native_owner import (
    HeldOutDatabasePlan, HeldOutGuestControls, HeldOutRankObservation, HeldOutRankOffer, run_heldout_primary_owner,
)
from w5_heldout_primary_reservation import _PROTOCOL
from w5_heldout_rank_disclosure import RankDisclosure, rank_observation_record
from w5_heldout_reviewed_runtime import RUNTIME_SCHEMA_V2, ReviewedRuntime, bind_reviewed_runtime
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_heldout_study_scope import ScopeClosure
from w5_native_postgres_admission import LABEL
from w5_native_role_inspection import Backing, check_role_backings
from w5_rank_evidence_custody import require_persisted_journal
from w5_rank_terminal_copied import bind_operational_evidence_root, observe_failure, observe_returned

LAUNCH_SCHEMA = "cloe-w5-heldout-operational-launch-v2"
_MANIFEST_FIELDS = ("schema", "cohort_sha256", "database_plan", "provisioning")
STATIC_MEMBERS = {
    "runtime_envelope": "runtime-envelope.json",
    "review_receipt": "review-receipt.json",
    "review_result": "review-result.json",
    "activation_decision": "activation-decision.json",
    "launch_manifest": "launch-manifest.json",
}
RANK_OBSERVATION = "rank-observation.json"
RANK_PINS = "rank-pins.json"
GRADE_OBSERVATION = "grade-observation.json"
GRADE_APPROVAL = "grade-approval.json"
_JSON_MEMBERS = ("runtime_envelope", "review_receipt", "activation_decision", "launch_manifest")
_MEMBER_LIMIT = 1024 * 1024
_REPLY_LIMIT = 4096
_PLAN_FIELDS = ("image", "phase", "command", "command_sha256", "environment", "postgres_port",
                "postgres_uid", "sdk_image", "guest_uid", "guest_gid")
_BANNED_KEYS = frozenset({
    "fixture_control", "interrupt_after_reservation", "generated_only", "attempt_binding_sha256",
    "preparation_identity_sha256", "grant_sha256", "sealed_inputs_opened", "qualification_failure_point",
})
_BANNED_SCHEMAS = ("cloe-w5-native-qualification", "cloe-w5-generated")
_IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}\Z")
_GUEST_NAME = re.compile(r"/cloe-w5-(?:rank|grade|model)-[0-9a-f]{32}\Z")
FLOOR_QUALIFICATION_COHORT_SHA256 = "sha256:b61c5f59e319df9df7aa41e1c9d446ca44e0e6fe41008760bd7b0f580fc3f29e"  # R7 F5; re-pinned W5REC-R10 (N10-2)


@dataclass(frozen=True, slots=True)
class OperationalInputs:
    authorization: Path
    authorization_identity: tuple[int, int]
    ledger: Path
    outbox: Path
    outbox_identity: tuple[int, int]
    runtime_envelope: bytes
    review_receipt: bytes
    review_result: bytes
    decision_raw: bytes
    expected_decision: str
    expected_cohort: str
    database_plan: HeldOutDatabasePlan
    # The launch manifest's provisioning record; ``w5_heldout_operational_provisioning`` binds it.
    provisioning: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class OperationalProvisioner:
    """Owner-side setup, publication and role staging; the grade binder receives the channel's approval.

    ``require_available`` receives the authenticated reviewed runtime before the primary slot is spent.
    ``close_scope`` drops and directly queries the study catalog and logins on every exit, while the owned
    database still runs. ``observed_owners`` returns the guest owners measured during provisioning, and
    ``rank_disclosure`` the per-run values the issued rank plan embeds (rank observation v4), and
    ``grade_disclosure`` those the issued grade plan embeds (grade observation v3), available once the grade
    controls were issued. ``w5_heldout_operational_provisioner.bind_operational_provisioner`` builds it.
    """

    require_available: Callable[[ReviewedRuntime], None]
    await_database_ready: Callable[..., None]
    provision_rank: Callable[..., HeldOutRankOffer]
    bind_guest_controls: Callable[..., HeldOutGuestControls]
    close_scope: Callable[..., ScopeClosure]
    observed_owners: Callable[[], ObservedGuestOwnership]
    rank_disclosure: Callable[[], RankDisclosure]
    grade_disclosure: Callable[[], GradeDisclosure]


def refuse_non_operational(value: object, label: str) -> None:
    """Refuse generated, qualification, fixture and successor records anywhere in a JSON value."""
    if isinstance(value, dict):
        for key, item in value.items():
            require_match(type(key) is str and key not in _BANNED_KEYS, f"w5_heldout_non_operational_{label}")
            require_match("predecessor" not in key and "successor" not in key, "w5_heldout_successor_unsupported")
            if key == "schema":
                require_match(type(item) is str and not item.startswith(_BANNED_SCHEMAS),
                              f"w5_heldout_non_operational_{label}")
            refuse_non_operational(item, label)
    elif isinstance(value, list):
        for item in value:
            refuse_non_operational(item, label)


def _pin(value: object) -> str:
    require_match(type(value) is str, "digest")
    return "sha256:" + digest_value(str(value).removeprefix("sha256:"))


def refuse_generated_cohort(cohort: object) -> None:  # R7 ruling F5: both generated qualification cohorts refuse.
    require_match(cohort != NATIVE_QUALIFICATION_COHORT, "w5_heldout_non_operational_cohort")
    require_match(cohort != FLOOR_QUALIFICATION_COHORT_SHA256, "w5_heldout_floor_qualification_cohort")


def _refuse_qualification_home(path: Path) -> None:
    for directory in (path, *path.parents):
        require_match(not os.path.lexists(directory / QUALIFICATION_HOME_MARKER), "w5_heldout_qualification_home")


def _bind_plan(raw: object) -> HeldOutDatabasePlan:
    plan = check_keys(raw, _PLAN_FIELDS, "w5_heldout_operational_plan")
    require_match(type(plan["command"]) is list and type(plan["environment"]) is list
                  and all(type(part) is str for part in (*plan["command"], *plan["environment"])),
                  "w5_heldout_operational_plan_shape")
    require_match(all(type(plan[name]) is str and _IMAGE_ID.fullmatch(plan[name]) is not None
                      for name in ("image", "sdk_image")), "w5_heldout_operational_image_reference")
    values: dict[str, Any] = {name: plan[name] for name in _PLAN_FIELDS}
    values["command"], values["environment"] = tuple(plan["command"]), tuple(plan["environment"])
    return HeldOutDatabasePlan(**values)


def load_operational_inputs(
    *, authorization: Path, ledger: Path, outbox: Path, digests: Mapping[str, str], expected_cohort: str,
) -> OperationalInputs:
    """Read only the explicitly pinned members of a private operator/custody directory."""
    require_match(set(digests) == set(STATIC_MEMBERS), "w5_heldout_operational_digest_census")
    cohort = _pin(expected_cohort)
    refuse_generated_cohort(cohort)
    for path in (authorization, ledger, outbox):
        require_match(isinstance(path, Path), "w5_heldout_operational_path")
        _refuse_qualification_home(path)
    custody, reservation, observations = (private_authority_backing(path) for path in (authorization, ledger, outbox))
    require_match(not (custody.overlaps(reservation) or custody.overlaps(observations)
                       or reservation.overlaps(observations)), "w5_heldout_operational_root_overlap")
    require_match(sorted(os.listdir(authorization)) == sorted(STATIC_MEMBERS.values()),
                  "w5_heldout_authorization_members")
    require_match(not os.listdir(outbox), "w5_heldout_outbox_not_empty")
    members: dict[str, bytes] = {}
    with read_pinned_root(authorization, expected_identity=custody.identity) as read:
        for key, name in STATIC_MEMBERS.items():
            members[key] = read(name, max_bytes=_MEMBER_LIMIT, expected_sha256=_pin(digests[key]))
    records = {key: strict_json(members[key], maximum_bytes=_MEMBER_LIMIT) for key in _JSON_MEMBERS}
    for key, record in records.items():
        refuse_non_operational(record, key)
    manifest = check_keys(records["launch_manifest"], _MANIFEST_FIELDS, "w5_heldout_operational_manifest")
    require_match(manifest["schema"] == LAUNCH_SCHEMA and members["launch_manifest"] == canonical_bytes(manifest),
                  "w5_heldout_operational_manifest_wire")
    require_match(manifest["cohort_sha256"] == cohort, "w5_heldout_operational_cohort")
    return OperationalInputs(
        authorization, custody.identity, ledger, outbox, observations.identity,
        members["runtime_envelope"], members["review_receipt"], members["review_result"],
        members["activation_decision"], digest_bytes(members["activation_decision"]),
        cohort, _bind_plan(manifest["database_plan"]), manifest["provisioning"],
    )


def primary_slot(cohort_sha256: str) -> str:
    scope = hashlib.sha256(f"{_PROTOCOL}\n{cohort_sha256}\n".encode("ascii")).hexdigest()
    return f"primary-{scope}.json"


def precheck_ledger(ledger: Path, *, identity: tuple[int, int], cohort_sha256: str) -> None:
    """Refuse a replaced ledger or an existing primary slot before any setup; reserve_primary stays exclusive."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(ledger, flags)
    except OSError:
        require_match(False, "w5_heldout_ledger_open")
    try:
        opened = os.fstat(descriptor)
        require_match((opened.st_dev, opened.st_ino) == identity, "w5_heldout_ledger_identity")
        try:
            os.stat(primary_slot(cohort_sha256), dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            require_match(False, "w5_heldout_primary_slot_exists")
        current = os.stat(ledger, follow_symlinks=False)
        require_match((current.st_dev, current.st_ino) == identity, "w5_heldout_ledger_identity")
    finally:
        os.close(descriptor)


def verify_operational_authority(
    inputs: OperationalInputs, *, source: tuple[str, str],
) -> tuple[PrimaryActivation, ReviewedRuntime]:
    """Authenticate the decision, reviewed runtime, owner plan and ledger before any Docker work."""
    require_match(type(inputs) is OperationalInputs, "w5_heldout_operational_inputs")
    refuse_generated_cohort(inputs.expected_cohort)
    activation = bind_primary_activation(
        inputs.decision_raw, expected_decision=inputs.expected_decision, runtime_envelope=inputs.runtime_envelope,
        review_receipt=inputs.review_receipt, expected_cohort=inputs.expected_cohort,
    )
    reviewed = bind_reviewed_runtime(inputs.runtime_envelope, inputs.review_receipt,
                                     expected_cohort=activation.cohort_sha256, source=source)
    # D1: only a v2 envelope pins the publication inputs a real run can meet.
    require_match(reviewed.schema == RUNTIME_SCHEMA_V2, "w5_heldout_operational_runtime_schema")
    require_match(digest_json(asdict(inputs.database_plan)) == reviewed.pins["owner_plan"],
                  "w5_heldout_operational_owner_plan")
    require_match(digest_bytes(inputs.review_result) == reviewed.review_result_sha256,
                  "w5_heldout_operational_review_result")
    precheck_ledger(inputs.ledger, identity=activation.ledger_identity, cohort_sha256=activation.cohort_sha256)
    return activation, reviewed


def require_guests_quiet(engine: Mapping[str, Callable[..., Any]], *, database: str, phase: str) -> None:
    """Refuse any study guest container, created or started, beside the owned database."""
    census = engine["census"]()
    require_match(database in census, "w5_heldout_database_absent")
    for identifier in sorted(census - {database}):
        item = engine["inspect"](identifier)
        labels = (item.get("Config") or {}).get("Labels") or {}
        require_match(labels.get(LABEL) != phase and _GUEST_NAME.fullmatch(str(item.get("Name", ""))) is None,
                      "w5_heldout_guest_started_before_binding")


@dataclass(frozen=True, slots=True)
class AuthorizationChannel:
    """Publish digests-only observations and read the maintainer's canonical replies."""

    authorization: Path
    authorization_identity: tuple[int, int]
    outbox: Path
    outbox_identity: tuple[int, int]
    reply_timeout: int
    now: Callable[[], float] = monotonic
    pause: Callable[[float], None] = sleep

    def publish(self, name: str, record: dict[str, Any]) -> str:
        raw = canonical_bytes(record)
        publish_pinned_root_member(self.outbox, name, raw, expected_identity=self.outbox_identity)
        return digest_bytes(raw)

    def await_reply(self, name: str, schema: str, fields: tuple[str, ...]) -> dict[str, Any]:
        require_match(type(self.reply_timeout) is int and self.reply_timeout > 0, "w5_heldout_reply_timeout")
        deadline = self.now() + self.reply_timeout
        while True:
            require_match(private_authority_backing(self.authorization).identity == self.authorization_identity,
                          "w5_heldout_authorization_drift")
            if os.path.lexists(self.authorization / name):
                candidate = read_member(self.authorization, name, max_bytes=_REPLY_LIMIT)
                with read_pinned_root(self.authorization, expected_identity=self.authorization_identity) as read:
                    raw = read(name, max_bytes=_REPLY_LIMIT, expected_sha256=digest_bytes(candidate))
                record = check_keys(strict_json(raw, maximum_bytes=_REPLY_LIMIT), fields, f"w5_heldout_reply_{name}")
                refuse_non_operational(record, "reply")
                require_match(record["schema"] == schema and raw == canonical_bytes(record), "w5_heldout_reply_wire")
                return record
            remaining = deadline - self.now()
            if remaining <= 0:
                raise TimeoutError("w5_heldout_reply_timeout")
            self.pause(min(remaining, 0.2))


def approve_rank(channel: AuthorizationChannel, activation: PrimaryActivation,
                 observation: HeldOutRankObservation, owners: ObservedGuestOwnership,
                 disclosure: RankDisclosure) -> tuple[HeldOutApprovalPins, str]:
    """Publish the v4 digests-only observation; never the rank-plan, command or retirement digest to approve.

    The maintainer recomputes the rank plan and retirement members from it with ``w5_heldout_rank_plan``.
    """
    require_match(type(observation) is HeldOutRankObservation, "w5_heldout_rank_observation")
    published = channel.publish(RANK_OBSERVATION, rank_observation_record(
        decision_sha256=activation.decision_sha256, endpoint=observation.endpoint,
        database_route=observation.database_route, catalog_identity=observation.catalog_identity,
        guest_backings=observation.guest_backings, owners=owners, disclosure=disclosure,
    ))
    reply = channel.await_reply(RANK_PINS, "cloe-w5-heldout-rank-pins-v1",
                                ("schema", "observation_sha256", "rank_sha256", "retirement_sha256"))
    require_match(reply["observation_sha256"] == published, "w5_heldout_rank_pins_observation")
    return HeldOutApprovalPins(digest_value(reply["rank_sha256"]), digest_value(reply["retirement_sha256"])), published


def approve_grade(channel: AuthorizationChannel, rank_observation: str, plan: str, terminal: str, database: str,
                  disclosure: GradeDisclosure) -> str:
    """Return the maintainer's independently computed grade-plan digest; the observation never carries it.

    The v2 observation carries the digests the grade plan embeds; ``w5_heldout_grade_plan`` recomputes the plan.
    """
    issued = digest_value(plan)
    require_match(type(disclosure) is GradeDisclosure and disclosure.terminal_sha256 == digest_value(terminal)
                  and disclosure.database_sha256 == digest_value(database), "w5_heldout_grade_observation_mismatch")
    published = channel.publish(GRADE_OBSERVATION, grade_observation_record(rank_observation_sha256=rank_observation, disclosure=disclosure))
    reply = channel.await_reply(GRADE_APPROVAL, "cloe-w5-heldout-grade-approval-v1",
                                ("schema", "observation_sha256", "grade_plan_sha256"))
    require_match(reply["observation_sha256"] == published, "w5_heldout_grade_approval_observation")
    approved = digest_value(reply["grade_plan_sha256"])
    require_match(approved == issued, "w5_heldout_grade_approval_plan")
    return approved


def _require_outbox_separate(outbox: Backing, roots: Mapping[str, Mapping[str, Path]], code: str = "w5_heldout_outbox_guest_overlap") -> None:
    require_match(set(roots) == {"rank", "grade", "model"}, "w5_heldout_operational_roles")
    backings = check_role_backings(rank=roots["rank"], grade=roots["grade"], model=roots["model"])
    require_match(not any(outbox.overlaps(backing) for role in backings.values() for backing in role.values()), code)


def run_operational_primary(
    inputs: OperationalInputs, *, source: tuple[str, str], provisioner: OperationalProvisioner,
    engine: Mapping[str, Callable[..., Any]], docker: Path, socket: Path, wait_timeout: int,
    controller_timeout: int, reply_timeout: int,
    now: Callable[[], float] = monotonic, pause: Callable[[float], None] = sleep, evidence_root: Path | None = None,
):
    """Spend the slot only after every pre-setup authority and the provisioner; the entry always passes the v5
    ``evidence_root`` (``None`` only in faked-guest worlds), whose copies are re-read after the verified teardown."""
    require_match(type(provisioner) is OperationalProvisioner, "w5_heldout_operational_provisioner")
    evidence = None if evidence_root is None else bind_operational_evidence_root(
        evidence_root, others=(inputs.authorization, inputs.ledger, inputs.outbox))
    activation, reviewed = verify_operational_authority(inputs, source=source)
    provisioner.require_available(reviewed)
    channel = AuthorizationChannel(inputs.authorization, inputs.authorization_identity, inputs.outbox, inputs.outbox_identity, reply_timeout, now, pause)
    phase = inputs.database_plan.phase
    state: dict[str, str] = {}

    def quiet() -> None:
        require_match("database" in state, "w5_heldout_operational_order")
        require_guests_quiet(engine, database=state["database"], phase=phase)

    def provision(prepared, database):
        require_match(not state, "w5_heldout_operational_replay")
        state["database"] = database.identifier
        quiet()
        offer = provisioner.provision_rank(prepared, database)
        require_match(type(offer) is HeldOutRankOffer, "w5_heldout_operational_offer")
        state["commitment"] = digest_json(asdict(offer.commitment))
        _require_outbox_separate(private_authority_backing(inputs.outbox), offer.role_roots)
        if evidence is not None:
            _require_outbox_separate(evidence, offer.role_roots, "w5_heldout_evidence_guest_overlap")
        quiet()
        return offer

    def authorize_rank(observation):
        quiet()
        require_match("rank_observation" not in state, "w5_heldout_operational_replay")
        pins, state["rank_observation"] = approve_rank(channel, activation, observation, provisioner.observed_owners(),
                                                       provisioner.rank_disclosure())
        state["retirement"], state["rank"] = pins.retirement_sha256, pins.rank_sha256
        quiet()
        return pins

    def grade_approval(plan, terminal, database):
        require_match("rank_observation" in state, "w5_heldout_operational_order")
        state["grade"] = "entered"  # A witnessed complete rank: later failures belong to the grade path (ruling H3).
        return approve_grade(channel, state["rank_observation"], plan, terminal, database,
                             provisioner.grade_disclosure())

    def bind(prepared, lease):
        require_match(prepared.activation == activation, "w5_heldout_operational_activation")
        quiet()
        require_match("retirement" in state, "w5_heldout_operational_order")
        controls = provisioner.bind_guest_controls(prepared, lease, grade_approval, state["retirement"])
        quiet()
        return controls

    try:
        result = run_heldout_primary_owner(
            ledger=inputs.ledger, decision_raw=inputs.decision_raw, expected_decision=inputs.expected_decision,
            runtime_envelope=inputs.runtime_envelope, review_receipt=inputs.review_receipt,
            review_result=inputs.review_result, expected_cohort=inputs.expected_cohort, source=source,
            database_plan=inputs.database_plan, engine=engine, await_database_ready=provisioner.await_database_ready,
            provision_rank=provision, approval_root=inputs.authorization, approve_rank=authorize_rank,
            bind_guest_controls=bind, close_scope=provisioner.close_scope, docker=docker, socket=socket,
            wait_timeout=wait_timeout, controller_timeout=controller_timeout, evidence_root=evidence_root,
        )
    except Exception as error:
        if evidence_root is not None and evidence is not None:
            observe_failure(channel.publish, state, evidence_root, evidence.identity, error,
                            spent=os.path.lexists(inputs.ledger / primary_slot(activation.cohort_sha256)))
        raise
    if evidence_root is not None and evidence is not None:
        observe_returned(channel.publish, state, result, evidence_root, evidence.identity)
        require_persisted_journal(evidence_root, expected_identity=evidence.identity, plan_sha256=state.get("rank"))
    return result
