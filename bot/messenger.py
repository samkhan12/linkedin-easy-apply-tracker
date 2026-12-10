"""After applying, message the recruiter shown under "Meet the hiring team"."""
import re
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from apply import pause, clean


PREMIUM_PROMPT = re.compile(r"Hear back more often with Premium", re.I)


def build_message(cfg, job, profile, recruiter):
    first = (recruiter or "there").split()[0] if recruiter else "there"
    return cfg["message"]["template"].format(
        recruiter_first=first,
        title=job.get("title", ""),
        company=job.get("company", ""),
        link=job.get("url", ""),
        years=int(float(profile.get("total_years_experience") or 0)) or "several",
        my_name=profile.get("full_name", ""),
    ).strip()


async def hiring_team_section(page):
    heading = page.get_by_text("Meet the hiring team", exact=True).first
    if not await heading.count() or not await heading.is_visible():
        return None, None
    await heading.scroll_into_view_if_needed()

    section = heading
    for _ in range(12):
        section = section.locator("xpath=..")
        if await section.count() == 0:
            break
        controls = section.locator("button, [role='button'], a")
        for i in range(await controls.count()):
            control = controls.nth(i)
            if not await control.is_visible():
                continue
            label = clean(
                await control.get_attribute("aria-label")
                or await control.get_attribute("title")
                or await control.inner_text()
            )
            if label.casefold() == "message":
                return section, control
    return None, None


async def close_premium_prompt(page):
    prompt = page.get_by_text(PREMIUM_PROMPT).first
    if not await prompt.count() or not await prompt.is_visible():
        return False

    modal = prompt.locator("xpath=ancestor::*[@role='dialog'][1]")
    if not await modal.count():
        modal = prompt.locator("xpath=ancestor::div[contains(@class,'artdeco-modal')][1]")
    scope = modal if await modal.count() else page
    close_buttons = scope.locator(
        "button[aria-label*='close' i], button[aria-label*='dismiss' i], "
        "button.artdeco-modal__dismiss, button[data-test-modal-close-btn]"
    )
    close = None
    for i in range(await close_buttons.count()):
        candidate = close_buttons.nth(i)
        if await candidate.is_visible() and await candidate.is_enabled():
            close = candidate
            break
    if close is None:
        raise RuntimeError("Premium upsell appeared, but its close button was not found")

    await close.click(timeout=5000)
    await prompt.wait_for(state="hidden", timeout=5000)
    return True


async def message_recruiter(page, job, profile, cfg, dry_run=False):
    """Returns (recruiter_name, msg_status, msg_text)."""
    section, button = await hiring_team_section(page)
    if section is None:
        return "", "no_hiring_team", ""

    recruiter = ""
    link = section.locator("a[href*='/in/']").first
    if await link.count():
        recruiter = clean((await link.inner_text()).split("\n")[0])
        recruiter = re.sub(r"\s*(•|·).*$", "", recruiter)

    text = build_message(cfg, job, profile, recruiter)
    if button is None:
        return recruiter, "no_hiring_team", text

    await button.scroll_into_view_if_needed()
    await button.click(timeout=5000)
    await pause(cfg)
    if await close_premium_prompt(page):
        return recruiter, "blocked_premium", text

    box = page.locator(
        ".msg-form__contenteditable, div[role='textbox'][contenteditable='true']"
    ).first
    try:
        await box.wait_for(state="visible", timeout=7000)
    except PlaywrightTimeoutError:
        if await close_premium_prompt(page):
            return recruiter, "blocked_premium", text
        return recruiter, "failed", text

    await box.fill(text)
    await pause(cfg)
    if dry_run:
        await page.keyboard.press("Escape")
        return recruiter, "draft", text

    send = page.get_by_role("button", name=re.compile(r"^\s*Send\s*$", re.I))
    if await send.count() == 0:
        send = page.locator("button.msg-form__send-button").first
    await send.click(timeout=5000)
    await pause(cfg)
    return recruiter, "sent", text
