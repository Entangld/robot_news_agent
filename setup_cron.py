#!/usr/bin/env python3
"""Install or update this user's cron entry from the selected saved news plan."""
import argparse
import hashlib
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from agent_config import DEFAULT_CONFIG, load_config, target_settings
from cost_tracking import connect, DB_PATH
from robot_news import RobotNewsClient


def quote(value):
    value = str(value)
    if any(c in value for c in "\r\n\0"):
        raise ValueError("Paths must not contain newlines or NUL characters")
    # cron interprets percent even inside shell quotes.
    return shlex.quote(value).replace("%", "\\%")


def prepare_entry(config_path, target, env_file, page_id):
    config_path = Path(config_path).resolve(strict=True)
    env_file = Path(env_file).resolve(strict=True)
    if not env_file.is_file(): raise ValueError("Environment file must be a regular file")
    config = load_config(config_path)
    base, key = target_settings(target)
    plan = RobotNewsClient(key, base_url=base, page_id=page_id or config.get("page_id")).news_plan()["config"]
    recurrence = plan.get("schedule_rrules")
    if recurrence is not None:
        if not isinstance(recurrence, str):
            raise ValueError("Local cron requires a VEVENT string; resave the schedule in the website editor first.")
        from cron_schedule import next_occurrence
        now = time.time()
        if next_occurrence(recurrence, plan["timezone"], now, now) is None:
            raise ValueError("The VEVENT has no future occurrences.")
    interval, timezone, selected = plan["frequency_minutes"], plan["timezone"], plan["page_id"]
    if not isinstance(interval, int) or isinstance(interval, bool) or not 60 <= interval <= 10080:
        raise ValueError("Plan frequency must be an integer from 60 to 10080 minutes")
    if not isinstance(timezone, str) or not timezone.strip():
        raise ValueError("Plan timezone is missing")
    job_id = hashlib.sha256((target + "\0" + selected).encode()).hexdigest()[:20]
    marker = f"# robot-news:{job_id}"
    tick = Path(__file__).resolve().with_name("cron_tick.py")
    command = f". {quote(env_file)} && ROBOT_NEWS_COST_DB={quote(DB_PATH.resolve())} {quote(sys.executable)} {quote(tick)} --job-id {quote(job_id)} --config {quote(config_path)} --target {quote(target)}"
    return plan, job_id, f"* * * * * {command} {marker}", marker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--target", choices=["localhost", "production"], default="production")
    parser.add_argument("--page-id", help="Page name, page ID, or default; overrides config page_id")
    parser.add_argument("--env-file", required=True, help="Absolute path to a private shell file exporting Robot News and model API keys")
    parser.add_argument("--dry-run", action="store_true", help="Preview without changing cron or the database")
    args = parser.parse_args()
    try:
        plan, job_id, entry, marker = prepare_entry(args.config, args.target, args.env_file, args.page_id)
        recurrence = plan.get("schedule_rrules")
        anchor = time.time()
        if recurrence:
            from cron_schedule import next_occurrence
            next_due = next_occurrence(recurrence, plan["timezone"], anchor, anchor)
            if next_due is None: raise ValueError("The VEVENT has no future occurrences.")
            timing = f"VEVENT schedule · timezone {plan['timezone']}"
        else:
            next_due = anchor + plan["frequency_minutes"] * 60
            timing = f"every {plan['frequency_minutes']} minutes · timezone {plan['timezone']}"
        if args.dry_run:
            print(f"Page {plan['page_id']} · {timing}\n{entry}")
            return
        current = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        if current.returncode and "no crontab" not in current.stderr.lower(): raise RuntimeError(f"Cannot read crontab: {current.stderr.strip()}")
        lines = [line for line in current.stdout.splitlines() if not line.rstrip().endswith(marker)]
        lines.append(entry)
        with connect() as db:
            db.execute("INSERT INTO cron_jobs(id,page_id,interval_minutes,timezone,next_due) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET interval_minutes=excluded.interval_minutes, timezone=excluded.timezone, next_due=excluded.next_due", (job_id, plan["page_id"], plan["frequency_minutes"], plan["timezone"], next_due))
            if recurrence:
                db.execute("INSERT INTO cron_schedules(job_id,event,anchor) VALUES(?,?,?) ON CONFLICT(job_id) DO UPDATE SET event=excluded.event,anchor=excluded.anchor", (job_id, recurrence, anchor))
            else:
                db.execute("DELETE FROM cron_schedules WHERE job_id=?", (job_id,))
            installed = subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, capture_output=True)
            if installed.returncode: raise RuntimeError(f"Could not install crontab: {installed.stderr.strip()}")
        print(f"Scheduled {plan['page_id']} · {timing}.")
        print("Cron checks once per minute and skips missed runs. Rerun setup after changing the plan schedule.")
        print(f"Entry marker: {marker}. View local logs with python3 run_logs.py")
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print(f"Could not set up cron: {exc}", file=sys.stderr)
        raise SystemExit(1)

if __name__ == "__main__": main()
