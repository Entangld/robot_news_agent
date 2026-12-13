#!/usr/bin/env python3
"""Run a configured cron job when its saved schedule is due."""
import argparse
import fcntl
import subprocess
import sys
import time
from pathlib import Path
from cost_tracking import connect, DB_PATH


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--target", choices=["localhost", "production"], default="production")
    args = parser.parse_args()
    lock_dir = DB_PATH.parent
    lock_dir.mkdir(parents=True, exist_ok=True)
    import hashlib
    lock = lock_dir / ("cron-" + hashlib.sha256(args.job_id.encode()).hexdigest() + ".lock")
    with lock.open("a") as handle:
        try: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: return
        with connect() as db:
            row = db.execute("SELECT interval_minutes,next_due,page_id,timezone FROM cron_jobs WHERE id=?", (args.job_id,)).fetchone()
            if not row or time.time() < row[1]: return
            schedule = db.execute("SELECT event,anchor FROM cron_schedules WHERE job_id=?", (args.job_id,)).fetchone()
            if schedule:
                from cron_schedule import next_occurrence
                due = next_occurrence(schedule[0], row[3], time.time(), schedule[1])
                next_due = due if due is not None else float("inf")
            else:
                next_due = time.time() + row[0] * 60
            db.execute("UPDATE cron_jobs SET next_due=? WHERE id=?", (next_due, args.job_id))
        subprocess.run([sys.executable, str(Path(__file__).resolve().with_name("news_agent.py")), "--config", args.config, "--target", args.target, "--page-id", row[2], "--publish"], check=True)

if __name__ == "__main__": main()
