"""Run attempt 2, the W5 held-out successor, from the primary's private inputs plus two pinned recovery members.

W5 recovery spec section 7.6, phase R6, with the R6 rulings (spec Appendix H). The successor uses the primary
caller's inputs, channel, approvals and guards unchanged; the inherited members are still scanned by
``refuse_non_operational``. It also pins, outside those members, the recovery decision's digest, the recovery ledger
root's identity, the reviewed diagnostic envelope and attempt 1's commitment digest.

**Precheck, before any setup.** ``verify_successor_authority`` checks, in order:

- the cohort is neither generated qualification cohort (native or floor; R7 ruling F5);
- the reservation ledger holds ``primary-<P>.json`` and no ``successor-`` slot;
- the recovery ledger loads under H's validators and holds disposition-1, the latest O0 record of each kind and the
  pinned decision;
- the decision names the latest review (a loader rule), and that review reaches branch (a) or (b);
- no terminal disposition and no attempt 2 record exists;
- the decision's H equals the reviewed envelope's source and the running checkout;
- attempt 1's commitment (ruling F5): the pinned envelope hashes to the ``envelope_sha256`` of every diagnostic the
  decision cites, and its ``input_commitment`` pin equals both the operator's ``attempt_1_commitment_sha256`` (from the
  primary result review dossier) and H's runtime envelope pin. These are whole-commitment digests, covering the
  evaluation, cases and grading digests. After the spend, the provisioner binds the published commitment to that same
  pin.

**The attempt 2 terminal.** The run then builds the provisioner with the decision's expected measurement digest
(ruling H5). ``w5r-attempt-2-terminal.json`` is written once:

- for a witnessed complete rank, at the grade-approval callback, before the grade observation is published
  (ruling H6);
- on every other observed path, after teardown, beside the outbox record.

If the callback's write fails, no grade step follows. The raise path then records the attempt and retries the ledger
write once; the fixed name and the exclusive create keep it exactly-once. A terminal that was written stands
(ruling F7).
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
import os
from pathlib import Path
import re
from time import monotonic, sleep
from typing import Any

from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_heldout_activation_decision import PrimaryActivation, bind_primary_activation
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_native_owner import HeldOutRankOffer
from w5_heldout_operational_caller import (
    AuthorizationChannel, OperationalInputs, OperationalProvisioner, _require_outbox_separate, approve_grade,
    approve_rank, refuse_generated_cohort, require_guests_quiet,
)
from w5_heldout_reviewed_runtime import RUNTIME_SCHEMA_V2, ReviewedRuntime, bind_reviewed_runtime
from w5_heldout_successor_owner import run_heldout_successor_owner
from w5_rank_evidence_custody import require_persisted_journal
from w5_rank_terminal_copied import (
    bind_operational_evidence_root, complete_observation, observe_failure, observe_returned,
)
from w5_rank_terminal_observation import RankTerminalObservation
from w5_recovery_attempt_2_terminal import attempt_2_terminal_record
from w5_recovery_ledger import bind_recovery_root, load_recovery_ledger, write_recovery_record
from w5_recovery_records import (
    ATTEMPT_2_DISPOSITION, ATTEMPT_2_REVIEW, ATTEMPT_2_TERMINAL, O0_KINDS, TERMINAL_DISPOSITION, reservation_slot,
    successor_slot,
)

# The reviewed diagnostic envelope's schema; a unit test pins it to ``w5_preflight_diagnostic_plan.ENVELOPE_SCHEMA``
# (this module does not import the diagnostic program). W5REC-R9: v2 (separate database and guest images).
ENVELOPE_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-envelope-v2"
_ENVELOPE_LIMIT = 1024 * 1024
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_PIN = re.compile(r"sha256:[0-9a-f]{64}\Z")


@dataclass(frozen=True, slots=True)
class SuccessorInputs:
    """The recovery members the successor pins beside the inherited operational inputs (spec 7.6, ruling F5)."""

    recovery_root: Path
    recovery_identity: tuple[int, int]
    recovery_decision_sha256: str
    diagnostic_envelope: bytes
    attempt_1_commitment_sha256: str


def _reservation_members(ledger: Path, identity: tuple[int, int]) -> list[str]:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(ledger, flags)
    except OSError:
        require_match(False, "w5_heldout_ledger_open")
        raise
    try:
        opened = os.fstat(descriptor)
        require_match((opened.st_dev, opened.st_ino) == identity, "w5_heldout_ledger_identity")
        return sorted(os.listdir(descriptor))
    finally:
        os.close(descriptor)


def _attempt_1_commitment(envelope_raw: object, cohort_sha256: str) -> str:
    """The reviewed diagnostic envelope's ``input_commitment`` pin, from canonical bytes bound to this cohort."""
    require_match(type(envelope_raw) is bytes, "w5_heldout_successor_envelope")
    assert isinstance(envelope_raw, bytes)
    record = strict_json(envelope_raw, maximum_bytes=_ENVELOPE_LIMIT)
    pins = record.get("pins") if type(record) is dict else None
    require_match(type(record) is dict and canonical_bytes(record) == envelope_raw
                  and record.get("schema") == ENVELOPE_SCHEMA and type(pins) is dict
                  and type(pins.get("input_commitment")) is str and _PIN.fullmatch(pins["input_commitment"]) is not None,
                  "w5_heldout_successor_envelope")
    require_match("sha256:" + str(record.get("cohort_sha256")) == cohort_sha256, "w5_heldout_successor_envelope_cohort")
    assert isinstance(pins, dict)
    return str(pins["input_commitment"])


