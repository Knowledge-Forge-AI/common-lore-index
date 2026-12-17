"""Exercise the operational held-out catalog publisher with fabricated archives; no Docker, no PostgreSQL, no network.

The SQLite publication runs for real. The PostgreSQL child is replaced by a fake that writes the completion record
the real child would, so the publisher's sealing, credential lifecycle and control binding are checked here; the
child itself is checked separately with a faked producer.
"""

from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.retrieval_body_fixtures import make_body_identity
from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World
from retrieval_supplement_primitives import canonical_bytes, digest_json
from w5_generated_postgres_bootstrap import GeneratedCredentials
from w5_generated_postgres_publication import GeneratedPostgresPublication, publish_generated_postgres_result
from w5_generated_role_roots import allocate_generated_role_roots
from w5_heldout_operational_caller import NATIVE_QUALIFICATION_COHORT
from w5_heldout_operational_provisioning import load_operational_provisioning
from src.test.unit.python.tools.w5_rank_evidence_fixtures import provisioning_v5
from w5_owned_postgres_network import OwnedNetwork
from w5_synthetic_matched_archives import DENIED, EVALUATOR, GRADE, PUBLIC, SyntheticArchives, _make_generated_archives, synthetic_policy
import w5_generated_postgres_publication as publication
import w5_heldout_catalog_publisher as publisher
import w5_heldout_publisher_child as child
import w5_heldout_study_inputs as study


def test_heldout_recipe_is_the_generated_recipe():
    """F1: the operational recipe is the generated path's, values included, not a lookalike."""
    assert study.HELDOUT_BODY_IDENTITY == make_body_identity()
    assert study.heldout_projection_policy(PUBLIC, DENIED) == synthetic_policy()


def _archives(cohort="fabricated-heldout", **replaced: bytes) -> SyntheticArchives:
    archives = _make_generated_archives(cohort)
    evaluator = dict(archives.evaluator) | replaced
    if "cases.json" in replaced:
        header = json.loads(evaluator["cohort.json"])
        header["cases_sha256"] = sha256(replaced["cases.json"]).hexdigest()
        evaluator["cohort.json"] = canonical_bytes(header)
    return SyntheticArchives(evaluator, archives.grader)


class Run:
    def __init__(self, tmp_path: Path, archives: SyntheticArchives | None = None):
        uid, gid = os.getuid(), os.getgid()
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": uid, "guest_gid": gid})
        generated = tmp_path / "generated"
        self.commitment = (archives or _archives()).write(generated)
        os.rmdir(self.world.cohort_inputs)
        generated.rename(self.world.cohort_inputs)
        (self.world.cohort_inputs / EVALUATOR).rename(self.world.cohort_inputs / study.EVALUATOR_SOURCE)
        (self.world.cohort_inputs / GRADE).rename(self.world.cohort_inputs / study.GRADE_SOURCE)
        self.world.commitment = self.commitment
        self.world.pins["input_commitment"] = digest_json(asdict(self.commitment))
        self.world.cohort = self.world.pins["input_commitment"]
        self.world.authorize()
        self.provisioning = load_operational_provisioning(
            provisioning_v5(self.world), plan=self.world.plan, repo=TOOLS.parent,
            avoid=(self.world.authorization, self.world.ledger, self.world.outbox)).provisioning
        self.mounts = allocate_generated_role_roots(self.world.roles_root, guest_uid=uid, guest_gid=gid)
        self.credentials = GeneratedCredentials(publisher="a" * 48, rank="b" * 48, grade="c" * 48)
        self.calls: list[dict[str, Any]] = []
        self.bound: Any = None

    def run_publisher(self, **kwargs):
        """Stand in for the nsenter child: check its inputs, then write the record the real child writes."""
        root = kwargs["work_root"]
        command = kwargs["command"]
        assert command[1:4] == ("-I", "-B", "-c") and command[4] == child.BOOTSTRAP and Path(command[0]).is_absolute()
        assert command[5] == str(TOOLS) and sha256((root / child.PLAN_NAME).read_bytes()).hexdigest() == command[7]
        assert sha256(canonical_bytes(command)).hexdigest() == kwargs["command_sha256"]
        assert kwargs["passfile"].read_bytes().endswith(b":" + b"a" * 48 + b"\n")
        assert (root / "postgres-publisher" / "pgpass.secret").exists()
        plan = json.loads((root / child.PLAN_NAME).read_bytes())
        self.calls.append(plan)
        publish_generated_postgres_result(
            GeneratedPostgresPublication(study.HELDOUT_GRAPH, "f" * 64, b'{"fixture":"catalog"}'),
            root / child.REPORT_DIR)

    def publish(self):
        if self.bound is None:
            self.bound = publisher.bind_operational_catalog_publisher(
                provisioning=self.provisioning, inspect=lambda _i: {}, run_publisher=self.run_publisher)
        return self.bound(prepared=None, database=self.world.database, route=None, mounts=self.mounts,
                     credentials=self.credentials, catalog_identity=self.world.catalog,
                     guest_uid=os.getuid(), guest_gid=os.getgid())


