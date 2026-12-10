# One-time setup (Windows). Run from the repo folder:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"
if (-not (Get-Command py -ErrorAction SilentlyContinue) -and -not (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Host "Python 3.10+ not found. Install it from https://www.python.org/downloads/ (tick 'Add to PATH'), then re-run." -ForegroundColor Red; exit 1 }
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py -3" } else { "python" }
Invoke-Expression "$py -m venv .venv"
& .\.venv\Scripts\python.exe -m pip install --upgrade pip -q
& .\.venv\Scripts\python.exe -m pip install -r bot\requirements.txt -q
& .\.venv\Scripts\python.exe -m playwright install chromium
New-Item -ItemType Directory -Force resume | Out-Null
if (-not (Test-Path "resume\resume.pdf")) {
  Write-Host "`nPut your resume at resume\resume.pdf (PDF), then run .\run.ps1 -DryRun" -ForegroundColor Yellow
} else {
  & .\.venv\Scripts\python.exe bot\main.py setup
}
Write-Host "`nSetup done." -ForegroundColor Green
