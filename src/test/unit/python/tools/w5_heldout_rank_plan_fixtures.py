"""The rank-plan harness of the W5 held-out tests, shared by the rank-plan and successor-plan owners; fabricated only.

Moved unchanged from ``w5_heldout_rank_plan.unit.test.py`` (file-length bound) in W5REC-R6b, which adds ``expected``:
the successor decision's expected measurement digest, staged by the issuer and recomputed by the maintainer (ruling H5).
"""

from hashlib import sha256
import os
from pathlib import Path
from typing import Any

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World, published_files
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from w5_generated_role_config import RoleConfiguration
from w5_heldout_pre_guest_bindings import bind_pre_guest_approvals
from w5_heldout_prepare_primary import prepare_primary
from w5_heldout_publication_inputs import read_publication_program
from w5_heldout_rank_disclosure import disclose_rank, rank_observation_record
from w5_heldout_role_staging import ObservedGuestOwnership, ReleaseInputs, stage_heldout_rank
from w5_native_control_issuer import RoleProgram
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template
import w5_heldout_rank_plan as rank_plan

BOOTSTRAP = (TOOLS / "w5_role_source_bootstrap.py").read_bytes()
MANIFEST = b'{"fixture/rank.py":"sha256:' + b"1" * 64 + b'"}'
FILES = published_files()
PROGRAM = read_publication_program(TOOLS.parent)
OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))
CONFIG_SHA = "e" * 64


def _shape(source: str, bootstrap: bytes = BOOTSTRAP, credential: str = "pgpass.secret") -> str:
    template = role_command_template(role="rank", bootstrap=bootstrap, bootstrap_sha256=sha256(bootstrap).hexdigest(),
                                     source_sha256=source, policy_sha256="0" * 64, mode="held_out",
                                     credential=credential)
    return reviewed_command_shape_sha256(template, "rank")


class Issued:
    """One fabricated run: reviewed envelope, reserved primary, issued rank controls and the v3 observation."""

    def __init__(self, tmp_path: Path, *, files=FILES, expected: str | None = None, **pins: str):
        source = "sha256:" + sha256(MANIFEST).hexdigest()
        self.files = files
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()},
                           envelope_pins={"rank_source": source, "rank_command_shape": _shape(source)} | pins
                           ).authorize()
        w = self.world
        self.prepared = prepare_primary(w.ledger, decision_raw=w.decision, expected_decision=digest_bytes(w.decision),
                                        runtime_envelope=w.envelope, review_receipt=w.review, expected_cohort=w.cohort,
                                        source=w.source)
        self.decision = self.prepared.activation.decision_sha256
        members = (("body.cloe.toml", CONFIG_SHA),)
        rank_config = PostgresAuthority(json_digest(members), "cloe_w5_rank")
        self.roles = {"rank": RoleConfiguration(rank_config, CONFIG_SHA, "9" * 64),
                      "grade": RoleConfiguration(PostgresAuthority("8" * 64, "cloe_w5_grade"), "7" * 64, "6" * 64)}
        witness = w.witness
        self.release = ReleaseInputs(witness.runtime_archive_sha256, w.split.release_artifact_sha256,
                                     witness.worker_source_sha256, witness.artifact_profile_sha256,
                                     witness.requirements_sha256)
        controls = w.mounts["rank"]["/controls"]
        os.chown(controls, os.getuid(), os.getgid())
        controls.chmod(0o700)
        (controls / "role-source-manifest.json").write_bytes(MANIFEST)
        self.plan, self.template = stage_heldout_rank(
            mounts=w.mounts, commitment=w.commitment, database_roles=self.roles, files=files,
            program=RoleProgram(BOOTSTRAP, sha256(MANIFEST).hexdigest()), owners=OWNERS, release=self.release,
            prepared_primary=self.prepared, guest_uid=os.getuid(), guest_gid=os.getgid(),
            expected_measurement_sha256=expected,
        )
        self.expected = expected
        self.rank_raw = (controls / "rank-plan.json").read_bytes()

    def record(self) -> dict[str, Any]:
        roles = self.roles
        disclosure = disclose_rank(
            commitment=self.world.commitment, files=self.files,
            configuration=roles["rank"].configuration_grant(OWNERS.rank_configuration),
            split=SplitRuntimeAuthority(roles["rank"].authority, roles["grade"].authority, "0" * 64),
        )
        return rank_observation_record(
            decision_sha256=self.decision, endpoint=self.world.endpoint, database_route=self.world.route,
            catalog_identity=self.world.catalog, guest_backings=(("rank", "/controls", (1, 2)),), owners=OWNERS,
            disclosure=disclosure,
        )

    def approve(self, record=None, *, envelope=None, bootstrap=BOOTSTRAP, program=PROGRAM, envelope_sha256=None):
        envelope = self.world.envelope if envelope is None else envelope
        return rank_plan.compute_rank_approval(
            envelope, canonical_bytes(record or self.record()),
            envelope_sha256=digest_bytes(envelope) if envelope_sha256 is None else envelope_sha256,
            decision_sha256=self.decision, rank_bootstrap=bootstrap, publication_program=program,
            expected_measurement_sha256=self.expected,
        )

    def bind(self, approval):
        w = self.world
        return bind_pre_guest_approvals(
            self.prepared, rank_raw=self.rank_raw, expected_rank=approval.rank_sha256, commitment=w.commitment,
            observed_runtime=self.plan.runtime, retirement_raw=approval.retirement_runtime,
            expected_retirement=approval.retirement_sha256, retirement_scope_raw=approval.retirement_scope,
            endpoint=w.endpoint, observe_endpoint=lambda: w.endpoint, route=w.route, catalog_identity=w.catalog,
        )


def json_digest(value) -> str:
    return sha256(canonical_bytes(value)).hexdigest()
