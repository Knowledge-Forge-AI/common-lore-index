"""Bind one W5 native qualification attempt and keep host custody of the candidate and protected checkouts.

The NATIVE7 host kept its per-attempt constants (phase, predecessor, mailbox, projection paths) in the runner and
mailbox helper, and imported its custody helpers (git, state, put, ...) from an out-of-tree context module with
private checkout paths. In-tree, the attempt is one reviewed JSON binding: the exact review names its digest, and
every path in it is validated here. The custody helpers keep the reviewed semantics with the run root explicit.

Binding v3 names the predecessor kind. A ``refused`` predecessor carries its refusal code, no terminal receipt and
no intent, with a stage-order prefix approved. A ``passed`` predecessor carries no refusal, all five stages, a
run-root terminal receipt distinct from its result record, and exactly ``private/<predecessor phase>-INTENT.json``,
the runner-written start intent. A ``failure_qualified`` predecessor (CLOE-RC010-W5-FAILPOINT-TERMINAL1) is shaped
like a passed one, except that its stages are exactly those approved before its failure point (``FAILURE_STAGES``)
and its receipt is the runner-written FAILURE-QUALIFIED record; no v3 binding named that kind before. No v1 binding was ever executed and no v2 binding names a passed predecessor that
ran; v1 and v2 are refused. ``intent_record`` is the one INTENT encoding the runner writes and the successor reads.

An optional ``predecessor.published_commit`` names the commit carrying the recorded tree after an approved identity
rewrite; ``predecessor_ancestor`` proves that equivalence over real local objects before the successor's ancestry
check uses it. The RESULT still binds the recorded (commit, tree). Absent, nothing changes.

A phase is ``RC010-W5-GENERATED-QUALIFICATION-NATIVE<n>``, optionally suffixed ``-ATTEMPT2`` to ``-ATTEMPT9`` so one
NATIVE<n> qualification can chain several separately approved attempts (each phase names its own records).
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("generated qualification requires non-optimized Python")

from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from retrieval_body_study_files import read_pinned_root
from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_native_qualification_stage_frames import FAILURE_POINT_STAGES, verify_failure_record

BINDING_SCHEMA = "cloe-w5-native-qualification-attempt-binding-v3"
BINDING_FIELDS = frozenset({
    "schema", "phase", "run_root", "mailbox", "projection", "projection_evidence", "inputs", "predecessor",
    "protected_checkouts",
})
INPUT_FIELDS = frozenset({"owner", "publisher", "guest", "prior"})
PREDECESSOR_FIELDS = frozenset({
    "kind", "phase", "terminal", "terminal_receipt", "intent", "projection", "source", "stages_approved", "refusal",
})
PREDECESSOR_OPTIONAL = frozenset({"published_commit"})
INTENT_FIELDS = frozenset({
    "candidate", "tree", "bundle_sha256", "grant_sha256", "review_sha256", "command_sha256", "generated_only",
    "preparation_identity_sha256",
})
PREDECESSOR_KINDS = ("refused", "passed", "failure_qualified")
STAGES = ("publication", "activation", "rank", "model", "grade")
# The stages a failure-point attempt approves: every stage before the one its failure point never emits.
FAILURE_STAGES = {point: STAGES[:STAGES.index(stage)] for point, stage in FAILURE_POINT_STAGES.items()}
FAILURE_QUALIFIED_SCHEMA = "cloe-w5-native-qualification-failure-qualified-v1"
FAILURE_QUALIFIED_FIELDS = frozenset({
    "schema", "bundle_sha256", "failure_point", "stages_approved", "failure_record", "failure_record_sha256",
    "failure_record_bytes", "cleanup_verified", "generated_only",
})
LOADED_SOURCE_ROOTS = ("tools", "src/main/python", "src/test/support/python")
HOST_CLOSURE = "tools/w5_native_qualification_host_closure.json"
HOST_CLOSURE_SCHEMA = "cloe-w5-native-qualification-host-closure-v1"
HOST_CLOSURE_FIELDS = frozenset({"schema", "entries", "roots", "members"})
_PHASE = re.compile(r"RC010-W5-GENERATED-QUALIFICATION-NATIVE[0-9]{1,3}(?:-ATTEMPT[2-9])?")
_REFUSAL = re.compile(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}")
_OBJECT = re.compile(r"[0-9a-f]{40}")
_HEX = re.compile(r"[0-9a-f]{64}")
_MAX_BINDING = 16384

sha = lambda raw: hashlib.sha256(raw).hexdigest()  # noqa: E731 - adopted custody helper
enc = lambda value: (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()  # noqa: E731
load = lambda path: json.loads(path.read_bytes())  # noqa: E731


def require_host(condition, code):
    """Every host safety check raises ValueError, never RuntimeError, and never depends on assert."""
    require_match(condition, "w5_qualification_host_" + code)


@dataclass(frozen=True, slots=True)
class Predecessor:
    """A refused predecessor names its refusal; a passed or failure-qualified one names its hash-bound receipt."""
    kind: str
    phase: str
    terminal: Path
    terminal_receipt: Path | None
    projection: Path
    source: tuple[str, str]
    stages_approved: list
    refusal: str | None
    intent: Path | None = None
    published_commit: str | None = None


@dataclass(frozen=True, slots=True)
class AttemptBinding:
    sha256: str
    phase: str
    run_root: Path
    mailbox: Path
    projection: Path
    projection_evidence: Path
    inputs: dict
    predecessor: Predecessor
    protected_checkouts: tuple


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root,
                            env=os.environ | {"GIT_OPTIONAL_LOCKS": "0"},
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=False)
    if result.returncode:
        raise RuntimeError("bounded Git observation failed")
    return result.stdout


_EQUIVALENCE_ENV = {"GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1", "GIT_GRAFT_FILE": os.devnull,
                    "GIT_NO_LAZY_FETCH": "1"}


def _probe(root, *args):
    """One Git question without replace refs, grafts or lazy fetch; exit 1 is a negative answer, not a failure."""
    result = subprocess.run(["git", *args], cwd=root, env=os.environ | _EQUIVALENCE_ENV, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.returncode not in (0, 1):
        raise RuntimeError("bounded Git observation failed")
    return result.returncode == 0, result.stdout.decode().strip()


def commit_tree(root, oid):
    """The tree of the commit object ``oid`` itself, or None when no such commit exists locally."""
    found, peeled = _probe(root, "rev-parse", "--verify", "--quiet", oid + "^{commit}")
    if not found or peeled != oid:
        return None
    return _probe(root, "rev-parse", "--verify", oid + "^{tree}")[1]  # a present commit always has a tree


def is_ancestor(root, ancestor, head):
    return _probe(root, "merge-base", "--is-ancestor", ancestor, head)[0]


def predecessor_ancestor(root, predecessor, head):
    """The commit the successor's ancestry check uses: the recorded one, or its reviewed rewritten equivalent."""
    recorded, tree = predecessor.source
    published = predecessor.published_commit
    if published is None:
        return recorded
    require_host(published != recorded, "predecessor_published_distinct")
    recorded_tree = commit_tree(root, recorded)
    require_host(recorded_tree is not None, "predecessor_recorded_object")
    require_host(recorded_tree == tree, "predecessor_recorded_tree")
    require_host(commit_tree(root, published) == tree, "predecessor_published_tree")
    require_host(is_ancestor(root, published, head), "predecessor_published_ancestor")
    require_host(not is_ancestor(root, recorded, head), "predecessor_recorded_ancestor")
    return published


