"""Project one W5 native qualification preparation (bundle, draft grant, startup) from built capsules.

Adopted from the NATIVE7 (v11) input projection with its per-attempt constants turned into inputs: the prior
interruption inputs and their reviewed bundle digest, the commit the release wheel was built from, the predecessor
result, projection evidence and projection, the attempt number and any older spent projections. It never starts
the native supervisor and never opens sealed inputs. Every check raises ``ValueError`` through ``require_match``.

The candidate is the clean source checkout's HEAD; byte identity with the NATIVE7 projection therefore needs the
NATIVE7 checkout as the source, while the cohort, scope, database plan and archive identity code runs from here.

v11 checks deliberately not carried: the private protected-checkout state checks (the runner's ``protect`` binds
those per attempt), and the check that exactly ``candidate_commit``, ``candidate_tree``, ``owner_source_sha256``
and ``preparation_identity_sha256`` differ from the predecessor bundle (true only for NATIVE6 to NATIVE7; the
report returns the changed set instead). The v11 check against projections 6 to 9 is the ``spent`` input.

PRIOR-REFRESH1: the prior bundle's release wheel, its rank and grade role-runtime receipts and its carried guest
bootstraps move only through a reviewed prior-successor record (``prior/prior-successor.json``, named by digest; see
``read_prior_successor``). Every path, with or without one, also requires each guest ``role-runtime.json`` to be the
receipt derived from the expected wheel and the prior bundle's PostgreSQL archive and model profile, so a receipt
that the guests would refuse at run time is refused here, before a start is spent.

W5REC-R3a: the projection also creates an empty private ``rank-evidence/`` beside ``approval/``; the rendered
envelope binds it read-write at ``/rank-evidence``, its only writable member (W5 recovery spec section 3.3).

W5REC-R7 (spec sections 8.3 and 9 item 11): a reviewed ``expected_floor`` selects the generated below-floor cohort
and writes ``qualification_expected_floor: true``; a reviewed ``expected_measurement_sha256`` (bare hex) is carried
into the bundle for the issued rank plan. Both are also written to the projection evidence, as the failure point is.
An expected floor excludes a failure point and an expected measurement; a failure point excludes a measurement.
The predecessor's scope may name either generated qualification cohort, with that cohort's own catalog identity
(NATIVE10-B follows the floor leg NATIVE10-A); the owner plan must still be equal.
"""

from dataclasses import asdict, dataclass
from hashlib import file_digest
from pathlib import Path

from retrieval_semantic_generator_artifacts import derive_offline_requirements
from retrieval_supplement_primitives import canonical_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_generated_inner_rehearsal import GUEST_GID, GUEST_UID
from w5_generated_supervisor_envelope import RANK_EVIDENCE, render_qualification_supervisor
from w5_heldout_native_owner import HeldOutDatabasePlan
from w5_heldout_qualification_owner import QUALIFICATION_FAILURE_POINTS
from w5_native_qualification_attempt import enc, git, put
from w5_generated_floor_cohort import floor_qualification_commitment
from w5_native_qualification_authority import native_qualification_commitment
from w5_native_qualification_capsules import owner_verifier, publisher_bootstrap, verify_emitted
from w5_native_qualification_inner import PHASE
from w5_native_qualification_owner import PublicationObservation, QualificationApproval, QualificationScope
from w5_native_qualification_preparation import bind_preparation_grant
from w5_postgres_archive_identity import archive_process_identity
from w5_role_capsule_io import bare_hex, sha
from w5_role_source_bootstrap import verify_source

WHEEL = "common_lore_index-0.1.0-py3-none-any.whl"
GRANT_SCHEMA = "cloe-w5-native-qualification-preparation-grant-v1"
CATALOG_SCHEMA = "cloe-w5-native-qualification-catalog-v1"
MODE = "generated-native-qualification"
DATABASE_PORT = 5439
REUSED = ("child_sdk", "postgres", "model_artifact_profile_sha256", "model_manifest_sha256", "model_source_closure",
          "native_platform", "sealed_inputs_opened", "slots", "supervisor_image")
