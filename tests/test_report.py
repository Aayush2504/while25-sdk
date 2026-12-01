"""while25.report — the house-style financial PDF.

The AI used to hand-write a raw PDF-1.4 writer on every request (no PDF library
was bundled): base-14 fonts, no ₹ glyph, text and tables only, no charts, and
three crashes before a file came out. These pin what a report must do instead.
"""
import math
from pathlib import Path
import subprocess
import sys
from datetime import date, datetime

import pytest

pd = pytest.importorskip("pandas")
pypdf = pytest.importorskip("pypdf")
pytest.importorskip("reportlab")
pytest.importorskip("matplotlib")

from while25 import report  # noqa: E402
from while25.report import fmt  # noqa: E402


# ── numbers ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value", [None, float("nan"), float("inf"), -math.inf, ""])
def test_an_absent_value_is_a_dash_never_zero(value):
    assert fmt(value) == "—"
    assert fmt(value, "money", currency="USD") == "—"
    assert fmt(value, "pct") == "—"


@pytest.mark.parametrize("value, kind, currency, want", [
    (1234.5, "money", "USD", "$1,234.50"),
    (1234.5, "money", "INR", "₹1,234.50"),
    (1234.5, "money", "EUR", "€1,234.50"),
    (1234.5, "money", "ZAR", "ZAR 1,234.50"),      # no symbol known: the code
    (1234.5, "money", None, "1,234.50"),          # no currency given: no symbol
    (1.8e11, "money", "USD", "$180.0B"),
    (-1.2e6, "money", "USD", "−$1.2M"),
    (2.5e12, "money", "INR", "₹2.5T"),
    (-0.084, "pct", None, "−8.4%"),
    (0.25, "pct", None, "25.0%"),
    (17.4, "x", None, "17.4x"),
    (1234567, "int", None, "1,234,567"),
    (1234567.891, "num", None, "1,234,567.89"),
    (-3.5, "num", None, "−3.50"),
    (0.000123, "num", None, "0.000123"),
    (4.2e9, "compact", None, "4.2B"),
])
def test_numbers_read_the_way_a_desk_writes_them(value, kind, currency, want):
    assert fmt(value, kind, currency=currency) == want


def test_decimals_can_be_set():
    assert fmt(-0.08437, "pct", decimals=2) == "−8.44%"
    assert fmt(3.14159, "num", decimals=4) == "3.1416"


def test_auto_reads_the_value_type():
    assert fmt(1234567) == "1,234,567"
    assert fmt(3.5) == "3.50"
    assert fmt("Qualcomm") == "Qualcomm"
    assert fmt(date(2026, 9, 27)) == "27 Sep 2026"
    assert fmt(datetime(2026, 9, 27, 15, 30)) == "27 Sep 2026"
    assert fmt(pd.Timestamp("2026-09-27")) == "27 Sep 2026"
    assert fmt(True) == "Yes"


# ── the SDK stays dependency-free ─────────────────────────────────────────