def snapshot(root):
    names = set(git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").split(b"\0")) - {b""}
    rows = {}
    for raw in sorted(names):
        name = raw.decode("utf-8")
        path = root / name
        if path.is_symlink():
            rows[name] = {"symlink": os.readlink(path)}
        elif path.is_file():
            rows[name] = {"mode": stat.S_IMODE(path.stat().st_mode), "sha256": sha(path.read_bytes())}
        else:
            raise RuntimeError("tracked/untracked source unavailable")
    return rows


def state(root):
    index = Path(git(root, "rev-parse", "--git-path", "index").decode().strip())
    if not index.is_absolute():
        index = root / index
    return {"head": git(root, "rev-parse", "HEAD").decode().strip(),
            "staged": git(root, "ls-files", "--stage", "-z").decode(),
            "physical_index_sha256": sha(index.read_bytes()), "snapshot": snapshot(root)}


def put(run_root, name, raw):
    """Write one new private-mode record under the bound run root; never replace one."""
    path = run_root / name
    require_host(path.resolve().is_relative_to(run_root.resolve()) and not path.is_symlink(), "record_path")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
    path.chmod(0o600)


def protect(binding, source):
    """At least one protected checkout, each equal to its baseline, and a clean candidate checkout."""
    require_host(len(binding.protected_checkouts) > 0, "protected_empty")
    for root, baseline in binding.protected_checkouts:
        require_host(Path(git(root, "rev-parse", "--show-toplevel").decode().strip()) == root, "protected_toplevel")
        require_host(state(root) == load(baseline), "protected_checkout")
    require_host(not git(source, "status", "--porcelain"), "source_dirty")


def _relative(run_root, value, code, *, private=False):
    """A run-root member: relative, no traversal, and resolving to itself (no symlinked component)."""
    require_host(type(value) is str and value and not value.startswith("/")
                 and not any(part in {"", ".", ".."} for part in value.split("/"))
                 and not any(ord(c) < 32 or c in "\\:" for c in value)
                 and (not private or value.startswith("private/")), code)
    path = run_root / value
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        resolved = None
    require_host(resolved == path, code)
    return path


def _absolute_directory(value, code):
    require_host(type(value) is str and value.startswith("/") and not any(ord(c) < 32 for c in value), code)
    path = Path(value)
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        resolved = None
    require_host(resolved == path and path.is_dir(), code)
    return path


def parse_attempt_binding(raw, *, expected_sha256):
    """Validate the exact binding bytes; paths are checked against the live filesystem."""
    require_host(type(expected_sha256) is str and _HEX.fullmatch(expected_sha256) is not None
                 and type(raw) is bytes and sha(raw) == expected_sha256, "binding_digest")
    value = strict_json(raw, maximum_bytes=_MAX_BINDING)
    require_host(type(value) is dict and set(value) == BINDING_FIELDS and value["schema"] == BINDING_SCHEMA,
                 "binding_fields")
    phase = value["phase"]
    require_host(type(phase) is str and _PHASE.fullmatch(phase) is not None, "binding_phase")
    run_root = _absolute_directory(value["run_root"], "binding_run_root")
    inputs, prior = value["inputs"], value["predecessor"]
    require_host(type(inputs) is dict and set(inputs) == INPUT_FIELDS, "binding_inputs")
    require_host(type(prior) is dict and set(prior) in (PREDECESSOR_FIELDS, PREDECESSOR_FIELDS | PREDECESSOR_OPTIONAL),
                 "binding_predecessor")
    source, stages = prior["source"], prior["stages_approved"]
    require_host(type(prior["phase"]) is str and _PHASE.fullmatch(prior["phase"]) is not None
                 and prior["phase"] != phase, "binding_predecessor_phase")
    require_host(type(source) is list and len(source) == 2
                 and all(type(item) is str and _OBJECT.fullmatch(item) for item in source), "binding_predecessor_source")
    published = prior.get("published_commit")
    require_host("published_commit" not in prior or (type(published) is str and _OBJECT.fullmatch(published) is not None
                                                      and published != source[0]), "binding_predecessor_published")
    require_host(type(stages) is list and stages == list(STAGES[:len(stages)]), "binding_predecessor_stages")
    kind = prior["kind"]
    require_host(type(kind) is str and kind in PREDECESSOR_KINDS, "binding_predecessor_kind")
    if kind == "refused":
        require_host(type(prior["refusal"]) is str and _REFUSAL.fullmatch(prior["refusal"]) is not None,
                     "binding_predecessor_refusal")
        require_host(prior["terminal_receipt"] is None, "binding_predecessor_terminal_receipt")
        require_host(prior["intent"] is None, "binding_predecessor_intent")
        receipt = intent = None
    else:
        require_host(prior["refusal"] is None, "binding_predecessor_refusal")
        allowed = [list(STAGES)] if kind == "passed" else [list(row) for row in FAILURE_STAGES.values()]
        require_host(stages in allowed, "binding_predecessor_stages")
        require_host(prior["terminal_receipt"] != prior["terminal"], "binding_predecessor_terminal_receipt")
        receipt = _relative(run_root, prior["terminal_receipt"], "binding_predecessor_terminal_receipt")
        require_host(prior["intent"] == f"private/{prior['phase']}-INTENT.json", "binding_predecessor_intent")
        intent = _relative(run_root, prior["intent"], "binding_predecessor_intent", private=True)
    checkouts = value["protected_checkouts"]
    require_host(type(checkouts) is list and all(type(row) is dict and set(row) == {"root", "baseline"}
                                                 for row in checkouts), "binding_protected")
    protected = tuple((_absolute_directory(row["root"], "binding_protected_root"),
                       _relative(run_root, row["baseline"], "binding_protected_baseline", private=True))
                      for row in checkouts)
    require_host(len({root for root, _ in protected}) == len(protected), "binding_protected")
    return AttemptBinding(
        sha256=expected_sha256, phase=phase, run_root=run_root,
        mailbox=_relative(run_root, value["mailbox"], "binding_mailbox", private=True),
        projection=_relative(run_root, value["projection"], "binding_projection"),
        projection_evidence=_relative(run_root, value["projection_evidence"], "binding_projection_evidence"),
        inputs={name: _relative(run_root, inputs[name], "binding_input_" + name) for name in sorted(INPUT_FIELDS)},
        predecessor=Predecessor(
            kind=kind, phase=prior["phase"],
            terminal=_relative(run_root, prior["terminal"], "binding_predecessor_terminal"), terminal_receipt=receipt,
            projection=_relative(run_root, prior["projection"], "binding_predecessor_projection"),
            source=tuple(source), stages_approved=list(stages), refusal=prior["refusal"], intent=intent,
            published_commit=published,
        ),
        protected_checkouts=protected,
    )


def read_attempt_binding(path, expected_sha256):
    """Read the binding from a private 0700 directory under its own run root."""
    require_host(isinstance(path, Path) and path.is_absolute() and path.resolve(strict=True) == path, "binding_path")
    owner = private_authority_backing(path.parent)
    with read_pinned_root(path.parent, expected_identity=owner.identity) as read:
        raw = read(path.name, max_bytes=_MAX_BINDING, expected_sha256="sha256:" + str(expected_sha256))
    binding = parse_attempt_binding(raw, expected_sha256=expected_sha256)
    require_host(path.is_relative_to(binding.run_root / "private"), "binding_path")
    return binding


def intent_record(*, candidate, tree, bundle_sha256, grant_sha256, review_sha256, command_sha256,
                  preparation_identity_sha256):
    """The exact private start intent the runner writes before the supervisor starts."""
    return enc({
        "candidate": candidate, "tree": tree, "bundle_sha256": bundle_sha256, "grant_sha256": grant_sha256,
        "review_sha256": review_sha256, "command_sha256": command_sha256, "generated_only": True,
        "preparation_identity_sha256": preparation_identity_sha256,
    })


def verify_intent_record(raw, result):
    """A predecessor INTENT in the runner's exact encoding that attests the passed result's start and review."""
    try:
        value = strict_json(raw, maximum_bytes=4096) if type(raw) is bytes else None
    except ValueError:
        value = None
    require_host(type(value) is dict and set(value) == INTENT_FIELDS and raw == enc(value)
                 and value["generated_only"] is True
                 and type(value["command_sha256"]) is str and _HEX.fullmatch(value["command_sha256"]) is not None
                 and [value[name] for name in ("candidate", "tree", "bundle_sha256", "grant_sha256",
                                               "preparation_identity_sha256")]
                 == [result.get(name) for name in ("candidate", "tree", "bundle_sha256", "grant_sha256",
                                                   "preparation_identity_sha256")]
                 and value["review_sha256"] == result.get("exact_review_sha256"), "predecessor_intent")


def failure_qualified_record(terminal, approved):
    """The FAILURE-QUALIFIED record for a verified failure terminal, refused unless it verifies as written."""
    point = terminal.get("failure_point") if type(terminal) is dict else None
    require_host(type(point) is str and point in FAILURE_STAGES and approved == list(FAILURE_STAGES[point]),
                 "failure_terminal")
    raw = enc({
        "schema": FAILURE_QUALIFIED_SCHEMA, "bundle_sha256": terminal["bundle_sha256"], "failure_point": point,
        "stages_approved": list(approved), "failure_record": terminal["failure_record"],
        "failure_record_sha256": terminal["failure_record_sha256"],
        "failure_record_bytes": terminal["failure_record_bytes"], "cleanup_verified": True, "generated_only": True,
    })
    verify_failure_qualified_record(raw, {name: terminal[name] for name in (
        "bundle_sha256", "failure_point", "failure_record_sha256")})
    return raw


def verify_failure_qualified_record(raw, result):
    """A FAILURE-QUALIFIED record in the runner's encoding for the result's bundle, failure point and record digest.

    Its stages must be exactly those approved before the point, and its embedded record must be the owner's exact
    failure record for that point, with the recorded digest and length.
    """
    try:
        value = strict_json(raw, maximum_bytes=8192) if type(raw) is bytes else None
    except ValueError:
        value = None
    point = value.get("failure_point") if type(value) is dict else None
    require_host(type(value) is dict and set(value) == FAILURE_QUALIFIED_FIELDS and raw == enc(value)
                 and value["schema"] == FAILURE_QUALIFIED_SCHEMA and value["cleanup_verified"] is True
                 and value["generated_only"] is True and type(point) is str and point in FAILURE_STAGES
                 and point == result.get("failure_point") and value["stages_approved"] == list(FAILURE_STAGES[point])
                 and value["bundle_sha256"] == result.get("bundle_sha256")
                 and value["failure_record_sha256"] == result.get("failure_record_sha256"),
                 "predecessor_failure_receipt")
    checked = dict(value) if type(value) is dict else {}  # always a dict here; the check above refused otherwise
    try:
        record = verify_failure_record(checked["failure_record"], failure_point=point)
    except ValueError:
        record = None
    require_host(record is not None and sha(record) == checked["failure_record_sha256"]
                 and type(checked["failure_record_bytes"]) is int and checked["failure_record_bytes"] == len(record),
                 "predecessor_failure_receipt")


def git_blob_id(raw):
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()


def head_blobs(repo):
    """Exact HEAD blob identities for every file under the loaded-source roots."""
    rows = {}
    for entry in git(repo, "ls-tree", "-r", "-z", "--full-tree", "HEAD", "--", *LOADED_SOURCE_ROOTS).split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            _mode, kind, oid = meta.decode("ascii").split(" ")
            require_host(kind in ("blob", "commit") and _OBJECT.fullmatch(oid) is not None, "head_tree")
            rows[name.decode("utf-8")] = oid
    return rows


def parse_host_closure(raw):
    """The reviewed host import census: canonical bytes, the runtime roots, and a repository path to sha256 map."""
    try:
        value = strict_json(raw, maximum_bytes=1024 * 1024) if type(raw) is bytes else None
    except ValueError:
        value = None
    require_host(type(value) is dict and set(value) == HOST_CLOSURE_FIELDS and raw == enc(value)
                 and value["schema"] == HOST_CLOSURE_SCHEMA and value["roots"] == list(LOADED_SOURCE_ROOTS)
                 and type(value["entries"]) is list and type(value["members"]) is dict and value["members"]
                 and all(type(name) is str and name.endswith(".py") and name.startswith(tuple(
                     root + "/" for root in LOADED_SOURCE_ROOTS)) and type(pin) is str and _HEX.fullmatch(pin)
                         for name, pin in value["members"].items()), "host_closure")
    return dict(value["members"]) if type(value) is dict else {}


def read_host_closure(repo):
    """The census as committed: the working file must equal its HEAD blob (the review or the tree pins HEAD)."""
    raw = (repo / HOST_CLOSURE).read_bytes()
    require_host(git(repo, "show", "HEAD:" + HOST_CLOSURE) == raw, "host_closure_head")
    return parse_host_closure(raw)


def verify_loaded_sources(repo, *, pins, modules=None, dont_write_bytecode=None, blobs=None, prefixes=None):
    """Every loaded repository module is pinned, the HEAD blob compiled from source; nothing shadows the repository.

    Modules come only from the three repository roots or from the interpreter's own prefixes. A module from any
    other origin, an interpreter-side module whose top-level name the repository also provides, a repository
    module missing from the reviewed host import census ``pins`` or differing from its pin, a repository module
    that differs from HEAD, and a repository module with a bytecode cache present all refuse.
    """
    require_host(type(pins) is dict and bool(pins), "loaded_source_pins")
    modules = sys.modules if modules is None else modules
    require_host(sys.dont_write_bytecode if dont_write_bytecode is None else dont_write_bytecode, "bytecode_writes")
    roots = tuple(repo / root for root in LOADED_SOURCE_ROOTS)
    if prefixes is None:
        prefixes = {Path(p).resolve() for p in (sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix)}
    blobs = head_blobs(repo) if blobs is None else blobs
    checked = 0
    for name, module in sorted(list(modules.items()), key=lambda item: item[0]):
        filename = getattr(module, "__file__", None)
        if filename is None:
            continue
        path = Path(filename)
        require_host(path.is_absolute() and path.resolve() == path, "loaded_source_path:" + name)
        if any(path.is_relative_to(root) for root in roots):
            relative = path.relative_to(repo).as_posix()
            raw = path.read_bytes()
            require_host(relative in pins, "loaded_source_unpinned:" + relative)
            require_host(pins[relative] == sha(raw), "loaded_source_pin:" + relative)
            require_host(blobs.get(relative) == git_blob_id(raw), "loaded_source_head:" + relative)
            require_host(not Path(importlib.util.cache_from_source(str(path))).exists(),
                         "loaded_source_bytecode:" + relative)
            checked += 1
        else:
            require_host(not path.is_relative_to(repo) and any(path.is_relative_to(p) for p in prefixes),
                         "loaded_source_origin:" + name)
            top = name.split(".")[0]
            require_host(not any((root / (top + ".py")).exists() or (root / top).is_dir() for root in roots),
                         "loaded_source_shadow:" + name)
    require_host(checked > 0, "loaded_source_empty")
    return checked
