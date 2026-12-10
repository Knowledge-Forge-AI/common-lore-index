"""Prove the reviewed attempt binding, host custody and loaded-source provenance of the in-tree qualification host."""

import importlib.util
import json
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

from w5_native_qualification_attempt import (
    BINDING_FIELDS, BINDING_SCHEMA, FAILURE_STAGES, INPUT_FIELDS, PREDECESSOR_FIELDS, PREDECESSOR_KINDS,
    PREDECESSOR_OPTIONAL, STAGES,
    enc, git, git_blob_id, head_blobs, parse_attempt_binding, protect, put, read_attempt_binding, sha, state,
    verify_loaded_sources,
)

PHASE = "RC010-W5-GENERATED-QUALIFICATION-NATIVE8"
PRIOR = "RC010-W5-GENERATED-QUALIFICATION-NATIVE7"


def attempt(run_root: Path) -> dict:
    """A complete binding over real run-root members; callers mutate it."""
    (run_root / "private").mkdir(mode=0o700, exist_ok=True)
    (run_root / "private/mailbox").mkdir(mode=0o700, exist_ok=True)
    for name in ("proj/approval", "prior-proj", "owner", "publisher", "guest", "prior", "evidence"):
        (run_root / name).mkdir(parents=True, exist_ok=True)
    for name in ("evidence/projection.json", "evidence/predecessor.json", "evidence/receipt.json"):
        (run_root / name).write_bytes(b"{}")
    return {
        "schema": BINDING_SCHEMA, "phase": PHASE, "run_root": str(run_root), "mailbox": "private/mailbox",
        "projection": "proj", "projection_evidence": "evidence/projection.json",
        "inputs": {"owner": "owner", "publisher": "publisher", "guest": "guest", "prior": "prior"},
        "predecessor": {"kind": "refused", "phase": PRIOR, "terminal": "evidence/predecessor.json",
                        "terminal_receipt": None, "intent": None, "projection": "prior-proj",
                        "source": ["1" * 40, "2" * 40], "stages_approved": ["publication", "activation"],
                        "refusal": "matched_input:w5_grade_predecessor_plan"},
        "protected_checkouts": [],
    }


def passed(run_root: Path) -> dict:
    """The same binding after a passed predecessor: no refusal, all five stages, a terminal receipt and its intent."""
    value = attempt(run_root)
    (run_root / f"private/{PRIOR}-INTENT.json").write_bytes(b"{}")
    value["predecessor"].update(kind="passed", refusal=None, stages_approved=list(STAGES),
                                terminal_receipt="evidence/receipt.json", intent=f"private/{PRIOR}-INTENT.json")
    return value


def parse(value: dict):
    raw = enc(value)
    return parse_attempt_binding(raw, expected_sha256=sha(raw))


