"""The diagnostic's own scoped PostgreSQL publication entry and child (ADR 0244; recovery spec 5.2; W5REC-R11).

NATIVE10-C runs on the generated native-qualification cohort, which the frozen held-out entry
``prepare_heldout_postgres_publication`` refuses by design (``w5_heldout_pg_publication_scope``). The frozen child
``w5_heldout_publisher_child`` always calls that entry, so at H2 NATIVE10-C could never publish (spec 8.3 finding).
The frozen child and ``w5_generated_postgres_publication`` are ``PUBLICATION_PROGRAM`` files that must stay
byte-identical, so the diagnostic's entry lives here instead:

- ``prepare_diagnostic_postgres_publication(kind=...)``: ``native10c`` accepts only the commitment whose digest is
  ``NATIVE_QUALIFICATION_COHORT``; ``operational`` is exactly the frozen held-out entry, guard included; any other
  kind refuses. Both branches publish through the same shared recipe ``_prepare_generated_publication``.
- A closed plan schema ``DIAGNOSTIC_SCHEMA`` with one extra field, ``kind``. ``run_diagnostic_publisher_child`` equals
  the frozen ``run_heldout_publisher_child`` except for the field tuple, the schema and the prepare call; ``main``
  equals the frozen ``main`` except for the run call; ``DIAGNOSTIC_BOOTSTRAP`` equals ``BOOTSTRAP`` except for the
  module and the entry it starts. The unit tests bind all three by text. Each child refuses the other's plan: the
  frozen child has no ``kind`` and another schema, so the operational plan never reaches this entry, and a
  diagnostic plan cannot name a kind wider than its commitment.
- ``relay_main`` runs ``main``; on any exception it writes only the closed refusal code
  (``w5_preflight_diagnostic_refusal``) into the verified work root, then re-raises. ``relay_publisher_refusal`` is
  the parent's read of that member.

Like the frozen child, it imports no test support and no qualification module, and starts no process.
"""

from dataclasses import asdict
import os
from pathlib import Path
import re
from types import SimpleNamespace

from retrieval_body_study_files import publish_member, read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_json, strict_json
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from w5_generated_postgres_publication import (
    _prepare_generated_publication, prepare_heldout_postgres_publication, publish_generated_postgres_result,
)
from w5_heldout_cohort_markers import NATIVE_QUALIFICATION_COHORT
from w5_heldout_publisher_child import (
    BOOTSTRAP, PASS_NAME, PLAN_FIELDS, PLAN_NAME, REPORT_DIR, _absolute, verify_work_root,
)
from w5_heldout_study_inputs import HELDOUT_BODY_IDENTITY, heldout_projection_policy
from w5_owned_postgres_network import OwnedNetwork
from w5_preflight_diagnostic_refusal import (
    CHILD_REFUSAL_MEMBER, MEMBER_LIMIT, RelayedRefusal, child_refusal_bytes, read_child_refusal, refusal_code,
)

KINDS = ("native10c", "operational")
DIAGNOSTIC_SCHEMA = "cloe-w5-preflight-diagnostic-postgres-publisher-v1"
DIAGNOSTIC_PLAN_FIELDS = (*PLAN_FIELDS, "kind")
DIAGNOSTIC_BOOTSTRAP = BOOTSTRAP.replace("from w5_heldout_publisher_child import main\nmain()\n",
                                         "from w5_preflight_diagnostic_publisher import relay_main\nrelay_main()\n")
_PUBLISHER_FAILED = "matched_input:w5_generated_pg_publisher_failed"


def diagnostic_publication_kind(commitment: InputCommitment) -> str:
    """``native10c`` for the generated native-qualification commitment, ``operational`` for every other one."""
    require_match(type(commitment) is InputCommitment, "w5_diagnostic_pg_publication_kind")
    return "native10c" if digest_json(asdict(commitment)) == NATIVE_QUALIFICATION_COHORT else "operational"


