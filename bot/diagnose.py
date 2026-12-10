"""Inspect Easy Apply on one LinkedIn job page.
Usage:  .\\.venv\\Scripts\\python.exe bot\\diagnose.py "https://www.linkedin.com/jobs/view/<id>/" [--flow|--submit]
Close any running bot window first (they share the same saved login)."""
import asyncio, re, sys
from pathlib import Path
from playwright.async_api import async_playwright
import linkedin as li
import ai
from apply import easy_apply, find_apply_button, find_easy_apply_modal, visible_action
from main import load_cfg

JS = """()=>[...document.querySelectorAll('button,a,[role=button]')].filter(e=>e.offsetParent).map(e=>({
  tag:e.tagName, aria:e.getAttribute('aria-label')||'', text:(e.innerText||'').trim().slice(0,50),
  href:(e.getAttribute('href')||'').slice(0,100), cls:String(e.className||'').slice(0,70)}))
  .filter(x=>/apply|easy/i.test(x.aria+' '+x.text+' '+x.href))"""


async def main(url, full_flow=False, submit=False):
    Path("data/debug").mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(".session", headless=False, viewport=None)
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await li.ensure_login(page)
        await page.goto(url, wait_until="domcontentloaded")
        await page.wait_for_timeout(6000)
        print("\nURL  :", page.url)
        print("TITLE:", await page.title())
        items = await page.evaluate(JS)
        print(f"\nApply-related elements found: {len(items)}")
        for i in items:
            print("  ", i)
        print("\nRole dialogs on page:", await page.locator("div[role='dialog']").count())
        print("Potential modal roots:", await page.locator(
            "div.jobs-easy-apply-modal, div[role='dialog'], div[class*='modal']").count())
        await page.screenshot(path="data/debug/diagnose.png")
        print("Screenshot: data/debug/diagnose.png")

        if full_flow or submit:
            match = re.search(r"/jobs/view/(\d+)", page.url)
            if not match:
                print("Full-flow dry run requires a LinkedIn job URL containing /jobs/view/<id>.")
                await ctx.close()
                return
            cfg = load_cfg()
            profile = ai.load_profile(cfg)
            if not profile.get("email") and not profile.get("first_name"):
                print("No profile found. Add your answers to profile.yaml before running the full-flow test.")
                await ctx.close()
                return
            title = re.sub(r"\s*\|\s*LinkedIn\s*$", "", await page.title())
            job = {"id": match.group(1), "title": title, "company": "", "url": page.url}
            if submit:
                print("\n--- Single-job Easy Apply submission (no recruiter messages) ---")
            else:
                print("\n--- Full Easy Apply dry run (will not submit or click Save) ---")
            status, reason = await easy_apply(
                page,
                job,
                profile,
                cfg,
                cfg["files"]["resume_path"],
                dry_run=not submit,
                debug_screenshots=False,
                follow_company=True,
            )
            print(f"Result: {status}" + (f" — {reason}" if reason else ""))
            print("Post-flow screenshot omitted to avoid recording form data.")
            await ctx.close()
            return

        print("\n--- Click test (dry: closes the form without submitting) ---")
        btn = await find_apply_button(page, timeout=5000)
        if btn is None:
            print("Bot could NOT find an Easy Apply button with its selectors.")
        else:
            print("Bot found a button:", (await btn.get_attribute("aria-label")) or (await btn.inner_text()))
            try:
                await btn.scroll_into_view_if_needed()
                await btn.click(timeout=5000)
                await page.wait_for_timeout(4000)
                print("Clicked. URL now:", page.url)
                modal = await find_easy_apply_modal(page, timeout=1000)
                print("Easy Apply form detected:", modal is not None)
                print("Role dialogs after click:", await page.locator("div[role='dialog']").count())
                await page.screenshot(path="data/debug/diagnose_after_click.png")
                print("Screenshot: data/debug/diagnose_after_click.png")
                if modal is not None:
                    before = await modal.inner_text()
                    next_button, enabled = await visible_action(
                        modal.locator("button[aria-label*='Continue to next step'], button:has-text('Next')"))
                    if next_button is None:
                        print("Next button not found inside the Easy Apply form.")
                    elif not enabled:
                        print("Next button is visible but disabled.")
                    else:
                        await next_button.click(timeout=5000)
                        await page.wait_for_timeout(1500)
                        after = await modal.inner_text()
                        before_page = re.search(r"\b(\d+\s*/\s*\d+)\s+pages?\b", before, re.I)
                        after_page = re.search(r"\b(\d+\s*/\s*\d+)\s+pages?\b", after, re.I)
                        advanced = (
                            before_page.group(1) != after_page.group(1)
                            if before_page and after_page else before != after
                        )
                        print("Next click advanced the form:", advanced)
                    await page.screenshot(path="data/debug/diagnose_after_next.png")
                    print("Screenshot: data/debug/diagnose_after_next.png")
                await page.keyboard.press("Escape")  # close without submitting anything
            except Exception as e:
                print("Click FAILED:", str(e)[:300])
        await page.wait_for_timeout(1500)
        await ctx.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit('Give a job URL: python bot\\diagnose.py "https://www.linkedin.com/jobs/view/<id>/" [--flow|--submit]')
    asyncio.run(main(
        sys.argv[1],
        full_flow="--flow" in sys.argv[2:],
        submit="--submit" in sys.argv[2:],
    ))
