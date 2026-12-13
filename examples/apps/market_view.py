"""Market now: SPY's session, the movers and a live board

SPY's five-minute session against yesterday's close with its VWAP drawn on it and
the day's high and low marked, the biggest movers either way, breadth, and a board
of every name with its range, volume and today's line. Bars grow the chart; ticks the board.

Shows: App, ui.html, @on.bar 5m, subscribe(on_tick=), while25.page (line_chart overlay, bars, strip, table with spark).
"""
from datetime import datetime
from zoneinfo import ZoneInfo
import while25
from while25 import App, on, ui
from while25 import page as pg

INDEX = "EQ:US:SPY"
BOARD = ["EQ:US:SPY", "EQ:US:QQQ", "EQ:US:IWM", "EQ:US:AAPL", "EQ:US:MSFT", "EQ:US:NVDA",
         "EQ:US:AMD", "EQ:US:META", "EQ:US:GOOGL", "EQ:US:AMZN", "EQ:US:TSLA"]
ET = ZoneInfo("America/New_York")

ui.panel("market_view", "Market now")
ui.layout(ui.html("view"))


class MarketView(App):
    id = "market_view"

    def on_start(self, ctx):
        self.q = {k: q for k, q in zip(BOARD, while25.data.quotes(BOARD)) if q}
        self.last = {k: q["ltp"] for k, q in self.q.items()}
        self.day = {k: while25.data.candles(k, "5m", limit=78, source="historical") for k in BOARD}
        for k in BOARD:
            while25.subscribe(k, on_tick=self.on_price)
        self.draw(ctx)

    def on_price(self, ctx, tick):
        self.last[tick["symbol"]] = tick["ltp"]

    @on.bar(INDEX, "5m")
    def on_bar(self, ctx, bar):                       # the session chart grows bar by bar
        self.day[INDEX] = (self.day[INDEX] + [dict(bar, time=bar["time_ms"])])[-78:]

    @on.schedule(every="1s")
    def draw(self, ctx):
        chg = {k: (self.last[k] / self.q[k]["prev_close"] - 1) * 100 for k in self.q if self.q[k]["prev_close"]}
        name = lambda k: k.split(":")[-1]
        bars = self.day[INDEX]
        if not bars or INDEX not in chg:
            return while25.ui.push("view", pg.page("Waiting for the session", code="MKT"))
        closes = [b["close"] for b in bars]
        vw, pv, vol = [], 0.0, 0.0
        for b in bars:                                # VWAP: volume-weighted average price so far
            pv += (b["high"] + b["low"] + b["close"]) / 3 * b["volume"]
            vol += b["volume"]
            vw.append(pv / vol if vol else None)
        hi_i, lo_i = closes.index(max(closes)), closes.index(min(closes))
        hours = [datetime.fromtimestamp(b["time"] / 1000, ET).strftime("%H:00") for b in bars]
        up = sum(v > 0 for v in chg.values())
        movers = sorted(chg.items(), key=lambda kv: kv[1])
        side = "above" if self.last[INDEX] >= vw[-1] else "below"
        rows = [(name(k), pg.fig(self.last[k]), pg.fig(chg[k], 2, sign=True, pct=True),
                 pg.fig(self.q[k]["low"]), pg.fig(self.q[k]["high"]),
                 pg.fig(self.q[k]["volume"] / 1e6, 1) if self.q[k].get("volume") else "—",
                 pg.spark([b["close"] for b in self.day[k]]))
                for k in sorted(chg, key=chg.get, reverse=True)]
        while25.ui.push("view", pg.page(
            f"SPY {chg[INDEX]:+.2f}%, trading {side} VWAP; {up} of {len(chg)} up",
            pg.kpis(*[pg.kpi(name(k), pg.fig(self.last[k]), pg.fig(chg[k], 2, sign=True, pct=True)) for k in BOARD[:3]],
                    pg.kpi("Breadth", f"{up} / {len(chg) - up}", "up / down on the board")),
            pg.grid(pg.section("SPY today", pg.line_chart(
                        hours, [closes, vw], names=["SPY", "VWAP"], ref=(self.q[INDEX]["prev_close"], "prev close"),
                        marks=[(hi_i, "high", "up"), (lo_i, "low", "down")]), note="5-minute"),
                    pg.section("Movers", pg.bars([(name(k), v) for k, v in movers[:3] + movers[-3:]], d=2, pct=True),
                               note="vs yesterday's close")
                    + pg.section("Breadth", pg.strip([("Up", up / len(chg), "up"), ("Down", (len(chg) - up) / len(chg), "down")])),
                    widths=(1.8, 1)),
            pg.section("Board", pg.table(["Symbol", "Last", "Change", "Low", "High", "Volume (M)", "Today"], rows)),
            code="MKT", sub=datetime.now(ET).strftime("%d %b %H:%M ET"), status="LIVE"))
