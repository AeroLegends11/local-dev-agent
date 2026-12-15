# Local Dev Agent

A standalone, modular, **locally hosted** autonomous AI development agent.
Runs entirely on your own machine using open-weight models through
[Ollama](https://ollama.com) — no subscriptions, no API credits, no
mandatory external services after install.

Target hardware this project is tuned for: AMD Ryzen 7 8700F, NVIDIA RTX
5070 (12GB VRAM), 32GB DDR5 RAM, Windows 11 — but it also runs on Linux/macOS
and smaller GPUs (with a smaller recommended model) or CPU-only.

## 🟢 I don't code — just get me chatting with it (Windows 11)

1. Download this repository: on GitHub click the green **Code** button →
   **Download ZIP**, then right-click the ZIP → **Extract All**.
   (If you do use Git: `git clone https://github.com/AeroLegends11/local-dev-agent.git`)
2. Open the extracted folder, go into the `scripts` folder, **right-click**
   `install_windows.ps1` → **Run with PowerShell**.
   - If Windows says "running scripts is disabled," open PowerShell
     normally (not as Admin), paste this once, press Enter, then try
     step 2 again: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
3. The script installs everything (Python packages, the local AI engine
   Ollama, and a starter AI model picked for your PC's hardware), then
   opens your browser automatically to a setup wizard.
4. In the browser: pick a project folder (an empty test folder is fine
   to start), then type what you want in plain English and click **Run**.

From then on, just double-click **"Local Dev Agent"** on your Desktop
(created automatically by the installer) any time you want to use it —
no need to open PowerShell again.

Nothing is sent anywhere outside your PC: no account, no sign-up, no
internet needed once the AI model has downloaded.

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for design details,
[`ROADMAP.md`](ROADMAP.md) for what's done vs. planned, and
[`STATUS.md`](STATUS.md) for the current, honestly-assessed state of the
project (including what's verified on real hardware vs. only unit-tested
with mocks).

## What it does

- Model-independent provider layer (default: local Ollama; optional
  remote providers only if explicitly enabled).
- Autonomous coding loop: repo indexing, planning, file edits, terminal
  execution, git integration, iterative test-driven correction.
- Persistent per-project memory in SQLite (decisions, lessons, task
  history), with retrieval tuned for small local-model context windows.
- Resumable, budgeted, cancellable tasks — safe for long/overnight runs.
- Sandboxed tools: filesystem writes/deletes and destructive shell/git
  operations require explicit approval; every change is rollback-able.
- A minimal local web UI (chat, project/model selection, task progress,
  logs, CPU/RAM/GPU monitor) served by one local FastAPI process.
- An **optional** intelligent AI routing proxy (off by default): can
  discover free cloud-hosted models via OpenRouter and use them for harder
  tasks, with a strict zero-cost mode, automatic fallback to your local
  model, privacy controls, and a dashboard — see "Optional AI routing
  proxy" below. Local inference remains the default either way.
- A separate, optional example ML workflow (`ml_rhythm_charting/`) showing
  how to add specialized local training/fine-tuning pipelines.

## Requirements

- Windows 11 (primary target) — Linux/macOS also work for development.
- Python 3.11+
- [Ollama](https://ollama.com/download) installed locally (default
  inference backend; other OpenAI-compatible backends can be plugged in
  via `agent/providers/registry.py`).
- ~5GB+ free disk space for a quantized 7B-class model.

## Install (Windows 11) — for developers / manual control

```powershell
git clone https://github.com/AeroLegends11/local-dev-agent.git
cd local-dev-agent
.\scripts\install_windows.ps1
```

(This is the same script the Quick Start above tells you to run by
right-clicking.) It creates `.venv`, installs Python dependencies,
installs Ollama via `winget` if missing, detects your GPU/VRAM to pick a
recommended model, pulls it, writes `config.yaml`, creates a Desktop
shortcut, and launches the app in your browser — pass
`-SkipOllamaInstall` or `-SkipLaunch` to skip those steps.

## Install (Linux/macOS, for development)

```bash
git clone https://github.com/AeroLegends11/local-dev-agent.git
cd local-dev-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
# Install Ollama separately: https://ollama.com/download
ollama pull qwen2.5-coder:7b-instruct-q4_K_M
```

## Run

Windows: double-click `scripts\start_agent.bat` (or the Desktop shortcut
from the installer). Linux/macOS: `./scripts/start_agent.sh`. Or run it
directly:

```bash
# Windows: .\.venv\Scripts\Activate.ps1   Linux/macOS: source .venv/bin/activate
python -m uvicorn agent.server:app --host 127.0.0.1 --port 8765
```

Then open http://127.0.0.1:8765 — a setup wizard walks you through
checking Ollama, picking/installing a model, and choosing a project
folder, before handing you the chat screen. Destructive operations (file
overwrites/deletes, forced git operations, `rm -rf`-style commands) pause
the task for approval unless you check the "let it overwrite/delete
files..." box.

Configuration (model, context size, budgets, approval policy) lives in
`config.yaml` — copy `config.yaml.example` to get started; all settings
have sane local-first defaults if you skip this.

## Tests

The core agent test suite runs without a GPU, without Ollama, and without
network access — it uses a deterministic `MockProvider`:

```bash
pytest -q tests
```

The example ML workflow's tests run on synthetic (non-copyrighted) audio
and charts, on CPU:

```bash
pip install -r ml_rhythm_charting/requirements.txt
pytest -q ml_rhythm_charting/tests
```

## Specialized ML workflow example: rhythm-game auto-charting

`ml_rhythm_charting/` is a self-contained, optional example of the
"specialized ML workflow" extensibility point: dataset validation, audio
feature extraction, a trainable baseline model with checkpointing,
evaluation (held-out validation, repeated-pattern consistency,
difficulty-scaling), and original chart generation. It ships **no**
third-party datasets — you must supply your own authorized audio/chart
pairs. See [`ml_rhythm_charting/README.md`](ml_rhythm_charting/README.md).

```bash
python -m ml_rhythm_charting.cli demo --out-dir /tmp/rhythm-demo
```

## Optional AI routing proxy

By default the agent only ever talks to your local Ollama model — nothing
leaves your PC. If you want, you can opt into an **intelligent AI routing
proxy** that can also use free cloud-hosted models (via
[OpenRouter](https://openrouter.ai)) for harder tasks, while still
guaranteeing it never costs money unless you explicitly say so.

Four modes, selectable from the "AI Routing" panel in the web UI or via
`routing.mode` in `config.yaml`:

| Mode | What it does |
|---|---|
| **Private** (default) | Always local. Nothing ever sent to the internet. |
| **Free Performance** | Prefers free cloud models when available; falls back to local otherwise. Never costs money. |
| **Hybrid** | Simple tasks stay local (saves shared free quota); harder tasks prefer a free cloud model. Never costs money. |
| **Optional Paid Performance** | May use paid cloud models for the hardest tasks — but only after you explicitly turn **off** "Zero-cost mode" and authorize it. Off by default. |

To enable it:
1. Set `provider: routing` and `remote_providers_enabled: true` in `config.yaml`.
2. Get a free [OpenRouter](https://openrouter.ai) account/API key and set
   the `OPENROUTER_API_KEY` environment variable (never put it in
   `config.yaml` — it's only ever read from the environment).
3. Pick a mode from the web UI's "AI Routing" panel.

Safety properties, enforced in code (`agent/routing/`), not just by
convention:
- **Zero-cost mode is on by default** and is checked twice — once when a
  model is selected, and again right before the request is sent — so a
  single bug can't cause an accidental charge.
- **Privacy controls**: any prompt that looks like it contains a secret
  (API key, private key, etc.), references an excluded file pattern
  (`*.env`, `*secret*`, SSH keys, ...), or belongs to a project you've
  listed under `routing.privacy.private_projects`, is forced to run
  locally regardless of the selected mode.
- **Automatic fallback**: rate-limited or unavailable cloud models fall
  back to the next free model, then to your local model — a task only
  stops if every option (including local) fails.
- **Fully offline-safe**: periodic catalog refresh and any cloud call
  simply fail silently (logged, not raised) when there's no internet; the
  app keeps working with local-only inference.

This feature has been tested against fakes/mocks only in this sandbox (no
live internet access here) — see `STATUS.md` for exactly what has and
hasn't been validated against the real OpenRouter API.

## Safety

- Filesystem/terminal/git tools are sandboxed to the configured project
  root and cannot escape it.
- Destructive operations (overwrite, delete, force-push, hard reset,
  `rm -rf`-style commands) require explicit approval.
- Every file write/delete records the previous content so changes can be
  rolled back.
- Secret-looking strings are redacted from stored logs/transcripts.

## License

See [`LICENSE`](LICENSE) if present in this repository, otherwise treat
this project as all-rights-reserved by the repository owner pending an
explicit license grant.
