"""while25.ui desk blocks (2026-10-27, strategy desk blocks): the script side.

strategy_block places the platform's reconciled strategy block and takes no
figure; conditions / rule / levels / level / timeline / chart_block / custom
build the ready-made analysis blocks and check their shape at the call, raising
TypeError or ValueError naming the field.
"""
import json
import math
import sys
from decimal import Decimal

import numpy as np
import pytest

from while25 import ui


# ---- strategy_block -------------------------------------------------------------------------

def test_strategy_block_defaults():
    b = ui.strategy_block()
    assert b == {"kind": "strategy", "strategy": None, "open": "auto", "sections": None,
                 "title": None, "capital": None}
    assert list(b) == ["kind", "strategy", "open", "sections", "title", "capital"]


def test_strategy_block_happy_with_everything():
    b = ui.strategy_block("orb", open="log", sections=["log", "holds"], title="ORB", capital=5000)
    assert b == {"kind": "strategy", "strategy": "orb", "open": "log",
                 "sections": ["log", "holds"], "title": "ORB", "capital": 5000}
    json.dumps(b)


@pytest.mark.parametrize("capital", [5000, 2500.5, 1])
def test_strategy_block_takes_a_declared_capital(capital):
    assert ui.strategy_block(capital=capital)["capital"] == capital


@pytest.mark.parametrize("capital", ["5000", True, [5000], {"usd": 5000}])
def test_strategy_block_capital_must_be_a_number(capital):
    with pytest.raises(TypeError, match="capital must be a number"):
        ui.strategy_block(capital=capital)


@pytest.mark.parametrize("capital", [0, -100, float("inf"), float("nan")])
def test_strategy_block_capital_must_be_positive_and_finite(capital):
    with pytest.raises(ValueError, match="positive, finite"):
        ui.strategy_block(capital=capital)


def test_strategy_block_still_refuses_a_figure():
    with pytest.raises(TypeError, match="never the script"):
        ui.strategy_block(total_pnl=5)


@pytest.mark.parametrize("o", ["auto", "holds", "working", "combos", "log", False])
def test_strategy_block_every_open_value(o):
    assert ui.strategy_block(open=o)["open"] is o


@pytest.mark.parametrize("o", ["", "AUTO", "fills", True, 0, None, 1])
def test_strategy_block_refuses_an_unknown_open(o):
    with pytest.raises(ValueError, match="open"):
        ui.strategy_block(open=o)


def test_strategy_block_open_must_be_among_the_sections():
    with pytest.raises(ValueError, match="open"):
        ui.strategy_block(open="log", sections=["holds"])
    assert ui.strategy_block(open=False, sections=["holds"])["open"] is False
    assert ui.strategy_block(open="auto", sections=["holds"])["open"] == "auto"


@pytest.mark.parametrize("sections", [["fills"], ["holds", "holds"], ["Holds"], [None]])
def test_strategy_block_refuses_bad_sections(sections):
    with pytest.raises(ValueError, match="sections"):
        ui.strategy_block(sections=sections)


@pytest.mark.parametrize("sections", ["holds", 5, {"holds": 1}])
def test_strategy_block_sections_must_be_a_list(sections):
    with pytest.raises(TypeError, match="sections"):
        ui.strategy_block(sections=sections)


def test_strategy_block_sections_every_subset_and_copied():
    full = ["holds", "working", "combos", "log"]
    s = list(full)
    b = ui.strategy_block(sections=s)
    s.append("x")
    assert b["sections"] == full
    assert ui.strategy_block(sections=())["sections"] == []
    assert ui.strategy_block(sections=("working",))["sections"] == ["working"]


@pytest.mark.parametrize("kw", ["open_pnl", "closed_pnl", "total", "holds", "pnl", "mark"])
def test_strategy_block_refuses_any_figure_by_name(kw):
    with pytest.raises(TypeError, match=repr(kw)):
        ui.strategy_block(**{kw: 1})


def test_strategy_block_open_pnl_named():
    with pytest.raises(TypeError, match="'open_pnl'"):
        ui.strategy_block(open_pnl=1)


