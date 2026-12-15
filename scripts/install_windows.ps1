<#
.SYNOPSIS
    Installs the Local Dev Agent on Windows 11: Python venv, dependencies,
    and (optionally) Ollama + a default local model.

.DESCRIPTION
    This script only installs local software. It does not create any
    cloud accounts, API keys, or require a subscription. Run it from an
    elevated or regular PowerShell prompt inside the repository root.
#>

param(
    [switch]$SkipOllamaInstall,
    [string]$DefaultModel = "qwen2.5-coder:7b-instruct-q4_K_M"
)

$ErrorActionPreference = "Stop"

function Write-Step($msg) {
    Write-Host "`n==> $msg" -ForegroundColor Cyan
}

Write-Step "Checking for Python 3.11+"
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    throw "Python was not found on PATH. Install Python 3.11+ from https://www.python.org/downloads/ and re-run this script."
}
python --version

Write-Step "Creating virtual environment (.venv)"
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

Write-Step "Activating virtual environment"
. .\.venv\Scripts\Activate.ps1

Write-Step "Upgrading pip"
python -m pip install --upgrade pip

Write-Step "Installing core agent dependencies"
pip install -r requirements.txt

Write-Step "Installing dev/test dependencies"
pip install -r requirements-dev.txt

if (-not $SkipOllamaInstall) {
    Write-Step "Checking for Ollama"
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue
    if (-not $ollama) {
        Write-Host "Ollama not found. Please install it from https://ollama.com/download/windows" -ForegroundColor Yellow
        Write-Host "After installing, re-run this script with the same arguments to pull the default model." -ForegroundColor Yellow
    } else {
        Write-Step "Pulling default local model: $DefaultModel"
        Write-Host "This downloads model weights to your local Ollama storage (not into this repo)." -ForegroundColor Yellow
        ollama pull $DefaultModel
    }
} else {
    Write-Host "Skipping Ollama install/model pull (-SkipOllamaInstall was set)." -ForegroundColor Yellow
}

Write-Step "Done"
Write-Host "Start the agent with:" -ForegroundColor Green
Write-Host "  .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
Write-Host "  python -m uvicorn agent.server:app --host 127.0.0.1 --port 8765" -ForegroundColor Green
Write-Host "Then open http://127.0.0.1:8765 in your browser." -ForegroundColor Green
