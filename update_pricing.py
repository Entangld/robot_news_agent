#!/usr/bin/env python3
"""Refresh publicly available model price estimates without provider credentials."""
import argparse
import datetime as dt
import json
import urllib.request
import urllib.error
from pathlib import Path
from cost_tracking import connect, DB_PATH
from robot_news import tls_context

CATALOG = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
PROVIDERS = {"openai", "anthropic", "gemini", "deepseek"}

def update(db, catalog):
    timestamp = dt.datetime.now(dt.timezone.utc).isoformat()
    entries = [(v["litellm_provider"], name, timestamp, json.dumps(v, sort_keys=True)) for name, v in catalog.items()
               if isinstance(v, dict) and v.get("litellm_provider") in PROVIDERS and "input_cost_per_token" in v and "output_cost_per_token" in v]
    covered = {entry[0] for entry in entries}
    if covered != PROVIDERS:
        raise ValueError(f"Pricing catalog missing providers: {', '.join(sorted(PROVIDERS - covered))}")
    with db:
        db.executemany("INSERT INTO prices(provider,model,fetched_at,details) VALUES(?,?,?,?) ON CONFLICT(provider,model) DO UPDATE SET fetched_at=excluded.fetched_at,details=excluded.details", entries)
    return len(entries)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()
    req = urllib.request.Request(CATALOG, headers={"User-Agent": "RobotNewsPricing/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=tls_context()) as response:
            catalog = json.load(response)
    except urllib.error.URLError as exc:
        raise SystemExit(f"Could not securely fetch pricing: {exc.reason}. Install requirements.txt (including certifi) or configure SSL_CERT_FILE for your trusted CA.") from None
    with connect(args.db) as db:
        count = update(db, catalog)
    print(f"Updated {count} model price entries in {args.db}. Source: {CATALOG}")
    print("Community-maintained estimates; verify against provider billing. Search allowances and special rates may differ.")

if __name__ == "__main__":
    main()
