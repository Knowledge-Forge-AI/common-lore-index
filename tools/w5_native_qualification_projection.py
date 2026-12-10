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
"""

from dataclasses import asdict, dataclass
from hashlib import file_digest
from pathlib import Path
from runpy import run_path

from retrieval_supplement_primitives import canonical_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_generated_inner_rehearsal import GUEST_GID, GUEST_UID
from w5_generated_supervisor_envelope import render_qualification_supervisor
from w5_heldout_native_owner import HeldOutDatabasePlan
from w5_heldout_qualification_owner import QUALIFICATION_FAILURE_POINTS
from w5_native_qualification_attempt import enc, git, put
from w5_native_qualification_authority import native_qualification_commitment
from w5_native_qualification_capsules import owner_verifier, publisher_bootstrap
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
CARRIED_MEMBERS = ("model_bootstrap_sha256", "ownership_probe_sha256", "role_bootstrap_sha256")
STARTS = {"supervisor": 1, "database": 1, "publisher": 1, "rank": 0, "model": 0, "grade": 0}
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


def _json(path: Path):
    return strict_json(path.read_bytes(), maximum_bytes=_MAX_JSON)


def _source(checkout: Path, wheel_source_commit: str) -> tuple[str, str]:
    """A clean candidate whose packaged source has not changed since the wheel's commit."""
    require_match(not git(checkout, "status", "--porcelain"), "w5_projection_source_dirty")
    candidate, tree = git(checkout, "show", "-s", "--format=%H %T").decode().split()
    git(checkout, "merge-base", "--is-ancestor", wheel_source_commit, candidate)
    require_match(not git(checkout, "diff", "--name-only", wheel_source_commit, candidate, "--", "src/main",
                          "pyproject.toml"), "w5_projection_wheel_source")
    return candidate, tree


def _capsules(repo: Path, owner: Path, publisher: Path, guest: Path) -> dict:
    """The built capsules' bundle pins; the verifier and bootstrap must be this checkout's own."""
    bootstrap = publisher_bootstrap(repo)
    require_match((owner / "verify-source.py").read_bytes() == owner_verifier(bootstrap)
                  and (publisher / "bootstrap.py").read_bytes() == bootstrap, "w5_projection_capsule_verifier")
    pins = {}
    for name, root, extra in (("owner", owner, "verify-source.py"), ("publisher", publisher, "bootstrap.py")):
        manifest = sha((root / "source-manifest.json").read_bytes())
        run_path(str(root / extra), run_name="w5_projection_verifier")["verify_publisher_source"](
            root / "source", root / "source-manifest.json", manifest)
        pins[name] = manifest
    roles = {}
    for role in ("rank", "grade"):
        role_manifest = (guest / role / "controls/role-source-manifest.json").read_bytes()
        verify_source(guest / role / "source", role_manifest, "sha256:" + sha(role_manifest), role)
        roles[role] = {"source_manifest_sha256": sha(role_manifest),
                       "runtime_receipt_sha256": sha((guest / role / "controls/role-runtime.json").read_bytes())}
    member = lambda name: sha((owner / "source/tools" / name).read_bytes())  # noqa: E731
    return {
        "owner_source_sha256": pins["owner"], "owner_verifier_sha256": sha(owner_verifier(bootstrap)),
        "publisher_source_sha256": pins["publisher"], "publisher_bootstrap_sha256": sha(bootstrap),
        "rank_auxiliary_sha256": sha((guest / "rank/controls/rank-auxiliary.json").read_bytes()), "roles": roles,
        "model_bootstrap_sha256": member("w5_model_worker_preimport.py"),
        "ownership_probe_sha256": member("w5_generated_guest_ownership_probe.py"),
        "role_bootstrap_sha256": member("w5_role_source_bootstrap.py"),
        "approval_pin_source_sha256": member("w5_native_qualification_pin.py"),
        "supervisor_grant_source_sha256": member("w5_native_qualification_preparation.py"),
        "supervisor_startup_sha256": member("w5_native_qualification_startup.py"),
    }


def _no_review(_observation: PublicationObservation) -> QualificationApproval:
    """Projection never reaches runtime review; the grant is bound only to prove its start and scope."""
    raise ValueError("matched_input:w5_projection_review")


