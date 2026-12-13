"""Local estimates based on recorded provider usage and versioned price snapshots."""
import contextvars
import datetime as dt
import json
import os
import re
import sqlite3
from pathlib import Path

ACTIVE = contextvars.ContextVar("robot_news_cost", default=None)
DB_PATH = Path(os.environ.get("ROBOT_NEWS_COST_DB", Path(__file__).resolve().parent / "db" / "news-costs.sqlite3"))


def connect(path=DB_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS run_events(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, timestamp TEXT NOT NULL, level TEXT NOT NULL, message TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS run_events_by_run ON run_events(run_id,id);
    CREATE TABLE IF NOT EXISTS cron_jobs(id TEXT PRIMARY KEY, page_id TEXT NOT NULL, interval_minutes INTEGER NOT NULL, timezone TEXT NOT NULL, next_due REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS cron_schedules(job_id TEXT PRIMARY KEY, event TEXT NOT NULL, anchor REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS prices(provider TEXT, model TEXT, fetched_at TEXT, details TEXT NOT NULL, PRIMARY KEY(provider,model));
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, started_at TEXT, status TEXT, published INTEGER, estimated_usd REAL, complete INTEGER);
    CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY, run_id TEXT, provider TEXT, model TEXT, usage_json TEXT, price_json TEXT, estimated_usd REAL, note TEXT);
    """)
    return db


def lookup(db, provider, model):
    names = [model, f"{provider}/{model}"]
    for name in names:
        row = db.execute("SELECT details FROM prices WHERE provider=? AND model=?", (provider, name)).fetchone()
        if row:
            return json.loads(row[0])
    return None


def estimate(provider, model, result, search, pricing):
    if provider == "deepseek":
        return None, "DeepSeek peak/off-peak pricing varies by time and public holidays; exact cost unavailable."
    if not pricing:
        return None, "Model price unavailable; run update_pricing.py."
    usage = result.get("usageMetadata") if provider == "gemini" else result.get("usage")
    if not isinstance(usage, dict):
        return None, "Provider did not report token usage."
    if provider == "gemini":
        inp = usage.get("promptTokenCount"); out = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0); cached = usage.get("cachedContentTokenCount", 0)
    else:
        inp = usage.get("input_tokens"); out = usage.get("output_tokens"); cached = usage.get("input_tokens_details", {}).get("cached_tokens", 0) if provider == "openai" else usage.get("cache_read_input_tokens", 0)
    if inp is None or out is None:
        return None, "Provider token counts incomplete."
    rates = pricing
    in_rate = rates.get("input_cost_per_token"); out_rate = rates.get("output_cost_per_token")
    if in_rate is None or out_rate is None:
        return None, "Input or output price unavailable."
    # Anthropic reports uncached input separately; OpenAI and Gemini include cached tokens in input.
    uncached = inp if provider == "anthropic" else max(0, inp - cached)
    cache_rate = rates.get("cache_read_input_token_cost", rates.get("input_cost_per_token_cache_hit"))
    if cached and cache_rate is None:
        return None, "Cached input price unavailable."
    cost = uncached * in_rate + out * out_rate + cached * (cache_rate or 0)
    if provider == "anthropic":
        creation = usage.get("cache_creation_input_tokens", 0)
        if creation:
            return None, "Cache creation pricing requires its TTL breakdown."
    notes = []
    thresholds = [int(m.group(1)) * 1000 for key in rates for m in [re.search(r"cost.*above_(\d+)k_tokens", key)] if m]
    if thresholds and inp > min(thresholds):
        return None, "Context-dependent rate applies; exact tier calculation is unavailable."
    if any("above_" in key and "cost" in key for key in rates) and not thresholds:
        notes.append("Context-dependent rates may differ")
    if search:
        if provider == "openai":
            count = sum(1 for item in result.get("output", []) if item.get("type") == "web_search_call")
            rate = rates.get("search_context_cost_per_query")
            if isinstance(rate, dict): rate = rate.get("search_context_size_medium")
        elif provider == "anthropic":
            count = usage.get("server_tool_use", {}).get("web_search_requests")
            rate = rates.get("search_context_cost_per_query")
            if isinstance(rate, dict): rate = rate.get("search_context_size_medium")
        else:
            metadata = result.get("candidates", [{}])[0].get("groundingMetadata", {})
            queries = metadata.get("webSearchQueries")
            count = len([q for q in queries if q]) if isinstance(queries, list) and model.startswith("gemini-3") else (1 if metadata else None)
            rate = rates.get("search_context_cost_per_query")
            if isinstance(rate, dict): rate = rate.get("search_context_size_medium")
        if count is None or (count and rate is None):
            return None, "Search usage or price unavailable."
        cost += count * (rate or 0)
        if provider == "gemini" and count: notes.append("Search estimated at list rate; shared free allowances excluded")
    return cost, "; ".join(notes)


def record(provider, model, result, search):
    tracker = ACTIVE.get()
    if tracker is None:
        return
    try:
        pricing = lookup(tracker["db"], provider, model)
        cost, note = estimate(provider, model, result, search, pricing)
        usage = result.get("usageMetadata") if provider == "gemini" else result.get("usage")
        tracker["db"].execute("INSERT INTO usage(run_id,provider,model,usage_json,price_json,estimated_usd,note) VALUES(?,?,?,?,?,?,?)", (tracker["id"], provider, model, json.dumps(usage), json.dumps(pricing), cost, note))
        tracker["db"].commit()
    except Exception as exc:
        tracker["error"] = True
        print(f"Cost tracking could not record usage: {type(exc).__name__}")


def event(run_id, level, message):
    with connect() as db:
        db.execute("INSERT INTO run_events(run_id,timestamp,level,message) VALUES(?,?,?,?)", (run_id, dt.datetime.now(dt.timezone.utc).isoformat(), level, message[:2000]))


def start(run_id):
    db = connect(); db.execute("INSERT INTO runs VALUES(?,?,?,0,NULL,0)", (run_id, dt.datetime.now(dt.timezone.utc).isoformat(), "running")); db.commit()
    tracker = {"id": run_id, "db": db, "error": False}
    return tracker, ACTIVE.set(tracker)


def finish(tracker, token, published, status):
    ACTIVE.reset(token)
    db = tracker["db"]
    rows = db.execute("SELECT estimated_usd,note FROM usage WHERE run_id=?", (tracker["id"],)).fetchall()
    complete = bool(rows) and not tracker["error"] and all(cost is not None for cost, _ in rows)
    total = sum(cost for cost, _ in rows if cost is not None)
    db.execute("UPDATE runs SET status=?,published=?,estimated_usd=?,complete=? WHERE id=?", (status, published, total, int(complete), tracker["id"])); db.commit()
    agg = db.execute("SELECT SUM(estimated_usd),SUM(published) FROM runs WHERE complete=1").fetchone()
    print(f"Run cost: {'estimated ' if complete else 'partial / unknown; known subtotal '}${total:.6f} USD")
    if any(note for _, note in rows):
        for note in sorted({note for _, note in rows if note}): print(f"Cost note: {note}")
    excluded = db.execute("SELECT count(*) FROM runs WHERE complete=0 AND status<>'running'").fetchone()[0]
    if agg[1]: print(f"Average cost per published article (complete-cost runs): ${agg[0]/agg[1]:.6f} USD" + (f"; {excluded} incomplete-cost runs excluded" if excluded else ""))
    else: print("Average cost per published article: unavailable (no published articles with complete cost data).")
    db.close()