def test_strategy_block_takes_one_positional_only():
    with pytest.raises(TypeError):
        ui.strategy_block("a", "auto")     # open is keyword-only


@pytest.mark.parametrize("bad", [5, b"orb", ["orb"]])
def test_strategy_block_strategy_must_be_a_string(bad):
    with pytest.raises(TypeError, match="strategy"):
        ui.strategy_block(bad)


@pytest.mark.parametrize("bad", ["", "   "])
def test_strategy_block_strategy_cannot_be_blank(bad):
    with pytest.raises(ValueError, match="strategy"):
        ui.strategy_block(bad)


def test_strategy_block_title_must_be_a_string():
    with pytest.raises(TypeError, match="title"):
        ui.strategy_block(title=5)


# ---- rule -----------------------------------------------------------------------------------

def test_rule_happy_minimal_omits_absent_fields():
    assert ui.rule("RSI", 28.5, "<", 30) == {"label": "RSI", "value": 28.5, "op": "<",
                                             "target": 30}


def test_rule_happy_with_everything():
    r = ui.rule("Price", 101, "crosses_above", 100, prev=99, near=2, unit="pts", fmt="x")
    assert r == {"label": "Price", "value": 101, "op": "crosses_above", "target": 100,
                 "prev": 99, "near": 2, "unit": "pts", "fmt": "x"}


@pytest.mark.parametrize("op", ["<", "<=", ">", ">=", "=="])
def test_rule_every_comparison_op(op):
    assert ui.rule("x", 1, op, 2)["op"] == op


@pytest.mark.parametrize("op", ["≥", "≤", "=", "!=", "gt", "between_", "", None, "crosses"])
def test_rule_refuses_an_unknown_op(op):
    with pytest.raises(ValueError, match="op"):
        ui.rule("x", 1, op, 2)


def test_rule_unicode_ge_named():
    with pytest.raises(ValueError, match="op"):
        ui.rule(label="x", value=1, op="≥", target=2)


def test_rule_value_none_is_not_known_yet():
    assert ui.rule("x", None, "<", 2)["value"] is None


def test_rule_value_zero_is_kept_not_absent():
    assert ui.rule("x", 0, "<", 0)["value"] == 0


@pytest.mark.parametrize("bad", ["1", True, [1], np.bool_(True), np.array([1.0]), {"v": 1}])
def test_rule_refuses_a_value_that_is_not_a_number(bad):
    with pytest.raises((TypeError, ValueError), match="value"):
        ui.rule("x", bad, "<", 2)


def test_rule_decimal_value_becomes_a_number():
    r = ui.rule("x", Decimal("1.25"), ">=", Decimal("1"))
    assert r["value"] == 1.25 and r["target"] == 1.0
    json.dumps(r)


@pytest.mark.parametrize("bad", [None, "2", True, [1, 2], np.bool_(False)])
def test_rule_refuses_a_bad_target(bad):
    with pytest.raises((TypeError, ValueError), match="target"):
        ui.rule("x", 1, "<", bad)


def test_rule_between_happy_and_inclusive_equal_edges():
    assert ui.rule("x", 5, "between", [1, 9])["target"] == [1, 9]
    assert ui.rule("x", 5, "between", (3, 3))["target"] == [3, 3]


@pytest.mark.parametrize("bad", [[9, 1], [1], [1, 2, 3], 5, None, "12", [1, None], [None, 2]])
def test_rule_between_refuses_a_bad_target(bad):
    with pytest.raises(ValueError, match="target"):
        ui.rule("x", 5, "between", bad)


@pytest.mark.parametrize("op", ["crosses_above", "crosses_below"])
def test_rule_crossing_needs_prev(op):
    with pytest.raises(ValueError, match="prev"):
        ui.rule("x", 1, op, 2)
    assert ui.rule("x", 1, op, 2, prev=3)["prev"] == 3
    assert ui.rule("x", 1, op, 2, prev=0)["prev"] == 0      # zero is a value, not absence


