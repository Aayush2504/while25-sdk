"""Dashboard pages, drawn for you: push `page(...)` to a `ui.html` slot.

Every function returns a piece of markup; `page()` joins them under one look:
black ground, a sans for words, a monospace for every number, amber for
structure, green/red only for gains/losses (always with + or -), and charts
whose labels never collide. You choose the finding and the pictures; the kit
draws them. Scripts never run in a page, so a live page is redrawn by pushing
`page(...)` again from the handler that got the new data.

    from while25 import page as pg
    while25.ui.push("view", pg.page("Down 362 today: NVDA cost 443",
        pg.kpis(pg.kpi("Equity", pg.fig(53050, 0)), pg.kpi("Day P&L", pg.fig(-362, 0, sign=True))),
        pg.grid(pg.section("Book value today", pg.line_chart(times, [book], ref=(prev, "yesterday's close"))),
                pg.section("Who moved it", pg.bars([("NVDA", -443), ("AAPL", 138)])), widths=(1.6, 1)),
        code="PORT", sub="11 Dec 14:05 ET", status="LIVE"))

Text you pass is escaped; only the kit's own pieces (and `Html(...)`) are markup.
"""
from __future__ import annotations

import html as _html
import math
from collections.abc import Iterable, Sequence
from typing import Any

__all__ = ["Html", "page", "kpis", "kpi", "grid", "section", "fig", "line_chart", "bars", "strip",
           "heat", "histogram", "range_bar", "scatter", "table", "spark", "note"]

UP, DN, AMBER, BLUE, WHITE, FG2 = "#3ddc97", "#ff4d4d", "#ff9f1c", "#4da3ff", "#f5f5f5", "#c9c9c9"
TONES = {"up": UP, "down": DN, "amber": AMBER, "blue": BLUE, "white": WHITE, "dim": FG2}
SERIES = [WHITE, AMBER, BLUE, "#9cc9ff", "#ffc266"]   # line order: main, then overlays
STRIP = [AMBER, "#c46f00", BLUE, "#2b6cb0", "#6b6b6b", "#454545"]   # all dark enough to carry white text


class Html(str):
    """Markup the kit trusts as-is. Anything else passed in is escaped."""


def _t(x: Any) -> str:
    return x if isinstance(x, Html) else _html.escape(str(x))


def _tone(t: str | None) -> str:
    return TONES.get(t or "", t or WHITE)


def _ok(v: Any) -> bool:
    try:
        return v is not None and math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


