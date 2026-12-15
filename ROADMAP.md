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
- [ ] WebSocket live log streaming (currently polling-based in the MVP UI).
- [ ] Optional native desktop shell (e.g. pywebview) wrapping the same UI.

## Milestone 7 — Hardware adaptation
- [x] GPU/VRAM detection (`nvidia-smi`, soft dependency) + recommended
      model/context-size config for 12GB VRAM.
- [x] Config for quantization/context size/CPU offload passed through to
      Ollama (`num_ctx`, `num_gpu`, etc.).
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
- [x] Windows install script (`scripts/install_windows.ps1`).
- [x] README with setup/run instructions.
- [x] STATUS.md tracking what is verified vs. mocked.
- [ ] Signed/packaged installer (future; MVP uses a script-based install).

## Near-term priorities (next work session)
1. WebSocket log streaming to replace UI polling.
2. Symbol-aware repo indexing for better retrieval on larger repos.
3. Smarter failure-driven debugging loop (structured test failure parsing).
4. Optional desktop shell wrapper.
