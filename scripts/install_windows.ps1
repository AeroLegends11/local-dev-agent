<#
.SYNOPSIS
    One-shot, beginner-friendly installer for the Local Dev Agent on
    Windows 11. Installs everything needed, picks a model based on your
    hardware, and launches the app in your browser at the end.

.DESCRIPTION
    This script only installs local software on your own PC. It never
    creates a cloud account, never asks for an API key, and never
    requires a subscription. If you're not comfortable running scripts,
    every step below is also explained in README.md so you can do it by
    hand instead.

    Run it by right-clicking this file in File Explorer and choosing
    "Run with PowerShell". If Windows blocks it ("running scripts is
    disabled"), open PowerShell as yourself (not Admin needed) and run:
        Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
    then try again.

.PARAMETER SkipOllamaInstall
    Skip trying to install Ollama automatically (use this if you already
    installed it manually or want to do it yourself).

.PARAMETER SkipLaunch
    Skip auto-launching the app in your browser at the end of setup.
#>

param(
    [switch]$SkipOllamaInstall,
    [switch]$SkipLaunch
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

function Write-Step($msg) {
    Write-Host "`n==> $msg" -ForegroundColor Cyan
}
function Write-Info($msg) {
    Write-Host $msg -ForegroundColor Yellow
}
function Write-Ok($msg) {
    Write-Host $msg -ForegroundColor Green
}

Set-Location $RepoRoot

Write-Step "Checking for Python 3.11+"
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Info "Python was not found on PATH."
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Step "Attempting to install Python via winget (built into Windows 11)"
        winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
        Write-Info "Python was just installed. Please close this window, open a NEW PowerShell window, and re-run this script so PATH updates take effect."
        exit 0
    } else {
        throw "Python was not found and winget is unavailable. Install Python 3.11+ manually from https://www.python.org/downloads/ (check 'Add python.exe to PATH' during install), then re-run this script."
    }
}
python --version

Write-Step "Creating virtual environment (.venv)"
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

Write-Step "Activating virtual environment"
. .\.venv\Scripts\Activate.ps1

Write-Step "Upgrading pip"
python -m pip install --upgrade pip | Out-Null

Write-Step "Installing core agent dependencies"
pip install -r requirements.txt

Write-Step "Installing dev/test dependencies"
pip install -r requirements-dev.txt

$ollamaReady = $false
if (-not $SkipOllamaInstall) {
    Write-Step "Checking for Ollama (the local AI engine)"
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue
    if ($ollama) {
        Write-Ok "Ollama is already installed."
        $ollamaReady = $true
    } else {
        $winget = Get-Command winget -ErrorAction SilentlyContinue
        if ($winget) {
            Write-Step "Installing Ollama via winget"
            try {
                winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
                Write-Info "Ollama was just installed. Please close this window, open a NEW PowerShell window, and re-run this script so it can be found on PATH."
                exit 0
            } catch {
                Write-Info "Automatic Ollama install failed. Please install it manually from https://ollama.com/download/windows, then re-run this script."
            }
        } else {
            Write-Info "Could not auto-install Ollama (winget unavailable). Please install it manually from https://ollama.com/download/windows, then re-run this script."
        }
    }
} else {
    Write-Info "Skipping Ollama install (-SkipOllamaInstall was set)."
}

if ($ollamaReady) {
    Write-Step "Detecting your hardware to recommend a model"
    $recommendation = python -c "from agent.config import detect_gpu, recommend_model_config; import json; gpu = detect_gpu(); print(json.dumps(recommend_model_config(gpu)))" | ConvertFrom-Json
    $model = $recommendation.model
    Write-Ok "Recommended model for your hardware: $model"
    Write-Host $recommendation.note

    Write-Step "Downloading model: $model (this may take a while the first time)"
    ollama pull $model

    Write-Step "Writing config.yaml with your recommended settings"
    if (-not (Test-Path "config.yaml")) {
        $configYaml = @"
provider: ollama
remote_providers_enabled: false

ollama:
  host: http://127.0.0.1:11434
  default_model: $model
  num_ctx: $($recommendation.num_ctx)
  timeout_seconds: 300

context:
  max_tokens: 6000
  retrieval_top_k: 8

execution:
  max_steps: 60
  max_seconds: 28800
  require_approval_for_destructive_ops: true

data_dir: .localagent
"@
        Set-Content -Path "config.yaml" -Value $configYaml
    }
}

Write-Step "Creating a desktop shortcut"
try {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shortcutPath = Join-Path $desktop "Local Dev Agent.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = Join-Path $RepoRoot "scripts\start_agent.bat"
    $shortcut.WorkingDirectory = $RepoRoot
    $shortcut.Description = "Launch the Local Dev Agent"
    $shortcut.Save()
    Write-Ok "Created shortcut on your Desktop: 'Local Dev Agent'"
} catch {
    Write-Info "Could not create a Desktop shortcut automatically. You can always start the app with scripts\start_agent.bat"
}

Write-Step "Setup complete"
Write-Ok "From now on, just double-click 'Local Dev Agent' on your Desktop to start chatting."

if (-not $SkipLaunch) {
    Write-Step "Launching the agent now..."
    Start-Process -FilePath (Join-Path $RepoRoot "scripts\start_agent.bat")
} else {
    Write-Host "Run scripts\start_agent.bat (or the Desktop shortcut) whenever you want to start it." -ForegroundColor Green
}
