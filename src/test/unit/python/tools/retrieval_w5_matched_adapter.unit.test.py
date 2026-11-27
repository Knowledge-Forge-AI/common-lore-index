"""Matched W5 worker and publication proof over generated fixtures."""

from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import subprocess
import sys
from typing import cast
import pytest
from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig, OpsGraphConfig
from common_lore_index.runtime import postgres_route
from common_lore_index.storage.lexical_driver import LexicalRoleDeniedError
from common_lore_index_test_support.retrieval_evaluation_fixture import write_mixed_v1_postgres_home
from retrieval_public_text_study_schema import StudyNames
from retrieval_public_text_contracts import PublicTextDescriptor
from retrieval_public_text_descriptors import PublicTextDocument, PublicTextPreparation
from retrieval_semantic_fusion import AdmittedArmObservation
from retrieval_semantic_generator_worker_protocol import REQUEST_SCHEMA
from common_lore_index.storage.semantic_candidates import digest_json
from common_lore_index_test_support.w5_public_text_artifacts import SyntheticStudy, synthetic_raw_component
from retrieval_w5_matched_worker_queries import bind_matched_query_vectors, matched_worker_queries
from common_lore_index_test_support.retrieval_w5_matched_fixture import ready_fit, synthetic_result
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_attempt import MatchedAttempt
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_design import Arm
from retrieval_w5_matched_exact import matched_study_profile, matched_worker_fit, matched_worker_seal
from retrieval_w5_matched_publications import (
    MatchedPublications,
    bind_matched_provisioning,
    bind_matched_publications,
)
from retrieval_w5_matched_postgres import MatchedPostgres
import retrieval_w5_matched_observer as observer_readback
from retrieval_w5_matched_vector_read import _issue_vector_read
from retrieval_w5_publication_readback import read_postgres_matched_accepted_publication
from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5 as _bind
from common_lore_index_test_support.retrieval_w5_matched_fixture import synthetic_w5_vector_slot as _vector_slot


@pytest.mark.parametrize("authorized", (False, True))
def test_observer_pin_uses_effective_route_before_authorized_read(tmp_path, monkeypatch, authorized: bool) -> None:
    working = tmp_path / "working"
    (working / "core").mkdir(parents=True)
    home = write_mixed_v1_postgres_home(
        tmp_path / "home", working, host="postgres", port=5432,
        user="unit_observer", password="unit-fixture", declared_aliases=("core",),
    )
    config_file, = home.glob("*.toml")
    toml = config_file.read_text().replace("host_port = 5432", "host_port = 55823")
    config_file.write_text(toml.replace('bind_host = "postgres"', 'bind_host = "127.0.0.1"'))
    monkeypatch.setattr(postgres_route, "CONTAINER_INTERNAL_MARKER", tmp_path / "absent-marker")
    config = load_graph_registry_config_home(home)
    assert isinstance(config, OpsConfig)
    graph, = config.graphs
    observer = observer_readback.CatalogObserver("unit_observer", StudyNames("sha256:" + "a" * 64))
    operations = []

    class Connection:
        def rollback(self):
            operations.append("rollback")

    @contextmanager
    def connect(params, *, read_only):
        assert params.read_only and read_only
        assert (params.host, params.port, params.user, params.password) == ("127.0.0.1", 55823, "unit_observer", "unit-fixture")
        yield Connection()

    def fetch(_connection, _sql, _params=None, *, operation):
        operations.append(operation)
        return (authorized,) if operation == "read_matched_observer_authority" else ('{"accepted": true}',)

    monkeypatch.setattr(observer_readback, "lexical_connection_scope", connect)
    monkeypatch.setattr(observer_readback, "execute_fetchone", fetch)
    if authorized:
        assert observer.read_publication(config, graph, "SELECT fixture") == {"accepted": True}
        assert operations == ["read_matched_observer_authority", "read_matched_observer_publication", "rollback"]
    else:
        with pytest.raises(LexicalRoleDeniedError, match="privileges differ"):
            observer.read_publication(config, graph, "SELECT fixture")
        assert operations == ["read_matched_observer_authority"]


def test_matched_publication_readback_refuses_malformed_observation(tmp_path: Path) -> None:
    working = tmp_path / "working"
    (working / "core").mkdir(parents=True)
    home = write_mixed_v1_postgres_home(
        tmp_path / "home", working, host="127.0.0.1", port=5432,
        user="unit_observer", password="unit-fixture", declared_aliases=("core",),
    )
    config = load_graph_registry_config_home(home)
    assert isinstance(config, OpsConfig)
    graph, = config.graphs
    statements: list[str] = []

    class MalformedObserver:
        def read_publication(self, configuration: OpsConfig, resolved: OpsGraphConfig, sql: str) -> object:
            assert configuration is config and resolved is graph
            statements.append(sql)
            return {"accepted": {}, "receipt_row": None}

    with pytest.raises(LookupError, match="no accepted portable publication"):
        read_postgres_matched_accepted_publication(config, graph.id, observer=MalformedObserver())
    statement, = statements
    assert statement.count(";") == 1
    assert "accepted_run AS MATERIALIZED" in statement


