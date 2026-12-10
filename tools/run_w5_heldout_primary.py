#!/usr/bin/env python3
"""Run the operational W5 held-out primary from one private authorization directory.

Every authority input is a pinned member of ``--authorization-dir`` whose digest is an explicit argument.
The caller refuses qualification records, generated grants, fixture controls and failure-point selections, and
it has no interruption or fixture option. The launch manifest's provisioning record is bound to this clean
checkout and, before the primary slot is spent, to the reviewed envelope (including the shared model identity
check and the sealed cohort commitment). The operational owner measurement is bound from the record's probe, and
the operational catalog publisher (``w5_heldout_catalog_publisher``) from the record's commitment, cohort inputs,
work root and publisher tools. No operational stager for the role programs and model artifacts is bound in tree,
so the entrypoint still refuses before the slot is spent (``w5_heldout_operational_role_programs_unavailable``).
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("operational held-out caller requires non-optimized Python")

import argparse  # noqa: E402
from pathlib import Path  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402

from w5_docker_role_engine import bind_role_engine  # noqa: E402
from w5_heldout_catalog_publisher import bind_operational_catalog_publisher  # noqa: E402
from w5_heldout_operational_caller import (  # noqa: E402
    STATIC_MEMBERS, load_operational_inputs, run_operational_primary,
)
from w5_heldout_operational_provisioner import bind_operational_provisioner  # noqa: E402
from w5_heldout_operational_provisioning import load_operational_provisioning  # noqa: E402
from w5_heldout_owner_measurement import bind_operational_owner_measurement  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
_GIT_OBJECT = re.compile(r"[0-9a-f]{40}\Z")
_REFUSAL = re.compile(r"[a-z0-9_:.-]{1,160}\Z")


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


def checkout_source(root: Path = REPO_ROOT) -> tuple[str, str]:
    """Return the clean checkout's commit and tree; a dirty or untracked checkout refuses."""

    def git(*args: str) -> str:
        result = subprocess.run(("git", "-C", str(root), *args), stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=30, check=False)
        if result.returncode != 0:
            raise RuntimeError("w5_heldout_operational_source")
        return result.stdout.decode("ascii")

    if git("status", "--porcelain", "--untracked-files=all"):
        raise RuntimeError("w5_heldout_operational_source_dirty")
    commit, tree = git("rev-parse", "HEAD", "HEAD^{tree}").split()
    if not (_GIT_OBJECT.fullmatch(commit) and _GIT_OBJECT.fullmatch(tree)):
        raise RuntimeError("w5_heldout_operational_source")
    return commit, tree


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
        source = checkout_source()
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
        # No operational role-program stager is bound in tree: the provisioner refuses before the slot is spent.
        provisioner = bind_operational_provisioner(database_plan=inputs.database_plan, engine=engine,
                                                   provisioning=loaded.provisioning, publish_catalog=publish,
                                                   measure_guest_owners=measure, stage_role_programs=None)
        run_operational_primary(
            inputs, source=source, provisioner=provisioner, engine=engine,
            docker=args.docker, socket=args.docker_socket, wait_timeout=args.wait_timeout,
            controller_timeout=args.controller_timeout, reply_timeout=args.reply_timeout,
        )
    except (ValueError, RuntimeError, OSError, TimeoutError) as error:
        print(refusal_code(error), file=sys.stderr)
        return 1
    print("w5_heldout_operational_primary_complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