CARRIED_FILES = {"model_bootstrap_sha256": "w5_model_worker_preimport.py",
                 "ownership_probe_sha256": "w5_generated_guest_ownership_probe.py",
                 "role_bootstrap_sha256": "w5_role_source_bootstrap.py"}
CARRIED_MEMBERS = tuple(CARRIED_FILES)
STARTS = {"supervisor": 1, "database": 1, "publisher": 1, "rank": 0, "model": 0, "grade": 0}
GUEST_ROLES = ("rank", "grade")
SUCCESSOR_NAME = "prior-successor.json"
SUCCESSOR_SCHEMA = "cloe-w5-native-qualification-prior-successor-v1"
SUCCESSOR_FIELDS = frozenset({"schema", "predecessor_bundle_sha256", "release_wheel", "role_runtime_receipts",
                              "carried_members", "producer_attested_inputs"})
_SUCCESSOR = "w5_projection_prior_successor"
_MAX_JSON = 65536


@dataclass(frozen=True, slots=True)
class ProjectionInputs:
    """Every per-attempt input the v11 projection hard-coded, as absolute run-root paths and reviewed digests."""
    run_root: Path
    prior: Path
    prior_bundle_sha256: str
    wheel_source_commit: str
    owner: Path
    publisher: Path
    guest: Path
    predecessor_result: Path
    predecessor_projection_evidence: Path
    predecessor_projection: Path
    attempt: int
    output: Path
    evidence: Path
    spent_projection_evidence: tuple = ()
    # Reviewed qualification failure point (NATIVE8); absent, the bundle is byte-identical to the predecessor shape.
    failure_point: str | None = None
    # Reviewed prior-successor record digest (PRIOR-REFRESH1); absent, the prior bundle's own pins are expected.
    prior_successor_sha256: str | None = None
    # Reviewed expected floor and expected measurement digest (W5REC-R7); absent, the bundle shape is unchanged.
    expected_floor: bool = False
    expected_measurement_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class PriorPins:
    """The wheel, carried bootstraps and (with a successor only) role receipt digests the prior inputs must carry."""
    wheel: str
    carried: dict
    receipts: dict | None


def _json(path: Path):
    return strict_json(path.read_bytes(), maximum_bytes=_MAX_JSON)


def wheel_lineage(checkout: Path, wheel_source_commit: str, candidate: str) -> None:
    """The wheel's commit is an ancestor of ``candidate`` and no packaged source changed between them."""
    git(checkout, "merge-base", "--is-ancestor", wheel_source_commit, candidate)
    require_match(not git(checkout, "diff", "--name-only", wheel_source_commit, candidate, "--", "src/main",
                          "pyproject.toml"), "w5_projection_wheel_source")


def _source(checkout: Path, wheel_source_commit: str) -> tuple[str, str]:
    """A clean candidate whose packaged source has not changed since the wheel's commit."""
    require_match(not git(checkout, "status", "--porcelain"), "w5_projection_source_dirty")
    candidate, tree = git(checkout, "show", "-s", "--format=%H %T").decode().split()
    wheel_lineage(checkout, wheel_source_commit, candidate)
    return candidate, tree


def role_runtime_receipt(role: str, *, wheel: str, archive: str, profile: str, requirements: str) -> bytes:
    """The canonical role-runtime receipt: public digests only; grade carries no model profile or requirements."""
    model = (profile, requirements) if role == "rank" else (None, None)
    return canonical_bytes({"artifact_profile_sha256": model[0], "release_wheel_sha256": wheel,
                            "requirements_sha256": model[1], "role": role, "runtime_archive_sha256": archive})


def prior_receipts(old: dict, wheel: str) -> dict[str, bytes]:
    """Both guest receipts for ``wheel``, the prior bundle's archive and model profile, and the derived requirements."""
    code = "w5_projection_role_runtime"
    pins = dict(archive=bare_hex(old["postgres"]["archive_sha256"].removeprefix("sha256:"), code),
                profile=bare_hex(old["model_artifact_profile_sha256"].removeprefix("sha256:"), code),
                requirements=sha(derive_offline_requirements().encode()))
    return {role: role_runtime_receipt(role, wheel=wheel, **pins) for role in GUEST_ROLES}


