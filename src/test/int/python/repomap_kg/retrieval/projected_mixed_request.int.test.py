"""Projected mixed-v1 slots reach real adapters with generated public data."""

from collections.abc import Callable
from dataclasses import asdict, replace
from functools import partial
from inspect import getfile
from itertools import product
from pathlib import Path
from unittest.mock import patch
import sys

import pytest

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index.retrieval.projection_build import build_captured_text_projection
from common_lore_index.retrieval.query_contracts import EvaluationLocator
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_evaluation_canaries import assert_canary_free
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    MIXED_V1_GRAPH_ID, binding_id_for_alias, write_mixed_v1_postgres_home, write_mixed_v1_sqlite_home,
)
from common_lore_index_test_support.retrieval_evaluation_publication import (
    publish_and_load_postgres_corpus, publish_and_load_sqlite_corpus,
)
from common_lore_index_test_support.w5_generator_support import GeneratorFixtureReader
from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_graph import execute_graph_baseline_task
from retrieval_evaluation_mixed_admission import MixedAdmission, read_completed_mixed_attempt, run_claimed_mixed_attempt
from retrieval_evaluation_mixed_generated_grade import RELEASE_SCHEMA, grade_generated_mixed_attempt
from retrieval_evaluation_mixed_terminal import VerifiedMixedObservationStream
from retrieval_evaluation_mixed_native_delivery import native_command_sha256, receive_native_delivery
from retrieval_evaluation_mixed_request import SCHEMA, MixedExecutionRequest, decode_mixed_execution_request
from retrieval_evaluation_mixed_schedule import SCHEMA as SCHEDULE_SCHEMA, ScheduledMixedRequest
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_observation_contracts import expected_publication_pin
from retrieval_evaluation_reference import execute_projection_reference_task
from retrieval_evaluation_repetitions import TaskOutcome, capture_task_repetitions
from retrieval_evaluation_schema import EvaluationTask, GoldTarget
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_views import MaterializedNativeView, materialize_native_search_view
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json, strict_json


def _request_bytes(
    arm: str, destination: str, mode: str, surface: str, plan: dict[str, object],
    *, task_id: str = "synthetic-invoice", repetition: int = 1,
) -> bytes:
    key = "native_view_sha256" if arm == "native_tools_baseline" else "publication_sha256"
    return canonical_bytes({
        "schema": SCHEMA, "task_id": task_id, "arm": arm, "repetition": repetition,
        "graph_id": MIXED_V1_GRAPH_ID, "generation": 1, "selected_bindings": ["core"],
        "source_path_prefix": "shared/", "requested_mode": mode, "intended_match_surface": surface,
        "question": "Find the generated invoice.", "query_plan": plan, "destination": {key: destination},
    })


def _project(
    arm: str, destination: str, mode: str, surface: str, plan: dict[str, object],
) -> MixedExecutionRequest:
    raw = _request_bytes(arm, destination, mode, surface, plan)
    return decode_mixed_execution_request(raw, expected_sha256=digest_bytes(raw), destination_sha256=destination)


Route = tuple[str, str, str, dict[str, object], Callable[[MixedExecutionRequest], TaskOutcome]]


_GENERATED_NATIVE_CHILD = """
from pathlib import Path
from unittest.mock import patch
import sys
source = Path(sys.argv[1])
sys.path[:0] = [str(source / "tools"), str(source / "src/main/python")]
from retrieval_evaluation_mixed_request import decode_mixed_execution_request
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_views import MaterializedNativeView
from retrieval_supplement_primitives import canonical_bytes, strict_json

document = strict_json(bytes.fromhex(sys.argv[2]))
view = MaterializedNativeView(
    Path(document["root"]), tuple(document["paths"]),
    {key: tuple(value) for key, value in document["bindings"].items()},
    document["surfaces"], document["excluded"],
)
request = decode_mixed_execution_request(
    bytes.fromhex(sys.argv[3]), expected_sha256=sys.argv[4], destination_sha256=sys.argv[5],
)
state, envelope, _, _ = execute_native_baseline_task(request, view)
assert state == "completed"
sys.stdout.buffer.write(canonical_bytes(envelope.to_dict(), ascii_only=True) + bytes((10,)))
"""