def verify_successor_authority(
    inputs: OperationalInputs, successor: SuccessorInputs, *, source: tuple[str, str], others: tuple[Path, ...] = (),
) -> tuple[PrimaryActivation, ReviewedRuntime, str]:
    """Spec 7.6's precheck and ruling F5, before any Docker work; returns the decision's expected digest."""
    require_match(type(inputs) is OperationalInputs and type(successor) is SuccessorInputs,
                  "w5_heldout_successor_inputs")
    refuse_generated_cohort(inputs.expected_cohort)
    activation = bind_primary_activation(
        inputs.decision_raw, expected_decision=inputs.expected_decision, runtime_envelope=inputs.runtime_envelope,
        review_receipt=inputs.review_receipt, expected_cohort=inputs.expected_cohort,
    )
    reviewed = bind_reviewed_runtime(inputs.runtime_envelope, inputs.review_receipt,
                                     expected_cohort=activation.cohort_sha256, source=source)
    require_match(reviewed.schema == RUNTIME_SCHEMA_V2, "w5_heldout_operational_runtime_schema")
    require_match(digest_json(asdict(inputs.database_plan)) == reviewed.pins["owner_plan"],
                  "w5_heldout_operational_owner_plan")
    require_match(digest_bytes(inputs.review_result) == reviewed.review_result_sha256,
                  "w5_heldout_operational_review_result")
    cohort = activation.cohort_sha256
    spent = _reservation_members(inputs.ledger, activation.ledger_identity)
    require_match(reservation_slot(cohort) in spent, "w5_heldout_successor_primary_absent")
    require_match(not any(name.startswith("successor-") for name in spent), "w5_heldout_successor_slot_exists")
    roots = (inputs.authorization, inputs.ledger, inputs.outbox, *others)
    backing = bind_recovery_root(successor.recovery_root, others=roots)
    require_match(backing.identity == successor.recovery_identity, "w5_heldout_successor_recovery_identity")
    ledger = load_recovery_ledger(successor.recovery_root, identity=backing.identity, cohort_sha256=cohort)
    require_match(ledger.disposition_1 is not None, "w5_heldout_successor_disposition_1_absent")
    require_match(all(ledger.latest_o0(kind) is not None for kind in O0_KINDS), "w5_heldout_successor_o0_absent")
    decision = ledger.decision
    require_match(decision is not None and decision.sha256 == successor.recovery_decision_sha256
                  and decision.record is not None, "w5_heldout_successor_decision")
    assert decision is not None and decision.record is not None
    review = ledger.reviews[-1].record if ledger.reviews else None
    require_match(review is not None and review["branch"] in ("a", "b")
                  and decision.record["branch"] == review["branch"], "w5_heldout_successor_branch")
    require_match(not any(name in ledger.members for name in (
        TERMINAL_DISPOSITION, ATTEMPT_2_TERMINAL, ATTEMPT_2_REVIEW, ATTEMPT_2_DISPOSITION)),
        "w5_heldout_successor_later_disposition")
    head = {"commit": reviewed.commit, "tree": reviewed.tree}
    require_match(decision.record["head"] == head == {"commit": source[0], "tree": source[1]},
                  "w5_heldout_successor_head")
    expected = decision.record["expected_measurement_sha256"]
    require_match(type(expected) is str and _HEX.fullmatch(expected) is not None,
                  "w5_heldout_successor_expected_measurement")
    cited = [ledger.member(ref["name"]) for ref in decision.record["diagnostics"]]
    envelope_sha256 = digest_bytes(successor.diagnostic_envelope).removeprefix("sha256:")
    require_match(bool(cited) and all(item is not None and item.record is not None
                                      and item.record["envelope_sha256"] == envelope_sha256 for item in cited),
                  "w5_heldout_successor_envelope")
    pin = _attempt_1_commitment(successor.diagnostic_envelope, cohort)
    require_match(pin == successor.attempt_1_commitment_sha256 == reviewed.pins["input_commitment"],
                  "w5_heldout_successor_commitment")
    return activation, reviewed, str(expected)


