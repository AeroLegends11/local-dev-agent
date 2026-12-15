"""FastAPI server: REST API + static web UI for the local agent.

Runs entirely on localhost. No external service calls are made beyond the
configured local Ollama daemon (also on localhost by default).
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.config import detect_gpu, load_settings, recommend_model_config
from agent.core.executor import AgentExecutor
from agent.memory.store import MemoryStore
from agent.providers.registry import get_provider
from agent.repo_index.indexer import index_project

STATIC_DIR = Path(__file__).parent / "web" / "static"

app = FastAPI(title="Local Dev Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:*", "http://localhost:*"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)

_settings = load_settings()
_running_tasks: dict[int, dict] = {}


def _store_for_project(root_path: str) -> MemoryStore:
    data_dir = Path(root_path) / _settings.data_dir_name
    return MemoryStore(data_dir / "memory.sqlite3")


class ProjectCreate(BaseModel):
    root_path: str
    name: Optional[str] = None


class TaskCreate(BaseModel):
    project_id: int
    root_path: str
    title: str
    max_steps: Optional[int] = None
    max_seconds: Optional[int] = None


class TaskRun(BaseModel):
    task_id: int
    root_path: str
    goal: str
    auto_approve_destructive: bool = False


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/resources")
def resources():
    gpu = detect_gpu()
    cpu_percent = None
    ram_percent = None
    try:
        import psutil

        cpu_percent = psutil.cpu_percent(interval=0.1)
        ram_percent = psutil.virtual_memory().percent
    except Exception:
        pass
    return {
        "gpu": gpu.__dict__,
        "recommended": recommend_model_config(gpu),
        "cpu_percent": cpu_percent,
        "ram_percent": ram_percent,
    }


@app.get("/api/models")
def models():
    try:
        provider = get_provider(_settings)
        if not provider.is_available():
            return {"available": False, "models": [], "default_model": _settings.default_model}
        return {
            "available": True,
            "models": [m.__dict__ for m in provider.list_models()],
            "default_model": _settings.default_model,
        }
    except Exception as exc:
        return {"available": False, "error": str(exc), "default_model": _settings.default_model}


@app.post("/api/projects")
def create_project(payload: ProjectCreate):
    root = Path(payload.root_path).expanduser().resolve()
    if not root.exists():
        raise HTTPException(400, f"Path does not exist: {root}")
    store = _store_for_project(str(root))
    name = payload.name or root.name
    project_id = store.get_or_create_project(str(root), name)
    indexed = index_project(root, store, project_id)
    store.close()
    return {"project_id": project_id, "root_path": str(root), "name": name, "files_indexed": indexed}


@app.get("/api/projects")
def list_projects(root_path: str):
    store = _store_for_project(root_path)
    rows = [dict(r) for r in store.list_projects()]
    store.close()
    return {"projects": rows}


@app.post("/api/tasks")
def create_task(payload: TaskCreate):
    store = _store_for_project(payload.root_path)
    task_id = store.create_task(
        payload.project_id,
        payload.title,
        payload.max_steps or _settings.max_steps,
        payload.max_seconds or _settings.max_seconds,
    )
    store.close()
    return {"task_id": task_id}


@app.get("/api/tasks")
def list_tasks(project_id: int, root_path: str):
    store = _store_for_project(root_path)
    rows = [dict(r) for r in store.list_tasks(project_id)]
    store.close()
    return {"tasks": rows}


@app.get("/api/tasks/{task_id}/messages")
def task_messages(task_id: int, root_path: str):
    store = _store_for_project(root_path)
    rows = [dict(r) for r in store.get_messages(task_id)]
    store.close()
    return {"messages": rows}


@app.post("/api/tasks/run")
def run_task(payload: TaskRun):
    store = _store_for_project(payload.root_path)
    task = store.get_task(payload.task_id)
    if task is None:
        store.close()
        raise HTTPException(404, "Task not found")

    provider = get_provider(_settings)
    executor = AgentExecutor(
        _settings, provider, store, payload.root_path, task["project_id"]
    )
    _running_tasks[payload.task_id] = {"cancelled": False}
    log = executor.run_task(
        payload.task_id,
        payload.goal,
        auto_approve_destructive=payload.auto_approve_destructive,
        is_cancelled=lambda: _running_tasks.get(payload.task_id, {}).get("cancelled", False),
    )
    store.close()
    return {"log": [entry.__dict__ for entry in log]}


@app.post("/api/tasks/{task_id}/cancel")
def cancel_task(task_id: int):
    _running_tasks.setdefault(task_id, {})["cancelled"] = True
    return {"cancelled": True}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def index():
        return FileResponse(str(STATIC_DIR / "index.html"))