def prepare_diagnostic_postgres_publication(
    fixture, identity, *, kind, commitment, psql: Path, catalog_identity: str, verify_network_owner,
):
    """Publish through the diagnostic's kind: ``native10c`` only for that cohort, ``operational`` as the frozen entry."""
    require_match(type(kind) is str and kind in KINDS and type(commitment) is InputCommitment,
                  "w5_diagnostic_pg_publication_kind")
    if kind == "operational":
        return prepare_heldout_postgres_publication(
            fixture, identity, commitment=commitment, psql=psql, catalog_identity=catalog_identity,
            verify_network_owner=verify_network_owner,
        )
    require_match(digest_json(asdict(commitment)) == NATIVE_QUALIFICATION_COHORT, "w5_diagnostic_pg_publication_scope")
    return _prepare_generated_publication(
        fixture, identity, psql=psql, catalog_identity=catalog_identity, verify_network_owner=verify_network_owner,
    )


def run_diagnostic_publisher_child(root: Path, approved_plan_sha256: str, network: OwnedNetwork, *,
                                   proc_root: Path = Path("/proc")) -> str:
    """Verify the inherited network and sealed plan, then publish through the diagnostic's scoped entry."""
    verify_work_root(root)
    require_match(type(network) is OwnedNetwork and network.matches_current(proc_root)
                  and {key: value for key, value in os.environ.items() if key.startswith("PG")}
                  == {"PGPASSFILE": str(root / PASS_NAME)}, "w5_heldout_publisher_network")
    raw = read_member(root, PLAN_NAME, max_bytes=8192, expected_sha256="sha256:" + digest_value(approved_plan_sha256))
    plan = check_keys(strict_json(raw, maximum_bytes=8192), DIAGNOSTIC_PLAN_FIELDS, "w5_heldout_publisher_plan")
    require_match(plan["schema"] == DIAGNOSTIC_SCHEMA and raw == canonical_bytes(plan) and type(plan["input_commitment"]) is dict
                  and type(plan["public"]) is list and type(plan["denied"]) is list
                  and type(plan["catalog_identity"]) is str, "w5_heldout_publisher_plan")
    commitment = InputCommitment(**plan["input_commitment"])
    policy, _bindings = heldout_projection_policy(tuple(plan["public"]), tuple(plan["denied"]))
    home = _absolute(plan["postgres_home"], "w5_heldout_publisher_plan")
    publications = _absolute(plan["publications"], "w5_heldout_publisher_plan")
    require_match(home.parent == root, "w5_heldout_publisher_plan")
    fixture = SimpleNamespace(projection_policy=policy, postgres_home=home, mounts={"rank": {"/publications": publications}})
    publication = prepare_diagnostic_postgres_publication(
        fixture, HELDOUT_BODY_IDENTITY, kind=plan["kind"], commitment=commitment, psql=_absolute(plan["psql"], "w5_heldout_publisher_plan"),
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
    run_diagnostic_publisher_child(Path.cwd(), sys.argv[3], OwnedNetwork(descriptor, device, inode))


def record_child_refusal(root: Path, error: BaseException) -> None:
    """Best effort: only into the verified work root, exclusively and without following links, and only the code."""
    try:
        verify_work_root(root)
        publish_member(root, CHILD_REFUSAL_MEMBER, child_refusal_bytes(refusal_code(error)))
    except Exception:
        pass


def relay_main() -> None:
    """``main``, with its refusal code left for the parent, whose view of this process is its exit status only."""
    root = Path.cwd()
    try:
        main()
    except Exception as error:
        record_child_refusal(root, error)
        raise


def relay_publisher_refusal(root: Path, error: Exception) -> Exception:
    """The child's own code for a failed publisher run, else ``error``; an unreadable member is its own code."""
    if type(error) is not ValueError or str(error) != _PUBLISHER_FAILED or not os.path.lexists(
            root / CHILD_REFUSAL_MEMBER):
        return error
    try:
        return RelayedRefusal(read_child_refusal(read_member(root, CHILD_REFUSAL_MEMBER, max_bytes=MEMBER_LIMIT)))
    except Exception:
        return RelayedRefusal("matched_input:w5_diagnostic_publisher_refusal")


__all__ = [
    "DIAGNOSTIC_BOOTSTRAP", "DIAGNOSTIC_PLAN_FIELDS", "DIAGNOSTIC_SCHEMA", "KINDS", "diagnostic_publication_kind",
    "main", "prepare_diagnostic_postgres_publication", "record_child_refusal", "relay_main",
    "relay_publisher_refusal", "run_diagnostic_publisher_child",
]
