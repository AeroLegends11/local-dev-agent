"""Application configuration, including soft hardware detection.

Config is loaded from (in increasing priority order):
1. Built-in defaults (this module).
2. `config.yaml` in the current working directory, if present.
3. Environment variables prefixed `LOCALAGENT_`.

Everything here is local-first: the default provider is "ollama" talking to
the local daemon on 127.0.0.1. Remote providers are never enabled unless a
user explicitly sets them in config.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG: dict[str, Any] = {
    "provider": "ollama",
    "ollama": {
        "host": "http://127.0.0.1:11434",
        "default_model": "qwen2.5-coder:7b-instruct-q4_K_M",
        "num_ctx": 8192,
        "timeout_seconds": 300,
    },
    "remote_providers_enabled": False,
    "routing": {
        "mode": "private",
        "zero_cost_mode": True,
        "paid_authorized": False,
        "max_paid_cost_usd_per_task": 0.0,
        "catalog_refresh_hours": 6,
        "privacy": {
            "private_projects": [],
            "excluded_path_patterns": [
                "*.env", "*.env.*", "*secret*", "*secrets*", "*credential*",
                "*password*", "*.pem", "*.key", "id_rsa*", "*.p12", "*.pfx",
            ],
        },
        "openrouter": {
            "base_url": "https://openrouter.ai/api/v1",
            "api_key_env": "OPENROUTER_API_KEY",
        },
    },
    "context": {
        "max_tokens": 6000,
        "retrieval_top_k": 8,
    },
    "execution": {
        "max_steps": 60,
        "max_seconds": 60 * 60 * 8,  # supports overnight runs
        "require_approval_for_destructive_ops": True,
    },
    "data_dir": ".localagent",
}


@dataclass
class GPUInfo:
    name: str | None = None
    vram_total_mb: int | None = None
    vram_free_mb: int | None = None
    available: bool = False


@dataclass
class Settings:
    raw: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_CONFIG))

    @property
    def provider(self) -> str:
        return self.raw.get("provider", "ollama")

    @property
    def ollama_host(self) -> str:
        return self.raw["ollama"]["host"]

    @property
    def default_model(self) -> str:
        return self.raw["ollama"]["default_model"]

    @property
    def num_ctx(self) -> int:
        return int(self.raw["ollama"].get("num_ctx", 8192))

    @property
    def remote_providers_enabled(self) -> bool:
        return bool(self.raw.get("remote_providers_enabled", False))

    @property
    def routing_mode(self) -> str:
        return self.raw.get("routing", {}).get("mode", "private")

    @property
    def routing_zero_cost_mode(self) -> bool:
        return bool(self.raw.get("routing", {}).get("zero_cost_mode", True))

    @property
    def routing_paid_authorized(self) -> bool:
        return bool(self.raw.get("routing", {}).get("paid_authorized", False))

    @property
    def max_context_tokens(self) -> int:
        return int(self.raw["context"]["max_tokens"])

    @property
    def retrieval_top_k(self) -> int:
        return int(self.raw["context"]["retrieval_top_k"])

    @property
    def max_steps(self) -> int:
        return int(self.raw["execution"]["max_steps"])

    @property
    def max_seconds(self) -> int:
        return int(self.raw["execution"]["max_seconds"])

    @property
    def require_approval_for_destructive_ops(self) -> bool:
        return bool(self.raw["execution"]["require_approval_for_destructive_ops"])

    @property
    def data_dir_name(self) -> str:
        return self.raw.get("data_dir", ".localagent")


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_settings(config_path: str | Path | None = None) -> Settings:
    """Load settings from defaults + optional config.yaml + env overrides."""
    merged = dict(DEFAULT_CONFIG)

    path = Path(config_path) if config_path else Path("config.yaml")
    if path.exists():
        with open(path, "r", encoding="utf-8") as fh:
            user_cfg = yaml.safe_load(fh) or {}
        merged = _deep_merge(merged, user_cfg)

    # Narrow set of env overrides for quick local tweaks without editing yaml.
    if os.environ.get("LOCALAGENT_PROVIDER"):
        merged["provider"] = os.environ["LOCALAGENT_PROVIDER"]
    if os.environ.get("LOCALAGENT_OLLAMA_HOST"):
        merged["ollama"]["host"] = os.environ["LOCALAGENT_OLLAMA_HOST"]
    if os.environ.get("LOCALAGENT_MODEL"):
        merged["ollama"]["default_model"] = os.environ["LOCALAGENT_MODEL"]

    return Settings(raw=merged)


def save_settings(settings: Settings, config_path: str | Path = "config.yaml") -> None:
    """Persist current settings to config.yaml so UI choices (e.g. selected
    model) survive a server restart."""
    path = Path(config_path)
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(settings.raw, fh, sort_keys=False)


def detect_gpu() -> GPUInfo:
    """Best-effort local GPU detection via `nvidia-smi`. Never raises."""
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return GPUInfo(available=False)
    try:
        output = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        line = output.stdout.strip().splitlines()[0]
        name, total, free = (part.strip() for part in line.split(","))
        return GPUInfo(
            name=name,
            vram_total_mb=int(float(total)),
            vram_free_mb=int(float(free)),
            available=True,
        )
    except Exception:
        return GPUInfo(available=False)


# A small, curated list of known-good local coding models, shown in the UI
# so a beginner can pick one by plain-language description instead of
# needing to know Ollama model tag syntax. Sizes are approximate downloads.
CURATED_MODELS: list[dict[str, Any]] = [
    {
        "tag": "qwen2.5-coder:7b-instruct-q4_K_M",
        "label": "Recommended for 12GB+ VRAM (balanced quality/speed)",
        "approx_download_gb": 4.7,
        "min_vram_mb": 10000,
    },
    {
        "tag": "qwen2.5-coder:3b-instruct-q4_K_M",
        "label": "Smaller/faster, good for 6-12GB VRAM or slower machines",
        "approx_download_gb": 2.0,
        "min_vram_mb": 5000,
    },
    {
        "tag": "qwen2.5-coder:1.5b-instruct-q4_K_M",
        "label": "Smallest, works on CPU-only or low-VRAM machines",
        "approx_download_gb": 1.0,
        "min_vram_mb": 0,
    },
]


def recommend_model_config(gpu: GPUInfo) -> dict[str, Any]:
    """Suggest a model + context size that should fit the detected hardware.

    This is only a recommendation surfaced to the user; it never overrides
    explicit config.yaml settings.
    """
    if gpu.available and gpu.vram_total_mb and gpu.vram_total_mb >= 11000:
        return {
            "model": "qwen2.5-coder:7b-instruct-q4_K_M",
            "num_ctx": 8192,
            "note": "7B Q4 coder model fits comfortably in ~12GB VRAM.",
        }
    if gpu.available and gpu.vram_total_mb and gpu.vram_total_mb >= 6000:
        return {
            "model": "qwen2.5-coder:3b-instruct-q4_K_M",
            "num_ctx": 4096,
            "note": "Smaller quantized model recommended for <12GB VRAM.",
        }
    return {
        "model": "qwen2.5-coder:3b-instruct-q4_K_M",
        "num_ctx": 2048,
        "note": "No compatible GPU detected; running CPU-only will be slow.",
    }
