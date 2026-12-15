import tempfile
from pathlib import Path

from agent.memory.store import MemoryStore


def make_store():
    tmp = tempfile.mkdtemp()
    return MemoryStore(Path(tmp) / "memory.sqlite3")


def test_project_and_task_lifecycle():
    store = make_store()
    project_id = store.get_or_create_project("/tmp/proj", "proj")
    assert store.get_or_create_project("/tmp/proj", "proj") == project_id  # idempotent

    task_id = store.create_task(project_id, "Do a thing", max_steps=10, max_seconds=600)
    task = store.get_task(task_id)
    assert task["status"] == "pending"
    assert task["project_id"] == project_id

    store.update_task_status(task_id, "running", steps_taken=1)
    task = store.get_task(task_id)
    assert task["status"] == "running"
    assert task["steps_taken"] == 1
    store.close()


def test_messages_and_checkpoints_roundtrip():
    store = make_store()
    project_id = store.get_or_create_project("/tmp/proj2", "proj2")
    task_id = store.create_task(project_id, "Task", max_steps=10, max_seconds=600)

    store.add_message(task_id, "user", "please fix the bug")
    store.add_message(task_id, "assistant", "looking into it")
    messages = store.get_messages(task_id)
    assert [m["role"] for m in messages] == ["user", "assistant"]

    store.save_checkpoint(task_id, 1, {"progress": "step1"})
    store.save_checkpoint(task_id, 2, {"progress": "step2"})
    latest = store.latest_checkpoint(task_id)
    assert latest["step_index"] == 2
    assert latest["state"]["progress"] == "step2"
    store.close()


def test_memory_search_finds_relevant_text():
    store = make_store()
    project_id = store.get_or_create_project("/tmp/proj3", "proj3")
    store.add_decision(project_id, "Chose SQLite for persistence", "simplicity and zero-ops")
    store.add_lesson(project_id, "Always sandbox filesystem writes")

    results = store.search_memory(project_id, "sandbox filesystem", top_k=5)
    assert any("sandbox" in r["content"] for r in results)
    store.close()


def test_repo_index_upsert_and_list():
    store = make_store()
    project_id = store.get_or_create_project("/tmp/proj4", "proj4")
    store.upsert_repo_file(project_id, "main.py", "python", 120, "entry point")
    store.upsert_repo_file(project_id, "main.py", "python", 150, "entry point updated")
    files = store.list_repo_files(project_id)
    assert len(files) == 1
    assert files[0]["size_bytes"] == 150
    store.close()