CSS = """
.w25p{--up:#3ddc97;--dn:#ff4d4d;--am:#ff9f1c;--bl:#4da3ff;--wh:#f5f5f5;--f2:#c9c9c9;--rule:#2a2a2a;
background:#000;color:var(--wh);font:500 13px/1.4 var(--font-prose,"Inter Variable",Inter,system-ui,sans-serif);
padding:12px 16px;min-height:100%;-webkit-font-smoothing:antialiased}
.w25p *{box-sizing:border-box;margin:0;padding:0;min-width:0}
.w25p .n{font-family:var(--font-mono,"IBM Plex Mono",ui-monospace,monospace);font-variant-numeric:tabular-nums;white-space:nowrap}
.w25p .up{color:var(--up)}.w25p .dn{color:var(--dn)}.w25p .am{color:var(--am)}.w25p .f2{color:var(--f2)}
.w25p .bar{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;border-bottom:2px solid var(--am);padding:2px 0 6px;margin-bottom:10px}
.w25p .bar .t{font-size:20px;font-weight:700;letter-spacing:-.015em}
.w25p .bar .c{background:var(--am);color:#fff;text-shadow:0 0 2px #000,0 0 1px #000;font-weight:800;font-size:12px;padding:1px 6px}
.w25p .bar .s{color:var(--f2);font-size:12px}.w25p .bar .st{margin-left:auto;font-weight:700;font-size:12px}
.w25p .sim{border:1px solid var(--am);color:var(--am);font-size:12px;font-weight:700;padding:0 4px}
.w25p .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));border-top:1px solid var(--rule);border-bottom:1px solid var(--rule)}
.w25p .kpi{padding:8px 12px;border-right:1px solid var(--rule)}.w25p .kpi:last-child{border-right:0}
.w25p .kpi .k{color:var(--am);font-size:13px;font-weight:600}
.w25p .kpi .v{font-size:28px;font-weight:600;line-height:1.15;margin-top:2px;letter-spacing:-.02em}
.w25p .kpi .d{font-size:12px;color:var(--f2);margin-top:2px}
.w25p .grid{display:grid;gap:16px 20px;margin-top:14px}
.w25p .sec h2{font-size:13px;font-weight:700;color:var(--am);border-bottom:1px solid var(--rule);padding-bottom:4px;margin-bottom:6px;display:flex;justify-content:space-between;gap:12px}
.w25p .sec h2 span{color:var(--f2);font-weight:500}
.w25p .sec+.sec,.w25p .grid+.sec{margin-top:16px}
.w25p .tw{overflow-x:auto}
.w25p table{width:100%;border-collapse:collapse}
.w25p th{color:var(--am);font-size:12px;font-weight:600;text-align:right;padding:3px 6px;border-bottom:1px solid var(--rule);white-space:nowrap}
.w25p td{padding:5px 6px;border-bottom:1px solid #1a1a1a;text-align:right}
.w25p th:first-child,.w25p td:first-child{text-align:left;font-weight:700}
.w25p .heat{display:grid;gap:2px}
.w25p .cell{padding:9px 10px;min-height:74px;display:flex;flex-direction:column;justify-content:space-between;color:#fff}
.w25p .cell .s{font-weight:700;font-size:15px}.w25p .cell .c{font-size:21px;font-weight:600}.w25p .cell .x{font-size:12px;opacity:.9}
.w25p .lg{display:flex;gap:2px;margin-top:6px}.w25p .lg div{flex:1;text-align:center;font-size:11.5px;color:#fff;padding:1px 0}
.w25p .note{color:var(--f2);font-size:12px;margin-top:6px}
.w25p svg{display:block;width:100%;height:auto}
.w25p svg text{font-family:var(--font-mono,"IBM Plex Mono",monospace);font-size:12px;paint-order:stroke;stroke:#000;stroke-width:4px;stroke-linejoin:round}
.w25p svg text.w{font-family:var(--font-prose,"Inter Variable",Inter,sans-serif);font-weight:600}
.w25p svg text.k{stroke:none}
@media(max-width:900px){.w25p .grid{grid-template-columns:1fr!important}}
"""


def page(title: str, *parts: str, code: str = "", sub: str = "", status: str = "",
         status_tone: str = "up", simulated: bool = False) -> Html:
    """The whole page. `title` states the finding ("Down 362 today: NVDA cost 443"), not
    the topic. `code`: a short amber tag (a ticker, PORT). `status`: e.g. "LIVE", "DOWNTREND"."""
    head = (f'<div class="bar">{f"<span class=c>{_t(code)}</span>" if code else ""}<span class="t">{_t(title)}</span>'
            f'{f"<span class=s>{_t(sub)}</span>" if sub else ""}{"<span class=sim>SIMULATED DATA</span>" if simulated else ""}'
            f'{f"<span class=st style=color:{_tone(status_tone)}>{_t(status)}</span>" if status else ""}</div>')
    head = head if (title or code) else ""   # a desk's custom block: no header, the block has a title
    return Html(f"<style>{CSS}</style><div class=\"w25p\">{head}{''.join(parts)}</div>")


