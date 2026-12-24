"""Prove matched synthetic literal and refusal slots against disposable stores."""

from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import cast

import pytest
import retrieval_w5_matched_baselines as baselines
from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index.retrieval.query_contracts import QueryMode
from common_lore_index.storage.semantic_candidates import digest_json
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_body_fixtures import make_body_identity
from common_lore_index_test_support.retrieval_body_publication_fixture import (
    BodyStoreFixture,
    publish_body_fixture,
    write_body_home,
)
from common_lore_index_test_support.retrieval_evaluation_publication import (
    _load_and_validate_retained_attempt,
)
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    EVALUATOR,
    make_synthetic_archives,
    synthetic_policy,
    synthetic_result,
)
from common_lore_index_test_support.retrieval_w5_matched_integration import (
    assert_live_capture_refusals,
    assert_matched_worker_request,
    assert_matched_worker_shortfall,
    assert_synthetic_grading_custody,
    synthetic_vector_reader,
)
from common_lore_index_test_support.w5_public_text_artifacts import (
    synthetic_raw_component,
)
from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_grading import ExecutionState
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_public_text_request import ARM_PTX
from retrieval_public_text_response import ArmSeal, SealedRecord
from retrieval_semantic_generator_kernel import SemanticMode
from retrieval_w5_matched_attempt import (
    MatchedAttempt,
    RankCoverage,
    SlotPlan,
    classify_preflight,
)
from retrieval_w5_matched_baselines import (
    attest_matched_baselines,
    execute_matched_fusion,
    execute_matched_native,
)
from retrieval_w5_matched_design import Arm, ObservationState, Postflight, Preflight
from retrieval_w5_matched_exact import (
    matched_study_profile,
    matched_worker_fit,
    matched_worker_seal,
)
from retrieval_w5_matched_inputs import load_matched_input
from retrieval_w5_matched_launch import (
    MatchedLaunchPlan,
    MatchedRuntimeWitness,
    ranking_reservation,
)
from retrieval_w5_matched_postgres import MatchedPostgres, bind_matched_postgres
from retrieval_w5_matched_publications import (
    ProvisioningPublications,
    _PublicationSources,
    bind_matched_provisioning,
    bind_matched_publications,
    full_policy_digest,
    read_native_capture,
)
from retrieval_w5_matched_ranking_readback import reopen_closed_ranking
from retrieval_w5_matched_vector_read import MatchedVectorRead, _issue_vector_read


