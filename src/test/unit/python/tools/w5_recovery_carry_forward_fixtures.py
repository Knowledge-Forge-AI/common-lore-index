"""File sets for the W5 carry-forward check's generated repositories (W5 recovery spec 8.1 and 9, item 12).

Three trees are built: ``base`` (``43d6659c``'s stand-in), ``inv4`` (the ADR 0245 changes) and ``head`` (an R-phase H
that passes every item). The frozen functions are small stand-ins with the production module and function names,
except ``w5_static_import_closure.py`` and ``retrieval_evaluation_context_custody.py``, which are the real
``43d6659c`` blobs. The four item 6 modules are the real ``43d6659c`` and HEAD blobs of this clone, so the production
allowances are exercised on the real change. Each tree is a ``{path: bytes}`` mapping; a test edits a copy.
"""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import subprocess

from w5_recovery_carry_forward_profile import ADR_0245_TABLE, INV_COHORTS, PUBLICATION_PROGRAM, RECORDED_MEMBER

CLONE = Path(__file__).resolve().parents[5]
BASE_COMMIT = "43d6659c2cf4843b4bc9f41ed69999ef3203efbe"
MAP = "tools/w5_role_sources/source-map-v1.json"
CENSUS = "tools/w5_native_qualification_host_closure.json"
INVENTORY = "tools/ci/python_retention_inventory.json"
OVERLAY = "tools/w5_role_sources/rank/retrieval_w5_matched_postgres.py"
TEMPLATE = "tools/w5_role_templates/rank-entry.template"
SUCCESSOR = "tools/run_w5_heldout_successor.py"
EVIDENCE_OWNER = "tools/w5_rank_evidence_custody.py"


def clone_blob(revision: str, path: str) -> bytes:
    """A blob of this clone; the generated repositories need ``43d6659c`` and HEAD present (refused, not skipped)."""
    done = subprocess.run(("git", "-C", str(CLONE), "cat-file", "blob", f"{revision}:{path}"), capture_output=True)
    if done.returncode != 0:
        raise AssertionError(f"w5 carry-forward fixtures need {revision}:{path} in this clone")
    return done.stdout


def _py(text: str) -> bytes:
    return (text.strip("\n") + "\n").encode()


_MAIN = "src/main/python/common_lore_index/"
_SUPPORT = "src/test/support/python/common_lore_index_test_support/"
_FLOOR_MAIN = ("ops/lexical_publication", "retrieval/lexical_envelopes", "retrieval/lexical_policy",
               "retrieval/projection_policy", "retrieval/query_contracts")
_T_IMPORTS = "\n".join(f"import common_lore_index.{name.replace('/', '.')}" for name in _FLOOR_MAIN)
# tools/ stand-ins that are rank, grade and owner keys (every tools/ member of the item 5 rank view, and more).
ROLE_TOOLS = (
    "retrieval_w5_matched_baselines", "retrieval_w5_matched_postgres", "retrieval_w5_matched_exact",
    "retrieval_w5_matched_publications", "retrieval_w5_matched_worker_queries", "retrieval_w5_matched_vector_read",
    "retrieval_w5_matched_observer", "retrieval_w5_matched_attempt", "retrieval_w5_matched_launch",
    "retrieval_supplement_primitives", "retrieval_w5_matched_design", "retrieval_w5_matched_inputs",
    "retrieval_w5_matched_journal", "retrieval_w5_matched_grading_handoff", "retrieval_w5_matched_grade_plan",
    "retrieval_w5_matched_grade_process", "retrieval_w5_matched_grading", "w5_guest_mount_policy",
    "w5_rank_custody_envelope", "w5_role_command_envelope", "w5_matched_vector_batch",
    "w5_rank_existing_study_role_read",
)
OWNER_ONLY = "tools/w5_heldout_qualification_owner.py"


