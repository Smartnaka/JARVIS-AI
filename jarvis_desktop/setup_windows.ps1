# JARVIS AI - Windows 10/11 Automated Setup Script
# Run from PowerShell inside the jarvis_desktop folder:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
#   .\setup_windows.ps1

$ErrorActionPreference = "Stop"

Write-Host "=== JARVIS AI Windows Setup ===" -ForegroundColor Cyan

# 1. Verify Python 3.12
$pythonCmd = $null
foreach ($candidate in @("py -3.12", "python3.12", "python")) {
    try {
        $ver = Invoke-Expression "$candidate --version 2>&1"
        if ($ver -match "Python 3\.1[123]") {
            $pythonCmd = $candidate
            Write-Host "Found: $ver ($candidate)" -ForegroundColor Green
            break
        }
    } catch {}
}

if (-not $pythonCmd) {
    Write-Error "Python 3.12 (x64) is required. Install from https://www.python.org/downloads/windows/ and check 'Add python.exe to PATH'."
    exit 1
}

# 2. Create virtual environment
if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment (.venv)..."
    Invoke-Expression "$pythonCmd -m venv .venv"
}

$venvPy = ".\.venv\Scripts\python.exe"
$venvPip = ".\.venv\Scripts\pip.exe"

Write-Host "Upgrading pip, setuptools, and wheel..."
& $venvPy -m pip install --upgrade pip setuptools wheel

Write-Host "Installing JARVIS AI dependencies from requirements.txt..."
& $venvPip install -r requirements.txt

# 3. Copy .env.example if .env does not exist
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example" -ForegroundColor Green
}

# 4. Create local data and model directories
$dataDir = Join-Path $env:APPDATA "JARVIS_AI"
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $dataDir "logs") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $dataDir "screenshots") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $dataDir "snapshots") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $dataDir "models\piper") | Out-Null
Write-Host "Initialized local data directory: $dataDir" -ForegroundColor Green

# 5. Check Ollama availability
if (Get-Command "ollama" -ErrorAction SilentlyContinue) {
    Write-Host "Ollama detected." -ForegroundColor Green
    Write-Host "Recommended local model pull:"
    Write-Host "  ollama pull qwen2.5:7b" -ForegroundColor Yellow
    Write-Host "Alternative lightweight model:"
    Write-Host "  ollama pull llama3.2:3b" -ForegroundColor Yellow
} else {
    Write-Warning "Ollama is not installed or not in PATH."
    Write-Host "Install Ollama for Windows from: https://ollama.com/download/windows" -ForegroundColor Yellow
}

# 6. Run quick diagnostics
Write-Host "`nRunning core dependency check..."
& $venvPy run.py --check

Write-Host "`nSetup complete. Launch JARVIS AI with:" -ForegroundColor Cyan
Write-Host "  .\.venv\Scripts\python.exe run.py" -ForegroundColor White
