"""LinkedIn Easy Apply bot.
  python bot/main.py setup            # AI reads resume -> profile.json (review it!)
  python bot/main.py run [--dry-run]  # login once, search, apply, message recruiters, report
  python bot/main.py report [--all]   # rebuild report for the latest run (or everything)
"""
import argparse, asyncio, datetime as dt, random, yaml
from playwright.async_api import async_playwright
import ai, linkedin as li
from apply import easy_apply, pause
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


async def run(cfg, dry_run, max_apps):
    profile = ai.load_profile(cfg)
    if not profile.get("email") and not profile.get("first_name"):
        raise SystemExit("No profile found. Run `python bot/main.py setup` or fill profile.yaml first.")
    db, run_id = Tracker(), dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    lim, applied = cfg["limits"], 0
    max_apps = max_apps or lim["max_applications_per_run"]
    resume = cfg["files"]["resume_path"]

    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(
            ".session", headless=False, viewport=None, args=["--start-maximized"])
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await li.ensure_login(page)
        try:
            for kw in cfg["search"]["keywords"]:
                for pg in range(cfg["search"]["max_pages_per_keyword"]):
                    print(f"\n[{kw}] page {pg + 1}")
                    cards = await li.search_cards(page, cfg, kw, pg)
                    if not cards:
                        print("   no jobs found on this page")
                        break
                    print(f"   {len(cards)} jobs on page")
                    for c in cards:
                        if applied >= max_apps or (not dry_run and db.applied_today() >= lim["max_applications_per_day"]):
                            print("Limit reached, stopping.")
                            return
                        job = {"id": c["id"], "title": c["title"], "company": "", "keyword": kw,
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

                        await li.open_job(page, job)
                        print(f" - {job['title']} @ {job['company']}")
                        try:
                            status, reason = await easy_apply(page, job, profile, cfg, resume, dry_run)
                        except Exception as e:
                            status, reason = "failed", f"{type(e).__name__}: {str(e)[:150]}"
                            await page.keyboard.press("Escape")
                        rid = db.log(run_id, job, status, reason)
                        print(f"   -> {status} {reason}")

                        if status in ("applied", "dry_run"):
                            applied += status == "applied"
                            if cfg["message"]["enabled"]:
                                try:
                                    rec, ms, txt = await message_recruiter(page, job, profile, cfg, dry_run)
                                except Exception as e:
                                    rec, ms, txt = "", "failed", f"{type(e).__name__}: {str(e)[:100]}"
                                db.update_message(rid, rec, ms, txt)
                                print(f"   message: {ms} {('to ' + rec) if rec else ''}")
                        await pause(cfg, "delay_between_jobs")
        finally:
            await ctx.close()
            make_report(db, run_id)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "run", "report"])
    ap.add_argument("--dry-run", action="store_true", help="fill forms but do not submit or send messages")
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    cfg = load_cfg()
    if a.cmd == "setup":
        import json
        print(json.dumps(ai.extract_profile(cfg["files"]["resume_path"]), indent=2))
        print("\nSaved profile.json. Put corrections in profile.yaml (it overrides these values).")
    elif a.cmd == "run":
        asyncio.run(run(cfg, a.dry_run, a.max))
    else:
        db = Tracker()
        make_report(db, "all" if a.all else db.latest_run())


if __name__ == "__main__":
    main()
