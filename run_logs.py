#!/usr/bin/env python3
"""Show recent local Robot News run events."""
import argparse
from cost_tracking import connect

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=10, help="Number of runs (default: 10)")
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000: parser.error("--limit must be between 1 and 1000")
    with connect() as db:
        ids = db.execute("SELECT run_id, MAX(id) AS last_event FROM run_events GROUP BY run_id ORDER BY last_event DESC LIMIT ?", (args.limit,)).fetchall()
        if not ids: print("No local run logs found."); return
        for run_id, _ in ids:
            print(f"\nRun {run_id}")
            for timestamp, level, message in db.execute("SELECT timestamp,level,message FROM run_events WHERE run_id=? ORDER BY id", (run_id,)):
                print(f"  {timestamp}  {level.upper():7} {message}")
            run = db.execute("SELECT status,published,estimated_usd,complete FROM runs WHERE id=?", (run_id,)).fetchone()
            if run:
                print(f"  Cost: {'estimated' if run[3] else 'partial / unknown'} ${run[2] or 0:.6f} USD · {run[1]} published · {run[0]}")

if __name__ == "__main__": main()