def test_grade_refuses_a_valid_pin_from_an_unrelated_reader(tmp_path: Path) -> None:
    from retrieval_w5_matched_observer import CatalogObserver, require_grade_publication_readback

    pair, *_ = _bind(tmp_path)
    working = tmp_path / "working"
    (working / "core").mkdir(parents=True)
    home = write_mixed_v1_postgres_home(
        tmp_path / "home", working, host="127.0.0.1", port=5432,
        user="grade_fixture", password="unit-fixture", declared_aliases=("core",),
    )
    config = load_graph_registry_config_home(home)
    assert isinstance(config, OpsConfig)
    expected = CatalogObserver("grade_fixture", StudyNames("sha256:" + "a" * 64), "rank_fixture", "b" * 64)
    assert pair.postgres.is_factory_issued()
    with pytest.raises(ValueError, match="grade_publication_observer_binding"):
        require_grade_publication_readback(pair.postgres, config, observer=expected)


def test_matched_fusion_imports_neither_dry_controller_nor_grader() -> None:
    subprocess.run(
        [sys.executable, "-B", "-c", """
import sys
sys.path[:0] = ['tools', 'src/main/python', 'src/test/support/python']
import retrieval_w5_matched_baselines
import retrieval_w5_matched_exact
assert 'retrieval_w5_matched_dry' not in sys.modules
assert 'retrieval_w5_matched_synthetic_vector' not in sys.modules
assert 'retrieval_w5_matched_grading' not in sys.modules
"""],
        cwd=Path(__file__).resolve().parents[5], check=True, timeout=15,
    )


