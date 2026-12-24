#!/usr/bin/env python3
"""Run the operational W5 held-out primary from one private authorization directory.

Every authority input is a pinned member of ``--authorization-dir`` whose digest is an explicit argument.
The caller refuses qualification records, generated grants, fixture controls and failure-point selections, and
it has no interruption or fixture option. The launch manifest's provisioning record is bound to this clean
checkout and, before the primary slot is spent, to the reviewed v2 envelope (including the shared model identity
check, the sealed cohort commitment and the publication inputs). The operational owner measurement is bound from
the record's probe, the operational catalog publisher (``w5_heldout_catalog_publisher``) from the record's
commitment, cohort inputs, work root and publisher tools, and the operational role-program stager
(``w5_heldout_role_programs``) from the record's pinned capsule and model origins, which it verifies against the
envelope before the slot is spent.

CALLER6: the stager is bound with this checkout's role-source map (``rank_source_inputs``), read after the clean
checkout is established and required to hash to the map digest in the publication program, which the envelope's
``publication_inputs`` pin covers; the stager checks the rank origin is the in-tree operational render of it. The
provisioner is bound with a bounded ``docker image inspect`` on the given socket, so the PostgreSQL archive in use
is verified against the ``oci_archive`` pin and the loaded image before the spend.

W5REC-R3a: the v5 record's ``evidence_root`` is always passed, so the caller binds it before the spend and re-reads
the persisted rank journal from it after teardown (W5 recovery spec section 3.3).

W5REC-R4a: a non-complete rank terminal, witnessed or (reading R8) observed from the copies of a raising owner, is
published as ``rank-terminal-observation.json`` in the fresh outbox. The entry then prints
``w5_heldout_operational_rank_terminal`` and exits with the dedicated status 3, distinct from refusal (1) and usage
(2); for an observation of a raising owner it also prints that error's bounded code to stderr (spec section 3.4).
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("operational held-out caller requires non-optimized Python")

import argparse
from hashlib import sha256
from pathlib import Path
import re

from retrieval_body_study_files import read_member
from retrieval_w5_matched_inputs import require_match
from w5_docker_role_engine import bind_role_engine
from w5_heldout_catalog_publisher import bind_operational_catalog_publisher
from w5_heldout_checkout_identity import checkout_source
from w5_heldout_operational_caller import (
    STATIC_MEMBERS, load_operational_inputs, run_operational_primary,
)
from w5_heldout_operational_provisioner import bind_operational_provisioner
from w5_heldout_operational_provisioning import OperationalProvisioning, load_operational_provisioning
from w5_heldout_owner_measurement import bind_operational_owner_measurement
from w5_heldout_publication_inputs import ROLE_SOURCE_MAP
from w5_heldout_release_identity import bind_image_inspection
from w5_heldout_role_programs import RankSourceInputs, bind_operational_role_stager
from w5_rank_floor_journal import RANK_TERMINAL_CODE, RankTerminalObserved

REPO_ROOT = Path(__file__).resolve().parents[1]
RANK_TERMINAL_EXIT = 3
_REFUSAL = re.compile(r"[a-z0-9_:.-]{1,160}\Z")
_MAP_LIMIT = 1024 * 1024


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--authorization-dir", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--observation-outbox", type=Path, required=True)
    for key in STATIC_MEMBERS:
        parser.add_argument("--" + key.replace("_", "-") + "-sha256", dest=key, required=True)
    parser.add_argument("--cohort-sha256", required=True)
    parser.add_argument("--docker", type=Path, required=True)
    parser.add_argument("--docker-socket", type=Path, required=True)
    parser.add_argument("--wait-timeout", type=int, required=True)
    parser.add_argument("--controller-timeout", type=int, required=True)
    parser.add_argument("--reply-timeout", type=int, required=True)
    return parser


def rank_source_inputs(provisioning: OperationalProvisioning, root: Path = REPO_ROOT) -> RankSourceInputs:
    """This checkout's role-source map, whose digest must be the one the envelope-pinned program records."""
    expected = provisioning.publication_program.get(ROLE_SOURCE_MAP)
    try:
        raw = read_member(root, ROLE_SOURCE_MAP, max_bytes=_MAP_LIMIT)
    except (OSError, ValueError):
        require_match(False, "w5_heldout_operational_rank_source_map")
        raise AssertionError("unreachable") from None
    require_match(type(expected) is str and sha256(raw).hexdigest() == expected, "w5_heldout_operational_rank_source_map")
    return RankSourceInputs(root, raw, sha256(raw).hexdigest())


def refusal_code(error: BaseException) -> str:
    """Report a bounded code only; never echo paths or record bytes."""
    text = str(error)
    return text if _REFUSAL.fullmatch(text) else "w5_heldout_operational_diagnostic_" + type(error).__name__.lower()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        inputs = load_operational_inputs(
            authorization=args.authorization_dir, ledger=args.ledger, outbox=args.observation_outbox,
            digests={key: getattr(args, key) for key in STATIC_MEMBERS}, expected_cohort=args.cohort_sha256,
        )
        source = checkout_source(REPO_ROOT)
        loaded = load_operational_provisioning(
            inputs.provisioning, plan=inputs.database_plan, repo=REPO_ROOT,
            avoid=(inputs.authorization, inputs.ledger, inputs.outbox),
        )
        engine = bind_role_engine(args.docker, args.docker_socket, verify_database=None,
                                  wait_timeout=args.wait_timeout, database_owner=True)
        measure = bind_operational_owner_measurement(
            docker=args.docker, socket=args.docker_socket, probe=loaded.ownership_probe,
            probe_sha256=loaded.ownership_probe_sha256, plan=inputs.database_plan,
            roles_root=loaded.provisioning.roles_root,
        )
        publish = bind_operational_catalog_publisher(provisioning=loaded.provisioning, inspect=engine["inspect"])
        provisioner = bind_operational_provisioner(
            database_plan=inputs.database_plan, engine=engine, provisioning=loaded.provisioning,
            publish_catalog=publish, measure_guest_owners=measure,
            role_programs=bind_operational_role_stager(loaded.provisioning,
                                                       rank_source=rank_source_inputs(loaded.provisioning)),
            inspect_image=bind_image_inspection(args.docker, args.docker_socket),
        )
        run_operational_primary(
            inputs, source=source, provisioner=provisioner, engine=engine,
            docker=args.docker, socket=args.docker_socket, wait_timeout=args.wait_timeout,
            controller_timeout=args.controller_timeout, reply_timeout=args.reply_timeout,
            evidence_root=loaded.provisioning.evidence_root,
        )
    except RankTerminalObserved as observed:
        if observed.__cause__ is not None:
            print(refusal_code(observed.__cause__), file=sys.stderr)
        print(RANK_TERMINAL_CODE)
        return RANK_TERMINAL_EXIT
    except (ValueError, RuntimeError, OSError, TimeoutError) as error:
        print(refusal_code(error), file=sys.stderr)
        return 1
    print("w5_heldout_operational_primary_complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
