"""W5 recovery R5a: the split measurement equals ``matched_worker_fit`` over a combined request (spec section 5.1).

Disposable SQLite and PostgreSQL publications of the generated matched cohort, as in
``retrieval_w5_matched_adapter.int.test.py``, with unchanged test support. The worker responses come from
``synthetic_raw_component``; its ``mutate`` hook makes every token count a function of the record's text, so the
combined request and the two single-mode requests receive the same per-record counts, as a real tokenizer would.
Each single-mode response passes the verifier child; P builds its fit from the two child outputs only. The rank
guest's fit is ``matched_worker_fit`` over the combined response: without a vector generation on a partial cohort,
and with one on a complete cohort. ``MatchedPostgres.query`` and the native executor fail if called.
"""

from collections.abc import Callable
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
import retrieval_w5_matched_baselines as baselines
from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_body_fixtures import make_body_identity
from common_lore_index_test_support.retrieval_body_publication_fixture import (
    BodyStoreFixture, publish_body_fixture, write_body_home,
)
from common_lore_index_test_support.retrieval_w5_matched_fixture import EVALUATOR, make_synthetic_archives, synthetic_policy
from common_lore_index_test_support.w5_public_text_artifacts import synthetic_raw_component
import retrieval_w5_matched_floor as floor
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_w5_matched_attempt import FitObservation
from retrieval_w5_matched_baselines import attest_matched_baselines
from retrieval_w5_matched_exact import build_matched_worker_request, matched_worker_fit
from retrieval_w5_matched_inputs import load_matched_input
from retrieval_w5_matched_postgres import MatchedPostgres, bind_matched_postgres
from retrieval_w5_matched_publications import (
    _PublicationSources, bind_matched_provisioning, bind_matched_publications, full_policy_digest, read_native_capture,
)
from w5_preflight_diagnostic_exchange import read_verifier_output
from w5_preflight_diagnostic_measurement import fit_from_outputs, measure
from w5_preflight_diagnostic_output import canonical, read_measurement
from w5_preflight_diagnostic_requests import MeasuredText, build_split_requests, split_request_bytes
from w5_preflight_diagnostic_verifier import verify_split_response

PROFILE = "sha256:" + "2" * 64
PLAN = "d" * 64
MARKER = "SYNTHETIC_PRIVATE_MARKER"


def _tokens(over: str | None) -> Callable[[str], int]:
    """Text-determined token counts; ``over`` is the one record text counted above 512."""
    return lambda text: 600 if text == over else 1 + int(hashlib.sha256(text.encode()).hexdigest()[:4], 16) % 400


def _respond(root: Path, request: bytes, count: Callable[[str], int]):
    _, records = parse_worker_request(request)
    texts = {record.record_id: record.text for record in records}

    def mutate(report: dict[str, Any]) -> None:
        for row in report["embeddings"]:
            before = count(texts[row["record_id"]])
            row.update({"token_count_before_limit": before, "token_count_used": min(before, 512),
                        "overflow_chunks": int(before > 512), "truncated": before > 512})
        rows = report["embeddings"]
        partial = any(row["truncated"] for row in rows)
        report.update({"partial": partial, "status": "partial" if partial else "complete"})
        report["cost"].update({name: sum(row[name] for row in rows) for name in
                               ("token_count_before_limit", "token_count_used", "overflow_chunks")})
        report["cost"]["truncated_records"] = sum(1 for row in rows if row["truncated"])
    return synthetic_raw_component(root, request, mutate=mutate)


def _child(raw: Any, request: bytes, mode: str):
    output = verify_split_response(
        mode=mode, request_raw=request, members=dict(raw.members), expected_request_sha256=raw.digests["request"],
        expected_controller_admission_sha256=raw.digests["admission"], expected_artifact_profile_identity=PROFILE,
        expected_source_closure=dict(raw.closure))
    return read_verifier_output(output, mode=mode)


def _diagnose(tmp_path: Path, name: str, provisioning: Any, prepared: Any, scope: Any, pg_reader: Any,
              readiness: Any, count: Callable[[str], int], text: MeasuredText):
    """P's side: split, two worker runs, two verifier children, the fit and the measurement."""
    split = build_split_requests(provisioning, prepared, scope=scope, document_attempt_id=f"{name}-document",
                                 query_attempt_id=f"{name}-query", plan_sha256=PLAN, artifact_profile_identity=PROFILE)
    document = _child(_respond(tmp_path / f"{name}-d", split.document, count), split.document, "document")
    query = _child(_respond(tmp_path / f"{name}-q", split.query, count), split.query, "query")
    pair = provisioning._pair
    fit = fit_from_outputs(pair, pg_reader, prepared, split, document, query, baseline_readiness=readiness,
                           plan_sha256=PLAN, artifact_profile_identity=PROFILE)
    result = measure(pair, fit, baseline_readiness=readiness, postgres=pg_reader, plan_sha256=PLAN, requests=split,
                     preparation=prepared, text=text)
    assert read_measurement(canonical(result)) == result
    return split, document, fit, result


