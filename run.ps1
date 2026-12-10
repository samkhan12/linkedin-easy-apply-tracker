# Usage:  .\run.ps1 -DryRun            (safe test: fills forms, submits nothing)
#         .\run.ps1                    (real run)
#         .\run.ps1 -Max 5             (limit applications)
#         .\run.ps1 -Report            (rebuild report from all history)
param([switch]$DryRun, [int]$Max = 0, [switch]$Report)
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "Run setup.ps1 first." -ForegroundColor Red; exit 1 }
if ($Report) { & $py bot\main.py report --all; exit }
if (-not (Test-Path "resume\resume.pdf")) { Write-Host "Missing resume\resume.pdf" -ForegroundColor Red; exit 1 }
$args2 = @("bot\main.py", "run")
if ($DryRun) { $args2 += "--dry-run" }
if ($Max -gt 0) { $args2 += @("--max", $Max) }
& $py @args2
