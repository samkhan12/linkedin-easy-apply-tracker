"""Shows what the bot can see on one LinkedIn job page (apply buttons, dialogs).
Usage:  .\\.venv\\Scripts\\python.exe bot\\diagnose.py "https://www.linkedin.com/jobs/view/<id>/"
Close any running bot window first (they share the same saved login)."""
import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright
import linkedin as li
from apply import find_apply_button

JS = """()=>[...document.querySelectorAll('button,a,[role=button]')].filter(e=>e.offsetParent).map(e=>({
  tag:e.tagName, aria:e.getAttribute('aria-label')||'', text:(e.innerText||'').trim().slice(0,50),
  href:(e.getAttribute('href')||'').slice(0,100), cls:String(e.className||'').slice(0,70)}))
  .filter(x=>/apply|easy/i.test(x.aria+' '+x.text+' '+x.href))"""


async def main(url):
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
        print("\nDialogs on page:", await page.locator("div[role='dialog']").count())
        await page.screenshot(path="data/debug/diagnose.png")
        print("Screenshot: data/debug/diagnose.png")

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
                print("Dialogs after click:", await page.locator("div[role='dialog']").count())
                await page.screenshot(path="data/debug/diagnose_after_click.png")
                print("Screenshot: data/debug/diagnose_after_click.png")
                await page.keyboard.press("Escape")  # close without submitting anything
            except Exception as e:
                print("Click FAILED:", str(e)[:300])
        await page.wait_for_timeout(1500)
        await ctx.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit('Give a job URL: python bot\\diagnose.py "https://www.linkedin.com/jobs/view/<id>/"')
    asyncio.run(main(sys.argv[1]))
