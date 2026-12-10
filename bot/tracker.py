"""Tracker (SQLite) + report generation. This is the integration point for your existing
repo: replace the storage methods here if you want to keep using your current tracker."""
import csv, html, sqlite3, datetime as dt
from pathlib import Path

SCHEMA = """create table if not exists attempts(
  id integer primary key autoincrement, run_id text, ts text, job_id text, title text,
  company text, url text, keyword text, status text, reason text,
  recruiter text, msg_status text, msg_text text)"""


class Tracker:
    def __init__(self, path="data/tracker.db"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute(SCHEMA)
        self.db.commit()

    def log(self, run_id, job, status, reason=""):
        cur = self.db.execute(
            "insert into attempts(run_id,ts,job_id,title,company,url,keyword,status,reason,msg_status)"
            " values(?,?,?,?,?,?,?,?,?,?)",
            (run_id, dt.datetime.now().isoformat(timespec="seconds"), job["id"], job.get("title", ""),
             job.get("company", ""), job.get("url", ""), job.get("keyword", ""), status, reason, "not_attempted"))
        self.db.commit()
        return cur.lastrowid

    def update_message(self, rowid, recruiter, msg_status, msg_text):
        self.db.execute("update attempts set recruiter=?, msg_status=?, msg_text=? where id=?",
                        (recruiter, msg_status, msg_text, rowid))
        self.db.commit()

    def already_done(self, job_id):
        return self.db.execute("select 1 from attempts where job_id=? and status in ('applied','already_applied')",
                               (job_id,)).fetchone() is not None

    def seen_in_run(self, run_id, job_id):
        return self.db.execute("select 1 from attempts where run_id=? and job_id=?", (run_id, job_id)).fetchone() is not None

    def applied_today(self):
        return self.db.execute("select count(*) from attempts where status='applied' and date(ts)=date('now','localtime')").fetchone()[0]

    def rows(self, run_id=None):
        q, a = ("select * from attempts where run_id=? order by id", (run_id,)) if run_id else ("select * from attempts order by id", ())
        return [dict(r) for r in self.db.execute(q, a)]

    def latest_run(self):
        r = self.db.execute("select run_id from attempts order by id desc limit 1").fetchone()
        return r[0] if r else None


def summarize(rows):
    c = lambda f: sum(1 for r in rows if f(r))
    return {
        "Jobs reviewed": len(rows),
        "Applied": c(lambda r: r["status"] == "applied"),
        "Dry run (not submitted)": c(lambda r: r["status"] == "dry_run"),
        "Skipped / missed": c(lambda r: r["status"] in ("skipped", "external")),
        "Failed": c(lambda r: r["status"] == "failed"),
        "Already applied": c(lambda r: r["status"] == "already_applied"),
        "Recruiter messages sent": c(lambda r: r["msg_status"] == "sent"),
        "Applied but no message": c(lambda r: r["status"] == "applied" and r["msg_status"] != "sent"),
    }


def write_report(rows, run_id, out_dir="reports"):
    Path(out_dir).mkdir(exist_ok=True)
    base = Path(out_dir) / f"report_{run_id}"
    cols = ["ts", "title", "company", "keyword", "status", "reason", "recruiter", "msg_status", "url"]
    with open(f"{base}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    s = summarize(rows)
    e = html.escape
    cards = "".join(f"<div class='c'><b>{v}</b><span>{e(k)}</span></div>" for k, v in s.items())
    body = ""
    for r in rows:
        link = f"<a href='{e(r['url'])}' target='_blank'>{e(r['title'] or r['job_id'])}</a>"
        body += (f"<tr><td>{link}</td><td>{e(r['company'] or '')}</td><td>{e(r['keyword'] or '')}</td>"
                 f"<td><span class='s {e(r['status'])}'>{e(r['status'])}</span></td><td>{e(r['reason'] or '')}</td>"
                 f"<td>{e(r['recruiter'] or '')}</td><td><span class='s m_{e(r['msg_status'] or '')}'>{e(r['msg_status'] or '')}</span></td>"
                 f"<td>{e(r['ts'][11:])}</td></tr>")
    page = f"""<!doctype html><meta charset=utf-8><title>Easy Apply report {e(run_id)}</title>
<style>body{{font:14px system-ui;margin:24px;color:#1a1a1a}}h1{{font-size:20px}}
.g{{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}}.c{{border:1px solid #ddd;border-radius:8px;padding:10px 14px;min-width:120px}}
.c b{{display:block;font-size:22px}}.c span{{color:#666;font-size:12px}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #eee;padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:#fafafa}}.s{{padding:2px 8px;border-radius:10px;background:#eee;font-size:12px}}
.applied,.m_sent{{background:#d7f5dd}}.failed,.m_failed{{background:#fbd9d9}}.skipped,.external,.m_no_hiring_team,.m_blocked_premium{{background:#fff0c2}}
.dry_run,.m_draft{{background:#dbe8ff}}</style>
<h1>LinkedIn Easy Apply report &mdash; run {e(run_id)}</h1><div class=g>{cards}</div>
<table><tr><th>Job</th><th>Company</th><th>Keyword</th><th>Status</th><th>Reason</th><th>Recruiter</th><th>Message</th><th>Time</th></tr>{body}</table>"""
    Path(f"{base}.html").write_text(page, encoding="utf-8")
    return s, str(base)


def print_summary(s, base):
    print("\n" + "=" * 46 + "\n RUN REPORT\n" + "=" * 46)
    for k, v in s.items():
        print(f" {k:<28}{v:>6}")
    print(f"\n HTML: {base}.html\n CSV : {base}.csv\n")


_APP = {"applied": "Applied", "dry_run": "Dry run", "failed": "Failed", "external": "Missed",
        "skipped": "Missed", "already_applied": "Already applied"}
_MSG = {"sent": "Sent by bot", "draft": "Drafted", "no_hiring_team": "Not available",
        "blocked_premium": "Not available", "failed": "Failed", "not_attempted": "Skipped"}


def export_repo_csv(rows, report="reports/application_report.csv", board="board.csv"):
    """Append this run to the repo's existing report and board files (same columns the tracker uses)."""
    new_report, new_board = [], []
    for r in rows:
        day = r["ts"][:10]
        missed = r["status"] in ("skipped", "external", "failed")
        src = "LinkedIn job page - Meet the hiring team" if r["recruiter"] else ""
        new_report.append([day, r["title"], r["company"], "", r["url"], "Past week", "Yes",
                           "Missed" if missed else _APP.get(r["status"], r["status"]),
                           _APP.get(r["status"], r["status"]), day if r["status"] == "applied" else "",
                           r["reason"] if missed else "", r["recruiter"], src,
                           _MSG.get(r["msg_status"], r["msg_status"]), day if r["msg_status"] == "sent" else "",
                           (r["msg_text"] or "").replace("\n", " / "), r["keyword"]])
        new_board.append([r["title"], r["company"], "", "Yes", r["url"], day,
                          "Applied" if r["status"] == "applied" else ("Missed" if missed else "To review"),
                          day if r["status"] == "applied" else "", r["recruiter"], src,
                          _MSG.get(r["msg_status"], r["msg_status"]), "", r["reason"]])
    for path, data in ((report, new_report), (board, new_board)):
        with open(path, "a", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\r\n").writerows(data)