def fig(x: Any, d: int = 2, *, sign: bool = False, pct: bool = False, tone: str | None = None,
        prefix: str = "") -> Html:
    """One number, in the number face. `sign=True` adds +/- and colours it green/red;
    absent or NaN prints a dash, never 0."""
    if not _ok(x):
        return Html('<span class="n f2">—</span>')
    v = float(x)
    body = f"{prefix}{abs(v) if sign else v:,.{d}f}{'%' if pct else ''}"
    if sign:
        body = ("+" if v > 0 else "−" if v < 0 else "") + body
        tone = tone or ("up" if v > 0 else "down" if v < 0 else None)
    return Html(f'<span class="n"{f" style=color:{_tone(tone)}" if tone else ""}>{body}</span>')


def kpi(label: str, value: Any, note: Any = "") -> Html:
    """A headline figure. `value`: a `fig(...)` (or text); `note`: one short line under it."""
    v = value if isinstance(value, Html) else fig(value) if _ok(value) else _t(value)
    return Html(f'<div class="kpi"><div class="k">{_t(label)}</div><div class="v">{v}</div>'
                f'<div class="d">{_t(note)}</div></div>')


def kpis(*items: str) -> Html:
    return Html(f'<div class="kpis">{"".join(items)}</div>')


def grid(*cols: str, widths: Sequence[float] = ()) -> Html:
    """Columns side by side (stacked under 900px). `widths`: shares, e.g. (1.6, 1)."""
    w = " ".join(f"{x}fr" for x in (widths or [1] * len(cols)))
    return Html(f'<div class="grid" style="grid-template-columns:{w}">{"".join(f"<div>{c}</div>" for c in cols)}</div>')


def section(title: str, *body: str, note: str = "") -> Html:
    """A titled block: amber title, a quiet note on the right, then its picture or table."""
    return Html(f'<div class="sec"><h2>{_t(title)}<span>{_t(note)}</span></h2>{"".join(body)}</div>')


def note(text: str) -> Html:
    return Html(f'<div class="note">{_t(text)}</div>')


def _ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    raw = (hi - lo) / max(n, 1)
    if raw <= 0:
        return [lo]
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    return [k * step for k in range(math.ceil(lo / step), math.floor(hi / step) + 1)]


def _stack(ys: list[float], gap: float) -> list[float]:
    """Push label rows apart (top to bottom) so none overlaps the one above it."""
    out: list[float] = []
    for y in ys:
        out.append(max(y, out[-1] + gap) if out else y)
    return out


