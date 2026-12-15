"""Global (not per-project) SQLite state for the routing proxy.

This is deliberately separate from `agent.memory.store.MemoryStore`
(which is per-project, under `<project>/.localagent/memory.sqlite3`):
routing usage/cost/catalog data is agent-install-wide, not tied to any
one project, and must persist across projects and restarts so the
dashboard and "persistent task context across model switches" work.

Default location: ``~/.local-dev-agent/routing.sqlite3``. Override with
``routing.state_db_path`` in config.yaml (handy for tests/CI).
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .catalog import ModelCatalogEntry

_SCHEMA = """
CREATE TABLE IF NOT EXISTS model_catalog (
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    context_length INTEGER,
    pricing_prompt_usd REAL,
    pricing_completion_usd REAL,
    capability_score REAL,
    is_free INTEGER NOT NULL,
    raw_label TEXT,
    refreshed_at REAL NOT NULL,
    PRIMARY KEY (provider, model_id)
);

CREATE TABLE IF NOT EXISTS usage_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    task_key TEXT,
    mode TEXT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    cost_usd REAL NOT NULL DEFAULT 0.0,
    fallback_from TEXT
);

CREATE TABLE IF NOT EXISTS routing_state (
    task_key TEXT PRIMARY KEY,
    active_provider TEXT,
    active_model TEXT,
    updated_at REAL
);

CREATE TABLE IF NOT EXISTS rate_limit_state (
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    cooldown_until REAL NOT NULL,
    PRIMARY KEY (provider, model_id)
);
"""

DEFAULT_PATH = Path.home() / ".local-dev-agent" / "routing.sqlite3"


class GlobalStore:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- model catalog cache -------------------------------------------------
    def save_catalog(self, entries: list[ModelCatalogEntry]) -> None:
        now = time.time()
        with self.conn:
            self.conn.execute(
                "DELETE FROM model_catalog WHERE provider = ?",
                (entries[0].provider,) if entries else ("openrouter",),
            )
            for e in entries:
                self.conn.execute(
                    """INSERT INTO model_catalog
                       (provider, model_id, context_length, pricing_prompt_usd,
                        pricing_completion_usd, capability_score, is_free,
                        raw_label, refreshed_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        e.provider,
                        e.model_id,
                        e.context_length,
                        e.pricing_prompt_usd,
                        e.pricing_completion_usd,
                        e.capability_score,
                        1 if e.is_free else 0,
                        e.raw_label,
                        now,
                    ),
                )

    def load_catalog(self, provider: str = "openrouter") -> list[ModelCatalogEntry]:
        rows = self.conn.execute(
            "SELECT * FROM model_catalog WHERE provider = ?", (provider,)
        ).fetchall()
        return [
            ModelCatalogEntry(
                provider=r["provider"],
                model_id=r["model_id"],
                context_length=r["context_length"],
                pricing_prompt_usd=r["pricing_prompt_usd"],
                pricing_completion_usd=r["pricing_completion_usd"],
                capability_score=r["capability_score"],
                is_free=bool(r["is_free"]),
                raw_label=r["raw_label"] or "",
            )
            for r in rows
        ]

    def catalog_last_refreshed(self, provider: str = "openrouter") -> float | None:
        row = self.conn.execute(
            "SELECT MAX(refreshed_at) AS t FROM model_catalog WHERE provider = ?",
            (provider,),
        ).fetchone()
        return row["t"] if row and row["t"] else None

    # -- usage/cost log -------------------------------------------------------
    def log_usage(
        self,
        *,
        provider: str,
        model: str,
        mode: str,
        task_key: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        cost_usd: float = 0.0,
        fallback_from: str | None = None,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """INSERT INTO usage_log
                   (ts, task_key, mode, provider, model, prompt_tokens,
                    completion_tokens, cost_usd, fallback_from)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    time.time(),
                    task_key,
                    mode,
                    provider,
                    model,
                    prompt_tokens,
                    completion_tokens,
                    cost_usd,
                    fallback_from,
                ),
            )

    def total_cost_usd(self) -> float:
        row = self.conn.execute("SELECT COALESCE(SUM(cost_usd), 0.0) AS t FROM usage_log").fetchone()
        return float(row["t"])

    def recent_usage(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM usage_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    # -- active model state (for the dashboard + persistent context) --------
    def set_active_model(self, task_key: str, provider: str, model: str) -> None:
        with self.conn:
            self.conn.execute(
                """INSERT INTO routing_state (task_key, active_provider, active_model, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(task_key) DO UPDATE SET
                       active_provider = excluded.active_provider,
                       active_model = excluded.active_model,
                       updated_at = excluded.updated_at""",
                (task_key, provider, model, time.time()),
            )

    def get_active_model(self, task_key: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM routing_state WHERE task_key = ?", (task_key,)
        ).fetchone()
        return dict(row) if row else None

    def latest_active_model(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM routing_state ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    # -- rate limit cooldowns -------------------------------------------------
    def mark_rate_limited(self, provider: str, model_id: str, cooldown_seconds: float = 120.0) -> None:
        with self.conn:
            self.conn.execute(
                """INSERT INTO rate_limit_state (provider, model_id, cooldown_until)
                   VALUES (?, ?, ?)
                   ON CONFLICT(provider, model_id) DO UPDATE SET
                       cooldown_until = excluded.cooldown_until""",
                (provider, model_id, time.time() + cooldown_seconds),
            )

    def is_rate_limited(self, provider: str, model_id: str) -> bool:
        row = self.conn.execute(
            "SELECT cooldown_until FROM rate_limit_state WHERE provider = ? AND model_id = ?",
            (provider, model_id),
        ).fetchone()
        return bool(row and row["cooldown_until"] > time.time())
