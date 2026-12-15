# Architecture

## Goals

- Fully local, unlimited-usage autonomous coding agent. No subscriptions, no
  mandatory API credits, no required external services after install.
- Model-independent: inference backends are pluggable "providers". Local
  (Ollama) is the default and always available offline. Remote providers
  (OpenAI-compatible APIs, etc.) are optional and must be explicitly enabled
  in config.
- Runs well on a single consumer GPU with 12GB VRAM (RTX 5070 class) plus
  32GB system RAM, with graceful CPU/RAM offload when a model does not fit.

## High-level components

```
local-dev-agent/
├── agent/
│   ├── config.py          # Settings, hardware detection, provider/model config
│   ├── server.py          # FastAPI app: REST + WebSocket, serves web UI
│   ├── providers/         # Model-independent inference backends
│   │   ├── base.py        # Provider + ChatMessage/ChatResponse interfaces
│   │   ├── ollama_provider.py   # Default local backend (HTTP to localhost:11434)
│   │   ├── mock_provider.py     # Deterministic fake provider used in CI/tests
│   │   ├── openrouter_provider.py  # Optional cloud backend used by the routing proxy
│   │   └── registry.py          # Provider factory / selection from config
│   ├── routing/            # Optional AI routing proxy (see "Optional AI routing proxy" below)
│   ├── memory/             # Persistent project memory (SQLite)
│   │   ├── schema.sql
│   │   ├── store.py        # CRUD: projects, tasks, decisions, messages, lessons
│   │   └── retrieval.py     # FTS5-based context retrieval under a token budget
│   ├── tools/               # Everything the agent is allowed to *do*
│   │   ├── filesystem.py    # Sandboxed read/write/edit/list, diffs, backups
│   │   ├── terminal.py      # Sandboxed subprocess execution with timeouts
│   │   ├── git_tool.py      # init/status/diff/add/commit/branch/revert
│   │   └── policy.py        # Approval gate for destructive operations
│   ├── repo_index/
│   │   └── indexer.py       # Walks a project, builds a searchable file index
│   └── core/
│       ├── context.py       # Context-window budgeting for small local models
│       ├── planner.py       # Turns a task into a step plan via the provider
│       ├── executor.py      # Agent loop: plan -> tool calls -> observe -> repeat
│       └── task.py          # Task/Checkpoint/Budget dataclasses, resumability
├── agent/web/static/         # Minimal local web UI (vanilla HTML/JS, no build step)
├── ml_rhythm_charting/        # Separate, optional specialized ML workflow (example)
├── scripts/install_windows.ps1
└── tests/                     # pytest, uses MockProvider — no GPU/Ollama required
```

## Provider architecture

All inference goes through `agent.providers.base.ModelProvider`:

```python
class ModelProvider(Protocol):
    def chat(self, messages: list[ChatMessage], *, model: str, **opts) -> ChatResponse: ...
    def list_models(self) -> list[ModelInfo]: ...
    def is_available(self) -> bool: ...
```

- `OllamaProvider` talks to a local Ollama daemon (`http://127.0.0.1:11434`)
  over HTTP. It is the default and requires no network access beyond the
  local loopback interface.
- `MockProvider` returns scripted/deterministic responses so the full agent
  loop can be unit-tested in CI without a GPU or Ollama installed.
- `RoutingProvider` (see "Optional AI routing proxy" below) is also just a
  `ModelProvider` implementation — it wraps `OllamaProvider` plus an
  optional `OpenRouterProvider` and makes the selection decision itself,
  so the planner/executor never know routing is happening.
- Additional providers (e.g. an OpenAI-compatible remote endpoint) can be
  added by implementing the same interface and registering them in
  `agent/providers/registry.py`. They are only used if a user explicitly
  sets `provider: <name>` and supplies credentials in local config — never
  by default.
- The rest of the codebase (planner, executor, server) only depends on the
  `ModelProvider` interface, never on a concrete backend, so swapping models
  or backends never requires touching agent logic.

## Persistent project memory

SQLite database per project (`<project>/.localagent/memory.sqlite3`):

- `projects` — root path, name, created_at
- `tasks` — id, project_id, title, status, budget, created/updated timestamps
- `checkpoints` — task_id, step_index, state_json, created_at (resumability)
- `messages` — task_id, role, content, created_at (chat/agent transcript)
- `decisions` — project_id, summary, rationale, created_at
- `lessons` — project_id, summary, created_at (post-mortem learnings)
- `file_changes` — task_id, path, diff, approved, applied_at
- An FTS5 virtual table mirrors `messages`/`decisions`/`lessons` for fast
  keyword retrieval so a small local model's limited context window is
  filled with the *most relevant* history rather than everything.

`agent/core/context.py` assembles a bounded prompt: system policy + recent
checkpoint state + top-k FTS matches + repo-index summary, trimmed to a
configurable token budget (`context.max_tokens`, default tuned for 8k–32k
context local models).

## Autonomous execution loop

`agent/core/executor.py` runs tasks as a loop:

1. Load/resume `Task` + latest `Checkpoint` from SQLite.
2. Build bounded context (`core/context.py`).
3. Ask the provider for the next step (`core/planner.py`), parsed as a
   single structured tool call (JSON): `read_file`, `write_file`, `run_command`,
   `git_commit`, `run_tests`, `done`, etc.
4. Validate the step against `tools/policy.py` (filesystem boundary checks,
   destructive-operation approval, secret-pattern redaction).
5. Execute via the relevant tool, record the observation + a checkpoint.
6. Repeat until `done`, budget exhausted (steps/time/tokens), or cancelled.
7. Budgets and cancellation flags are persisted so a task can be resumed
   (e.g. overnight runs) across process restarts.