def base_files() -> dict[str, bytes]:
    files = {
        "pyproject.toml": b"[project]\nname = 'generated'\n",
        "src/main/resources/schema.sql": b"select 1;\n",
        "src/test/fixtures/sample.json": b"{}\n",
        _MAIN + "__init__.py": b"",
        _MAIN + "ops/__init__.py": b"",
        _MAIN + "retrieval/__init__.py": b"",
        _MAIN + "storage_extra.py": _py('"""A product module outside both T closures."""'),
        _SUPPORT + "__init__.py": b"",
        _SUPPORT + "retrieval_evaluation_fixture.py": _py("MIXED_V1_FIXTURE_ROOT = None"),
        "tools/retrieval_w5_matched_inputs.py": _py('''
def require_match(condition, code):
    if not condition:
        raise ValueError(f"matched_input:{code}")
'''),
        "tools/w5_static_import_closure.py": clone_blob(BASE_COMMIT, "tools/w5_static_import_closure.py"),
        "tools/retrieval_evaluation_context_custody.py": clone_blob(
            BASE_COMMIT, "tools/retrieval_evaluation_context_custody.py"),
        "tools/retrieval_evaluation_source_closure.py": _py('''
import hashlib


def candidate_source_files(repo_root):
    paths = sorted((repo_root / "tools").glob("retrieval_evaluation*.py")) + [repo_root / "pyproject.toml"]
    return {path.relative_to(repo_root).as_posix(): path.read_bytes() for path in sorted(paths)}


def source_digests(files):
    return {rel: "sha256:" + hashlib.sha256(data).hexdigest() for rel, data in files.items()}
'''),
        "tools/retrieval_evaluation_w2_closure.py": _py('''
from retrieval_evaluation_source_closure import candidate_source_files
from w5_static_import_closure import static_closure

W2_ROOTS = ("tools", "src/main/python", "src/test/support/python")
W2_ENTRIES = ("retrieval_evaluation_w2_closure", "retrieval_evaluation_w2_cohort")


def matched_closure(repo):
    files = dict(candidate_source_files(repo))
    files.update(static_closure(repo, W2_ROOTS, W2_ENTRIES))
    return dict(sorted(files.items()))
'''),
        "tools/retrieval_evaluation_w2_cohort.py": _py('''
"""The W2 cohort stand-in."""
from retrieval_w5_matched_inputs import require_match
'''),
        "tools/retrieval_w4_helper.py": _py('"""Reached only from a W4 entry."""'),
        "tools/retrieval_evaluation_context.py": _py("import retrieval_evaluation_context_custody\nimport "
                                                     "retrieval_w4_helper"),
        "tools/w5_heldout_publication_inputs.py": program_module(False),
        "tools/run_w5_heldout_primary.py": _py("import w5_heldout_publication_inputs"),
        "tools/w5_heldout_publisher_child.py": _py("\n".join(
            f"import {Path(path).stem}" for path in PUBLICATION_PROGRAM if Path(path).stem != "w5_heldout_publisher_child")),
        TEMPLATE: b"rank entry template\n",
        OVERLAY: _py(f"import w5_matched_vector_batch\nimport w5_rank_existing_study_role_read\n{_T_IMPORTS}"),
        "tools/ci/semgrep.yml": b"paths:\n  - tools/ci/python_retention_cohorts.py\n  - tools/w5_heldout_role_staging.py\n",
        "docs/specs/cloe-w5-matched-heldout-v1.md": b"# The frozen protocol\n",
        "docs/notes.md": b"# Notes\n",
        "src/test/unit/python/tools/w5_existing.unit.test.py": _py("def test_nothing():\n    pass"),
    }
    files |= {_MAIN + name + ".py": _py(f'"""{name} stand-in."""') for name in _FLOOR_MAIN}
    files |= {path: _py(f'"""{Path(path).stem} stand-in."""') for path in PUBLICATION_PROGRAM
              if path != "tools/w5_heldout_publisher_child.py"}
    for name in ROLE_TOOLS:
        files.setdefault(f"tools/{name}.py", _py(f'"""{name} stand-in."""'))
    files[OWNER_ONLY] = _py('"""An owner-only key."""')
    files["tools/retrieval_w5_matched_postgres.py"] = _py(f"import retrieval_w5_matched_inputs\n{_T_IMPORTS}")
    files["tools/retrieval_w5_matched_baselines.py"] = _py("import retrieval_w5_matched_attempt")
    files["tools/retrieval_w5_matched_exact.py"] = _py(
        "import retrieval_w5_matched_publications\nimport retrieval_supplement_primitives\n"
        "import retrieval_w5_matched_design")
    for name in ("attempt", "launch"):
        files[f"tools/retrieval_w5_matched_{name}.py"] = clone_blob(BASE_COMMIT, f"tools/retrieval_w5_matched_{name}.py")
    files["tools/w5_native_rank_worker.py"] = clone_blob(BASE_COMMIT, "tools/w5_native_rank_worker.py")
    files |= {path: _py(f'"""Table path {Path(path).name} before INV2."""') for path, status in ADR_0245_TABLE.items()
              if status == "M"}
    files[INVENTORY] = inventory(base_inventory())
    files[MAP] = source_map(files)
    files[CENSUS] = census(files)
    return files