def _prove_generated_grading(
    directory: Path, declaration: bytes, schedule: bytes, authority: MixedAdmission,
    destinations: tuple[str, ...], terminal: str, evidence: VerifiedMixedObservationStream,
) -> None:
    assert evidence.native_stdout is not None
    gold_root = directory.parent.parent / "generated-gold"
    grade_root = directory.parent.parent / "generated-grade"
    failed_root = directory.parent.parent / "generated-grade-failure"
    binding = binding_id_for_alias("core")
    for root in (gold_root, grade_root, failed_root):
        root.mkdir(mode=0o700)
    gold = canonical_bytes([
        EvaluationTask(
            task_id=task_id, family="exact_symbol_and_partial_name", split="calibration",
            question="Find the generated invoice.", permitted_query_plan={"fixture": "invoice"},
            graph_id=MIXED_V1_GRAPH_ID, generation=generation, selected_bindings=("core",),
            source_path_prefix="shared/", requested_mode="ranked", intended_match_surface="body",
            comparability_stratum="body", comparator_exposure={},
            gold_targets=(GoldTarget(EvaluationLocator(binding, "shared/invoice.py"), 1, "Generated invoice"),),
            expected_capability_state="supported", expected_refusal_code=None, grading_rule="ranked_positive",
        ).to_dict()
        for task_id, generation in authority.cases
    ])
    publish_member(gold_root, "gold.json", gold)
    release = {
        "schema": RELEASE_SCHEMA, "attempt_id": directory.name,
        "admission_sha256": authority.admission_sha256, "schedule_sha256": digest_bytes(schedule),
        "rank_terminal_sha256": terminal, "rank_journal_sha256": evidence.journal_sha256,
        "native_stdout_sha256": evidence.native_stdout.sha256,
        "destinations_sha256": digest_bytes(canonical_bytes(destinations)), "gold_sha256": digest_bytes(gold),
        "grade_root_identity": root_identity(grade_root),
    }

    def grade(root: Path, **updates: str) -> Path:
        raw = canonical_bytes(release | {"grade_root_identity": root_identity(root)} | updates)
        return grade_generated_mixed_attempt(
            directory, gold_root, root, raw, declaration, schedule, authority,
            expected_release_sha256=digest_bytes(raw), destinations=destinations,
        )

    grade_read = "retrieval_evaluation_mixed_generated_grade.read_member"
    with patch(grade_read, side_effect=AssertionError("grading read before rank verification")):
        with pytest.raises(ValueError, match="member_digest_mismatch"):
            grade(grade_root, rank_terminal_sha256=digest_bytes(b"substituted terminal"))
        with pytest.raises(ValueError, match="rank_evidence"):
            grade(grade_root, native_stdout_sha256=digest_bytes(b"substituted receiver digest"))
        with pytest.raises(ValueError, match="release_inputs"):
            grade(grade_root, destinations_sha256=digest_bytes(b"substituted destinations"))
        with pytest.raises(ValueError, match="rank_evidence"):
            grade(grade_root, rank_journal_sha256=digest_bytes(b"substituted journal"))
        raw = canonical_bytes(release)
        with pytest.raises(ValueError, match="grade_root_binding"):
            grade_generated_mixed_attempt(
                directory, gold_root, failed_root, raw, declaration, schedule, authority,
                expected_release_sha256=digest_bytes(raw), destinations=destinations,
            )
    assert list(grade_root.iterdir()) == [] and list(failed_root.iterdir()) == []

    result = strict_json(grade(grade_root).read_bytes())
    assert result["status"] == "completed"
    rows = result["rows"]
    assert [row["slot_ordinal"] for row in rows] == list(range(216))
    assert {row["arm_id"] for row in rows} == set(W3_DEFAULT_ARMS)
    assert all(row["metrics"]["mrr@5"] > 0 for row in rows)
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        grade(failed_root, gold_sha256=digest_bytes(b"substituted gold"))
    assert strict_json((failed_root / "terminal.json").read_bytes())["status"] == "failed"
    for root in (grade_root, failed_root):
        with pytest.raises(ValueError, match="destination_exists"):
            grade(root)


