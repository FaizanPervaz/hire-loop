"""What was done on which portal, and how, readable by a person (systemdesign §14).

An index built from the raw logs; learned knowledge stays in its versioned files.
No answer or other personal value is put into portals, applications or steps.
"""

import sqlite3
import json
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from hireloop.runlog import read_run, totals

SCHEMA = """
CREATE TABLE IF NOT EXISTS portals (
  id INTEGER PRIMARY KEY, site_type TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  recognised_by TEXT NOT NULL, form_reached TEXT NOT NULL,
  knowledge_version INTEGER NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS applications (
  run_id TEXT PRIMARY KEY, portal_id INTEGER REFERENCES portals, company TEXT, title TEXT, place TEXT,
  link TEXT NOT NULL, started TEXT NOT NULL,
  visit TEXT NOT NULL CHECK (visit IN ('first', 'same company', 'same portal', 'same job')),
  result TEXT NOT NULL, reason TEXT, tokens INTEGER, tokens_known INTEGER NOT NULL, cost_usd REAL, ai_calls INTEGER,
  seconds REAL, compared_with TEXT REFERENCES applications, knowledge_before INTEGER, knowledge_after INTEGER);
CREATE TABLE IF NOT EXISTS steps (
  run_id TEXT NOT NULL REFERENCES applications ON DELETE CASCADE, n INTEGER NOT NULL, page INTEGER,
  question TEXT NOT NULL, required TEXT CHECK (required IN ('yes', 'no', 'unknown')),
  understood_by TEXT NOT NULL, means TEXT, filled_by TEXT, worked INTEGER, PRIMARY KEY (run_id, n));
CREATE TABLE IF NOT EXISTS answers (
  company TEXT NOT NULL, wording TEXT NOT NULL, options TEXT NOT NULL, value TEXT NOT NULL, given TEXT NOT NULL,
  PRIMARY KEY (company, wording, options));
CREATE TABLE IF NOT EXISTS sends (job TEXT PRIMARY KEY, state TEXT NOT NULL, at TEXT NOT NULL, said_by TEXT NOT NULL,
  was TEXT);  -- what stood before the person's own word, so that it can be taken back
"""
UNDERSTOOD = {"cache": "learned before", "ai": "read by AI now", "rule": "written rule", "standard": "standard field"}
FILLED = {"set_value": "typed", "set_file": "uploaded", "check": "ticked"}


def open_db(path: Path | str):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    db.execute("PRAGMA user_version = 1")
    return db


def steps_of(lines: list[dict]) -> list[dict]:
    """One row per question: how it was understood and how it was filled. No values."""
    found: dict = {}
    for line in lines:
        if line.get("event") != "step" or line.get("kind") not in ("understand", "answer", "fill"):
            continue
        key = line["target"]
        row = found.setdefault(key, {"question": key, "page": line.get("page"), "required": "unknown",
                                     "understood_by": "not understood", "means": None, "filled_by": None,
                                     "worked": None})
        detail = line.get("detail") or {}
        if "label" in detail:
            row["question"] = detail["label"]
        if "required" in detail:
            row["required"] = "yes" if detail["required"] else "no"
        if line["kind"] == "understand" and detail.get("meaning") not in (None, "unknown"):
            row["means"] = detail["meaning"]
            row["understood_by"] = UNDERSTOOD.get(line["method"], "written rule")
        if line["kind"] == "answer" and line["method"] == "answer_book":
            row["understood_by"] = "your answer"
        if line["kind"] == "fill":
            row["filled_by"] = FILLED.get(line["method"], "picked from the list")
            row["worked"] = int(bool(line["ok"]))
    return list(found.values())


def sent(database: Path | str, job: str) -> dict | None:
    """What is known about this application having been sent (ini-51r.42 H15); None: nothing."""
    with closing(open_db(database)) as db:
        row = db.execute("SELECT state, at, said_by, was FROM sends WHERE job = ?", (job,)).fetchone()
    return dict(row) if row else None


def sent_any(database: Path | str, jobs: list[str]) -> dict | None:
    """What is known under any of one application's keys; a seen "sent" before any other."""
    found = [row for row in (sent(database, job) for job in jobs) if row]
    return min(found, key=lambda row: (row["state"] != "sent", row["said_by"] != "seen"), default=None)


def mark_sent(database: Path | str, job: str, state: str, said_by: str) -> None:
    """``said_by`` is "seen" or "you": the person's word is never recorded as seen."""
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    before = sent(database, job)
    if before and before["state"] == "sent" and (state != "sent" or said_by != "seen" and before["said_by"] == "seen"):
        return  # a later doubt never takes it back, and what was seen stays seen
    was = json.dumps(before) if said_by == "you" and before and before["said_by"] != "you" else None
    with closing(open_db(database)) as db, db:
        db.execute("INSERT OR REPLACE INTO sends VALUES (?, ?, ?, ?, ?)", (job, state, at, said_by, was))


