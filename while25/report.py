"""House-style financial PDF reports.

    from while25 import report

    r = report.Report("Qualcomm (QCOM)", subtitle="Equity report",
                      source="Yahoo Finance", as_of="2026-09-27", currency="USD")
    r.summary("Qualcomm trades at **17.4x** earnings, below its five-year average.")
    r.metrics({"Price": 165.2, "Market cap": 1.8e11, "1Y return": -0.084},
              kinds={"Price": "money", "Market cap": "money", "1Y return": "pct"})
    r.section("Price")
    r.price_chart(prices)                  # a DataFrame with Close (and Volume)
    r.section("Financials")
    r.table(income, kinds={"Revenue": "money", "Net margin": "pct"}, title="Income statement")
    r.chart(monthly_returns, kind="bar", title="Monthly return", y="pct")
    path = r.save()                        # reports/qualcomm-qcom_2026-09-27.pdf

Every page carries the title, the as-of date and "Page X of Y"; the last page
names the source and says the report is not investment advice. A value the
source did not provide prints as "—", never as 0.

Needs reportlab, matplotlib and pandas (bundled in While25 Desktop; elsewhere
`pip install "while25[report]"`). They are imported when a report is SAVED, so
`import while25` stays dependency-free.
"""
from __future__ import annotations

import io
import math
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast
from xml.sax.saxutils import escape

__all__ = ["Report", "fmt"]

FONTS = Path(__file__).with_name("fonts")

# The platform's light theme — a report is printed, so it uses the paper palette.
INK, DIM, RULE, FILL, LINE = "#1A1714", "#6B6560", "#E0DCD6", "#F5F2EE", "#C8C2BA"
AMBER, GAIN, LOSS = "#B8860B", "#16A34A", "#DC2626"
SERIES = [AMBER, "#2F3B4C", "#6B8E9E", "#A06A4B", "#7C7F3A"]

MINUS = "−"          # a true minus sign: "−8.4%", not "-8.4%"
DASH = "—"                # the source did not provide it

_SYMBOLS = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£", "JPY": "¥", "CNY": "¥",
            "HKD": "HK$", "SGD": "S$", "AUD": "A$", "CAD": "C$"}
_KINDS = ("auto", "num", "int", "money", "pct", "x", "compact", "text")
# A reportlab Table sets Helvetica on every cell unless told otherwise — even
# cells that are styled paragraphs — so it would be embedded in every report.
_TABLE_FONT = ("FONTNAME", (0, 0), (-1, -1), "Inter-Regular")


# ── numbers ───────────────────────────────────────────────────────────────

def _absent(v: Any) -> bool:
    if v is None or (isinstance(v, str) and v.strip() == ""):
        return True
    if isinstance(v, float) and not math.isfinite(v):
        return True
    try:                                   # pandas NA / NaT without importing pandas
        return bool(v != v)
    except (TypeError, ValueError):
        return False


def _compact(v: float, decimals: int) -> str | None:
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(v) >= size:
            return f"{abs(v) / size:,.{decimals}f}{suffix}"
    return None


def _day_month_year(d: Any) -> str:
    """A date the way a desk writes it: "2 Oct 2026". The day comes from the
    date itself: strftime's "%-d" (day without a leading zero) is a Mac and
    Linux extension that Windows rejects, which crashed every report there."""
    return f"{d.day} {d.strftime('%b %Y')}"


