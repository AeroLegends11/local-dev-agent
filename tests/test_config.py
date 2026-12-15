from agent.config import GPUInfo, detect_gpu, load_settings, recommend_model_config


def test_load_settings_defaults_when_no_config_file():
    settings = load_settings(config_path="/nonexistent-config.yaml")
    assert settings.provider == "ollama"
    assert settings.remote_providers_enabled is False
    assert settings.ollama_host.startswith("http://127.0.0.1")


def test_detect_gpu_never_raises():
    # Must be safe to call even when nvidia-smi is unavailable in CI.
    gpu = detect_gpu()
    assert isinstance(gpu, GPUInfo)


def test_recommend_model_config_for_12gb_vram():
    gpu = GPUInfo(name="RTX 5070", vram_total_mb=12282, vram_free_mb=11000, available=True)
    rec = recommend_model_config(gpu)
    assert "7b" in rec["model"]


def test_recommend_model_config_without_gpu():
    gpu = GPUInfo(available=False)
    rec = recommend_model_config(gpu)
    assert "note" in rec
