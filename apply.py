"""Easy Apply engine: fills each step of the modal from profile/rules/AI, then submits."""
import asyncio, random, re
import ai


async def pause(cfg, kind="delay_between_actions"):
    lo, hi = cfg["limits"][kind]
    await asyncio.sleep(random.uniform(lo, hi))


def clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def _val(v):
    return None if v in (None, "") else str(v)


def yn(v):
    return "Yes" if v in (True, "yes", "Yes", "true", "True", 1) else "No"


def rule_answer(label, p):
    """Deterministic answers from the profile. Returns None when no rule applies."""
    l = label.lower()
    has = lambda *w: any(x in l for x in w)
    g = p.get
    if has("first name"): return _val(g("first_name"))
    if has("last name", "surname", "family name"): return _val(g("last_name"))
    if has("full name") or l.strip() in ("name", "name*"): return _val(g("full_name"))
    if has("email"): return _val(g("email"))
    if has("country code"): return _val(g("phone_country_code"))
    if has("phone", "mobile"): return _val(g("phone"))
    if has("linkedin"): return _val(g("linkedin_url"))
    if has("github"): return _val(g("github_url"))
    if has("website", "portfolio", "personal site"): return _val(g("website_url"))
    if has("zip", "postal"): return _val(g("zip"))
    if has("city"): return _val(g("city"))
    if has("salary", "ctc", "compensation"):
        return _val(g("expected_salary")) if has("expect", "desired") else _val(g("current_salary") or g("expected_salary"))
    if has("notice"): return _val(g("notice_period_days"))
    if has("year") and has("experience"):
        for skill, y in (g("skills_years") or {}).items():
            if skill.lower() in l:
                return _val(y)
        return _val(g("total_years_experience"))
    if has("sponsor"): return yn(g("requires_sponsorship", False))
    if has("authorized", "authorised", "legally", "eligible to work", "right to work"): return yn(g("work_authorized", True))
    if has("relocate"): return yn(g("willing_to_relocate", False))
    if has("remote", "hybrid", "on-site", "onsite"): return "Yes" if g("open_to_remote", True) else "No"
    if has("shift"): return yn(g("flexible_shifts", True))
    if has("bachelor"): return "Yes"
    if has("gender", "race", "ethnic", "veteran", "disability", "pronoun"): return "__decline__"
    if has("current title", "job title", "headline"): return _val(g("current_title"))
    if has("current company", "current employer"): return _val(g("current_company"))
    return None


def pick_index(options, ans):
    if ans is None or not options:
        return None
    if ans == "__decline__":  # EEO questions: choose "prefer not to say" style option if present
        for i, o in enumerate(options):
            if any(k in o.lower() for k in ("decline", "prefer not", "do not wish", "not to say", "don't wish", "not want")):
                return i
        return None
    a = ans.lower().strip()
    norm = [o.lower().strip() for o in options]
    if a in norm:
        return norm.index(a)
    for i, o in enumerate(norm):
        if o and (a in o or o in a):
            return i
    return None


def numeric(s):
    m = re.search(r"\d+(?:\.\d+)?", str(s))
    return m.group(0) if m else None


def decide(label, options, profile, job, use_ai=True):
    ans = rule_answer(label, profile)
    if options:
        if pick_index(options, ans) is None:
            ans = ai.answer(profile, label, options, job) if use_ai else None
    elif ans == "__decline__":
        ans = None
    elif ans is None and use_ai:
        ans = ai.answer(profile, label, None, job)
    return ans


async def label_of(el):
    return clean(await el.evaluate("""el=>{let t='';const id=el.id;
        if(id){const l=document.querySelector('label[for="'+CSS.escape(id)+'"]'); if(l) t=l.innerText;}
        if(!t) t=el.getAttribute('aria-label')||'';
        if(!t){const c=el.closest('[data-test-form-element],.fb-dash-form-element,.jobs-easy-apply-form-element'); if(c) t=c.innerText;}
        return t;}"""))