@pytest.mark.parametrize("bad", ["1", True, np.bool_(True)])
def test_rule_refuses_a_bad_prev(bad):
    with pytest.raises((TypeError, ValueError), match="prev"):
        ui.rule("x", 1, "crosses_above", 2, prev=bad)


@pytest.mark.parametrize("near", [0, -1, -0.001])
def test_rule_near_must_be_positive(near):
    with pytest.raises(ValueError, match="near"):
        ui.rule("x", 1, "<", 2, near=near)


@pytest.mark.parametrize("near", ["1", True])
def test_rule_near_must_be_a_number(near):
    with pytest.raises((TypeError, ValueError), match="near"):
        ui.rule("x", 1, "<", 2, near=near)


def test_rule_near_smallest_positive_passes():
    assert ui.rule("x", 1, "<", 2, near=1e-9)["near"] == 1e-9


@pytest.mark.parametrize("field,kw", [("label", {"label": 5}), ("unit", {"unit": 5}),
                                      ("fmt", {"fmt": 5})])
def test_rule_text_fields_must_be_strings(field, kw):
    args = {"label": "x", "value": 1, "op": "<", "target": 2, **kw}
    with pytest.raises(TypeError, match=field):
        ui.rule(**args)


def test_rule_label_cannot_be_blank():
    with pytest.raises(ValueError, match="label"):
        ui.rule(" ", 1, "<", 2)


def test_rule_unknown_keyword_named():
    with pytest.raises(TypeError, match="met"):
        ui.rule("x", 1, "<", 2, met=True)


# ---- conditions -----------------------------------------------------------------------------

def _rules(n):
    return [ui.rule(f"r{i}", i, "<", 10) for i in range(n)]


def test_conditions_happy_default_all():
    rs = _rules(2)
    assert ui.conditions("Entry", rs) == {"kind": "conditions", "title": "Entry", "need": "all",
                                          "rules": rs}


@pytest.mark.parametrize("need", ["all", "any", 1, 2, 3])
def test_conditions_every_need(need):
    assert ui.conditions("E", _rules(3), need=need)["need"] == need


@pytest.mark.parametrize("need", [4, 10, 10**6])
def test_conditions_need_above_the_rule_count_is_kept_never_raised(need):
    # The guide says leave an unknown rule out; need=N must not then raise.
    assert ui.conditions("E", _rules(3), need=need)["need"] == need


@pytest.mark.parametrize("need", [np.int64(2), np.int32(5), np.uint8(1)])
def test_conditions_numpy_need_becomes_a_plain_int(need):
    out = ui.conditions("E", _rules(3), need=need)["need"]
    assert out == int(need) and type(out) is int
    json.dumps(out)


@pytest.mark.parametrize("need", [0, -1, "some", "ALL", True, 1.5, None, np.bool_(True),
                                  np.float64(2.0), np.int64(0)])
def test_conditions_refuses_a_bad_need(need):
    with pytest.raises(ValueError, match="need"):
        ui.conditions("E", _rules(3), need=need)


def test_conditions_empty_rules_is_the_empty_state():
    assert ui.conditions("E", [])["rules"] == []
    assert ui.conditions("E", [], need=1)["need"] == 1     # every rule left out: never raises


@pytest.mark.parametrize("bad", [None, "r", {"label": "x"}, [5], [None]])
def test_conditions_rules_must_be_a_list_of_rules(bad):
    with pytest.raises(TypeError, match="rules"):
        ui.conditions("E", bad)


def test_conditions_title_must_be_a_string():
    with pytest.raises(TypeError, match="title"):
        ui.conditions(None, _rules(1))


def test_conditions_rules_are_copied():
    rs = _rules(1)
    b = ui.conditions("E", rs)
    rs.append({})
    assert len(b["rules"]) == 1


# ---- level / levels -------------------------------------------------------------------------

def test_level_happy():
    assert ui.level("Stop", 95) == {"label": "Stop", "value": 95}
    assert ui.level("Target", 110, tone="profit") == {"label": "Target", "value": 110,
                                                       "tone": "profit"}


