"""Repository indexer.

Walks a project directory (respecting common ignore patterns), builds a
lightweight per-file summary (language guess + size), and stores it in the
project's SQLite memory for retrieval. This keeps a local model's context
usage small: instead of dumping a whole repo into the prompt, the agent
asks for a summary + targeted `read_file` calls.
"""
from __future__ import annotations

from pathlib import Path

from agent.memory.store import MemoryStore

DEFAULT_IGNORE_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".localagent",
    "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache",
}

LANGUAGE_BY_EXT = {
    ".py": "python", ".js": "javascript", ".ts": "typescript", ".tsx": "typescript",
    ".jsx": "javascript", ".go": "go", ".rs": "rust", ".java": "java", ".cs": "csharp",
    ".cpp": "cpp", ".c": "c", ".h": "c-header", ".rb": "ruby", ".php": "php",
    ".md": "markdown", ".yaml": "yaml", ".yml": "yaml", ".json": "json",
    ".sql": "sql", ".sh": "shell", ".ps1": "powershell",
}

MAX_FILE_SIZE_FOR_SUMMARY = 20_000


def _guess_language(path: Path) -> str | None:
    return LANGUAGE_BY_EXT.get(path.suffix.lower())


def _summarize(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_FILE_SIZE_FOR_SUMMARY:
            return None
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return " | ".join(lines[:3])[:300]


def index_project(root: str | Path, store: MemoryStore, project_id: int) -> int:
    """Walk the project and persist a file index. Returns number of files indexed."""
    root_path = Path(root).resolve()
    count = 0
    for path in root_path.rglob("*"):
        if path.is_dir():
            continue
        if any(part in DEFAULT_IGNORE_DIRS for part in path.parts):
            continue
        relative = path.relative_to(root_path)
        try:
            size = path.stat().st_size
        except OSError:
            continue
        language = _guess_language(path)
        summary = _summarize(path) if language else None
        store.upsert_repo_file(
            project_id=project_id,
            path=str(relative),
            language=language,
            size_bytes=size,
            summary=summary,
        )
        count += 1
    return count


def build_repo_summary_text(store: MemoryStore, project_id: int, max_files: int = 200) -> str:
    files = store.list_repo_files(project_id)[:max_files]
    lines = [f"{f['path']} ({f['language'] or 'unknown'}, {f['size_bytes']}B)" for f in files]
    return "\n".join(lines)
