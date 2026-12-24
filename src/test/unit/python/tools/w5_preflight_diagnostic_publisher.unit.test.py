"""W5REC-R11: the diagnostic's scoped PostgreSQL publication entry and child (spec 5.2, 8.3 finding, Appendix K).

At H2 NATIVE10-C ran on the generated native-qualification cohort and the frozen child refused it in
``prepare_heldout_postgres_publication``. The R5b tests missed it because they faked the whole publisher. Here the
real composition runs on NATIVE10-C's own commitment and its sealed plan runs through the real diagnostic child and
the real prepare entry, up to the first psql call (a recording fake). The text bounds tie the child to the frozen one;
the refusal tests keep the operational path's guard and refuse every tampered plan.
"""

import ast
import copy
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_inputs import InputCommitment
from w5_generated_diagnostic_qualification import diagnostic_commitment
from w5_generated_postgres_bootstrap import GeneratedCredentials, PUBLISHER_LOGIN, STUDY_DATABASE
from w5_heldout_cohort_markers import NATIVE_QUALIFICATION_COHORT
from w5_owned_postgres_network import OwnedNetwork
from w5_preflight_diagnostic_controller import GuestOwner, guest_root
from w5_preflight_diagnostic_refusal import CHILD_REFUSAL_MEMBER, CHILD_REFUSAL_SCHEMA, RelayedRefusal, refusal_code
from w5_synthetic_matched_archives import _make_generated_archives, make_native_qualification_archives, synthetic_tar
import w5_generated_postgres_publication as publication
import w5_heldout_publisher_child as frozen
import w5_preflight_diagnostic_composition as composition
import w5_preflight_diagnostic_publisher as diagnostic

_REPO = Path(__file__).resolve().parents[5]
CATALOG = "sha256:" + "c" * 64
DRY = InputCommitment("synthetic-matched", *("1" * 64,) * 4)
# (frozen function, diagnostic function, substitutions): the whole permitted text difference.
_BOUNDS = (
    ("run_heldout_publisher_child", "run_diagnostic_publisher_child", (
        ("PLAN_FIELDS,", "DIAGNOSTIC_PLAN_FIELDS,"),
        ("plan['schema'] == SCHEMA", "plan['schema'] == DIAGNOSTIC_SCHEMA"),
        ("prepare_heldout_postgres_publication(fixture, HELDOUT_BODY_IDENTITY, commitment=",
         "prepare_diagnostic_postgres_publication(fixture, HELDOUT_BODY_IDENTITY, kind=plan['kind'], commitment="),
    )),
    ("main", "main", (("run_heldout_publisher_child(", "run_diagnostic_publisher_child("),)),
)


def _function(path: Path, name: str) -> str:
    found = [node for node in ast.walk(ast.parse(path.read_text())) if isinstance(node, ast.FunctionDef)
             and node.name == name]
    assert len(found) == 1, name
    node = copy.deepcopy(found[0])
    if isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
        node.body = node.body[1:]
    node.name = "bounded"
    return ast.unparse(node)


@pytest.mark.parametrize(("frozen_name", "name", "substitutions"), _BOUNDS)
def test_the_child_differs_from_the_frozen_child_only_as_listed(frozen_name: str, name: str, substitutions) -> None:
    text = _function(_REPO / "tools/w5_heldout_publisher_child.py", frozen_name)
    for old, new in substitutions:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    assert _function(_REPO / "tools/w5_preflight_diagnostic_publisher.py", name) == text


def test_the_bootstrap_and_plan_differ_only_in_the_module_the_schema_and_the_kind() -> None:
    assert diagnostic.DIAGNOSTIC_BOOTSTRAP == frozen.BOOTSTRAP.replace(
        "from w5_heldout_publisher_child import main\nmain()\n",
        "from w5_preflight_diagnostic_publisher import relay_main\nrelay_main()\n")
    assert diagnostic.DIAGNOSTIC_BOOTSTRAP != frozen.BOOTSTRAP
    assert diagnostic.DIAGNOSTIC_PLAN_FIELDS == (*frozen.PLAN_FIELDS, "kind")
    assert diagnostic.DIAGNOSTIC_SCHEMA != frozen.SCHEMA and diagnostic.KINDS == ("native10c", "operational")


def test_the_frozen_publication_files_never_name_the_diagnostic_entry() -> None:
    for path in ("tools/w5_heldout_publisher_child.py", "tools/w5_generated_postgres_publication.py",
                 "tools/w5_heldout_catalog_publisher.py"):
        text = (_REPO / path).read_text()
        assert "w5_preflight_diagnostic" not in text and "prepare_diagnostic_postgres_publication" not in text, path


