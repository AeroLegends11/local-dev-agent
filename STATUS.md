# STATUS

Last updated: 2026-12-15 (MVP vertical slice + beginner-friendly setup/UI pass + optional AI routing proxy).

## What is implemented and verified

All of the following were run in this sandbox and passed (CPU-only
container, no GPU, no Ollama daemon installed — so "verified" below means
*unit/integration tested with the MockProvider and real local
filesystem/git/subprocess/SQLite operations*, not validated against a real
GPU-accelerated Ollama inference run).

- **Provider layer**: `ModelProvider` interface, `OllamaProvider` (HTTP
  client, untested against a live daemon in this sandbox since Ollama
  isn't installed here — code reviewed against the documented Ollama
  `/api/chat` and `/api/tags` endpoints), `MockProvider` (fully tested),
  provider registry with local-only default and explicit opt-in gate for
  remote providers. **75/75 automated tests pass** (`pytest -q`).
- **Persistent memory**: SQLite schema + `MemoryStore` CRUD for projects,
  tasks, checkpoints, messages, decisions, lessons, file changes, repo
  index; FTS5-based retrieval. Verified with unit tests.
- **Tools**: sandboxed filesystem (path-escape rejection, overwrite/delete
  approval gating, rollback via `restore_file`), sandboxed terminal
  (destructive-command detection, cwd confinement, timeout handling),
  git tool (init/status/diff/add/commit/log/revert) — verified with real
  subprocess/git calls in tests (git itself must be installed, which it is
  in this sandbox).
- **Repo indexing**: file walker with ignore rules + language guessing +
  per-file summaries stored in SQLite.
- **Execution loop**: `AgentExecutor` runs a full plan→act→checkpoint loop
  against a `MockProvider`, including: successful multi-step task
  completion, step-budget enforcement (pauses, resumable), and pausing
  (not silently proceeding) when a destructive write needs approval.
  Verified with unit tests.
- **Server/UI**: FastAPI app (`agent/server.py`) exercised via
  `TestClient` — `/api/health`, `/api/resources` (GPU/CPU/RAM stats via
  `nvidia-smi`/`psutil`, soft-fails cleanly with no GPU), `/api/setup/status`,
  `/api/models/select`, `/api/models/pull/status`, and the static UI (`/`)
  all respond correctly; also manually ran the live server with `curl`
  in this sandbox and confirmed `/api/setup/status` returns a sane
  "Ollama not installed" state. The static HTML/JS/CSS UI (first-run
  setup wizard, model picker/download flow, chat screen) was **not**
  clicked through in a real browser in this sandbox (no display/browser
  available) — only verified via HTTP response correctness and manual
  code review of the JS logic. **Click-test this in a real browser on
  your home PC before relying on it.**
- **Beginner-friendly setup**: `scripts/install_windows.ps1` was reviewed
  carefully for correctness (Python/Ollama detection, `winget`-based
  auto-install, hardware-based model recommendation via the same
  `agent.config` code used by the server, `config.yaml` generation,
  Desktop shortcut creation) but **was not executed on a real Windows
  machine** — PowerShell/`winget`/Windows shortcuts aren't available in
  this Linux sandbox. `scripts/start_agent.bat`/`.sh` likewise reviewed
  but not executed on their target OS.
- **ML workflow example (`ml_rhythm_charting/`)**: dataset
  schema/validation, librosa-based feature extraction, a small PyTorch
  model with a real (CPU) training loop that measurably reduces loss on a
  synthetic example, checkpoint save/load, evaluation metrics
  (held-out split, repeated-pattern consistency, difficulty scaling), and
  chart generation from a trained checkpoint — all exercised end-to-end
  via `python -m ml_rhythm_charting.cli demo` and dedicated pytest tests,
  entirely on synthetic click-track audio (no real/copyrighted data).
  CPU-only PyTorch was used in this sandbox; GPU-accelerated training was
  **not** tested here.