@pytest.mark.parametrize("tone", ["money", "profit", "loss", "active", "attention", "error",
                                  "muted", "neutral"])
def test_level_every_tone(tone):
    assert ui.level("L", 1, tone=tone)["tone"] == tone


@pytest.mark.parametrize("tone", ["green", "", "Profit"])
def test_level_refuses_an_unknown_tone(tone):
    with pytest.raises(ValueError, match="tone"):
        ui.level("L", 1, tone=tone)


# None is not here: it means "not placed yet" (test_level_none_is_not_placed_yet_never_a_halt).
@pytest.mark.parametrize("bad", ["95", True, np.bool_(True)])
def test_level_value_must_be_a_number(bad):
    with pytest.raises((TypeError, ValueError), match="value"):
        ui.level("L", bad)


def test_level_label_must_be_a_string():
    with pytest.raises(TypeError, match="label"):
        ui.level(5, 1)


def test_levels_happy():
    ls = [ui.level("Stop", 95, tone="loss"), ui.level("Target", 110, tone="profit")]
    assert ui.levels(price=100, levels=ls) == {"kind": "levels", "price": 100, "levels": ls}
    assert ui.levels(price=100, levels=ls, title="Plan")["title"] == "Plan"


def test_levels_price_none_is_not_known_yet_and_zero_is_kept():
    assert ui.levels(price=None, levels=[])["price"] is None
    assert ui.levels(price=0, levels=[])["price"] == 0


@pytest.mark.parametrize("bad", ["100", True, np.bool_(False)])
def test_levels_refuses_a_bad_price(bad):
    with pytest.raises((TypeError, ValueError), match="price"):
        ui.levels(price=bad, levels=[])


@pytest.mark.parametrize("bad", [None, "x", [5], {"label": "x"}])
def test_levels_must_be_a_list_of_levels(bad):
    with pytest.raises(TypeError, match="levels"):
        ui.levels(price=1, levels=bad)


def test_levels_keyword_only():
    with pytest.raises(TypeError):
        ui.levels(100, [])


def test_levels_title_must_be_a_string():
    with pytest.raises(TypeError, match="title"):
        ui.levels(price=1, levels=[], title=5)


# ---- timeline (R1) --------------------------------------------------------------------------

def test_timeline_converts_tuples_to_dicts():
    b = ui.timeline([(1_700_000_000_000, "entered"), (1_700_000_060_000, "stopped", "loss")],
                    title="Today")
    assert b == {"kind": "timeline", "title": "Today", "events": [
        {"t": 1_700_000_000_000, "text": "entered"},
        {"t": 1_700_000_060_000, "text": "stopped", "tone": "loss"}]}
    json.dumps(b)


def test_timeline_without_title_omits_it_and_empty_is_the_empty_state():
    assert ui.timeline([]) == {"kind": "timeline", "events": []}


def test_timeline_list_events_and_none_tone_accepted():
    assert ui.timeline([[0, "epoch", None]])["events"] == [{"t": 0, "text": "epoch"}]


@pytest.mark.parametrize("t", [1.0, 1_700_000_000_000.5, "1700000000000", None, True, Decimal(1)])
def test_timeline_refuses_a_t_that_is_not_an_int(t):
    with pytest.raises(TypeError, match="t"):
        ui.timeline([(t, "x")])


@pytest.mark.parametrize("t", [np.int64(1_700_000_000_000), np.int32(5), np.uint64(7)])
def test_timeline_accepts_a_numpy_int_t_as_a_plain_int(t):
    e = ui.timeline([(t, "x")])["events"][0]
    assert e["t"] == int(t) and type(e["t"]) is int
    json.dumps(e)


@pytest.mark.parametrize("t", [np.float64(1.0), np.bool_(True), float("nan")])
def test_timeline_refuses_a_numpy_t_that_is_not_an_int(t):
    with pytest.raises(TypeError, match="t"):
        ui.timeline([(t, "x")])