class Native:
    """The real composition on NATIVE10-C's commitment; its child runs in-process up to the first psql call."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        base = tmp_path.resolve()
        self.commitment, cohort = diagnostic_commitment()
        assert cohort == NATIVE_QUALIFICATION_COHORT == digest_json(asdict(self.commitment))
        custody, self.work = base / "custody", base / "work"
        custody.mkdir(mode=0o700)
        self.work.mkdir(mode=0o700)
        descriptor = os.open(custody / "evaluator.tar", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(synthetic_tar(make_native_qualification_archives().evaluator))
        info = custody.lstat()
        self.provisioning = composition.DiagnosticProvisioning(
            self.work, custody, (info.st_dev, info.st_ino), self.commitment, CATALOG, Path("/usr/bin/psql"),
            Path("/usr/bin/nsenter"))
        parent = base / "publication"
        parent.mkdir(mode=0o700)
        owner = GuestOwner(os.getuid(), os.getgid())
        self.mounts = {"rank": {name: guest_root(parent, name.strip("/"), owner)
                                for name in ("/evaluator", "/publications", "/postgres-config")}}
        self.psql: list[tuple[Any, str]] = []
        self.monkeypatch = monkeypatch
        monkeypatch.setattr(OwnedNetwork, "matches_current", lambda self, proc_root: True)
        monkeypatch.setattr(publication, "run_study_sql", self.first_psql)
        for name in [key for key in os.environ if key.startswith("PG")]:
            monkeypatch.delenv(name)
        monkeypatch.setenv("PGPASSFILE", str(self.work / frozen.PASS_NAME))

    def first_psql(self, handle: Any, sql: str) -> str:
        self.psql.append((handle, sql))
        raise FirstPsql

    def run_publisher(self, **kwargs: Any) -> None:
        command = kwargs["command"]
        assert command[4] == diagnostic.DIAGNOSTIC_BOOTSTRAP and kwargs["work_root"] == self.work
        assert sha256((self.work / frozen.PLAN_NAME).read_bytes()).hexdigest() == command[7]
        diagnostic.run_diagnostic_publisher_child(self.work, command[7], OwnedNetwork(3, 1, 1))

    def publish(self) -> None:
        bound = composition.bind_diagnostic_catalog_publisher(provisioning=self.provisioning, inspect=lambda _i: {},
                                                              run_publisher=self.run_publisher)
        bound(prepared=None, database=None, route=None, mounts=self.mounts,
              credentials=GeneratedCredentials(publisher="a" * 48, rank="b" * 48, grade="e" * 48),
              catalog_identity=CATALOG, guest_uid=os.getuid(), guest_gid=os.getgid())

    def plan(self) -> dict[str, Any]:
        return json.loads((self.work / frozen.PLAN_NAME).read_bytes())

    def reseal(self, plan: dict[str, Any], raw: bytes | None = None) -> str:
        raw = canonical_bytes(plan) if raw is None else raw
        (self.work / frozen.PLAN_NAME).unlink()
        (self.work / frozen.PLAN_NAME).write_bytes(raw)
        return sha256(raw).hexdigest()


class FirstPsql(Exception):
    """Raised by the fake at the first psql call: everything before it ran for real."""


@pytest.fixture
def native(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Native:
    return Native(tmp_path, monkeypatch)


def test_native10c_publishes_through_the_real_entry_up_to_the_first_psql_call(native: Native) -> None:
    with pytest.raises(FirstPsql):
        native.publish()
    plan = native.plan()
    assert plan["schema"] == diagnostic.DIAGNOSTIC_SCHEMA and plan["kind"] == "native10c"
    assert plan["input_commitment"] == asdict(native.commitment)
    (handle, sql), = native.psql
    assert handle.psql_command == "/usr/bin/psql" and "inet_server_addr" in sql
    assert {"127.0.0.1", STUDY_DATABASE, PUBLISHER_LOGIN} <= set(handle.psql_args)
    # The composition's cleanup still ran: no publisher credential outlives the child.
    assert not (native.work / frozen.PASS_NAME).exists()
    assert not (native.work / "postgres-publisher" / "pgpass.secret").exists()


def test_the_same_native_plan_with_the_operational_kind_refuses_before_psql(native: Native) -> None:
    with pytest.raises(FirstPsql):
        native.publish()
    digest = native.reseal(native.plan() | {"kind": "operational"})
    with pytest.raises(ValueError, match="w5_heldout_pg_publication_scope"):
        diagnostic.run_diagnostic_publisher_child(native.work, digest, OwnedNetwork(3, 1, 1))
    assert len(native.psql) == 1


def test_the_frozen_operational_child_still_refuses_the_qualification_cohort(native: Native) -> None:
    with pytest.raises(FirstPsql):
        native.publish()
    plan = {key: value for key, value in native.plan().items() if key != "kind"} | {"schema": frozen.SCHEMA}
    digest = native.reseal(plan)
    with pytest.raises(ValueError, match="w5_heldout_pg_publication_scope"):
        frozen.run_heldout_publisher_child(native.work, digest, OwnedNetwork(3, 1, 1))
    assert len(native.psql) == 1
    # The diagnostic child refuses that operational plan outright: it has no kind.
    with pytest.raises(ValueError, match="w5_heldout_publisher_plan"):
        diagnostic.run_diagnostic_publisher_child(native.work, digest, OwnedNetwork(3, 1, 1))


@pytest.mark.parametrize("change", ["v1_schema", "extra_field", "non_canonical", "frozen_child"])
def test_tampered_plans_refuse(native: Native, change: str) -> None:
    with pytest.raises(FirstPsql):
        native.publish()
    plan = native.plan()
    raw = None
    run = diagnostic.run_diagnostic_publisher_child
    if change == "v1_schema":
        plan["schema"] = frozen.SCHEMA
    elif change == "extra_field":
        plan["scope"] = "widened"
    elif change == "non_canonical":
        raw = json.dumps(plan, sort_keys=True, indent=1).encode()
    else:
        run = frozen.run_heldout_publisher_child
    digest = native.reseal(plan, raw)
    with pytest.raises(ValueError, match="w5_heldout_publisher_plan"):
        run(native.work, digest, OwnedNetwork(3, 1, 1))
    assert len(native.psql) == 1


@pytest.mark.parametrize("kind", ["", "NATIVE10C", "heldout", "native10c ", None, 1, ["native10c"]])
def test_a_tampered_kind_refuses(native: Native, kind: object) -> None:
    with pytest.raises(FirstPsql):
        native.publish()
    digest = native.reseal(native.plan() | {"kind": kind})
    with pytest.raises(ValueError, match="w5_diagnostic_pg_publication_kind"):
        diagnostic.run_diagnostic_publisher_child(native.work, digest, OwnedNetwork(3, 1, 1))
    assert len(native.psql) == 1


def _entry(kind: object, commitment: object) -> None:
    diagnostic.prepare_diagnostic_postgres_publication(
        None, None, kind=kind, commitment=commitment, psql=Path("/psql"), catalog_identity="x",
        verify_network_owner=None)


def test_each_kind_accepts_only_its_own_cohorts(tmp_path: Path) -> None:
    native, _cohort = diagnostic_commitment()
    heldout = _make_generated_archives("fabricated-heldout").write(tmp_path / "heldout")
    for commitment in (DRY, heldout):
        with pytest.raises(ValueError, match="w5_diagnostic_pg_publication_scope"):
            _entry("native10c", commitment)
    for commitment in (DRY, native):
        with pytest.raises(ValueError, match="w5_heldout_pg_publication_scope"):
            _entry("operational", commitment)
    with pytest.raises(ValueError, match="w5_diagnostic_pg_publication_kind"):
        _entry("native10c", asdict(native))
    assert diagnostic.diagnostic_publication_kind(native) == "native10c"
    assert diagnostic.diagnostic_publication_kind(heldout) == diagnostic.diagnostic_publication_kind(DRY) \
        == "operational"


def test_the_child_leaves_only_its_closed_code_for_the_parent(native: Native) -> None:
    with pytest.raises(FirstPsql):
        native.publish()
    native.reseal(native.plan() | {"kind": "operational"})
    native.monkeypatch.chdir(native.work)
    native.monkeypatch.setattr(diagnostic, "main", lambda: diagnostic.run_diagnostic_publisher_child(
        native.work, sha256((native.work / frozen.PLAN_NAME).read_bytes()).hexdigest(), OwnedNetwork(3, 1, 1)))
    with pytest.raises(ValueError, match="w5_heldout_pg_publication_scope"):
        diagnostic.relay_main()
    raw = (native.work / CHILD_REFUSAL_MEMBER).read_bytes()
    assert json.loads(raw) == {"schema": CHILD_REFUSAL_SCHEMA, "code": "matched_input:w5_heldout_pg_publication_scope"}
    # The parent's relay keeps the child's code exactly: refusal_code reads it back unwrapped.
    relayed = diagnostic.relay_publisher_refusal(
        native.work, ValueError("matched_input:w5_generated_pg_publisher_failed"))
    assert type(relayed) is RelayedRefusal
    assert refusal_code(relayed) == "matched_input:w5_heldout_pg_publication_scope"


def test_the_child_writes_a_class_name_for_free_text_and_never_into_an_unverified_root(tmp_path: Path) -> None:
    root = tmp_path.resolve() / "work"
    root.mkdir(mode=0o700)
    diagnostic.record_child_refusal(root, OSError("/private/path\nTraceback (most recent call last)"))
    assert json.loads((root / CHILD_REFUSAL_MEMBER).read_bytes())["code"] == "OSError"
    relayed = diagnostic.relay_publisher_refusal(root, ValueError("matched_input:w5_generated_pg_publisher_failed"))
    assert refusal_code(relayed) == "OSError"
    # Never overwritten, and nothing is written into a root that is not the verified private work root.
    diagnostic.record_child_refusal(root, ValueError("matched_input:w5_other"))
    assert json.loads((root / CHILD_REFUSAL_MEMBER).read_bytes())["code"] == "OSError"
    shared = tmp_path.resolve() / "shared"
    shared.mkdir(mode=0o755)
    shared.chmod(0o755)
    diagnostic.record_child_refusal(shared, ValueError("matched_input:w5_other"))
    assert not (shared / CHILD_REFUSAL_MEMBER).exists()


def test_the_relay_passes_other_errors_through_and_codes_a_bad_member(tmp_path: Path) -> None:
    root = tmp_path.resolve() / "work"
    root.mkdir(mode=0o700)
    failed = ValueError("matched_input:w5_generated_pg_publisher_failed")
    assert diagnostic.relay_publisher_refusal(root, failed) is failed
    (root / CHILD_REFUSAL_MEMBER).write_bytes(b'{"code":"free text here","schema":"x"}')
    other = ValueError("matched_input:w5_heldout_study_input_roots")
    assert diagnostic.relay_publisher_refusal(root, other) is other
    assert refusal_code(diagnostic.relay_publisher_refusal(root, failed)) \
        == "matched_input:w5_diagnostic_publisher_refusal"


def test_the_entry_relays_the_childs_code_around_the_publisher_call_only() -> None:
    """``bind_host.publish`` needs the Linux supervision stack, so its relay wiring is checked by structure."""
    tree = ast.parse((_REPO / "tools/run_w5_heldout_preflight_diagnostic.py").read_text())
    publish, = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "publish"]
    handlers = [node for node in ast.walk(publish) if isinstance(node, ast.Try)]
    assert len(handlers) == 1
    guarded, = handlers[0].body
    assert isinstance(guarded, ast.Assign) and ast.unparse(guarded.targets[0]) == "catalog"
    assert ast.unparse(guarded.value).startswith("bind_publisher(provisioning=provisioning")
    handler, = handlers[0].handlers
    assert ast.unparse(handler) == ("except Exception as error:\n"
                                    "    raise relay_publisher_refusal(work_root, error) from None")


def test_the_entry_hands_the_publications_to_the_guest_between_the_check_and_retirement() -> None:
    """W5REC-R12: the step order of ``bind_host.publish``, pinned by structure beside the behavioural test.

    The publisher child writes the three members as euid 0, so the handoff comes after the publisher and its
    published-files check, and before the publisher is retired, P's login is granted and any later host write.
    """
    tree = ast.parse((_REPO / "tools/run_w5_heldout_preflight_diagnostic.py").read_text())
    publish, = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "publish"]
    calls = sorted((((node.lineno, node.col_offset), ast.unparse(node.func), node) for node in ast.walk(publish)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)), key=lambda call: call[:2])
    order = [name for _position, name, _node in calls]
    handoffs = [node for _position, name, node in calls if name == "give_generated_publications_to_guest"]
    assert len(handoffs) == 1
    assert ast.unparse(handoffs[0]) == "give_generated_publications_to_guest(mounts['rank']['/publications'], **guest)"
    position = order.index("give_generated_publications_to_guest")
    assert order.index("bind_publisher") < order.index("check_published_files") < position
    assert position < min(order.index(name) for name in (
        "retire_generated_publisher", "grant_measurement_login", "prepare_measurement_configuration",
        "bind_guest_member_publisher"))