def program_module(successor: bool) -> bytes:
    entries = '"run_w5_heldout_primary", "w5_heldout_publisher_child"' + (', "run_w5_heldout_successor"' * successor)
    return _py(f'''
from hashlib import sha256

from w5_static_import_closure import static_closure

PUBLICATION_PROGRAM = {PUBLICATION_PROGRAM!r}
PROGRAM_ROOTS = ("tools", "src/main/python")
PROGRAM_ENTRIES = ({entries})
OPERATIONAL_DATA = ("{MAP}", "{TEMPLATE}")


def read_publication_program(repo):
    members = static_closure(repo, PROGRAM_ROOTS, PROGRAM_ENTRIES)
    members.update({{member: (repo / member).read_bytes() for member in OPERATIONAL_DATA}})
    return {{member: sha256(members[member]).hexdigest() for member in sorted(members)}}
''')


def inv4_files(base: dict[str, bytes]) -> dict[str, bytes]:
    files = dict(base)
    for path, status in ADR_0245_TABLE.items():
        files[path] = _py(f'"""Table path {Path(path).name} at INV4 ({status})."""')
    document = json.loads(base[INVENTORY])
    document["files"][1:1] = [file_entry(path) for path in sorted(p for p, s in ADR_0245_TABLE.items() if s == "A")]
    record = next(record for record in document["cohorts"] if record["id"] == "tools-ci.python_retention")
    record["members"] = sorted([*record["members"], RECORDED_MEMBER])
    for identifier in INV_COHORTS:
        if identifier.startswith("src-test-unit-python-tools-ci."):
            members = ["src/test/unit/python/tools/ci/" + identifier.split(".", 1)[1] + ".py"]
        else:
            members = sorted(path for path, status in ADR_0245_TABLE.items()
                             if status == "A" and "retrieval_evaluation_w2_" in path)
        document["cohorts"].append(cohort(identifier, members))
    document["cohorts"].sort(key=lambda record: record["id"])
    files[INVENTORY] = inventory(document)
    files["docs/adr/0245.md"] = b"# ADR 0245\n"
    return files


def head_files(inv4: dict[str, bytes]) -> dict[str, bytes]:
    """A passing H: the real item 6 changes, R-phase additions, re-pinned map and census, added inventory records."""
    files = dict(inv4)
    for name in ("attempt", "launch", "floor"):
        files[f"tools/retrieval_w5_matched_{name}.py"] = clone_blob("HEAD", f"tools/retrieval_w5_matched_{name}.py")
    files["tools/w5_native_rank_worker.py"] = clone_blob("HEAD", "tools/w5_native_rank_worker.py")
    files["tools/w5_heldout_publication_inputs.py"] = program_module(True)
    files[SUCCESSOR] = _py("import w5_heldout_publication_inputs\nimport w5_recovery_review")
    files["tools/w5_recovery_review.py"] = _py('"""An R-phase module reached only by the successor."""')
    files[EVIDENCE_OWNER] = _py('"""A new owner-only key."""')
    files[OWNER_ONLY] = _py('"""Owner key changed by R2."""')
    files["src/test/unit/python/tools/w5_recovery_review.unit.test.py"] = _py("def test_nothing():\n    pass")
    files["docs/notes.md"] = b"# Notes\n\nR-phase notes.\n"
    added = sorted(("tools/retrieval_w5_matched_floor.py", SUCCESSOR, "tools/w5_recovery_review.py", EVIDENCE_OWNER,
                    "src/test/unit/python/tools/w5_recovery_review.unit.test.py"))
    document = json.loads(inv4[INVENTORY])
    document["files"].extend(file_entry(path) for path in added)
    document["cohorts"] += [cohort("m-generated.r_phase.test_owners", [added[0]]),
                            cohort("zzzzzzzzzzzz.generated_r.tools", added[1:])]
    document["cohorts"].sort(key=lambda record: record["id"])
    files[INVENTORY] = inventory(document)
    files[MAP] = source_map(files, head=True)
    files[CENSUS] = census(files)
    return files