def line_chart(x: Sequence[Any], series: Sequence[Sequence[Any]], *, names: Sequence[str] = (),
               colors: Sequence[str] = (), ref: tuple[float, str] | None = None,
               levels: Iterable[tuple[float, str, str]] = (), marks: Iterable[tuple[int, str, str]] = (),
               volume: Sequence[Any] | None = None, height: int = 300, width: int = 1000, d: int = 2) -> Html:
    """A price/value chart with everything ON it.

    `x`: one label per point ("Jun", "10:00"); a label is drawn where it changes.
    `series[0]` is the main line (white, last value tagged on the right); the rest are
    overlays (amber, blue...). `ref=(value, label)`: a dashed amber line, the gap to the
    main line shaded red/green (yesterday's close, cost). `levels`: [(price, "R1 443", "down")]
    dashed and tagged at the right edge. `marks`: [(index, "+4.8%", "up"|"down")] arrows on the
    main line (biggest days, entries, exits). `volume`: bars under the chart."""
    main = [float(v) if _ok(v) else None for v in series[0]]
    n = len(main)
    if n < 2 or not any(v is not None for v in main):
        return Html('<div class="note">No data yet.</div>')
    levels, marks = list(levels), list(marks)
    vals = [v for s in series for v in s if _ok(v)] + [p for p, _, _ in levels] + ([ref[0]] if ref else [])
    lo, hi = min(map(float, vals)), max(map(float, vals))
    pad = (hi - lo) * 0.06 or abs(hi) * 0.01 or 1
    lo, hi = lo - pad, hi + pad
    L, R, T = 8, 92, 14
    vh = 70 if volume else 0
    H = height
    X = lambda i: L + i * (width - L - R) / (n - 1)  # noqa: E731
    Y = lambda v: T + (hi - v) / (hi - lo) * (H - T - 8)  # noqa: E731
    out = []
    # right-edge tags: levels + last value, stacked so they never collide
    last_i = max(i for i, v in enumerate(main) if v is not None)
    tags = [(float(p), str(lab), _tone(t), False) for p, lab, t in levels] + [(main[last_i], f"{main[last_i]:,.{d}f}", AMBER, True)]
    tags.sort(key=lambda t: Y(t[0]))
    tys = _stack([Y(t[0]) for t in tags], 19)
    for v in _ticks(lo, hi):
        y = Y(v)
        out.append(f'<line x1="{L}" x2="{width-R}" y1="{y:.1f}" y2="{y:.1f}" stroke="#1a1a1a"/>')
        if all(abs(y - ty) > 14 for ty in tys):
            out.append(f'<text x="{width-R+6}" y="{y+4:.1f}" fill="#8f8f8f">{v:,.{max(0, d-2) if hi-lo > 50 else d}f}</text>')
    pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(main) if v is not None)
    if ref:
        rv = float(ref[0]); col = DN if main[last_i] < rv else UP
        first = next(i for i, v in enumerate(main) if v is not None)
        out.append(f'<polygon points="{X(first):.1f},{Y(rv):.1f} {pts} {X(last_i):.1f},{Y(rv):.1f}" fill="{col}" fill-opacity=".14"/>'
                   f'<line x1="{L}" x2="{width-R}" y1="{Y(rv):.1f}" y2="{Y(rv):.1f}" stroke="{AMBER}" stroke-dasharray="5 4"/>')
    for p, _, t in levels:
        out.append(f'<line x1="{L}" x2="{width-R}" y1="{Y(float(p)):.1f}" y2="{Y(float(p)):.1f}" stroke="{_tone(t)}" stroke-dasharray="5 4"/>')
    if volume:
        vm = max((float(v) for v in volume if _ok(v)), default=0) or 1
        for i, v in enumerate(volume):
            if _ok(v) and i < n and main[i] is not None:
                up = i == 0 or main[i - 1] is None or main[i] >= main[i - 1]
                h = float(v) / vm * (vh - 8)
                out.append(f'<rect x="{X(i)-2.5:.1f}" y="{H+vh-h:.1f}" width="5" height="{h:.1f}" fill="{UP if up else DN}" fill-opacity=".5"/>')
        out.append(f'<text x="{L}" y="{H+12}" class="w" fill="#8f8f8f">volume</text>')
    for k, s in enumerate(series[1:], 1):
        c = colors[k] if k < len(colors) else SERIES[k % len(SERIES)]
        p2 = " ".join(f"{X(i):.1f},{Y(float(v)):.1f}" for i, v in enumerate(s) if _ok(v))
        out.append(f'<polyline points="{p2}" fill="none" stroke="{c}" stroke-width="1.5"/>')
    out.append(f'<polyline points="{pts}" fill="none" stroke="{colors[0] if colors else WHITE}" stroke-width="2"/>')
    for i, text, t in marks:
        if 0 <= i < n and main[i] is not None:
            c, up = _tone(t), t == "up"
            y = Y(main[i])
            arrow = f"M{X(i):.1f},{y-8:.1f} l-5,-8 h10z" if up else f"M{X(i):.1f},{y+8:.1f} l-5,8 h10z"
            ly = max(12.0, y - 20) if up else min(H - 4.0, y + 30)
            out.append(f'<path d="{arrow}" fill="{c}"/><text x="{X(i):.1f}" y="{ly:.1f}" text-anchor="middle" fill="{c}">{_t(text)}</text>')
    if ref:   # the ref label goes where the main line is not
        rv, span = float(ref[0]), max(2, int(200 / ((width - L - R) / (n - 1))))
        ry = Y(rv)
        lx, ly = L + 4, ry - 7
        for i in range(0, max(1, n - span)):
            seg = [Y(v) for v in main[i:i + span] if v is not None]
            spot = next((dy for dy, a, b in ((-7, -22, 0), (16, 2, 24)) if all(not (ry + a < y < ry + b) for y in seg)), None)
            if spot is not None:
                lx, ly = X(i) + 4, ry + spot
                break
        out.append(f'<text x="{lx:.1f}" y="{ly:.1f}" class="w" fill="{AMBER}">{_t(ref[1])} {rv:,.{d}f}</text>')
    for (p, lab, c, is_last), ty in zip(tags, tys):
        if is_last:
            out.append(f'<rect x="{width-R+2}" y="{ty-10:.1f}" width="{R-4}" height="20" fill="{AMBER}"/>'
                       f'<text x="{width-R+6}" y="{ty+4:.1f}" fill="#fff" stroke-width="2.5" font-weight="700">{_t(lab)}</text>')
        else:
            out.append(f'<rect x="{width-R+2}" y="{ty-9:.1f}" width="{R-4}" height="17" fill="#000" stroke="{c}"/>'
                       f'<text class="k" x="{width-R+6}" y="{ty+4:.1f}" fill="{c}">{_t(lab)}</text>')
    shown, last_x = 0, -999.0
    for i in range(n):
        if (i == 0 or str(x[i]) != str(x[i - 1])) and X(i) - last_x > 60:
            out.append(f'<text x="{X(i):.1f}" y="{H+vh+16}" class="w" fill="{FG2}">{_t(x[i])}</text>')
            last_x, shown = X(i), shown + 1
    legend = ""
    if names:
        legend = '<div class="note">' + " · ".join(
            f'<b style="color:{(colors[k] if k < len(colors) else SERIES[k % len(SERIES)])}">{_t(nm)}</b>' for k, nm in enumerate(names)) + "</div>"
    return Html(f'<svg viewBox="0 0 {width} {H+vh+22}">{"".join(out)}</svg>{legend}')


