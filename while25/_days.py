"""Which trading day a bar belongs to: the one rule the runtime's coverage check
(missing days) and while25.backtest.sessions (grouping) share, so the two can never
date a bar differently. Stdlib only.

No session hours ride the wire, so an intraday series is split into trading
days by its own daily pauses (a CME evening belongs to the next day's session),
each dated by its close on the exchange's own clock; a round-the-clock market
("24/7") by UTC days; a daily bar carries its trading date (the engine stamps
it at UTC midnight of that date).
"""
from __future__ import annotations

from collections import deque
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple
from zoneinfo import ZoneInfo

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class _Unit(NamedTuple):
    t_open: int
    t_close: int


DAY_MS = 86_400_000
# A gap between two bars is a daily pause when it is at least DAY_PAUSE_MS
# long and no LONGER gap starts within DAY_PAUSE_LOOK_MS after it.
DAY_PAUSE_MS = 30 * 60_000
DAY_PAUSE_LOOK_MS = 12 * 3_600_000

#: The bar length of each interval history_span() checks. Weekly and monthly
#: bars are folded from daily ones by the engine: nothing of their own to check.
STEP_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000,
           "1h": 3_600_000, "1D": DAY_MS}

#: Every spelling the engine's interval parser takes,
#: to the one name bars are dated and gap-checked by. Case-sensitive like the
#: parser: "1m" is a minute, "1M" a month. A span asked as "1d" or "1440" was
#: served undated and every fill on it was refused CALENDAR_UNKNOWN.
_SPELLINGS = {"1m": ("1", "MINUTE_1"), "5m": ("5", "MINUTE_5"), "15m": ("15", "MINUTE_15"),
              "30m": ("30", "MINUTE_30"), "1h": ("1H", "60", "MINUTE_60", "HOUR_1"),
              "1D": ("1d", "1440", "DAY_1", "DAILY"), "1W": ("1w", "10080", "WEEK_1"),
              "1M": ("43200", "MONTH_1")}
NAMES = {s: name for name, spellings in _SPELLINGS.items() for s in (name, *spellings)}


def interval_name(interval: str) -> str:
    """The one name of an interval spelling; an unknown one as it is (the
    engine refuses it UNKNOWN_INTERVAL)."""
    return NAMES.get(interval, interval)


def utc_date(t_ms: int) -> date:
    """The UTC calendar date of an instant."""
    return (_EPOCH + timedelta(milliseconds=int(t_ms))).date()


def local_date(t_ms: int, tz: str) -> date:
    """The calendar date of an instant on clock `tz` (an IANA name)."""
    return (_EPOCH + timedelta(milliseconds=int(t_ms))).astimezone(ZoneInfo(tz)).date()


def _pauses(units: list[_Unit]) -> tuple[list[int], list[int]]:
    """What an instrument's bars show of its trading days:
    each unit's close, and the end of the trading day each unit belongs to —
    the close of the last unit before the next daily pause, 0 when none comes
    before the data ends.

    A gap between two units is a daily pause when it is at least
    DAY_PAUSE_MS long and no LONGER gap starts within DAY_PAUSE_LOOK_MS after
    it: MNQ's bars stop at 16:00 Central and start again at 17:00, a holiday's
    bars are not there, an early close's stop early, and a midday pause gives
    way to the day's close later the same day. A thinly traded contract's quiet
    hour can read as a pause, as it does on its chart."""
    n = len(units)
    closes = [u.t_close for u in units]
    gaps = [units[j + 1].t_open - closes[j] for j in range(n - 1)]
    pause = [False] * len(gaps)
    # The longest gap starting within the look-ahead after each gap, by a
    # sliding maximum walked from the end: the deque holds the window's
    # indices left to right with gaps rising, so its right end is the
    # longest; an index is dropped once a longer-or-equal gap starts before
    # it (it leaves the window first and can never be the longest).
    window: deque[int] = deque()
    for j in range(len(gaps) - 1, -1, -1):
        k = j + 1
        if k < len(gaps):
            while window and gaps[window[0]] <= gaps[k]:
                window.popleft()
            window.appendleft(k)
        while window and closes[window[-1]] > closes[j] + DAY_PAUSE_LOOK_MS:
            window.pop()
        longer_ahead = bool(window) and gaps[window[-1]] > gaps[j]
        pause[j] = gaps[j] >= DAY_PAUSE_MS and not longer_ahead
    ends = [0] * n
    end = 0
    for i in range(n - 1, -1, -1):
        if i < len(pause) and pause[i]:
            end = closes[i]
        ends[i] = end
    return closes, ends


def bar_days(times: list[int], interval_ms: int, round_the_clock: bool,
             tz: str) -> list[date]:
    """The trading day of each bar of an intraday series (bar open times,
    ascending), in order: by UTC day on a round-the-clock market, else by the
    series' own daily pauses, each day the date of its close on clock `tz`."""
    if not times:
        return []
    if round_the_clock:
        return [utc_date(t) for t in times]
    units = [_Unit(t, t + int(interval_ms)) for t in times]
    _closes, ends = _pauses(units)
    last = units[-1].t_close
    return [local_date((end or last) - 1, tz) for end in ends]


#: Bars that carry their trading date (the engine stamps it at UTC midnight).
DAILY = ("1D", "1W", "1M")


def trading_dates(times: list[int], interval: str, round_the_clock: bool,
                  tz: str) -> list[date]:
    """The exchange trading date of each bar (open times, ascending), in
    order: a daily, weekly or monthly bar its own UTC date, an intraday bar by
    bar_days(). KeyError for an interval with no known bar length."""
    if interval in DAILY:
        return [utc_date(t) for t in times]
    return bar_days(times, STEP_MS[interval], round_the_clock, tz)
