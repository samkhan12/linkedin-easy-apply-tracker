"""LinkedIn browser helpers: one-time login (persistent session), job search, job page."""
import re, urllib.parse

DATE_MAP = {"past_24h": "r86400", "past_week": "r604800", "past_month": "r2592000"}


async def is_logged_in(page):
    """Logged in = not on a login/checkpoint page AND LinkedIn's session cookie (li_at) exists."""
    if any(x in page.url for x in ("/login", "authwall", "checkpoint", "/uas/", "signup")):
        return False
    try:
        cookies = await page.context.cookies("https://www.linkedin.com")
        if any(c["name"] == "li_at" for c in cookies):
            return True
    except Exception:
        pass
    return await page.locator("#global-nav, nav.global-nav, header.global-nav, [data-test-global-nav-link]").count() > 0


async def wait_for_human(page, what, timeout_s=300):
    print(f"\n>>> {what} -- complete it in the browser window (waiting up to {timeout_s//60} min)...")
    for _ in range(timeout_s // 2):
        await page.wait_for_timeout(2000)
        if await is_logged_in(page):
            return True
    return False


async def ensure_login(page):
    """Login happens once by hand; the session is stored in .session/ and reused."""
    await page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
    await page.wait_for_timeout(2500)
    if await is_logged_in(page):
        print("Logged in (saved session).")
        return
    if not await wait_for_human(page, "Log in to LinkedIn (one-time)"):
        raise SystemExit("Login not completed in time.")
    print("Login saved for future runs.")


async def check_checkpoint(page):
    """If LinkedIn shows a security check, pause for the human. We never try to bypass it."""
    if any(x in page.url for x in ("checkpoint", "challenge", "authwall")):
        return await wait_for_human(page, "LinkedIn security check detected")
    return True


def build_url(cfg, kw, start):
    s = cfg["search"]
    q = {"keywords": kw, "sortBy": "DD", "start": start}
    if s.get("location"):
        q["location"] = s["location"]
    if s.get("easy_apply_only", True):
        q["f_AL"] = "true"
    if s.get("date_posted") in DATE_MAP:
        q["f_TPR"] = DATE_MAP[s["date_posted"]]
    return "https://www.linkedin.com/jobs/search/?" + urllib.parse.urlencode(q)


async def search_cards(page, cfg, kw, page_idx):
    await page.goto(build_url(cfg, kw, page_idx * 25), wait_until="domcontentloaded")
    await check_checkpoint(page)
    try:
        await page.wait_for_selector("[data-occludable-job-id]", timeout=15000)
    except Exception:
        return []
    for _ in range(6):  # trigger lazy loading of the 25 cards
        await page.evaluate("""()=>{const e=document.querySelectorAll('[data-occludable-job-id]');
                               if(e.length) e[e.length-1].scrollIntoView();}""")
        await page.wait_for_timeout(700)
    return await page.evaluate("""()=>[...document.querySelectorAll('[data-occludable-job-id]')].map(e=>{
        const t=(e.innerText||'').split('\\n').map(s=>s.trim()).filter(Boolean);
        return {id:e.getAttribute('data-occludable-job-id'), title:t[0]||'', applied:/\\bApplied\\b/.test(e.innerText||'')}})""")


def title_ok(title, cfg):
    t = title.lower()
    s = cfg["search"]
    return any(w in t for w in s["title_include_any"]) and not any(w in t for w in s["title_exclude"])


async def open_job(page, job):
    job["url"] = f"https://www.linkedin.com/jobs/view/{job['id']}/"
    await page.goto(job["url"], wait_until="domcontentloaded")
    await check_checkpoint(page)
    await page.wait_for_timeout(2500)
    t = re.sub(r"^\(\d+\)\s*", "", await page.title())
    parts = [x.strip() for x in t.split("|")]
    if parts and parts[0]:
        job["title"] = parts[0]
    if len(parts) >= 3:
        job["company"] = parts[1]
