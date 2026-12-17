"""W5 recovery R2: the launch plan field and the launch allowance (spec sections 3.1, 7.6 and 8.1, item 6).

The plan's optional ``expected_measurement_sha256`` selects schema ``cloe-w5-matched-launch-v5`` and leaves every older
identity unchanged. ``run_matched_ranking`` is compared statement by statement with the ``43d6659c`` blob, read with
``git cat-file``, against the allowance pinned below; the inserted statements are checked against the section 3.1
allow-list. R8's carry-forward checker owns the release-time copy of these constants.
"""

import ast
from dataclasses import asdict, replace
import json
from pathlib import Path
import subprocess

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
import retrieval_w5_matched_floor as floor
from retrieval_w5_matched_inputs import InputCommitment
import retrieval_w5_matched_launch as launch
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from retrieval_w5_matched_rank_plan import decode_ranking_plan

_SPLIT = SplitRuntimeAuthority(PostgresAuthority("b" * 64, "rank_fixture"),
                               PostgresAuthority("c" * 64, "grade_fixture"), "d" * 64)
T10 = "T10_measurement_drift"


def _held_out(expected: str | None = None) -> MatchedLaunchPlan:
    return MatchedLaunchPlan(InputCommitment("synthetic-heldout-shape", "1" * 64, "2" * 64, "3" * 64, "4" * 64),
                             "held_out", "e" * 64, "f" * 64, MatchedRuntimeWitness(*("a" * 64 for _ in range(7))),
                             (1, 1), (1, 2), (1, 3), (1, 4), split_runtime=_SPLIT,
                             expected_measurement_sha256=expected)


def _legacy_identity(plan: MatchedLaunchPlan, schema: str, *, drop: tuple[str, ...]) -> str:
    fields = asdict(plan)
    for name in drop:
        del fields[name]
    return digest_json({"schema": schema, "plan": fields, "planned_slots": 72}).removeprefix("sha256:")


def test_the_plan_field_selects_schema_v5_and_leaves_older_identities_unchanged() -> None:
    plan = _held_out()
    assert plan.identity() == _legacy_identity(plan, "cloe-w5-matched-launch-v4",
                                               drop=("rank_config_sha256", "expected_measurement_sha256"))
    synthetic = replace(plan, mode="synthetic", split_runtime=None,
                        commitment=replace(plan.commitment, cohort="synthetic-matched"))
    assert synthetic.identity() == _legacy_identity(synthetic, "cloe-w5-matched-launch-v2", drop=(
        "rank_config_sha256", "split_runtime", "expected_measurement_sha256"))
    expected = replace(plan, expected_measurement_sha256="1" * 64)
    assert expected.identity() == _legacy_identity(expected, "cloe-w5-matched-launch-v5",
                                                   drop=("rank_config_sha256",)) != plan.identity()
    assert replace(plan, expected_measurement_sha256="2" * 64).identity() != expected.identity()
    for refused, code in (
        (replace(synthetic, expected_measurement_sha256="1" * 64), "launch_measurement_scope"),
        (replace(expected, split_runtime=None), "launch_measurement_scope"),
        (replace(plan, expected_measurement_sha256="sha256:" + "1" * 64), "digest"),
        (replace(plan, expected_measurement_sha256="1" * 63), "digest"),
    ):
        with pytest.raises(ValueError, match=f"matched_input:{code}$"):
            refused.identity()


def test_the_rank_plan_wire_carries_the_field_and_round_trips() -> None:
    for plan in (_held_out(), _held_out("1" * 64)):
        raw = canonical_bytes(asdict(plan))
        assert json.loads(raw)["expected_measurement_sha256"] == plan.expected_measurement_sha256
        assert decode_ranking_plan(raw, expected_plan_sha256=plan.identity(), mode="held_out") == plan
    # The unchanged decoder requires the dataclass's exact field set, so a pre-R2 wire is refused (recorded in R2).
    old = json.loads(canonical_bytes(asdict(_held_out())))
    del old["expected_measurement_sha256"]
    with pytest.raises(ValueError, match="rank_plan:missing_fields"):
        decode_ranking_plan(canonical_bytes(old), expected_plan_sha256=_held_out().identity(), mode="held_out")


_REPO = Path(launch.__file__).resolve().parents[1]
_LAUNCH = "tools/retrieval_w5_matched_launch.py"
# The closed name set R2 fixes for the inserted statements (spec section 3.1, launch allowance).
CLOSED_NAMES = frozenset({"detailed_verdict", "floor_conditions", "technical_conditions", "measurement_sha256",
                          "ranking_gate"})
_READ_NAMES = frozenset({"pair", "runtime", "plan", "expected_plan_sha256", "attempt", "Preflight", "FitObservation"})
_READ_ATTRIBUTES = frozenset({("runtime", "fit"), ("runtime", "baselines"), ("runtime", "postgres"),
                              ("plan", "expected_measurement_sha256"), ("attempt", "preflight")})
