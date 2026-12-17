"""Run one separately approved successor W5 native qualification supervisor with a private operator mailbox.

Adopted from the NATIVE7 (v11) handoff runner that passed on b1b116f9. The reviewed call order, preflight,
start reservation, refusal and terminal recording are unchanged. Per-attempt constants (phase, predecessor
binding, mailbox, projection paths) come from one reviewed attempt binding (w5_native_qualification_attempt),
whose digest the exact review must name. Host modules are the in-tree tools/ modules of this checkout; every
loaded repository module must equal its HEAD blob and be compiled from source. Former asserts are require_host
checks that raise ValueError (never RuntimeError, which the supervisor owner treats as a refusal path); the
reviewed preflight and the optimized-Python guard keep their RuntimeError. Nothing depends on assert.

A documented supervisor refusal after any stage is recorded as a clean exit-2 refusal
(evidence/<PHASE>-REFUSAL.json), and this runner then exits 2. A bundle declaring ``qualification_failure_point``
(which the exact review must name as reviewed) may only end with the failure terminal for that point after exactly
the stages before it were approved; that is recorded as evidence/<PHASE>-FAILURE-QUALIFIED.json and never as a
TERMINAL. A TERMINAL is written only with no declared point and all five stages approved.

The successor boundary (``w5_native_qualification_successor_boundary``) accepts exactly one reviewed predecessor kind
from the binding. A refused predecessor keeps the NATIVE7 checks. A passed predecessor (a requalification after
source changes) must be a closed passed result whose runner-written terminal receipt is hash-bound by name and
digest, with cleanup verified, all five stages approved, zero residue, no sealed study, one consumed start, and a
successor candidate and tree that each differ.
Its runner-written private start intent, named by the binding and pinned by the exact review, must attest the
result's candidate, tree, bundle, grant, exact review and preparation identity. A binding may name the published
commit carrying the predecessor's tree after an approved identity rewrite; the exact review must name the same one,
and the ancestry check uses it only after ``predecessor_ancestor`` proves the equivalence.

A failure-qualified predecessor (CLOE-RC010-W5-FAILPOINT-TERMINAL1) is a closed failure-point result: its own
field set (it can never pass as a passed or refused record), its runner-written FAILURE-QUALIFIED record hash-bound
by name and digest, cleanup verified, exactly the stages before its failure point, zero residue, no sealed study,
one consumed start, the same start-intent check as a passed predecessor, and a successor candidate and tree that each
differ. Nothing that requires a passed predecessor accepts it.

Every loaded repository module must also be in the reviewed host import census (pinned here as a host source) at
its pinned digest; the check runs before the supervisor starts and again before any result record is written.

W5REC-R3a (W5 recovery spec section 3.3): the projection's empty private ``rank-evidence/`` is the outer envelope's
one writable bind. Its identity is pinned before the start; after the outer container is gone and the loaded sources
are re-checked, only its persisted copies are re-read under the exact member census and their manifest digest is
printed. A TERMINAL requires the persisted journal; a refusal or a qualified failure verifies any copies present.

W5REC-R7 (W5 recovery spec sections 8.3 and 9 item 11): a bundle may declare ``qualification_expected_floor`` (the
generated below-floor cohort) or ``expected_measurement_sha256`` (carried into the approved rank plan); the review
must name both values as the projection evidence does. A run whose final frame carries a rank-terminal witness is
accepted only after teardown, on the persisted copies, through ``accept_rank_terminal`` with the approved rank plan
(the rank frame's ``launch_sha256``) and the projection's commitment digest. Only an expected floor accepted as
``inconclusive_floor`` with exactly ``F5_multi_entry_file`` after exactly publication, activation, rank and model
writes evidence/<PHASE>-FLOOR-QUALIFIED.json (``w5_native_qualification_floor``); anything else prints the
digest-only observation and refuses with ``w5_qualification_host_rank_terminal``. An expected floor never writes a
TERMINAL.
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("generated qualification requires non-optimized Python")

import argparse
import json
import os
from pathlib import Path
import shutil
from time import monotonic, sleep
from uuid import uuid4

from retrieval_body_study_files import publish_pinned_root_member, read_member, read_pinned_root
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json
from w5_generated_outer_engine import bind_qualification_outer_engine
from w5_generated_supervisor_lifecycle import TERMINAL
from w5_heldout_authority_channel import private_authority_backing
from w5_native_qualification_attempt import (
    FAILURE_STAGES, HOST_CLOSURE, STAGES, enc, failure_qualified_record, git, intent_record, load,
    predecessor_ancestor, protect, put, read_attempt_binding, read_host_closure, require_host, sha,
    verify_loaded_sources,
)
from w5_native_qualification_host_replies import (
    ReviewedPublication, publish_publication_reply, publish_stage_reply,
)
from w5_native_qualification_live_stages import bind_host_stage_driver
from w5_native_qualification_floor import write_floor_qualified
from w5_native_qualification_stage_frames import SUPERVISOR_FAILURE_TERMINAL, SUPERVISOR_RANK_TERMINAL
from w5_native_qualification_successor_boundary import verify_successor_boundary
from w5_native_qualification_supervisor import REFUSAL_RESULT, run_owned_qualification_supervisor
from w5_rank_evidence_custody import describe_rank_evidence, read_rank_evidence

SOURCE = Path(__file__).resolve().parents[1]
RUNNER = "tools/run_w5_generated_qualification.py"
HOST_SOURCES = frozenset({
    RUNNER, "tools/w5_native_qualification_attempt.py", "tools/w5_generated_outer_engine.py",
    "tools/w5_generated_supervisor_envelope.py", "tools/w5_generated_supervisor_lifecycle.py",
    "tools/w5_native_qualification_host_replies.py", "tools/w5_native_qualification_supervisor.py",
    "tools/w5_native_qualification_stage_frames.py", "tools/w5_native_qualification_observation.py",
    "tools/w5_native_qualification_pin.py", "tools/w5_native_qualification_live_stages.py", HOST_CLOSURE,
    "tools/w5_native_qualification_successor_boundary.py", "tools/w5_native_qualification_host_custody.py",
    "tools/w5_native_qualification_floor.py",
})
WHEEL = "common_lore_index-0.1.0-py3-none-any.whl"
FORBIDDEN_DIRECTORY_NAMES = frozenset({".claude", ".serena", ".cc-writes"})
# Reviewed bundle fields beyond the failure point (W5REC-R7): absent in both the projection and the review, or equal.
EXPECTED_FIELDS = ("qualification_expected_floor", "expected_measurement_sha256")
PREFLIGHT_ROOTS = ("bundle_dir", "owner", "publisher", "guest", "worker", "artifacts", "approval", "rank-evidence")


def wait_for_reply(directory, identity, name, deadline, check_live):
    """Wait for one explicitly committed artifact under an exact private mailbox."""
    next_check = 0.0
    while (now := monotonic()) < deadline:
        if now >= next_check:
            check_live()
            next_check = now + 1
        require_host(private_authority_backing(directory).identity == identity, "mailbox_identity")
        if (directory / name).exists() or (directory / name).is_symlink():
            candidate = read_member(directory, name, max_bytes=4096)
            with read_pinned_root(directory, expected_identity=identity) as read:
                raw = read(name, max_bytes=4096, expected_sha256=digest_bytes(candidate))
            check_live()
            return strict_json(raw, maximum_bytes=4096)
        sleep(0.1)
    raise TimeoutError("generated qualification operator reply did not arrive")


def input_roots(binding):
    """The exact supervisor inputs; directory roots are the ones the preflight walks."""
    projection, prior = binding.projection, binding.inputs["prior"]
    return {
        "bundle": projection / "bundle.json", "grant": projection / "grant-review-draft.json",
        "startup": projection / "startup.py", "approval": projection / "approval",
        "rank-evidence": projection / "rank-evidence",
        "owner": binding.inputs["owner"], "publisher": binding.inputs["publisher"],
        "guest": binding.inputs["guest"], "worker": prior / "worker",
        "artifacts": prior / "artifacts", "sdk": prior / "sdk.tar", "postgres": prior / "postgres.tar",
        "wheel": prior / WHEEL,
    }


def preflight_input_roots(inputs, run_root):
    """Refuse before reservation if harness/tool litter sits in any input root or approval is non-empty."""
    roots = {"bundle_dir": inputs["bundle"].parent} | {name: inputs[name] for name in PREFLIGHT_ROOTS if name != "bundle_dir"}
    def fail(error):
        raise error
    findings: list[str] = []
    walked: dict[str, int] = {}
    for label, root in roots.items():
        if root.is_symlink() or not root.is_dir():
            raise RuntimeError(f"w5_preflight_input_root_not_directory:{label}")
        count = 0
        for parent, directories, files in os.walk(root, onerror=fail, followlinks=False):
            count += len(directories) + len(files)
            findings.extend(str(Path(parent, name).relative_to(run_root)) for name in directories if name in FORBIDDEN_DIRECTORY_NAMES)
        walked[label] = count
    if findings:
        raise RuntimeError("w5_preflight_forbidden_directory:" + ",".join(sorted(findings)))
    if any(inputs["approval"].iterdir()):
        raise RuntimeError("w5_preflight_approval_not_empty")
    if any(inputs["rank-evidence"].iterdir()):
        raise RuntimeError("w5_preflight_rank_evidence_not_empty")
    return {"roots": {label: str(root.relative_to(run_root)) for label, root in roots.items()}, "entries": walked,
            "forbidden_directories": [], "approval_empty": True, "rank_evidence_empty": True}


def read_persisted_rank_evidence(root, identity, terminal):
    """After the outer container is gone: a passed terminal needs the persisted journal; others verify any copy."""
    evidence = read_rank_evidence(root, expected_identity=identity)
    if terminal.get("schema") == TERMINAL:
        require_host(evidence is not None and evidence.journal_sha256 is not None
                     and evidence.terminal_sha256 is not None, "rank_evidence_journal")
    print(json.dumps({"rank_evidence": None if evidence is None else evidence.manifest_sha256}), flush=True)
    return evidence


def write_result(run_root, phase, terminal, *, failure_point, approved):
    """Record exactly one result: a clean refusal, a qualified failure at the declared point, or a passed terminal."""
    if terminal.get("schema") == REFUSAL_RESULT:
        put(run_root, f"evidence/{phase}-REFUSAL.json", enc(terminal | {"generated_only": True}))
        print(json.dumps({"refusal": terminal["reason"], "exit_status": terminal["exit_status"]}), flush=True)
        raise SystemExit(2)
    if failure_point is not None:
        require_host(terminal.get("schema") == SUPERVISOR_FAILURE_TERMINAL
                     and terminal.get("failure_point") == failure_point and failure_point in FAILURE_STAGES
                     and approved == list(FAILURE_STAGES[failure_point]), "failure_terminal")
        put(run_root, f"evidence/{phase}-FAILURE-QUALIFIED.json", failure_qualified_record(terminal, approved))
        print(json.dumps({"failure_qualified": failure_point, "stages_approved": approved}), flush=True)
        return
    # A TERMINAL receipt therefore implies all five approvals for the start the INTENT attests.
    require_host(terminal.get("schema") == TERMINAL and approved == list(STAGES), "terminal_stages")
    put(run_root, f"evidence/{phase}-TERMINAL.json", enc(terminal | {"cleanup_verified":True,"generated_only":True}))


def host_module_file(relative, modules=None):
    """The loaded module for one host source; the runner may be __main__ but never also imported by name."""
    modules = sys.modules if modules is None else modules
    if not relative.endswith(".py"):
        return SOURCE / relative
    stem = Path(relative).stem
    main = modules.get("__main__")
    if relative == RUNNER and getattr(main, "__file__", None) == str(SOURCE / RUNNER):
        require_host(stem not in modules, "host_runner_imported_twice")
        return Path(main.__file__)
    module = modules.get(stem)
    require_host(module is not None and type(getattr(module, "__file__", None)) is str, "host_module_missing:" + stem)
    return Path(module.__file__)


def verify_host_sources(host):
    """The reviewed in-tree host set: exact pins, HEAD blobs, loaded origins, then every loaded source."""
    require_host(type(host) is dict and set(host) == HOST_SOURCES, "host_source_census")
    for name, pin in sorted(host.items()):
        require_host(sha((SOURCE / name).read_bytes()) == pin, "host_source_digest:" + name)
        require_host(sha(git(SOURCE, "show", "HEAD:" + name)) == pin, "host_source_head:" + name)
        require_host(host_module_file(name) == SOURCE / name, "host_module_origin:" + name)
    pins = read_host_closure(SOURCE)
    verify_loaded_sources(SOURCE, pins=pins)
    return pins


def main(argv=None):
    if not __debug__ or sys.flags.optimize:
        raise RuntimeError("generated qualification requires non-optimized Python")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding", required=True, type=Path)
    parser.add_argument("--binding-sha256", required=True)
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--review-sha256", required=True)
    parser.add_argument("--mailbox", required=True, type=Path)
    args = parser.parse_args(argv)
    binding = read_attempt_binding(args.binding, args.binding_sha256)
    R, PHASE = binding.run_root, binding.phase
    protect(binding, SOURCE)
    require_host(args.review.resolve(strict=True) == args.review and args.review.is_relative_to(R / "private"),
                 "review_path")
    review_owner = private_authority_backing(args.review.parent)
    with read_pinned_root(args.review.parent, expected_identity=review_owner.identity) as read:
        result = read(args.review.name, max_bytes=16384, expected_sha256="sha256:" + args.review_sha256)
    require_host(sha(result) == args.review_sha256, "review_digest")
    reviewed = strict_json(result, maximum_bytes=16384)
    require_host(type(reviewed) is dict and reviewed.get("attempt_binding_sha256") == binding.sha256,
                 "review_binding")
    projection = load(binding.projection_evidence)
    require_host(reviewed["verdict"] == "pass" and reviewed["bundle_sha256"] == projection["bundle_sha256"],
                 "review_bundle")
    require_host(reviewed["grant_sha256"] == projection["draft_grant_sha256"], "review_grant")
    prior_terminal = binding.predecessor.terminal
    require_host(reviewed["predecessor_terminal_sha256"] == projection["predecessor_terminal_sha256"]
                 == sha(prior_terminal.read_bytes()), "review_predecessor_terminal")
    require_host(reviewed["preparation_identity_sha256"] == projection["preparation_identity_sha256"],
                 "review_preparation_identity")
    prior_intent = binding.predecessor.intent
    intent = None if prior_intent is None else (prior_intent.relative_to(R).as_posix(), prior_intent.read_bytes())
    require_host("predecessor_intent_sha256" in reviewed and reviewed["predecessor_intent_sha256"]
                 == (None if intent is None else sha(intent[1])), "review_predecessor_intent")
    require_host(reviewed.get("predecessor_published_commit") == binding.predecessor.published_commit,
                 "review_predecessor_published")
    require_host("qualification_failure_point" in reviewed and reviewed["qualification_failure_point"]
                 == projection.get("qualification_failure_point"), "review_failure_point")
    require_host(reviewed.get("qualification_expected_floor") == projection.get("qualification_expected_floor")
                 and reviewed.get("expected_measurement_sha256") == projection.get("expected_measurement_sha256"),
                 "review_expected")
    predecessor_root, receipt = binding.predecessor.projection, binding.predecessor.terminal_receipt
    verify_successor_boundary(
        reviewed, projection, load(prior_terminal),
        sha((predecessor_root / "bundle.json").read_bytes()),
        sha((predecessor_root / "grant-review-draft.json").read_bytes()),
        expected=binding.predecessor,
        terminal_receipt=None if receipt is None else (receipt.relative_to(R).as_posix(), receipt.read_bytes()),
        intent=intent,
    )
    host = reviewed["host_source_sha256s"]
    pins = verify_host_sources(host)
    require_host(args.mailbox == binding.mailbox, "mailbox_binding")
    require_host(args.mailbox.resolve(strict=True) == args.mailbox, "mailbox_path")
    mailbox = private_authority_backing(args.mailbox)
    require_host(not any(args.mailbox.iterdir()), "mailbox_not_empty")
    head, tree = git(SOURCE, "show", "-s", "--format=%H %T").decode().split()
    require_host((projection["candidate"], projection["tree"]) == (head, tree), "candidate_source")
    git(SOURCE, "merge-base", "--is-ancestor", predecessor_ancestor(SOURCE, binding.predecessor, head), head)
    inputs = input_roots(binding)
    require_host(not any(inputs["approval"].iterdir()), "approval_not_empty")
    evidence_identity = private_authority_backing(inputs["rank-evidence"]).identity
    require_host(not any(inputs["rank-evidence"].iterdir()), "rank_evidence_not_empty")
    print(json.dumps({"preflight": preflight_input_roots(inputs, R)}, sort_keys=True), flush=True)
    bundle_sha, grant_sha = projection["bundle_sha256"], projection["draft_grant_sha256"]
    require_host(sha(inputs["bundle"].read_bytes()) == bundle_sha and sha(inputs["grant"].read_bytes()) == grant_sha,
                 "input_bundle_grant")
    bundle = load(inputs["bundle"])
    require_host(bundle["preparation_identity_sha256"] == projection["preparation_identity_sha256"],
                 "input_preparation_identity")
    failure_point = bundle.get("qualification_failure_point")
    require_host(failure_point == projection.get("qualification_failure_point"), "input_failure_point")
    require_host(all(bundle.get(name) == projection.get(name) for name in EXPECTED_FIELDS), "input_expected")
    expected_floor = bundle.get("qualification_expected_floor")
    for path, pin in ((inputs["startup"], bundle["supervisor_startup_sha256"]),
                      (inputs["owner"] / "source-manifest.json", bundle["owner_source_sha256"]),
                      (inputs["publisher"] / "source-manifest.json", bundle["publisher_source_sha256"]),
                      (inputs["wheel"], bundle["release_wheel_sha256"])):
        require_host(sha(path.read_bytes()) == pin, "input_digest:" + path.name)
    for role, role_pins in bundle["roles"].items():
        require_host(sha((inputs["guest"] / role / "controls/role-source-manifest.json").read_bytes())
                     == role_pins["source_manifest_sha256"], "input_role_source:" + role)
        require_host(sha((inputs["guest"] / role / "controls/role-runtime.json").read_bytes())
                     == role_pins["runtime_receipt_sha256"], "input_role_runtime:" + role)
    require_host(sha((inputs["guest"] / "rank/controls/rank-auxiliary.json").read_bytes())
                 == bundle["rank_auxiliary_sha256"], "input_rank_auxiliary")
    def reserve(bundle_pin, grant_pin, arguments):
        require_host((bundle_pin, grant_pin) == (bundle_sha, grant_sha), "reservation_pins")
        put(R, f"private/{PHASE}-INTENT.json", intent_record(
            candidate=head, tree=tree, bundle_sha256=bundle_pin, grant_sha256=grant_pin,
            review_sha256=args.review_sha256, command_sha256=sha(enc(arguments)),
            preparation_identity_sha256=bundle["preparation_identity_sha256"],
        ))
        return True

    def request(stage, observation):
        name = f"{stage}-observation.json"
        raw = canonical_bytes(observation)
        publish_pinned_root_member(args.mailbox, name, raw, expected_identity=mailbox.identity)
        print(json.dumps({"stage": stage, "observation_sha256": digest_bytes(raw)}), flush=True)
        return digest_bytes(raw)

    approved: list[str] = []
    rank_frame: dict[str, str] = {}

    def approve_publication(observation, deadline, check_live):
        expected = request("publication", observation)
        chosen = wait_for_reply(args.mailbox, mailbox.identity, "publication-selection.json", deadline, check_live)
        require_host(chosen["observation_sha256"] == expected, "publication_selection")
        with read_pinned_root(args.mailbox, expected_identity=mailbox.identity) as read:
            selected = ReviewedPublication(
                read("runtime-envelope.json", max_bytes=8192, expected_sha256=chosen["runtime_envelope_sha256"]),
                read("review-receipt.json", max_bytes=8192, expected_sha256=chosen["review_receipt_sha256"]),
                read("review-result.txt", max_bytes=65536, expected_sha256=chosen["review_result_sha256"]),
                read("activation-template.json", max_bytes=4096, expected_sha256=chosen["activation_template_sha256"]),
            )
        pin = publish_publication_reply(inputs["approval"], observation, selected, source=(head,tree),
                                        owner_plan=projection["owner_plan_sha256"], cohort=projection["cohort_sha256"])
        approved.append("publication")
        return pin

    def approve_stage(stage, observation, deadline, check_live):
        expected = request(stage, observation)
        selected = wait_for_reply(args.mailbox, mailbox.identity, f"{stage}-selection.json", deadline, check_live)
        require_host(selected.get("request_sha256") == expected, "stage_selection")
        pin = publish_stage_reply(inputs["approval"], stage, observation, review=canonical_bytes(selected))
        if stage == "rank":
            # The approved rank plan and its frame digest bind any later rank-terminal witness (W5REC-R7).
            rank_frame.update(plan=observation["observed"]["launch_sha256"], frame=expected)
        approved.append(stage)
        return pin

    docker = shutil.which("docker")
    if docker is None:
        raise ValueError("matched_input:w5_qualification_host_docker_executable")
    engine = bind_qualification_outer_engine(Path(docker))
    try:
        preflight_input_roots(inputs, R)
        verify_loaded_sources(SOURCE, pins=pins)
        terminal = run_owned_qualification_supervisor(
            engine=engine, root=R, inputs=inputs, image=bundle["supervisor_image"], bundle_sha256=bundle_sha,
            grant_sha256=grant_sha, name="cloe-w5-supervisor-" + uuid4().hex,
            reserve_start=reserve, timeout=1200, source=(head,tree),
            owner_plan=projection["owner_plan_sha256"], cohort=projection["cohort_sha256"],
            approve=approve_publication, finish=bind_host_stage_driver(
                bundle_sha256=bundle_sha, grant_sha256=grant_sha, approve=approve_stage, failure_point=failure_point,
            ), failure_point=failure_point,
        )
    except Exception as error:
        # Section 3.3: G re-reads the persisted copies on every exit; a raised run only describes them.
        error.add_note(describe_rank_evidence(inputs["rank-evidence"], expected_identity=evidence_identity))
        raise
    finally:
        protect(binding, SOURCE)
    verify_loaded_sources(SOURCE, pins=pins)
    read_persisted_rank_evidence(inputs["rank-evidence"], evidence_identity, terminal)
    if terminal.get("schema") == SUPERVISOR_RANK_TERMINAL:
        write_floor_qualified(R, PHASE, terminal, bundle_sha256=bundle_sha, approved=approved,
                              expected_floor=expected_floor, rank_plan_sha256=rank_frame.get("plan"),
                              rank_observation_sha256=rank_frame.get("frame"), evidence_root=inputs["rank-evidence"],
                              evidence_identity=evidence_identity, commitment_sha256=projection["cohort_sha256"])
        return
    require_host(expected_floor is None or terminal.get("schema") != TERMINAL, "floor_terminal")
    write_result(R, PHASE, terminal, failure_point=failure_point, approved=approved)


if __name__ == "__main__":
    main()