def _predecessor(given: ProjectionInputs, scope: QualificationScope, cohort: str) -> tuple[dict, dict, str]:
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
    require_match((scope.owner_plan_sha256, scope.catalog_identity, cohort) == (
        projection.get("owner_plan_sha256"), projection.get("catalog_identity"), projection.get("cohort_sha256")),
        "w5_projection_predecessor_scope")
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
    """Write ``bundle.json``, ``grant-review-draft.json``, ``startup.py`` and an empty ``approval/``, then evidence."""
    root = given.run_root
    require_match(isinstance(root, Path) and root.is_absolute() and root.resolve(strict=True) == root
                  and type(given.attempt) is int and given.attempt > 0
                  and all(path.is_relative_to(root) and not path.exists() for path in (given.output, given.evidence)),
                  "w5_projection_inputs")
    require_match(given.failure_point is None or given.failure_point in QUALIFICATION_FAILURE_POINTS,
                  "w5_projection_failure_point")
    candidate, tree = _source(checkout, given.wheel_source_commit)
    prior_raw = (given.prior / "bundle.json").read_bytes()
    require_match(sha(prior_raw) == bare_hex(given.prior_bundle_sha256, "w5_projection_prior_bundle"),
                  "w5_projection_prior_bundle")
    old = strict_json(prior_raw, maximum_bytes=_MAX_JSON)
    require_match(old["sealed_inputs_opened"] is False and old["mode"] == "synthetic"
                  and old["native_platform"] == "linux/arm64", "w5_projection_prior_bundle")
    cohort = digest_json(asdict(native_qualification_commitment()))
    catalog = digest_json({"schema": CATALOG_SCHEMA, "cohort": cohort, "scope": PHASE})
    plan, args, command = _database(given.prior, old)
    scope = QualificationScope((candidate, tree), digest_json(asdict(plan)), cohort, catalog)
    wheel = given.prior / WHEEL
    require_match(sha(wheel.read_bytes()) == old["release_wheel_sha256"], "w5_projection_wheel")
    pins = _capsules(checkout, given.owner, given.publisher, given.guest)
    require_match(all(pins[name] == old[name] for name in CARRIED_MEMBERS), "w5_projection_carried_member")
    previous, projection, terminal = _predecessor(given, scope, cohort)
    bundle = {name: old[name] for name in REUSED} | pins | {
        "attempt_id": PHASE, "mode": MODE, "cohort_sha256": cohort, "candidate_commit": candidate,
        "candidate_tree": tree, "release_wheel_sha256": old["release_wheel_sha256"],
        "postgres_create_arguments": args, "postgres_create_sha256": command,
        "preparation_identity_sha256": digest_json({"attempt": given.attempt, "predecessor_terminal": "sha256:"
                                                    + terminal, "source": [candidate, tree]}),
    }
    if given.failure_point is not None:
        # Covered by the bundle digest the preparation grant approves, so only a reviewed bundle can carry it.
        bundle["qualification_failure_point"] = given.failure_point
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
    relative = target.relative_to(root).as_posix()
    for name, raw in (("bundle.json", bundle_raw), ("grant-review-draft.json", grant_raw), ("startup.py", startup)):
        put(root, f"{relative}/{name}", raw)
    inputs = {"bundle": target / "bundle.json", "grant": target / "grant-review-draft.json",
              "approval": target / "approval", "startup": target / "startup.py", "sdk": given.prior / "sdk.tar",
              "postgres": given.prior / "postgres.tar", "wheel": wheel, "owner": given.owner,
              "publisher": given.publisher, "guest": given.guest, "worker": given.prior / "worker",
              "artifacts": given.prior / "artifacts"}
    create = render_qualification_supervisor(root=root, inputs=inputs, image=bundle["supervisor_image"],
                                             bundle_sha256=sha(bundle_raw), grant_sha256=sha(grant_raw),
                                             name="cloe-w5-supervisor-" + "a" * 32)
    evidence = enc({
        "candidate": candidate, "tree": tree, "bundle_sha256": sha(bundle_raw), "draft_grant_sha256": sha(grant_raw),
        "owner_plan_sha256": scope.owner_plan_sha256, "catalog_identity": scope.catalog_identity,
        "cohort_sha256": cohort, "rendered_mount_count": create.count("--mount"),
        "preparation_identity_sha256": bundle["preparation_identity_sha256"], "predecessor_terminal_sha256": terminal,
        "predecessor_phase": previous["phase"], "predecessor_candidate": [previous["candidate"], previous["tree"]],
        "review_draft": True, "native_start": False, "sealed_inputs_opened": False,
    } | ({} if given.failure_point is None else {"qualification_failure_point": given.failure_point}))
    put(root, given.evidence.relative_to(root).as_posix(), evidence)
    new, before = strict_json(bundle_raw, maximum_bytes=_MAX_JSON), _json(given.predecessor_projection / "bundle.json")
    return {"bundle_sha256": sha(bundle_raw), "draft_grant_sha256": sha(grant_raw), "evidence_sha256": sha(evidence),
            "preparation_identity_sha256": bundle["preparation_identity_sha256"], "candidate": [candidate, tree],
            "fields_changed_from_predecessor": sorted(name for name in set(new) | set(before)
                                                      if new.get(name) != before.get(name))}
