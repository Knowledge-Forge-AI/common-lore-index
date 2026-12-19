"""W5 recovery R5b3: the diagnostic-only publication composition (R5b2 ruling S1; spec 5.2, G.10 readings R3, R8).

The AST bound: each composition function, unparsed without its docstring, equals the frozen function's unparse after
exactly the listed substitutions and line removals, and nothing else. W5REC-R11 adds the plan's schema and ``kind``
substitution and the diagnostic child command (``_PLAN``), and bounds ``diagnostic_publisher_command`` against the
frozen ``publisher_command``. The behavioural tests run the composition for
real on generated archives (SQLite publication included) with the nsenter PostgreSQL child replaced by the same fake
the frozen publisher's own unit test uses (spec G.10 reading R7: the real child needs the Linux host).
"""

import ast
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any

import pytest

import w5_heldout_catalog_publisher as frozen_publisher
import w5_preflight_diagnostic_composition as composition
from w5_generated_postgres_bootstrap import GRADE_LOGIN, GeneratedCredentials
from w5_generated_postgres_publication import GeneratedPostgresPublication, publish_generated_postgres_result
from w5_heldout_publisher_child import PLAN_NAME, REPORT_DIR
from w5_preflight_diagnostic_publisher import DIAGNOSTIC_BOOTSTRAP, DIAGNOSTIC_SCHEMA
from w5_preflight_diagnostic_controller import GuestOwner, guest_root
import w5_heldout_study_inputs as study
from w5_synthetic_matched_archives import PUBLIC, _make_generated_archives

_REPO = Path(__file__).resolve().parents[5]
_FROZEN = {
    "publish_catalog": "tools/w5_heldout_catalog_publisher.py",
    "bind_operational_catalog_publisher": "tools/w5_heldout_catalog_publisher.py",
    "publisher_command": "tools/w5_heldout_catalog_publisher.py",
    "stage_heldout_study_inputs": "tools/w5_heldout_study_inputs.py",
    "prepare_generated_role_configurations": "tools/w5_generated_role_config.py",
}
# W5REC-R11: the sealed plan names the diagnostic schema and its publication kind, and the child is the diagnostic one.
_PLAN = (("'schema': SCHEMA, ",
          "'schema': DIAGNOSTIC_SCHEMA, 'kind': diagnostic_publication_kind(bodies.commitment), "),
         ("publisher_command(", "diagnostic_publisher_command("))
_CALLS = (("stage_heldout_study_inputs(", "stage_diagnostic_study_inputs("),
          ("prepare_generated_role_configurations(", "prepare_rank_role_configuration("),
          (", grade_root=mounts['grade']['/postgres-config']", ""), *_PLAN)
# (frozen function, composition function, substitutions, removed frozen lines): the whole permitted difference.
_BOUNDS = (
    ("publish_catalog", "publish_catalog", _CALLS, ()),
    ("bind_operational_catalog_publisher", "bind_diagnostic_catalog_publisher",
     (*_CALLS, ("OperationalProvisioning", "DiagnosticProvisioning")), ()),
    # W5REC-R11: the child command differs only in the bootstrap it starts.
    ("publisher_command", "diagnostic_publisher_command", (("BOOTSTRAP,", "DIAGNOSTIC_BOOTSTRAP,"),), ()),
    ("stage_heldout_study_inputs", "stage_diagnostic_study_inputs", (
        ("evaluator, grader = (mounts['rank']['/evaluator'], mounts['grade']['/grader'])",
         "evaluator = mounts['rank']['/evaluator']"),
        ("mounts['grade']['/evaluator'].samefile(evaluator) and (not any((path.samefile(grader) for path in "
         "mounts['rank'].values()))) and all((not any(path.iterdir()) for path in (evaluator, grader, captured)))",
         "set(mounts) == {'rank'} and all((not any(path.iterdir()) for path in (evaluator, captured)))"),
    ), ("grading = read(GRADE_SOURCE, max_bytes=_ARCHIVE_LIMIT, expected_sha256='sha256:' + "
        "commitment.grading_sha256)",
        "bind_guest_member_publisher(grader, **publisher)(GRADE_MEMBER, grading)")),
    ("prepare_generated_role_configurations", "prepare_rank_role_configuration", (
        (", grade_root: Path", ""),
        ("not rank_root.samefile(grade_root) and (not any(rank_root.iterdir())) and (not any(grade_root.iterdir()))",
         "not any(rank_root.iterdir())"),
        (", (GRADE_LOGIN, credentials.grade, grade_root))", ",)"),
        ("rank, grade = results", "rank, = results"),
        ("{'rank': rank, 'grade': grade}", "{'rank': rank}"),
    ), ()),
)