def test_importing_while25_imports_no_pdf_or_chart_library():
    code = ("import sys, while25, while25.report; "
            "heavy = [m for m in ('reportlab', 'matplotlib', 'pandas') if m in sys.modules]; "
            "print(','.join(heavy))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "", f"importing the SDK pulled in: {out.stdout.strip()}"


def test_a_missing_library_is_named_not_a_bare_traceback(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "reportlab", None)
    r = report.Report("T")
    with pytest.raises(ImportError, match="reportlab"):
        r.save(tmp_path / "t.pdf")


# ── a whole report ────────────────────────────────────────────────────────

def _prices(n=260):
    idx = pd.bdate_range("2025-09-01", periods=n)
    close = pd.Series([100 + 10 * math.sin(i / 20) + i * 0.05 for i in range(n)], index=idx)
    return pd.DataFrame({"Close": close, "Volume": [1_000_000 + (i % 7) * 50_000 for i in range(n)]})


def _text(path):
    reader = pypdf.PdfReader(str(path))
    return reader, [p.extract_text() for p in reader.pages]


@pytest.fixture
def built(tmp_path):
    r = report.Report("Qualcomm (QCOM)", subtitle="Equity report", source="Yahoo Finance",
                      as_of="2026-09-27", currency="USD")
    r.summary("Qualcomm trades at **17.4x** earnings, below its five-year average.")
    r.metrics({"Price": 165.2, "Market cap": 1.8e11, "P/E": 17.4, "1Y return": -0.084,
               "Dividend yield": None},
              kinds={"Price": "money", "Market cap": "money", "P/E": "x",
                     "1Y return": "pct", "Dividend yield": "pct"})
    r.section("Price")
    r.price_chart(_prices())
    r.section("Financials")
    fin = pd.DataFrame({"Revenue": [35.8e9, 38.9e9, None], "Net margin": [0.36, -0.02, 0.26]},
                       index=["2023", "2024", "2025"])
    r.table(fin, kinds={"Revenue": "money", "Net margin": "pct"}, title="Income statement")
    r.chart(pd.Series([0.03, -0.021, 0.012], index=["Jul", "Aug", "Sep"]),
            kind="bar", title="Monthly return", y="pct")
    r.text("Watch the <next> earnings date & guidance.")
    r.bullets(["Margins recovered in 2025.", "Revenue for 2025 is not yet reported."])
    long = pd.DataFrame({"Holder": [f"Institution {i}" for i in range(90)],
                         "Shares": [1_000_000 - i * 1000 for i in range(90)]})
    r.table(long, kinds={"Shares": "int"}, title="Holders")
    path = r.save(tmp_path / "qcom.pdf")
    return path


def test_save_returns_the_absolute_path_of_a_real_pdf(built, tmp_path):
    assert built == str((tmp_path / "qcom.pdf").resolve())
    assert open(built, "rb").read(5) == b"%PDF-"


def test_every_page_says_which_page_of_how_many(built):
    reader, pages = _text(built)
    n = len(reader.pages)
    assert n >= 2
    for i, t in enumerate(pages, 1):
        assert f"Page {i} of {n}" in t, f"page {i} footer"


def test_absent_values_show_a_dash_and_negatives_a_true_minus(built):
    _, pages = _text(built)
    body = "\n".join(pages)
    assert "—" in body
    assert "−8.4%" in body
    assert "−2.0%" in body


def test_the_report_names_its_source_date_and_that_it_is_not_advice(built):
    _, pages = _text(built)
    body = "\n".join(pages)
    assert "Qualcomm (QCOM)" in pages[0]
    assert "Yahoo Finance" in body
    assert "27 Sep 2026" in pages[0]
    assert "not investment advice" in body.lower()


def test_text_is_shown_literally_never_parsed_as_markup(built):
    _, pages = _text(built)
    assert "Watch the <next> earnings date & guidance." in "\n".join(pages)


def test_a_long_table_repeats_its_header_on_the_next_page(built):
    _, pages = _text(built)
    with_rows = [t for t in pages if "Institution 8" in t or "Institution 89" in t]
    assert len(with_rows) >= 2 or any("Institution 89" in t for t in pages[1:])
    last = [t for t in pages if "Institution 89" in t][0]
    assert "HOLDER" in last.upper()


def test_the_brand_fonts_are_embedded(built):
    reader, _ = _text(built)
    names = set()
    for page in reader.pages:
        fonts = page.get("/Resources", {}).get("/Font", {})
        for f in fonts.values():
            names.add(str(f.get_object().get("/BaseFont")))
    assert any("Inter" in n for n in names), names
    assert any("IBMPlexMono" in n for n in names), names
    assert not any("Helvetica" in n for n in names), names


def test_charts_are_drawn(built):
    reader, _ = _text(built)
    images = sum(len(p.images) for p in reader.pages)
    assert images >= 2          # the price chart and the bar chart


# ── edges ─────────────────────────────────────────────────────────────────

def test_empty_data_says_so_instead_of_crashing(tmp_path):
    r = report.Report("Empty")
    r.table(pd.DataFrame(), title="Nothing here")
    r.chart(pd.Series(dtype=float), title="No series")
    r.price_chart(pd.DataFrame({"Close": []}))
    path = r.save(tmp_path / "e.pdf")
    _, pages = _text(path)
    assert "No data" in "\n".join(pages)


def test_a_list_of_dicts_works_as_a_table(tmp_path):
    r = report.Report("Rows")
    r.table([{"Symbol": "AAPL", "Price": 227.5}, {"Symbol": "MSFT", "Price": None}],
            kinds={"Price": "money"})
    _, pages = _text(r.save(tmp_path / "r.pdf"))
    assert "AAPL" in pages[0] and "227.50" in pages[0] and "—" in pages[0]


def test_default_path_is_under_reports_and_named_after_the_title(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = report.Report("Qualcomm (QCOM) dossier", as_of="2026-09-27").save()
    assert path == str((tmp_path / "reports" / "qualcomm-qcom-dossier_2026-09-27.pdf").resolve())


def test_a_users_own_matplotlib_figure_can_be_placed(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    ax.plot([1, 2, 3])
    r = report.Report("Fig")
    r.figure(fig, title="Mine")
    reader, _ = _text(r.save(tmp_path / "f.pdf"))
    assert sum(len(p.images) for p in reader.pages) == 1


# ── what the rendered sample showed was wrong ─────────────────────────────

def test_compact_zero_and_whole_numbers_carry_no_decimals():
    assert fmt(0, "compact") == "0"
    assert fmt(950, "compact") == "950"


def test_the_key_figures_are_set_in_the_data_face(tmp_path):
    r = report.Report("K")
    r.metrics({"Price": 165.2}, kinds={"Price": "money"})
    reader, _ = _text(r.save(tmp_path / "k.pdf"))
    names = {str(f.get_object().get("/BaseFont")) for p in reader.pages
             for f in p.get("/Resources", {}).get("/Font", {}).values()}
    assert any("IBMPlexMono-SemiBold" in n for n in names), names


def test_bullets_have_marks(tmp_path):
    r = report.Report("B")
    r.bullets(["first point", "second point"])
    _, pages = _text(r.save(tmp_path / "b.pdf"))
    assert pages[0].count("•") >= 2


def test_nothing_is_wider_than_the_text_column(tmp_path):
    from reportlab.platypus import Table
    r = report.Report("W")
    r.metrics({f"m{i}": i for i in range(8)})
    r.table(pd.DataFrame({"Name": ["a" * 40] * 3, "Value": [1.0, 2.0, 3.0]}))
    renderer = report._Renderer(r)
    tables = []
    orig = Table.__init__

    def spy(self, *a, **k):
        orig(self, *a, **k)
        tables.append(self)
    try:
        Table.__init__ = spy
        renderer.render(tmp_path / "w.pdf")
    finally:
        Table.__init__ = orig
    frame_width = 595.2756 - 2 * 18 * 72 / 25.4 - 12       # A4, 18 mm margins, frame padding
    top_level = [t for t in tables if len(t._colWidths) > 1]
    assert top_level, "no tables were built"
    for t in top_level:
        assert sum(t._colWidths) <= frame_width + 0.5, (sum(t._colWidths), frame_width)


def test_price_chart_takes_while25_data_rows_as_they_come(tmp_path):
    # while25.data.candles(...) returns list[dict] with `time` in epoch MILLISECONDS.
    rows = [{"time": 1_790_000_000_000 + i * 86_400_000, "open": 1, "high": 2, "low": 0.5,
             "close": 100 + i, "volume": 1000 + i} for i in range(60)]
    dated = report._dated(pd, rows)
    assert dated.index[0] == pd.Timestamp(1_790_000_000_000, unit="ms")
    assert dated.index[0].year == 2026, "epoch ms read as nanoseconds charts 1970"
    r = report.Report("Rows")
    r.price_chart(rows)
    reader, pages = _text(r.save(tmp_path / "rows.pdf"))
    assert sum(len(p.images) for p in reader.pages) == 1
    assert "No data" not in "\n".join(pages)


@pytest.mark.parametrize("make", [
    lambda: pd.DataFrame({"Close": [1.0, 2.0]}, index=pd.to_datetime(["2026-09-25", "2026-09-26"])),
    lambda: pd.DataFrame({"date": ["2026-09-25", "2026-09-26"], "Close": [1.0, 2.0]}),
    lambda: [{"time": 1_790_380_800_000, "close": 1.0}, {"time": 1_790_467_200_000, "close": 2.0}],
])
def test_every_accepted_shape_is_dated_correctly(make):
    dated = report._dated(pd, make())
    assert dated.index.min().year == 2026


@pytest.mark.parametrize("as_of, stamp", [
    (date(2026, 9, 25), "2026-09-25"),
    (pd.Timestamp("2026-09-25 16:00"), "2026-09-25"),
    ("2026-09-25", "2026-09-25"),
])
def test_the_default_file_name_uses_the_as_of_date(as_of, stamp, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert report.Report("X", as_of=as_of).save().endswith(f"x_{stamp}.pdf")


def test_a_non_date_as_of_never_puts_spaces_in_the_file_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert " " not in Path(report.Report("X", as_of="Sep 2026").save()).name


# ---- an absent volume is absent, never 0 and never a crash (2026-10-24) ------------------

def _rows(volumes):
    return [{"time": 1_790_000_000_000 + i * 86_400_000, "open": 1, "high": 2, "low": 0.5,
             "close": 100 + i, "volume": v} for i, v in enumerate(volumes)]


def test_price_chart_with_no_stated_volume_draws_no_volume_pane(tmp_path):
    rows = _rows([None] * 30)
    assert report._stated_volume(pd, report._dated(pd, rows), "volume") is None
    r = report.Report("NoVol")
    r.price_chart(rows)
    reader, pages = _text(r.save(tmp_path / "novol.pdf"))
    assert sum(len(p.images) for p in reader.pages) == 1 and "No data" not in "\n".join(pages)


def test_price_chart_with_mixed_volume_draws_only_stated_bars(tmp_path):
    rows = _rows([None, 0.0, 5.0, None, "7"])
    s = report._stated_volume(pd, report._dated(pd, rows), "volume")
    assert list(s) == [0.0, 5.0, 7.0], "a stated 0 stays, an absent bar is not drawn as 0"
    r = report.Report("MixVol")
    r.price_chart(rows)
    reader, _ = _text(r.save(tmp_path / "mixvol.pdf"))
    assert sum(len(p.images) for p in reader.pages) == 1


def test_a_non_numeric_volume_is_not_drawn():
    s = report._stated_volume(pd, report._dated(pd, _rows(["x", None])), "volume")
    assert s is None


def test_span_rows_with_a_date_and_a_time_are_dated_by_their_time():
    # history_span bars carry their trading date AND their instant: intraday
    # bars must not collapse onto their day.
    rows = [{"time": 1_790_000_000_000 + i * 300_000, "date": "2026-09-21", "close": 1.0 + i}
            for i in range(3)]
    dated = report._dated(pd, rows)
    assert list(dated.index) == [pd.Timestamp(1_790_000_000_000 + i * 300_000, unit="ms") for i in range(3)]