def test_publisher_stages_committed_bodies_publishes_and_binds_controls(tmp_path):
    run = Run(tmp_path)
    before = sorted((path.name, path.read_bytes()) for path in run.world.cohort_inputs.iterdir())
    catalog = run.publish()
    assert catalog.commitment == run.commitment and set(catalog.database_roles) == {"rank", "grade"}
    recipe = json.loads(catalog.files.recipe)
    assert recipe["sqlite_graph"] == recipe["postgres_graph"] == study.HELDOUT_GRAPH
    assert recipe["postgres_result_sha256"] == "f" * 64 and catalog.files.catalog == b'{"fixture":"catalog"}'
    plan, = run.calls
    assert plan["schema"] == child.SCHEMA and plan["input_commitment"] == asdict(run.commitment)
    assert (plan["public"], plan["denied"]) == (list(PUBLIC), list(DENIED))
    assert not {"evaluator", "grader", "cases"} & set(plan)
    root = run.provisioning.work_root
    assert not (root / child.PASS_NAME).exists() and not (root / "postgres-publisher" / "pgpass.secret").exists()
    assert sorted(path.name for path in (root / "captured").iterdir()) == sorted(PUBLIC)
    assert sha256((run.mounts["rank"]["/evaluator"] / "matched-evaluator.tar").read_bytes()).hexdigest() \
        == run.commitment.evaluation_sha256
    grade, = run.mounts["grade"]["/grader"].iterdir()
    assert sha256(grade.read_bytes()).hexdigest() == run.commitment.grading_sha256
    assert sorted((path.name, path.read_bytes()) for path in run.world.cohort_inputs.iterdir()) == before
    with pytest.raises(ValueError, match="w5_heldout_publisher_scope"):
        run.publish()
    # A fresh binding over the used work root refuses too.
    run.bound = None
    with pytest.raises(ValueError, match="w5_heldout_publisher_root"):
        run.publish()


def test_a_failure_after_the_home_is_written_leaves_no_publisher_credential(tmp_path, monkeypatch):
    run = Run(tmp_path)

    def refuse(*_args, **_kwargs):
        assert (run.provisioning.work_root / "postgres-publisher" / "pgpass.secret").exists()
        raise ValueError("matched_input:w5_fixture_role_configuration")

    monkeypatch.setattr(publisher, "prepare_generated_role_configurations", refuse)
    with pytest.raises(ValueError, match="w5_fixture_role_configuration"):
        run.publish()
    root = run.provisioning.work_root
    assert not (root / child.PASS_NAME).exists() and not (root / "postgres-publisher" / "pgpass.secret").exists()
    assert run.calls == []


