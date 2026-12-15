"""FastAPI server: REST API + static web UI for the local agent.

Runs entirely on localhost. No external service calls are made beyond the
configured local Ollama daemon (also on localhost by default).
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.config import CURATED_MODELS, detect_gpu, load_settings, recommend_model_config, save_settings
from agent.core.executor import AgentExecutor
from agent.memory.store import MemoryStore
from agent.providers.registry import get_provider
from agent.repo_index.indexer import index_project
from agent.routing.modes import ALL_MODES, MODE_DESCRIPTIONS, is_valid_mode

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
_pull_jobs: dict[str, dict] = {}  # model tag -> {"status": ..., "log_tail": [...]}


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


@app.get("/api/setup/status")
def setup_status():
    """Everything a beginner-friendly setup wizard needs in one call:
    is Ollama installed/running, what's already pulled, and what we'd
    recommend for this machine's hardware.
    """
    ollama_installed = shutil.which("ollama") is not None
    provider = get_provider(_settings)
    ollama_running = False
    pulled_models: list[str] = []
    try:
        ollama_running = provider.is_available()
        if ollama_running:
            pulled_models = [m.name for m in provider.list_models()]
    except Exception:
        pass

    gpu = detect_gpu()
    recommendation = recommend_model_config(gpu)
    has_recommended_model = recommendation["model"] in pulled_models

    return {
        "ollama_installed": ollama_installed,
        "ollama_running": ollama_running,
        "pulled_models": pulled_models,
        "gpu": gpu.__dict__,
        "recommendation": recommendation,
        "current_default_model": _settings.default_model,
        "ready_to_chat": ollama_running and bool(pulled_models),
        "has_recommended_model": has_recommended_model,
        "curated_models": CURATED_MODELS,
    }


class ModelSelect(BaseModel):
    tag: str


@app.post("/api/models/select")
def select_model(payload: ModelSelect):
    """Set the active model and persist it to config.yaml so it survives
    a restart. Does not require the model to already be pulled (the chat
    call will simply fail with a clear error until it is)."""
    _settings.raw["ollama"]["default_model"] = payload.tag
    try:
        save_settings(_settings)
    except OSError as exc:
        raise HTTPException(500, f"Could not save config.yaml: {exc}")
    return {"default_model": _settings.default_model}


class ModelPull(BaseModel):
    tag: str


def _run_pull(tag: str) -> None:
    _pull_jobs[tag] = {"status": "running", "log_tail": [], "error": None}
    try:
        proc = subprocess.Popen(
            ["ollama", "pull", tag],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        for line in proc.stdout:  # type: ignore[union-attr]
            tail = _pull_jobs[tag]["log_tail"]
            tail.append(line.rstrip())
            _pull_jobs[tag]["log_tail"] = tail[-20:]
        proc.wait()
        _pull_jobs[tag]["status"] = "done" if proc.returncode == 0 else "error"
        if proc.returncode != 0:
            _pull_jobs[tag]["error"] = f"ollama pull exited with code {proc.returncode}"
    except FileNotFoundError:
        _pull_jobs[tag]["status"] = "error"
        _pull_jobs[tag]["error"] = (
            "The 'ollama' command was not found. Install it from "
            "https://ollama.com/download first."
        )
    except Exception as exc:  # noqa: BLE001
        _pull_jobs[tag]["status"] = "error"
        _pull_jobs[tag]["error"] = str(exc)


@app.post("/api/models/pull")
def pull_model(payload: ModelPull):
    """Start `ollama pull <tag>` in the background; poll /api/models/pull/status."""
    existing = _pull_jobs.get(payload.tag)
    if existing and existing["status"] == "running":
        return {"started": False, "reason": "already running"}
    thread = threading.Thread(target=_run_pull, args=(payload.tag,), daemon=True)
    thread.start()
    return {"started": True, "tag": payload.tag}


@app.get("/api/models/pull/status")
def pull_status(tag: str):
    job = _pull_jobs.get(tag)
    if job is None:
        return {"status": "not_started", "log_tail": [], "error": None}
    return job


@app.get("/api/routing/status")
def routing_status():
    if _settings.provider != "routing":
        return {
            "enabled": False,
            "mode": _settings.routing_mode,
            "available_modes": ALL_MODES,
            "mode_descriptions": MODE_DESCRIPTIONS,
        }
    provider = get_provider(_settings)
    status = provider.dashboard_status()
    status["enabled"] = True
    status["available_modes"] = ALL_MODES
    status["mode_descriptions"] = MODE_DESCRIPTIONS
    return status


class RoutingModeUpdate(BaseModel):
    mode: str


@app.post("/api/routing/mode")
def set_routing_mode(payload: RoutingModeUpdate):
    if not is_valid_mode(payload.mode):
        raise HTTPException(400, f"Unknown mode: {payload.mode}. Valid: {ALL_MODES}")
    _settings.raw.setdefault("routing", {})["mode"] = payload.mode
    try:
        save_settings(_settings)
    except OSError as exc:
        raise HTTPException(500, f"Could not save config.yaml: {exc}")
    return {"mode": payload.mode}


class ZeroCostUpdate(BaseModel):
    zero_cost_mode: bool
    paid_authorized: bool = False


@app.post("/api/routing/zero-cost")
def set_zero_cost_mode(payload: ZeroCostUpdate):
    """Zero-cost mode defaults to on. Turning it off (to allow Optional
    Paid Performance mode to ever spend money) requires this explicit,
    separate call — it is never flipped as a side effect of anything
    else."""
    routing_cfg = _settings.raw.setdefault("routing", {})
    routing_cfg["zero_cost_mode"] = payload.zero_cost_mode
    routing_cfg["paid_authorized"] = payload.paid_authorized and not payload.zero_cost_mode
    try:
        save_settings(_settings)
    except OSError as exc:
        raise HTTPException(500, f"Could not save config.yaml: {exc}")
    return {
        "zero_cost_mode": routing_cfg["zero_cost_mode"],
        "paid_authorized": routing_cfg["paid_authorized"],
    }


@app.post("/api/routing/catalog/refresh")
def refresh_routing_catalog():
    if _settings.provider != "routing":
        return {"refreshed": False, "reason": "Routing is not the active provider."}
    provider = get_provider(_settings)
    ok = provider.refresh_catalog()
    return {"refreshed": ok}


def _start_catalog_refresh_loop() -> None:
    """Best-effort periodic refresh of the free/paid model catalog. Safe
    offline: `refresh_catalog()` swallows network errors and simply
    leaves the existing (possibly empty) cached catalog in place."""
    if _settings.provider != "routing":
        return
    interval_seconds = max(
        int(_settings.raw.get("routing", {}).get("catalog_refresh_hours", 6)) * 3600, 300
    )

    def _loop():
        while True:
            try:
                get_provider(_settings).refresh_catalog()
            except Exception:  # noqa: BLE001 - never crash the background loop
                logging.getLogger("agent.server").exception("Catalog refresh failed")
            time.sleep(interval_seconds)

    threading.Thread(target=_loop, daemon=True).start()


@app.on_event("startup")
def _on_startup():
    _start_catalog_refresh_loop()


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
    if hasattr(provider, "bind_context"):
        provider.bind_context(task_key=f"task-{payload.task_id}", root_path=payload.root_path)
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
