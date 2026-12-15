"""SQLite-backed persistent memory store.

Keeps projects, tasks, checkpoints, chat transcripts, decisions, lessons
learned, file-change history, and a repo index — the durable state that
lets tasks resume across process restarts (e.g. overnight runs).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path


SCHEMA_PATH = Path(__file__).parent / "schema.sql"


class MemoryStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def _init_schema(self) -> None:
        with open(SCHEMA_PATH, "r", encoding="utf-8") as fh:
            self.conn.executescript(fh.read())
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- projects ---------------------------------------------------------
    def get_or_create_project(self, root_path: str, name: str) -> int:
        cur = self.conn.execute(
            "SELECT id FROM projects WHERE root_path = ?", (root_path,)
        )
        row = cur.fetchone()
        if row:
            return row["id"]
        cur = self.conn.execute(
            "INSERT INTO projects (root_path, name) VALUES (?, ?)",
            (root_path, name),
        )
        self.conn.commit()
        return cur.lastrowid

    def list_projects(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()

    # -- tasks --------------------------------------------------------------
    def create_task(
        self, project_id: int, title: str, max_steps: int, max_seconds: int
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO tasks (project_id, title, max_steps, max_seconds) "
            "VALUES (?, ?, ?, ?)",
            (project_id, title, max_steps, max_seconds),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_task(self, task_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    def list_tasks(self, project_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM tasks WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()

    def update_task_status(self, task_id: int, status: str, steps_taken: int | None = None) -> None:
        if steps_taken is None:
            self.conn.execute(
                "UPDATE tasks SET status = ?, updated_at = datetime('now') WHERE id = ?",
                (status, task_id),
            )
        else:
            self.conn.execute(
                "UPDATE tasks SET status = ?, steps_taken = ?, updated_at = datetime('now') "
                "WHERE id = ?",
                (status, steps_taken, task_id),
            )
        self.conn.commit()

    # -- checkpoints ----------------------------------------------------
    def save_checkpoint(self, task_id: int, step_index: int, state: dict) -> int:
        cur = self.conn.execute(
            "INSERT INTO checkpoints (task_id, step_index, state_json) VALUES (?, ?, ?)",
            (task_id, step_index, json.dumps(state)),
        )
        self.conn.commit()
        return cur.lastrowid

    def latest_checkpoint(self, task_id: int) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM checkpoints WHERE task_id = ? ORDER BY step_index DESC LIMIT 1",
            (task_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "step_index": row["step_index"],
            "state": json.loads(row["state_json"]),
            "created_at": row["created_at"],
        }

    # -- messages ---------------------------------------------------------
    def add_message(self, task_id: int, role: str, content: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO messages (task_id, role, content) VALUES (?, ?, ?)",
            (task_id, role, content),
        )
        msg_id = cur.lastrowid
        task = self.get_task(task_id)
        if task is not None:
            self.conn.execute(
                "INSERT INTO memory_fts (source, source_id, project_id, content) "
                "VALUES ('message', ?, ?, ?)",
                (msg_id, task["project_id"], content),
            )
        self.conn.commit()
        return msg_id

    def get_messages(self, task_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM messages WHERE task_id = ? ORDER BY id ASC", (task_id,)
        ).fetchall()

    # -- decisions / lessons ---------------------------------------------
    def add_decision(self, project_id: int, summary: str, rationale: str | None = None) -> int:
        cur = self.conn.execute(
            "INSERT INTO decisions (project_id, summary, rationale) VALUES (?, ?, ?)",
            (project_id, summary, rationale),
        )
        decision_id = cur.lastrowid
        self.conn.execute(
            "INSERT INTO memory_fts (source, source_id, project_id, content) "
            "VALUES ('decision', ?, ?, ?)",
            (decision_id, project_id, f"{summary} {rationale or ''}"),
        )
        self.conn.commit()
        return decision_id

    def add_lesson(self, project_id: int, summary: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO lessons (project_id, summary) VALUES (?, ?)",
            (project_id, summary),
        )
        lesson_id = cur.lastrowid
        self.conn.execute(
            "INSERT INTO memory_fts (source, source_id, project_id, content) "
            "VALUES ('lesson', ?, ?, ?)",
            (lesson_id, project_id, summary),
        )
        self.conn.commit()
        return lesson_id

    # -- file changes -----------------------------------------------------
    def record_file_change(
        self, task_id: int, path: str, diff: str | None, approved: bool
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO file_changes (task_id, path, diff, approved, applied_at) "
            "VALUES (?, ?, ?, ?, datetime('now'))",
            (task_id, path, diff, int(approved)),
        )
        self.conn.commit()
        return cur.lastrowid

    # -- repo index ---------------------------------------------------------
    def upsert_repo_file(
        self,
        project_id: int,
        path: str,
        language: str | None,
        size_bytes: int,
        summary: str | None,
    ) -> None:
        self.conn.execute(
            "INSERT INTO repo_files (project_id, path, language, size_bytes, summary) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(project_id, path) DO UPDATE SET "
            "language=excluded.language, size_bytes=excluded.size_bytes, "
            "summary=excluded.summary, indexed_at=datetime('now')",
            (project_id, path, language, size_bytes, summary),
        )
        self.conn.commit()

    def list_repo_files(self, project_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM repo_files WHERE project_id = ? ORDER BY path", (project_id,)
        ).fetchall()

    # -- retrieval ---------------------------------------------------------
    def search_memory(self, project_id: int, query: str, top_k: int = 8) -> list[sqlite3.Row]:
        if not query.strip():
            return []
        safe_query = _escape_fts_query(query)
        try:
            return self.conn.execute(
                "SELECT source, source_id, content FROM memory_fts "
                "WHERE project_id = ? AND memory_fts MATCH ? LIMIT ?",
                (project_id, safe_query, top_k),
            ).fetchall()
        except sqlite3.OperationalError:
            return []


def _escape_fts_query(query: str) -> str:
    """Turn free text into a safe FTS5 MATCH query (OR of quoted tokens)."""
    tokens = [t for t in query.replace('"', " ").split() if t]
    if not tokens:
        return '""'
    return " OR ".join(f'"{t}"' for t in tokens)
