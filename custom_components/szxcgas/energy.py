"""Convert dated portal usage into repeatable hourly statistics rows."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

PORTAL_TIMEZONE = ZoneInfo("Asia/Shanghai")


def merge_records(saved, incoming, today):
    """Keep completed days; repeat queries replace rather than add usage."""
    records = dict(saved)
    for day, value in incoming.items():
        if date.fromisoformat(day) < today:
            records[day] = value
    return dict(sorted(records.items()))


def statistics_rows(records):
    """Daily totals sit at 00:00 local time; no hourly profile is available."""
    if not records:
        return []
    rows = []
    total = Decimal(0)
    for day, value in sorted(records.items()):
        start = datetime.combine(date.fromisoformat(day), time(), PORTAL_TIMEZONE)
        # A baseline before every known day also updates an earlier initial
        # baseline when the portal later supplies older history.
        rows.append({"start": (start - timedelta(hours=1)).astimezone(timezone.utc),
                     "state": float(total), "sum": float(total)})
        total += Decimal(str(value))
        rows.append({"start": start.astimezone(timezone.utc),
                     "state": float(total), "sum": float(total)})
    return rows
