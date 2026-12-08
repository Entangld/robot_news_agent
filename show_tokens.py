#!/usr/bin/env python3
"""Show recorded input, output and reasoning token usage for each agent run."""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from cost_tracking import DB_PATH
from console_output import styled


def token_count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def token_usage(provider, raw):
    """Return input, non-reasoning output, reasoning, total; None means unreported."""
    try:
        usage = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return None, None, None, None
    if not isinstance(usage, dict):
        return None, None, None, None
    if provider == "gemini":
        inp = token_count(usage.get("promptTokenCount"))
        output = token_count(usage.get("candidatesTokenCount"))
        reasoning = token_count(usage.get("thoughtsTokenCount"))
        total = token_count(usage.get("totalTokenCount"))
        if total is None and None not in (inp, output, reasoning):
            total = inp + output + reasoning
        return inp, output, reasoning, total
    if provider not in ("openai", "deepseek", "anthropic"):
        return None, None, None, None
    inp = token_count(usage.get("input_tokens"))
    out_total = token_count(usage.get("output_tokens"))
    if provider == "anthropic" and inp is not None:
        cache_read = token_count(usage.get("cache_read_input_tokens", 0))
        cache_write = token_count(usage.get("cache_creation_input_tokens", 0))
        inp = inp + cache_read + cache_write if cache_read is not None and cache_write is not None else None
    details = usage.get("output_tokens_details")
    reasoning = token_count(details.get("reasoning_tokens")) if isinstance(details, dict) else None
    if reasoning is not None and out_total is not None and reasoning > out_total:
        reasoning = None
    output = out_total - reasoning if out_total is not None and reasoning is not None else None
    total = inp + out_total if inp is not None and out_total is not None else None
    return inp, output, reasoning, total


def report_rows(db):
    runs = db.execute("SELECT id, started_at, status FROM runs ORDER BY started_at DESC, id DESC").fetchall()
    usage_by_run = {}
    for run_id, provider, raw in db.execute("SELECT run_id, provider, usage_json FROM usage ORDER BY id"):
        usage_by_run.setdefault(run_id, []).append(token_usage(provider, raw))
    rows = []
    for run_id, started, status in runs:
        records = usage_by_run.get(run_id, [])
        values = []
        for index in range(4):
            known = [record[index] for record in records if record[index] is not None]
            incomplete = not records or len(known) != len(records)
            values.append((sum(known), incomplete) if known else (None, True))
        rows.append((run_id, started, status, values))
    return rows


def print_report(rows, color):
    headers = ("Run ID", "Started (UTC)", "Status", "Input", "Output", "Reasoning", "Total")
    def number(value):
        count, incomplete = value
        return "—" if count is None else f"{count:,}" + ("*" if incomplete else "")
    formatted = [(run_id, started or "—", status or "—", *(number(v) for v in values)) for run_id, started, status, values in rows]
    widths = [max(len(str(row[i])) for row in [headers, *formatted]) for i in range(len(headers))]
    def line(row):
        return "  ".join(str(value).ljust(width) if i < 3 else str(value).rjust(width) for i, (value, width) in enumerate(zip(row, widths)))
    print("\nPython agent token usage per run")
    print(styled(line(headers), "1;36", color))
    print(styled("  ".join("─" * width for width in widths), "36", color))
    for row in formatted:
        print(line(row))
    if not rows:
        print("No runs found.")
    print("\nOutput excludes reasoning where the provider reports a breakdown. Total counts input and all output once.")
    print("— means unavailable; * indicates a partial subtotal. Anthropic input includes reported cache reads and writes.")
    print("Totals cover recorded responses only; failed or unreported requests may have additional usage.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB_PATH, help="Agent SQLite database (or ROBOT_NEWS_COST_DB)")
    parser.add_argument("--no-color", action="store_true", help="Disable terminal colors")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        parser.exit(1, f"Cost database not found: {args.db}\nRun the news agent first or specify --db.\n")
    try:
        with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
            rows = report_rows(db)
    except sqlite3.Error as exc:
        parser.exit(1, f"Could not read cost database: {exc}\n")
    color = sys.stdout.isatty() and not args.no_color and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
    print_report(rows, color)


if __name__ == "__main__":
    main()
