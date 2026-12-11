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

The successor boundary accepts exactly one reviewed predecessor kind from the binding. A refused predecessor keeps
the NATIVE7 checks. A passed predecessor (a requalification after source changes) must be a closed passed result
whose runner-written terminal receipt is hash-bound by name and digest, with cleanup verified, all five stages
approved, zero residue, no sealed study, one consumed start, and a successor candidate and tree that each differ.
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
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("generated qualification requires non-optimized Python")

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
from pathlib import Path  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
from time import monotonic, sleep  # noqa: E402
from uuid import uuid4  # noqa: E402

from retrieval_body_study_files import publish_pinned_root_member, read_member, read_pinned_root  # noqa: E402
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json  # noqa: E402
from w5_generated_outer_engine import bind_qualification_outer_engine  # noqa: E402
from w5_generated_supervisor_lifecycle import TERMINAL  # noqa: E402
from w5_heldout_authority_channel import private_authority_backing  # noqa: E402
from w5_native_qualification_attempt import (  # noqa: E402
    FAILURE_STAGES, HOST_CLOSURE, PREDECESSOR_KINDS, STAGES, enc, failure_qualified_record, git, intent_record, load,
    predecessor_ancestor, protect, put, read_attempt_binding, read_host_closure, require_host, sha,
    verify_failure_qualified_record, verify_intent_record, verify_loaded_sources,
)
from w5_native_qualification_host_replies import (  # noqa: E402
    ReviewedPublication, publish_publication_reply, publish_stage_reply,
)
from w5_native_qualification_live_stages import bind_host_stage_driver  # noqa: E402
from w5_native_qualification_stage_frames import SUPERVISOR_FAILURE_TERMINAL  # noqa: E402
from w5_native_qualification_supervisor import REFUSAL_RESULT, run_owned_qualification_supervisor  # noqa: E402

SOURCE = Path(__file__).resolve().parents[1]
RUNNER = "tools/run_w5_generated_qualification.py"
HOST_SOURCES = frozenset({
    RUNNER, "tools/w5_native_qualification_attempt.py", "tools/w5_generated_outer_engine.py",
    "tools/w5_generated_supervisor_envelope.py", "tools/w5_generated_supervisor_lifecycle.py",
    "tools/w5_native_qualification_host_replies.py", "tools/w5_native_qualification_supervisor.py",
    "tools/w5_native_qualification_stage_frames.py", "tools/w5_native_qualification_observation.py",
    "tools/w5_native_qualification_pin.py", "tools/w5_native_qualification_live_stages.py", HOST_CLOSURE,
})
WHEEL = "common_lore_index-0.1.0-py3-none-any.whl"
FORBIDDEN_DIRECTORY_NAMES = frozenset({".claude", ".serena", ".cc-writes"})
PREFLIGHT_ROOTS = ("bundle_dir", "owner", "publisher", "guest", "worker", "artifacts", "approval")
RESIDUE = ("residual_cloe_w5_containers", "residual_cloe_networks", "residual_cloe_volumes")
REFUSED_RESULT_FIELDS = frozenset({
    "launcher_exit", "phase", "candidate", "tree", "bundle_sha256", "grant_sha256", "sealed_study_executed", *RESIDUE,
    "stages_approved", "refusal", "preflight_passed", "successor_starts_consumed", "terminal_receipt_sha256",
})
PASSED_MARKERS = frozenset({"outcome", "cleanup_verified", "terminal_evidence", "terminal_evidence_sha256",
                            "terminal_sha256"})
PASSED_RESULT_FIELDS = frozenset({
    "launcher_exit", "phase", "candidate", "tree", "bundle_sha256", "grant_sha256", "sealed_study_executed", *RESIDUE,
    "stages_approved", "successor_starts_consumed", "exact_review_sha256", "preparation_identity_sha256",
    *PASSED_MARKERS,
})
_HEX64 = re.compile(r"[0-9a-f]{64}")
_PASSED_HEX = ("bundle_sha256", "grant_sha256", "terminal_evidence_sha256", "terminal_sha256")
_TEXT_LIST = lambda value: type(value) is list and all(type(item) is str and item for item in value)  # noqa: E731
PASSED_RESULT_TYPED = {
    "exact_review_sha256": lambda value: type(value) is str and _HEX64.fullmatch(value) is not None,
    "preparation_identity_sha256": lambda value: (type(value) is str and value.startswith("sha256:")
                                                  and _HEX64.fullmatch(value[7:]) is not None),
}
PASSED_RESULT_OPTIONAL = {"generated_only_exceptions": _TEXT_LIST, "sealed_study_preconditions": _TEXT_LIST}
# A qualified failure's RESULT names its own markers, so it fails the passed and refused field checks.
FAILURE_MARKERS = frozenset({"outcome", "cleanup_verified", "failure_point", "failure_evidence",
                             "failure_evidence_sha256", "failure_record_sha256"})
