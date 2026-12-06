"""Define the context handed to the isolated generated PostgreSQL publisher."""

from dataclasses import asdict
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
from types import SimpleNamespace

from common_lore_index_test_support.retrieval_body_fixtures import make_body_identity
from common_lore_index_test_support.retrieval_w5_matched_fixture import synthetic_policy
from retrieval_body_study_files import publish_member, read_member
from retrieval_public_text_study_schema import StudyNames
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_design import DRY_COHORT
from retrieval_w5_matched_inputs import InputCommitment, digest_value, load_matched_input, require_match
from retrieval_w5_matched_launch import EVALUATOR_MEMBER
from w5_generated_postgres_bootstrap import PUBLISHER_LOGIN, STUDY_DATABASE
from w5_generated_postgres_publication import prepare_generated_postgres_publication, publish_generated_postgres_result
from w5_generated_role_config import PORT
from w5_owned_postgres_network import OwnedNetwork


PLAN_NAME = "generated-postgres-publisher.json"
PASS_NAME = "generated-postgres-publisher.pgpass"
REPORT_DIR = "postgres-publisher-output"
SCHEMA = "cloe-w5-generated-postgres-publisher-v1"
QUALIFICATION_SCHEMA = "cloe-w5-native-qualification-postgres-publisher-v1"


def _verify_root(root):
    require_match(root.is_absolute() and root.resolve(strict=True) == root, "w5_pg_publisher_child_root")
    metadata = root.lstat()
    require_match(stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == os.geteuid()
                  and stat.S_IMODE(metadata.st_mode) == 0o700, "w5_pg_publisher_child_root")


def stage_generated_publisher(root, fixture, *, psql: Path, catalog_identity: str):
    """Seal the fixed generated plan and write the private one-route passfile."""
    require_match(fixture.inputs.commitment.cohort == DRY_COHORT, "w5_pg_publisher_child_cohort")
    return _stage_publisher(root, fixture, psql=psql, catalog_identity=catalog_identity, schema=SCHEMA)


def stage_native_qualification_publisher(root, fixture, *, psql: Path, catalog_identity: str):
    """Seal the fixed native qualification plan without widening the dry route."""
    from w5_native_qualification_authority import require_native_qualification_commitment

    require_native_qualification_commitment(fixture.inputs.commitment)
    return _stage_publisher(root, fixture, psql=psql, catalog_identity=catalog_identity, schema=QUALIFICATION_SCHEMA)


def _stage_publisher(root, fixture, *, psql: Path, catalog_identity: str, schema: str):
    _verify_root(root)
    require_match(psql.is_absolute() and psql.name == "psql"
                  and fixture.inputs.is_factory_issued()
                  and fixture.postgres_home == root / "postgres-publisher"
                  and fixture.mounts["rank"]["/evaluator"] == root / "backings/shared-evaluator"
                  and fixture.mounts["rank"]["/publications"] == root / "backings/shared-publications",
                  "w5_pg_publisher_child_fixture")
    StudyNames(catalog_identity)
    fixture.credentials.verify()
    raw = canonical_bytes({
        "schema": schema, "psql": str(psql), "catalog_identity": catalog_identity,
        "input_commitment": asdict(fixture.inputs.commitment),
    })
    credential = f"127.0.0.1:{PORT}:{STUDY_DATABASE}:{PUBLISHER_LOGIN}:{fixture.credentials.publisher}\n".encode("ascii")
    publish_member(root, PLAN_NAME, raw)
    (root / REPORT_DIR).mkdir(mode=0o700)
    _write_passfile(root / PASS_NAME, credential)
    return root / PASS_NAME, sha256(raw).hexdigest()


def _write_passfile(path: Path, credential: bytes) -> None:
    """Create the one private, ephemeral credential and unlink it on write failure."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    opened = os.fstat(fd)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(credential)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException as error:
        try:
            current = path.lstat()
            if (current.st_dev, current.st_ino) == (opened.st_dev, opened.st_ino):
                path.unlink()
        except FileNotFoundError:
            pass
        except OSError as cleanup_error:
            error.add_note("publisher credential cleanup failed: " + type(cleanup_error).__name__)
        raise


def run_generated_publisher_child(root, approved_plan_sha256, network: OwnedNetwork, *, proc_root=Path("/proc")):
    """Verify the inherited network and call only the generated publication producer."""
    return _run_publisher_child(root, approved_plan_sha256, network, proc_root=proc_root, schema=SCHEMA)


def run_native_qualification_publisher_child(root, approved_plan_sha256, network: OwnedNetwork, *, proc_root=Path("/proc")):
    """Run the separately sealed generated qualification publisher."""
    return _run_publisher_child(root, approved_plan_sha256, network, proc_root=proc_root, schema=QUALIFICATION_SCHEMA)


def _run_publisher_child(root, approved_plan_sha256, network: OwnedNetwork, *, proc_root: Path, schema: str):
    _verify_root(root)
    require_match(type(network) is OwnedNetwork and network.matches_current(proc_root)
                  and {key: value for key, value in os.environ.items() if key.startswith("PG")}
                  == {"PGPASSFILE": str(root / PASS_NAME)}, "w5_pg_publisher_child_network")
    raw = read_member(root, PLAN_NAME, max_bytes=8192, expected_sha256="sha256:" + digest_value(approved_plan_sha256))
    manifest = check_keys(strict_json(raw, maximum_bytes=8192),
                          ("schema", "psql", "catalog_identity", "input_commitment"), "w5_pg_publisher_child_plan")
    require_match(manifest["schema"] == schema and raw == canonical_bytes(manifest)
                  and type(manifest["psql"]) is str and type(manifest["input_commitment"]) is dict,
                  "w5_pg_publisher_child_plan")
    commitment = InputCommitment(**manifest["input_commitment"])
    producer = prepare_generated_postgres_publication
    if schema == QUALIFICATION_SCHEMA:
        from w5_generated_postgres_publication import prepare_native_qualification_postgres_publication
        from w5_native_qualification_authority import require_native_qualification_commitment

        require_native_qualification_commitment(commitment)
        producer = prepare_native_qualification_postgres_publication
    else:
        require_match(commitment.cohort == DRY_COHORT, "w5_pg_publisher_child_cohort")
    backings = root / "backings"
    evaluator, publications = backings / "shared-evaluator", backings / "shared-publications"
    inputs = load_matched_input(evaluator, EVALUATOR_MEMBER, commitment)
    policy, _ = synthetic_policy()
    fixture = SimpleNamespace(inputs=inputs, projection_policy=policy, postgres_home=root / "postgres-publisher",
                              mounts={"rank": {"/publications": publications}})
    publication = producer(
        fixture, make_body_identity(), psql=Path(manifest["psql"]), catalog_identity=manifest["catalog_identity"],
        verify_network_owner=lambda: network.matches_current(proc_root),
    )
    require_match(network.matches_current(proc_root), "w5_pg_publisher_child_network")
    return publish_generated_postgres_result(publication, root / REPORT_DIR)


def main(*, qualification: bool = False):
    import sys

    require_match(bool(sys.flags.isolated) and sys.dont_write_bytecode and not sys.flags.optimize
                  and len(sys.argv) == 5 and all(re.fullmatch(r"[0-9]{1,24}", item) for item in sys.argv[2:]),
                  "w5_pg_publisher_child_argv")
    descriptor, device, inode = map(int, sys.argv[2:])
    child = run_native_qualification_publisher_child if qualification else run_generated_publisher_child
    child(Path.cwd(), sys.argv[1], OwnedNetwork(descriptor, device, inode))


if __name__ == "__main__":
    main()
