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
│   │   └── registry.py          # Provider factory / selection from config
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

## Specialized ML workflow (example: rhythm-game auto-charting)

Lives entirely under `ml_rhythm_charting/`, independent of the coding agent
core (the agent can *invoke* its CLI as a tool, but the agent does not
import ML training code and the ML package does not import agent code).
See `ml_rhythm_charting/README.md` for its own architecture notes. No
third-party copyrighted audio/chart datasets are bundled; the user must
supply their own authorized paired dataset.
