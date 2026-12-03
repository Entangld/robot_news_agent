#!/usr/bin/env python3
"""Summarize locally recorded Robot News Python agent cost estimates."""
import argparse
import datetime as dt
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cost_tracking import DB_PATH
from console_output import styled

UTC = dt.timezone.utc


@dataclass(frozen=True)
class Total:
    amount: float
    runs: int
    incomplete: int


def totals(db, start, end):
    """Count each run by its start time, including known usage from active runs."""
    row = db.execute("""
        SELECT COUNT(*),
          COALESCE(SUM(CASE WHEN r.status='running' THEN COALESCE(u.known, 0)
                            ELSE COALESCE(r.estimated_usd, u.known, 0) END), 0),
          COALESCE(SUM(CASE WHEN r.status='running' OR COALESCE(r.complete, 0) != 1
                            OR r.estimated_usd IS NULL THEN 1 ELSE 0 END), 0)
        FROM runs r LEFT JOIN (
          SELECT run_id, SUM(estimated_usd) AS known FROM usage GROUP BY run_id
        ) u ON u.run_id=r.id
        WHERE julianday(r.started_at) >= julianday(?) AND julianday(r.started_at) < julianday(?)
    """, (start.astimezone(UTC).isoformat(), end.astimezone(UTC).isoformat())).fetchone()
    return Total(float(row[1]), row[0], row[2])


def calendar_bounds(day, zone):
    return (dt.datetime.combine(day, dt.time.min, tzinfo=zone),
            dt.datetime.combine(day + dt.timedelta(days=1), dt.time.min, tzinfo=zone))


def make_report(db, now, zone, day):
    local_now = now.astimezone(zone)
    day_start, day_end = calendar_bounds(day, zone)
    month_start = dt.datetime(local_now.year, local_now.month, 1, tzinfo=zone)
    if local_now.month == 12:
        next_month = dt.datetime(local_now.year + 1, 1, 1, tzinfo=zone)
    else:
        next_month = dt.datetime(local_now.year, local_now.month + 1, 1, tzinfo=zone)
    # Compare instants in UTC so daylight-saving transitions are accounted for.
    end_now = now.astimezone(UTC) + dt.timedelta(microseconds=1)
    last24 = totals(db, now.astimezone(UTC) - dt.timedelta(hours=24), end_now)
    daily = totals(db, day_start, min(day_end.astimezone(UTC), end_now))
    month = totals(db, month_start, end_now)
    elapsed = (now.astimezone(UTC) - month_start.astimezone(UTC)).total_seconds()
    duration = (next_month.astimezone(UTC) - month_start.astimezone(UTC)).total_seconds()
    estimate = month.amount * duration / elapsed if elapsed > 0 and month.runs else None
    return last24, daily, month, estimate


def print_report(last24, daily, month, estimate, day, zone, color):
    headers = ("Period", "Known cost (USD)", "Runs", "Incomplete")
    rows = [
        ("Last 24 hours", f"${last24.amount:.6f}", str(last24.runs), str(last24.incomplete)),
        (day.isoformat(), f"${daily.amount:.6f}", str(daily.runs), str(daily.incomplete)),
        ("Month to date", f"${month.amount:.6f}", str(month.runs), str(month.incomplete)),
        ("Estimated full month", f"${estimate:.6f}" if estimate is not None else "Unavailable", "—", "—"),
    ]
    widths = [max(len(row[i]) for row in [headers, *rows]) for i in range(len(headers))]
    def line(row):
        return "  ".join(value.ljust(width) if i == 0 else value.rjust(width)
                         for i, (value, width) in enumerate(zip(row, widths)))
    print(f"\nRobot News cost estimates · {zone}")
    print(styled(line(headers), "1;36", color))
    print(styled("  ".join("─" * width for width in widths), "36", color))
    for index, row in enumerate(rows):
        print(styled(line(row), "1;33" if index == 3 or row[3] not in ("0", "—") else "32", color))
    print("\nCosts are local USD estimates, grouped by run start time; incomplete runs contain only known subtotals.")
    print("The full-month estimate extrapolates month-to-date known costs at the current elapsed-time rate; it is not a forecast of usage or an invoice.")
    if month.incomplete:
        print("The month-to-date total and projection omit unknown costs from incomplete or active runs.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--date", type=dt.date.fromisoformat, help="Calendar day, YYYY-MM-DD (default: today)")
    selection.add_argument("--yesterday", action="store_true", help="Show yesterday's calendar-day total")
    parser.add_argument("--timezone", default="UTC", help="IANA timezone for calendar days and month (default: UTC)")
    parser.add_argument("--db", type=Path, default=DB_PATH, help="Cost tracking SQLite database (or ROBOT_NEWS_COST_DB)")
    parser.add_argument("--no-color", action="store_true", help="Disable terminal colors")
    args = parser.parse_args(argv)
    try:
        zone = ZoneInfo(args.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        parser.error("--timezone must be a valid IANA timezone, e.g. Asia/Kolkata")
    now = dt.datetime.now(UTC)
    today = now.astimezone(zone).date()
    day = today - dt.timedelta(days=1) if args.yesterday else args.date or today
    if day > today:
        parser.error("--date cannot be in the future")
    if not args.db.is_file():
        parser.exit(1, f"Cost database not found: {args.db}\nRun the news agent first or specify --db.\n")
    try:
        with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
            result = make_report(db, now, zone, day)
    except sqlite3.Error as exc:
        parser.exit(1, f"Could not read cost database: {exc}\n")
    color = sys.stdout.isatty() and not args.no_color and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
    print_report(*result, day, args.timezone, color)


if __name__ == "__main__":
    main()