def _function(path: Path, name: str) -> list[str]:
    found = [node for node in ast.walk(ast.parse(path.read_text())) if isinstance(node, ast.FunctionDef)
             and node.name == name]
    assert len(found) == 1, name
    node = copy.deepcopy(found[0])
    if isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
        node.body = node.body[1:]
    node.name = "bounded"
    return ast.unparse(node).splitlines()


@pytest.mark.parametrize(("frozen", "diagnostic", "substitutions", "removed"), _BOUNDS)
def test_each_function_differs_from_the_frozen_one_only_as_the_ruling_allows(
    frozen: str, diagnostic: str, substitutions: tuple, removed: tuple,
) -> None:
    lines = _function(_REPO / _FROZEN[frozen], frozen)
    for line in removed:
        matches = [index for index, value in enumerate(lines) if value.strip() == line]
        assert len(matches) == 1, line
        del lines[matches[0]]
    text = "\n".join(lines)
    for old, new in substitutions:
        assert old in text, old
        text = text.replace(old, new)
    assert _function(_REPO / "tools/w5_preflight_diagnostic_composition.py", diagnostic) == text.splitlines()


def test_diagnostic_provisioning_is_exactly_the_seven_fields_the_body_reads() -> None:
    tree = ast.parse((_REPO / "tools/w5_heldout_catalog_publisher.py").read_text())
    read = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name) and node.value.id == "provisioning"}
    assert read == set(composition.DiagnosticProvisioning.__dataclass_fields__)
    assert len(read) == 7


def test_the_frozen_publisher_is_not_imported_for_its_grade_paths() -> None:
    names = {alias.name for node in ast.walk(ast.parse((_REPO / "tools/w5_preflight_diagnostic_composition.py")
                                                         .read_text()))
             if isinstance(node, ast.ImportFrom) for alias in node.names}
    assert not {"stage_heldout_study_inputs", "prepare_generated_role_configurations", "GRADE_SOURCE", "GRADE_MEMBER",
                "GRADE_LOGIN", "bind_operational_catalog_publisher"} & names


class Run:
    """A diagnostic publication on generated archives; the custody directory holds only ``evaluator.tar``."""

    def __init__(self, tmp_path: Path) -> None:
        base = tmp_path.resolve()
        self.uid, self.gid = os.getuid(), os.getgid()
        custody, work = base / "custody", base / "work"
        work.mkdir(mode=0o700)
        self.commitment = _make_generated_archives("fabricated-heldout").write(custody, include_grade=False)
        custody.chmod(0o700)
        assert study.EVALUATOR_SOURCE == "evaluator.tar"
        info = custody.lstat()
        self.custody = custody
        self.provisioning = composition.DiagnosticProvisioning(
            work, custody, (info.st_dev, info.st_ino), self.commitment, "sha256:" + "c" * 64, Path("/usr/bin/psql"),
            Path("/usr/bin/nsenter"))
        parent = base / "publication"
        parent.mkdir(mode=0o700)
        owner = GuestOwner(self.uid, self.gid)
        self.mounts = {"rank": {name: guest_root(parent, name.strip("/"), owner) for name in
                                ("/evaluator", "/publications", "/postgres-config")}}
        self.credentials = GeneratedCredentials(publisher="a" * 48, rank="b" * 48, grade="e" * 48)
        self.reads: list[str] = []
        self.plans: list[dict[str, Any]] = []
        self.base = base

    def run_publisher(self, **kwargs: Any) -> None:
        self.plans.append(json.loads((kwargs["work_root"] / PLAN_NAME).read_bytes()))
        assert kwargs["command"][4] == DIAGNOSTIC_BOOTSTRAP
        publish_generated_postgres_result(
            GeneratedPostgresPublication(study.HELDOUT_GRAPH, "f" * 64, b'{"fixture":"catalog"}'),
            kwargs["work_root"] / REPORT_DIR)

    def publish(self, monkeypatch: pytest.MonkeyPatch, mounts: dict | None = None):
        original = composition.read_pinned_root

        def recorded(*args: Any, **kwargs: Any):
            context = original(*args, **kwargs)

            class Reader:
                def __enter__(inner):
                    read = context.__enter__()

                    def tracked(name: str, **options: Any) -> bytes:
                        self.reads.append(name)
                        return read(name, **options)
                    return tracked

                def __exit__(inner, *exc: Any) -> Any:
                    return context.__exit__(*exc)
            return Reader()

        monkeypatch.setattr(composition, "read_pinned_root", recorded)
        bound = composition.bind_diagnostic_catalog_publisher(provisioning=self.provisioning, inspect=lambda _i: {},
                                                              run_publisher=self.run_publisher)
        return bound(prepared=None, database=None, route=None, mounts=mounts or self.mounts,
                     credentials=self.credentials, catalog_identity="sha256:" + "c" * 64, guest_uid=self.uid,
                     guest_gid=self.gid)