def run_operational_successor(
    inputs: OperationalInputs, successor: SuccessorInputs, *, source: tuple[str, str],
    bind_provisioner: Callable[[str], OperationalProvisioner], engine: Mapping[str, Callable[..., Any]],
    docker: Path, socket: Path, wait_timeout: int, controller_timeout: int, reply_timeout: int, evidence_root: Path,
    now: Callable[[], float] = monotonic, pause: Callable[[float], None] = sleep,
):
    """Spend ``successor-1-<S1>.json`` only after the precheck and the provisioner; return after verified teardown."""
    others = (inputs.authorization, inputs.ledger, inputs.outbox, successor.recovery_root)
    evidence = bind_operational_evidence_root(evidence_root, others=others)
    activation, reviewed, expected = verify_successor_authority(inputs, successor, source=source,
                                                                others=(evidence_root,))
    provisioner = bind_provisioner(expected)
    require_match(type(provisioner) is OperationalProvisioner, "w5_heldout_operational_provisioner")
    provisioner.require_available(reviewed)
    channel = AuthorizationChannel(inputs.authorization, inputs.authorization_identity, inputs.outbox,
                                   inputs.outbox_identity, reply_timeout, now, pause)
    phase, cohort = inputs.database_plan.phase, activation.cohort_sha256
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

    def record_terminal(observation: RankTerminalObservation, rank_observation: str | None,
                        written_at: str = "after_teardown") -> None:
        record = attempt_2_terminal_record(observation, rank_observation_sha256=rank_observation,
                                           written_at=written_at)
        write_recovery_record(successor.recovery_root, ATTEMPT_2_TERMINAL, record,
                              identity=successor.recovery_identity, cohort_sha256=cohort)

    def grade_approval(plan, terminal, database):
        require_match("rank_observation" in state and "rank" in state, "w5_heldout_operational_order")
        # Ruling H6: after observer admission, before the grade observation; a failed write stops here (F7).
        complete = complete_observation(evidence_root, evidence.identity, plan_sha256=state["rank"],
                                        terminal_sha256=terminal)
        record_terminal(complete, state["rank_observation"], "grade_approval")
        state["grade"] = "entered"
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
        result = run_heldout_successor_owner(
            ledger=inputs.ledger, decision_raw=inputs.decision_raw, expected_decision=inputs.expected_decision,
            runtime_envelope=inputs.runtime_envelope, review_receipt=inputs.review_receipt,
            review_result=inputs.review_result, expected_cohort=inputs.expected_cohort, source=source,
            database_plan=inputs.database_plan, engine=engine, await_database_ready=provisioner.await_database_ready,
            provision_rank=provision, approval_root=inputs.authorization, approve_rank=authorize_rank,
            bind_guest_controls=bind, close_scope=provisioner.close_scope, docker=docker, socket=socket,
            wait_timeout=wait_timeout, controller_timeout=controller_timeout,
            recovery_decision_sha256=successor.recovery_decision_sha256, evidence_root=evidence_root,
        )
    except Exception as error:
        observe_failure(channel.publish, state, evidence_root, evidence.identity, error,
                        spent=os.path.lexists(inputs.ledger / successor_slot(cohort)), record_terminal=record_terminal)
        raise
    observe_returned(channel.publish, state, result, evidence_root, evidence.identity, record_terminal=record_terminal)
    require_persisted_journal(evidence_root, expected_identity=evidence.identity, plan_sha256=state.get("rank"))
    return result