def _rows(value: object, keys: set) -> bool:
    return type(value) is dict and all(type(row) is dict and set(row) == keys for row in value.values())


def read_prior_successor(raw: bytes, old: dict, old_sha256: str, wheel_source_commit: str) -> PriorPins:
    """Strictly parse a prior-successor record and bind every moved pin to its predecessor in the prior bundle."""
    record = strict_json(raw, maximum_bytes=_MAX_JSON)
    require_match(type(record) is dict and set(record) == SUCCESSOR_FIELDS and canonical_bytes(record) == raw
                  and record["schema"] == SUCCESSOR_SCHEMA and record["predecessor_bundle_sha256"] == old_sha256
                  and type(record["producer_attested_inputs"]) is dict, _SUCCESSOR)
    wheel, receipts, carried = record["release_wheel"], record["role_runtime_receipts"], record["carried_members"]
    require_match(_rows({"wheel": wheel}, {"predecessor_sha256", "sha256", "source_commit"})
                  and wheel["predecessor_sha256"] == old["release_wheel_sha256"]
                  and wheel["source_commit"] == wheel_source_commit, _SUCCESSOR)
    require_match(_rows(receipts, {"predecessor_sha256", "sha256"}) and set(receipts) == set(GUEST_ROLES)
                  and all(receipts[role]["predecessor_sha256"]
                          == old.get("roles", {}).get(role, {}).get("host_runtime_receipt_sha256")
                          for role in GUEST_ROLES), _SUCCESSOR)
    require_match(_rows(carried, {"predecessor_sha256", "sha256", "reason"}) and set(carried) <= set(CARRIED_MEMBERS)
                  and all(row["predecessor_sha256"] == old[name] and type(row["reason"]) is str
                          and row["reason"].strip() for name, row in carried.items()), _SUCCESSOR)
    for row in (wheel, *receipts.values(), *carried.values()):
        require_match(bare_hex(row["sha256"], _SUCCESSOR) != row["predecessor_sha256"], _SUCCESSOR)
    return PriorPins(wheel["sha256"], {name: old[name] for name in CARRIED_MEMBERS}
                     | {name: row["sha256"] for name, row in carried.items()},
                     {role: row["sha256"] for role, row in receipts.items()})


def _prior_pins(given: ProjectionInputs, old: dict, old_sha256: str) -> PriorPins:
    if given.prior_successor_sha256 is None:
        return PriorPins(old["release_wheel_sha256"], {name: old[name] for name in CARRIED_MEMBERS}, None)
    raw = (given.prior / SUCCESSOR_NAME).read_bytes()
    require_match(sha(raw) == bare_hex(given.prior_successor_sha256, _SUCCESSOR), _SUCCESSOR)
    return read_prior_successor(raw, old, old_sha256, given.wheel_source_commit)


def _role_runtime(guest: Path, old: dict, expected: PriorPins) -> None:
    """Each guest receipt is the one derived for the expected wheel and, with a successor, the record's digest."""
    for role, receipt in prior_receipts(old, expected.wheel).items():
        raw = (guest / role / "controls/role-runtime.json").read_bytes()
        require_match(raw == receipt and (expected.receipts is None or sha(raw) == expected.receipts[role]),
                      "w5_projection_role_runtime")