def test_clue_derived_members_are_never_decoded(tmp_path):
    """F2: malformed cases, plans and schedule with committed digests still publish."""
    archives = _archives(**{name: b"\xff not json" for name in
                            ("cases.json", "native-plans.json", "lexical-plans.json", "schedule.json")})
    catalog = Run(tmp_path, archives).publish()
    assert json.loads(catalog.files.recipe)["sqlite_graph"] == study.HELDOUT_GRAPH


@pytest.mark.parametrize("field", ["evaluation_sha256", "grading_sha256", "cases_sha256", "cohort"])
def test_bodies_that_do_not_match_the_commitment_refuse(tmp_path, field):
    run = Run(tmp_path)
    value = "other-cohort" if field == "cohort" else "0" * 64
    run.provisioning = replace(run.provisioning, input_commitment=replace(run.commitment, **{field: value}))
    with pytest.raises(ValueError):
        run.publish()
    assert not run.calls


def test_a_substituted_body_file_refuses_before_publication(tmp_path):
    archives = _archives()
    member = next(name for name in archives.evaluator if name.startswith("population/"))
    tampered = SyntheticArchives(archives.evaluator | {member: archives.evaluator[member] + b"# changed\n"},
                                 archives.grader)
    run = Run(tmp_path, tampered)
    with pytest.raises(ValueError, match="file_digest"):
        run.publish()
    assert not run.calls and not any((run.provisioning.work_root / "captured").iterdir())


def test_child_derives_the_policy_from_the_sealed_aliases_and_reads_no_evaluator(tmp_path, monkeypatch):
    root = tmp_path / "work"
    root.mkdir(mode=0o700)
    home = root / "postgres-publisher"
    commitment = _archives().write(tmp_path / "unused")
    raw = canonical_bytes({"schema": child.SCHEMA, "psql": "/usr/bin/psql", "catalog_identity": "sha256:" + "1" * 64,
                           "input_commitment": asdict(commitment), "public": list(PUBLIC), "denied": list(DENIED),
                           "postgres_home": str(home), "publications": str(tmp_path / "publications")})
    (root / child.PLAN_NAME).write_bytes(raw)
    (root / child.REPORT_DIR).mkdir(mode=0o700)
    seen: dict[str, Any] = {}

    def producer(fixture, identity, **kwargs):
        seen.update(fixture=fixture, identity=identity, **kwargs)
        return GeneratedPostgresPublication(study.HELDOUT_GRAPH, "f" * 64, b"{}")

    monkeypatch.setattr(child, "prepare_heldout_postgres_publication", producer)
    monkeypatch.setattr(OwnedNetwork, "matches_current", lambda self, proc_root: True)
    monkeypatch.setenv("PGPASSFILE", str(root / child.PASS_NAME))
    for name in [key for key in os.environ if key.startswith("PG") and key != "PGPASSFILE"]:
        monkeypatch.delenv(name)
    child.run_heldout_publisher_child(root, sha256(raw).hexdigest(), OwnedNetwork(3, 1, 1))
    assert seen["fixture"].projection_policy == synthetic_policy()[0] and seen["identity"] == make_body_identity()
    assert seen["commitment"] == commitment and seen["fixture"].postgres_home == home
    assert not hasattr(seen["fixture"], "inputs")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        child.run_heldout_publisher_child(root, "0" * 64, OwnedNetwork(3, 1, 1))


def test_heldout_publication_wrapper_refuses_the_dry_and_native_qualification_cohorts(tmp_path):
    from common_lore_index_test_support.retrieval_w5_matched_fixture import make_native_qualification_archives
    from retrieval_w5_matched_inputs import InputCommitment

    native = make_native_qualification_archives().write(tmp_path / "native")
    assert digest_json(asdict(native)) == NATIVE_QUALIFICATION_COHORT
    for commitment in (InputCommitment("synthetic-matched", *("1" * 64,) * 4), native):
        with pytest.raises(ValueError, match="w5_heldout_pg_publication_scope"):
            publication.prepare_heldout_postgres_publication(None, None, commitment=commitment, psql=Path("/psql"),
                                                             catalog_identity="x", verify_network_owner=None)
