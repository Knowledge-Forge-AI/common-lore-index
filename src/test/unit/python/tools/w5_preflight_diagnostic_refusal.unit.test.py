"""W5REC-R11: the closed refusal code of a host-observed diagnostic stage failure (spec 5.3, Appendix K).

NATIVE10-C's record at H2 said only ``publication``. The controller now writes ``refusal.json`` beside ``record.json``
for the two causes P cannot influence, naming each failed stage's ``matched_input:`` code or exception class name and
never free text. The record itself is unchanged and still validates.
"""

from hashlib import sha256
import json
from pathlib import Path

import pytest

from src.test.unit.python.tools.w5_preflight_diagnostic_orchestration_fixtures import (
    DATABASE, FakeEngine, FakeHost, Guests, _run, canonical, controller,
)
from w5_preflight_diagnostic_output import validate_diagnostic_record
from w5_preflight_diagnostic_refusal import (
    REFUSAL_MEMBER, REFUSAL_SCHEMA, RelayedRefusal, child_refusal_bytes, read_child_refusal, read_refusal_record,
    refusal_code, refusal_record, validate_refusal_record,
)


@pytest.mark.parametrize(("error", "code"), [
    (ValueError("matched_input:w5_heldout_pg_publication_scope"), "matched_input:w5_heldout_pg_publication_scope"),
    (ValueError("matched_input:W5_Upper"), "ValueError"),
    (ValueError("matched_input:w5_code trailing text"), "ValueError"),
    (ValueError("matched_input:matched_input:w5_twice"), "ValueError"),
    (ValueError("/private/path/to/cases.json"), "ValueError"),
    (RuntimeError("matched_input:w5_not_a_value_error"), "RuntimeError"),
    (OSError(2, "No such file", "/private/x"), "FileNotFoundError"),
    (KeyError("secret-key"), "KeyError"),
    (RelayedRefusal("OSError"), "OSError"),
    (RelayedRefusal("matched_input:w5_relayed"), "matched_input:w5_relayed"),
])
def test_the_code_is_closed_and_never_free_text(error: Exception, code: str) -> None:
    assert refusal_code(error) == code


def test_an_unnamed_exception_class_is_exception() -> None:
    error = type("not-an identifier", (Exception,), {})("text")
    assert refusal_code(error) == "Exception"


def test_a_relayed_refusal_carries_only_a_valid_code() -> None:
    for code in ("free text", "matched_input:", "", "a" * 65):
        with pytest.raises(ValueError, match="w5_diagnostic_refusal_code"):
            RelayedRefusal(code)


def test_the_child_member_is_closed() -> None:
    raw = child_refusal_bytes("matched_input:w5_x")
    assert read_child_refusal(raw) == "matched_input:w5_x"
    for bad in (raw + b" ", raw.replace(b'"code"', b'"note"'), json.dumps({"code": "x y", "schema": "s"}).encode(),
                b"\xff", b"", b"{" * 2048):
        with pytest.raises(ValueError, match="w5_diagnostic_publisher_refusal"):
            read_child_refusal(bad)
    with pytest.raises(ValueError, match="w5_diagnostic_publisher_refusal"):
        child_refusal_bytes("contains a message")


def _sibling(root: Path, record: dict) -> dict:
    raw = (root / REFUSAL_MEMBER).read_bytes()
    value = read_refusal_record(raw)
    assert value["schema"] == REFUSAL_SCHEMA and canonical(value) == raw
    assert value["record_sha256"] == sha256((root / "record.json").read_bytes()).hexdigest() \
        == sha256(canonical(record)).hexdigest()
    assert value["incomplete_cause"] == record["incomplete_cause"]
    validate_diagnostic_record(record)
    return value


@pytest.mark.parametrize(("fail", "refusals"), [
    ("publish", [("publication", "matched_input:w5_heldout_study_input_roots")]),
    ("own_database", [("publication", "matched_input:w5_database_owner_argument_pin")]),
    ("database_removal", [("cleanup_unverified", "matched_input:w5_diagnostic_cleanup")]),
])
def test_host_failures_name_their_code(tmp_path: Path, fail: str, refusals: list) -> None:
    record, _engine, _guests, root = _run(tmp_path, host=FakeHost(fail=fail))
    value = _sibling(root, record)
    assert [(item["stage"], item["code"]) for item in value["refusals"]] == refusals
    assert b"w5_role_lifecycle_cleanup_unverified" not in (root / REFUSAL_MEMBER).read_bytes()


def test_a_publication_code_survives_a_later_teardown_failure(tmp_path: Path) -> None:
    """Review F2: publish fails, then the database removal fails; both codes are kept, in stage order."""
    host = FakeHost(fail="publish")

    def own_database(body):
        body(DATABASE)
        raise RuntimeError("teardown")

    host.own_database = own_database  # type: ignore[method-assign]
    record, _engine, _guests, root = _run(tmp_path, host=host)
    assert record["incomplete_cause"] == "cleanup_unverified"
    assert [(item["stage"], item["code"]) for item in _sibling(root, record)["refusals"]] == [
        ("publication", "matched_input:w5_heldout_study_input_roots"),
        ("cleanup_unverified", "matched_input:w5_diagnostic_cleanup")]


