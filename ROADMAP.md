# Roadmap

Status legend: `[x]` done, `[~]` in progress / partial, `[ ]` not started.

## Milestone 0 — Project setup
- [x] Repository created, branch strategy, CI skeleton.
- [x] ARCHITECTURE.md, ROADMAP.md, AGENTS.md, STATUS.md.

## Milestone 1 — Provider layer (model-independent)
- [x] `ModelProvider` interface (`chat`, `list_models`, `is_available`).
- [x] `OllamaProvider` (local HTTP backend, default).
- [x] `MockProvider` (deterministic, used in tests/CI, no GPU needed).
- [x] Provider registry driven by `config.yaml` (local-only by default).
- [x] Optional `OpenRouterProvider` (free/paid cloud models via
      OpenRouter), used only by the opt-in routing proxy below.

## Milestone 1b — Optional intelligent AI routing proxy
- [x] Four selectable modes: Private (default), Free Performance, Hybrid,
      Optional Paid Performance.
- [x] Free cloud model discovery via OpenRouter's public `/models`
      endpoint, with pricing-based free/paid classification.
- [x] Heuristic capability scoring (context size + coding/reasoning
      keyword hints) and task-complexity-based ranking.
- [x] Zero-cost mode: a double-enforced hard stop (selector + provider
      level) that blocks any billable request unless explicitly disabled
      and authorized.
- [x] Automatic fallback: rate-limited/unavailable cloud model -> next
      free model -> local Ollama, with cooldown tracking.
- [x] Periodic (configurable) background catalog refresh; safe no-op
      offline.
- [x] Privacy controls: secret-pattern detection (reused from
      `tools/policy.py`), excluded path patterns, per-project "always
      local" list — any match forces local processing regardless of mode.
- [x] Persistent active-model/usage/cost state in a dedicated SQLite store
      (`~/.local-dev-agent/routing.sqlite3`), surfaced via
      `/api/routing/status` and a web UI "AI Routing" dashboard panel.
- [ ] Real-world validation against the live OpenRouter API (only tested
      against fakes/mocks in this sandbox — no internet access here).
- [ ] Smarter capability ranking using a real external benchmark/quality
      signal instead of the current keyword/context-size heuristic.

## Milestone 2 — Persistent project memory
- [x] SQLite schema: projects, tasks, checkpoints, messages, decisions,
      lessons, file_changes.
- [x] FTS5 keyword retrieval with token-budget trimming for small contexts.
- [x] CRUD store with unit tests.

## Milestone 3 — Tools (file/terminal/git) with safety rails
- [x] Sandboxed filesystem tool (read/write/edit/list/diff/backup+restore).
- [x] Sandboxed terminal tool (timeouts, working-dir restriction, output capture).
- [x] Git tool (status/diff/add/commit/branch/log/revert).
- [x] Destructive-operation policy gate + secret redaction.

## Milestone 4 — Repo indexing
- [x] File walker with ignore rules, language detection, size/summary index
      stored in SQLite for retrieval.
- [ ] Symbol-level indexing (future: tree-sitter based).

## Milestone 5 — Autonomous execution loop
- [x] `Task`/`Checkpoint`/`Budget` dataclasses, resumable state in SQLite.
- [x] Planner: provider call -> structured single-step tool call (JSON).
- [x] Executor loop: plan -> validate -> execute -> checkpoint -> repeat,
      step/time budgets, cancellation flag.
- [~] Iterative debugging loop that reruns tests after edits and feeds
      failures back to the planner (basic version implemented; smarter
      failure summarization is future work).

## Milestone 6 — Interface
- [x] FastAPI REST API: projects, tasks, chat, models, logs, resource stats.
- [x] Minimal static web UI: project/model selection, chat, task
      progress/log stream, resource monitor.
- [x] Beginner-friendly first-run setup wizard (Ollama detection, curated
      model picker with one-click download + progress log, project-folder
      picker) that gates the main chat UI until setup is complete.
- [x] Model management endpoints: list installed models, pull a new model
      with background progress polling, select/persist the active model.
- [ ] WebSocket live log streaming (currently polling-based in the MVP UI).
- [ ] Optional native desktop shell (e.g. pywebview) wrapping the same UI.

## Milestone 7 — Hardware adaptation
- [x] GPU/VRAM detection (`nvidia-smi`, soft dependency) + recommended
      model/context-size config for 12GB VRAM.
- [x] Config for quantization/context size/CPU offload passed through to
      Ollama (`num_ctx`, `num_gpu`, etc.).
- [x] Curated model catalog surfaced in the setup wizard with a
      hardware-based recommendation highlighted.
- [ ] Automatic down-scaling mid-task if VRAM pressure is detected.

## Milestone 8 — Specialized ML workflow (rhythm-game auto-charting example)
- [x] Package skeleton isolated from the core agent.
- [x] Dataset validation (paired audio/chart schema, licensing/authorization
      check hooks).
- [x] Audio feature extraction (onset/beat/spectral features via librosa).
- [x] Training loop skeleton with checkpointing, usable on synthetic data
      in tests.
- [x] Evaluation: held-out validation split, repeated-pattern consistency
      metric, difficulty-scaling metric.
- [x] Chart generation CLI producing an original chart from a trained
      checkpoint.
- [ ] Real dataset integration guide + hyperparameter tuning (requires a
      user-supplied authorized dataset; out of scope without one).

## Milestone 9 — Packaging & docs
- [x] Windows install script (`scripts/install_windows.ps1`): auto-detects
      Python, attempts to install Python/Ollama via `winget` if missing,
      detects hardware to pick a model, pulls it, writes `config.yaml`,
      creates a Desktop shortcut, and launches the app.
- [x] One-click launchers: `scripts/start_agent.bat` (Windows),
      `scripts/start_agent.sh` (Linux/macOS) — activate the venv, start
      the server, open the browser automatically.
- [x] README with a non-developer "Quick Start" section plus full manual
      instructions.
- [x] STATUS.md tracking what is verified vs. mocked.
- [ ] Signed/packaged installer (future; MVP uses a script-based install).

## Near-term priorities (next work session)
1. WebSocket log streaming to replace UI polling.
2. Symbol-aware repo indexing for better retrieval on larger repos.
3. Smarter failure-driven debugging loop (structured test failure parsing).
4. Optional desktop shell wrapper.
5. Validate the Windows installer/launcher end-to-end on real Windows 11
   hardware (not yet possible in the Linux development sandbox).
6. Validate the AI routing proxy against the real OpenRouter API (real
   free-model catalog shape, real rate-limit responses) — only tested
   against fakes in this sandbox so far.
