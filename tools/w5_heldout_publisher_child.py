"""Publish the held-out PostgreSQL catalog from inside the owned database's network namespace.

The parent (``w5_heldout_catalog_publisher``) seals a plan naming the psql path, catalog identity, evaluator
commitment, public and denied aliases, PostgreSQL publisher home and publications root, and writes a one-route
passfile. This child re-derives the projection policy from the sealed aliases with the generated recipe, then calls
``prepare_heldout_postgres_publication``. It reads no evaluator or grader input: the PostgreSQL home's source
bindings point at the public working copy the parent wrote.
Cohort-neutral: no test support and no qualification module is imported.
"""

import os
from pathlib import Path
import re
import stat
from types import SimpleNamespace

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from w5_generated_postgres_publication import prepare_heldout_postgres_publication, publish_generated_postgres_result
from w5_heldout_study_inputs import HELDOUT_BODY_IDENTITY, heldout_projection_policy
from w5_owned_postgres_network import OwnedNetwork

PLAN_NAME = "heldout-postgres-publisher.json"
PASS_NAME = "heldout-postgres-publisher.pgpass"
REPORT_DIR = "heldout-postgres-publisher-output"
SCHEMA = "cloe-w5-heldout-postgres-publisher-v1"
PLAN_FIELDS = ("schema", "psql", "catalog_identity", "input_commitment", "public", "denied", "postgres_home",
               "publications")
# Started as ``python -I -B -c BOOTSTRAP <tools> <package-root> <plan-sha256> <fd> <device> <inode>``: the parent
# passes the exact directories it imported this module and ``common_lore_index`` from, so both run the same source.
BOOTSTRAP = (
    "import sys\n"
    "sys.path[:0] = [sys.argv[1], sys.argv[2]]\n"
    "from w5_heldout_publisher_child import main\n"
    "main()\n"
)


def verify_work_root(root: Path) -> None:
    require_match(root.is_absolute() and root.resolve(strict=True) == root, "w5_heldout_publisher_root")
    metadata = root.lstat()
    require_match(stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == os.geteuid()
                  and stat.S_IMODE(metadata.st_mode) == 0o700, "w5_heldout_publisher_root")


def _absolute(value: object, code: str) -> Path:
    require_match(type(value) is str and Path(str(value)).is_absolute(), code)
    return Path(str(value))


def run_heldout_publisher_child(root: Path, approved_plan_sha256: str, network: OwnedNetwork, *,
                                proc_root: Path = Path("/proc")) -> str:
    """Verify the inherited network and sealed plan, then publish through the shared producer."""
    verify_work_root(root)
    require_match(type(network) is OwnedNetwork and network.matches_current(proc_root)
                  and {key: value for key, value in os.environ.items() if key.startswith("PG")}
                  == {"PGPASSFILE": str(root / PASS_NAME)}, "w5_heldout_publisher_network")
    raw = read_member(root, PLAN_NAME, max_bytes=8192, expected_sha256="sha256:" + digest_value(approved_plan_sha256))
    plan = check_keys(strict_json(raw, maximum_bytes=8192), PLAN_FIELDS, "w5_heldout_publisher_plan")
    require_match(plan["schema"] == SCHEMA and raw == canonical_bytes(plan) and type(plan["input_commitment"]) is dict
                  and type(plan["public"]) is list and type(plan["denied"]) is list
                  and type(plan["catalog_identity"]) is str, "w5_heldout_publisher_plan")
    commitment = InputCommitment(**plan["input_commitment"])
    policy, _bindings = heldout_projection_policy(tuple(plan["public"]), tuple(plan["denied"]))
    home = _absolute(plan["postgres_home"], "w5_heldout_publisher_plan")
    publications = _absolute(plan["publications"], "w5_heldout_publisher_plan")
    require_match(home.parent == root, "w5_heldout_publisher_plan")
    fixture = SimpleNamespace(projection_policy=policy, postgres_home=home, mounts={"rank": {"/publications": publications}})
    publication = prepare_heldout_postgres_publication(
        fixture, HELDOUT_BODY_IDENTITY, commitment=commitment, psql=_absolute(plan["psql"], "w5_heldout_publisher_plan"),
        catalog_identity=plan["catalog_identity"], verify_network_owner=lambda: network.matches_current(proc_root),
    )
    require_match(network.matches_current(proc_root), "w5_heldout_publisher_network")
    return publish_generated_postgres_result(publication, root / REPORT_DIR)


def main() -> None:
    import sys

    require_match(bool(sys.flags.isolated) and sys.dont_write_bytecode and not sys.flags.optimize
                  and len(sys.argv) == 7 and all(re.fullmatch(r"[0-9]{1,24}", item) for item in sys.argv[4:]),
                  "w5_heldout_publisher_argv")
    descriptor, device, inode = map(int, sys.argv[4:])
    run_heldout_publisher_child(Path.cwd(), sys.argv[3], OwnedNetwork(descriptor, device, inode))
