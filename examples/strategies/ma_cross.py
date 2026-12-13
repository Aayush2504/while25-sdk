"""MA cross: a 20/50-day crossover and its desk

The strategy buys when the 20-day average crosses above the 50-day and sells on
the cross down. Its desk shows the entry rule as a conditions block, then a picture:
price with both averages and every cross marked on it, and what followed each cross up.

Shows: Strategy, desk App, Bars, while25.emit / @on.signal, ui.conditions, ui.custom with while25.page.
"""
from datetime import datetime, timezone
from statistics import fmean
import while25
from while25 import App, Bars, Strategy, on, ui
from while25 import page as pg

SYMBOL = "EQ:US:AAPL"

ui.panel("ma_cross_desk", "MA cross")
ui.layout(ui.view("main"))                       # a desk is blocks; the picture rides in ui.custom


def day(bar):
    return datetime.fromtimestamp(bar["time_ms"] / 1000, timezone.utc)


def sma(xs, n):
    return [fmean(xs[i - n + 1:i + 1]) if i >= n - 1 else None for i in range(len(xs))]


class MaCrossDesk(App):                          # shows, never trades
    id = "ma_cross_desk"

    def on_start(self, ctx):
        while25.ui.push("main", {"blocks": [ui.conditions("Entry", [])]})

    @on.signal("ma_state", sender="ma_cross")
    def draw(self, ctx, s):
        c, f, sl = s["closes"], s["fast"], s["slow"]
        crosses = s["crosses"]                   # [(index, "up"|"down")]
        gap = (f[-1] / sl[-1] - 1) * 100
        after = [(s["labels"][i], (c[min(i + 20, len(c) - 1)] / c[i] - 1) * 100) for i, d in crosses if d == "up"]
        held = s["qty"] > 0
        title = (f"Long {s['qty']} since {s['entry_day']}: the 20-day is {gap:+.1f}% vs the 50-day" if held else
                 f"Flat: the 20-day is {abs(gap):.1f}% {'below' if gap < 0 else 'above'} the 50-day")
        pic = pg.page("",
            pg.kpis(pg.kpi("Position", f"{s['qty']} sh" if held else "Flat", f"entry {s['entry']:,.2f}" if held else "waiting for a cross up"),
                    pg.kpi("Last", pg.fig(c[-1]), ""),
                    pg.kpi("20-day vs 50-day", pg.fig(gap, 2, sign=True, pct=True), "the gap the rule watches"),
                    pg.kpi("Crosses up, 1 year", pg.fig(len(after), 0), f"{sum(r > 0 for _, r in after)} higher 20 days later")),
            pg.grid(pg.section("Price, averages and every cross", pg.line_chart(
                        s["months"], [c, f, sl], names=["close", "20-day", "50-day"],
                        levels=[(s["entry"], "entry", "amber")] if held else [],
                        marks=[(i, "cross up" if d == "up" else "cross down", "up" if d == "up" else "down") for i, d in crosses])),
                    pg.section("What followed each cross up", pg.bars(after, d=1, pct=True), note="return 20 days later"),
                    widths=(2.2, 1)))
        while25.ui.push("main", {"blocks": [
            ui.conditions("Entry", [ui.rule("20-day crosses above 50-day", f[-1], "crosses_above", sl[-1], prev=s["prev_fast"])]),
            ui.custom(title, html=pic),
        ]})


class MaCross(Strategy):
    id = "ma_cross"
    desk = MaCrossDesk
    line = Bars(SYMBOL, "1D", keep=260)

    def on_start(self, ctx):
        pos = while25.portfolio.my_position(SYMBOL)
        self.qty = int(pos["quantity"]) if pos else 0
        self.entry, self.entry_day = (float(pos["average_price"]), "deploy") if pos else (0.0, "")

    @on.bar(line)
    def bar(self, ctx, bar):
        c = self.line.closes
        f, s = sma(c, 20), sma(c, 50)
        if f[-2] is None or s[-2] is None:
            return
        if f[-2] <= s[-2] < f[-1] and self.qty == 0:
            while25.orders.buy(SYMBOL, 10, tag="ma_cross")
            self.qty, self.entry, self.entry_day = 10, bar["close"], day(bar).strftime("%d %b")
        elif f[-2] >= s[-2] > f[-1] and self.qty > 0:
            while25.orders.sell(SYMBOL, self.qty, tag="ma_cross")
            self.qty = 0
        rows = self.line.rows
        crosses = [(i, "up" if f[i] > s[i] else "down") for i in range(51, len(c))
                   if (f[i - 1] - s[i - 1]) * (f[i] - s[i]) < 0]
        while25.emit("ma_state", {"closes": c, "fast": f, "slow": s, "crosses": crosses, "prev_fast": f[-2],
                                  "labels": [day(r).strftime("%d %b") for r in rows],
                                  "months": [day(r).strftime("%b") for r in rows],
                                  "qty": self.qty, "entry": self.entry, "entry_day": self.entry_day})