def _prove_scheduled_mixed_observations(
    tmp_path: Path, routes: dict[str, Route], native_view: MaterializedNativeView,
) -> None:
    cases = tuple((f"generated-{index:02d}", 1) for index in range(12))
    entries = []
    payloads = []
    destinations = []
    request_payloads: dict[tuple[str, str, int], bytes] = {}
    view_payload = canonical_bytes({
        "root": str(native_view.view_root), "paths": native_view.selected_relative_paths,
        "bindings": dict(native_view.path_to_binding), "surfaces": dict(native_view.path_to_surface),
        "excluded": dict(native_view.excluded_bindings),
    }).hex()
    source_root = Path(__file__).resolve().parents[6]
    for arm, (task_id, generation), repetition in product(W3_DEFAULT_ARMS, cases, (1, 2, 3)):
        destination, mode, surface, plan, _ = routes[arm]
        raw = _request_bytes(arm, destination, mode, surface, plan, task_id=task_id, repetition=repetition)
        entries.append({"arm": arm, "task_id": task_id, "generation": generation, "repetition": repetition,
                        "request_sha256": digest_bytes(raw)})
        payloads.append(raw)
        destinations.append(destination)
        request_payloads[arm, task_id, repetition] = raw
    attempt = "synthetic-w2-scheduled-adapters"
    sources = {
        "integration.py": Path(__file__).read_bytes(),
        "controller.py": Path(getfile(run_claimed_mixed_attempt)).read_bytes(),
    }

    def admit(name: str) -> tuple[bytes, bytes, MixedAdmission]:
        schedule_raw = canonical_bytes({"schema": SCHEDULE_SCHEMA, "attempt_id": name, "entries": entries})
        declaration_raw = canonical_bytes({
            "schema": "cloe-mixed-held-out-admission-v1", "attempt_id": name,
            "schedule_sha256": digest_bytes(schedule_raw),
            "candidate_closure_digests": {key: digest_bytes(raw) for key, raw in sources.items()},
        })
        return declaration_raw, schedule_raw, MixedAdmission(digest_bytes(declaration_raw), cases)

    declaration, schedule_bytes, authority = admit(attempt)
    request_root = tmp_path / "generated-w2"
    request_root.mkdir(mode=0o700)
    attempts_root = tmp_path / "w2-attempts"
    attempts_root.mkdir(mode=0o700)
    for ordinal, payload in enumerate(payloads):
        publish_member(request_root, f"requests/{ordinal:03d}.json", payload)

    def resolve_fixture_destination(entry: ScheduledMixedRequest) -> str:
        return routes[entry.arm][0]

    calls = 0

    def execute(request: MixedExecutionRequest) -> tuple[TaskOutcome, bytes | None]:
        nonlocal calls
        calls += 1
        outcome = routes[request.arm][4](request)
        state, envelope, _, _ = outcome
        assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
        if request.arm != "native_tools_baseline":
            return outcome, None
        raw = request_payloads[request.arm, request.task_id, request.repetition]
        argv = (
            sys.executable, "-I", "-B", "-c", _GENERATED_NATIVE_CHILD, str(source_root),
            view_payload, raw.hex(), digest_bytes(raw), request.destination_sha256,
        )
        delivery = receive_native_delivery(
            argv, tmp_path, expected_command_sha256=native_command_sha256(argv, tmp_path), timeout_seconds=10,
        )
        assert delivery.within_limit
        return outcome, delivery.stdout

    def run():
        return run_claimed_mixed_attempt(
            attempts_root, request_root, declaration, schedule_bytes, sources, authority,
            resolve_destination=resolve_fixture_destination, execute=execute, validate_envelope=assert_canary_free,
        )

    directory = run()
    assert calls == 216
    with pytest.raises(FileExistsError):
        run()
    assert calls == 216
    terminal_sha256 = digest_bytes((directory / "terminal.json").read_bytes())

    def read(anchor):
        return read_completed_mixed_attempt(
            directory, declaration, schedule_bytes, authority,
            expected_terminal_sha256=anchor, expected_destinations=tuple(destinations),
        )

    evidence = read(terminal_sha256)
    assert evidence.observation_count == 216
    assert evidence.native_stdout is not None
    assert evidence.native_stdout.delivered_frames == 36 and evidence.native_stdout.meets_limit
    _prove_generated_grading(
        directory, declaration, schedule_bytes, authority, tuple(destinations), terminal_sha256, evidence,
    )
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        read(digest_bytes(b"substituted terminal"))
    (directory / "native.stdout.jsonl").write_bytes(b"substituted capture")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        read(terminal_sha256)

    drift_attempt = attempt + "-drift"
    drift_declaration, drift_schedule, drift_authority = admit(drift_attempt)

    def drift(entry: ScheduledMixedRequest) -> str:
        return resolve_fixture_destination(entry) if calls == 216 else digest_bytes(b"publication advanced")

    with pytest.raises(ValueError, match="destination_advanced"):
        run_claimed_mixed_attempt(
            attempts_root, request_root, drift_declaration, drift_schedule, sources, drift_authority,
            resolve_destination=drift, execute=execute, validate_envelope=assert_canary_free,
        )
    assert calls == 217
    drift_directory = attempts_root / drift_attempt
    assert strict_json((drift_directory / "report.json").read_bytes())["phase"] == "post_capture_destination"
    assert not (drift_directory / "native.stdout.jsonl").exists()


    def fail_run(name, executor, reason, error=ValueError):
        name = attempt + "-" + name
        failed_declaration, failed_schedule, failed_authority = admit(name)
        with pytest.raises(error, match=reason):
            run_claimed_mixed_attempt(
                attempts_root, request_root, failed_declaration, failed_schedule, sources, failed_authority,
                resolve_destination=resolve_fixture_destination, execute=executor, validate_envelope=assert_canary_free,
            )
        failed_directory = attempts_root / name
        assert strict_json((failed_directory / "terminal.json").read_bytes())["status"] == "failed"
        assert not (failed_directory / "native.stdout.jsonl").exists()

    def missing_delivery(request):
        outcome, _ = execute(request)
        return outcome, None

    def malformed_delivery(request):
        outcome, frame = execute(request)
        assert frame is not None
        return outcome, frame.rstrip(b"\n")

    def broken_non_native(request):
        if request.arm != "native_tools_baseline":
            raise RuntimeError("generated test callback failure")
        return execute(request)

    def interrupted(_request):
        raise KeyboardInterrupt("generated interruption")

    fail_run("missing-delivery", missing_delivery, "missing_native_stdout")
    fail_run("malformed-delivery", malformed_delivery, "native_stdout_frame")
    fail_run("broken-non-native", broken_non_native, "adapter_contract")
    fail_run("interruption", interrupted, "generated interruption", KeyboardInterrupt)