def _capsules(repo: Path, owner: Path, publisher: Path, guest: Path) -> dict:
    """The built capsules' bundle pins; the verifier and bootstrap must be this checkout's own."""
    bootstrap = publisher_bootstrap(repo)
    require_match((owner / "verify-source.py").read_bytes() == owner_verifier(bootstrap)
                  and (publisher / "bootstrap.py").read_bytes() == bootstrap, "w5_projection_capsule_verifier")
    pins = {}
    for name, root, extra in (("owner", owner, "verify-source.py"), ("publisher", publisher, "bootstrap.py")):
        manifest = sha((root / "source-manifest.json").read_bytes())
        verify_emitted((root / extra).read_bytes(), root / "source", root / "source-manifest.json", manifest)
        pins[name] = manifest
    roles = {}
    for role in ("rank", "grade"):
        role_manifest = (guest / role / "controls/role-source-manifest.json").read_bytes()
        verify_source(guest / role / "source", role_manifest, "sha256:" + sha(role_manifest), role)
        roles[role] = {"source_manifest_sha256": sha(role_manifest),
                       "runtime_receipt_sha256": sha((guest / role / "controls/role-runtime.json").read_bytes())}
    member = lambda name: sha((owner / "source/tools" / name).read_bytes())
    return {
        "owner_source_sha256": pins["owner"], "owner_verifier_sha256": sha(owner_verifier(bootstrap)),
        "publisher_source_sha256": pins["publisher"], "publisher_bootstrap_sha256": sha(bootstrap),
        "rank_auxiliary_sha256": sha((guest / "rank/controls/rank-auxiliary.json").read_bytes()), "roles": roles,
    } | {name: member(file) for name, file in CARRIED_FILES.items()} | {
        "approval_pin_source_sha256": member("w5_native_qualification_pin.py"),
        "supervisor_grant_source_sha256": member("w5_native_qualification_preparation.py"),
        "supervisor_startup_sha256": member("w5_native_qualification_startup.py"),
    }


def _no_review(_observation: PublicationObservation) -> QualificationApproval:
    """Projection never reaches runtime review; the grant is bound only to prove its start and scope."""
    raise ValueError("matched_input:w5_projection_review")


def _catalog(cohort: str) -> str:
    return digest_json({"schema": CATALOG_SCHEMA, "cohort": cohort, "scope": PHASE})


def _predecessor(given: ProjectionInputs, scope: QualificationScope, cohorts: tuple) -> tuple[dict, dict, str]:
    """The predecessor result bound to its own projection: same bundle, grant, identity and scope."""
    raw = given.predecessor_result.read_bytes()
    previous, projection = strict_json(raw, maximum_bytes=_MAX_JSON), _json(given.predecessor_projection_evidence)
    require_match(type(previous) is dict and type(projection) is dict
                  and all(type(previous.get(name)) is str for name in ("phase", "candidate", "tree"))
                  and (previous.get("candidate"), previous.get("tree"))
                  == (projection.get("candidate"), projection.get("tree")), "w5_projection_predecessor_source")
    require_match(all(type(previous.get(name)) is int and previous[name] == 0 for name in (
        "residual_cloe_w5_containers", "residual_cloe_networks", "residual_cloe_volumes"))
        and previous.get("sealed_study_executed") is False and previous.get("successor_starts_consumed") == 1,
        "w5_projection_predecessor_residue")
    require_match((previous.get("bundle_sha256"), previous.get("grant_sha256"))
                  == (projection.get("bundle_sha256"), projection.get("draft_grant_sha256"))
                  == (sha((given.predecessor_projection / "bundle.json").read_bytes()),
                      sha((given.predecessor_projection / "grant-review-draft.json").read_bytes())),
                  "w5_projection_predecessor_preparation")
    require_match(previous.get("preparation_identity_sha256") == projection.get("preparation_identity_sha256"),
                  "w5_projection_predecessor_identity")
    require_match(scope.owner_plan_sha256 == projection.get("owner_plan_sha256")
                  and (projection.get("cohort_sha256"), projection.get("catalog_identity"))
                  in {(cohort, _catalog(cohort)) for cohort in cohorts}, "w5_projection_predecessor_scope")
    return previous, projection, sha(raw)