def bars(rows: Iterable[tuple[str, Any]], *, d: int = 0, pct: bool = False) -> Html:
    """Horizontal bars, one per row, sorted as given. With any negative value they
    diverge from a centre line: red left, green right (who moved the P&L)."""
    rows = [(str(k), float(v)) for k, v in rows if _ok(v)]
    if not rows:
        return note("No data yet.")
    mx = max(abs(v) for _, v in rows) or 1
    signed = any(v < 0 for _, v in rows)
    out = []
    for k, v in rows:
        w = abs(v) / mx * 100
        if signed:
            left = f'<div style="height:16px;width:{w:.0f}%;background:{DN}"></div>' if v < 0 else ""
            right = f'<div style="height:16px;width:{w:.0f}%;background:{UP}"></div>' if v > 0 else ""
            mid = (f'<div style="display:flex;justify-content:flex-end">{left}</div>'
                   f'<div style="border-left:1px solid #555">{right}</div>')
            cols = "96px 1fr 1fr 84px"
        else:
            mid = f'<div><div style="height:16px;width:{w:.0f}%;background:{AMBER}"></div></div>'
            cols = "96px 1fr 84px"
        out.append(f'<div style="display:grid;grid-template-columns:{cols};align-items:center;gap:6px;margin:6px 0">'
                   f'<b>{_t(k)}</b>{mid}<span style="text-align:right">{fig(v, d, sign=signed, pct=pct)}</span></div>')
    return Html("".join(out))