def fmt(value: Any, kind: str = "auto", currency: str | None = None,
        decimals: int | None = None) -> str:
    """One value the way a desk writes it.

    kind: "money" (currency symbol; 1.8e11 -> $180.0B), "pct" (a FRACTION:
    -0.084 -> −8.4%), "x" (a multiple: 17.4x), "int", "num" (2 dp), "compact"
    (4.2B), "text", or "auto" (by type). Absent -> "—", negatives -> "−".
    """
    if kind not in _KINDS:
        raise ValueError(f"kind must be one of {', '.join(_KINDS)}; got {kind!r}")
    if _absent(value):
        return DASH
    if kind == "text" or isinstance(value, str):
        return str(value)
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (datetime, date)) or hasattr(value, "to_pydatetime"):
        return _day_month_year(value)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if kind == "auto":
        kind = "int" if float(v).is_integer() and not isinstance(value, float) else "num"
    sign = MINUS if v < 0 else ""
    a = abs(v)
    if kind == "pct":
        return f"{sign}{a * 100:,.{1 if decimals is None else decimals}f}%"
    if kind == "x":
        return f"{sign}{a:,.{1 if decimals is None else decimals}f}x"
    if kind == "int":
        return f"{sign}{a:,.0f}"
    if kind == "compact":
        whole = 0 if float(a).is_integer() else 2
        return sign + (_compact(a, 1 if decimals is None else decimals)
                       or f"{a:,.{whole if decimals is None else decimals}f}")
    if kind == "money":
        code = (currency or "").upper()
        symbol = _SYMBOLS.get(code, f"{code} " if code else "")
        body = _compact(a, 1 if decimals is None else decimals) or f"{a:,.{2 if decimals is None else decimals}f}"
        return f"{sign}{symbol}{body}"
    # num
    if decimals is None and 0 < a < 0.01:
        return f"{sign}{a:.3g}" if a >= 1e-4 else f"{sign}{a:.3g}"
    return f"{sign}{a:,.{2 if decimals is None else decimals}f}"


def _as_date(v: Any) -> str:
    if v is None:
        return _day_month_year(date.today())
    if isinstance(v, str):
        try:
            return _day_month_year(datetime.fromisoformat(v))
        except ValueError:
            return v
    return fmt(v)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "report"


def _stated_volume(pd: Any, df: Any, col: Any) -> Any:
    """The bars that state a volume, as numbers; None when none does. An
    absent volume (None, NaN, unreadable) is not drawn, never drawn as 0."""
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    return s if len(s) else None


def _dated(pd: Any, data: Any) -> Any:
    """Any price shape, indexed by real dates: a DatetimeIndex, a `date` column,
    or while25.data rows whose `time` is epoch MILLISECONDS. Read as the default
    nanoseconds, those chart as 1970."""
    df = (data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)).copy()
    cols = {str(c).lower(): c for c in df.columns}
    # The instant first: a history_span bar carries both, and its trading
    # `date` would stack a day's intraday bars on one point.
    if "time" in cols and pd.api.types.is_numeric_dtype(df[cols["time"]]):
        df = df.set_index(cols["time"])
        df.index = pd.to_datetime(df.index, unit="ms")
    elif "date" in cols:
        df = df.set_index(cols["date"])
        df.index = pd.to_datetime(df.index)
    elif not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)
    return df


