#!/usr/bin/env python3
"""Run attempt 2, the operational W5 held-out successor (W5 recovery spec section 7.6, phase R6).

The arguments are the primary caller's, plus five recovery pins:

- ``--recovery-ledger`` and ``--recovery-ledger-identity DEV:INO``: the custodian's recovery ledger root;
- ``--recovery-decision-sha256``: the decision record's digest (bare hex);
- ``--diagnostic-envelope``: the reviewed diagnostic envelope;
- ``--attempt-1-commitment-sha256``: attempt 1's whole-commitment digest, as the primary result review dossier
  records it (ruling F5).

The authorization directory, launch manifest and provisioning record are bound exactly as for the primary. The
precheck (``w5_heldout_successor_caller.verify_successor_authority``) runs before any Docker work. The slot spent is
``successor-1-<S1>.json``, and the approved rank plan carries the decision's expected measurement digest.

Exit codes:

- 0: a complete ranking was graded. Its attempt 2 terminal was written at the grade-approval callback.
- 3: a rank terminal was observed (the outbox record, plus the attempt 2 terminal in the recovery ledger). It prints
  ``w5_heldout_operational_rank_terminal``, plus, on stderr, the raising error's code and any ledger-write note.
- 1: a refusal.
- 2: a usage error.
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("operational held-out successor requires non-optimized Python")

import argparse
from functools import partial
from pathlib import Path
import re

from retrieval_body_study_files import read_member
from retrieval_w5_matched_inputs import require_match
from run_w5_heldout_primary import RANK_TERMINAL_EXIT, build_parser as primary_parser, rank_source_inputs, refusal_code
from w5_docker_role_engine import bind_role_engine
from w5_heldout_catalog_publisher import bind_operational_catalog_publisher
from w5_heldout_checkout_identity import checkout_source
from w5_heldout_operational_caller import STATIC_MEMBERS, load_operational_inputs
from w5_heldout_operational_provisioner import bind_operational_provisioner
from w5_heldout_operational_provisioning import load_operational_provisioning
from w5_heldout_owner_measurement import bind_operational_owner_measurement
from w5_heldout_release_identity import bind_image_inspection
from w5_heldout_role_programs import bind_operational_role_stager
from w5_heldout_successor_caller import SuccessorInputs, run_operational_successor
from w5_rank_terminal_observation import RANK_TERMINAL_CODE, RankTerminalObserved

REPO_ROOT = Path(__file__).resolve().parents[1]
_IDENTITY = re.compile(r"([0-9]{1,20}):([0-9]{1,20})\Z")
_ENVELOPE_LIMIT = 1024 * 1024


def build_parser() -> argparse.ArgumentParser:
    parser = primary_parser()
    parser.description = __doc__
    parser.add_argument("--recovery-ledger", type=Path, required=True)
    parser.add_argument("--recovery-ledger-identity", required=True)
    parser.add_argument("--recovery-decision-sha256", required=True)
    parser.add_argument("--diagnostic-envelope", type=Path, required=True)
    parser.add_argument("--attempt-1-commitment-sha256", required=True)
    return parser


def successor_inputs(args: argparse.Namespace) -> SuccessorInputs:
    """The recovery pins; the envelope is read once, bounded, and parsed only by the precheck."""
    match = _IDENTITY.fullmatch(args.recovery_ledger_identity)
    require_match(match is not None, "w5_heldout_successor_recovery_identity")
    assert match is not None
    path = args.diagnostic_envelope
    require_match(isinstance(path, Path) and path.is_absolute(), "w5_heldout_successor_envelope")
    envelope = read_member(path.parent, path.name, max_bytes=_ENVELOPE_LIMIT)
    return SuccessorInputs(args.recovery_ledger, (int(match.group(1)), int(match.group(2))),
                           args.recovery_decision_sha256, envelope, args.attempt_1_commitment_sha256)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        inputs = load_operational_inputs(
            authorization=args.authorization_dir, ledger=args.ledger, outbox=args.observation_outbox,
            digests={key: getattr(args, key) for key in STATIC_MEMBERS}, expected_cohort=args.cohort_sha256,
        )
        successor = successor_inputs(args)
        source = checkout_source(REPO_ROOT)
        loaded = load_operational_provisioning(
            inputs.provisioning, plan=inputs.database_plan, repo=REPO_ROOT,
            avoid=(inputs.authorization, inputs.ledger, inputs.outbox, successor.recovery_root),
        )
        engine = bind_role_engine(args.docker, args.docker_socket, verify_database=None,
                                  wait_timeout=args.wait_timeout, database_owner=True)
        measure = bind_operational_owner_measurement(
            docker=args.docker, socket=args.docker_socket, probe=loaded.ownership_probe,
            probe_sha256=loaded.ownership_probe_sha256, plan=inputs.database_plan,
            roles_root=loaded.provisioning.roles_root,
        )
        publish = bind_operational_catalog_publisher(provisioning=loaded.provisioning, inspect=engine["inspect"])
        provisioner = partial(
            bind_operational_provisioner, database_plan=inputs.database_plan, engine=engine,
            provisioning=loaded.provisioning, publish_catalog=publish, measure_guest_owners=measure,
            role_programs=bind_operational_role_stager(loaded.provisioning,
                                                       rank_source=rank_source_inputs(loaded.provisioning)),
            inspect_image=bind_image_inspection(args.docker, args.docker_socket),
        )
        evidence_root = loaded.provisioning.evidence_root
        require_match(evidence_root is not None, "w5_heldout_successor_evidence_root")
        run_operational_successor(
            inputs, successor, source=source,
            bind_provisioner=lambda expected: provisioner(expected_measurement_sha256=expected), engine=engine,
            docker=args.docker, socket=args.docker_socket, wait_timeout=args.wait_timeout,
            controller_timeout=args.controller_timeout, reply_timeout=args.reply_timeout, evidence_root=evidence_root,
        )
    except RankTerminalObserved as observed:
        if observed.__cause__ is not None:
            print(refusal_code(observed.__cause__), file=sys.stderr)
        for note in getattr(observed, "__notes__", ()):
            if note.startswith("w5_recovery_attempt_2_terminal_unwritten:"):
                print(note, file=sys.stderr)
        print(RANK_TERMINAL_CODE)
        return RANK_TERMINAL_EXIT
    except (ValueError, RuntimeError, OSError, TimeoutError) as error:
        print(refusal_code(error), file=sys.stderr)
        return 1
    print("w5_heldout_successor_complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
