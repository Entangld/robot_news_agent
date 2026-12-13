"""Evaluate a supported VEVENT with the plan's IANA timezone."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    from dateutil.rrule import rrulestr
    from dateutil.tz import datetime_exists
except ImportError as exc:
    raise RuntimeError("Install scheduling dependencies with: pip install -r requirements.txt") from exc


def parse_event(event, timezone_name, anchor):
    if not isinstance(event, str) or len(event) > 16384:
        raise ValueError("Schedule must be a VEVENT string of at most 16,384 characters.")
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError("Schedule needs a valid IANA timezone.") from exc
    lines = event.replace("\r\n", "\n").strip().split("\n")
    if len(lines) < 3 or lines[0] != "BEGIN:VEVENT" or lines[-1] != "END:VEVENT":
        raise ValueError("Schedule must be an iCalendar VEVENT.")
    fields = {}
    for line in lines[1:-1]:
        if ":" not in line:
            raise ValueError("Invalid VEVENT property.")
        key, value = line.split(":", 1)
        name = key.split(";", 1)[0]
        if name not in ("DTSTART", "RRULE") or name in fields:
            raise ValueError("Only one DTSTART and one RRULE are supported; other VEVENT properties cannot be scheduled safely.")
        fields[name] = (key, value)
    if "RRULE" in fields and fields["RRULE"][0] != "RRULE":
        raise ValueError("Unsupported RRULE parameters.")
    if "RRULE" not in fields and "DTSTART" not in fields:
        raise ValueError("VEVENT requires DTSTART or RRULE.")
    recurrence = fields["RRULE"][1] if "RRULE" in fields else None
    rules = {}
    for item in recurrence.split(";") if recurrence else []:
        if "=" not in item:
            raise ValueError("Invalid RRULE.")
        key, value = item.split("=", 1)
        if key in rules:
            raise ValueError("Duplicate RRULE property.")
        rules[key] = value
    if recurrence and rules.get("FREQ") not in ("MINUTELY", "HOURLY", "DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        raise ValueError("Unsupported recurrence frequency for minute-based cron.")
    if rules.get("BYSECOND", "0") != "0":
        raise ValueError("Cron supports schedules only at whole-minute precision.")
    if "DTSTART" in fields:
        key, value = fields["DTSTART"]
        if key == "DTSTART":
            event_zone = timezone.utc if value.endswith("Z") else zone
        elif key.startswith("DTSTART;TZID=") and ";" not in key[len("DTSTART;TZID="):]:
            try:
                event_zone = ZoneInfo(key[len("DTSTART;TZID="):])
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("DTSTART has an invalid timezone.") from exc
            if value.endswith("Z"):
                raise ValueError("A UTC DTSTART cannot also have TZID.")
        else:
            raise ValueError("Unsupported DTSTART format.")
        try:
            start = datetime.strptime(value.removesuffix("Z"), "%Y%m%dT%H%M%S").replace(tzinfo=event_zone)
        except ValueError as exc:
            raise ValueError("DTSTART must be a full date and time.") from exc
        if start.second != 0 or not datetime_exists(start):
            raise ValueError("DTSTART must be an existing local time at whole-minute precision.")
    else:
        if rules.get("FREQ") in ("MINUTELY", "HOURLY") or "COUNT" in rules:
            raise ValueError("This recurrence needs DTSTART to preserve its start time.")
        # For wall-clock rules without DTSTART, anchor at installation. The
        # next occurrence is computed strictly after this instant.
        start = datetime.fromtimestamp(anchor, timezone.utc).astimezone(zone).replace(second=0, microsecond=0)
    if recurrence is None:
        return None, start.tzinfo, start
    try:
        return rrulestr(recurrence, dtstart=start), start.tzinfo, start
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"Unsupported or invalid RRULE: {exc}") from exc


def next_occurrence(event, timezone_name, after, anchor):
    recurrence, zone, start = parse_event(event, timezone_name, anchor)
    if recurrence is None:
        return start.timestamp() if start.timestamp() > after else None
    after_utc = datetime.fromtimestamp(after, timezone.utc)
    cursor = after_utc.astimezone(zone)
    for _ in range(10000):
        candidate = recurrence.after(cursor, inc=False)
        if candidate is None:
            return None
        if datetime_exists(candidate) and candidate.astimezone(timezone.utc) > after_utc:
            return candidate.timestamp()
        cursor = candidate
    raise ValueError("Could not find a valid schedule occurrence.")
