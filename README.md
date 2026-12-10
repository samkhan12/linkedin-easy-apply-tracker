# LinkedIn Easy Apply Job Tracker

A lightweight browser app for tracking reviewed LinkedIn job opportunities, applications, missed roles, and recruiter outreach.

## Clone and run

```powershell
git clone https://github.com/samkhan12/linkedin-easy-apply-tracker.git
cd linkedin-easy-apply-tracker
```

Open `index.html` in a current browser. No build tools or dependencies are required. The tracker stores entries in that browser's local storage and exports a CSV report.

## Search settings

- Target titles: QA Lead, QA Manager, Functional Lead, Senior QA, Senior QA Lead
- Date posted: Past Week
- Easy Apply: Required

## Files

- `app.js`, `index.html`, `styles.css`: runnable tracker
- `config/`: search settings and target titles
- `reports/application_report.csv`: report columns for applications, missed roles, and recruiter outreach
- `templates/`: recruiter message draft
- `.github/ISSUE_TEMPLATE/`: job card template
- `board.csv`: starter board data

The GitHub Project board linked to this repository has To review, Ready to apply, Applied, Follow-up, Closed, and Missed statuses.

## Auto-apply bot (`bot/`)

Runs in your own visible Chrome window via Playwright. Flow:

1. **Login once.** You log in by hand the first time; the session is kept in `.session/` (git-ignored).
2. **Search** every title in `config/job_titles.txt` with Past week + Easy Apply.
3. **Apply.** Fills each Easy Apply step from your profile, data extracted from your resume by AI, and AI answers for unknown questions (cached in `answers_cache.json` for review). Jobs with unanswerable required fields are skipped and logged as Missed with a reason.
4. **Message the recruiter** found under "Meet the hiring team", using `templates/auto_message.txt` (title, company, link).
5. **Report.** `reports/report_<run>.html` plus rows appended to `reports/application_report.csv` and `board.csv`. Use "Import bot report CSV" in `index.html` to view them in the tracker.

```powershell
# one time (Windows): installs Python packages + Chromium, reads your resume
powershell -ExecutionPolicy Bypass -File .\setup.ps1
# put your resume at resume\resume.pdf and your answers in profile.yaml (see bot\profile.example.yaml)
.\run.ps1 -DryRun -Max 3     # safe test: fills forms, submits and sends nothing
.\run.ps1                    # real run (log in to LinkedIn by hand the first time)
.\run.ps1 -Report            # rebuild the report from all history
```

Settings: `config/bot_settings.yaml` (limits, filters, delays). Defaults are conservative (20 applications per run, 30 per day, random delays).

## Free by default (no API key, no cost)

`ai.provider: none` (default in `config/bot_settings.yaml`): the bot uses `profile.yaml` plus built-in rules, and `setup` extracts email, phone, name, links and years of experience from your resume with regex. Questions it cannot answer are skipped and logged with a reason, so add those answers to `profile.yaml`.

For smarter answers at no cost, install [Ollama](https://ollama.com), run `ollama pull llama3.2`, and set `provider: ollama`. It runs on your own computer, with no key or billing. Small models can be wrong on unusual questions, so review `answers_cache.json`.

## Privacy and risks

- Never commit `.session/`, `profile.yaml`, `profile.json`, `resume/` or `answers_cache.json` (all git-ignored). Keep the repository private.
- LinkedIn's terms restrict automated activity and can lead to account restrictions. Use at your own risk; the bot does not bypass CAPTCHAs or security checks and pauses for you instead.
- Recruiter messages may be unavailable without Premium; the report then shows "Not available".
- Review the first dry-run results and `answers_cache.json` before a real run.
