import tempfile
from pathlib import Path

from agent.core.context import ContextBudget, build_context, estimate_tokens
from agent.memory.store import MemoryStore


def test_estimate_tokens_monotonic():
    assert estimate_tokens("a" * 400) > estimate_tokens("a" * 4)


def test_build_context_includes_goal_and_memory():
    tmp = Path(tempfile.mkdtemp())
    store = MemoryStore(tmp / "memory.sqlite3")
    project_id = store.get_or_create_project(str(tmp), "proj")
    task_id = store.create_task(project_id, "task", max_steps=10, max_seconds=600)
    store.add_decision(project_id, "Use SQLite for memory", "zero external services")

    messages = build_context(
        store, project_id, task_id, "Why did we choose SQLite for memory?", "main.py (python)",
        ContextBudget(max_tokens=2000, retrieval_top_k=5),
    )
    joined = "\n".join(m.content for m in messages)
    assert "Why did we choose SQLite for memory?" in joined
    assert "SQLite" in joined
    store.close()


def test_build_context_respects_small_budget_by_truncating():
    tmp = Path(tempfile.mkdtemp())
    store = MemoryStore(tmp / "memory.sqlite3")
    project_id = store.get_or_create_project(str(tmp), "proj2")
    task_id = store.create_task(project_id, "task", max_steps=10, max_seconds=600)

    big_summary = "x" * 20000
    messages = build_context(
        store, project_id, task_id, "goal", big_summary, ContextBudget(max_tokens=100, retrieval_top_k=2)
    )
    joined = "\n".join(m.content for m in messages)
    assert len(joined) < len(big_summary)
    store.close()
