"""Trend scanner: five rules, scored, ranked and pictured

Each name in a list is scored on five daily rules (above its 50-day, a positive
20-day return, RSI between 50 and 70, volume 1.2x its average, a 20-day high). A
scatter places every name by trend and momentum, then a ranked table shows each figure.

Shows: App, ui.html, data.candles(source="historical"), RSI and ATR in plain Python, while25.page (scatter, bars, histogram, table).
"""
from statistics import fmean
import while25
from while25 import App, on, ui
from while25 import page as pg

UNIVERSE = ["EQ:US:AAPL", "EQ:US:MSFT", "EQ:US:NVDA", "EQ:US:AMD", "EQ:US:META", "EQ:US:GOOGL",
            "EQ:US:AMZN", "EQ:US:TSLA", "EQ:US:SPY", "EQ:US:QQQ", "EQ:US:IWM"]   # or a while25 universe
RULES = ["Above 50-day", "20-day return > 0", "RSI 50-70", "Volume 1.2x+", "20-day high"]

ui.panel("scanner", "Trend scanner")
ui.layout(ui.html("view"))


def rsi(c, n=14):
    g = [max(b - a, 0) for a, b in zip(c, c[1:])]
    l = [max(a - b, 0) for a, b in zip(c, c[1:])]
    ag, al = fmean(g[:n]), fmean(l[:n])
    for x, y in zip(g[n:], l[n:]):                    # Wilder smoothing
        ag, al = (ag * (n - 1) + x) / n, (al * (n - 1) + y) / n
    return 100 - 100 / (1 + ag / al) if al else 100.0


def scan(key):
    b = while25.data.candles(key, "1D", limit=120, source="historical")
    if len(b) < 60:
        return None
    c, v = [x["close"] for x in b], [x["volume"] for x in b]
    tr = [max(x["high"], p["close"]) - min(x["low"], p["close"]) for p, x in zip(b, b[1:])]
    s = {"key": key, "last": c[-1], "vs50": (c[-1] / fmean(c[-50:]) - 1) * 100,
         "r20": (c[-1] / c[-21] - 1) * 100, "rsi": rsi(c[-60:]),
         "volx": v[-1] / fmean(v[-21:-1]), "atr": fmean(tr[-14:]) / c[-1] * 100,
         "high20": c[-1] >= max(c[-20:]), "closes": c[-60:]}
    s["pass"] = [s["vs50"] > 0, s["r20"] > 0, 50 <= s["rsi"] <= 70, s["volx"] >= 1.2, s["high20"]]
    s["score"] = sum(s["pass"])
    return s


class Scanner(App):
    id = "scanner"

    def on_start(self, ctx):
        self.draw(ctx)

    @on.schedule(every="15m")                          # daily rules: a rescan every 15 minutes is plenty
    def draw(self, ctx):
        res = sorted((s for s in map(scan, UNIVERSE) if s), key=lambda s: (-s["score"], -s["r20"]))
        if not res:
            return while25.ui.push("view", pg.page("No data to scan", code="SCAN"))
        name = lambda s: s["key"].split(":")[-1]
        hits = [s for s in res if s["score"] >= 4]
        lead = res[0]
        tone = lambda s: "up" if s["score"] >= 4 else "amber" if s["score"] == 3 else "dim"
        rows = [(name(s), pg.fig(s["score"], 0, tone=tone(s)), pg.fig(s["last"]),
                 pg.fig(s["vs50"], 1, sign=True, pct=True), pg.fig(s["r20"], 1, sign=True, pct=True),
                 pg.fig(s["rsi"], 0), pg.fig(s["volx"], 2), pg.fig(s["atr"], 1, pct=True),
                 " ".join(r.split()[0] if ok else "·" for r, ok in zip(["50d", "mom", "RSI", "vol", "high"], s["pass"])),
                 pg.spark(s["closes"])) for s in res]
        while25.ui.push("view", pg.page(
            f"{len(hits)} of {len(res)} pass 4+ rules; {name(lead)} leads with {lead['score']}/5",
            pg.kpis(pg.kpi("Passing 4+", pg.fig(len(hits), 0, tone="up"), ", ".join(name(s) for s in hits) or "none"),
                    pg.kpi("Above 50-day", pg.fig(sum(s["pass"][0] for s in res), 0), f"of {len(res)}"),
                    pg.kpi("At a 20-day high", pg.fig(sum(s["high20"] for s in res), 0), f"of {len(res)}"),
                    pg.kpi("Median RSI", pg.fig(sorted(s["rsi"] for s in res)[len(res) // 2], 0), "14-day")),
            pg.grid(pg.section("Trend vs momentum", pg.scatter([(s["vs50"], s["r20"], name(s), tone(s)) for s in res],
                                                               xlabel="vs 50-day", ylabel="20-day return"),
                               note="green 4+ rules · amber 3"),
                    pg.section("How many pass each rule", pg.bars([(r, sum(s["pass"][i] for s in res))
                                                                    for i, r in enumerate(["50-day", "Momentum", "RSI", "Volume", "20d high"])]))
                    + pg.section("RSI spread", pg.histogram([s["rsi"] for s in res], step=10, lo=20, hi=90, unit="")),
                    widths=(1.6, 1)),
            pg.section("Ranked", pg.table(["Symbol", "Score", "Last", "vs 50d", "20d", "RSI", "Vol x", "ATR", "Rules met", "60 days"], rows),
                       note="rules: " + " · ".join(RULES)),
            code="SCAN", sub="daily bars · rescans every 15 min", status=f"{len(hits)} HITS", status_tone="amber"))
