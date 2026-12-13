"""Portfolio risk: where the money is, where the risk is

The account's holdings priced back a year against their cost, the worst drawdown
marked on the line, each holding's share of the book's daily swings beside its share
of the money, beta to SPY, and the spread of the book's daily moves. Prices stay live.

Shows: App, ui.html, portfolio.positions(), data.candles(source="historical"), while25.page (line_chart ref and marks, bars, strip, histogram, table with spark).
"""
from datetime import datetime, timezone
from statistics import fmean, pstdev
import while25
from while25 import App, on, ui
from while25 import page as pg

BENCH = "EQ:US:SPY"

ui.panel("portfolio_risk", "Portfolio risk")
ui.layout(ui.html("view"))


def rets(xs):
    return [(b / a - 1) * 100 for a, b in zip(xs, xs[1:])]


def cov(a, b):
    ma, mb = fmean(a), fmean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / len(a)


class PortfolioRisk(App):
    id = "portfolio_risk"

    def on_start(self, ctx):
        self.pos = [p for p in while25.portfolio.positions() if float(p["quantity"]) > 0]
        self.hist = {}
        for k in [p["instrument_key"] for p in self.pos] + [BENCH]:
            self.hist[k] = while25.data.candles(k, "1D", limit=253, source="historical")
        keys = [p["instrument_key"] for p in self.pos]
        qs = dict(zip(keys, while25.data.quotes(keys)))
        self.last = {k: (qs[k] or {}).get("ltp") or float(p["last_price"]) for k, p in zip(keys, self.pos)}
        self.prev = {k: (qs[k] or {}).get("prev_close") for k in keys}
        for p in self.pos:
            while25.subscribe(p["instrument_key"], on_tick=self.on_price)
        self.draw(ctx)

    def on_price(self, ctx, tick):
        self.last[tick["symbol"]] = tick["ltp"]

    @on.schedule(every="1s")
    def draw(self, ctx):
        if not self.pos:
            return while25.ui.push("view", pg.page("No holdings to analyse", code="RISK"))
        n = min(len(self.hist[p["instrument_key"]]) for p in self.pos)
        q = {p["instrument_key"]: float(p["quantity"]) for p in self.pos}
        closes = {k: [r["close"] for r in self.hist[k][-n:]] for k in q}
        book = [sum(q[k] * closes[k][i] for k in q) for i in range(n)]     # today's holdings, held back a year
        live = sum(q[k] * self.last[k] for k in q)
        cost = sum(q[p["instrument_key"]] * float(p["average_price"]) for p in self.pos)
        r_book = rets(book)
        r = {k: rets(closes[k]) for k in q}
        r_b = rets([x["close"] for x in self.hist[BENCH][-n:]])
        var = cov(r_book, r_book) or 1
        weight = {k: q[k] * self.last[k] / live for k in q}
        risk = {k: weight[k] * cov(r[k], r_book) / var for k in q}            # shares of the book's variance
        beta = cov(r_book, r_b) / (cov(r_b, r_b) or 1)
        peak = dd = 0.0
        pk_i = tr_i = best_pk = 0
        for i, v in enumerate(book):
            if v > peak:
                peak, pk_i = v, i
            if v / peak - 1 < dd:
                dd, tr_i, best_pk = v / peak - 1, i, pk_i
        name = lambda k: k.split(":")[-1]
        top = max(risk, key=risk.get)
        day_pct = {k: (self.last[k] / self.prev[k] - 1) * 100 if self.prev.get(k) else None for k in q}
        months = [datetime.fromtimestamp(x["time"] / 1000, timezone.utc).strftime("%b") for x in self.hist[self.pos[0]["instrument_key"]][-n:]]
        rows = [(name(k), int(q[k]), pg.fig(next(float(p["average_price"]) for p in self.pos if p["instrument_key"] == k)),
                 pg.fig(self.last[k]), pg.fig(day_pct[k], 2, sign=True, pct=True),
                 pg.fig(q[k] * self.last[k] - q[k] * next(float(p["average_price"]) for p in self.pos if p["instrument_key"] == k), 0, sign=True),
                 pg.fig(weight[k] * 100, 1, pct=True), pg.fig(risk[k] * 100, 1, pct=True), pg.spark(closes[k][-60:]))
                for k in sorted(q, key=lambda k: -weight[k])]
        while25.ui.push("view", pg.page(
            f"{name(top)} carries {risk[top]*100:.0f}% of the risk on {weight[top]*100:.0f}% of the money",
            pg.kpis(pg.kpi("Holdings value", pg.fig(live, 0), f"cost {cost:,.0f}"),
                    pg.kpi("Open P&L", pg.fig(live - cost, 0, sign=True), f"{(live / cost - 1) * 100:+.1f}% on cost"),
                    pg.kpi("Volatility", pg.fig(pstdev(r_book) * 252 ** 0.5, 1, pct=True), "annualised, 1 year"),
                    pg.kpi("Max drawdown", pg.fig(dd * 100, 1, sign=True, pct=True), "worst fall from a peak, 1 year"),
                    pg.kpi("Beta to SPY", pg.fig(beta, 2), "1.00 moves with the market")),
            pg.grid(pg.section("Book value, 1 year", pg.line_chart(
                        months, [book], ref=(cost, "cost"), d=0,
                        marks=[(best_pk, "peak", "up"), (tr_i, f"{dd*100:.0f}% drawdown", "down")]),
                        note="today's holdings priced back a year"),
                    pg.section("Risk share", pg.bars(sorted(((name(k), risk[k] * 100) for k in q), key=lambda x: -x[1]), d=1, pct=True),
                               note="share of the book's daily swings")
                    + pg.section("Money share", pg.strip([(name(k), weight[k]) for k in sorted(q, key=lambda k: -weight[k])])),
                    widths=(1.8, 1)),
            pg.grid(pg.section("Holdings", pg.table(["Symbol", "Qty", "Avg", "Last", "Day", "Open P&L", "Weight", "Risk", "60 days"], rows)),
                    pg.section("Daily moves of the book", pg.histogram(r_book, mark=(r_book[-1], f"last {r_book[-1]:+.2f}%")),
                               note=f"{len(r_book)} days · {sum(x > 0 for x in r_book)} up"),
                    widths=(1.8, 1)),
            code="RISK", sub="live prices · 1-year history", status="LIVE"))
