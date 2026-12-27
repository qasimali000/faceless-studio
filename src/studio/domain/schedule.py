"""Posting slots in the channel's own timezone."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def slots_between(days: list[int], times: list[str], tz: str, start: float, end: float) -> list[float]:
    zone = ZoneInfo(tz)
    day = datetime.fromtimestamp(start, zone).date()
    last = datetime.fromtimestamp(end, zone).date()
    found = []
    while day <= last:
        if day.weekday() in days:
            for value in times:
                hour, minute = map(int, value.split(":"))
                at = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone).timestamp()
                if start < at <= end:
                    found.append(at)
        day += timedelta(days=1)
    return sorted(set(found))


def next_free_slot(days: list[int], times: list[str], tz: str, taken: Iterable[float], now: float) -> float | None:
    busy = {round(t) for t in taken}
    for at in slots_between(days, times, tz, now + 60, now + 120 * 86400):
        if round(at) not in busy:
            return at
    return None