def file_entry(path: str) -> dict:
    return {"path": path, "root": "tools" if path.startswith("tools/") else "test_owners", "status": "active",
            "rationale": f"Generated entry for {path}."}


def cohort(identifier: str, members: list[str]) -> dict:
    return {"admission": "admitted", "governing_profile": "clean", "id": identifier, "members": sorted(members),
            "rationale": "Generated.", "root": "tools"}


def base_inventory() -> dict:
    paths = ["pyproject.toml", "tools/retrieval_evaluation_w2_cohort.py", "tools/w5_heldout_qualification_owner.py",
             *sorted(path for path, status in ADR_0245_TABLE.items() if status == "M")]
    return {
        "cohort_schema": 1, "decompositions": [], "dynamic_boundaries": [], "dynamic_schema": 1,
        "historical_revise10_counts": {}, "metadata": {"generated": True}, "schema": "generated-inventory",
        "version": 1, "files": [file_entry(path) for path in paths],
        "cohorts": [cohort("adr0223.generated", ["tools/retrieval_evaluation_w2_cohort.py"]),
                    cohort("tools-ci.python_retention", sorted(
                        path for path in ADR_0245_TABLE if path.startswith("tools/ci/") and ADR_0245_TABLE[path] == "M")),
                    cohort("zz.generated.last", ["pyproject.toml"])],
    }


def inventory(document: dict) -> bytes:
    return json.dumps(document, indent=2).encode() + b"\n"


def _digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def source_map(files: dict[str, bytes], *, head: bool = False, owner_extra: tuple[str, ...] = ()) -> bytes:
    tools = [f"tools/{name}.py" for name in ROLE_TOOLS] + (["tools/retrieval_w5_matched_floor.py"] if head else [])
    origin = {path: OVERLAY if path == "tools/retrieval_w5_matched_postgres.py" else path for path in tools}
    shared = {path: {"sha256": _digest(files[origin[path]]), "tracked_origin": origin[path]} for path in tools}
    installed = {"installed/" + path.removeprefix("src/main/python/"): {
        "artifact_source": "release_wheel", "sha256": _digest(raw)}
        for path, raw in files.items() if path.startswith("src/main/python/")}
    worker = "tools/w5_native_rank_worker.py"
    owners = [OWNER_ONLY] + [EVIDENCE_OWNER] * head + list(owner_extra)
    roles = {
        "rank": shared | installed | {worker: {"sha256": _digest(files[worker]), "tracked_origin": worker}},
        "grade": dict(shared) | installed,
        "owner": shared | installed | {path: {"sha256": _digest(files[path]), "tracked_origin": path} for path in owners},
        "model": {"retrieval_w5_matched_inputs.py": {"sha256": _digest(files["tools/retrieval_w5_matched_inputs.py"]),
                                                     "tracked_origin": "tools/retrieval_w5_matched_inputs.py"}},
    }
    pins = {role: _digest(json.dumps(entries, sort_keys=True).encode()) for role, entries in roles.items()}
    document = {"base_head": ("2" if head else "1") * 40, "manifest_sha256": pins, "roles": roles,
                "schema": "cloe-w5-role-source-map-v1"}
    return json.dumps(document, indent=2, sort_keys=True).encode() + b"\n"


def census(files: dict[str, bytes]) -> bytes:
    members = {path: _digest(raw) for path, raw in files.items()
               if path.startswith("tools/") and path.endswith(".py") and "/ci/" not in path and path.count("/") == 1}
    document = {"entries": ["run_w5_generated_qualification"], "members": members, "roots": ["tools"],
                "schema": "generated-census"}
    return json.dumps(document, indent=2, sort_keys=True).encode() + b"\n"
