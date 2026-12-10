# LinkedIn Easy Apply Job Tracker

A small, browser-based tracker for a human-reviewed LinkedIn job search. Open `index.html` in a current browser; no build tools or dependencies are required. The app stores tracker entries in that browser's local storage and exports a CSV report.

## Search settings

- Target titles: QA Lead, QA Manager, Functional Lead, Senior QA, Senior QA Lead
- Date posted: Past week
- Easy Apply: Required

## Use

1. Search LinkedIn directly using the filters above.
2. Add roles you review to the tracker. Record applications, missed roles and reasons, recruiter contact source, and message status.
3. Apply on LinkedIn and send any recruiter message yourself after reviewing it.
4. Select **Export report CSV** for a report of all tracked roles.

This app does not log in to LinkedIn, store credentials, scrape profiles, submit applications, send messages, or disguise automated activity. Data stays in local storage for the current browser profile. Export a backup before clearing browser data.

## GitHub project setup

Create a private GitHub repository, add these files, and create a Project board with `To review`, `Ready to apply`, `Applied`, `Follow-up`, `Closed`, and `Missed` statuses. The workspace copy is initialized as a local Git repository but has not been pushed to GitHub because no GitHub connection is available in this chat.
