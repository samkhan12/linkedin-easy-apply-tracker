param([switch]$DryRun)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PYTHONDONTWRITEBYTECODE = "1"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

try {
    if (-not (Test-Path "resume\resume.pdf")) {
        throw "Missing resume\resume.pdf. Add your PDF resume, then run this launcher again."
    }

    $setupNeeded = -not (Test-Path $python)
    if (-not $setupNeeded) {
        & $python -c "import playwright, yaml" *> $null
        $setupNeeded = $LASTEXITCODE -ne 0
    }

    if ($setupNeeded) {
        Write-Host "Setting up the Python environment and Chromium..."
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "setup.ps1") *> $null
        if ($LASTEXITCODE -ne 0) {
            throw "Setup failed. Run setup.ps1 directly to see the detailed error."
        }
    }

    if (-not (Test-Path $python)) {
        throw "Python environment is missing after setup."
    }

    Write-Host "Running the automated tests..."
    & $python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) {
        throw "Tests failed; the live application run was not started."
    }

    $aiConfigScript = @'
import yaml
with open("config/bot_settings.yaml", encoding="utf-8") as settings:
    config = yaml.safe_load(settings)
ai = config.get("ai", {})
print(ai.get("provider", "none"))
print(ai.get("url", ""))
print(ai.get("model", ""))
'@
    $aiSettings = @($aiConfigScript | & $python -)
    if ($LASTEXITCODE -ne 0 -or $aiSettings.Count -lt 3) {
        throw "Could not read the configured AI provider."
    }

    if ($aiSettings[0] -eq "ollama") {
        $ollamaUrl = $aiSettings[1].TrimEnd("/")
        $model = $aiSettings[2]
        try {
            $ollamaTags = Invoke-RestMethod -Uri "$ollamaUrl/api/tags" -TimeoutSec 3
        } catch {
            $ollamaCommand = Get-Command ollama.exe -ErrorAction SilentlyContinue
            if (-not $ollamaCommand) {
                throw "Ollama is not running. Start Ollama, then launch this script again."
            }

            Write-Host "Starting Ollama..."
            Start-Process -FilePath $ollamaCommand.Source -ArgumentList "serve" -WindowStyle Hidden
            $deadline = (Get-Date).AddSeconds(30)
            do {
                Start-Sleep -Seconds 1
                try {
                    $ollamaTags = Invoke-RestMethod -Uri "$ollamaUrl/api/tags" -TimeoutSec 3
                    break
                } catch {
                    if ((Get-Date) -ge $deadline) {
                        throw "Ollama did not become available within 30 seconds."
                    }
                }
            } while ($true)
        }

        $availableModels = @($ollamaTags.models | ForEach-Object { $_.name })
        if ($availableModels -notcontains $model) {
            throw "Ollama model '$model' is not installed. Install it with: ollama pull $model"
        }
    }

    if (-not (Test-Path "profile.yaml") -and -not (Test-Path "profile.json")) {
        Write-Host "Creating the local profile from your resume..."
        & $python bot\main.py setup *> $null
        if ($LASTEXITCODE -ne 0) {
            throw "Profile setup failed. Run setup.ps1 directly to see the detailed error."
        }
    }

    $runArgs = @("bot\main.py", "run", "--unlimited")
    if ($DryRun) {
        $runArgs += "--dry-run"
        Write-Host "Starting a dry run; no applications or recruiter messages will be sent."
    } else {
        Write-Host "Starting the live run with no per-run attempt cap; the daily cap remains active."
    }

    & $python @runArgs
    if ($LASTEXITCODE -ne 0) {
        throw "The bot run failed with exit code $LASTEXITCODE."
    }

    $latestReport = Get-ChildItem "reports\report_*.html" -File |
        Where-Object { $_.Name -match '^report_\d{8}_\d{6}\.html$' } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if ($latestReport) {
        Start-Process $latestReport.FullName
        Write-Host "Opened report: $($latestReport.Name)"
    } else {
        Write-Host "The run completed, but no timestamped HTML report was found."
    }

    $exitCode = 0
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    $exitCode = 1
}

exit $exitCode
