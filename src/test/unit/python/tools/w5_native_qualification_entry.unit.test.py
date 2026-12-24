"""Prove the generated qualification entry points refuse before any owned I/O."""

import sys
from dataclasses import FrozenInstanceError, asdict, fields, replace
from hashlib import sha256
from pathlib import Path
from types import FunctionType, ModuleType, SimpleNamespace
from typing import Any, cast

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
from w5_native_qualification_authority import native_qualification_commitment
from w5_native_qualification_inner import PHASE, InnerQualificationAuthority, run_inner_qualification
from w5_native_qualification_observation import read_publication_frame
from w5_native_qualification_owner import (
    PublicationObservation, QualificationApproval, QualificationScope, run_generated_native_qualification,
)
from w5_native_qualification_preparation import bind_preparation_grant
from w5_native_qualification_provision import OwnedQualificationPublication, bind_native_qualification_provisioner
from w5_native_qualification_startup import main, refusal_code, verified
from w5_native_qualification_transport import RuntimeHandoff, publication_frame
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint
import w5_native_qualification_activation
import w5_native_qualification_inner
import w5_native_qualification_live_stages
import w5_native_qualification_model_admission
import w5_native_qualification_observation
import w5_native_qualification_owner
import w5_native_qualification_pin
import w5_native_qualification_preparation
import w5_native_qualification_provision
import w5_native_qualification_publication_exchange
import w5_native_qualification_stage_authority
import w5_native_qualification_stage_frames
import w5_native_qualification_startup
import w5_native_qualification_transport

ADOPTED: dict[str, ModuleType] = {
    "activation": w5_native_qualification_activation, "inner": w5_native_qualification_inner,
    "live_stages": w5_native_qualification_live_stages, "model_admission": w5_native_qualification_model_admission,
    "observation": w5_native_qualification_observation, "owner": w5_native_qualification_owner,
    "pin": w5_native_qualification_pin, "preparation": w5_native_qualification_preparation,
    "provision": w5_native_qualification_provision,
    "publication_exchange": w5_native_qualification_publication_exchange,
    "stage_authority": w5_native_qualification_stage_authority,
    "stage_frames": w5_native_qualification_stage_frames, "startup": w5_native_qualification_startup,
    "transport": w5_native_qualification_transport,
}
MODULES = tuple(ADOPTED)
PIN = digest_bytes(b"generated publication")
BUNDLE = "b" * 64
STARTS = {"supervisor": 1, "database": 1, "publisher": 1, "rank": 0, "model": 0, "grade": 0}
SCOPE = QualificationScope(("a" * 40, "c" * 40), PIN, PIN, PIN)
OBSERVED = PublicationObservation(SCOPE, StudyDatabase("fixture", "postgres", 160015),
                                  Endpoint("a" * 64, 1, 2, (3, 4, 5, 6)), PIN, PIN)


def _wrong_fixture():
    commitment = replace(native_qualification_commitment(), cohort="substituted-cohort")
    return SimpleNamespace(inputs=SimpleNamespace(commitment=commitment))


@pytest.mark.parametrize("name", MODULES)
def test_every_adopted_module_imports_from_the_tools_root(name: str) -> None:
    module = ADOPTED[name]
    origin = Path(module.__file__ or "").resolve()
    assert origin.parent.name == "tools" and origin.name == f"w5_native_qualification_{name}.py"
    assert module.__doc__


def test_carriers_are_frozen_with_reviewed_shapes() -> None:
    shapes = {
        QualificationScope: ("source", "owner_plan_sha256", "cohort_sha256", "catalog_identity"),
        PublicationObservation: ("scope", "database_route", "endpoint", "recipe_sha256", "catalog_sha256"),
        QualificationApproval: ("decision_raw", "expected_decision", "runtime_envelope", "review_receipt",
                                "review_result", "ledger", "approval_root", "approve_rank", "approve_model",
                                "approve_grade", "verify_outer_authority"),
        InnerQualificationAuthority: ("bundle_sha256", "verify_start", "confirm_preparation", "approve_runtime"),
        OwnedQualificationPublication: ("database", "route", "files", "admit_rank"),
        RuntimeHandoff: ("envelope", "review", "result", "decision", "decision_sha256"),
    }
    for carrier, names in shapes.items():
        assert tuple(field.name for field in fields(carrier)) == names
    with pytest.raises(FrozenInstanceError):
        setattr(SCOPE, "catalog_identity", "changed")