def restore_sent(database: Path | str, job: str, before: dict | None) -> None:
    """Put back what was known before a window in which nothing was pressed."""
    with closing(open_db(database)) as db, db:
        if before is None:
            db.execute("DELETE FROM sends WHERE job = ?", (job,))
        else:
            db.execute("INSERT OR REPLACE INTO sends VALUES (?, ?, ?, ?, ?)",
                       (job, before["state"], before["at"], before["said_by"], before.get("was")))


def take_back_word(database: Path | str, job: str) -> None:
    """Undo "I sent it": the person's word only, never what was seen."""
    before = sent(database, job)
    if before and before["said_by"] == "you":
        restore_sent(database, job, json.loads(before["was"]) if before["was"] else None)


def record(database: Path | str, log_path: Path | str) -> None:
    """Write one run in one transaction; a log without an end is one that stopped unexpectedly."""
    lines, _ = read_run(log_path)
    start = next((x for x in lines if x.get("event") == "run_start"), None)
    if start is None or start.get("agent") != "learn":
        return
    end = next((x for x in lines if x.get("event") == "run_end"), {})
    job, used = start["job"], totals(lines)
    site = job["site_type"]
    opened = next((x["target"] for x in lines if x.get("event") == "step" and x.get("kind") == "open"), None)
    reached = f"press “{opened}”, then the form" if opened else "the form is on the linked page"
    after = next((x.get("version") for x in lines if x.get("event") == "cache_saved"), start.get("cache_version"))
    with closing(open_db(database)) as db, db:
        db.execute(
            "INSERT INTO portals (site_type, name, recognised_by, form_reached, knowledge_version, first_seen, last_seen)"
            " VALUES (?,?,?,?,?,?,?) ON CONFLICT(site_type) DO UPDATE SET knowledge_version=excluded.knowledge_version,"
            " last_seen=excluded.last_seen, form_reached=excluded.form_reached",
            (site, site.title(), f"the address and layout of {site} pages", reached, after or 0, start["ts"],
             start["ts"]))
        portal = db.execute("SELECT id FROM portals WHERE site_type=?", (site,)).fetchone()["id"]
        earlier = db.execute("SELECT run_id, company, link FROM applications WHERE portal_id=? AND run_id<>? "
                             "AND started<? ORDER BY started", (portal, start["run_id"], start["ts"])).fetchall()
        visit = ("first" if not earlier else "same job" if any(r["link"] == start["url"] for r in earlier)
                 else "same company" if job.get("company_name") and any(r["company"] == job["company_name"] for r in earlier)
                 else "same portal")
        db.execute("DELETE FROM applications WHERE run_id=?", (start["run_id"],))
        db.execute("INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            start["run_id"], portal, job.get("company_name"), None, job.get("country"), start["url"], start["ts"],
            visit, end.get("outcome", "stopped unexpectedly"), end.get("reason"), used["total_tokens"],
            int(used["tokens_known"]), used["list_cost_usd"], used["ai_calls"],
            (end.get("duration_ms") or 0) / 1000, earlier[0]["run_id"] if earlier else None,
            start.get("cache_version"), after))
        for n, row in enumerate(steps_of(lines)):
            db.execute("INSERT INTO steps VALUES (?,?,?,?,?,?,?,?,?)", (
                start["run_id"], n, row["page"], row["question"], row["required"], row["understood_by"],
                row["means"], row["filled_by"], row["worked"]))


def applications(database: Path | str) -> list[dict]:
    """Every application, newest last, with its portal and the saving against the first one there."""
    with closing(open_db(database)) as db:
        rows = [dict(r) for r in db.execute(
            "SELECT a.*, p.name AS portal, f.tokens AS first_tokens, f.result AS first_result "
            "FROM applications a JOIN portals p ON p.id=a.portal_id "
            "LEFT JOIN applications f ON f.run_id=a.compared_with ORDER BY a.started")]
    for row in rows:
        both = row["result"] == row["first_result"] == "ready" and row["first_tokens"]
        row["saving"] = round(100 * (1 - row["tokens"] / row["first_tokens"]), 1) if both else None
    return rows


def portals(database: Path | str) -> list[dict]:
    with closing(open_db(database)) as db:
        found = [dict(r) for r in db.execute("SELECT * FROM portals ORDER BY first_seen")]
    every = applications(database)
    for portal in found:
        portal["applications"] = [a for a in every if a["portal_id"] == portal["id"]]
    return found


def steps(database: Path | str, run_id: str) -> list[dict]:
    with closing(open_db(database)) as db:
        return [dict(r) for r in db.execute("SELECT * FROM steps WHERE run_id=? ORDER BY n", (run_id,))]


def save_answer(database: Path | str, company: str, wording: str, options: str, value: str, given: str) -> None:
    with closing(open_db(database)) as db, db:
        db.execute("INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?)", (company, wording, options, value, given))