def _same_fit(diagnostic: FitObservation, guest: FitObservation) -> None:
    assert dict(diagnostic.document_tokens) == dict(guest.document_tokens)
    assert dict(diagnostic.query_tokens) == dict(guest.query_tokens)
    assert diagnostic.model_text_bytes == guest.model_text_bytes
    assert dict(diagnostic.reachable_baselines) == dict(guest.reachable_baselines)
    bound = [None if fit._shortfall_binding is None else (fit._shortfall_binding[0] == id(fit), fit._shortfall_binding[1])
             for fit in (diagnostic, guest)]
    assert bound[0] == bound[1]


def _evaluate(pair: Any, fit: FitObservation, readiness: Any, postgres: Any) -> tuple:
    result = floor.detailed_preflight(pair, fit, FitObservation, readiness, postgres, expected_plan_sha256=PLAN)
    old = floor.preflight_43d6659c(pair, fit, FitObservation)
    return result.verdict, result.floor, result.technical, result.measurement_sha256, old


def test_the_split_measurement_equals_the_combined_fit_on_partial_and_complete_cohorts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    custody = tmp_path / "custody"
    commitment = make_synthetic_archives().write(custody, include_grade=False)
    inputs = load_matched_input(custody, EVALUATOR, commitment)
    policy, bindings = synthetic_policy()
    identity = make_body_identity()
    source = tmp_path / "captured"
    published = {alias: bindings[alias] for alias in inputs.public_bindings}
    published_policy = replace(policy, bindings={key: policy.bindings[key] for key in published.values()})
    for alias in published:
        (source / alias).mkdir(parents=True)
    for row in inputs.files:
        (source / row.binding / row.path).write_bytes(row.content)
    sqlite_home = write_body_home(tmp_path / "sqlite", source, identity=identity, bindings=published,
                                  policy=published_policy)
    sqlite = BodyStoreFixture(publish_body_fixture(sqlite_home, identity=identity, policy=policy))
    view = materialize_native_search_view(
        tmp_path / "native", manifest=sqlite.published.manifest, bundle=sqlite.published.bundle,
        store=sqlite.published.store, policy=policy, selected_aliases=inputs.public_bindings,
        include_extracted_metadata_for_non_body=False,
    )
    with temporary_postgres() as database:
        postgres_home = write_body_home(tmp_path / "postgres", source, identity=identity, bindings=published,
                                        policy=published_policy, postgres=database)
        postgres = BodyStoreFixture(publish_body_fixture(
            postgres_home, identity=identity, policy=policy, psql_command=database.psql_command,
        ), psql_command=database.psql_command)
        config = load_graph_registry_config_home(postgres_home)
        assert isinstance(config, OpsConfig)
        lexical = build_graph_lexical_generation(
            config, identity.graph_id, authorize_body=True, selected_binding_ids=tuple(sorted(policy.selected_binding_ids)),
        )
        assert lexical.result == "published", lexical.refusal_code
        vector_generation = [""]
        pg_reader = bind_matched_postgres(config, pin=postgres.pin, policy=policy,
                                          read_vector_generation=lambda: vector_generation[0] or None)
        sources: _PublicationSources = {
            "sqlite": sqlite.pin, "postgres": postgres.pin, "sqlite_policy": policy, "postgres_policy": policy,
            "expected_policy_sha256": full_policy_digest(policy),
            "read_sqlite_capture": lambda: read_native_capture(view, sqlite.pin, policy),
            "read_postgres_capture": pg_reader,
        }
        provisioning = bind_matched_provisioning(inputs, **sources)
        pair = provisioning._pair
        scope = PrivateMarkerScope.create((MARKER,))
        prepared = postgres.public_text(scope)
        text = MeasuredText(tuple(postgres.representations().verified_entries), tuple(postgres.spans()),
                            postgres.pin.run_id)
        monkeypatch.setattr(MatchedPostgres, "query", lambda *args, **kwargs: pytest.fail("lexical query ran"))
        monkeypatch.setattr(baselines, "execute_native_baseline_task_with_breakdown",
                            lambda *args, **kwargs: pytest.fail("native baseline ran"))
        readiness = attest_matched_baselines(pair, view, pg_reader)

        # R_D and R_Q partition exactly the combined request, under build_matched_worker_request's own formula.
        combined = build_matched_worker_request(provisioning, prepared, scope=scope, attempt_id="w5-combined",
                                                launch_plan_sha256=PLAN, artifact_profile_identity=PROFILE)
        split, _, _, _ = _diagnose(tmp_path, "w5-probe", provisioning, prepared, scope, pg_reader, readiness,
                                   _tokens(None), text)
        _, combined_records = parse_worker_request(combined)
        assert (*parse_worker_request(split.document)[1], *parse_worker_request(split.query)[1]) == combined_records
        header = json.loads(combined)
        assert split_request_bytes(
            combined_records, attempt_id="w5-combined", plan_identity=PLAN, publications=pair,
            publication_identity=header["publication_identity"], report_identity=header["representation_report_identity"],
            artifact_profile_identity=PROFILE) == combined
        assert json.loads(split.document)["input_identity"] != json.loads(split.query)["input_identity"]
        assert split.request_caps_passed is True
        with pytest.raises(ValueError, match="w5_diagnostic_attempt_ids$"):
            build_split_requests(provisioning, prepared, scope=scope, document_attempt_id="w5-same",
                                 query_attempt_id="w5-same", plan_sha256=PLAN, artifact_profile_identity=PROFILE)

        # Partial cohort: one document record over 512 tokens, no vector generation.
        over = prepared.documents[3].model_text
        partial_count = _tokens(over)
        split, document, diagnostic, result = _diagnose(tmp_path, "w5-partial", provisioning, prepared, scope,
                                                        pg_reader, readiness, partial_count, text)
        response_raw = _respond(tmp_path / "combined-partial", combined, partial_count)
        response = response_raw.parse()
        guest = matched_worker_fit(
            pair, pg_reader, prepared, response, scope=scope, request_sha256=response.request_sha256,
            controller_admission_sha256=response_raw.digests["admission"], baseline_readiness=readiness,
            expected_artifact_profile_identity=PROFILE, launch_plan_sha256=PLAN,
        )
        _same_fit(diagnostic, guest)
        assert diagnostic._shortfall_binding is not None and diagnostic._shortfall_binding[1] == PLAN
        assert _evaluate(pair, diagnostic, readiness, pg_reader) == _evaluate(pair, guest, readiness, pg_reader)
        assert result["conditions"]["F8_record_tokens"] == {"held": True, "count": 1}
        assert not result["conditions"]["T7_fusion_component_unready"]["held"] and result["disclosures"]["truncated"]
        assert result["measurement_sha256"] == _evaluate(pair, guest, readiness, pg_reader)[3]

        # P refuses a child output that does not match its partition.
        reordered = replace(document, records=tuple(reversed(document.records)))
        with pytest.raises(ValueError, match="w5_diagnostic_output_records$"):
            fit_from_outputs(pair, pg_reader, prepared, split, reordered, read_verifier_output(
                _child_raw(tmp_path, split, partial_count), mode="query"), baseline_readiness=readiness,
                plan_sha256=PLAN, artifact_profile_identity=PROFILE)

        # Complete cohort: P measures without a generation; the guest's fit is bound after vector provisioning.
        complete_count = _tokens(None)
        _, _, diagnostic, result = _diagnose(tmp_path, "w5-complete", provisioning, prepared, scope, pg_reader,
                                             readiness, complete_count, text)
        observed = _evaluate(pair, diagnostic, readiness, pg_reader)
        response_raw = _respond(tmp_path / "combined-complete", combined, complete_count)
        response = response_raw.parse()
        vector_generation[0] = "unit-model-unused"
        provisioned = bind_matched_publications(inputs, **sources)
        provisioned_readiness = attest_matched_baselines(provisioned, view, pg_reader)
        guest = matched_worker_fit(
            provisioned, pg_reader, prepared, response, scope=scope, request_sha256=response.request_sha256,
            controller_admission_sha256=response_raw.digests["admission"], baseline_readiness=provisioned_readiness,
            expected_artifact_profile_identity=PROFILE,
        )
        _same_fit(diagnostic, guest)
        assert diagnostic._shortfall_binding is None is guest._shortfall_binding
        assert observed == _evaluate(provisioned, guest, provisioned_readiness, pg_reader)
        assert observed[0] is floor.Preflight.READY and result["measurement_sha256"] == observed[3]
        assert not [name for name, entry in result["conditions"].items() if entry["held"]]


def _child_raw(tmp_path: Path, split: Any, count: Callable[[str], int]) -> bytes:
    raw = _respond(tmp_path / "w5-refusal-q", split.query, count)
    return verify_split_response(
        mode="query", request_raw=split.query, members=dict(raw.members), expected_request_sha256=raw.digests["request"],
        expected_controller_admission_sha256=raw.digests["admission"], expected_artifact_profile_identity=PROFILE,
        expected_source_closure=dict(raw.closure))
