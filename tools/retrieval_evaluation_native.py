"""Real native-tool baseline adapter using git grep --no-index and caller-side handoff helpers (S3)."""

from __future__ import annotations

import json
import time

from common_lore_index.retrieval.projection_chunks import frame_digest
from common_lore_index.retrieval.query_contracts import (
    CapabilityState, DEFAULT_ORDERING_POLICY_VERSION, EvaluationLocator,
    FallbackDisclosure, MatchSurface, OmissionRecord, QUERY_CONTRACT_VERSION,
    QueryEnvelope, QueryHit, QueryMode, QueryScope, refused_envelope, unavailable_envelope,
)
from portable_handoff import recheck as handoff_recheck
from retrieval_evaluation_accounting import ByteLayerAccounting, EvaluatorByteBreakdownV1, ExecutionState
from retrieval_evaluation_git_grep import (
    DEFAULT_GIT_GREP_TIMEOUT_SECONDS as DEFAULT_GIT_GREP_TIMEOUT_SECONDS,
    DEFAULT_MAX_STDOUT_BYTES as DEFAULT_MAX_STDOUT_BYTES,
    GitGrepRunResult as GitGrepRunResult,
    build_git_grep_argv as build_git_grep_argv,
    classify_git_grep_exit as classify_git_grep_exit,
    parse_git_grep_z_output as parse_git_grep_z_output,
    probe_git_version as probe_git_version,
    resolve_git_executable as resolve_git_executable,
    run_git_grep_process as run_git_grep_process,
)
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_scope import NativeEvaluationRequest, source_path_matches_prefix
from retrieval_evaluation_views import MaterializedNativeView
from source_navigation_consumer import navigate as consumer_navigate

def _env_bytes(env: QueryEnvelope) -> int:
    return len(json.dumps(env.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))


def _execute_direct_handoff_native(
    task: NativeEvaluationRequest, view: MaterializedNativeView, scope: QueryScope, requested_mode: QueryMode,
) -> tuple[ExecutionState, QueryEnvelope, int, ByteLayerAccounting]:
    t0, plan = time.perf_counter_ns(), task.permitted_query_plan
    binding_id, alias, rel_path = str(plan["binding_id"]), str(plan["binding_alias"]), str(plan["source_relative_path"])
    start_line, end_line, expected_sub = int(plan["start_line"]), int(plan["end_line"]), str(plan["expected_substring"])
    if binding_id not in scope.selected_binding_ids or not source_path_matches_prefix(rel_path, scope.source_path_prefix):
        code = "direct_handoff_scope_mismatch"
        env = refused_envelope(
            requested_mode=requested_mode, scope=scope, refusal_code=code,
            omissions=(OmissionRecord(binding_id=binding_id or "scope", source_relative_path=None,
                                      reason_code=code, detail="native direct handoff is outside the frozen task scope"),),
        )
        return ExecutionState.REFUSED, env, 0, ByteLayerAccounting(0)
    repo_id = f"repo:{task.graph_id}"
    nav_res = consumer_navigate(
        graph_id=task.graph_id, repository_identity=repo_id, bindings={binding_id: view.view_root / alias},
        source_check=lambda text: expected_sub in text,
        handoff={"repository_identity": repo_id, "binding_id": binding_id, "source_relative_path": rel_path, "start_line": start_line, "end_line": end_line},
        tool_call=None,
    )
    handoff_record = {
        "version": 1, "task": task.question,
        "references": [{"id": f"ref-{task.task_id}", "repository_identity": repo_id, "root": {"key": alias, "origin": "caller_mapping"}, "source_relative_path": rel_path, "range": [start_line, end_line], "origin": "native", "selection": "direct"}],
        "findings": [], "questions": [], "next_checks": [], "negative_searches": [],
    }
    rechecked = handoff_recheck(
        handoff_record, [f"ref-{task.task_id}"], {(repo_id, "caller_mapping", alias): view.view_root / alias},
        source_check=lambda _ref, text: expected_sub in text,
    )
    elapsed = time.perf_counter_ns() - t0
    verified = nav_res.get("outcome") == "verified" and nav_res.get("graph_calls") == 0 and len(rechecked) == 1 and rechecked[0].get("source_check") is True
    hits = (
        (QueryHit(locator=EvaluationLocator(binding_id, rel_path, start_line, end_line), match_surface=MatchSurface.DIRECT_HANDOFF, rank=1, score=1.0, snippet_digest=frame_digest("sha256", (expected_sub,))),)
        if verified else ()
    )
    env = QueryEnvelope(
        contract_version=QUERY_CONTRACT_VERSION, requested_mode=requested_mode, effective_mode=requested_mode,
        match_surface=MatchSurface.DIRECT_HANDOFF, scope=scope, ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION,
        capability_state=CapabilityState.AVAILABLE, hits=hits, scope_complete=True,
        provenance={"adapter_id": "native_tools_baseline", "backend": "native_filesystem"},
    ).validate()
    return ExecutionState.COMPLETED, env, elapsed, ByteLayerAccounting(observed_output_payload_bytes=len(expected_sub.encode("utf-8")))