async def fill_modal(page, modal, profile, job, resume_path, use_ai=True):
    """Fill everything visible in the current step. Returns labels we could not answer."""
    missing = []

    # resume upload (only when no resume is already selected)
    files = modal.locator("input[type=file]")
    if await files.count() and await modal.locator("[class*='document-upload'][class*='selected']").count() == 0:
        try:
            await files.first.set_input_files(resume_path)
        except Exception:
            pass

    # radio groups
    for fs in await modal.locator("fieldset").all():
        radios = fs.locator("input[type=radio]")
        n = await radios.count()
        if n == 0 or await fs.locator("input[type=radio]:checked").count():
            continue
        label = clean(await fs.locator("legend").first.inner_text()) if await fs.locator("legend").count() else clean(await fs.inner_text())
        opts, ids = [], []
        for i in range(n):
            rid = await radios.nth(i).get_attribute("id")
            lab = modal.locator(f"label[for='{rid}']")
            opts.append(clean(await lab.first.inner_text()) if await lab.count() else "")
            ids.append(rid)
        idx = pick_index(opts, decide(label, opts, profile, job, use_ai))
        if idx is None:
            missing.append(label)
        else:
            await modal.locator(f"label[for='{ids[idx]}']").first.click()

    # dropdowns
    for sel in await modal.locator("select").all():
        cur = (await sel.input_value() or "").strip().lower()
        if cur and not cur.startswith("select"):
            continue
        label = await label_of(sel)
        opts = [clean(o) for o in await sel.locator("option").all_inner_texts()]
        opts = [o for o in opts if o and not o.lower().startswith("select")]
        idx = pick_index(opts, decide(label, opts, profile, job, use_ai))
        if idx is None:
            missing.append(label)
        else:
            await sel.select_option(label=opts[idx])

    # text, number, textarea
    sel_txt = ("input:not([type=radio]):not([type=checkbox]):not([type=file]):not([type=hidden])"
               ":not([type=submit]):not([type=button]):not([type=date]), textarea")
    for el in await modal.locator(sel_txt).all():
        if not await el.is_visible() or (await el.input_value()).strip():
            continue
        label = await label_of(el)
        ans = decide(label, None, profile, job, use_ai)
        if ans is None:
            missing.append(label)
            continue
        if (await el.get_attribute("type")) == "number" or re.search(r"how many|years", label.lower()):
            ans = numeric(ans) or ans
        await el.fill(str(ans))
        if await el.get_attribute("aria-autocomplete") or (await el.get_attribute("role")) == "combobox":
            await page.wait_for_timeout(1200)
            await page.keyboard.press("ArrowDown")
            await page.keyboard.press("Enter")

    # consent checkboxes only (never "follow company")
    for cb in await modal.locator("input[type=checkbox]").all():
        label = (await label_of(cb)).lower()
        if re.search(r"agree|terms|acknowledge|certify|confirm", label) and not await cb.is_checked():
            await cb.check(force=True)
    return missing


async def step_errors(modal):
    errs = modal.locator(".artdeco-inline-feedback--error, [data-test-form-element-error-messages]")
    out = []
    for e in await errs.all():
        t = clean(await e.inner_text())
        if t:
            out.append(t)
    return out


async def discard(page):
    try:
        await page.locator("button[aria-label='Dismiss']").first.click(timeout=3000)
        await page.wait_for_timeout(600)
        await page.locator("button:has-text('Discard')").first.click(timeout=3000)
    except Exception:
        await page.keyboard.press("Escape")


APPLY_SEL = ("button.jobs-apply-button, a.jobs-apply-button, button[aria-label*='Easy Apply' i], "
             "a[aria-label*='Easy Apply' i], [role='button'][aria-label*='Easy Apply' i]")


