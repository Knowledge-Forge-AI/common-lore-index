"""Generated W4 catalog for separate execution and grading projection tests."""

from common_lore_index.retrieval.intent_policy import NavigationIntent
from retrieval_evaluation_context_catalog import (
    CONTEXT_CATALOG_SCHEMA_VERSION, CONTEXT_FIXTURE_ID, TASK_FAMILIES,
    ContextEvaluationTask, ContextGoldTarget, ContextTaskCatalog,
)


def generated_context_catalog(*, query: str | None = None) -> ContextTaskCatalog:
    tasks = tuple(
        ContextEvaluationTask(
            task_id=f"synthetic-{number:02d}", task_family=TASK_FAMILIES[number % len(TASK_FAMILIES)],
            intent=NavigationIntent.DEFINITION, split="calibration" if number < 20 else "held_out",
            query=query if query is not None else f"generated query {number}", canonical_key=None,
            mode="ranked_discovery", scope="all", kind=None, expand_depth=0, budget_bytes=16384,
            expect_ambiguous=False, expect_duplicate_path=False,
            gold_targets=(ContextGoldTarget(f"synthetic-key-{number}", "core", f"sample-{number}.py", 3),),
        )
        for number in range(30)
    )
    return ContextTaskCatalog(CONTEXT_CATALOG_SCHEMA_VERSION, CONTEXT_FIXTURE_ID, tasks).validate()