def test_publication_frame_exposes_only_digests_bound_to_the_scope() -> None:
    raw = publication_frame(OBSERVED)
    row = read_publication_frame(raw, source=SCOPE.source, owner_plan_sha256=PIN, cohort_sha256=PIN)
    assert row["endpoint_sha256"] == digest_json(asdict(OBSERVED.endpoint))
    assert b"fixture" not in raw and b"postgres" not in raw
    with pytest.raises(ValueError, match="w5_qualification_observation_type"):
        publication_frame(cast(Any, SCOPE))


def _grant(**changed: object) -> bytes:
    return canonical_bytes({
        "schema": "cloe-w5-native-qualification-preparation-grant-v1", "phase": PHASE,
        "mode": "generated-native-qualification", "bundle_sha256": "sha256:" + BUNDLE,
        "scope_sha256": digest_json(asdict(SCOPE)), "preparation_starts": STARTS,
    } | changed)


def test_preparation_grant_advances_verify_confirm_review_once() -> None:
    reviewed: list[PublicationObservation] = []
    approved = cast(QualificationApproval, object())

    def approve(observation: PublicationObservation) -> QualificationApproval:
        reviewed.append(observation)
        return approved

    raw = _grant()
    authority = bind_preparation_grant(raw, expected_grant_sha256=digest_bytes(raw), expected_bundle_sha256=BUNDLE,
                                       approve_runtime=approve)
    assert type(authority) is InnerQualificationAuthority and authority.bundle_sha256 == BUNDLE
    with pytest.raises(ValueError, match="w5_qualification_preparation_review"):
        authority.approve_runtime(OBSERVED)
    with pytest.raises(ValueError, match="w5_qualification_preparation_scope"):
        authority.confirm_preparation(SCOPE)
    with pytest.raises(ValueError, match="w5_qualification_preparation_start"):
        authority.verify_start("0" * 64)
    assert authority.verify_start(BUNDLE) is True
    with pytest.raises(ValueError, match="w5_qualification_preparation_start"):
        authority.verify_start(BUNDLE)
    with pytest.raises(ValueError, match="w5_qualification_preparation_scope"):
        authority.confirm_preparation(replace(SCOPE, catalog_identity=digest_bytes(b"other")))
    assert authority.confirm_preparation(SCOPE) is True
    assert authority.approve_runtime(OBSERVED) is approved and reviewed == [OBSERVED]
    with pytest.raises(ValueError, match="w5_qualification_preparation_review"):
        authority.approve_runtime(OBSERVED)


@pytest.mark.parametrize("changed", (
    {"preparation_starts": STARTS | {"rank": 1}}, {"mode": "generated-rehearsal"}, {"phase": "another-phase"},
    {"bundle_sha256": "sha256:" + "0" * 64},
))
def test_preparation_grant_never_opens_guest_starts_or_another_scope(changed: dict[str, object]) -> None:
    raw = _grant(**changed)
    with pytest.raises(ValueError, match="w5_qualification_preparation_grant_scope"):
        bind_preparation_grant(raw, expected_grant_sha256=digest_bytes(raw), expected_bundle_sha256=BUNDLE,
                               approve_runtime=lambda _: pytest.fail("runtime approved"))
    with pytest.raises(ValueError, match="w5_qualification_preparation_grant_digest"):
        bind_preparation_grant(_grant(), expected_grant_sha256=digest_bytes(raw), expected_bundle_sha256=BUNDLE,
                               approve_runtime=lambda _: pytest.fail("runtime approved"))


def test_inner_owner_and_provisioner_refuse_substituted_authority_first() -> None:
    with pytest.raises(ValueError, match="w5_qualification_inner_authority"):
        run_inner_qualification(authority=object(), docker=None, dockerd=None, python=None, nsenter=None, psql=None,
                                wait_timeout=1, controller_timeout=1)
    names: tuple[str, ...] = ("root", "source", "confirm_preparation", "approve_runtime", "database_plan", "engine", "publisher",
             "catalog_identity", "programs", "release", "measure_guest_owners", "model_bootstrap", "model_pins",
             "worker_source_closure", "attempt_id", "docker", "socket", "wait_timeout", "controller_timeout",
             "close_scope")
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        run_generated_native_qualification(fixture=_wrong_fixture(), **cast(dict[str, Any], dict.fromkeys(names)))
    names = ("database_plan", "publication", "catalog_identity", "programs", "release", "measure_guest_owners",
             "approve_grade", "model_bootstrap", "model_pins", "worker_source_closure", "attempt_id", "issue_admission")
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        bind_native_qualification_provisioner(fixture=_wrong_fixture(), **cast(dict[str, Any], dict.fromkeys(names)))


