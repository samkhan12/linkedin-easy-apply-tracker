"""LinkedIn browser helpers: one-time login (persistent session), job search, job page."""
import re, urllib.parse
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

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
    if s.get("location_geo_id"):
        q["geoId"] = s["location_geo_id"]
    if s.get("easy_apply_only", True):
        q["f_AL"] = "true"
    if s.get("date_posted") in DATE_MAP:
        q["f_TPR"] = DATE_MAP[s["date_posted"]]
    return "https://www.linkedin.com/jobs/search/?" + urllib.parse.urlencode(q)


async def extract_search_cards(page):
    return await page.evaluate("""()=>{
      const list=document.querySelector('[data-testid="lazy-column"], .jobs-search-results-list, ul.scaffold-layout__list-container, .scaffold-layout__list');
      const root=list||document;
      const nodes=[...root.querySelectorAll('[role="button"], [componentkey^="job-card-component-ref-"], [data-occludable-job-id], .job-card-container[data-job-id], a[href*="/jobs/view/"]')];
      const unique=new Map();
      nodes.forEach((element, order)=>{
        const card=element.matches('[role="button"]')?element:
          (element.closest('[role="button"]')||element.closest('li, .job-card-container, [data-occludable-job-id], [data-job-id]')||element);
        const component=card.querySelector('[componentkey^="job-card-component-ref-"]')||
          (card.matches('[componentkey^="job-card-component-ref-"]')?card:null);
        const componentMatch=component?.getAttribute('componentkey')?.match(/job-card-component-ref-(\\d+)/);
        const link=card.matches('a[href*="/jobs/view/"]')?card:card.querySelector('a[href*="/jobs/view/"]');
        const href=link?.getAttribute('href')||'';
        const match=href.match(/\\/jobs\\/view\\/(\\d+)/);
        const id=componentMatch?.[1]||card.getAttribute('data-occludable-job-id')||card.getAttribute('data-job-id')||match?.[1];
        if(!id||unique.has(id)) return;
        const text=(card.innerText||'').trim();
        const lines=text.split('\\n').map(s=>s.trim()).filter(Boolean);
        if(lines[0]?.startsWith('Selected,')) lines.shift();
        if(/\\(Verified job\\)$/.test(lines[0]||'')) lines.shift();
        const name=(lines[0]||'').trim();
        const companyIndex=lines[1]===name?2:1;
        const company=(lines[companyIndex]||'').trim();
        if(!name) return;
        unique.set(id,{id,title:name,company,applied:/\\bApplied\\b/i.test(text),top:card.getBoundingClientRect().top,order});
      });
      return [...unique.values()]
        .sort((a,b)=>a.top-b.top||a.order-b.order)
        .map(({top,order,...job})=>job);
    }""")


async def search_cards(page, cfg, kw, page_idx):
    await page.goto(build_url(cfg, kw, page_idx * 25), wait_until="domcontentloaded")
    if not await check_checkpoint(page):
        raise RuntimeError("LinkedIn security check was not completed")
    card_selector = '[data-testid="lazy-column"] [role="button"], [data-occludable-job-id], .job-card-container[data-job-id], a[href*="/jobs/view/"]'
    try:
        await page.wait_for_selector(card_selector, timeout=15000)
    except PlaywrightTimeoutError:
        if not await is_logged_in(page):
            raise RuntimeError("LinkedIn session expired or login page shown while searching")
        state = await page.evaluate("""()=>({
          title:document.title,
          url:location.href,
          noResults:/no jobs found|no results|try adjusting your search/i.test(document.body?.innerText||''),
          cardCount:document.querySelectorAll('[data-testid="lazy-column"] [role="button"], [data-occludable-job-id], .job-card-container[data-job-id], a[href*="/jobs/view/"]').length
        })""")
        if state["noResults"]:
            return []
        raise RuntimeError(
            f"Could not detect job cards on search page for {kw!r}; "
            f"title={state['title']!r}, url={state['url']!r}"
        )
    for _ in range(6):  # load and reveal the result cards in the left job list
        await page.evaluate("""()=>{const root=document.querySelector('[data-testid="lazy-column"]')||document;
                               const e=root.querySelectorAll('[role="button"], [data-occludable-job-id], .job-card-container[data-job-id], a[href*="/jobs/view/"]');
                               if(e.length) e[e.length-1].scrollIntoView();}""")
        await page.wait_for_timeout(700)
    cards = await extract_search_cards(page)
    if cards:
        return cards
    state = await page.evaluate("""() => /no jobs found|no results|try adjusting your search/i.test(document.body?.innerText||'')""")
    if state:
        return []
    raise RuntimeError(f"Search results loaded for {kw!r}, but no ordered job cards could be extracted")


async def open_search_result(page, job):
    job_id = str(job["id"])
    component = page.locator(f'[componentkey="job-card-component-ref-{job_id}"]')
    if await component.count():
        card = component.locator("xpath=ancestor::*[@role='button'][1]")
    else:
        cards = page.locator(
            f'[data-occludable-job-id="{job_id}"], '
            f'.job-card-container[data-job-id="{job_id}"]'
        )
        card = None
        for i in range(await cards.count()):
            candidate = cards.nth(i)
            if await candidate.is_visible():
                card = candidate
                break
    if card is None:
        raise RuntimeError(f"Search result {job_id} is no longer present in the left job list")
    if not await card.count() or not await card.first.is_visible():
        raise RuntimeError(f"Search result {job_id} is no longer visible in the left job list")
    card = card.first

    await card.scroll_into_view_if_needed()
    if re.search(r"\bApplied\b", await card.inner_text(), re.I):
        return True

    current_id = await page.evaluate(
        "() => new URL(location.href).searchParams.get('currentJobId')"
    )
    if current_id != job_id:
        if await card.get_attribute("role") == "button":
            await card.click(timeout=5000)
        else:
            title = card.locator(
                ".job-card-list__title, .artdeco-entity-lockup__title, a[href*='/jobs/view/']"
            ).first
            if await title.count():
                await title.click(timeout=5000)
            else:
                await card.click(timeout=5000)
        await page.wait_for_function(
            "(id) => new URL(location.href).searchParams.get('currentJobId') === id",
            arg=job_id,
            timeout=10000,
        )

    job["url"] = page.url
    return False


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
