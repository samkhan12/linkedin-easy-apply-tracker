<div align="center">

# LinkedIn Easy Apply Tracker

**Review roles, manage applications, and track recruiter follow-up from one local workspace.**

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Browser-Playwright-2EAD33?logo=playwright&logoColor=white)
![No build step](https://img.shields.io/badge/Tracker-static%20HTML%2FCSS%2FJS-5B6E91)

<img src="docs/assets/job-search-flow.svg" alt="Animated workflow: search, apply, track" width="100%">

</div>

> **Safety first:** start with a dry run. The bot uses a visible browser and your own LinkedIn session; it does not bypass security checks. A live run can submit applications and send recruiter messages.

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#stack">Stack</a> ·
  <a href="#workflow">Workflow</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#tracking-and-reports">Tracking & reports</a> ·
  <a href="#scope-and-privacy">Scope & privacy</a>
</p>

<details>
<summary><strong>Contents</strong></summary>

- [Overview](#overview)
- [Quick start](#quick-start)
- [Stack](#stack)
- [Workflow](#workflow)
- [Commands](#commands)
- [Configure searches and answers](#configure-searches-and-answers)
- [Tracking and reports](#tracking-and-reports)
- [Scope and privacy](#scope-and-privacy)
- [Troubleshooting](#troubleshooting)

</details>

## Overview

This repository contains two related tools:

1. **Browser tracker:** a static job board in `index.html`. Add, filter, import, and export roles; data stays in that browser's local storage.
2. **Optional application bot:** a Windows/Python/Playwright runner in `bot/`. It searches configured LinkedIn roles, processes result cards in page order, fills Easy Apply forms using saved answers and rules, and writes reports.

The tracker and bot can be used independently. The bot does not store your LinkedIn password.

## Quick start

<details open>
<summary><strong>1 · Install the bot (Windows)</strong></summary>

From the repository folder, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

`setup.ps1` creates `.venv`, installs `bot/requirements.txt`, installs Playwright Chromium, and prepares `resume/`. Put your resume at `resume\resume.pdf`.

</details>

<details>
<summary><strong>2 · Review your local profile</strong></summary>

The bot can extract a starter profile from your resume:

```powershell
.\.venv\Scripts\python.exe bot\main.py setup
```

Review the generated `profile.json`, then copy `bot\profile.example.yaml` to the ignored local file `profile.yaml` and enter or correct your answers. Values in `profile.yaml` override extracted profile values. Never commit your resume or personal profile.

</details>

<details>
<summary><strong>3 · Run a safe test</strong></summary>

```powershell
.\run.ps1 -DryRun -Max 3
```

Dry-run may open Easy Apply forms and fill answers, but it does **not** click Submit, save applications, or send recruiter messages. It can still create local report/database entries. Inspect the generated report before choosing a live run.

</details>

To use only the tracker, open `index.html` in a current browser; it has no build or install step.

## Stack

| Area | Technology |
|---|---|
| Job board | HTML, CSS, vanilla JavaScript |
| Tracker persistence | Browser `localStorage`; CSV import/export |
| Automation | Python 3.10+, async Playwright, Chromium |
| Local state and reports | SQLite, CSV, standalone HTML |
| Settings and profile overrides | YAML |
| Resume extraction | `pypdf` for PDF; `python-docx` for DOCX |
| Optional question answering | Local Ollama model configured in `config/bot_settings.yaml` |
| Windows launchers | PowerShell and `.cmd` |

## Workflow

```mermaid
flowchart LR
    A[Resume + local profile] --> B[Search configured title]
    B --> C[Read result cards top to bottom]
    C --> D{Already Applied?}
    D -->|Yes| E[Skip and record]
    D -->|No| F{Title matches filters?}
    F -->|No| G[Skip and record]
    F -->|Yes| H[Open Easy Apply]
    H --> I[Profile rules + optional local AI]
    I --> J{Run mode}
    J -->|Dry run| K[Discard form; never submit]
    J -->|Live| L[Submit; recruiter message if enabled]
    E --> M[SQLite + HTML/CSV reports]
    G --> M
    K --> M
    L --> M
    M --> N[Import CSV into browser tracker]
```

1. The bot signs in using a visible Chromium window. Log in manually; security checks require your attention.
2. It searches titles from `config/job_titles.txt` with filters from `config/bot_settings.yaml`.
3. It reads loaded result cards in visual order, skips cards marked Applied, and skips titles outside the configured include/exclude rules.
4. It fills the current Easy Apply step using `profile.yaml`, deterministic answer rules, and optionally the configured local Ollama model. Optional fields are left blank; unanswered required fields stop that application.
5. In live mode, a successful application may be followed by a recruiter message if `message.enabled` is `true`. Dry-run never sends either.
6. It records outcomes in SQLite and generates local reports. Import `reports/application_report.csv` into `index.html` to view bot results in the tracker.

## Commands

<details open>
<summary><strong>Windows launchers</strong></summary>

Run these from the repository folder:

| Command | What it does |
|---|---|
| `powershell -ExecutionPolicy Bypass -File .\setup.ps1` | Create the Python environment, install dependencies and Chromium, prepare the resume folder. |
| `.\run.ps1 -DryRun` | Dry-run using the configured per-run attempt limit. |
| `.\run.ps1 -DryRun -Max 3` | Dry-run at most three application attempts. |
| `.\run.ps1` | Live run using the configured per-run and daily limits. Can submit applications and send configured messages. |
| `.\run.ps1 -Max 5` | Live run with at most five attempts. |
| `.\run.ps1 -Unlimited` | Remove the per-run attempt cap; the configured daily submission limit still applies. |
| `.\run.ps1 -Report` | Rebuild the report from all recorded history. |
| `.\Run-AutoApply.ps1 -DryRun` | Run checks and tests, then start a dry-run without a per-run cap. |
| `.\Run-AutoApply.ps1` | Run checks and tests, then start a live run without a per-run cap. |
| `.\Run-AutoApply.cmd` | Windows double-click launcher for the live run; asks for a key before closing. |

`Run-AutoApply.ps1` checks dependencies, runs the test suite, verifies the configured Ollama service/model when enabled, and then launches the bot. Its non-dry-run mode is live.

</details>

<details>
<summary><strong>Python commands</strong></summary>

Use the virtual environment Python:

```powershell
$py = ".\.venv\Scripts\python.exe"

# Extract a starter profile from resume/resume.pdf
& $py bot\main.py setup

# Search and fill forms without submitting or messaging
& $py bot\main.py run --dry-run
& $py bot\main.py run --dry-run --max 3

# Live modes: these can submit applications
& $py bot\main.py run
& $py bot\main.py run --max 5
& $py bot\main.py run --unlimited

# Reports and tests
& $py bot\main.py report
& $py bot\main.py report --all
& $py -m unittest discover -s tests -v
```

</details>

<details>
<summary><strong>Single-job diagnostics</strong></summary>

```powershell
$py = ".\.venv\Scripts\python.exe"
$job = "https://www.linkedin.com/jobs/view/JOB_ID/"

# Inspect the page and perform a safe button/Next click test
& $py bot\diagnose.py $job

# Walk the Easy Apply form without submitting or saving
& $py bot\diagnose.py $job --flow

# Live single-job submission; submits the application and does not send a recruiter message
& $py bot\diagnose.py $job --submit
```

`--submit` is an explicit live action. Replace `JOB_ID` with the numeric ID from the LinkedIn job URL and use it only when you intend to submit that application.

</details>

## Configure searches and answers

- **Search titles:** one title per line in `config/job_titles.txt`; order determines search priority.
- **Search filters and limits:** `config/bot_settings.yaml`. Current settings use India, Past week, Easy Apply, all available result pages, a 20-attempt run limit, and a 30-submission daily limit.
- **Local answers:** copy `bot/profile.example.yaml` to `profile.yaml`. The local override is git-ignored; do not put real personal answers in the example file.
- **AI:** current settings use the local Ollama provider with `gemma4:e4b`. Start Ollama and install it with `ollama pull gemma4:e4b`. To disable AI and use profile/rules only, set `ai.provider: none`.
- **Recruiter message:** edit `templates/auto_message.txt`; set `message.enabled: false` to disable messages in live runs.

The bot does not guess protected or unknown personal facts through deterministic rules. Review saved profile answers and `answers_cache.json` before any live run.

## Tracking and reports

### Browser tracker

Open `index.html` and use **Add to tracker**, the title/status/search filters, or **Import bot report CSV** / **Export report CSV**. Entries are stored in the browser's local storage for that browser and device. The board supports:

| Status | Use |
|---|---|
| `To review` | Not reviewed yet |
| `Ready to apply` | Reviewed and selected for an application |
| `Applied` | Application submitted |
| `Follow-up` | Follow-up is due |
| `Closed` | No further action |
| `Missed` | Not applied; review the reason |

### Per-run bot report

Each run writes `reports/report_<YYYYMMDD_HHMMSS>.html` and `.csv`. The HTML report has summary counts and a job table. The CSV columns are:

| Column | Meaning |
|---|---|
| `ts` | Local timestamp of the recorded outcome |
| `title`, `company`, `keyword` | Job card and search term |
| `status` | `applied`, `dry_run`, `skipped`, `failed`, `already_applied`, or `external` |
| `reason` | Skip/failure explanation, when present |
| `recruiter`, `msg_status` | Recruiter and message outcome |
| `url` | LinkedIn job link |

### Tracker import / repository CSVs

`reports/application_report.csv` is the dashboard import format. Its columns are `Date searched`, `Job title`, `Company`, `Location`, `Job URL`, `Posted date`, `Easy Apply`, `Decision`, `Application status`, `Applied date`, `Missed reason`, `Recruiter name`, `Recruiter public detail source`, `Message status`, `Message date`, `Message text or draft path`, and `Notes`.

`board.csv` is a companion export with `Job title`, `Company`, `Location`, `Easy Apply`, `Job URL`, `Date found`, `Status`, `Applied on`, `Recruiter name`, `Recruiter contact source`, `Outreach status`, `Follow-up date`, and `Notes`.

These files can contain personal job-search history and message text. Keep them private and review them before publishing or committing. The HTML/CSV reports are generated locally; `data/tracker.db` stores the detailed SQLite history.

## Scope and privacy

**Included:** local job tracking, CSV import/export, configured LinkedIn job search, ordered result processing, Easy Apply form filling, optional local answer generation, recruiter outreach after confirmed applications, and local reports.

**Not included:** LinkedIn credential storage, CAPTCHA/security-check bypass, guaranteed job relevance, guaranteed form compatibility, or unattended resolution of unknown required fields. LinkedIn can change its page structure; inspect failures and keep a human in the loop.

Private local files include `.session/`, `profile.yaml`, `profile.json`, `resume/`, `answers_cache.json`, `data/`, and generated reports. Keep the GitHub repository private if it contains actual application records. Do not commit credentials, resume contents, personal profile answers, or reports with personal job-search history.

## Troubleshooting

<details>
<summary><strong>Login or security check appears</strong></summary>

Complete it manually in the visible browser. The bot intentionally does not bypass LinkedIn security checks. If the saved session is expired, log in again.

</details>

<details>
<summary><strong>Easy Apply stops or a required field is unanswered</strong></summary>

Run the one-job diagnostic with `--flow`, inspect the reported field, and add an accurate value to `profile.yaml` if appropriate. Avoid guessing personal/legal answers. The dry-run closes the unfinished application without submitting.

</details>

<details>
<summary><strong>Ollama/model is unavailable</strong></summary>

Check `ai.provider`, `ai.url`, and `ai.model` in `config/bot_settings.yaml`. Start Ollama and install the configured model, or use `ai.provider: none` and add supported answers to the local profile.

</details>