def test_disposable_publications_execute_literal_slots_and_never_call_controls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    custody = tmp_path / "custody"
    commitment = make_synthetic_archives().write(custody, include_grade=False)
    inputs = load_matched_input(custody, EVALUATOR, commitment)
    policy, bindings = synthetic_policy()
    identity = make_body_identity()
    source = tmp_path / "captured"
    # Physical publications have only public source roots. The full evaluator
    # policy still describes both deny controls and both factory pins prove it.
    published_bindings = {alias: bindings[alias] for alias in inputs.public_bindings}
    published_policy = replace(policy, bindings={key: policy.bindings[key] for key in published_bindings.values()})
    for alias in published_bindings:
        (source / alias).mkdir(parents=True)
    for row in inputs.files:
        (source / row.binding / row.path).write_bytes(row.content)

    sqlite_home = write_body_home(
        tmp_path / "sqlite", source, identity=identity, bindings=published_bindings, policy=published_policy,
    )
    sqlite = BodyStoreFixture(publish_body_fixture(sqlite_home, identity=identity, policy=policy))
    view = materialize_native_search_view(
        tmp_path / "native", manifest=sqlite.published.manifest, bundle=sqlite.published.bundle,
        store=sqlite.published.store, policy=policy, selected_aliases=inputs.public_bindings,
        include_extracted_metadata_for_non_body=False,
    )
    with temporary_postgres() as database:
        postgres_home = write_body_home(
            tmp_path / "postgres", source, identity=identity, bindings=published_bindings, policy=published_policy, postgres=database,
        )
        postgres = BodyStoreFixture(publish_body_fixture(
            postgres_home, identity=identity, policy=policy, psql_command=database.psql_command,
        ), psql_command=database.psql_command)
        config = load_graph_registry_config_home(postgres_home)
        assert isinstance(config, OpsConfig)
        lexical = build_graph_lexical_generation(
            config, identity.graph_id, authorize_body=True, selected_binding_ids=tuple(sorted(policy.selected_binding_ids)),
        )
        assert lexical.result == "published" and lexical.published is not None, lexical.refusal_code
        generation = lexical.published.lexical_generation_id
        vector_generation = [""]
        pg_reader = bind_matched_postgres(config, pin=postgres.pin, policy=policy,
                                          read_vector_generation=lambda: vector_generation[0] or None)
        capture_sources: _PublicationSources = {
            "sqlite": sqlite.pin, "postgres": postgres.pin, "sqlite_policy": policy, "postgres_policy": policy,
            "expected_policy_sha256": full_policy_digest(policy),
            "read_sqlite_capture": lambda: read_native_capture(view, sqlite.pin, policy),
            "read_postgres_capture": pg_reader,
        }
        provisioning = bind_matched_provisioning(inputs, **capture_sources)
        attempt_root = tmp_path / "attempt"
        attempt_root.mkdir(mode=0o700)
        ledger = attempt_root / "ranking"
        ledger.mkdir(mode=0o700)
        actual = []
        ranked_baselines = []
        active_plans: dict[tuple[int, Arm], SlotPlan] = {}
        vector_reads: list[int] = []

        scope = PrivateMarkerScope.create(("SYNTHETIC_PRIVATE_MARKER",))
        with pytest.raises(ValueError, match="postgres_vector_generation_source"):
            bind_matched_postgres(config, pin=pg_reader.publication, policy=policy)
        prepared = postgres.public_text(scope)
        assert prepared.documents
        def seal_for(preparation) -> ArmSeal:
            records = tuple(
                SealedRecord(f"ptx.d.{number:04}", ARM_PTX, SemanticMode.DOCUMENT, doc.identity,
                             (1.0, *([0.0] * 383)), 20, 20, 0, False)
                for number, doc in enumerate(preparation.documents, 1)
            )
            counts = MappingProxyType({"records": len(records), "documents": len(records), "queries": 0})
            return ArmSeal(ARM_PTX, "complete", None, records, counts, counts, (), (), "complete")

        rank_authority, grade_authority, grade_root = (tmp_path / name for name in ("authority", "grade-authority", "grade"))
        for path in (rank_authority, grade_authority, grade_root):
            path.mkdir(mode=0o700)
        plan = MatchedLaunchPlan(
            commitment, "synthetic", "a" * 64, "b" * 64, MatchedRuntimeWitness(*("c" * 64 for _ in range(7))),
            root_identity(attempt_root), root_identity(custody), root_identity(rank_authority), root_identity(grade_authority),
        )
        publish_member(rank_authority, f"reservation-{plan.identity()}.json", ranking_reservation(plan, plan.identity()))
        request = assert_matched_worker_request(provisioning, prepared, scope, plan.identity())
        assert_matched_worker_shortfall(
            tmp_path, plan, rank_authority, provisioning, prepared, scope, view, pg_reader,
        )
        vector_generation[0] = "unit-model-unused"
        with pytest.raises(ValueError, match="postgres_capture_drift"):
            assert_matched_worker_request(provisioning, prepared, scope, plan.identity())
        pair = bind_matched_publications(inputs, **capture_sources)
        with pytest.raises(ValueError, match="matched_exact_batch_already_bound"):
            assert_matched_worker_request(ProvisioningPublications(pair), prepared, scope, plan.identity())
        raw = synthetic_raw_component(tmp_path / "worker-response", request)
        response = raw.parse()
        seal, batch_seal, read_query = matched_worker_seal(
            pair, prepared, response, request_sha256=response.request_sha256,
            controller_admission_sha256=raw.digests["admission"],
        )
        assert response.generation is not None
        assert batch_seal == digest_json({
            "request": response.request_sha256, "report": response.report_sha256, "arm": seal.to_dict(),
        })
        assert seal.counts["documents"] == len(prepared.documents)
        assert matched_study_profile(response.artifact_profile_identity).generator_version == "v1:" + "2" * 64
        with monkeypatch.context() as patch:
            patch.setattr(MatchedPostgres, "query", lambda *args, **kwargs: pytest.fail("lexical ranked during preflight"))
            patch.setattr(baselines, "execute_native_baseline_task_with_breakdown",
                          lambda *args, **kwargs: pytest.fail("native ranked during preflight"))
            readiness = attest_matched_baselines(pair, view, pg_reader)
        observed = readiness.observations(pair)
        assert len(observed) == 44 and all(observed.values())
        assert all(slot.ordinal not in (21, 22) for slot in observed)
        with pytest.raises(ValueError, match="baseline_preflight_binding"):
            readiness.observations(replace(pair))
        with pytest.raises(ValueError, match="baseline_preflight_binding"):
            replace(readiness).observations(pair)
        with monkeypatch.context() as patch:
            patch.setattr(baselines, "probe_git_version", lambda _: "git-unavailable")
            unavailable = attest_matched_baselines(pair, view, pg_reader).observations(pair)
        assert all(value is (None if slot.arm is Arm.NATIVE else True) for slot, value in unavailable.items())
        fit = matched_worker_fit(
            pair, pg_reader, prepared, response, scope=scope, request_sha256=response.request_sha256,
            controller_admission_sha256=raw.digests["admission"], baseline_readiness=readiness,
            expected_artifact_profile_identity=response.artifact_profile_identity,
        )
        with pytest.raises(ValueError, match="matched_exact_artifact_profile"):
            matched_worker_fit(
                pair, pg_reader, prepared, response, scope=scope, request_sha256=response.request_sha256,
                controller_admission_sha256=raw.digests["admission"], baseline_readiness=readiness,
                expected_artifact_profile_identity="sha256:" + "3" * 64,
            )
        assert classify_preflight(pair, fit) is Preflight.READY
        assert classify_preflight(pair, replace(fit, reachable_baselines={})) is Preflight.TECHNICAL_FAILURE
        assert sum(len(tokens) for tokens in fit.document_tokens.values()) == seal.counts["documents"]
        assert len(fit.query_tokens) == seal.counts["queries"]
        attempt = MatchedAttempt(pair, fit, journal_root=ledger, launch_plan_sha256=plan.identity())
        with pytest.raises(ValueError, match="matched_exact_batch_already_bound"):
            bind_matched_provisioning(
                inputs, sqlite=sqlite.pin, postgres=pg_reader.publication,
                sqlite_policy=policy, postgres_policy=policy, expected_policy_sha256=full_policy_digest(policy),
                read_sqlite_capture=lambda: read_native_capture(view, sqlite.pin, policy),
                read_postgres_capture=pg_reader,
            )
        vectors_by_slot = {
            int(embedding.record_id.removeprefix("query:matched-")): embedding.vector
            for embedding in response.generation.embeddings if embedding.mode is SemanticMode.QUERY
        }

        inert_vector = synthetic_vector_reader(
            read_query=read_query, vectors_by_slot=vectors_by_slot, vector_reads=vector_reads,
            pair=pair, prepared=prepared, seal=seal, scope=scope, sqlite=sqlite,
            seal_for=seal_for, pg_reader=pg_reader, monkeypatch=monkeypatch, vector_generation=vector_generation,
        )

        def execute(plan: SlotPlan):
            assert plan.slot.ordinal not in (21, 22)
            if plan.slot.ordinal in (1, 23):
                active_plans[(plan.slot.ordinal, plan.slot.arm)] = plan
            if plan.slot.ordinal == 1 and plan.slot.arm is Arm.FUSION:
                result = execute_matched_fusion(plan, pair, pg_reader, read_exact_v2=inert_vector)
                assert result is not None and result.hits
                assert result.publication.lexical_generation_id == generation
                assert result.publication.vector_generation_id == "unit-model-unused"
                return result
            if (plan.slot.ordinal, plan.slot.arm) in {(1, Arm.NATIVE), (1, Arm.LEXICAL), (13, Arm.LEXICAL)}:
                result = readiness.rank(plan)
                assert result is not None
                assert result.fallback is (plan.slot.arm is Arm.NATIVE)
                ranked_baselines.append((plan.slot.ordinal, plan.slot.arm))
                return result
            if plan.slot.ordinal <= 20:
                # These fixtures exercise the journal shape. Literal slots below
                # exercise actual backend routes without loading any model.
                return synthetic_result(pair, plan.slot)
            assert plan.slot.arm in (Arm.NATIVE, Arm.LEXICAL)
            result = readiness.rank(plan)
            assert result is not None
            if plan.slot.arm is Arm.LEXICAL:
                assert result.publication.lexical_generation_id == generation
                assert result.publication.accepted_run_id == postgres.pin.run_id
            actual.append((plan.slot.ordinal, plan.slot.arm, len(result.hits), result.coverage))
            return result

        while attempt.run_next(execute, check_owner=lambda: None):
            pass
        assert vector_reads == [1]
        assert ranked_baselines == [(1, Arm.NATIVE), (1, Arm.LEXICAL), (13, Arm.LEXICAL)]
        assert set(actual) == {
            (23, Arm.NATIVE, 1, RankCoverage.COMPLETE), (23, Arm.LEXICAL, 1, RankCoverage.COMPLETE),
            (24, Arm.NATIVE, 0, RankCoverage.COMPLETE), (24, Arm.LEXICAL, 0, RankCoverage.COMPLETE),
        }
        result = attempt.close(postflight=Postflight.VERIFIED)
        grade_spool = tmp_path / "grade-spool"
        grade_spool.mkdir(mode=0o700)
        for retained in (sqlite.published, postgres.published):
            _, observed_manifest, _, _, _, observed_bundle, _ = _load_and_validate_retained_attempt(
                retained.attempt_root, retained.receipt, identity.graph_id, spool_dir=grade_spool,
            )
            assert observed_manifest.manifest_id == retained.manifest.manifest_id
            assert observed_bundle.bundle_id == retained.bundle.bundle_id
            assert not list(grade_spool.iterdir())
        grader_reader = bind_matched_postgres(
            config, pin=pg_reader.publication, policy=policy, read_vector_generation=lambda: vector_generation[0],
        )
        grader_pair = bind_matched_publications(
            inputs, sqlite=sqlite.pin, postgres=grader_reader.publication,
            sqlite_policy=policy, postgres_policy=policy, expected_policy_sha256=full_policy_digest(policy),
            read_sqlite_capture=lambda: read_native_capture(view, sqlite.pin, policy),
            read_postgres_capture=grader_reader,
        )
        sealed = reopen_closed_ranking(
            ledger, grader_pair, journal_sha256=result.journal_sha256, expected_owner=result.owner_identity,
            launch_plan_sha256=plan.identity(),
        )
        assert grader_pair is not pair and sealed is not result
        assert_synthetic_grading_custody(
            plan=plan, sealed=sealed, rank_authority=rank_authority, grade_authority=grade_authority,
            grade_root=grade_root, attempt_root=attempt_root, custody=custody, grader_pair=grader_pair,
            tmp_path=tmp_path,
        )
        assert sum(row.state is ObservationState.CONTROL_CHECKED for row in result.events) == 8

        native = active_plans[(1, Arm.NATIVE)]
        with monkeypatch.context() as patch:
            patch.setattr(baselines, "execute_native_baseline_task_with_breakdown",
                          lambda *args, **kwargs: (ExecutionState.REFUSED, None, 0, None, None))
            with pytest.raises(ValueError, match="native_refused"):
                execute_matched_native(native, pair, view)

        def mutate_view(*_args, **_kwargs):
            (view.view_root / view.selected_relative_paths[0]).write_bytes(b"changed")
            raise OSError("synthetic native error")

        first_file = view.view_root / view.selected_relative_paths[0]
        preserved = first_file.read_bytes()
        with monkeypatch.context() as patch:
            patch.setattr(baselines, "execute_native_baseline_task_with_breakdown", mutate_view)
            with pytest.raises(ValueError, match="mismatch|too_large|changed"):
                execute_matched_native(native, pair, view)
        first_file.write_bytes(preserved)

        fusion = active_plans[(1, Arm.FUSION)]
        alternate = next(
            SlotPlan(candidate, inputs.tasks[candidate.ordinal - 1], None, fusion.selected_binding_ids)
            for candidate in inputs.slots if candidate.arm is Arm.FUSION and candidate != fusion.slot
            and tuple(pair.binding_ids[alias] for alias in inputs.tasks[candidate.ordinal - 1].bindings)
            == fusion.selected_binding_ids
        )
        wrong_slot = inert_vector(alternate)
        with pytest.raises(ValueError, match="vector_read_binding"):
            execute_matched_fusion(fusion, pair, pg_reader, read_exact_v2=lambda _: wrong_slot)

        unavailable_calls = []
        def unavailable_vector(active: SlotPlan) -> None:
            unavailable_calls.append(active)
        assert execute_matched_fusion(fusion, pair, pg_reader, read_exact_v2=unavailable_vector) is None
        assert len(unavailable_calls) == 1 and unavailable_calls[0] is fusion

        receipt = inert_vector(fusion)
        rank = execute_matched_fusion(fusion, pair, pg_reader, read_exact_v2=lambda _: receipt)
        assert rank is not None and rank.hits
        with pytest.raises(ValueError, match="vector_read_consumed"):
            execute_matched_fusion(fusion, pair, pg_reader, read_exact_v2=lambda _: receipt)

        vector_arm, vector_publication = inert_vector(fusion).consume(fusion, pair)
        with pytest.raises(ValueError, match="vector_read_binding"):
            execute_matched_fusion(
                fusion, pair, pg_reader, read_exact_v2=lambda _: cast(MatchedVectorRead, (vector_arm, vector_publication)),
            )
        with pytest.raises(ValueError, match="vector_accepted_drift"):
            execute_matched_fusion(
                fusion, pair, pg_reader, read_exact_v2=lambda active: _issue_vector_read(
                    active, pair, replace(vector_arm, execution_state=ExecutionState.UNAVAILABLE,
                                          observed_accepted_publication={"run_id": pair.postgres.run_id + 1}), vector_publication,
                ),
            )
        with pytest.raises(ValueError, match="vector_refused_or_truncated"):
            execute_matched_fusion(
                fusion, pair, pg_reader, read_exact_v2=lambda active: _issue_vector_read(
                    active, pair, replace(vector_arm, truncated=True), replace(vector_publication, vector_generation_id=None),
                ),
            )

        # A lexical privacy or provenance violation outranks a missing
        # identity and prevents even entering the vector reader.
        literal_request = active_plans[(23, Arm.LEXICAL)].lexical_request
        assert literal_request is not None
        literal = pg_reader.query(literal_request)
        hit, = literal.hits
        provenance = {key: value for key, value in literal.provenance.items()
                      if key not in ("accepted_run_id", "lexical_generation_id")}
        ranked = replace(literal, requested_mode=QueryMode.RANKED_DISCOVERY, effective_mode=QueryMode.RANKED_DISCOVERY,
                         provenance=provenance, scope=replace(literal.scope, publication_bundle_id=None))
        marker = "SYNTHETIC_PRIVATE_MARKER"
        leak = replace(hit, locator=replace(hit.locator, canonical_key="ordinary", evidence_key=marker))
        for corrupt, reason in (
            (replace(ranked, hits=(leak,)), "privacy_refused"),
            (replace(ranked, provenance=provenance | {"generation": 2}), "fusion_lexical_provenance"),
        ):
            with monkeypatch.context() as patch:
                patch.setattr(MatchedPostgres, "query", lambda *_args: corrupt)
                with pytest.raises(ValueError, match=reason):
                    execute_matched_fusion(fusion, pair, pg_reader, private_markers=(marker,),
                                           read_exact_v2=lambda _: pytest.fail("vector reached"))

        assert_live_capture_refusals(
            database=database, pg_reader=pg_reader, postgres_home=postgres_home,
            config=config, monkeypatch=monkeypatch,
        )