# Statement paths in run_matched_ranking: inserted ones by their H path, replaced ones by 43d6659c path -> H path.
_INSERTED = frozenset({(17,), (18, "body", 6, "body", 13, "body", 0), (18, "body", 6, "body", 13, "body", 1)})
_REPLACED = {
    (17, "body", 6, "body", 13, "body", 0): (18, "body", 6, "body", 13, "body", 2),  # the while -> one guarded if
    (17, "body", 7): (18, "body", 7),  # status mapping (43d6659c :271-280)
    (17, "finalbody", 0, "body", 1): (18, "finalbody", 0, "body", 1),  # cleanup override (:287-288)
    (17, "finalbody", 4): (18, "finalbody", 4),  # publish (:298-300)
}
_COMPOUND = (ast.If, ast.For, ast.While, ast.With, ast.Try)


def _old_source() -> str:
    return subprocess.run(("git", "-C", str(_REPO), "cat-file", "blob", f"43d6659c:{_LAUNCH}"),
                          check=True, capture_output=True, text=True).stdout


def _shell(node: ast.AST) -> str:
    """``ast.dump`` of a compound statement without its statement lists."""
    copy = ast.parse(ast.unparse(node)).body[0]
    for name in ("body", "orelse", "finalbody", "handlers"):
        if hasattr(copy, name):
            setattr(copy, name, [])
    return ast.dump(copy)


def _align(old: list, new: list, old_path: tuple, new_path: tuple, seen: dict) -> None:
    i = 0
    for j, statement in enumerate(new):
        here = new_path + (j,)
        if here in _INSERTED:
            seen["inserted"].append((here, statement))
            continue
        there = old_path + (i,)
        assert i < len(old), here
        if there in _REPLACED:
            assert _REPLACED[there] == here, there
            seen["replaced"][there] = (old[i], statement)
        elif ast.dump(old[i]) != ast.dump(statement):
            assert isinstance(statement, _COMPOUND) and type(statement) is type(old[i]), here
            assert _shell(old[i]) == _shell(statement), here
            for name in ("body", "orelse", "finalbody"):
                _align(getattr(old[i], name, []), getattr(statement, name, []), there + (name,), here + (name,), seen)
            for index, (a, b) in enumerate(zip(old[i].handlers if isinstance(old[i], ast.Try) else (),
                                               statement.handlers if isinstance(statement, ast.Try) else (),
                                               strict=True)):
                assert ast.dump(a.type) == ast.dump(b.type) and a.name == b.name  # type: ignore[arg-type]
                _align(a.body, b.body, there + ("handlers", index), here + ("handlers", index), seen)
        i += 1
    assert i == len(old), old_path


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)


def _calls(node: ast.AST) -> set[str]:
    names = set()
    for call in (item for item in ast.walk(node) if isinstance(item, ast.Call)):
        assert isinstance(call.func, (ast.Name, ast.Attribute))
        names.add(call.func.id if isinstance(call.func, ast.Name) else "." + call.func.attr)
    return names


def test_run_matched_ranking_stays_within_the_pinned_launch_allowance() -> None:
    old, new = ast.parse(_old_source()), ast.parse((_REPO / _LAUNCH).read_text())
    seen: dict = {"inserted": [], "replaced": {}}
    _align(_function(old, "run_matched_ranking").body, _function(new, "run_matched_ranking").body, (), (), seen)
    assert {path for path, _ in seen["inserted"]} == _INSERTED and set(seen["replaced"]) == set(_REPLACED)
    floor_names = {alias.asname or alias.name for node in new.body if isinstance(node, ast.ImportFrom)
                   and node.module == "retrieval_w5_matched_floor" for alias in node.names}
    assert floor_names == {"launch_preflight"}
    initializer = dict(seen["inserted"])[(17,)]
    assert isinstance(initializer, ast.Assign) and all(
        isinstance(value, ast.Constant) and value.value is None
        or isinstance(value, ast.Tuple) and not value.elts
        for value in initializer.value.elts)  # type: ignore[attr-defined]
    for _, statement in seen["inserted"]:
        assert isinstance(statement, ast.Assign) and len(statement.targets) == 1
        target = statement.targets[0]
        names = [target] if isinstance(target, ast.Name) else target.elts  # type: ignore[attr-defined]
        assert all(isinstance(name, ast.Name) for name in names) and {name.id for name in names} <= CLOSED_NAMES
        assert not any(isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, ast.Store)
                       for node in ast.walk(statement))
        assert _calls(statement.value) <= floor_names
        assert {node.id for node in ast.walk(statement.value) if isinstance(node, ast.Name)} <= (
            _READ_NAMES | CLOSED_NAMES | floor_names)
        for node in ast.walk(statement.value):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                assert node.value.id == "Preflight" or (node.value.id, node.attr) in _READ_ATTRIBUTES, ast.unparse(node)
    while_old, gate = seen["replaced"][(17, "body", 6, "body", 13, "body", 0)]
    assert isinstance(gate, ast.If) and isinstance(gate.test, ast.Name) and gate.test.id == "ranking_gate"
    assert gate.orelse == [] and len(gate.body) == 1 and ast.dump(gate.body[0]) == ast.dump(while_old)
    for path in ((17, "body", 7), (17, "finalbody", 0, "body", 1)):
        replaced = seen["replaced"][path][1]
        assert {type(node) for node in ast.walk(replaced) if isinstance(node, ast.stmt)} <= {ast.If, ast.Assign}
        assert {target.id for node in ast.walk(replaced) if isinstance(node, ast.Assign)  # type: ignore[attr-defined]
                for target in node.targets} == {"status"}
        assert _calls(replaced) <= {"all", "any", "sum"}
    old_publish, publish = seen["replaced"][(17, "finalbody", 4)]
    assert _calls(publish) <= _calls(old_publish) | {"sorted", "list"}
    runs = [node for node in ast.walk(new) if isinstance(node, ast.Attribute) and node.attr == "run_next"]
    assert len(runs) == 1 and runs[0] in set(ast.walk(gate))


