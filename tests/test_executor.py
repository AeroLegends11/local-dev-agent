import json
import tempfile
from pathlib import Path

from agent.config import Settings
from agent.core.executor import AgentExecutor
from agent.memory.store import MemoryStore
from agent.providers.mock_provider import MockProvider
from agent.repo_index.indexer import index_project


def make_project():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "README.md").write_text("# Demo project\n")
    store = MemoryStore(tmp / ".localagent" / "memory.sqlite3")
    project_id = store.get_or_create_project(str(tmp), "demo")
    index_project(tmp, store, project_id)
    return tmp, store, project_id


def test_executor_writes_file_then_completes():
    tmp, store, project_id = make_project()
    task_id = store.create_task(project_id, "Create a greeting file", max_steps=10, max_seconds=600)

    responses = [
        json.dumps({
            "action": "write_file",
            "args": {"path": "greeting.txt", "content": "hello from agent"},
            "message": "Writing greeting file",
        }),
        json.dumps({"action": "done", "message": "Task complete"}),
    ]
    provider = MockProvider(scripted_responses=responses)
    settings = Settings()
    settings.raw["provider"] = "mock"

    executor = AgentExecutor(settings, provider, store, str(tmp), project_id)
    log = executor.run_task(task_id, "Create greeting.txt with a friendly message")

    assert (tmp / "greeting.txt").read_text() == "hello from agent"
    assert log[-1].action == "done"
    task = store.get_task(task_id)
    assert task["status"] == "done"
    store.close()


def test_executor_stops_on_step_budget():
    tmp, store, project_id = make_project()
    task_id = store.create_task(project_id, "Loop forever", max_steps=2, max_seconds=600)

    # Always returns a no-op list_dir action, never "done".
    responses = [json.dumps({"action": "list_dir", "args": {"path": "."}, "message": "looking"})] * 10
    provider = MockProvider(scripted_responses=responses)
    settings = Settings()
    settings.raw["provider"] = "mock"

    executor = AgentExecutor(settings, provider, store, str(tmp), project_id)
    executor.run_task(task_id, "never finishes")

    task = store.get_task(task_id)
    assert task["status"] == "paused"
    assert task["steps_taken"] == 2
    store.close()


def test_executor_pauses_on_destructive_op_without_approval():
    tmp, store, project_id = make_project()
    task_id = store.create_task(project_id, "Overwrite readme", max_steps=5, max_seconds=600)

    responses = [
        json.dumps({
            "action": "write_file",
            "args": {"path": "README.md", "content": "overwritten"},
            "message": "Overwriting README",
        })
    ]
    provider = MockProvider(scripted_responses=responses)
    settings = Settings()
    settings.raw["provider"] = "mock"

    executor = AgentExecutor(settings, provider, store, str(tmp), project_id)
    executor.run_task(task_id, "overwrite readme", auto_approve_destructive=False)

    task = store.get_task(task_id)
    assert task["status"] == "paused"
    # File should remain unchanged since approval was never granted.
    assert (tmp / "README.md").read_text() == "# Demo project\n"
    store.close()