def strip(parts: Iterable[tuple[Any, ...]], *, rest: str = "") -> Html:
    """One bar split into shares (allocation, sector weight). Values are shares of the
    whole; `rest`: a label for what is left over (Cash). A part may carry a tone: ("Up", .55, "up")."""
    parts = [(str(p[0]), float(p[1]), _tone(p[2]) if len(p) > 2 else STRIP[i % len(STRIP)])
             for i, p in enumerate(parts) if _ok(p[1]) and float(p[1]) > 0]
    tot = sum(v for _, v, _ in parts)
    out = "".join(f'<div style="width:{v*100:.2f}%;background:{c};padding:3px 6px;color:#fff;text-shadow:0 0 2px #000,0 0 1px #000;font-weight:700;font-size:12px;white-space:nowrap;overflow:hidden">'
                  f'{_t(k)} <span class="n">{v*100:.0f}%</span></div>' for k, v, c in parts)
    if rest and tot < 1:
        out += f'<div style="flex:1;background:#1b1b1b;padding:3px 6px;font-size:12px;font-weight:700">{_t(rest)} <span class="n">{(1-tot)*100:.0f}%</span></div>'
    return Html(f'<div style="display:flex;gap:2px">{out}</div>')


def heat_color(pct: float, full: float = 4.0) -> str:
    """Heat fill: neutral near 0, deeper green/red to `full`% (capped so white text keeps 4.5:1)."""
    if not _ok(pct) or abs(pct) < 0.15:
        return "#1b1b1b"
    t = max(-1.0, min(1.0, pct / full))
    a = 0.2 + (0.5 if t >= 0 else 0.65) * abs(t)
    base = (0, 168, 107) if t >= 0 else (214, 40, 40)
    return "rgb(%d,%d,%d)" % tuple(int(c * a) for c in base)


def heat(cells: Iterable[tuple[str, Any, Any]], *, cols: int = 4, full: float = 4.0, legend: bool = True) -> Html:
    """A heat grid: [(name, change %, small line e.g. the price)]. Full colour at +/-`full`%."""
    out = "".join(f'<div class="cell" style="background:{heat_color(float(p) if _ok(p) else float("nan"), full)}"><div class="s">{_t(nm)}</div>'
                  f'<div class="c">{fig(p, 2, sign=True, pct=True, tone="white")}</div><div class="x">{sub if isinstance(sub, Html) else fig(sub) if _ok(sub) else _t(sub)}</div></div>'
                  for nm, p, sub in cells)
    lg = ""
    if legend:
        steps = [round(full * k / 4, 2) for k in range(-4, 5)]
        lg = '<div class="lg">' + "".join(f'<div class="n" style="background:{heat_color(v, full)}">{v:+g}%</div>' for v in steps) + "</div>"
    return Html(f'<div class="heat" style="grid-template-columns:repeat({cols},minmax(0,1fr))">{out}</div>{lg}')


