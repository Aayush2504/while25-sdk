"""while25.page: the dashboard kit. Text is escaped, absent is a dash, signs carry colour,
right-edge tags and scatter labels never collide, and every piece tolerates no data."""
import math
import re

from while25 import page as pg


def test_text_is_escaped_and_kit_pieces_are_not():
    html = pg.page("<script>x</script>", pg.section("A & B", pg.fig(1)), code="<b>")
    assert "<script>x" not in html and "&lt;script&gt;" in html and "&lt;b&gt;" in html
    assert "A &amp; B" in html and '<span class="n">1.00</span>' in html


def test_table_escapes_cells_but_keeps_kit_cells():
    t = pg.table(["Name", "Px"], [("<i>x</i>", pg.fig(2.5)), ("y", 3)])
    assert "&lt;i&gt;" in t and '<span class="n">2.50</span>' in t and '<span class="n">3</span>' in t


def test_absent_is_a_dash_never_zero():
    for v in (None, float("nan"), float("inf"), "abc"):
        assert "—" in pg.fig(v) and "0.00" not in pg.fig(v)


def test_sign_colours_and_minus_sign():
    assert "+1.50%" in pg.fig(1.5, sign=True, pct=True) and pg.UP in pg.fig(1.5, sign=True)
    assert "−2.00" in pg.fig(-2, sign=True) and pg.DN in pg.fig(-2, sign=True)
    assert "color" not in pg.fig(0, sign=True)


def test_page_without_title_has_no_header():
    assert 'class="bar"' not in pg.page("", "x") and 'class="bar"' in pg.page("T")


def test_simulated_tag():
    assert "SIMULATED DATA" in pg.page("T", simulated=True) and "SIMULATED" not in pg.page("T")


def test_every_piece_tolerates_no_data():
    assert "No data" in pg.line_chart([], [[]]) and "No data" in pg.line_chart(["a", "b"], [[None, None]])
    assert "No data" in pg.bars([]) and "No data" in pg.histogram([]) and "No data" in pg.scatter([], xlabel="x", ylabel="y")
    assert "No range" in pg.range_bar(5, 5, 5) and pg.spark([1]) == ""


def _tag_ys(svg):
    return [float(m) for m in re.findall(r'<rect x="[\d.]+" y="([\d.-]+)" width="\d+" height="(?:17|20)"', svg)]


def test_right_edge_tags_never_overlap():
    x = ["a"] * 50
    s = [100 + i * 0.01 for i in range(50)]
    svg = pg.line_chart(x, [s], levels=[(100.2, "R1", "down"), (100.25, "R2", "down"), (100.3, "S1", "up")])
    ys = sorted(_tag_ys(svg))
    assert len(ys) == 4 and all(b - a >= 17 for a, b in zip(ys, ys[1:]))


def test_axis_price_hidden_under_a_tag():
    s = [float(i) for i in range(100)]
    svg = pg.line_chart(["a"] * 100, [s], levels=[(50.0, "L", "amber")])
    assert ">50<" not in svg and ">25<" in svg


def test_marks_and_ref_and_volume_draw():
    s = [10, 11, 9, 12, 8]
    svg = pg.line_chart(["a", "a", "b", "b", "c"], [s, [10] * 5], ref=(10, "prev"), marks=[(3, "+1%", "up"), (4, "low", "down")],
                        volume=[1, 2, 3, 4, 5])
    assert "prev 10.00" in svg and ">+1%<" in svg and ">low<" in svg and "volume" in svg
    assert svg.count(">a<") == 1 and ">b<" in svg       # an x label is drawn where it changes, once


def test_mark_labels_stay_inside_the_plot():
    svg = pg.line_chart(["a"] * 3, [[1, 5, 1]], marks=[(1, "top", "up")], height=200)
    y = float(re.search(r'y="([\d.]+)" text-anchor="middle" fill="[^"]+">top<', svg).group(1))
    assert y >= 12


def test_bars_diverge_only_with_negatives():
    assert pg.DN in pg.bars([("a", -1), ("b", 2)]) and pg.DN not in pg.bars([("a", 1), ("b", 2)])


def test_strip_tone_and_rest():
    s = pg.strip([("Up", 0.6, "up"), ("Down", 0.3, "down")], rest="Flat")
    assert pg.UP in s and pg.DN in s and "Flat" in s and ">10%<" in s


def test_heat_colour_steps_and_neutral_band():
    assert pg.heat_color(0.1) == pg.heat_color(-0.1) == "#1b1b1b"
    assert pg.heat_color(4) == pg.heat_color(9) and pg.heat_color(-4) == pg.heat_color(-9)
    assert pg.heat_color(1) != pg.heat_color(3) and pg.heat_color(float("nan")) == "#1b1b1b"


def test_heat_white_text_keeps_contrast_at_full_colour():
    def lum(c):
        r, g, b = (int(v) / 255 for v in re.findall(r"\d+", c))
        f = lambda x: x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4  # noqa: E731
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    for p in (4, -4):
        assert 1.05 / (lum(pg.heat_color(p)) + 0.05) >= 4.5


def test_heat_cells_and_legend():
    h = pg.heat([("AAPL", 1.2, 250.0), ("X", None, "—")], cols=2)
    assert "AAPL" in h and "+1.20%" in h and "repeat(2," in h and h.count("<div class=\"n\" style=\"background") == 9


def test_histogram_counts_every_value_and_marks():
    h = pg.histogram([-1, -0.2, 0.1, 0.3, 2], step=0.5, mark=(0.3, "today"))
    counts = [int(c) for c in re.findall(r'fill="#c9c9c9">(\d+)<', h)]
    assert sum(counts) == 5 and "today" in h


def test_histogram_axis_signs_only_for_percent():
    assert "+20" not in pg.histogram([30, 50], step=10, lo=20, hi=60, unit="")
    assert "+0%" in pg.histogram([-1, 1])


def test_scatter_labels_never_overlap():
    pts = [(i * 0.1, i * 0.1, f"N{i}", "dim") for i in range(12)]
    svg = pg.scatter(pts, xlabel="x", ylabel="y", label_top=12)
    assert len(re.findall(r'class="w" fill="#c9c9c9">N\d+<', svg)) >= 6


def test_range_bar_clamps_and_labels():
    r = pg.range_bar(100, 200, 250, marks=[(150, "20d", "amber")])
    assert "left:100.0%" in r and "20d" in r and "low 100" in r


def test_grid_widths_and_kpis():
    g = pg.grid("a", "b", widths=(1.6, 1))
    assert "1.6fr 1fr" in g
    k = pg.kpis(pg.kpi("Equity", 53050.0, "note"), pg.kpi("Name", "NVDA"))
    assert "53,050.00" in k and "NVDA" in k


def test_a_large_page_stays_under_the_panel_limit():
    n = 400
    s = [100 + math.sin(i / 9) * 5 for i in range(n)]
    html = pg.page("T", pg.line_chart([str(i // 40) for i in range(n)], [s, s, s], volume=[1] * n),
                   pg.table(["a"] * 10, [[pg.fig(i)] * 9 + [pg.spark(s[:60])] for i in range(30)]))
    assert len(html) < 256 * 1024


def test_text_inside_amber_is_always_white():
    """User rule 2026-12-12: white text inside amber, never black."""
    html = pg.page("T", pg.line_chart(["a"] * 3, [[1, 2, 3]]), pg.strip([("A", 0.5), ("B", 0.3), ("C", 0.2, "up")]), code="TAG")
    assert "color:#000" not in html and 'fill="#000" font-weight' not in html
    assert html.count("color:#fff") >= 4 and 'fill="#fff"' in html