def test_projected_requests_reach_six_real_adapters(tmp_path: Path) -> None:
    work = tmp_path / "working"
    public_source = work / "core/shared/invoice.py"
    public_source.parent.mkdir(parents=True)
    public_source.write_text("class SyntheticInvoice:\n    pass\n", encoding="utf-8")
    alias = ("core",)
    binding = binding_id_for_alias("core")
    sqlite_home = write_mixed_v1_sqlite_home(tmp_path / "sqlite", work, declared_aliases=alias)
    sqlite = publish_and_load_sqlite_corpus(sqlite_home, selected_aliases=alias)
    with temporary_postgres() as pg:
        pg_home = write_mixed_v1_postgres_home(
            tmp_path / "postgres", work, host=pg.host, port=pg.port, database=pg.database, user=pg.user,
            password=pg.password, declared_aliases=alias,
        )
        postgres = publish_and_load_postgres_corpus(pg_home, selected_aliases=alias, psql_command=pg.psql_command)
        config = load_graph_registry_config_home(pg_home)
        assert isinstance(config, OpsConfig)
        assert build_graph_lexical_generation(
            config, MIXED_V1_GRAPH_ID, selected_binding_ids=(binding,), authorize_body=True,
        ).result == "published"

        routes: dict[str, Route] = {}
        for backend, published in (("sqlite", sqlite), ("postgresql", postgres)):
            single_binding_policy = replace(published.policy, bindings={binding: published.policy.bindings[binding]})
            pin = GeneratorFixtureReader(published, single_binding_policy, backend, pg.psql_command).read_pin()
            destination = digest_json(asdict(expected_publication_pin(pin)))
            arm = f"current_graph_baseline:{backend}"
            common: dict[str, object] = {"query": "SyntheticInvoice", "limit": 5}
            routes[arm] = (
                destination, "ranked_discovery", "stored_metadata", common,
                partial(execute_graph_baseline_task, home_root=published.home_root, expected_pin=pin,
                        psql_command=pg.psql_command),
            )
            direct_key = None
            for mode, surface, plan in (
                ("ranked_discovery", "stored_metadata", common),
                ("current_literal_enumeration", "stored_metadata", common),
                ("graph_investigation", "graph_topology", common | {"seed_node": "file:core/shared/invoice.py"}),
            ):
                task = _project(arm, destination, mode, surface, plan)
                state, envelope, _, _ = execute_graph_baseline_task(
                    task, published.home_root, expected_pin=pin, psql_command=pg.psql_command,
                )
                assert state == "completed", (backend, mode, state, envelope.provenance)
                assert {hit.locator.source_relative_path for hit in envelope.hits} == {"shared/invoice.py"}
                if mode == "ranked_discovery":
                    direct_key = envelope.hits[0].locator.canonical_key
            assert direct_key
            handoff = _project(arm, destination, "exact_identity", "direct_handoff", {"canonical_key": direct_key})
            state, envelope, _, _ = execute_graph_baseline_task(
                handoff, published.home_root, expected_pin=pin, psql_command=pg.psql_command,
            )
            assert state == "completed", (backend, handoff.requested_mode, state, envelope.provenance)
            assert {hit.locator.source_relative_path for hit in envelope.hits} == {"shared/invoice.py"}


            projection = build_captured_text_projection(published.projection_inputs(), published.policy)
            reference_arm = f"captured_projection_reference:{backend}"
            routes[reference_arm] = (
                destination, "literal_captured_text", "captured_text", common,
                partial(execute_projection_reference_task, projection=projection,
                        current_accepted=published.accepted_reference),
            )
            task = _project(reference_arm, destination, "literal_captured_text",
                            "captured_text", common)
            state, envelope, _, _ = execute_projection_reference_task(
                task, projection, current_accepted=published.accepted_reference,
            )
            assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"

        view = materialize_native_search_view(
            tmp_path / "native", manifest=postgres.manifest, bundle=postgres.bundle, store=postgres.store,
            policy=postgres.policy, selected_aliases=alias,
        )
        witness = view.materialization_witness
        assert witness is not None
        routes["native_tools_baseline"] = (
            witness.witness_digest, "literal_captured_text", "captured_text", {"query": "SyntheticInvoice"},
            partial(execute_native_baseline_task, view=view),
        )
        native_plans: tuple[tuple[str, str, dict[str, object]], ...] = (
            ("literal_captured_text", "captured_text", {"query": "SyntheticInvoice", "patterns": ["SyntheticInvoice"]}),
            ("exact_identity", "direct_handoff",
             {"binding_id": binding, "binding_alias": "core", "source_relative_path": "shared/invoice.py",
              "start_line": 1, "end_line": 1, "expected_substring": "class SyntheticInvoice"}),
        )
        for mode, surface, plan in native_plans:
            task = _project("native_tools_baseline", witness.witness_digest, mode, surface, plan)
            state, envelope, _, _ = execute_native_baseline_task(task, view)
            assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"

        fts = _project("postgres_native_fts:postgresql", digest_json(asdict(postgres.accepted_reference)),
                       "literal_captured_text", "captured_text",
                       {"query": "SyntheticInvoice", "lexical_query_style": "ranked_terms", "projection_query_mode": "lexical"})
        journal = admit_attempt(tmp_path, {"attempt_id": "synthetic-w2-projected", "candidate_closure_digests": {}}, {})
        observation = capture_task_repetitions(
            fts, fts.arm, fts.repetition, lambda: execute_postgres_native_fts_task(
                fts, pg_home, expected_publication=postgres.accepted_reference,
            ), journal, validate_envelope=assert_canary_free,
        )
        assert observation.state == "completed" and not observation.divergent
        assert observation.envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
        assert journal.observation_count == 2
        assert b"task_graded" not in (journal.directory / "observations.jsonl").read_bytes()
        routes["postgres_native_fts:postgresql"] = (
            digest_json(asdict(postgres.accepted_reference)), "literal_captured_text", "captured_text",
            {"query": "SyntheticInvoice", "lexical_query_style": "ranked_terms", "projection_query_mode": "lexical"},
            partial(execute_postgres_native_fts_task, postgres_home=pg_home, expected_publication=postgres.accepted_reference),
        )
        _prove_scheduled_mixed_observations(tmp_path, routes, view)
