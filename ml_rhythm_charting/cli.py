"""Command-line entry point for the rhythm-charting ML workflow.

Usage:
    python -m ml_rhythm_charting.cli demo --out-dir /tmp/rhythm-demo
    python -m ml_rhythm_charting.cli validate --manifest manifest.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def cmd_demo(args: argparse.Namespace) -> int:
    from .dataset.synthetic import generate_synthetic_pair
    from .features.extract import align_labels_to_frames, extract_features
    from .training.train import TrainingExample, train_model
    from .evaluation.metrics import repeated_pattern_consistency
    from .generation.generate import generate_chart
    from .dataset.schema import Chart

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[1/5] Generating synthetic audio/chart pair...")
    entry = generate_synthetic_pair(out_dir, duration_seconds=args.duration)

    print("[2/5] Extracting audio features...")
    features = extract_features(entry.audio_path)
    chart = Chart.load(entry.chart_path)
    labels = align_labels_to_frames(chart, features.frame_times)

    print("[3/5] Training a few steps on the synthetic example...")
    example = TrainingExample(mel_spectrogram=features.mel_spectrogram, labels=labels)
    model, history = train_model(
        [example], num_epochs=args.epochs, checkpoint_dir=out_dir / "checkpoints"
    )
    print(f"    losses: {history.losses}")

    print("[4/5] Evaluating repeated-pattern consistency on the reference chart...")
    consistency = repeated_pattern_consistency(chart, features.mel_spectrogram, features.frame_times)
    print(f"    repeated_pattern_consistency={consistency:.3f}")

    print("[5/5] Generating an original chart from the trained checkpoint...")
    generated = generate_chart(model, entry.audio_path, difficulty="medium")
    generated_path = out_dir / "generated.chart.json"
    generated.save(generated_path)
    print(f"    wrote {len(generated.notes)} notes to {generated_path}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    from .dataset.validate import load_manifest, validate_manifest

    entries = load_manifest(args.manifest)
    results = validate_manifest(entries)
    ok_count = sum(1 for r in results if r.ok)
    for r in results:
        status = "OK" if r.ok else "FAILED"
        print(f"[{status}] {r.entry.audio_path} / {r.entry.chart_path}")
        for err in r.errors:
            print(f"    - {err}")
    print(f"\n{ok_count}/{len(results)} entries valid.")
    return 0 if ok_count == len(results) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ml_rhythm_charting")
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="Run the full pipeline on synthetic data")
    demo.add_argument("--out-dir", required=True)
    demo.add_argument("--duration", type=float, default=6.0)
    demo.add_argument("--epochs", type=int, default=5)
    demo.set_defaults(func=cmd_demo)

    validate = sub.add_parser("validate", help="Validate a dataset manifest")
    validate.add_argument("--manifest", required=True)
    validate.set_defaults(func=cmd_validate)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