def _database(prior: Path, old: dict) -> tuple[HeldOutDatabasePlan, tuple, str]:
    """The held-out database plan from the prior reviewed create arguments and the exact postgres archive."""
    args = tuple(old["postgres_create_arguments"])
    command = sha(canonical_bytes(args))
    require_match(command == old["postgres_create_sha256"] and "--label" not in args, "w5_projection_postgres_command")
    postgres = old["postgres"]
    with (prior / "postgres.tar").open("rb") as archive:
        require_match("sha256:" + file_digest(archive, "sha256").hexdigest() == postgres["archive_sha256"],
                      "w5_projection_postgres_archive")
        archive.seek(0)
        uid, environment = archive_process_identity(archive, config_sha256=postgres["config"],
                                                    layers=postgres["rootfs"])
    plan = HeldOutDatabasePlan(postgres["config"], PHASE, args, command, environment, DATABASE_PORT, uid,
                               old["child_sdk"]["config"], GUEST_UID, GUEST_GID)
    return plan, args, command


def project_supervisor_inputs(checkout: Path, given: ProjectionInputs) -> dict:
    """Write ``bundle.json``, ``grant-review-draft.json``, ``startup.py``, empty ``approval/`` and ``rank-evidence/``."""
    root = given.run_root
    require_match(isinstance(root, Path) and root.is_absolute() and root.resolve(strict=True) == root
                  and type(given.attempt) is int and given.attempt > 0
                  and all(path.is_relative_to(root) and not path.exists() for path in (given.output, given.evidence)),
                  "w5_projection_inputs")
    require_match(given.failure_point is None or given.failure_point in QUALIFICATION_FAILURE_POINTS,
                  "w5_projection_failure_point")
    measurement = given.expected_measurement_sha256
    require_match(type(given.expected_floor) is bool
                  and (measurement is None or bare_hex(measurement, "w5_projection_expected") == measurement)
                  and not (given.expected_floor and (given.failure_point is not None or measurement is not None))
                  and not (given.failure_point is not None and measurement is not None), "w5_projection_expected")
    candidate, tree = _source(checkout, given.wheel_source_commit)
    prior_raw = (given.prior / "bundle.json").read_bytes()
    require_match(sha(prior_raw) == bare_hex(given.prior_bundle_sha256, "w5_projection_prior_bundle"),
                  "w5_projection_prior_bundle")
    old = strict_json(prior_raw, maximum_bytes=_MAX_JSON)
    require_match(old["sealed_inputs_opened"] is False and old["mode"] == "synthetic"
                  and old["native_platform"] == "linux/arm64", "w5_projection_prior_bundle")
    cohorts = tuple(digest_json(asdict(make())) for make in (native_qualification_commitment,
                                                             floor_qualification_commitment))
    cohort = cohorts[1] if given.expected_floor else cohorts[0]
    catalog = _catalog(cohort)
    plan, args, command = _database(given.prior, old)
    scope = QualificationScope((candidate, tree), digest_json(asdict(plan)), cohort, catalog)
    expected = _prior_pins(given, old, sha(prior_raw))
    wheel = given.prior / WHEEL
    require_match(sha(wheel.read_bytes()) == expected.wheel, "w5_projection_wheel")
    pins = _capsules(checkout, given.owner, given.publisher, given.guest)
    require_match(all(pins[name] == expected.carried[name] for name in CARRIED_MEMBERS),
                  "w5_projection_carried_member")
    _role_runtime(given.guest, old, expected)
    previous, projection, terminal = _predecessor(given, scope, cohorts)
    bundle = {name: old[name] for name in REUSED} | pins | {
        "attempt_id": PHASE, "mode": MODE, "cohort_sha256": cohort, "candidate_commit": candidate,
        "candidate_tree": tree, "release_wheel_sha256": expected.wheel,
        "postgres_create_arguments": args, "postgres_create_sha256": command,
        "preparation_identity_sha256": digest_json({"attempt": given.attempt, "predecessor_terminal": "sha256:"
                                                    + terminal, "source": [candidate, tree]}),
    }
    if given.failure_point is not None:
        # Covered by the bundle digest the preparation grant approves, so only a reviewed bundle can carry it.
        bundle["qualification_failure_point"] = given.failure_point
    expected_fields = ({"qualification_expected_floor": True} if given.expected_floor else {}) | (
        {} if measurement is None else {"expected_measurement_sha256": measurement})
    bundle |= expected_fields
    require_match(bundle["preparation_identity_sha256"] != projection["preparation_identity_sha256"],
                  "w5_projection_identity_reused")
    bundle_raw = canonical_bytes(bundle)
    grant_raw = canonical_bytes({"schema": GRANT_SCHEMA, "phase": PHASE, "mode": MODE,
                                 "bundle_sha256": "sha256:" + sha(bundle_raw),
                                 "scope_sha256": digest_json(asdict(scope)), "preparation_starts": STARTS})
    control = bind_preparation_grant(grant_raw, expected_grant_sha256="sha256:" + sha(grant_raw),
                                     expected_bundle_sha256=sha(bundle_raw), approve_runtime=_no_review)
    require_match(control.verify_start(sha(bundle_raw)) and control.confirm_preparation(scope), "w5_projection_grant")
    spent = [projection] + [_json(path) for path in given.spent_projection_evidence]
    require_match(sha(bundle_raw) not in {row["bundle_sha256"] for row in spent}, "w5_projection_bundle_reused")
    require_match(sha(grant_raw) not in {row["draft_grant_sha256"] for row in spent}, "w5_projection_grant_reused")
    startup = (given.owner / "source/tools/w5_native_qualification_startup.py").read_bytes()
    require_match(sha(startup) == bundle["supervisor_startup_sha256"], "w5_projection_startup")
    target = given.output
    target.mkdir(mode=0o700)
    (target / "approval").mkdir(mode=0o700)
    (target / RANK_EVIDENCE).mkdir(mode=0o700)
    relative = target.relative_to(root).as_posix()
    for name, raw in (("bundle.json", bundle_raw), ("grant-review-draft.json", grant_raw), ("startup.py", startup)):
        put(root, f"{relative}/{name}", raw)
    inputs = {"bundle": target / "bundle.json", "grant": target / "grant-review-draft.json",
              "approval": target / "approval", RANK_EVIDENCE: target / RANK_EVIDENCE, "startup": target / "startup.py", "sdk": given.prior / "sdk.tar",
              "postgres": given.prior / "postgres.tar", "wheel": wheel, "owner": given.owner,
              "publisher": given.publisher, "guest": given.guest, "worker": given.prior / "worker",
              "artifacts": given.prior / "artifacts"}
    create = render_qualification_supervisor(root=root, inputs=inputs, image=bundle["supervisor_image"],
                                             bundle_sha256=sha(bundle_raw), grant_sha256=sha(grant_raw),
                                             name="cloe-w5-supervisor-" + "a" * 32)
    successor = ({} if given.prior_successor_sha256 is None
                 else {"prior_successor_sha256": given.prior_successor_sha256})
    evidence = enc({
        "candidate": candidate, "tree": tree, "bundle_sha256": sha(bundle_raw), "draft_grant_sha256": sha(grant_raw),
        "owner_plan_sha256": scope.owner_plan_sha256, "catalog_identity": scope.catalog_identity,
        "cohort_sha256": cohort, "rendered_mount_count": create.count("--mount"),
        "preparation_identity_sha256": bundle["preparation_identity_sha256"], "predecessor_terminal_sha256": terminal,
        "predecessor_phase": previous["phase"], "predecessor_candidate": [previous["candidate"], previous["tree"]],
        "review_draft": True, "native_start": False, "sealed_inputs_opened": False,
    } | ({} if given.failure_point is None else {"qualification_failure_point": given.failure_point})
      | expected_fields | successor)
    put(root, given.evidence.relative_to(root).as_posix(), evidence)
    new, before = strict_json(bundle_raw, maximum_bytes=_MAX_JSON), _json(given.predecessor_projection / "bundle.json")
    return {"bundle_sha256": sha(bundle_raw), "draft_grant_sha256": sha(grant_raw), "evidence_sha256": sha(evidence),
            "preparation_identity_sha256": bundle["preparation_identity_sha256"], "candidate": [candidate, tree],
            "fields_changed_from_predecessor": sorted(name for name in set(new) | set(before)
                                                      if new.get(name) != before.get(name))} | successor