def histogram(values: Iterable[Any], *, step: float = 0.5, lo: float | None = None, hi: float | None = None,
              mark: tuple[float, str] | None = None, unit: str = "%", width: int = 440, height: int = 160) -> Html:
    """How values spread (daily moves, trade returns). Green bins >= 0, red below.
    `mark=(value, "today +1.8%")` draws an amber line at one value."""
    vs = [float(v) for v in values if _ok(v)]
    if not vs:
        return note("No data yet.")
    lo = math.floor(min(vs) / step) * step if lo is None else lo
    hi = math.ceil(max(vs) / step) * step + step if hi is None else hi
    nb = max(1, int(round((hi - lo) / step)))
    cnt = [0] * nb
    for v in vs:
        cnt[min(nb - 1, max(0, int((v - lo) // step)))] += 1
    cm, bw = max(cnt) or 1, width / nb
    out = []
    for k, c in enumerate(cnt):
        h = c / cm * (height - 36)
        out.append(f'<rect x="{k*bw+1:.1f}" y="{height-20-h:.1f}" width="{bw-2:.1f}" height="{h:.1f}" fill="{UP if lo + k*step >= 0 else DN}"/>')
        if c:
            out.append(f'<text x="{k*bw+bw/2:.1f}" y="{height-24-h:.1f}" text-anchor="middle" fill="{FG2}">{c}</text>')
    every = max(1, nb // 8)
    for k in range(0, nb + 1, every):
        out.append(f'<text x="{k*bw:.1f}" y="{height-4}" text-anchor="middle" fill="#8f8f8f">{lo+k*step:{"+g" if unit == "%" else "g"}}{_t(unit)}</text>')
    if mark and _ok(mark[0]):
        mx = (float(mark[0]) - lo) / (hi - lo) * width
        out.append(f'<line x1="{mx:.1f}" x2="{mx:.1f}" y1="10" y2="{height-20}" stroke="{AMBER}" stroke-width="2"/>'
                   f'<text x="{mx+5:.1f}" y="16" class="w" fill="{AMBER}">{_t(mark[1])}</text>')
    return Html(f'<svg viewBox="-18 0 {width+36} {height}">{"".join(out)}</svg>')


def range_bar(lo: float, hi: float, value: float, *, marks: Iterable[tuple[float, str, str]] = (), d: int = 0) -> Html:
    """Where a value sits between a low and a high, with other marks above (20d, 50d)."""
    if not (_ok(lo) and _ok(hi) and _ok(value)) or hi <= lo:
        return note("No range yet.")
    P = lambda v: max(0.0, min(100.0, (float(v) - lo) / (hi - lo) * 100))  # noqa: E731
    ms = sorted(((P(v), lab, t) for v, lab, t in marks if _ok(v)), key=lambda m: m[0])
    xs = _stack([m[0] for m in ms], 9)
    tops = "".join(f'<div class="n" style="position:absolute;left:{min(x, 96):.1f}%;top:-4px;transform:translateX(-50%);font-size:11.5px;color:{_tone(t)}">{_t(lab)}</div>' for (_, lab, t), x in zip(ms, xs))
    return Html(f'<div style="position:relative;height:40px;margin:18px 4px 6px">'
                f'<div style="position:absolute;top:14px;left:0;right:0;height:6px;background:linear-gradient(90deg,{DN},#333 50%,{UP})"></div>{tops}'
                f'<div style="position:absolute;left:{P(value):.1f}%;top:8px;width:3px;height:18px;background:#fff;transform:translateX(-50%)"></div>'
                f'<div class="n f2" style="position:absolute;left:0;top:24px;font-size:11.5px">low {lo:,.{d}f}</div>'
                f'<div class="n f2" style="position:absolute;right:0;top:24px;font-size:11.5px">high {hi:,.{d}f}</div></div>')


def scatter(points: Iterable[tuple[Any, Any, str, str]], *, xlabel: str, ylabel: str, label_top: int = 12,
            unit: str = "%", width: int = 640, height: int = 340) -> Html:
    """Two measures per name: [(x, y, "NVDA", "up"|"down"|"dim")]. Zero lines cross the plot;
    the `label_top` points farthest from the centre are named (with halos, no collisions)."""
    pts = [(float(a), float(b), str(nm), t) for a, b, nm, t in points if _ok(a) and _ok(b)]
    if not pts:
        return note("No data yet.")
    L, R, T, B = 44, 12, 12, 30
    xa, xb = min(p[0] for p in pts + [(0, 0, "", "")]), max(p[0] for p in pts + [(0, 0, "", "")])
    ya, yb = min(p[1] for p in pts + [(0, 0, "", "")]), max(p[1] for p in pts + [(0, 0, "", "")])
    px, py = (xb - xa) * 0.08 or 1, (yb - ya) * 0.08 or 1
    xa, xb, ya, yb = xa - px, xb + px, ya - py, yb + py
    X = lambda v: L + (v - xa) / (xb - xa) * (width - L - R)  # noqa: E731
    Y = lambda v: T + (yb - v) / (yb - ya) * (height - T - B)  # noqa: E731
    out = [f'<line x1="{X(0):.1f}" x2="{X(0):.1f}" y1="{T}" y2="{height-B}" stroke="#555"/>',
           f'<line x1="{L}" x2="{width-R}" y1="{Y(0):.1f}" y2="{Y(0):.1f}" stroke="#555"/>']
    for v in _ticks(xa, xb, 6):
        out.append(f'<text x="{X(v):.1f}" y="{height-12}" text-anchor="middle" fill="#8f8f8f">{v:+g}{_t(unit)}</text>')
    for v in _ticks(ya, yb, 5):
        out.append(f'<text x="{L-6}" y="{Y(v)+4:.1f}" text-anchor="end" fill="#8f8f8f">{v:+g}{_t(unit)}</text>')
    out.append(f'<text x="{width-R}" y="{Y(0)-6:.1f}" text-anchor="end" class="w" fill="{FG2}">{_t(xlabel)} →</text>'
               f'<text x="{X(0)+6:.1f}" y="{T+10}" class="w" fill="{FG2}">↑ {_t(ylabel)}</text>')
    for a, b, _, t in pts:
        out.append(f'<circle cx="{X(a):.1f}" cy="{Y(b):.1f}" r="5" fill="{_tone(t)}" stroke="#000" stroke-width="2"/>')
    named = sorted(pts, key=lambda p: -(abs(p[0]) / (xb - xa) + abs(p[1]) / (yb - ya)))[:label_top]
    boxes: list[tuple[float, float, float, float]] = [(X(a) - 6, Y(b) - 6, X(a) + 6, Y(b) + 6) for a, b, _, _ in pts]
    hit = lambda bx: any(bx[0] < o[2] and o[0] < bx[2] and bx[1] < o[3] and o[1] < bx[3] for o in boxes)  # noqa: E731
    for a, b, nm, t in named:
        w = 8 * len(nm) + 4
        for dx, dy, anchor in ((9, 4, "start"), (-9, 4, "end"), (0, -10, "middle"), (0, 18, "middle")):
            x, y = X(a) + dx, Y(b) + dy
            x0 = x if anchor == "start" else x - w if anchor == "end" else x - w / 2
            bx = (x0, y - 11, x0 + w, y + 3)
            if not hit(bx):
                boxes.append(bx)
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" class="w" fill="{_tone(t)}">{_t(nm)}</text>')
                break
    return Html(f'<svg viewBox="0 0 {width} {height}">{"".join(out)}</svg>')


def spark(values: Sequence[Any], *, width: int = 120, height: int = 26) -> Html:
    """A tiny line for a table cell: green if it ends higher than it began, red if lower."""
    vs = [float(v) for v in values if _ok(v)]
    if len(vs) < 2:
        return Html("")
    lo, hi = min(vs), max(vs)
    sp = hi - lo or 1
    pts = " ".join(f"{i*width/(len(vs)-1):.1f},{height-2-(v-lo)/sp*(height-4):.1f}" for i, v in enumerate(vs))
    return Html(f'<svg viewBox="0 0 {width} {height}" style="width:{width}px;display:inline-block;vertical-align:middle">'
                f'<polyline points="{pts}" fill="none" stroke="{UP if vs[-1] >= vs[0] else DN}" stroke-width="1.5"/></svg>')


def table(head: Sequence[str], rows: Iterable[Sequence[Any]]) -> Html:
    """Exact numbers a trader copies. The first column is the name; numbers are
    right-aligned. Cells: text, a number, or a kit piece (`fig`, `spark`)."""
    th = "".join(f"<th>{_t(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c if isinstance(c, Html) else fig(c, 0 if isinstance(c, int) else 2) if _ok(c) and not isinstance(c, str) else _t(c)}</td>" for c in r) + "</tr>"
                 for r in rows)
    return Html(f'<div class="tw"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>')
