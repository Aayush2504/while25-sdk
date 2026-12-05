"""Index breadth from daily closes, as pure functions

No platform calls: kept apart from main.py so it can be tested with plain lists and reused by
another plugin. `series` everywhere is {symbol: [(day, close), ...]} with the
days in order, oldest first.
"""


def sma(values, n):
    return None if n < 1 or len(values) < n else sum(values[-n:]) / n


def above_average(closes, n):
    """True / False for the last close against its n-day average; None with
    fewer than n closes (a member too new to say, never counted as below)."""
    avg = sma(closes, n)
    return None if avg is None else closes[-1] > avg


def at_extreme(closes, n):
    """"high" when the last close is the highest of the last n, "low" when
    the lowest, else None (None too with fewer than n closes)."""
    if len(closes) < n:
        return None
    window = closes[-n:]
    if closes[-1] >= max(window):
        return "high"
    if closes[-1] <= min(window):
        return "low"
    return None


def day_change(closes):
    """The last close's change from the one before, in percent, or None."""
    if len(closes) < 2 or not closes[-2]:
        return None
    return (closes[-1] - closes[-2]) / closes[-2] * 100


def pct(part, whole):
    return None if not whole else part / whole * 100


def snapshot(series, short=50, long=200, extreme=252):
    """Today's breadth over every member that has the history to say."""
    closes = {s: [c for _, c in rows] for s, rows in series.items() if rows}
    above_s = [v for v in (above_average(c, short) for c in closes.values()) if v is not None]
    above_l = [v for v in (above_average(c, long) for c in closes.values()) if v is not None]
    ext = [at_extreme(c, extreme) for c in closes.values()]
    changes = {s: day_change(c) for s, c in closes.items()}
    moved = [v for v in changes.values() if v is not None]
    return {"members": len(series), "with_data": len(closes),
            "above_short": pct(sum(above_s), len(above_s)),
            "above_long": pct(sum(above_l), len(above_l)),
            "new_highs": ext.count("high"), "new_lows": ext.count("low"),
            "advancing": pct(sum(1 for v in moved if v > 0), len(moved)),
            "changes": changes}


def above_history(series, n, days):
    """For each of the last `days` dates any member traded: the percent of
    members (with n days of history by then) closing above their n-day
    average. A list of (day, percent) pairs, oldest first."""
    dates = sorted({d for rows in series.values() for d, _ in rows})[-days:]
    out = []
    for day in dates:
        ups = total = 0
        for rows in series.values():
            closes = [c for d, c in rows if d <= day]
            v = above_average(closes, n) if closes and rows[len(closes) - 1][0] == day else None
            if v is not None:
                total += 1
                ups += v
        out.append((day, pct(ups, total)))
    return out


def leaders(changes, k=5):
    """The k best and k worst day changes: ([(symbol, pct)], [(symbol, pct)])."""
    known = sorted(((s, v) for s, v in changes.items() if v is not None), key=lambda x: x[1])
    return known[::-1][:k], known[:k]
