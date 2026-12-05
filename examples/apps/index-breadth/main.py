"""Index breadth: how much of the S&P 500 or Nasdaq-100 is taking part

Pulls a year and a half of daily closes for every member of the chosen index
once a day, then shows the share of members above their 50- and 200-day
averages, new 52-week highs and lows, the day's advancers, and the five best
and worst members. Members come from the platform's dated index list, and the
panel says which date.

Shows: a plugin (plugin.toml + main.py + lib/), App, Enum input, universe() / universe_info(), historical(..., adjust="split") per member, @on.schedule, ui.row / ui.metric / ui.chart / ui.table / ui.text, vendored helpers imported as `from lib.breadth import ...`.
"""
from datetime import date, datetime, timedelta, timezone

import while25
from while25 import App, on, ui
from while25.inputs import Enum

from lib.breadth import above_history, leaders, snapshot

ui.panel("index_breadth", label="Index Breadth")
ui.layout(
    ui.text("source", "Members"),
    ui.row(ui.metric("above_50", "Above 50-day"), ui.metric("above_200", "Above 200-day"),
           ui.metric("advancing", "Advancing"), ui.metric("highs", "52-week highs"),
           ui.metric("lows", "52-week lows")),
    ui.chart("history", "% above 50-day, last 60 sessions"),
    ui.row(ui.table("best", "Best today"), ui.table("worst", "Worst today")),
)


def closes_by_day(rows):
    """[(day, close)] from vendor rows, oldest first."""
    return [(datetime.fromtimestamp(int(r["time"]) / 1000, timezone.utc).date(), r["close"])
            for r in rows]


def fmt(v):
    return None if v is None else round(v, 1)


class IndexBreadth(App):
    id = "index_breadth"
    label = "Index Breadth"
    version = "1.0.0"
    inputs = [Enum("index", choices=["sp500", "ndx100"], default="sp500")]

    def on_start(self, ctx):
        # Instance state, not module-level: a module is restarted without the
        # file being re-imported, so anything at module scope would carry over.
        self.loaded_on = None

    @on.schedule(every="30m")
    def refresh(self, ctx):
        if self.loaded_on == date.today():
            return
        index = while25.params["index"]
        info = while25.universe_info(index)
        members = while25.universe(index)
        start = (date.today() - timedelta(days=550)).isoformat()
        series, failed = {}, []
        for i, m in enumerate(members, 1):
            if not while25.alive():
                return                          # stopped mid-pull
            try:
                rows = while25.historical(m["canonical_id"], "1D", start=start, adjust="split")
                series[m["symbol"]] = closes_by_day(rows)
            except while25.While25Error as e:
                failed.append(f"{m['symbol']} ({e.code})")
            if i % 50 == 0:
                while25.ui.push("source", f"{info['name']}: loading {i} of {len(members)}")
        snap = snapshot(series)
        best, worst = leaders(snap["changes"])
        note = f"; no history for {len(failed)}: {', '.join(failed[:5])}" if failed else ""
        while25.ui.push("source", f"{info['name']}, {info['count']} members as of "
                                  f"{info['as_of']} ({info['source']}){note}")
        while25.ui.push("above_50", fmt(snap["above_short"]))
        while25.ui.push("above_200", fmt(snap["above_long"]))
        while25.ui.push("advancing", fmt(snap["advancing"]))
        while25.ui.push("highs", snap["new_highs"])
        while25.ui.push("lows", snap["new_lows"])
        while25.ui.push("history", [fmt(v) for _, v in above_history(series, 50, 60)])
        while25.ui.push("best", [{"symbol": s, "change %": fmt(v)} for s, v in best])
        while25.ui.push("worst", [{"symbol": s, "change %": fmt(v)} for s, v in worst])
        self.loaded_on = date.today()
