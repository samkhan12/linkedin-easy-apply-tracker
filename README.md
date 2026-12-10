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

## Manual workflow and privacy

Search LinkedIn, submit applications, and send recruiter messages yourself. This app does not log in to LinkedIn, store credentials, scrape profiles, submit applications, send messages, or disguise automated activity. Keep the repository private and never add passwords or session cookies.