FAILURE_RESULT_FIELDS = frozenset({
    "launcher_exit", "phase", "candidate", "tree", "bundle_sha256", "grant_sha256", "sealed_study_executed", *RESIDUE,
    "stages_approved", "successor_starts_consumed", "exact_review_sha256", "preparation_identity_sha256",
    *FAILURE_MARKERS,
})
_FAILURE_HEX = ("bundle_sha256", "grant_sha256", "failure_evidence_sha256", "failure_record_sha256")
TERMINAL_RECEIPT_FIELDS = frozenset({"schema", "bundle_sha256", "terminal_sha256", "terminal_bytes",
                                     "cleanup_verified", "generated_only"})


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
    return {"roots": {label: str(root.relative_to(run_root)) for label, root in roots.items()}, "entries": walked,
            "forbidden_directories": [], "approval_empty": True}


def verify_passed_record(predecessor, terminal_receipt, intent=None):
    """A closed passed result, its runner-written terminal receipt (by run-root path and digest) and start intent."""
    keys = set(predecessor)
    require_host(PASSED_RESULT_FIELDS <= keys <= PASSED_RESULT_FIELDS | set(PASSED_RESULT_OPTIONAL)
                 and all(type(predecessor[name]) is str and _HEX64.fullmatch(predecessor[name]) for name in _PASSED_HEX)
                 and all(type(predecessor[name]) is int for name in (*RESIDUE, "successor_starts_consumed"))
                 and type(predecessor["terminal_evidence"]) is str
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_TYPED.items())
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_OPTIONAL.items() if name in keys),
                 "predecessor_passed_fields")
    require_host(predecessor["outcome"] == "passed" and type(predecessor["launcher_exit"]) is int
                 and predecessor["launcher_exit"] == 0, "predecessor_outcome")
    require_host(predecessor["cleanup_verified"] is True, "predecessor_cleanup")
    require_host(type(terminal_receipt) is tuple and len(terminal_receipt) == 2 and type(terminal_receipt[1]) is bytes
                 and terminal_receipt[0] == predecessor["terminal_evidence"]
                 and sha(terminal_receipt[1]) == predecessor["terminal_evidence_sha256"],
                 "predecessor_terminal_evidence")
    try:
        receipt = strict_json(terminal_receipt[1], maximum_bytes=4096)
    except ValueError:
        receipt = None
    require_host(type(receipt) is dict and set(receipt) == TERMINAL_RECEIPT_FIELDS and receipt["schema"] == TERMINAL
                 and receipt["cleanup_verified"] is True and receipt["generated_only"] is True
                 and receipt["bundle_sha256"] == predecessor["bundle_sha256"]
                 and receipt["terminal_sha256"] == predecessor["terminal_sha256"]
                 and type(receipt["terminal_bytes"]) is int and receipt["terminal_bytes"] > 0,
                 "predecessor_terminal_receipt")
    require_host(type(intent) is tuple and len(intent) == 2
                 and intent[0] == f"private/{predecessor['phase']}-INTENT.json", "predecessor_intent")
    verify_intent_record(intent[1], predecessor)


def verify_failure_qualified_predecessor(predecessor, receipt, intent=None):
    """A closed failure-point result, its runner-written FAILURE-QUALIFIED record and its start intent."""
    keys = set(predecessor)
    require_host(FAILURE_RESULT_FIELDS <= keys <= FAILURE_RESULT_FIELDS | set(PASSED_RESULT_OPTIONAL)
                 and all(type(predecessor[name]) is str and _HEX64.fullmatch(predecessor[name]) for name in _FAILURE_HEX)
                 and all(type(predecessor[name]) is int for name in (*RESIDUE, "successor_starts_consumed"))
                 and type(predecessor["failure_evidence"]) is str and type(predecessor["failure_point"]) is str
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_TYPED.items())
                 and all(check(predecessor[name]) for name, check in PASSED_RESULT_OPTIONAL.items() if name in keys),
                 "predecessor_failure_fields")
    require_host(predecessor["outcome"] == "failure_qualified" and type(predecessor["launcher_exit"]) is int
                 and predecessor["launcher_exit"] == 0, "predecessor_outcome")
    require_host(predecessor["cleanup_verified"] is True, "predecessor_cleanup")
    require_host(type(receipt) is tuple and len(receipt) == 2 and type(receipt[1]) is bytes
                 and receipt[0] == predecessor["failure_evidence"]
                 and sha(receipt[1]) == predecessor["failure_evidence_sha256"], "predecessor_failure_evidence")
    verify_failure_qualified_record(receipt[1], predecessor)
    require_host(type(intent) is tuple and len(intent) == 2
                 and intent[0] == f"private/{predecessor['phase']}-INTENT.json", "predecessor_intent")
    verify_intent_record(intent[1], predecessor)