def test_matched_publication_reader_imports_without_test_support() -> None:
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", """
import sys
sys.path[:0] = ['tools', 'src/main/python']
import retrieval_w5_publication_readback
assert not any(name.startswith('common_lore_index_test_support') for name in sys.modules)
"""],
        cwd=Path(__file__).resolve().parents[5], check=True, timeout=15,
    )


def test_provisioning_capture_cannot_issue_a_ranking_attempt(tmp_path: Path) -> None:
    pair, _, ledger, captures, *_ = _bind(tmp_path)
    sources = {
        "sqlite": pair.sqlite, "postgres": pair.postgres, "sqlite_policy": pair.native_policy,
        "postgres_policy": pair.native_policy, "expected_policy_sha256": pair.policy_sha256,
        "read_sqlite_capture": lambda: captures[0],
        "read_postgres_capture": lambda: replace(captures[1], vector_generation_id=None),
    }
    with pytest.raises(ValueError, match="fusion_component_readiness"):
        bind_matched_publications(pair.inputs, **sources)
    capture = bind_matched_provisioning(pair.inputs, **sources)
    assert capture._pair.postgres_capture.vector_generation_id is None
    with pytest.raises(ValueError, match="fusion_component_readiness"):
        MatchedAttempt(capture._pair, ready_fit(pair), journal_root=ledger)
    assert list(ledger.iterdir()) == []


def test_fixture_receipt_cannot_rank_a_different_cohort(tmp_path: Path) -> None:
    pair, *_ = _bind(tmp_path, cohort="synthetic-test-owned")
    plan = _vector_slot(pair)
    observed = synthetic_result(pair, plan.slot).publication
    receipt = _issue_vector_read(plan, pair, AdmittedArmObservation("fixture", "vector"), observed)
    with pytest.raises(ValueError, match="vector_read_owner"):
        receipt.consume(plan, pair)


def test_vector_read_refuses_other_requests_copies_and_replay(tmp_path: Path) -> None:
    pair, *_ = _bind(tmp_path)
    first = _vector_slot(pair)
    second = next(
        slot for ordinal in range(2, 21)
        if (slot := _vector_slot(pair, ordinal)).selected_binding_ids == first.selected_binding_ids
    )
    observed = synthetic_result(pair, first.slot).publication
    arm = AdmittedArmObservation("fixture", "vector")
    receipt = _issue_vector_read(first, pair, arm, observed)

    for wrong_plan in (second, replace(first)):
        with pytest.raises(ValueError, match="vector_read_binding"):
            receipt.consume(wrong_plan, pair)
    with pytest.raises(ValueError, match="vector_read_binding"):
        receipt.consume(first, replace(pair))
    with pytest.raises(ValueError, match="vector_read_binding"):
        replace(receipt).consume(first, pair)
    carried_arm, carried_publication = receipt.consume(first, pair)
    assert carried_arm is arm and carried_publication is observed
    with pytest.raises(ValueError, match="vector_read_consumed"):
        receipt.consume(first, pair)


def _query_response(
    root: Path, pair: MatchedPublications, change: str = "", *, preparation: PublicTextPreparation | None = None,
):
    queries = matched_worker_queries(pair)
    assert len(queries) == 20
    records = [{"record_id": item.record_id, "text": item.text, "mode": "query"} for item in queries]
    if change == "clue":
        records[0]["text"] = records[1]["text"]
    if change == "order":
        records[:2] = reversed(records[:2])
    if change == "extra":
        records.append({"record_id": "query:matched-21", "text": "synthetic extra", "mode": "query"})
    if preparation is not None:
        documents = [
            {"record_id": f"document:{doc.identity}", "text": doc.model_text, "mode": "document"}
            for doc in preparation.documents
        ]
        if change == "document_text":
            documents[0]["text"] = "different synthetic document"
        records = documents + records
    return synthetic_raw_component(root, canonical_bytes({
        "schema": REQUEST_SCHEMA,
        "attempt_id": "matched-query-fixture",
        "input_identity": digest_json({"evaluator": pair.inputs.commitment.evaluation_sha256}),
        "representation_report_identity": (
            digest_json(preparation.comparable_state()) if preparation else "sha256:" + "1" * 64
        ),
        "publication_identity": digest_json(pair.postgres.to_dict()),
        "artifact_profile_identity": "sha256:" + "2" * 64,
        "records": records,
    }), truncated=frozenset({0}) if change == "truncated" else frozenset())


def test_matched_worker_queries_bind_checked_records_to_slots(tmp_path: Path) -> None:
    pair, *_ = _bind(tmp_path)
    raw = _query_response(tmp_path / "worker", pair)
    response = raw.parse()
    read = bind_matched_query_vectors(
        pair, response, request_sha256=response.request_sha256, controller_admission_sha256=raw.digests["admission"],
    )
    assert response.generation is not None
    assert read(_vector_slot(pair)) == response.generation.embeddings[0].vector
    assert read(_vector_slot(pair, 2)) == response.generation.embeddings[1].vector
    assert read(_vector_slot(pair)) != read(_vector_slot(pair, 2))
    first = _vector_slot(pair)
    for plan in (
        _vector_slot(pair, 21), _vector_slot(pair, arm=Arm.NATIVE),
        replace(first, task=pair.inputs.tasks[1]), replace(first, selected_binding_ids=()),
    ):
        with pytest.raises(ValueError, match="worker_query_slot"):
            read(plan)


@pytest.mark.parametrize("change", ("clue", "order", "extra"))
def test_matched_worker_queries_refuse_different_authenticated_query_census(tmp_path: Path, change: str) -> None:
    pair, *_ = _bind(tmp_path)
    raw = _query_response(tmp_path / "worker", pair, change)
    response = raw.parse()
    with pytest.raises(ValueError, match="worker_query_census"):
        bind_matched_query_vectors(
            pair, response, request_sha256=response.request_sha256,
            controller_admission_sha256=raw.digests["admission"],
        )


def test_matched_worker_queries_refuse_response_substitution_and_keep_truncation_unavailable(tmp_path: Path) -> None:
    pair, *_ = _bind(tmp_path)
    raw = _query_response(tmp_path / "worker", pair, "truncated")
    response = raw.parse()
    for candidate, request, admission in (
        (replace(response, query_count=21), response.request_sha256, raw.digests["admission"]),
        (response, "sha256:" + "0" * 64, raw.digests["admission"]),
        (response, response.request_sha256, "sha256:" + "0" * 64),
    ):
        with pytest.raises(ValueError, match="worker_query_response_binding"):
            bind_matched_query_vectors(pair, candidate, request_sha256=request, controller_admission_sha256=admission)
    read = bind_matched_query_vectors(
        pair, response, request_sha256=response.request_sha256, controller_admission_sha256=raw.digests["admission"],
    )
    assert read(_vector_slot(pair)) is None
    assert read(_vector_slot(pair, 2)) is not None


def test_matched_profile_uses_the_pinned_model_and_artifact_identity() -> None:
    from retrieval_semantic_generator_kernel_contracts import MODEL_REVISION

    digest = "a" * 64
    profile = matched_study_profile("sha256:" + digest)
    assert profile.model == "BAAI/bge-small-en-v1.5" and profile.model_version == MODEL_REVISION
    assert profile.generator == "cloe-bge-onnx-cpu" and profile.generator_version == "v1:" + digest
    assert matched_study_profile("sha256:" + "b" * 64).identity != profile.identity
    with pytest.raises(ValueError, match="matched_exact_artifact_profile"):
        matched_study_profile(digest)


def test_matched_worker_seal_refuses_changed_model_text_in_preparation(tmp_path: Path) -> None:
    pair, *_ = _bind(tmp_path)
    root = tmp_path / "prepare"
    root.mkdir()
    prepared = replace(SyntheticStudy(root).build().preparation,
                       publication_identity=str(digest_json(pair.postgres.to_dict())))
    document, *rest = prepared.documents
    changed_document = replace(document, _model_text="Different generated text")
    changed = replace(prepared, documents=(changed_document, *rest))
    assert changed.comparable_state() == prepared.comparable_state()

    raw = _query_response(tmp_path / "changed-worker", pair, preparation=changed)
    response = raw.parse()
    with pytest.raises(ValueError, match="matched_exact_document_input"):
        matched_worker_seal(
            pair, changed, response, request_sha256=response.request_sha256,
            controller_admission_sha256=raw.digests["admission"],
        )


@pytest.mark.parametrize("fault", ("text_subclass", "descriptor", "document", "documents", "surrogate"))
def test_matched_worker_seal_refuses_malformed_preparation(tmp_path: Path, fault: str) -> None:
    pair, *_ = _bind(tmp_path)
    root = tmp_path / "prepare"
    root.mkdir()
    prepared = replace(SyntheticStudy(root).build().preparation,
                       publication_identity=str(digest_json(pair.postgres.to_dict())))
    document, *rest = prepared.documents
    raw = _query_response(tmp_path / "worker", pair, preparation=prepared)

    class TextSubclass(str):
        pass

    if fault == "documents":
        changed = replace(prepared, documents=cast(tuple[PublicTextDocument, ...], list(prepared.documents)))
    else:
        if fault == "descriptor":
            document = replace(document, descriptor=cast(PublicTextDescriptor, document.descriptor.to_dict()))
        elif fault == "document":
            document = cast(PublicTextDocument, document.model_text)
        elif fault == "text_subclass":
            document = replace(document, _model_text=TextSubclass(document.model_text))
        else:
            document = replace(document, _model_text=chr(0xD800))
        changed = replace(prepared, documents=(document, *rest))

    response = raw.parse()
    with pytest.raises(ValueError, match="matched_exact_document_input"):
        matched_worker_seal(
            pair, changed, response, request_sha256=response.request_sha256,
            controller_admission_sha256=raw.digests["admission"],
        )


def test_matched_worker_seal_refuses_authenticated_document_substitution(tmp_path: Path) -> None:
    pair, *_ = _bind(tmp_path)
    root = tmp_path / "prepare"
    root.mkdir()
    made = SyntheticStudy(root).build().preparation
    prepared = replace(made, publication_identity=str(digest_json(pair.postgres.to_dict())))
    raw = _query_response(tmp_path / "changed", pair, "document_text", preparation=prepared)
    response = raw.parse()
    with pytest.raises(ValueError, match="matched_exact_record_census"):
        matched_worker_seal(
            pair, prepared, response, request_sha256=response.request_sha256,
            controller_admission_sha256=raw.digests["admission"],
        )

    raw = _query_response(tmp_path / "exact", pair, preparation=prepared)
    response = raw.parse()
    seal, seal_identity, read = matched_worker_seal(
        pair, prepared, response, request_sha256=response.request_sha256,
        controller_admission_sha256=raw.digests["admission"],
    )
    assert seal_identity == digest_json({
        "request": response.request_sha256, "report": response.report_sha256, "arm": seal.to_dict(),
    })
    assert seal.counts == {"records": len(prepared.documents) + 20, "queries": 20, "documents": len(prepared.documents)}
    assert response.generation is not None
    assert read(_vector_slot(pair)) == response.generation.embeddings[len(prepared.documents)].vector
    with pytest.raises(ValueError, match="matched_fit_document_scope"):
        matched_worker_fit(
            pair, cast(MatchedPostgres, None), prepared, response, scope=made._scope,
            request_sha256=response.request_sha256, controller_admission_sha256=raw.digests["admission"],
            baseline_readiness=cast(MatchedBaselineReadiness, None),
            expected_artifact_profile_identity=response.artifact_profile_identity,
        )
    incomplete = replace(prepared, v1_verified_pair_count=len(prepared.documents) + 1)
    partial, partial_identity, _ = matched_worker_seal(
        pair, incomplete, response, request_sha256=response.request_sha256,
        controller_admission_sha256=raw.digests["admission"],
    )
    assert partial.publication_coverage == "partial"
    assert partial_identity != seal_identity or seal.publication_coverage == "partial"
    raw = _query_response(tmp_path / "truncated", pair, "truncated", preparation=prepared)
    truncated = raw.parse()
    with pytest.raises(ValueError, match="matched_exact_truncated"):
        matched_worker_seal(
            pair, prepared, truncated, request_sha256=truncated.request_sha256,
            controller_admission_sha256=raw.digests["admission"],
        )
