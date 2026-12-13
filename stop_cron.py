#!/usr/bin/env python3
"""List or stop Robot News entries in the current user's crontab."""
import argparse
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from cost_tracking import DB_PATH

MARKER = re.compile(r"# robot-news:([0-9a-f]{20})\s*$")


def read_crontab():
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    if result.returncode and "no crontab" not in result.stderr.lower():
        raise RuntimeError(f"Cannot read crontab: {result.stderr.strip()}")
    return result.stdout if result.returncode == 0 else ""


def saved_jobs(path):
    if not path.is_file():
        return {}
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        return {row[0]: row[1:] for row in db.execute("SELECT id,page_id,interval_minutes,timezone FROM cron_jobs")}


def installed_jobs(crontab):
    return {match.group(1) for line in crontab.splitlines() if (match := MARKER.search(line))}


def stop_job(job_id, crontab, db_path, dry_run=False):
    marker = f"# robot-news:{job_id}"
    lines = crontab.splitlines(keepends=True)
    matching = [line for line in lines if line.rstrip().endswith(marker)]
    if not matching:
        raise ValueError(f"No installed cron entry found for {job_id}; no changes made.")
    if dry_run:
        return len(matching)
    remaining = "".join(line for line in lines if not line.rstrip().endswith(marker))
    result = subprocess.run(["crontab", "-"], input=remaining, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"Could not update crontab: {result.stderr.strip()}")
    if db_path.is_file():
        try:
            with sqlite3.connect(db_path.resolve().as_uri() + "?mode=rw", uri=True) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cron_schedules'").fetchone():
                    db.execute("DELETE FROM cron_schedules WHERE job_id=?", (job_id,))
                db.execute("DELETE FROM cron_jobs WHERE id=?", (job_id,))
        except sqlite3.Error as exc:
            raise RuntimeError(f"Cron entry was removed, but the local schedule record could not be deleted: {exc}") from exc
    return len(matching)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", help="20-character job ID shown by --list or setup_cron.py")
    parser.add_argument("--list", action="store_true", help="List installed Robot News cron jobs")
    parser.add_argument("--db", type=Path, default=DB_PATH, help="Local schedule database (or ROBOT_NEWS_COST_DB)")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be stopped without changing anything")
    args = parser.parse_args(argv)
    if args.list and (args.job_id or args.dry_run):
        parser.error("--list cannot be combined with --job-id or --dry-run")
    if args.job_id and not re.fullmatch(r"[0-9a-f]{20}", args.job_id):
        parser.error("--job-id must be 20 lowercase hexadecimal characters")
    try:
        crontab = read_crontab()
        installed = installed_jobs(crontab)
        jobs = saved_jobs(args.db)
        if args.list:
            if not installed:
                print("No Robot News cron entries installed for this user.")
            for job_id in sorted(installed):
                page, interval, timezone = jobs.get(job_id, ("unknown", "?", "unknown"))
                print(f"{job_id}  page: {page}  every: {interval} minutes  timezone: {timezone}")
            return
        if not args.job_id:
            if not installed:
                print("No Robot News cron entries installed for this user.")
                return
            if len(installed) != 1:
                raise ValueError("Multiple Robot News cron jobs found. Use --list, then specify --job-id.")
        job_id = args.job_id or next(iter(installed))
        count = stop_job(job_id, crontab, args.db, args.dry_run)
        if args.dry_run:
            print(f"Would remove {count} cron entry/entries for {job_id}; no changes made.")
        else:
            print(f"Stopped Robot News cron job {job_id} ({count} entry/entries removed).")
            print("A run already in progress may continue. Robot News host schedule records are not changed.")
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        print(f"Could not stop cron: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