def _markup(text: str) -> str:
    """Escape everything, then honour **bold** — text is data, never markup."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(str(text)))


# ── the report ────────────────────────────────────────────────────────────

class Report:
    """A report built block by block, rendered on save()."""

    def __init__(self, title: str, subtitle: str | None = None, *, source: str | None = None,
                 as_of: Any = None, currency: str | None = None, pagesize: str = "A4") -> None:
        self.title, self.subtitle, self.source = title, subtitle, source
        self.as_of = _as_date(as_of)
        self._as_of_raw = as_of
        self.currency = currency
        self.pagesize = pagesize
        self._blocks: list[tuple[str, dict[str, Any]]] = []

    # Everything below only records; rendering happens in save().
    def summary(self, text: str) -> None:
        """The lead: two or three sentences a reader could stop after."""
        self._blocks.append(("summary", {"text": text}))

    def section(self, title: str) -> None:
        self._blocks.append(("section", {"title": title}))

    def text(self, text: str) -> None:
        self._blocks.append(("text", {"text": text}))

    def bullets(self, items: list[str]) -> None:
        self._blocks.append(("bullets", {"items": list(items)}))

    def metrics(self, values: dict[str, Any], kinds: dict[str, str] | None = None) -> None:
        """The key figures, as tiles. `kinds` maps a label to a fmt() kind."""
        self._blocks.append(("metrics", {"values": dict(values), "kinds": kinds or {}}))

    def table(self, data: Any, kinds: dict[str, str] | None = None, title: str | None = None,
              max_rows: int | None = None) -> None:
        """A DataFrame, or a list of dicts. A named/non-range index becomes the first column."""
        self._blocks.append(("table", {"data": data, "kinds": kinds or {}, "title": title,
                                       "max_rows": max_rows}))

    def chart(self, data: Any, kind: str = "line", title: str | None = None,
              y: str = "num", height_mm: float = 62) -> None:
        """A Series (one line or bar set) or a DataFrame (one line per column)."""
        if kind not in ("line", "bar", "area"):
            raise ValueError("kind must be 'line', 'bar' or 'area'")
        self._blocks.append(("chart", {"data": data, "kind": kind, "title": title, "y": y,
                                       "height": height_mm}))

    def price_chart(self, prices: Any, title: str | None = "Price", height_mm: float = 78) -> None:
        """Close (line) over Volume (bars), from a DataFrame with a date index or `date` column."""
        self._blocks.append(("price", {"data": prices, "title": title, "height": height_mm}))

    def figure(self, fig: Any, title: str | None = None, height_mm: float | None = None) -> None:
        """Place a matplotlib Figure you drew yourself."""
        self._blocks.append(("figure", {"fig": fig, "title": title, "height": height_mm}))

    def _stamp(self) -> str:
        """The as-of date as YYYY-MM-DD for a file name; today when it is not a date."""
        v = self._as_of_raw
        if isinstance(v, (datetime, date)) or hasattr(v, "to_pydatetime"):
            return str(v.strftime("%Y-%m-%d"))
        if isinstance(v, str):
            try:
                return datetime.fromisoformat(v).strftime("%Y-%m-%d")
            except ValueError:
                pass
        return date.today().isoformat()

    def save(self, path: str | Path | None = None) -> str:
        """Render and write the PDF. Returns its absolute path."""
        if path is None:
            path = Path("reports") / f"{_slug(self.title)}_{self._stamp()}.pdf"
        out = Path(path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        _Renderer(self).render(out)
        return str(out)


# ── rendering (the only place the heavy libraries are imported) ───────────

def _need() -> Any:
    try:
        import matplotlib
        import pandas
        import reportlab  # noqa: F401
    except ImportError as exc:
        raise ImportError(
            f"while25.report needs reportlab, matplotlib and pandas ({exc.name} is missing). "
            "While25 Desktop bundles them; elsewhere: pip install \"while25[report]\"") from exc
    matplotlib.use("Agg")
    return pandas


class _Renderer:
    def __init__(self, rep: Report) -> None:
        self.rep = rep

    def render(self, out: Path) -> None:
        self.pd = _need()
        from reportlab.lib.pagesizes import A4, letter
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate

        self._fonts()
        self.mm = mm
        size = letter if self.rep.pagesize.lower() == "letter" else A4
        doc = SimpleDocTemplate(str(out), pagesize=size, leftMargin=18 * mm, rightMargin=18 * mm,
                                topMargin=22 * mm, bottomMargin=20 * mm,
                                title=self.rep.title, author="While25",
                                # Or every page opens in Helvetica: no ₹, and not ours.
                                initialFontName="Inter-Regular",
                                subject=self.rep.subtitle or "")
        # The frame pads 6 pt each side; sizing to doc.width overflowed the margin.
        self.width = doc.width - 12
        story = self._cover()
        for kind, args in self.rep._blocks:
            story += getattr(self, f"_{kind}")(**args)
        story += self._closing()
        doc.build(story, canvasmaker=self._canvas(size))

    # fonts and styles --------------------------------------------------------
    def _fonts(self) -> None:
        from matplotlib import font_manager
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        for name in ("Inter-Regular", "Inter-SemiBold", "Inter-Bold",
                     "IBMPlexMono-Regular", "IBMPlexMono-SemiBold"):
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(FONTS / f"{name}.ttf")))
            font_manager.fontManager.addfont(str(FONTS / f"{name}.ttf"))
        pdfmetrics.registerFontFamily("Inter", normal="Inter-Regular", bold="Inter-SemiBold",
                                      italic="Inter-Regular", boldItalic="Inter-SemiBold")

        def st(name: str, **kw: Any) -> Any:
            # bulletFontName too: its default is Helvetica, embedded even with no bullet.
            base: dict[str, Any] = dict(fontName="Inter-Regular", bulletFontName="Inter-Regular",
                                        fontSize=9.5, leading=14, textColor=INK)
            base.update(kw)
            return ParagraphStyle(name, **base)

        self.s = {
            "eyebrow": st("eyebrow", fontName="Inter-SemiBold", fontSize=7.5, leading=10,
                          textColor=AMBER),
            "title": st("title", fontName="Inter-Bold", fontSize=22, leading=27, spaceBefore=3),
            "meta": st("meta", fontSize=8.5, leading=12, textColor=DIM, spaceBefore=4),
            "lead": st("lead", fontSize=11, leading=16.5, spaceBefore=12, spaceAfter=4),
            "h": st("h", fontName="Inter-SemiBold", fontSize=12.5, leading=16, spaceBefore=16,
                    spaceAfter=6),
            "caption": st("caption", fontName="Inter-SemiBold", fontSize=8.5, leading=11,
                          textColor=INK, spaceBefore=8, spaceAfter=4),
            "body": st("body", spaceAfter=6),
            "small": st("small", fontSize=7.5, leading=10.5, textColor=DIM, spaceAfter=4),
            "figure": st("figure", fontName="IBMPlexMono-SemiBold", fontSize=14, leading=18),
            "label": st("label", fontName="Inter-SemiBold", fontSize=6.8, leading=9,
                        textColor=DIM),
            "th": st("th", fontName="Inter-SemiBold", fontSize=7.3, leading=9.5, textColor=DIM),
            "td": st("td", fontSize=8.3, leading=11),
            "tdn": st("tdn", fontName="IBMPlexMono-Regular", fontSize=8, leading=11,
                      alignment=2),
        }

    def _p(self, text: str, style: str, color: str | None = None,
           align: int | None = None) -> Any:
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import Paragraph
        s = self.s[style]
        if color or align is not None:
            over: dict[str, Any] = {"textColor": color or s.textColor,
                                    "alignment": s.alignment if align is None else align}
            s = ParagraphStyle(f"{style}-x", parent=s, **over)
        return Paragraph(text, s)

    # page furniture ----------------------------------------------------------
    def _canvas(self, size: tuple[float, float]) -> Any:
        from reportlab.pdfgen import canvas as rl_canvas
        rep, mm, width = self.rep, self.mm, size[0]

        def furniture(c: Any, total: int) -> None:
            n = c.getPageNumber()
            left, right = 18 * mm + 6, width - 18 * mm - 6
            c.saveState()
            if n > 1:
                c.setFont("Inter-SemiBold", 7.5)
                c.setFillColor(DIM)
                c.drawString(left, size[1] - 13 * mm, rep.title)
                c.drawRightString(right, size[1] - 13 * mm, f"As of {rep.as_of}")
                c.setStrokeColor(RULE)
                c.setLineWidth(0.6)
                c.line(left, size[1] - 15 * mm, right, size[1] - 15 * mm)
            c.setStrokeColor(RULE)
            c.setLineWidth(0.6)
            c.line(left, 13 * mm, right, 13 * mm)
            c.setFont("Inter-Regular", 7)
            c.setFillColor(DIM)
            c.drawString(left, 9 * mm, "While25  ·  For information only. Not investment advice.")
            c.drawRightString(right, 9 * mm, f"Page {n} of {total}")
            c.restoreState()

        class Numbered(rl_canvas.Canvas):
            """Two passes, so every page can say how many there are."""

            def __init__(self, *a: Any, **k: Any) -> None:
                super().__init__(*a, **k)
                self._pages: list[dict[str, Any]] = []

            def showPage(self) -> None:
                self._pages.append(dict(self.__dict__))
                cast(Any, self)._startPage()     # reportlab's own page reset

            def save(self) -> None:
                total = len(self._pages)
                for state in self._pages:
                    self.__dict__.update(state)
                    furniture(self, total)
                    super().showPage()
                super().save()

        return Numbered

    def _cover(self) -> list[Any]:
        from reportlab.platypus import HRFlowable
        rep = self.rep
        meta = [f"As of {rep.as_of}"]
        if rep.source:
            meta.append(f"Source: {escape(rep.source)}")
        if rep.currency:
            meta.append(f"Figures in {escape(rep.currency.upper())}")
        return [
            self._p(escape((rep.subtitle or "Report").upper()), "eyebrow"),
            self._p(escape(rep.title), "title"),
            self._p("  ·  ".join(meta), "meta"),
            HRFlowable(width="100%", thickness=1.2, color=AMBER, spaceBefore=10, spaceAfter=2),
        ]

    def _closing(self) -> list[Any]:
        rep = self.rep
        src = f"Figures come from {escape(rep.source)}, as of {rep.as_of}. " if rep.source else \
            f"Figures are as of {rep.as_of}. "
        return self._section("Sources and notes") + [
            self._p(src + "They may be delayed or later revised. "
                    f"{DASH} marks a value the source did not provide.", "small"),
            self._p("This report is for information only and is not investment advice, "
                    "an offer, or a solicitation to buy or sell any security. Past "
                    "performance does not indicate future results.", "small"),
        ]

    # blocks ------------------------------------------------------------------
    def _summary(self, text: str) -> list[Any]:
        return [self._p(_markup(text), "lead")]

    def _section(self, title: str) -> list[Any]:
        p = self._p(escape(title), "h")
        p.keepWithNext = True
        return [p]

    def _text(self, text: str) -> list[Any]:
        return [self._p(_markup(text), "body")]

    def _bullets(self, items: list[str]) -> list[Any]:
        from reportlab.platypus import ListFlowable, ListItem
        rows: list[Any] = [ListItem(self._p(_markup(i), "body"), leftIndent=12)
                           for i in items]
        return [ListFlowable(rows,
                             bulletType="bullet", start="•", bulletFontName="Inter-Regular",
                             bulletFontSize=7, bulletColor=AMBER, leftIndent=12)]

    def _metrics(self, values: dict[str, Any], kinds: dict[str, str]) -> list[Any]:
        from reportlab.platypus import Table, TableStyle
        cells = []
        for label, v in values.items():
            text = fmt(v, kinds.get(label, "auto"), currency=self.rep.currency)
            color = LOSS if isinstance(v, (int, float)) and not _absent(v) and v < 0 else INK
            cells.append([self._p(escape(label.upper()), "label"),
                          self._p(escape(text), "figure", color=color)])
        if not cells:
            return []
        per_row = 4 if len(cells) != 3 else 3
        rows = [cells[i:i + per_row] for i in range(0, len(cells), per_row)]
        rows[-1] += [["", ""]] * (per_row - len(rows[-1]))
        tile = [_TABLE_FONT, ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]
        grid = [[Table([[c[0]], [c[1]]], colWidths=[self.width / per_row - 20], style=tile)
                 if c[0] else ""
                 for c in row] for row in rows]
        t = Table(grid, colWidths=[self.width / per_row] * per_row, hAlign="LEFT")
        t.setStyle(TableStyle([
            _TABLE_FONT,
            ("BACKGROUND", (0, 0), (-1, -1), FILL),
            ("LINEAFTER", (0, 0), (-2, -1), 3, "#FFFFFF"),
            ("LINEBELOW", (0, 0), (-1, -2), 3, "#FFFFFF"),
            ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ]))
        from reportlab.platypus import Spacer
        return [Spacer(1, 8), t, Spacer(1, 4)]

    def _frame(self, data: Any) -> Any:
        pd = self.pd
        df = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
        if not isinstance(df.index, pd.RangeIndex):
            df = df.reset_index()
            if df.columns[0] in ("index", None):
                df = df.rename(columns={df.columns[0]: ""})
        return df

    def _table(self, data: Any, kinds: dict[str, str], title: str | None,
               max_rows: int | None) -> list[Any]:
        from reportlab.platypus import Table, TableStyle
        pd = self.pd
        head = [self._p(escape(title), "caption")] if title else []
        df = self._frame(data)
        if df.empty or len(df.columns) == 0:
            return head + [self._p("No data.", "small")]
        note = []
        if max_rows is not None and len(df) > max_rows:
            note = [self._p(f"Showing the first {max_rows} of {len(df):,} rows.", "small")]
            df = df.head(max_rows)
        numeric = {c: pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
                   for c in df.columns}
        rows = [[self._p(escape(str(c).upper()), "th", align=2 if numeric[c] else 0)
                 for c in df.columns]]
        for _, r in df.iterrows():
            row = []
            for c in df.columns:
                v = r[c]
                text = fmt(v, kinds.get(str(c), "auto"), currency=self.rep.currency)
                if numeric[c]:
                    neg = not _absent(v) and float(v) < 0
                    row.append(self._p(escape(text), "tdn", color=LOSS if neg else None))
                else:
                    row.append(self._p(escape(text), "td"))
            rows.append(row)
        widths = self._widths(df, numeric, [[p.text for p in r] for r in rows])
        t = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        style: list[Any] = [
            _TABLE_FONT,
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, LINE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, -1), (-1, -1), 0.6, RULE),
        ]
        style += [("BACKGROUND", (0, i), (-1, i), FILL) for i in range(2, len(rows), 2)]
        t.setStyle(TableStyle(style))
        return head + [t] + note

    def _widths(self, df: Any, numeric: Any, texts: list[list[str]]) -> list[float]:
        """Measured on the FORMATTED text — the raw value is not what prints."""
        from xml.sax.saxutils import unescape
        from reportlab.pdfbase.pdfmetrics import stringWidth
        want = []
        for j, c in enumerate(df.columns):
            font = "IBMPlexMono-Regular" if numeric[c] else "Inter-Regular"
            sample = [unescape(row[j]) for row in texts[:61]]
            w = max(stringWidth(s, font, 8.3) for s in sample) + 14
            want.append(min(max(w, 34), self.width * 0.45))
        total = sum(want)
        if total > self.width:
            return [w * self.width / total for w in want]
        text_cols = [i for i, c in enumerate(df.columns) if not numeric[c]] or [0]
        spare = (self.width - total) / len(text_cols)
        return [w + (spare if i in text_cols else 0) for i, w in enumerate(want)]

    # charts ------------------------------------------------------------------
    def _style(self) -> Any:
        import matplotlib as mpl
        return mpl.rc_context({
            "font.family": "Inter", "font.size": 7.5, "axes.edgecolor": LINE,
            "axes.linewidth": 0.6, "axes.labelcolor": DIM, "xtick.color": DIM,
            "ytick.color": DIM, "axes.spines.top": False, "axes.spines.right": False,
            "axes.grid": True, "grid.color": RULE, "grid.linewidth": 0.5, "axes.axisbelow": True,
            "xtick.major.size": 0, "ytick.major.size": 0, "figure.dpi": 100,
        })

    def _axis_fmt(self, y: str) -> Any:
        from matplotlib.ticker import FuncFormatter
        # A round tick reads "$300", not "$300.00".
        return FuncFormatter(lambda v, _: fmt(
            v, y, currency=self.rep.currency,
            decimals=0 if y == "pct" or (y != "compact" and float(v).is_integer()) else None))

    def _image(self, fig: Any, height_mm: float, title: str | None) -> list[Any]:
        import matplotlib.pyplot as plt
        from reportlab.platypus import Image, KeepTogether
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=220, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        buf.seek(0)
        img = Image(buf, width=self.width, height=height_mm * self.mm, kind="proportional")
        head = [self._p(escape(title), "caption")] if title else []
        return [KeepTogether(head + [img])]

    def _chart(self, data: Any, kind: str, title: str | None, y: str,
               height: float) -> list[Any]:
        import matplotlib.pyplot as plt
        pd = self.pd
        df = data.to_frame() if isinstance(data, pd.Series) else self._frame_like(data)
        if df.empty:
            return ([self._p(escape(title), "caption")] if title else []) + \
                [self._p("No data to chart.", "small")]
        with self._style():
            fig, ax = plt.subplots(figsize=(self.width / 72, height / 25.4))
            if kind == "bar" and df.shape[1] == 1:
                s = df.iloc[:, 0]
                ax.bar([str(i) for i in s.index], s.values, width=0.6,
                       color=[LOSS if v < 0 else GAIN for v in s.fillna(0).values])
                ax.axhline(0, color=LINE, linewidth=0.8)
            elif kind == "bar":
                df.plot.bar(ax=ax, color=SERIES[:df.shape[1]], width=0.75, legend=True, rot=0)
            else:
                for i, col in enumerate(df.columns):
                    color = SERIES[i % len(SERIES)]
                    ax.plot(df.index, df[col], color=color, linewidth=1.4, label=str(col))
                    if kind == "area":
                        ax.fill_between(df.index, df[col], alpha=0.12, color=color)
                if df.shape[1] > 1:
                    ax.legend(frameon=False, loc="upper left", ncol=min(4, df.shape[1]))
            ax.yaxis.set_major_formatter(self._axis_fmt(y))
            ax.grid(axis="x", visible=False)
            fig.tight_layout()
        return self._image(fig, height, title)

    def _frame_like(self, data: Any) -> Any:
        pd = self.pd
        if isinstance(data, dict):
            return pd.DataFrame(data)
        return data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)

    def _price(self, data: Any, title: str | None, height: float) -> list[Any]:
        import matplotlib.dates as mdates
        import matplotlib.pyplot as plt
        pd = self.pd
        df = self._frame_like(data)
        if df.empty:
            return ([self._p(escape(title), "caption")] if title else []) + \
                [self._p("No data to chart.", "small")]
        df = _dated(pd, df)
        cols = {str(c).lower().replace(" ", "_"): c for c in df.columns}
        close = next((cols[k] for k in ("close", "adj_close", "price", "last") if k in cols), None)
        if close is None or df[close].dropna().empty:
            return ([self._p(escape(title), "caption")] if title else []) + \
                [self._p("No data to chart.", "small")]
        volume: Any = cols.get("volume")
        volume = _stated_volume(pd, df, volume) if volume is not None else None
        with self._style():
            if volume is not None:
                fig, (ax, av) = plt.subplots(2, 1, figsize=(self.width / 72, height / 25.4),
                                             sharex=True, gridspec_kw={"height_ratios": [3.2, 1]})
            else:
                fig, ax = plt.subplots(figsize=(self.width / 72, height / 25.4))
                av = None
            s = df[close]
            ax.plot(df.index, s, color=AMBER, linewidth=1.4)
            ax.fill_between(df.index, s, s.min(), color=AMBER, alpha=0.08)
            ax.yaxis.tick_right()
            ax.yaxis.set_major_formatter(self._axis_fmt("money" if self.rep.currency else "num"))
            ax.grid(axis="x", visible=False)
            if av is not None:
                av.bar(cast(Any, volume).index, cast(Any, volume).values, color=LINE, width=1.0)
                av.yaxis.tick_right()
                av.yaxis.set_major_formatter(self._axis_fmt("compact"))
                av.grid(visible=False)
                av.set_ylabel("Volume", fontsize=6.5)
            last = ax if av is None else av
            loc = mdates.AutoDateLocator()  # type: ignore[no-untyped-call]
            last.xaxis.set_major_locator(loc)
            last.xaxis.set_major_formatter(mdates.ConciseDateFormatter(loc))  # type: ignore[no-untyped-call]
            fig.tight_layout(h_pad=0.4)
        return self._image(fig, height, title)

    def _figure(self, fig: Any, title: str | None, height: float | None) -> list[Any]:
        w, h = fig.get_size_inches()
        height = height or (self.width / 72) * (h / w) * 25.4
        return self._image(fig, cast(float, height), title)
