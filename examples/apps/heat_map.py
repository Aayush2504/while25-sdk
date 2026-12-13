"""Market heat: every name's move today, as a live heat map

A heat grid of each name's change against yesterday's close, coloured in steps to
full at +/-4%, beside each sector's average move and the up/down breadth. Ticks only
update state; one schedule redraws the page once a second, so a fast tape never floods it.

Shows: App, ui.html, while25.page (heat, bars, strip, kpis), subscribe(on_tick=), @on.schedule redraw.
"""
import while25
from while25 import App, on, ui
from while25 import page as pg

SECTORS = {   # swap in the user's names; one row of the map per sector
    "Tech": ["EQ:US:AAPL", "EQ:US:MSFT", "EQ:US:NVDA", "EQ:US:AMD"],
    "Communication": ["EQ:US:META", "EQ:US:GOOGL"],
    "Consumer": ["EQ:US:AMZN", "EQ:US:TSLA"],
    "Index": ["EQ:US:SPY", "EQ:US:QQQ", "EQ:US:IWM"],
}
KEYS = [k for ks in SECTORS.values() for k in ks]

ui.panel("heat_map", "Market heat")
ui.layout(ui.html("view"))


class HeatMap(App):
    id = "heat_map"

    def on_start(self, ctx):
        self.last, self.prev = {}, {}
        for k, q in zip(KEYS, while25.data.quotes(KEYS)):
            if q:
                self.last[k], self.prev[k] = q["ltp"], q["prev_close"]
            while25.subscribe(k, on_tick=self.on_price)   # ticks only update state
        self.draw(ctx)                                    # draw at once

    def on_price(self, ctx, tick):
        self.last[tick["symbol"]] = tick["ltp"]

    @on.schedule(every="1s")                              # one redraw a second, however fast ticks come
    def draw(self, ctx):
        chg = {k: (self.last[k] / self.prev[k] - 1) * 100 for k in self.last if self.prev.get(k)}
        if not chg:
            return while25.ui.push("view", pg.page("Waiting for prices", code="HEAT"))
        name = lambda k: k.split(":")[-1]
        up = sum(v > 0 for v in chg.values())
        best, worst = max(chg, key=chg.get), min(chg, key=chg.get)
        cells = [(name(k), chg[k], self.last[k]) for k in sorted(chg, key=chg.get, reverse=True)]
        sector = [(s, sum(chg[k] for k in ks if k in chg) / max(1, sum(k in chg for k in ks)))
                  for s, ks in SECTORS.items()]
        while25.ui.push("view", pg.page(
            f"{up} of {len(chg)} up: {name(best)} leads {chg[best]:+.1f}%, {name(worst)} lags {chg[worst]:+.1f}%",
            pg.kpis(pg.kpi("Advancing", pg.fig(up, 0, tone="up"), f"of {len(chg)} names"),
                    pg.kpi("Average move", pg.fig(sum(chg.values()) / len(chg), 2, sign=True, pct=True), "equal weight"),
                    pg.kpi("Best", name(best), pg.fig(chg[best], 2, sign=True, pct=True)),
                    pg.kpi("Worst", name(worst), pg.fig(chg[worst], 2, sign=True, pct=True))),
            pg.grid(pg.section("Every name today", pg.heat(cells, cols=4), note="change vs yesterday's close · full colour at ±4%"),
                    pg.section("By sector", pg.bars(sorted(sector, key=lambda r: r[1]), d=2, pct=True), note="average move")
                    + pg.section("Breadth", pg.strip([("Up", up / len(chg), "up"), ("Down", (len(chg) - up) / len(chg), "down")])),
                    widths=(1.7, 1)),
            code="HEAT", sub="live · redraws every second", status="LIVE"))
