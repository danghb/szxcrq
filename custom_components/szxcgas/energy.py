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


def _tiered_day_cost(year_usage_before, value, tier1_limit, tier2_limit,
                     tier1_price, tier2_price, tier3_price):
    """Price one day by where it falls in the calendar-year tiers.

    A day that crosses a tier boundary is split across both prices.
    """
    remaining = Decimal(str(value))
    cursor = Decimal(str(year_usage_before))
    cost = Decimal(0)
    for limit, price in ((Decimal(str(tier1_limit)), tier1_price),
                         (Decimal(str(tier2_limit)), tier2_price),
                         (None, tier3_price)):
        if remaining <= 0:
            break
        if limit is None:
            portion = remaining
        else:
            portion = min(remaining, max(limit - cursor, Decimal(0)))
        cost += portion * Decimal(str(price))
        cursor += portion
        remaining -= portion
    return cost


def cost_statistics_rows(records, tier1_limit=400, tier2_limit=1000,
                         tier1_price=3.02, tier2_price=3.62,
                         tier3_price=4.53):
    """Cumulative tiered cost rows aligned with statistics_rows timestamps.

    Tiers reset every calendar year, but the imported cost sum keeps
    increasing across years so the Energy dashboard change stays correct.
    """
    if not records:
        return []
    rows = []
    total_cost = Decimal(0)
    year_usage = {}
    for day, value in sorted(records.items()):
        start = datetime.combine(date.fromisoformat(day), time(), PORTAL_TIMEZONE)
        rows.append({"start": (start - timedelta(hours=1)).astimezone(timezone.utc),
                     "state": float(total_cost), "sum": float(total_cost)})
        year = day[:4]
        before = year_usage.get(year, Decimal(0))
        total_cost += _tiered_day_cost(
            before, value, tier1_limit, tier2_limit,
            tier1_price, tier2_price, tier3_price)
        year_usage[year] = before + Decimal(str(value))
        rows.append({"start": start.astimezone(timezone.utc),
                     "state": float(total_cost), "sum": float(total_cost)})
    return rows