def test_timeline_refuses_a_negative_t():
    with pytest.raises(ValueError, match="t"):
        ui.timeline([(-1, "x")])


@pytest.mark.parametrize("ev", [(1,), (1, "x", "loss", "extra"), 5, "1,x", {"t": 1, "text": "x"}])
def test_timeline_refuses_a_bad_event_shape(ev):
    with pytest.raises((TypeError, ValueError), match="events"):
        ui.timeline([ev])


def test_timeline_text_must_be_a_string():
    with pytest.raises(TypeError, match="text"):
        ui.timeline([(1, 5)])


def test_timeline_refuses_an_unknown_tone():
    with pytest.raises(ValueError, match="tone"):
        ui.timeline([(1, "x", "red")])


def test_timeline_events_must_be_a_list():
    with pytest.raises(TypeError, match="events"):
        ui.timeline(None)


# ---- chart_block ----------------------------------------------------------------------------

def test_chart_block_happy_spec():
    spec = {"kind": "line", "rows": [{"t": 1, "v": 2}], "x": "t", "y": ["v"]}
    assert ui.chart_block(spec) == {"kind": "chart", "spec": spec, "live": False}
    assert ui.chart_block(spec, title="P&L", live=True) == {"kind": "chart", "spec": spec,
                                                            "live": True, "title": "P&L"}


def test_chart_block_points_list_is_a_sparkline():
    assert ui.chart_block([1, 2, 3]) == {"kind": "chart", "points": [1, 2, 3], "live": False}


@pytest.mark.parametrize("bad", [None, "line", 5])
def test_chart_block_spec_must_be_a_dict_or_points(bad):
    with pytest.raises(TypeError, match="spec"):
        ui.chart_block(bad)


@pytest.mark.parametrize("live", [1, "yes", None])
def test_chart_block_live_must_be_bool(live):
    with pytest.raises(TypeError, match="live"):
        ui.chart_block({"kind": "line"}, live=live)


def test_chart_block_title_must_be_a_string():
    with pytest.raises(TypeError, match="title"):
        ui.chart_block({"kind": "line"}, title=5)


# ---- custom ---------------------------------------------------------------------------------

def test_custom_happy():
    assert ui.custom("Notes", html="<p>hi</p>") == {"kind": "custom", "title": "Notes",
                                                    "html": "<p>hi</p>"}


def test_custom_html_is_keyword_only_and_required():
    with pytest.raises(TypeError):
        ui.custom("Notes", "<p>hi</p>")
    with pytest.raises(TypeError):
        ui.custom("Notes")


@pytest.mark.parametrize("kw", [{"title": 5, "html": "x"}, {"title": "t", "html": None}])
def test_custom_fields_must_be_strings(kw):
    field = "title" if kw["title"] == 5 else "html"
    with pytest.raises(TypeError, match=field):
        ui.custom(kw["title"], html=kw["html"])


# ---- pandas values never halt a draw (I1) ----------------------------------------------------

NONFINITE = [float("nan"), float("inf"), float("-inf"), np.float64("nan"), np.float32("inf"),
             np.float64("-inf"), Decimal("NaN"), Decimal("Infinity"), Decimal("sNaN"),
             Decimal("-Infinity"), Decimal("-NaN")]
try:
    import pandas as _pd
    NONFINITE += [_pd.NA, _pd.Series([None], dtype="Float64").iloc[-1],
                  _pd.Series([None], dtype="Int64").iloc[-1]]
except ImportError:                       # the SDK never needs pandas; these cases need it
    pass


@pytest.mark.parametrize("bad", NONFINITE)
def test_rule_nonfinite_value_is_not_known_yet(bad):
    r = ui.rule("RSI", bad, ">", 65)
    assert r["value"] is None and r["target"] == 65
    json.dumps(r, allow_nan=False)


@pytest.mark.parametrize("bad", NONFINITE)
def test_rule_nonfinite_target_is_not_known_yet(bad):
    assert ui.rule("RSI", 70, ">", bad)["target"] is None


