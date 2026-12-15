# AGENTS.md

Instructions for any AI coding agent (including this project's own agent,
and tools like GitHub Copilot) working in this repository.

## Project purpose

This repo implements a **local-only autonomous coding agent**. It must
never require a paid API key, subscription, or external network service to
function after installation and model download. Keep that invariant when
adding features.

## Code organization rules

- `agent/providers/` must stay provider-agnostic at the call site: nothing
  outside `agent/providers/` may import a specific backend (e.g. do not
  `import ollama` outside `ollama_provider.py`). Use `agent/providers/registry.py`.
- `agent/tools/` functions are the **only** way the agent touches the
  filesystem, a shell, or git. Core/planner/executor code must not call
  `subprocess`, `open()`, or `pathlib.Path.write_text` directly — go
  through the sandboxed tools so the policy/approval layer cannot be
  bypassed.
- `ml_rhythm_charting/` is independent of `agent/`. Do not add imports from
  `agent` into `ml_rhythm_charting` or vice versa; the coding agent may
  shell out to the ML package's CLI as an external tool, nothing more.
- `agent/routing/` (the optional AI routing proxy) must stay a pure
  extension of the provider layer, not a second agent engine: it may only
  be reached through `RoutingProvider`, which implements the existing
  `ModelProvider` interface. Never add routing-specific branching inside
  `agent/core/` (planner/executor) — if the core loop needs to know about
  routing, that's a sign the abstraction is leaking.
- Any outbound network call to a cloud model provider must go through the
  privacy gate in `agent/routing/privacy.py` first, and must never bypass
  `zero_cost_mode` without an explicit user action. Never read a cloud
  provider API key from anything other than an environment variable —
  never from `config.yaml` or a committed file.
- Any new destructive filesystem/git/terminal operation must be routed
  through `agent/tools/policy.py`'s approval gate.

## Testing conventions

- Tests must run without a GPU, without Ollama installed, and without
  network access. Use `agent.providers.mock_provider.MockProvider` instead
  of real inference in all automated tests.
- Put unit tests under `tests/` mirroring the `agent/` package layout;
  `ml_rhythm_charting` tests live under `ml_rhythm_charting/tests/`.
- Run `pytest -q` before committing. Keep tests fast (<30s total) — mock
  heavy ML/model operations and use tiny synthetic fixtures.

## Documentation

- Update `STATUS.md` whenever a milestone in `ROADMAP.md` changes state.
  Be explicit about what is verified with real hardware vs. only
  unit-tested with mocks — never claim unimplemented functionality works.
- Update `ARCHITECTURE.md` if you change a module boundary or add a new
  top-level component.

## Licensing / data

- Never commit model weights, third-party datasets, or copyrighted audio
  or chart files into this repository. `ml_rhythm_charting` must only
  operate on user-supplied, locally-stored, authorized data referenced by
  path/config — never bundled in-repo.
- Do not add dependencies with licenses incompatible with distributing
  this project as open, locally-run software without per-user payment.

## Style

- Python 3.11+, type hints on public functions, `ruff`-clean formatting.
- Prefer small, composable modules over large multi-purpose files.
- Comment only non-obvious logic (policy decisions, safety boundaries,
  math in audio/metrics code); do not narrate obvious code.