async def find_apply_button(page, timeout=9000):
    loc = page.locator(APPLY_SEL)
    try:
        await loc.first.wait_for(state="visible", timeout=timeout)
        return loc.first
    except Exception:
        pass
    alt = page.get_by_role("button", name=re.compile(r"easy apply", re.I)).or_(
        page.get_by_role("link", name=re.compile(r"easy apply", re.I)))
    return alt.first if await alt.count() else None


async def debug_snapshot(page, job, tag):
    """Save a screenshot and list visible buttons, so selectors can be fixed from real output."""
    from pathlib import Path
    Path("data/debug").mkdir(parents=True, exist_ok=True)
    f = f"data/debug/{job['id']}_{tag}.png"
    try:
        await page.screenshot(path=f)
    except Exception:
        f = "(screenshot failed)"
    try:
        labels = await page.eval_on_selector_all(
            "button, a[role=button], a[aria-label]",
            "els=>els.filter(e=>e.offsetParent).map(e=>(e.getAttribute('aria-label')||e.innerText||'').trim().slice(0,60)).filter(Boolean).slice(0,30)")
    except Exception:
        labels = []
    print(f"   [debug] screenshot: {f}\n   [debug] visible buttons: {labels}")


async def easy_apply(page, job, profile, cfg, resume_path, dry_run=False):
    """Returns (status, reason). status: applied | dry_run | skipped | failed | already_applied | external."""
    btn = await find_apply_button(page)
    if btn is None:
        if await page.locator("text=/^\\s*Applied\\s*$/, text=/See application status/i").count():
            return "already_applied", "LinkedIn shows this job as applied"
        await debug_snapshot(page, job, "no-easy-apply")
        return "external", "No Easy Apply button found on the job page"

    await btn.scroll_into_view_if_needed()
    await btn.click()
    await pause(cfg)
    try:
        await page.wait_for_selector("div.jobs-easy-apply-modal, div[role='dialog']", timeout=8000)
        modal = page.locator("div.jobs-easy-apply-modal, div[role='dialog']").first
    except Exception:
        if "/apply" in page.url:  # full-page apply flow instead of a pop-up
            modal = page.locator("main, body").first
        else:
            await debug_snapshot(page, job, "no-dialog")
            return "failed", "Easy Apply dialog did not open"

    for _ in range(cfg["limits"]["max_form_steps"]):
        missing = await fill_modal(page, modal, profile, job, resume_path)
        await pause(cfg)

        submit = modal.locator("button[aria-label*='Submit application'], button:has-text('Submit application')").first
        review = modal.locator("button[aria-label*='Review your application'], button:has-text('Review')").first
        nxt = modal.locator("button[aria-label*='Continue to next step'], button:has-text('Next')").first

        if await submit.count():
            # untick "follow company" if present
            fc = modal.locator("label[for*='follow-company-checkbox']")
            if await fc.count() and await modal.locator("input[id*='follow-company-checkbox']:checked").count():
                await fc.first.click()
            if dry_run:
                await discard(page)
                return "dry_run", "Reached submit step; not submitted (dry run)"
            await submit.click()
            try:
                await page.wait_for_selector("text=/application (was )?sent|Application submitted/i", timeout=10000)
            except Exception:
                return "failed", "Submit clicked but no confirmation seen"
            try:
                await page.locator("button[aria-label='Dismiss']").first.click(timeout=3000)
            except Exception:
                pass
            return "applied", ""

        go = review if await review.count() else nxt
        if not await go.count():
            await discard(page)
            return "failed", "No Next/Review/Submit button found"
        await go.click()
        await pause(cfg)

        errs = await step_errors(modal)
        if errs:  # one retry with AI-forced answers, then give up cleanly
            await fill_modal(page, modal, profile, job, resume_path, use_ai=True)
            await pause(cfg)
            if await step_errors(modal):
                reason = "Unanswerable required field: " + "; ".join(missing or errs)[:200]
                await discard(page)
                return "skipped", reason
    await discard(page)
    return "failed", "Too many form steps"