@pytest.mark.parametrize("bad", NONFINITE)
def test_rule_between_with_a_nonfinite_edge_keeps_the_other(bad):
    assert ui.rule("x", 5, "between", [1, bad])["target"] == [1, None]
    assert ui.rule("x", 5, "between", (bad, bad))["target"] == [None, None]


def test_rule_between_still_checks_lo_le_hi_when_both_are_known():
    with pytest.raises(ValueError, match="lo <= hi"):
        ui.rule("x", 5, "between", [np.float64(9), np.int64(1)])


@pytest.mark.parametrize("bad", NONFINITE)
def test_rule_nonfinite_prev_on_a_crossing_is_not_known_yet(bad):
    r = ui.rule("x", 1, "crosses_above", 2, prev=bad)
    assert "prev" not in r                       # None is left out, the client reads unknown
    json.dumps(r, allow_nan=False)


@pytest.mark.parametrize("bad", NONFINITE)
def test_rule_nonfinite_near_draws_no_band(bad):
    assert "near" not in ui.rule("x", 1, "<", 2, near=bad)


def test_rule_nan_is_none_and_numpy_numbers_become_plain_numbers():
    nan = ui.rule("RSI", np.float64("nan"), ">", 65)
    assert nan["value"] is None
    i = ui.rule("Vol", np.int64(5), ">=", np.int64(3), prev=np.int16(2), near=np.uint8(4))
    assert i == {"label": "Vol", "value": 5, "op": ">=", "target": 3, "prev": 2, "near": 4}
    assert all(type(i[k]) is int for k in ("value", "target", "prev", "near"))
    f = ui.rule("Ratio", np.float64(1.8), ">=", np.float32(1.5), fmt="x")
    assert f["value"] == 1.8 and type(f["value"]) is float and type(f["target"]) is float
    json.dumps([nan, i, f], allow_nan=False)


def test_pd_na_and_decimal_nan_never_raise_anywhere_a_number_goes():
    pd = pytest.importorskip("pandas")
    for bad in (pd.NA, Decimal("sNaN"), Decimal("NaN")):
        r = ui.rule("x", bad, "crosses_above", bad, prev=bad, near=bad)
        assert r == {"label": "x", "value": None, "op": "crosses_above", "target": None}
        assert ui.rule("x", bad, "between", [1, bad])["target"] == [1, None]
        assert ui.level("L", bad)["value"] is None
        assert ui.levels(price=bad, levels=[])["price"] is None
        json.dumps(r, allow_nan=False)


def test_a_nullable_pandas_column_gives_none_when_missing_and_a_plain_number_when_not():
    pd = pytest.importorskip("pandas")
    f = pd.Series([1.5, None], dtype="Float64")
    i = pd.Series([7, None], dtype="Int64")
    assert ui.rule("x", f.iloc[-1], ">", f.iloc[0])["value"] is None
    assert ui.rule("x", f.iloc[0], ">", 1)["value"] == 1.5
    got = ui.rule("x", i.iloc[0], ">", i.iloc[-1])
    assert got["value"] == 7 and type(got["value"]) is int and got["target"] is None


def test_pd_na_detection_needs_no_pandas(monkeypatch):
    # The SDK never imports pandas: with it unloaded, NA detection is simply off.
    monkeypatch.setitem(sys.modules, "pandas", None)
    assert ui._is_na(object()) is False and ui._is_na(None) is False
    assert ui.rule("x", float("nan"), "<", 1)["value"] is None
    with pytest.raises(TypeError, match="value"):
        ui.rule("x", "nan", "<", 1)