def test_every_other_module_statement_of_launch_is_unchanged() -> None:
    """One added floor import; ``MatchedLaunchPlan`` gains only the field and its ``identity`` branch."""
    old, new = ast.parse(_old_source()), ast.parse((_REPO / _LAUNCH).read_text())
    added = [node for node in new.body if isinstance(node, ast.ImportFrom) and node.module == "retrieval_w5_matched_floor"]
    assert len(added) == 1 and [alias.name for alias in added[0].names] == ["launch_preflight"]
    body = [node for node in new.body if node is not added[0]]
    assert len(body) == len(old.body)
    for before, after in zip(old.body, body, strict=True):
        name = getattr(after, "name", None)
        if name == "run_matched_ranking":
            continue
        if name != "MatchedLaunchPlan":
            assert ast.dump(before) == ast.dump(after), name
            continue
        assert isinstance(before, ast.ClassDef) and isinstance(after, ast.ClassDef)
        assert [ast.dump(node) for node in before.decorator_list] == [ast.dump(node) for node in after.decorator_list]
        field = after.body[len(before.body) - 1]
        assert ast.unparse(field) == "expected_measurement_sha256: str | None = None"
        assert len(after.body) == len(before.body) + 1
        for old_node, new_node in zip(before.body[:-1], after.body[:-2], strict=True):
            assert ast.dump(old_node) == ast.dump(new_node)
        identity_old, identity_new = before.body[-1], after.body[-1]
        assert isinstance(identity_old, ast.FunctionDef) and isinstance(identity_new, ast.FunctionDef)
        assert ast.dump(identity_old.args) == ast.dump(identity_new.args)
        assert len(identity_new.body) == len(identity_old.body) + 1
        inserted = identity_new.body[-2]
        assert isinstance(inserted, ast.If) and ast.unparse(inserted.test) == "self.expected_measurement_sha256 is None"
        assert [ast.dump(node) for node in identity_old.body] == [
            ast.dump(node) for node in identity_new.body[:-2] + identity_new.body[-1:]]
    for nested in ("current", "rank"):
        olds = [ast.dump(node) for node in ast.walk(old) if isinstance(node, ast.FunctionDef) and node.name == nested]
        news = [ast.dump(node) for node in ast.walk(new) if isinstance(node, ast.FunctionDef) and node.name == nested]
        assert olds == news and len(news) == 1


def test_only_launch_calls_launch_preflight() -> None:
    """``T10`` is evaluated only for launch (spec section 4.1): no other ``tools/`` module names the entry point.

    R8's carry-forward allowances pin launch's inserted import as statement text, so that module may hold the name,
    but only inside string constants: it never imports, reads or calls it.
    """
    pinned = "tools/w5_recovery_carry_forward_allowances.py"
    users = sorted(path.relative_to(_REPO).as_posix() for path in (_REPO / "tools").rglob("*.py")
                   if "launch_preflight" in path.read_text(encoding="utf-8", errors="replace"))
    assert users == ["tools/retrieval_w5_matched_floor.py", _LAUNCH, pinned]
    tree = ast.parse((_REPO / pinned).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        assert not (isinstance(node, ast.Name) and node.id == "launch_preflight")
        assert not (isinstance(node, ast.Attribute) and node.attr == "launch_preflight")
        assert not (isinstance(node, ast.alias) and "launch_preflight" in node.name)
    assert any(isinstance(node, ast.Constant) and isinstance(node.value, str) and "launch_preflight" in node.value
               for node in ast.walk(tree))
    assert floor.T10_MEASUREMENT_DRIFT == T10 and T10 not in floor.TECHNICAL_CONDITIONS