@pytest.mark.parametrize("error", [ValueError("matched_input:w5_role_lifecycle_cleanup_unverified"),
                                   PermissionError("denied"), RuntimeError("teardown")])
def test_a_teardown_after_p_ran_has_one_constant_code(tmp_path: Path, error: Exception) -> None:
    """Review R11-2: a removal failure that follows P's stages must not let P choose among teardown codes."""
    host = FakeHost()
    original = host.own_database

    def own_database(body):
        original(body)
        raise error

    host.own_database = own_database  # type: ignore[method-assign]
    record, _engine, _guests, root = _run(tmp_path, host=host)
    assert record["incomplete_cause"] == "cleanup_unverified"
    assert _sibling(root, record)["refusals"] == [
        {"stage": "cleanup_unverified", "code": "matched_input:w5_diagnostic_cleanup"}]


def test_a_failing_census_has_the_constant_code(tmp_path: Path) -> None:
    guests = Guests()
    engine = FakeEngine(tmp_path, guests.programs())

    def census():
        raise OSError("engine gone")

    engine.census = census  # type: ignore[method-assign]
    record, _engine, _guests, root = _run(tmp_path, guests=guests, engine=engine)
    assert _sibling(root, record)["refusals"] == [
        {"stage": "cleanup_unverified", "code": "matched_input:w5_diagnostic_cleanup"}]


def test_a_capsule_staging_failure_is_a_coded_publication(tmp_path: Path) -> None:
    host = FakeHost()

    def stage_capsule(root: Path, kind: str) -> None:
        raise ValueError("matched_input:w5_diagnostic_capsule_manifest")

    host.stage_capsule = stage_capsule  # type: ignore[method-assign]
    record, _engine, _guests, root = _run(tmp_path, host=host)
    assert record["incomplete_cause"] == "publication"
    assert _sibling(root, record)["refusals"] == [
        {"stage": "publication", "code": "matched_input:w5_diagnostic_capsule_manifest"}]


def test_a_leftover_resource_is_a_coded_cleanup(tmp_path: Path) -> None:
    guests = Guests()
    engine = FakeEngine(tmp_path, guests.programs())
    engine.leak = True
    record, _engine, _guests, root = _run(tmp_path, guests=guests, engine=engine)
    assert _sibling(root, record)["refusals"] == [
        {"stage": "cleanup_unverified", "code": "matched_input:w5_diagnostic_cleanup"}]


@pytest.mark.parametrize("guests", [None, "worker-document", "measurement-requests"])
def test_complete_runs_and_stages_p_influences_write_no_sibling(tmp_path: Path, guests: str | None) -> None:
    record, _engine, _guests, root = _run(tmp_path, guests=Guests(fail=guests) if guests else None)
    assert (record["incomplete_cause"] is None) == (guests is None)
    assert not (root / REFUSAL_MEMBER).exists() and (root / "record.json").exists()


def test_a_sibling_that_cannot_be_written_never_blocks_the_record(tmp_path: Path,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(controller, "refusal_record", lambda *args: (_ for _ in ()).throw(ValueError("broken")))
    record, _engine, _guests, root = _run(tmp_path, host=FakeHost(fail="publish"))
    assert record["incomplete_cause"] == "publication" and (root / "record.json").exists()
    assert not (root / REFUSAL_MEMBER).exists()


def _valid() -> dict:
    return json.loads(refusal_record("a" * 64, "publication", [("publication", "matched_input:w5_x")]))


@pytest.mark.parametrize("change", [
    lambda value: value.update(extra=1),
    lambda value: value.update(schema="other"),
    lambda value: value.update(record_sha256="A" * 64),
    lambda value: value.update(incomplete_cause="worker_document"),
    lambda value: value.update(refusals=[]),
    lambda value: value["refusals"][0].update(code="free text"),
    lambda value: value["refusals"][0].update(stage="worker_document"),
    lambda value: value["refusals"][0].update(note="x"),
    lambda value: value.update(refusals=[{"stage": "cleanup_unverified", "code": "A"},
                                         {"stage": "publication", "code": "B"}]),
    lambda value: value.update(refusals=[{"stage": "publication", "code": "A"},
                                         {"stage": "publication", "code": "B"}]),
])
def test_the_sibling_validator_refuses_every_other_shape(change) -> None:
    value = _valid()
    validate_refusal_record(value)
    change(value)
    with pytest.raises(ValueError, match="w5_diagnostic_refusal"):
        validate_refusal_record(value)


def test_the_record_and_its_ledger_schema_are_unchanged() -> None:
    """Reading K.R1: the code is a sibling member; the ledger record keeps its R5b2 field set."""
    from w5_preflight_diagnostic_output import _RECORD_FIELDS

    assert not any("refusal" in name for name in _RECORD_FIELDS)
