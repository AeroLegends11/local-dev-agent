# Local Dev Agent

A standalone, modular, **locally hosted** autonomous AI development agent.
Runs entirely on your own machine using open-weight models through
[Ollama](https://ollama.com) — no subscriptions, no API credits, no
mandatory external services after install.

Target hardware this project is tuned for: AMD Ryzen 7 8700F, NVIDIA RTX
5070 (12GB VRAM), 32GB DDR5 RAM, Windows 11 — but it also runs on Linux/macOS
and smaller GPUs (with a smaller recommended model) or CPU-only.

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
- A separate, optional example ML workflow (`ml_rhythm_charting/`) showing
  how to add specialized local training/fine-tuning pipelines.

## Requirements

- Windows 11 (primary target) — Linux/macOS also work for development.
- Python 3.11+
- [Ollama](https://ollama.com/download) installed locally (default
  inference backend; other OpenAI-compatible backends can be plugged in
  via `agent/providers/registry.py`).
- ~5GB+ free disk space for a quantized 7B-class model.

## Install (Windows 11)

```powershell
git clone https://github.com/AeroLegends11/local-dev-agent.git
cd local-dev-agent
.\scripts\install_windows.ps1
```

This creates a `.venv`, installs Python dependencies, and (if Ollama is
installed) pulls the default recommended model. If Ollama isn't installed
yet, install it from https://ollama.com/download/windows and re-run the
script to pull the model.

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

```bash
# Windows: .\.venv\Scripts\Activate.ps1   Linux/macOS: source .venv/bin/activate
python -m uvicorn agent.server:app --host 127.0.0.1 --port 8765
```

Then open http://127.0.0.1:8765 — enter a project path to index it, then
describe a task for the agent to work on. Destructive operations (file
overwrites/deletes, forced git operations, `rm -rf`-style commands) pause
the task for approval unless you check "Auto-approve destructive ops".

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