def test_the_composition_publishes_with_no_grade_custody_and_writes_no_grade_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = Run(tmp_path)
    assert sorted(path.name for path in run.custody.iterdir()) == [study.EVALUATOR_SOURCE]
    catalog = run.publish(monkeypatch)
    assert catalog.commitment == run.commitment and set(catalog.database_roles) == {"rank"}
    assert run.reads == [study.EVALUATOR_SOURCE]
    # W5REC-R11: the sealed plan is the diagnostic schema; a held-out (here fabricated) cohort is kind operational.
    plan, = run.plans
    assert plan["schema"] == DIAGNOSTIC_SCHEMA and plan["kind"] == "operational"
    assert sorted(path.name for path in run.mounts["rank"]["/postgres-config"].iterdir()) == [
        "body.cloe.toml", "pgpass.secret"]
    assert (run.mounts["rank"]["/postgres-config"] / "pgpass.secret").read_bytes() == b"b" * 48
    assert sha256((run.mounts["rank"]["/evaluator"] / "matched-evaluator.tar").read_bytes()).hexdigest() \
        == run.commitment.evaluation_sha256
    assert sorted(path.name for path in (run.provisioning.work_root / "captured").iterdir()) == sorted(PUBLIC)
    # No grade configuration, credential or archive anywhere the composition wrote.
    for path in run.base.rglob("*"):
        if path.is_file() and path.parent != run.custody:
            raw = path.read_bytes()
            assert GRADE_LOGIN.encode() not in raw and b"e" * 48 not in raw, path


def test_the_frozen_composition_would_need_grade_custody(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The reason for S1: on the same custody directory the frozen study-inputs step refuses."""
    run = Run(tmp_path)
    grade = run.base / "grade-roots"
    grade.mkdir(mode=0o700)
    mounts = {"rank": run.mounts["rank"], "grade": {"/evaluator": run.mounts["rank"]["/evaluator"],
                                                    "/grader": grade}}
    with pytest.raises(Exception):
        study.stage_heldout_study_inputs(source=run.custody, source_identity=run.provisioning.cohort_inputs_identity,
                                         mounts=mounts, captured=run.provisioning.work_root,
                                         commitment=run.commitment, guest_uid=run.uid, guest_gid=run.gid)


@pytest.mark.parametrize("change", ["grade_label", "occupied", "overlap"])
def test_the_root_isolation_checks_refuse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str) -> None:
    run = Run(tmp_path)
    mounts: dict[str, dict[str, Path]] = {"rank": dict(run.mounts["rank"])}
    if change == "grade_label":
        mounts["grade"] = {"/grader": run.base / "publication"}
    elif change == "occupied":
        (mounts["rank"]["/evaluator"] / "stale").write_bytes(b"x")
    else:
        mounts["rank"]["/publications"] = run.provisioning.work_root
    with pytest.raises(ValueError, match="w5_heldout_study_input_roots|w5_heldout_publisher_root"):
        run.publish(monkeypatch, mounts)


def test_the_rank_configuration_refuses_an_occupied_root(tmp_path: Path) -> None:
    root = tmp_path / "rank"
    root.mkdir(mode=0o700)
    (root / "stale").write_bytes(b"x")
    template = b'[storage]\nbackend = "postgresql"\n'
    with pytest.raises(ValueError):
        composition.prepare_rank_role_configuration(
            template, template_sha256=sha256(template).hexdigest(), rank_root=root,
            credentials=GeneratedCredentials(publisher="a" * 48, rank="b" * 48, grade="c" * 48),
            guest_uid=os.getuid(), guest_gid=os.getgid())


def test_the_frozen_publisher_is_unchanged_by_the_diagnostic() -> None:
    operational: object = frozen_publisher.bind_operational_catalog_publisher
    assert operational is not composition.bind_diagnostic_catalog_publisher
    assert "grade_root" in frozen_publisher.prepare_generated_role_configurations.__code__.co_varnames