def test_native_role_staging_refuses_other_cohorts_and_unprepared_primaries() -> None:
    from w5_generated_role_staging import bind_native_qualification_grade_release, stage_native_qualification_rank

    unprepared: Any = object()
    rank: dict[str, Any] = {"files": None, "program": None, "owners": None, "release": None, "guest_uid": 1, "guest_gid": 1}
    grade: dict[str, Any] = {"files": None, "program": None, "owners": None, "rank": None, "rank_approval_sha256": BUNDLE,
             "approve_grade": lambda *_: pytest.fail("grade approved"), "guest_uid": 1, "guest_gid": 1}
    exact = SimpleNamespace(inputs=SimpleNamespace(commitment=native_qualification_commitment()))
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        stage_native_qualification_rank(fixture=_wrong_fixture(), prepared_primary=unprepared, **rank)
    with pytest.raises(ValueError, match="w5_qualification_primary"):
        stage_native_qualification_rank(fixture=exact, prepared_primary=unprepared, **rank)
    with pytest.raises(ValueError, match="w5_native_qualification_commitment"):
        bind_native_qualification_grade_release(fixture=_wrong_fixture(), prepared_primary=unprepared, **grade)
    with pytest.raises(ValueError, match="w5_qualification_grade_rank"):
        bind_native_qualification_grade_release(fixture=exact, prepared_primary=unprepared, **grade)


def test_startup_reports_only_bounded_refusal_codes() -> None:
    assert refusal_code(ValueError("matched_input:w5_qualification_stage_order")) == "matched_input:w5_qualification_stage_order"
    assert refusal_code(ValueError("host path /private/secret")) == "w5_qualification_diagnostic_value"
    assert refusal_code(KeyError("x")) == "w5_qualification_diagnostic_other"
    site = "/inputs/owner/source/tools/w5_generated_fixture.py"
    with pytest.raises(TimeoutError) as timeout:
        _raising_at(site, 7, TimeoutError)()
    assert timeout.value.__traceback__ is not None and timeout.tb.tb_next is not None
    assert (timeout.tb.tb_next.tb_frame.f_code.co_filename, timeout.tb.tb_next.tb_lineno) == (site, 7)
    digest = sha256(site.encode("ascii")).hexdigest()[:12]
    assert refusal_code(timeout.value) == f"w5_qualification_diagnostic_timeout_site_{digest}_line_7"
    with pytest.raises(OSError) as elsewhere:
        _raising_at("/elsewhere/tools/module.py", 1, OSError)()
    assert refusal_code(elsewhere.value) == "w5_qualification_diagnostic_os"


def _raising_at(filename: str, line: int, kind: type[BaseException]) -> FunctionType:
    """A function whose only frame reports ``filename``:``line`` when it raises ``kind``; no code is compiled."""

    def generated() -> None:
        raise kind("generated")

    code = generated.__code__
    raise_offset = max(row for _start, _end, row in code.co_lines() if row is not None) - code.co_firstlineno
    relocated = code.replace(co_filename=filename, co_firstlineno=line - raise_offset)
    return FunctionType(relocated, {}, closure=generated.__closure__)


def test_startup_refuses_unpinned_writable_inputs_and_unisolated_entry(tmp_path: Path, monkeypatch) -> None:
    member = (tmp_path / "bundle.json").resolve()
    member.write_bytes(b"{}")
    with pytest.raises(ValueError, match="generated supervisor input pin"):
        verified(member, "B" * 64, 64)
    with pytest.raises(ValueError, match="generated supervisor input owner or mount"):
        verified(member, sha256(b"{}").hexdigest(), 64)
    monkeypatch.setattr(sys, "argv", ["startup.py", BUNDLE, BUNDLE, "run", "extra"])
    with pytest.raises(ValueError, match="generated supervisor interpreter flags"):
        main()