## Safety controls

- Filesystem tool refuses any path outside the configured project root.
- Destructive operations (delete, overwrite of tracked files outside a
  diff, force-push, `rm -rf`-like shell commands) require an explicit
  approval flag, either pre-granted per-project policy or interactive
  confirmation through the UI/API.
- Every file write stores the previous content (or git diff) so changes can
  be rolled back from the UI or via `git revert`.
- Secret-looking strings (API keys, tokens) are never logged in full and
  are redacted in stored transcripts.

## Hardware adaptation

`agent/config.py` detects:
- GPU presence/VRAM via `nvidia-smi` (optional, soft dependency).
- Recommends a default quantized model + context size that fits in 12GB
  VRAM (e.g. `qwen2.5-coder:7b-instruct-q4_K_M` or similar instruct/code
  models available in Ollama's library), falling back to a smaller model
  or CPU-only execution when no compatible GPU is found.
- All of this is a *recommendation* surfaced in the UI; the user can always
  override provider/model/context settings in `config.yaml`.

## Web UI

`agent/server.py` is a FastAPI app serving:
- REST endpoints: projects, tasks, chat, models, logs, resource stats.
- A WebSocket endpoint streaming task progress/log lines.
- A static vanilla JS/HTML/CSS single page (`agent/web/static/`) — no
  Node/build toolchain required, so the whole app runs from one Python
  process with no external services.

## Optional AI routing proxy

`agent/routing/` adds an optional, model-independent routing layer on top
of the existing provider architecture — **it does not duplicate the agent
engine**. It is only active when `provider: routing` is set in
`config.yaml`; the planner/executor/core loop are unchanged and keep
calling `provider.chat(...)` exactly as before.

```
agent/routing/
├── modes.py          # Private | Free Performance | Hybrid | Paid Performance
├── complexity.py      # heuristic task-complexity estimation (simple/moderate/complex)
├── catalog.py          # parses OpenRouter's /models response, flags free vs. paid,
│                        # scores capability heuristically (context size + keyword hints)
├── privacy.py           # blocks outbound requests containing secret-like content,
│                         # excluded path patterns, or belonging to a "private" project
├── global_store.py       # SQLite (~/.local-dev-agent/routing.sqlite3): catalog cache,
│                          # usage/cost log, active-model-per-task state, rate-limit cooldowns
├── selector.py             # pure decision logic: (mode, complexity, privacy, catalog) -> target
└── router_provider.py       # RoutingProvider(ModelProvider) — the only public entry point
```

- `RoutingProvider` wraps a mandatory local `OllamaProvider` and an
  optional `OpenRouterProvider` (only constructed when mode != private
  *and* `remote_providers_enabled: true`).
- **Operating modes**: *Private* (always local, the default), *Free
  Performance* (prefers free cloud models, falls back to local), *Hybrid*
  (simple tasks stay local, harder tasks prefer free cloud), *Optional
  Paid Performance* (may use paid models, but only after the user
  explicitly disables `zero_cost_mode` and sets `paid_authorized: true`).
- **Zero-cost mode** (`routing.zero_cost_mode`, default `true`) is a hard
  stop enforced in two places — the selector never returns a billable
  decision while it's on, and `RoutingProvider.chat()` independently
  raises `BillableRequestBlocked` if it ever somehow would — so a single
  logic bug can't silently cause a billable request.
- **Free-model discovery**: `OpenRouterProvider.fetch_catalog()` hits the
  public (no-auth) `GET /models` endpoint; entries with `pricing.prompt ==
  0` and `pricing.completion == 0` (or an id ending in `:free`) are
  treated as free. The catalog is cached in `global_store` and refreshed
  on a background timer (`routing.catalog_refresh_hours`, default 6h) —
  refresh failures (e.g. no internet) are logged and swallowed, never
  raised, so the app stays fully usable offline.
- **Fallback chain**: if the selected cloud model raises a rate-limit or
  provider error, `RoutingProvider` marks it in a cooldown table, tries
  the next-best free model, and ultimately falls back to the local model
  — a task is only interrupted if *every* option (including local) fails.
- **Privacy controls**: before any cloud call, `privacy.check_privacy()`
  scans the outbound prompt for secret-like strings (reusing
  `agent.tools.policy.SECRET_PATTERNS` rather than duplicating them),
  excluded path patterns (`*.env`, `*secret*`, SSH keys, etc.), and
  whether the current project root is listed under
  `routing.privacy.private_projects` — any match forces local processing
  regardless of the selected mode.
- **Persistent context across model switches**: because `RoutingProvider`
  is just another `ModelProvider`, the existing context-assembly code
  (`agent/core/context.py`) already rebuilds the prompt from
  `MemoryStore` on every step regardless of which model served the
  previous step — switching models mid-task requires no special handling
  and loses no conversation history.
- **Dashboard**: `/api/routing/status` reports the active provider/model,
  incurred cost (should always read `$0.00` while `zero_cost_mode` is on),
  discovered free/paid model counts, and catalog freshness; the web UI
  surfaces this plus a mode selector in the "AI Routing" panel.
- **Authentication**: the OpenRouter API key is read only from the
  `OPENROUTER_API_KEY` environment variable (configurable env var name),
  never stored in `config.yaml` or committed to the repo.

## Specialized ML workflow (example: rhythm-game auto-charting)

Lives entirely under `ml_rhythm_charting/`, independent of the coding agent
core (the agent can *invoke* its CLI as a tool, but the agent does not
import ML training code and the ML package does not import agent code).
See `ml_rhythm_charting/README.md` for its own architecture notes. No
third-party copyrighted audio/chart datasets are bundled; the user must
supply their own authorized paired dataset.
