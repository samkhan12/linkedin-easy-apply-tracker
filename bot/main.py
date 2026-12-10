"""LinkedIn Easy Apply bot.
  python bot/main.py setup            # AI reads resume -> profile.json (review it!)
  python bot/main.py run [--dry-run]  # login once, search, apply, message recruiters, report
  python bot/main.py report [--all]   # rebuild report for the latest run (or everything)
"""
import argparse, asyncio, datetime as dt, random, yaml
from playwright.async_api import Error as PlaywrightError, async_playwright
import ai, linkedin as li
from apply import discard, easy_apply, pause
from messenger import message_recruiter
from tracker import Tracker, write_report, print_summary, export_repo_csv


def load_cfg():
    """Run from the repo root. Titles come from config/job_titles.txt (shared with the tracker)."""
    cfg = yaml.safe_load(open("config/bot_settings.yaml"))
    ai.configure(cfg)
    cfg["search"]["keywords"] = [l.strip() for l in open("config/job_titles.txt", encoding="utf-8") if l.strip()]
    cfg["message"]["template"] = open(cfg["message"]["template_path"], encoding="utf-8").read()
    return cfg


def make_report(db, run_id):
    rows = db.rows(None if run_id == "all" else run_id)
    s, base = write_report(rows, run_id)
    print_summary(s, base)
    if run_id != "all":
        export_repo_csv(rows)
        print(" Appended to reports/application_report.csv and board.csv (import into index.html)\n")


def application_limit_reached(attempted, limit):
    return limit is not None and attempted >= limit


async def maximize_browser_window(context, page):
    session = await context.new_cdp_session(page)
    window = await session.send("Browser.getWindowForTarget")
    await session.send(
        "Browser.setWindowBounds",
        {"windowId": window["windowId"], "bounds": {"windowState": "maximized"}},
    )
    await session.detach()


async def run(cfg, dry_run, max_apps, unlimited=False):
    profile = ai.load_profile(cfg)
    if not profile.get("email") and not profile.get("first_name"):
        raise SystemExit("No profile found. Run `python bot/main.py setup` or fill profile.yaml first.")
    db, run_id = Tracker(), dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    lim, applied, attempted = cfg["limits"], 0, 0
    max_apps = None if unlimited else (max_apps or lim["max_applications_per_run"])
    resume = cfg["files"]["resume_path"]

    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(
            ".session", headless=False, viewport=None, args=["--start-maximized"])
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await li.ensure_login(page)
        await maximize_browser_window(ctx, page)
        try:
            for kw in cfg["search"]["keywords"]:
                pg = 0
                page_limit = cfg["search"].get("max_pages_per_keyword", 0) or 0
                seen_keyword_ids = set()
                while page_limit <= 0 or pg < page_limit:
                    print(f"\n[{kw}] page {pg + 1}")
                    try:
                        cards = await li.search_cards(page, cfg, kw, pg)
                    except PlaywrightError:
                        if page.is_closed():
                            print("   Browser page closed; stopping search safely.")
                            return
                        raise
                    if not cards:
                        print("   no jobs found on this page")
                        break
                    print(f"   {len(cards)} jobs on page")
                    page_ids = {str(card["id"]) for card in cards}
                    if pg and not page_ids.difference(seen_keyword_ids):
                        print("   no new jobs on this page; stopping pagination")
                        break
                    seen_keyword_ids.update(page_ids)
                    for position, c in enumerate(cards, start=1):
                        print(f" - Result {position}/{len(cards)}: {c['title']}")
                        if application_limit_reached(attempted, max_apps) or (
                            not dry_run and db.applied_today() >= lim["max_applications_per_day"]
                        ):
                            print("Limit reached, stopping.")
                            return
                        job = {"id": c["id"], "title": c["title"], "company": c.get("company", ""), "keyword": kw,
                               "url": f"https://www.linkedin.com/jobs/view/{c['id']}/"}
                        if db.seen_in_run(run_id, job["id"]) or db.already_done(job["id"]):
                            continue
                        if c["applied"]:
                            db.log(run_id, job, "already_applied", "Marked Applied in search results")
                            continue
                        if not li.title_ok(c["title"], cfg):
                            db.log(run_id, job, "skipped", "Title did not match filters")
                            print(f" - skipped (title): {c['title']}")
                            continue

                        try:
                            if await li.open_search_result(page, job):
                                db.log(run_id, job, "already_applied", "Marked Applied in the visible search result")
                                print("   -> already_applied (visible Applied status)")
                                continue
                        except Exception as e:
                            db.log(run_id, job, "failed", f"Could not select search result: {type(e).__name__}: {str(e)[:120]}")
                            print(f"   -> failed to select result: {type(e).__name__}")
                            continue
                        attempted += 1
                        print(f" - {job['title']} @ {job['company']}")
                        print("   Opening Easy Apply...")
                        try:
                            status, reason = await easy_apply(page, job, profile, cfg, resume, dry_run)
                        except Exception as e:
                            status, reason = "failed", f"{type(e).__name__}: {str(e)[:150]}"
                            if page.is_closed():
                                print("   Browser page closed during Easy Apply; leaving form status as failed.")
                            else:
                                try:
                                    await discard(page)
                                except PlaywrightError as cleanup_error:
                                    print(f"   Could not close the failed form: {type(cleanup_error).__name__}")
                        rid = db.log(run_id, job, status, reason)
                        print(f"   -> {status} {reason}")

                        if status == "applied":
                            applied += status == "applied"
                            if cfg["message"]["enabled"]:
                                try:
                                    rec, ms, txt = await message_recruiter(page, job, profile, cfg, dry_run)
                                except Exception as e:
                                    rec, ms, txt = "", "failed", f"{type(e).__name__}: {str(e)[:100]}"
                                db.update_message(rid, rec, ms, txt)
                                print(f"   message: {ms} {('to ' + rec) if rec else ''}")
                        await pause(cfg, "delay_between_jobs")
                    pg += 1
        finally:
            await ctx.close()
            make_report(db, run_id)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "run", "report"])
    ap.add_argument("--dry-run", action="store_true", help="fill forms but do not submit or send messages")
    limits = ap.add_mutually_exclusive_group()
    limits.add_argument("--max", type=int, default=0)
    limits.add_argument("--unlimited", action="store_true", help="no per-run attempt cap; daily cap still applies")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    cfg = load_cfg()
    if a.cmd == "setup":
        import json
        print(json.dumps(ai.extract_profile(cfg["files"]["resume_path"]), indent=2))
        print("\nSaved profile.json. Put corrections in profile.yaml (it overrides these values).")
    elif a.cmd == "run":
        asyncio.run(run(cfg, a.dry_run, a.max, a.unlimited))
    else:
        db = Tracker()
        make_report(db, "all" if a.all else db.latest_run())


if __name__ == "__main__":
    main()
