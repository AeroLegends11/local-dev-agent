# ml_rhythm_charting

A separate, optional specialized ML workflow: an example of how this
project's "specialized ML workflow" extensibility point can be used to
train a model that learns to generate rhythm-game charts from paired
audio + reference chart data.

**Independent from the core agent.** Nothing here imports from `agent/`,
and nothing in `agent/` imports from here. The core agent may invoke this
package's CLI as an external tool (e.g. `run_command` to call
`python -m ml_rhythm_charting.cli ...`), but that is the only coupling.

**No bundled datasets.** This repository does not and will not ship any
third-party copyrighted audio files or reference charts. You must supply
your own authorized dataset (audio you have rights to use, paired with
chart files you have rights to use) via local paths in `config.yaml`.
`dataset/validate.py` checks for an explicit `license_ok: true` flag per
entry before any file is used, as a reminder to confirm you have rights to
the data you point this at.

## Pipeline

```
dataset/   -> validate.py     : schema + authorization checks for paired audio/chart entries
features/  -> extract.py      : onset/beat/spectral feature extraction (librosa)
training/  -> train.py        : checkpointed training loop (PyTorch)
evaluation/-> evaluate.py     : held-out validation, repeated-pattern consistency,
                                  difficulty-scaling metrics
generation/-> generate.py     : produce an original chart from a trained checkpoint
cli.py                        : `python -m ml_rhythm_charting.cli <subcommand>`
```

## Status

This is a working *architecture* with real, testable logic for each stage
(dataset validation, feature extraction, a small trainable baseline model,
checkpointing, evaluation metrics, and generation), exercised in
`ml_rhythm_charting/tests/` against tiny synthetic data so it runs in CI
without any real/copyrighted dataset. It is **not** a production-quality
charting model — hyperparameters, model architecture, and feature set are
intentionally simple starting points meant to be extended once a real
authorized dataset is available.

## Quick start (synthetic smoke test)

```bash
python -m ml_rhythm_charting.cli demo --out-dir /tmp/rhythm-demo
```

This generates a tiny synthetic dataset, runs a few training steps, saves
a checkpoint, evaluates it, and generates a chart — entirely with
synthetic data, so it never touches copyrighted material.