- **Optional AI routing proxy (`agent/routing/`)**: 21 dedicated unit/
  integration tests plus 5 server-endpoint tests all pass, covering task-
  complexity heuristics, free/paid catalog parsing and capability ranking,
  privacy blocking (secret-like content, excluded paths, private
  projects), mode-selection logic for all four modes, zero-cost mode
  enforcement (selector-level and provider-level double-check), automatic
  rate-limit fallback to the next free model then to local, and the
  `/api/routing/status`, `/api/routing/mode`, `/api/routing/zero-cost`,
  `/api/routing/catalog/refresh` endpoints. Also manually smoke-tested the
  live FastAPI server with `provider: routing` configured end-to-end
  (`curl http://127.0.0.1:8766/api/routing/status`), confirming it starts
  cleanly, the background catalog-refresh thread doesn't crash with no
  internet access, and `/api/health` still responds. **All OpenRouter
  network interaction was tested against hand-written fakes, not the real
  OpenRouter API** — there is no internet access in this sandbox, so the
  real `/models` response shape, real rate-limit (HTTP 429) behavior, and
  real pricing fields have not been validated against the live service.
  Double-check the first real run's `/api/routing/status` output and the
  server log before trusting it with a real API key.

## Explicitly NOT yet done / NOT verified

- **No real-hardware validation.** Nothing in this status report was run
  against an actual RTX 5070, a real Ollama daemon, or Windows 11. The
  Windows install script (`scripts/install_windows.ps1`) has not been
  executed on Windows in this sandbox — review it carefully before first
  use and report any issues.
- **The AI routing proxy has not made a single real request to
  OpenRouter.** No `OPENROUTER_API_KEY` was available in this sandbox (no
  internet access either). Before relying on it: get a free OpenRouter API
  key, set `OPENROUTER_API_KEY`, set `provider: routing` +
  `remote_providers_enabled: true` in `config.yaml`, pick a non-Private
  mode, and check `/api/routing/status` reports a non-zero
  `free_models_count` and the dashboard shows real activity.
- WebSocket live log streaming — the MVP UI currently runs a task
  synchronously via a single REST call and shows the final log, not a
  live stream.
- Symbol-level/AST-aware repo indexing (currently file-level only).
- Smarter failure-driven debugging (the loop re-runs `run_tests` as a
  tool action if the planner chooses to, but there is no automatic
  "detect failing test -> retry with a different strategy" heuristic yet
  beyond what the LLM itself decides).
- A packaged/signed installer — only a PowerShell script exists.
- Real-dataset training/fine-tuning for `ml_rhythm_charting` — only
  synthetic-data smoke tests exist; no authorized real audio/chart
  dataset was available in this sandbox, consistent with the requirement
  not to bundle or rely on third-party copyrighted datasets.
- Desktop (native window) shell — the UI is a local web page only.

## Known issues / rough edges

- `OllamaProvider` has not been exercised against a live daemon; if the
  Ollama HTTP API shape differs from what's coded (e.g. future API
  versions), `agent/providers/ollama_provider.py` may need small fixes.
- `OpenRouterProvider` likewise has not been exercised against the live
  OpenRouter API — same caveat applies to the free-model-discovery
  capability scoring heuristic, which is documented as approximate
  (context size + keyword hints), not a real benchmark.
- The planner expects the local model to reliably emit a single JSON
  object per turn. Smaller/weaker quantized models may need stricter
  prompting or a retry-on-parse-failure strategy (not yet implemented —
  a parse failure currently fails the task rather than retrying).
- `ml_rhythm_charting`'s baseline model/feature set are intentionally
  simple; expect to need a larger model and richer features for usable
  chart quality on real music.

## How to continue on your home PC

1. `git clone` this repo (branch `feat/mvp-vertical-slice`, or `main` once
   merged) onto your Windows 11 machine with the RTX 5070.
2. Install Ollama from https://ollama.com/download/windows.
3. From the repo root in PowerShell: `.\scripts\install_windows.ps1` —
   this sets up `.venv`, installs Python deps, and pulls the default
   model (`qwen2.5-coder:7b-instruct-q4_K_M`).
4. Run `pytest -q tests` to confirm the core suite still passes on your
   machine (should match the 31 core-agent tests passing here).
5. Start the server: `python -m uvicorn agent.server:app --host 127.0.0.1
   --port 8765`, open http://127.0.0.1:8765, and do a first real test:
   point it at a small scratch project directory (not something
   important) and give it a trivial task (e.g. "create a hello.txt file
   with a greeting") to confirm the Ollama-backed loop works end-to-end
   on real hardware before trusting it with real project work.
6. Watch GPU/VRAM usage via the resource panel; if Ollama struggles with
   the default model/context size, try a smaller quantized model (see
   `agent/config.py:recommend_model_config`) or lower `num_ctx` in
   `config.yaml`.
7. Pick up the "Explicitly NOT yet done" list above, prioritizing
   WebSocket log streaming and the failure-driven debugging loop next
   (see `ROADMAP.md`'s "Near-term priorities").