def test_ui_does_not_import_pandas():
    import subprocess
    out = subprocess.run([sys.executable, "-c", "import sys, while25.ui; print('pandas' in sys.modules)"],
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


def test_an_explicit_none_where_a_number_is_required_still_raises_with_pandas_loaded():
    pytest.importorskip("pandas")
    with pytest.raises(TypeError, match="target"):
        ui.rule("x", 1, "<", None)


def test_level_none_is_not_placed_yet_never_a_halt():
    # 2026-11-06: a strategy built its desk in on_start with a stop that had no
    # price to come from yet, and level(None) stopped the whole strategy. None
    # means what NaN already meant: not placed.
    assert ui.level("Stop", None, tone="loss") == {"label": "Stop", "value": None, "tone": "loss"}
    out = ui.levels(price=None, levels=[ui.level("Stop", None), ui.level("Target", 101.5, tone="profit")])
    assert [x["value"] for x in out["levels"]] == [None, 101.5]
    with pytest.raises(TypeError, match="value"):
        ui.level("L", "100")      # a string is still a mistake, not "not placed"


def test_rule_huge_int_stays_an_int():
    assert ui.rule("x", 10**400, ">", 1)["value"] == 10**400


@pytest.mark.parametrize("bad", NONFINITE)
def test_level_nonfinite_value_is_not_placed(bad):
    assert ui.level("Stop", bad, tone="loss") == {"label": "Stop", "value": None, "tone": "loss"}


@pytest.mark.parametrize("bad", NONFINITE)
def test_levels_nonfinite_price_is_not_known_yet(bad):
    b = ui.levels(price=bad, levels=[ui.level("Stop", np.float64(95.5))])
    assert b["price"] is None and b["levels"][0]["value"] == 95.5
    json.dumps(b, allow_nan=False)


def test_levels_numpy_price_is_a_plain_number():
    p = ui.levels(price=np.int64(100), levels=[])["price"]
    assert p == 100 and type(p) is int


def test_shape_errors_still_raise_with_numpy_values():
    with pytest.raises(ValueError, match="op"):
        ui.rule("x", np.float64(1), "≥", 2)
    with pytest.raises(ValueError, match="target"):
        ui.rule("x", np.float64(1), "between", np.array([1.0, 2.0]))
    with pytest.raises(ValueError, match="target"):
        ui.rule("x", np.float64(1), "between", 5)
    with pytest.raises(ValueError, match="prev"):
        ui.rule("x", np.float64("nan"), "crosses_below", 2)


def test_a_warming_up_pandas_desk_is_strict_json():
    pd = pytest.importorskip("pandas")
    close = pd.Series([100.0, 101.0, 102.0])
    sma = close.rolling(20).mean()            # NaN: not enough bars yet
    vol = pd.Series([3, 5, 8], dtype="int64")
    desk = {"blocks": [
        ui.strategy_block(),
        ui.conditions("Entry", [ui.rule("Above SMA", close.iloc[-1], ">", sma.iloc[-1]),
                                ui.rule("Volume", vol.iloc[-1], ">=", vol.mean(), fmt="x")], need=3),
        ui.levels(price=close.iloc[-1], levels=[ui.level("Stop", sma.iloc[-1] - 2, tone="loss")]),
        ui.timeline([(vol.iloc[0], "first bar")]),
    ]}
    out = json.loads(json.dumps(desk, allow_nan=False))
    cond, lv, tl = out["blocks"][1], out["blocks"][2], out["blocks"][3]
    assert cond["rules"][0]["target"] is None and cond["rules"][1]["value"] == 8
    assert cond["need"] == 3
    assert lv["price"] == 102.0 and lv["levels"][0]["value"] is None
    assert tl["events"][0]["t"] == 3
    assert not any(isinstance(v, float) and not math.isfinite(v) for v in _leaves(out))


def _leaves(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from _leaves(x)
    elif isinstance(v, list):
        for x in v:
            yield from _leaves(x)
    else:
        yield v


# ---- every helper's block is a view block ---------------------------------------------------

def test_every_block_rides_a_view_push_as_json():
    blocks = [ui.strategy_block(), ui.conditions("E", _rules(2), need="any"),
              ui.levels(price=1, levels=[ui.level("a", 2)]), ui.timeline([(1, "x")]),
              ui.chart_block([1, 2]), ui.custom("c", html="<b>x</b>")]
    out = json.loads(json.dumps({"blocks": blocks}))
    assert [b["kind"] for b in out["blocks"]] == ["strategy", "conditions", "levels", "timeline",
                                                  "chart", "custom"]
