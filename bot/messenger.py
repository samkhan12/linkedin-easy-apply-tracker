"""After applying: 'Meet the hiring team' -> message the recruiter with job details."""
import re
from apply import pause, clean


def build_message(cfg, job, profile, recruiter):
    first = (recruiter or "there").split()[0] if recruiter else "there"
    return cfg["message"]["template"].format(
        recruiter_first=first, title=job.get("title", ""), company=job.get("company", ""),
        link=job.get("url", ""), years=int(float(profile.get("total_years_experience") or 0)) or "several",
        my_name=profile.get("full_name", "")).strip()


async def message_recruiter(page, job, profile, cfg, dry_run=False):
    """Returns (recruiter_name, msg_status, msg_text). msg_status: sent | draft | no_hiring_team | blocked_premium | failed."""
    head = page.get_by_text("Meet the hiring team", exact=False).first
    if not await page.get_by_text("Meet the hiring team", exact=False).count():
        return "", "no_hiring_team", ""
    await head.scroll_into_view_if_needed()
    section = head.locator("xpath=ancestor::section[1]")
    if not await section.count():
        section = head.locator("xpath=ancestor::div[3]")

    recruiter = ""
    link = section.locator("a[href*='/in/']").first
    if await link.count():
        recruiter = clean((await link.inner_text()).split("\n")[0])
        recruiter = re.sub(r"\s*(•|·).*$", "", recruiter)

    text = build_message(cfg, job, profile, recruiter)
    btn = section.locator("button:has-text('Message'), a:has-text('Message')").first
    if not await btn.count():
        return recruiter, "blocked_premium", text  # only Connect / InMail offered

    await btn.click()
    await pause(cfg)
    box = page.locator(".msg-form__contenteditable, div[role='textbox'][contenteditable='true']").first
    try:
        await box.wait_for(timeout=7000)
    except Exception:
        why = "blocked_premium" if await page.locator("text=/premium|inmail/i").count() else "failed"
        return recruiter, why, text

    await box.click()
    await box.fill(text)
    await pause(cfg)
    if dry_run:
        await _close(page)
        return recruiter, "draft", text

    send = page.locator("button.msg-form__send-button, button[type=submit]:has-text('Send')").first
    try:
        await send.click(timeout=5000)
        await pause(cfg)
        status = "sent"
    except Exception:
        status = "failed"
    await _close(page)
    return recruiter, status, text


async def _close(page):
    try:
        await page.locator("button[class*='msg-overlay-bubble-header__control--close'], "
                           "button:has-text('Close your conversation')").first.click(timeout=2500)
    except Exception:
        pass