def execute_native_baseline_task_with_breakdown(
    task: NativeEvaluationRequest,
    view: MaterializedNativeView,
    *,
    git_executable: str | None = None,
) -> tuple[ExecutionState, QueryEnvelope, int, ByteLayerAccounting, EvaluatorByteBreakdownV1]:
    """Execute one evaluation task over the authorized view and return versioned byte/work breakdown."""
    requested_mode = QueryMode(task.requested_mode)
    selected_b_ids = tuple(sorted(binding_id_for_alias(a, task.graph_id) for a in task.selected_bindings))
    scope = QueryScope(
        graph_id=task.graph_id, backend="native_filesystem",
        selected_binding_ids=selected_b_ids, source_path_prefix=task.source_path_prefix,
    )
    if requested_mode == QueryMode.GRAPH_INVESTIGATION:
        env = unavailable_envelope(requested_mode=requested_mode, scope=scope, reason="native_filesystem_has_no_typed_graph_relationships")
        return (
            ExecutionState.UNAVAILABLE, env, 0, ByteLayerAccounting(observed_output_payload_bytes=0),
            EvaluatorByteBreakdownV1(raw_process_stdout_bytes=0, direct_selected_text_bytes=0, native_process_stdout_cap_bytes=DEFAULT_MAX_STDOUT_BYTES, decoded_candidate_count=0, returned_hit_count=0, serialized_envelope_bytes=_env_bytes(env), observed_output_payload_bytes=0),
        )
    unauthorized_reasons = [
        view.excluded_bindings[b_id] for b_id in selected_b_ids
        if b_id in view.excluded_bindings and view.excluded_bindings[b_id] != "binding_not_selected"
    ]
    if selected_b_ids and len(unauthorized_reasons) == len(selected_b_ids) and task.intended_match_surface == "captured_text":
        code = unauthorized_reasons[0]
        env = refused_envelope(
            requested_mode=requested_mode, scope=scope, refusal_code=code,
            omissions=(OmissionRecord(binding_id=selected_b_ids[0], source_relative_path=None, reason_code=code, detail=f"native view excludes unauthorized body scope ({code})"),),
        )
        return (
            ExecutionState.REFUSED, env, 0, ByteLayerAccounting(observed_output_payload_bytes=0),
            EvaluatorByteBreakdownV1(raw_process_stdout_bytes=0, direct_selected_text_bytes=0, native_process_stdout_cap_bytes=DEFAULT_MAX_STDOUT_BYTES, decoded_candidate_count=0, returned_hit_count=0, serialized_envelope_bytes=_env_bytes(env), observed_output_payload_bytes=0),
        )
    plan = task.permitted_query_plan
    if str(plan.get("workflow") or "") == "direct_handoff" or task.intended_match_surface == "direct_handoff":
        st, env, el, acct = _execute_direct_handoff_native(task, view, scope, requested_mode)
        sel_b = acct.observed_output_payload_bytes or 0
        return st, env, el, acct, EvaluatorByteBreakdownV1(
            raw_process_stdout_bytes=0, direct_selected_text_bytes=sel_b, native_process_stdout_cap_bytes=DEFAULT_MAX_STDOUT_BYTES,
            decoded_candidate_count=len(env.hits), returned_hit_count=len(env.hits), serialized_envelope_bytes=_env_bytes(env), observed_output_payload_bytes=sel_b,
        )

    scoped_paths = [
        p for p in view.selected_relative_paths
        if view.path_to_binding[p][0] in set(selected_b_ids)
        and source_path_matches_prefix(view.path_to_binding[p][1], task.source_path_prefix)
    ]
    surf_actual = (
        MatchSurface.STORED_METADATA
        if (scoped_paths and all(view.path_to_surface.get(p) == MatchSurface.STORED_METADATA for p in scoped_paths))
        or (not scoped_paths and task.intended_match_surface == "extracted_metadata")
        else MatchSurface.CAPTURED_TEXT
    )
    eff_mode = QueryMode.CURRENT_LITERAL_ENUMERATION if surf_actual == MatchSurface.STORED_METADATA else QueryMode.LITERAL_CAPTURED_TEXT
    fb = (
        FallbackDisclosure(caller_selected=True, from_mode=requested_mode, to_mode=eff_mode, reason_code="native_git_grep_fixed_string_scan")
        if requested_mode != eff_mode
        else None
    )
    if not scoped_paths:
        env = QueryEnvelope(
            contract_version=QUERY_CONTRACT_VERSION, requested_mode=requested_mode,
            effective_mode=eff_mode, match_surface=surf_actual, scope=scope,
            ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION,
            capability_state=CapabilityState.AVAILABLE, hits=(), scope_complete=True, fallback=fb,
        ).validate()
        return (
            ExecutionState.COMPLETED, env, 0, ByteLayerAccounting(0),
            EvaluatorByteBreakdownV1(raw_process_stdout_bytes=0, direct_selected_text_bytes=0, native_process_stdout_cap_bytes=DEFAULT_MAX_STDOUT_BYTES, decoded_candidate_count=0, returned_hit_count=0, serialized_envelope_bytes=_env_bytes(env), observed_output_payload_bytes=0),
        )

    exe = git_executable or resolve_git_executable()
    patterns: list[str] = list(plan.get("patterns") or [str(plan["query"])])
    fixed_strings = bool(plan.get("fixed_strings", True))
    ignore_case = bool(plan.get("ignore_case", False))
    limit = int(plan.get("limit", 10))

    total_elapsed, total_stdout, decoded_candidates = 0, 0, 0
    scored: dict[tuple[str, str, int], tuple[EvaluationLocator, int]] = {}
    for pat in patterns:
        argv = build_git_grep_argv(pat, scoped_paths, git_executable=exe, fixed_strings=fixed_strings, ignore_case=ignore_case)
        res = run_git_grep_process(argv, cwd=view.view_root)
        total_elapsed += res.elapsed_ns
        total_stdout += len(res.stdout_bytes)
        if res.status.startswith("failed"):
            failed_env = QueryEnvelope(
                contract_version=QUERY_CONTRACT_VERSION, requested_mode=requested_mode,
                effective_mode=requested_mode, match_surface=MatchSurface.NONE, scope=scope,
                ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION, capability_state=CapabilityState.FAILED,
                provenance={"adapter_id": "native_tools_baseline", "failure_reason": res.status},
            ).validate()
            return (
                ExecutionState.FAILED, failed_env, total_elapsed, ByteLayerAccounting(observed_output_payload_bytes=total_stdout),
                EvaluatorByteBreakdownV1(raw_process_stdout_bytes=total_stdout, direct_selected_text_bytes=0, native_process_stdout_cap_bytes=DEFAULT_MAX_STDOUT_BYTES, decoded_candidate_count=decoded_candidates, returned_hit_count=0, serialized_envelope_bytes=_env_bytes(failed_env), observed_output_payload_bytes=total_stdout),
            )
        parsed = parse_git_grep_z_output(res.stdout_bytes, path_to_binding=view.path_to_binding)
        decoded_candidates += len(parsed)
        for loc in parsed:
            key = (loc.binding_id, loc.source_relative_path, ((loc.start_line or 1) - 1) // 25)
            prev = scored.get(key)
            scored[key] = (loc, 1) if prev is None else (prev[0], prev[1] + 1)

    ordered = sorted(
        scored.values(),
        key=lambda item: (-item[1], item[0].binding_id, item[0].source_relative_path, item[0].start_line or 0),
    )[:limit]
    hits = tuple(QueryHit(locator=loc, match_surface=surf_actual, rank=idx, score=float(score)) for idx, (loc, score) in enumerate(ordered, start=1))
    env = QueryEnvelope(
        contract_version=QUERY_CONTRACT_VERSION, requested_mode=requested_mode,
        effective_mode=eff_mode, match_surface=surf_actual, scope=scope,
        ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION,
        capability_state=CapabilityState.AVAILABLE, hits=hits, scope_complete=True, fallback=fb,
        provenance={"adapter_id": "native_tools_baseline", "backend": "native_filesystem", "binary_files_policy": "-I (binary files skipped)"},
    ).validate()
    return (
        ExecutionState.COMPLETED, env, total_elapsed, ByteLayerAccounting(observed_output_payload_bytes=total_stdout),
        EvaluatorByteBreakdownV1(raw_process_stdout_bytes=total_stdout, direct_selected_text_bytes=0, native_process_stdout_cap_bytes=DEFAULT_MAX_STDOUT_BYTES, decoded_candidate_count=decoded_candidates, returned_hit_count=len(hits), serialized_envelope_bytes=_env_bytes(env), observed_output_payload_bytes=total_stdout),
    )


def execute_native_baseline_task(
    task: NativeEvaluationRequest, view: MaterializedNativeView, *, git_executable: str | None = None,
) -> tuple[ExecutionState, QueryEnvelope, int, ByteLayerAccounting]:
    """Execute one evaluation task using real git grep --no-index over the authorized view."""
    return execute_native_baseline_task_with_breakdown(task, view, git_executable=git_executable)[:4]