def verify_successor_boundary(reviewed, projection, predecessor, predecessor_bundle_sha256, predecessor_grant_sha256,
                              *, expected, terminal_receipt=None, intent=None):
    """Bind a single fresh preparation to an exact, unused successor grant after a refused, passed or failure-qualified
    predecessor."""
    source = tuple(expected.source)
    require_host(type(reviewed["successor_starts"]) is int and reviewed["successor_starts"] == 1, "successor_starts")
    require_host(expected.kind in PREDECESSOR_KINDS and type(predecessor) is dict, "predecessor_kind")
    refused = expected.kind == "refused"
    if refused:
        require_host(REFUSED_RESULT_FIELDS <= set(predecessor) and terminal_receipt is None and intent is None,
                     "predecessor_fields")
        require_host(type(predecessor["launcher_exit"]) is int and predecessor["launcher_exit"] != 0,
                     "predecessor_passed")
    elif expected.kind == "passed":
        verify_passed_record(predecessor, terminal_receipt, intent)
    else:
        verify_failure_qualified_predecessor(predecessor, terminal_receipt, intent)
    require_host(predecessor["phase"] == expected.phase, "predecessor_phase")
    require_host(all(type(predecessor[name]) is int and predecessor[name] == 0 for name in RESIDUE)
                 and predecessor["sealed_study_executed"] is False, "predecessor_residue")
    require_host((predecessor["candidate"], predecessor["tree"]) == source, "predecessor_source")
    if refused:
        require_host((projection["candidate"], projection["tree"]) != source, "successor_source")
    else:
        require_host(projection["candidate"] != source[0] and projection["tree"] != source[1], "successor_source")
    required = (None if refused else STAGES if expected.kind == "passed"
                else FAILURE_STAGES[predecessor["failure_point"]])
    require_host(predecessor["stages_approved"] == expected.stages_approved
                 and (required is None or expected.stages_approved == list(required)), "predecessor_stages")
    if refused:
        require_host(predecessor["refusal"] == expected.refusal, "predecessor_refusal")
        require_host(predecessor["preflight_passed"] is True and predecessor["successor_starts_consumed"] == 1,
                     "predecessor_start")
        require_host(predecessor["terminal_receipt_sha256"] is None, "predecessor_terminal_receipt")
        require_host(not PASSED_MARKERS & set(predecessor), "predecessor_ambiguous")
    else:
        require_host(predecessor["successor_starts_consumed"] == 1, "predecessor_start")
    require_host((predecessor["bundle_sha256"], predecessor["grant_sha256"])
                 == (predecessor_bundle_sha256, predecessor_grant_sha256), "predecessor_preparation")
    require_host(projection["bundle_sha256"] != predecessor_bundle_sha256, "successor_bundle")
    require_host(projection["draft_grant_sha256"] != predecessor_grant_sha256, "successor_grant")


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
    print(json.dumps({"preflight": preflight_input_roots(inputs, R)}, sort_keys=True), flush=True)
    bundle_sha, grant_sha = projection["bundle_sha256"], projection["draft_grant_sha256"]
    require_host(sha(inputs["bundle"].read_bytes()) == bundle_sha and sha(inputs["grant"].read_bytes()) == grant_sha,
                 "input_bundle_grant")
    bundle = load(inputs["bundle"])
    require_host(bundle["preparation_identity_sha256"] == projection["preparation_identity_sha256"],
                 "input_preparation_identity")
    failure_point = bundle.get("qualification_failure_point")
    require_host(failure_point == projection.get("qualification_failure_point"), "input_failure_point")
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
    finally:
        protect(binding, SOURCE)
    verify_loaded_sources(SOURCE, pins=pins)
    write_result(R, PHASE, terminal, failure_point=failure_point, approved=approved)


if __name__ == "__main__":
    main()