def test_a_complete_binding_resolves_every_member_under_its_run_root(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    binding = parse(attempt(root))
    assert binding.phase == PHASE and binding.run_root == root and binding.mailbox == root / "private/mailbox"
    assert binding.inputs == {name: root / name for name in ("guest", "owner", "prior", "publisher")}
    assert binding.predecessor.terminal == root / "evidence/predecessor.json"
    assert binding.predecessor.source == ("1" * 40, "2" * 40) and binding.protected_checkouts == ()
    assert binding.predecessor.kind == "refused" and binding.predecessor.terminal_receipt is None
    assert binding.predecessor.intent is None


def test_a_passed_predecessor_binding_names_its_terminal_receipt(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    prior = parse(passed(root)).predecessor
    assert (prior.kind, prior.refusal, prior.stages_approved) == ("passed", None, list(STAGES))
    assert prior.terminal_receipt == root / "evidence/receipt.json" and prior.terminal == root / "evidence/predecessor.json"
    assert prior.intent == root / f"private/{PRIOR}-INTENT.json"


def _symlinked(root: Path, value: dict) -> None:
    (root / "linked").symlink_to(root / "owner")
    value["inputs"]["owner"] = "linked"


FAULTS = {
    "extra_field": (lambda root, value: value.update(extra=1), "binding_fields"),
    "missing_field": (lambda root, value: value.pop("mailbox"), "binding_fields"),
    "schema": (lambda root, value: value.update(schema="other"), "binding_fields"),
    "phase": (lambda root, value: value.update(phase="RC010-W5-NATIVE8"), "binding_phase"),
    "relative_run_root": (lambda root, value: value.update(run_root="run"), "binding_run_root"),
    "absolute_member": (lambda root, value: value.update(projection=str(root / "proj")), "binding_projection"),
    "traversal": (lambda root, value: value.update(projection="proj/../proj"), "binding_projection"),
    "missing_member": (lambda root, value: value.update(projection="absent"), "binding_projection"),
    "public_mailbox": (lambda root, value: value.update(mailbox="proj"), "binding_mailbox"),
    "symlinked_member": (_symlinked, "binding_input_owner"),
    "input_census": (lambda root, value: value["inputs"].pop("prior"), "binding_inputs"),
    "same_phase": (lambda root, value: value["predecessor"].update(phase=PHASE), "binding_predecessor_phase"),
    "short_source": (lambda root, value: value["predecessor"].update(source=["1" * 40]), "binding_predecessor_source"),
    "stage_order": (lambda root, value: value["predecessor"].update(stages_approved=["activation"]),
                    "binding_predecessor_stages"),
    "refusal_code": (lambda root, value: value["predecessor"].update(refusal="Other"), "binding_predecessor_refusal"),
    "v1_schema": (lambda root, value: value.update(schema="cloe-w5-native-qualification-attempt-binding-v1"),
                  "binding_fields"),
    "v1_predecessor": (lambda root, value: [value["predecessor"].pop(name) for name in ("kind", "terminal_receipt")],
                       "binding_predecessor"),
    "v2_schema": (lambda root, value: value.update(schema="cloe-w5-native-qualification-attempt-binding-v2"),
                  "binding_fields"),
    "v2_predecessor": (lambda root, value: value["predecessor"].pop("intent"), "binding_predecessor"),
    "refused_with_intent": (lambda root, value: value["predecessor"].update(intent=f"private/{PRIOR}-INTENT.json"),
                            "binding_predecessor_intent"),
    "kind": (lambda root, value: value["predecessor"].update(kind="aborted"), "binding_predecessor_kind"),
    "kind_type": (lambda root, value: value["predecessor"].update(kind=None), "binding_predecessor_kind"),
    "refused_with_receipt": (lambda root, value: value["predecessor"].update(terminal_receipt="evidence/receipt.json"),
                             "binding_predecessor_terminal_receipt"),
    "refused_without_refusal": (lambda root, value: value["predecessor"].update(refusal=None),
                                "binding_predecessor_refusal"),
    "protected_shape": (lambda root, value: value.update(protected_checkouts=[{"root": str(root)}]), "binding_protected"),
    "public_baseline": (lambda root, value: value.update(protected_checkouts=[
        {"root": str(root), "baseline": "evidence/projection.json"}]), "binding_protected_baseline"),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_binding_refuses_every_malformed_or_escaping_member(tmp_path: Path, fault: str) -> None:
    root = tmp_path.resolve()
    value = attempt(root)
    mutate, code = FAULTS[fault]
    mutate(root, value)
    with pytest.raises(ValueError, match="w5_qualification_host_" + code + "$"):
        parse(value)


PASSED_FAULTS = {
    "with_refusal": (lambda root, value: value["predecessor"].update(refusal="matched_input:w5_other"),
                     "binding_predecessor_refusal"),
    "partial_stages": (lambda root, value: value["predecessor"].update(stages_approved=list(STAGES[:4])),
                       "binding_predecessor_stages"),
    "no_stages": (lambda root, value: value["predecessor"].update(stages_approved=[]), "binding_predecessor_stages"),
    "missing_receipt": (lambda root, value: value["predecessor"].update(terminal_receipt=None),
                        "binding_predecessor_terminal_receipt"),
    "absent_receipt": (lambda root, value: value["predecessor"].update(terminal_receipt="evidence/absent.json"),
                       "binding_predecessor_terminal_receipt"),
    "escaping_receipt": (lambda root, value: value["predecessor"].update(terminal_receipt="../receipt.json"),
                         "binding_predecessor_terminal_receipt"),
    "receipt_is_terminal": (lambda root, value: value["predecessor"].update(terminal_receipt="evidence/predecessor.json"),
                            "binding_predecessor_terminal_receipt"),
    "missing_intent": (lambda root, value: value["predecessor"].update(intent=None), "binding_predecessor_intent"),
    "intent_of_another_phase": (lambda root, value: value["predecessor"].update(intent=f"private/{PHASE}-INTENT.json"),
                                "binding_predecessor_intent"),
    "public_intent": (lambda root, value: value["predecessor"].update(intent="evidence/receipt.json"),
                      "binding_predecessor_intent"),
    "absent_intent": (lambda root, value: (root / f"private/{PRIOR}-INTENT.json").unlink(),
                      "binding_predecessor_intent"),
}


@pytest.mark.parametrize("fault", sorted(PASSED_FAULTS))
def test_a_passed_predecessor_binding_refuses_every_ambiguous_shape(tmp_path: Path, fault: str) -> None:
    root = tmp_path.resolve()
    value = passed(root)
    mutate, code = PASSED_FAULTS[fault]
    mutate(root, value)
    with pytest.raises(ValueError, match="w5_qualification_host_" + code + "$"):
        parse(value)


def failure_qualified(run_root: Path, point: str = "before_observer") -> dict:
    """The same binding after a qualified failure: shaped like passed, with exactly the stages before the point."""
    value = passed(run_root)
    value["predecessor"].update(kind="failure_qualified", stages_approved=list(FAILURE_STAGES[point]))
    return value


@pytest.mark.parametrize("point, stages", (("before_observer", STAGES[:3]), ("after_observer", STAGES[:4])))
def test_a_failure_qualified_predecessor_binding_names_its_receipt_and_the_stages_before_its_point(
        tmp_path: Path, point: str, stages: tuple) -> None:
    root = tmp_path.resolve()
    assert FAILURE_STAGES[point] == stages
    prior = parse(failure_qualified(root, point)).predecessor
    assert (prior.kind, prior.refusal, prior.stages_approved) == ("failure_qualified", None, list(stages))
    assert prior.terminal_receipt == root / "evidence/receipt.json" and prior.intent == root / f"private/{PRIOR}-INTENT.json"


FAILURE_FAULTS = {
    "with_refusal": (lambda root, value: value["predecessor"].update(refusal="matched_input:w5_other"),
                     "binding_predecessor_refusal"),
    "all_stages": (lambda root, value: value["predecessor"].update(stages_approved=list(STAGES)),
                   "binding_predecessor_stages"),
    "two_stages": (lambda root, value: value["predecessor"].update(stages_approved=list(STAGES[:2])),
                   "binding_predecessor_stages"),
    "missing_receipt": (lambda root, value: value["predecessor"].update(terminal_receipt=None),
                        "binding_predecessor_terminal_receipt"),
    "receipt_is_terminal": (lambda root, value: value["predecessor"].update(terminal_receipt="evidence/predecessor.json"),
                            "binding_predecessor_terminal_receipt"),
    "missing_intent": (lambda root, value: value["predecessor"].update(intent=None), "binding_predecessor_intent"),
    "intent_of_another_phase": (lambda root, value: value["predecessor"].update(intent=f"private/{PHASE}-INTENT.json"),
                                "binding_predecessor_intent"),
}


@pytest.mark.parametrize("fault", sorted(FAILURE_FAULTS))
def test_a_failure_qualified_predecessor_binding_refuses_every_ambiguous_shape(tmp_path: Path, fault: str) -> None:
    root = tmp_path.resolve()
    value = failure_qualified(root)
    mutate, code = FAILURE_FAULTS[fault]
    mutate(root, value)
    with pytest.raises(ValueError, match="w5_qualification_host_" + code + "$"):
        parse(value)


@pytest.mark.parametrize("phase, prior", (
    (PHASE + "-ATTEMPT2", PHASE), (PHASE + "-ATTEMPT3", PHASE + "-ATTEMPT2"), (PHASE + "-ATTEMPT9", PRIOR),
))
def test_a_chained_attempt_phase_may_carry_one_attempt_suffix(tmp_path: Path, phase: str, prior: str) -> None:
    root = tmp_path.resolve()
    value = failure_qualified(root)
    (root / f"private/{prior}-INTENT.json").write_bytes(b"{}")
    value["phase"] = phase
    value["predecessor"].update(phase=prior, intent=f"private/{prior}-INTENT.json")
    binding = parse(value)
    assert (binding.phase, binding.predecessor.phase) == (phase, prior)


@pytest.mark.parametrize("suffix", ("-ATTEMPT1", "-ATTEMPT10", "-ATTEMPT", "-ATTEMPT0", "-attempt2", "-ATTEMPT2-ATTEMPT3"))
def test_any_other_attempt_suffix_is_refused(tmp_path: Path, suffix: str) -> None:
    value = attempt(tmp_path.resolve())
    value["phase"] = PHASE + suffix
    with pytest.raises(ValueError, match="w5_qualification_host_binding_phase$"):
        parse(value)
    value["phase"] = PHASE
    value["predecessor"]["phase"] = PRIOR + suffix
    with pytest.raises(ValueError, match="w5_qualification_host_binding_predecessor_phase$"):
        parse(value)


PUBLISHED = "3" * 40


@pytest.mark.parametrize("build", (attempt, passed))
def test_a_binding_may_name_the_published_commit_of_a_rewritten_predecessor(tmp_path: Path, build) -> None:
    root = tmp_path.resolve()
    value = build(root)
    assert parse(value).predecessor.published_commit is None
    value["predecessor"]["published_commit"] = PUBLISHED
    prior = parse(value).predecessor
    assert prior.published_commit == PUBLISHED and prior.source == ("1" * 40, "2" * 40)


@pytest.mark.parametrize("published", (None, "", "3" * 39, "3" * 41, "A" * 40, 3, ["3" * 40], "1" * 40))
def test_a_published_commit_must_be_a_full_object_id_other_than_the_recorded_commit(tmp_path: Path,
                                                                                     published) -> None:
    value = passed(tmp_path.resolve())
    value["predecessor"]["published_commit"] = published
    with pytest.raises(ValueError, match="w5_qualification_host_binding_predecessor_published$"):
        parse(value)


def test_any_other_extra_predecessor_key_is_still_refused(tmp_path: Path) -> None:
    value = passed(tmp_path.resolve())
    value["predecessor"].update(published_commit=PUBLISHED, published_tree="2" * 40)
    with pytest.raises(ValueError, match="w5_qualification_host_binding_predecessor$"):
        parse(value)


def test_binding_bytes_must_match_the_reviewed_digest(tmp_path: Path) -> None:
    raw = enc(attempt(tmp_path.resolve()))
    for digest in (sha(raw + b" "), "sha256:" + sha(raw), sha(raw).upper()):
        with pytest.raises(ValueError, match="binding_digest"):
            parse_attempt_binding(raw, expected_sha256=digest)


def test_binding_is_read_from_a_private_directory_under_its_own_run_root(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    raw = enc(attempt(root))
    path = root / "private/binding.json"
    path.write_bytes(raw)
    assert read_attempt_binding(path, sha(raw)).sha256 == sha(raw)
    other = root / "elsewhere"
    other.mkdir(mode=0o700)
    (other / "binding.json").write_bytes(raw)
    with pytest.raises(ValueError, match="w5_qualification_host_binding_path"):
        read_attempt_binding(other / "binding.json", sha(raw))
    with pytest.raises(ValueError):
        read_attempt_binding(path, sha(raw + b"\n"))


def _repository(path: Path, files: dict[str, bytes]) -> Path:
    path.mkdir(parents=True)
    for name, raw in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_bytes(raw)
    for command in (("init", "-q"), ("add", "-A"),
                    ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "init")):
        subprocess.run(["git", *command], cwd=path, check=True, capture_output=True)
    return path.resolve()


def test_protect_requires_baseline_checkouts_and_a_clean_candidate(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    protected = _repository(root / "protected", {"a.txt": b"a"})
    source = _repository(root / "source", {"b.txt": b"b"})
    value = attempt(root)
    with pytest.raises(ValueError, match="w5_qualification_host_protected_empty$"):
        protect(parse(value), source)
    put(root, "private/protected-baseline.json", enc(state(protected)))
    assert ((root / "private/protected-baseline.json").stat().st_mode & 0o777) == 0o600
    value["protected_checkouts"] = [{"root": str(protected), "baseline": "private/protected-baseline.json"}]
    binding = parse(value)
    protect(binding, source)
    (protected / "a.txt").write_bytes(b"changed")
    with pytest.raises(ValueError, match="w5_qualification_host_protected_checkout"):
        protect(binding, source)
    (protected / "a.txt").write_bytes(b"a")
    (source / "untracked.txt").write_bytes(b"x")
    with pytest.raises(ValueError, match="w5_qualification_host_source_dirty"):
        protect(binding, source)
    nested = protected / "nested"
    nested.mkdir()
    value["protected_checkouts"] = [{"root": str(nested), "baseline": "private/protected-baseline.json"}]
    with pytest.raises(ValueError, match="w5_qualification_host_protected_toplevel"):
        protect(parse(value), source)


def test_put_writes_one_new_private_record_and_never_replaces_it(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    put(root, "evidence/RECORD.json", b"{}\n")
    assert (root / "evidence/RECORD.json").read_bytes() == b"{}\n"
    with pytest.raises(FileExistsError):
        put(root, "evidence/RECORD.json", b"{}\n")
    with pytest.raises(ValueError, match="w5_qualification_host_record_path"):
        put(root, "../escape.json", b"{}\n")


def test_head_blobs_are_git_object_identities(tmp_path: Path) -> None:
    repo = _repository(tmp_path / "repo", {"tools/a.py": b"A = 1\n", "docs/b.md": b"b"})
    blobs = head_blobs(repo)
    assert blobs == {"tools/a.py": git_blob_id(b"A = 1\n")}
    assert git(repo, "hash-object", "tools/a.py").decode().strip() == git_blob_id(b"A = 1\n")


def _module(name: str, path: Path) -> ModuleType:
    module = ModuleType(name)
    module.__file__ = str(path)
    return module


@pytest.fixture
def loaded(tmp_path: Path):
    root = tmp_path.resolve()
    repo, prefix = root / "repo", root / "prefix"
    (repo / "tools").mkdir(parents=True)
    (prefix / "lib").mkdir(parents=True)
    (repo / "tools/host.py").write_bytes(b"HOST = 1\n")
    (prefix / "lib/json.py").write_bytes(b"")
    modules = {"host": _module("host", repo / "tools/host.py"), "json": _module("json", prefix / "lib/json.py"),
               "sys": ModuleType("sys")}
    blobs = {"tools/host.py": git_blob_id(b"HOST = 1\n")}

    def verify(**changes):
        arguments = dict(modules=modules, dont_write_bytecode=True, blobs=blobs, prefixes={prefix},
                         pins={"tools/host.py": sha(b"HOST = 1\n")})
        return verify_loaded_sources(repo, **(arguments | changes))
    return repo, prefix, modules, verify


def test_loaded_sources_accept_head_repository_modules_and_interpreter_modules(loaded) -> None:
    *_, verify = loaded
    assert verify() == 1


def test_loaded_sources_refuse_drift_bytecode_foreign_origins_and_shadows(loaded) -> None:
    repo, prefix, modules, verify = loaded
    with pytest.raises(ValueError, match="w5_qualification_host_bytecode_writes"):
        verify(dont_write_bytecode=False)
    with pytest.raises(ValueError, match="w5_qualification_host_loaded_source_pins$"):
        verify(pins={})
    with pytest.raises(ValueError, match="loaded_source_unpinned:tools/host.py$"):
        verify(pins={"tools/other.py": sha(b"HOST = 1\n")})
    with pytest.raises(ValueError, match="loaded_source_pin:tools/host.py$"):
        verify(pins={"tools/host.py": sha(b"HOST = 2\n")})
    with pytest.raises(ValueError, match="loaded_source_head:tools/host.py"):
        verify(blobs={"tools/host.py": git_blob_id(b"HOST = 2\n")})
    with pytest.raises(ValueError, match="loaded_source_head:tools/host.py"):
        verify(blobs={})
    cache = Path(importlib.util.cache_from_source(str(repo / "tools/host.py")))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_bytecode:tools/host.py"):
        verify()
    cache.unlink()
    foreign = repo.parent / "scratch/tools/retrieval_files.py"
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_origin:retrieval_files"):
        verify(modules=modules | {"retrieval_files": _module("retrieval_files", foreign)})
    (repo / "src/test/unit").mkdir(parents=True)
    (repo / "src/test/unit/owner.py").write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_origin:owner"):
        verify(modules=modules | {"owner": _module("owner", repo / "src/test/unit/owner.py")})
    (prefix / "lib/host.py").write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_shadow:host"):
        verify(modules={"host": _module("host", prefix / "lib/host.py")})
    with pytest.raises(ValueError, match="loaded_source_empty"):
        verify(modules={"json": modules["json"]})


def test_loaded_sources_refuse_a_non_canonical_module_path(loaded) -> None:
    repo, _prefix, modules, verify = loaded
    alias = repo.parent / "alias"
    alias.symlink_to(repo)
    with pytest.raises(ValueError, match="loaded_source_path:host"):
        verify(modules=modules | {"host": _module("host", alias / "tools/host.py")})


def test_binding_document_shape_is_pinned(tmp_path: Path) -> None:
    assert BINDING_SCHEMA == "cloe-w5-native-qualification-attempt-binding-v3"
    assert PREDECESSOR_KINDS == ("refused", "passed", "failure_qualified")
    assert FAILURE_STAGES == {"before_observer": STAGES[:3], "after_observer": STAGES[:4]}
    assert BINDING_FIELDS == {"schema", "phase", "run_root", "mailbox", "projection", "projection_evidence",
                              "inputs", "predecessor", "protected_checkouts"}
    assert INPUT_FIELDS == {"owner", "publisher", "guest", "prior"}
    assert PREDECESSOR_FIELDS == {"kind", "phase", "terminal", "terminal_receipt", "intent", "projection", "source",
                                  "stages_approved", "refusal"}
    assert PREDECESSOR_OPTIONAL == {"published_commit"}
    value = json.loads(enc(attempt(tmp_path.resolve())))
    assert set(value) == BINDING_FIELDS and set(value["predecessor"]) == PREDECESSOR_FIELDS
