"""while25.backtest: the calculators a backtest script calls per trade (Task 6a,
2026-10-24 backtest result integrity).

None of them loops over bars, holds a position or decides a trade: each takes
one bar / one fill / one key and returns what it computed with the derivation
to recompute it. The platform re-runs the same functions to verify a
script's trades, so every result is exact Decimal and identical on a re-run.
"""
import json
from dataclasses import asdict, replace
from datetime import date, datetime, timezone
from decimal import Decimal as D, getcontext, localcontext

import pytest

import while25
from while25 import backtest as bt
from while25.backtest import CostKey, Fill, Slippage, cost_for, costs, fill, first_exit, sessions, trade
from while25.errors import While25Error
from while25.instruments import Instrument


def inst(tick="0.05", mult="1", key="EQ:IN:RELIANCE", sub=None, floor=None):
    return Instrument(
        instrument_key=key, symbol=key, size_increment=D("1"), min_qty=D("1"), max_qty=None,
        lot_multiple=None, price_increment=D(tick) if tick is not None else None,
        sub_band_price_increment=D(sub) if sub else None,
        price_band_floor=D(floor) if floor else None,
        multiplier=D(mult) if mult is not None else None, min_notional=None,
        quote_currency="INR", settlement_currency="INR", tradeable=True, untradeable_reason="")


def bar(o, h, l, c, t=1_000, day="2026-10-24"):
    return {"time": t, "open": o, "high": h, "low": l, "close": c, "volume": 10.0, "date": day,
            "interval": "1m"}


def code(exc_info):
    return exc_info.value.code


# ---- fill: the brief's named cases -------------------------------------------------

def test_limit_buy_gapping_below_fills_at_the_open():
    f = fill(bar(98, 99, 97, 98.5), "buy", "limit", instrument=inst(), price=100)
    assert f.price == D("98") and f.raw == D("98")


def test_stop_sell_gap_fills_worse_than_the_stop():
    f = fill(bar(95, 96, 94, 95.5), "sell", "stop", instrument=inst(), price=97)
    assert f.price == D("95")


def test_no_touch_no_fill_returns_none():
    assert fill(bar(103, 105, 102, 104), "buy", "limit", instrument=inst(), price=100) is None


def test_slippage_is_always_against_the_trader():
    i = inst()
    b = bar(100, 101, 99, 100)
    assert fill(b, "buy", "open", instrument=i, slippage=Slippage.bps(10)).price == D("100.10")
    assert fill(b, "sell", "open", instrument=i, slippage=Slippage.bps(10)).price == D("99.90")
    assert fill(b, "buy", "open", instrument=i, slippage=Slippage.ticks(2)).price == D("100.10")
    assert fill(b, "sell", "open", instrument=i, slippage=Slippage.ticks(2)).price == D("99.90")


def test_rounding_is_against_the_trader():
    b = bar(100.03, 101, 99, 100)
    assert fill(b, "buy", "open", instrument=inst()).price == D("100.05")
    assert fill(b, "sell", "open", instrument=inst()).price == D("100.00")


def test_fill_on_the_bar_high_is_accepted():
    # A sell limit exactly at the high, a buy limit exactly at the low: touched.
    b = bar(98, 100, 97, 99)
    assert fill(b, "sell", "limit", instrument=inst(), price=100).price == D("100")
    b = bar(102, 103, 100, 101)
    assert fill(b, "buy", "limit", instrument=inst(), price=100).price == D("100")


# ---- fill: every how x side x bar shape -----------------------------------------------

SHAPES = {
    "gap_up": (103, 105, 102, 104),
    "gap_down": (97, 98, 95, 96),
    "inside": (99, 101, 98, 100.5),
    "touch_high": (98, 100, 97, 99),
    "touch_low": (102, 103, 100, 101),
}
EXPECT = {   # level 100
    ("limit", "buy"): {"gap_up": None, "gap_down": "97", "inside": "99", "touch_high": "98", "touch_low": "100"},
    ("limit", "sell"): {"gap_up": "103", "gap_down": None, "inside": "100", "touch_high": "100", "touch_low": "102"},
    ("stop", "buy"): {"gap_up": "103", "gap_down": None, "inside": "100", "touch_high": "100", "touch_low": "102"},
    ("stop", "sell"): {"gap_up": None, "gap_down": "97", "inside": "99", "touch_high": "98", "touch_low": "100"},
}


@pytest.mark.parametrize("how,side,shape", [(h, s, sh) for (h, s) in EXPECT for sh in SHAPES])
def test_every_level_order_on_every_bar_shape(how, side, shape):
    got = fill(bar(*SHAPES[shape]), side, how, instrument=inst(), price=100)
    want = EXPECT[(how, side)][shape]
    if want is None:
        assert got is None
    else:
        assert got.price == D(want) and got.raw == D(want) and got.side == side and got.how == how


@pytest.mark.parametrize("shape", list(SHAPES))
@pytest.mark.parametrize("side", ["buy", "sell"])
def test_open_and_close_fill_at_that_price(shape, side):
    o, h, l, c = SHAPES[shape]
    assert fill(bar(o, h, l, c), side, "open", instrument=inst()).price == D(str(o))
    assert fill(bar(o, h, l, c), side, "close", instrument=inst()).price == D(str(c))


def test_fill_carries_its_derivation():
    f = fill(bar(100.03, 101, 99, 100, t=1_700_000_000_000), "buy", "open",
             instrument=inst(), slippage=Slippage.ticks(1))
    assert f == Fill(time=1_700_000_000_000, how="open", raw=D("100.03"), slippage="ticks:1",
                     price=D("100.10"), side="buy", instrument_key="EQ:IN:RELIANCE",
                     level=None, date="2026-10-24", end=1_700_000_060_000,
                     slippage_stated=True, fills="touch", bracket=None,
                     assume=bt.Assumptions().fingerprint())


def test_a_limit_or_stop_without_a_price_is_refused():
    for how in ("limit", "stop"):
        with pytest.raises(While25Error) as e:
            fill(bar(100, 101, 99, 100), "buy", how, instrument=inst())
        assert code(e) == "BAD_PRICE"


def test_a_price_on_an_open_or_close_fill_is_refused():
    with pytest.raises(While25Error) as e:
        fill(bar(100, 101, 99, 100), "buy", "open", instrument=inst(), price=100)
    assert code(e) == "BAD_PRICE"


@pytest.mark.parametrize("side", ["long", "BUY", "", None])
def test_an_unknown_side_is_refused(side):
    with pytest.raises(While25Error) as e:
        fill(bar(100, 101, 99, 100), side, "open", instrument=inst())
    assert code(e) == "BAD_SIDE"


@pytest.mark.parametrize("how", ["market", "vwap", "", None])
def test_an_unknown_how_is_refused(how):
    with pytest.raises(While25Error) as e:
        fill(bar(100, 101, 99, 100), "buy", how, instrument=inst())
    assert code(e) == "BAD_HOW"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, 0, 0.0, None, "x"])
def test_a_bad_bar_price_is_refused(bad):
    b = bar(100, 101, 99, 100)
    b["low"] = bad
    with pytest.raises(While25Error) as e:
        fill(b, "buy", "limit", instrument=inst(), price=100)
    assert code(e) == "BAD_BAR"


def test_a_bar_missing_a_field_is_refused():
    b = bar(100, 101, 99, 100)
    del b["high"]
    with pytest.raises(While25Error) as e:
        fill(b, "buy", "open", instrument=inst())
    assert code(e) == "BAD_BAR"


def test_an_inconsistent_bar_is_refused():
    for o, h, l, c in ((100, 99, 98, 99), (100, 101, 102, 101), (103, 101, 99, 100), (100, 101, 99, 98)):
        with pytest.raises(While25Error) as e:
            fill(bar(o, h, l, c), "buy", "open", instrument=inst())
        assert code(e) == "BAD_BAR"


def test_a_bar_without_an_integer_time_is_refused():
    b = bar(100, 101, 99, 100)
    b["time"] = None
    with pytest.raises(While25Error) as e:
        fill(b, "buy", "open", instrument=inst())
    assert code(e) == "BAD_BAR"


@pytest.mark.parametrize("bad", [float("nan"), -100, 0, "abc"])
def test_a_bad_level_price_is_refused(bad):
    with pytest.raises(While25Error) as e:
        fill(bar(100, 101, 99, 100), "buy", "limit", instrument=inst(), price=bad)
    assert code(e) == "BAD_PRICE"


def test_no_tick_is_rules_unknown_never_an_unrounded_fill():
    with pytest.raises(While25Error) as e:
        fill(bar(100, 101, 99, 100), "buy", "open", instrument=inst(tick=None))
    assert code(e) == "RULES_UNKNOWN"


def test_ticks_slippage_without_a_tick_is_rules_unknown():
    with pytest.raises(While25Error) as e:
        Slippage.ticks(1).apply(D("100"), "buy", inst(tick=None))
    assert code(e) == "RULES_UNKNOWN"


def test_the_band_tick_governs_a_sub_dollar_fill():
    i = inst(tick="0.01", sub="0.0001", floor="1")
    assert fill(bar(0.50003, 0.6, 0.4, 0.5), "buy", "open", instrument=i).price == D("0.5001")
    assert fill(bar(0.50003, 0.6, 0.4, 0.5), "sell", "open", instrument=i).price == D("0.5000")
    assert fill(bar(12.343, 13, 12, 12.5), "buy", "open", instrument=i).price == D("12.35")


def test_the_fill_ignores_a_script_changed_decimal_context():
    with localcontext() as ctx:
        ctx.prec = 2
        f = fill(bar(100.03, 101, 99, 100), "buy", "open", instrument=inst(),
                 slippage=Slippage.bps(1))
    assert f.price == D("100.05") and f.raw == D("100.03")
    assert getcontext().prec == 28


# ---- slippage --------------------------------------------------------------------------

def test_slippage_none_changes_nothing():
    assert Slippage.none().apply(D("100.03"), "buy", inst()) == D("100.03")
    assert Slippage.none().describe() == "none"


def test_bps_and_rounding_interplay():
    b = bar(100, 101, 99, 100)
    # 100 * (1 + 1bp) = 100.01 -> up to 100.05; 99.99 -> down to 99.95
    assert fill(b, "buy", "open", instrument=inst(), slippage=Slippage.bps(1)).price == D("100.05")
    assert fill(b, "sell", "open", instrument=inst(), slippage=Slippage.bps(1)).price == D("99.95")
    assert Slippage.bps(1).apply(D("100"), "buy", inst()) == D("100.01")
    assert Slippage.bps(2.5).apply(D("100"), "sell", inst()) == D("99.975")


def test_ticks_slippage_uses_the_tick_at_the_price():
    assert Slippage.ticks(3).apply(D("100"), "buy", inst()) == D("100.15")
    assert Slippage.ticks(3).apply(D("100"), "sell", inst()) == D("99.85")


@pytest.mark.parametrize("make", [lambda: Slippage.bps(-1), lambda: Slippage.bps(float("nan")),
                                  lambda: Slippage.ticks(-1), lambda: Slippage.ticks(1.5),
                                  lambda: Slippage.ticks(True), lambda: Slippage.bps("x")])
def test_bad_slippage_is_refused(make):
    with pytest.raises(While25Error) as e:
        make()
    assert code(e) == "BAD_SLIPPAGE"


def test_slippage_on_an_unknown_side_is_refused():
    with pytest.raises(While25Error) as e:
        Slippage.bps(1).apply(D("100"), "hold", inst())
    assert code(e) == "BAD_SIDE"


@pytest.mark.parametrize("s", [Slippage.none(), Slippage.bps(10), Slippage.bps(2.5), Slippage.ticks(2), Slippage.ticks(0)])
def test_describe_parses_back_to_the_same_slippage(s):
    again = Slippage.parse(s.describe())
    assert again.describe() == s.describe()
    assert again.apply(D("100"), "buy", inst()) == s.apply(D("100"), "buy", inst())


@pytest.mark.parametrize("text", ["", "bps", "bps:", "ticks:x", "pct:1", "bps:-1", None])
def test_parse_refuses_what_describe_never_writes(text):
    with pytest.raises(While25Error) as e:
        Slippage.parse(text)
    assert code(e) == "BAD_SLIPPAGE"


# ---- first_exit --------------------------------------------------------------------------

def test_first_exit_stop_first_when_both_touch():
    assert first_exit(bar(100, 106, 94, 100), "buy", stop=95, target=105) == "stop"


def test_first_exit_target_first_rule():
    assert first_exit(bar(100, 106, 94, 100), "buy", stop=95, target=105, rule="target_first") == "target"


@pytest.mark.parametrize("side,stop,target,b,want", [
    ("buy", 95, 105, bar(100, 104, 96, 100), None),       # neither touched
    ("buy", 95, 105, bar(100, 104, 95, 100), "stop"),     # only stop, exactly
    ("buy", 95, 105, bar(100, 105, 96, 100), "target"),   # only target, exactly
    ("buy", 95, None, bar(100, 106, 94, 100), "stop"),    # only a stop given
    ("buy", None, 105, bar(100, 106, 94, 100), "target"),  # only a target given
    ("buy", None, None, bar(100, 106, 94, 100), None),    # nothing to exit on
    ("sell", 105, 95, bar(100, 104, 96, 100), None),
    ("sell", 105, 95, bar(100, 105, 96, 100), "stop"),
    ("sell", 105, 95, bar(100, 104, 95, 100), "target"),
    ("sell", 105, 95, bar(100, 106, 94, 100), "stop"),
])
def test_first_exit_cases(side, stop, target, b, want):
    assert first_exit(b, side, stop=stop, target=target) == want


def test_short_side_target_first_rule():
    assert first_exit(bar(100, 106, 94, 100), "sell", stop=105, target=95, rule="target_first") == "target"


@pytest.mark.parametrize("side,stop,target,b,want", [
    ("buy", 95, 105, bar(94, 106, 93, 100), "stop"),      # opened through the stop
    ("buy", 95, 105, bar(106, 107, 94, 100), "target"),   # opened through the target
    ("sell", 105, 95, bar(106, 107, 94, 100), "stop"),
    ("sell", 105, 95, bar(94, 106, 93, 100), "target"),
])
@pytest.mark.parametrize("rule", ["stop_first", "target_first"])
def test_an_open_through_a_level_is_first_whatever_the_rule(side, stop, target, b, want, rule):
    assert first_exit(b, side, stop=stop, target=target, rule=rule) == want


def test_first_exit_unknown_rule_side_and_bad_levels_are_refused():
    b = bar(100, 106, 94, 100)
    with pytest.raises(While25Error) as e:
        first_exit(b, "buy", stop=95, target=105, rule="nearest")
    assert code(e) == "BAD_RULE"
    with pytest.raises(While25Error) as e:
        first_exit(b, "flat", stop=95, target=105)
    assert code(e) == "BAD_SIDE"
    with pytest.raises(While25Error) as e:
        first_exit(b, "buy", stop=float("nan"), target=105)
    assert code(e) == "BAD_PRICE"
    with pytest.raises(While25Error) as e:
        first_exit(b, "buy", stop=106, target=105)          # a long's stop above its target
    assert code(e) == "BAD_PRICE"
    with pytest.raises(While25Error) as e:
        first_exit(b, "sell", stop=95, target=105)          # a short's stop below its target
    assert code(e) == "BAD_PRICE"


# ---- cost data location -------------------------------------------------------------------

def test_bundled_costs_win_over_the_source_checkout(tmp_path, monkeypatch):
    bundled, tree = tmp_path / "_costs", tmp_path / "tree"
    bundled.mkdir(), tree.mkdir()
    monkeypatch.setattr(bt, "_BUNDLED", bundled)
    monkeypatch.setattr(bt, "_IN_TREE", tree)
    assert bt._dir() == bundled
    bundled.rmdir()
    assert bt._dir() == tree
    tree.rmdir()
    with pytest.raises(While25Error) as e:
        bt._dir()
    assert code(e) == "COSTS_UNKNOWN"


def test_the_source_checkout_holds_the_registry():
    names = {s["schedule"] for s in bt._schedules()}
    assert {"in_nse_eq", "in_nse_fut", "in_nse_opt", "us_eq", "us_opt", "us_crypto",
            "alpaca_us_crypto", "zerodha_in_eq"} <= names


def test_rates_are_read_as_exact_decimals():
    us = next(s for s in bt._schedules() if s["schedule"] == "us_eq")
    assert us["rate_sets"][0]["charges"][0]["rate"] == D("0.0000278")
    assert isinstance(us["rate_sets"][0]["charges"][0]["rate"], D)


# ---- cost_for against every real schedule -------------------------------------------------

ZIN = CostKey("IN", "NSE", "EQ", "zerodha", "RELIANCE")


def test_in_eq_intraday_buy_and_sell():
    on = date(2026, 10, 24)
    b = cost_for(ZIN, "buy", 2500, 40, product="intraday", on=on, multiplier=1)
    assert b.lines == {
        "in_nse_eq.exchange_txn": D("3.0699"), "in_nse_eq.ipft": D("0.0001"),
        "in_nse_eq.sebi_fee": D("0.1"), "in_nse_eq.stamp_duty": D("3"),
        "in_nse_eq.gst": D("0.5706"), "zerodha_in_eq.brokerage": D("20"),
        "zerodha_in_eq.gst": D("3.6")}
    assert b.total == D("30.3406") and b.currency == "INR"
    assert b.schedule == "in_nse_eq+zerodha_in_eq" and b.rate_set == "2026-03-01+2026-10-24"
    assert b.backdated is False
    s = cost_for(ZIN, "sell", 2500, 40, product="intraday", on=on, multiplier=1)
    assert s.lines["in_nse_eq.stt"] == D("25") and "in_nse_eq.stamp_duty" not in s.lines
    assert s.total == D("52.3406")


def test_in_eq_delivery_buy_and_sell():
    on = date(2026, 10, 24)
    b = cost_for(ZIN, "buy", 2500, 40, product="delivery", on=on, multiplier=1)
    assert b.lines["in_nse_eq.stt"] == D("100") and b.lines["in_nse_eq.stamp_duty"] == D("15")
    assert b.lines["zerodha_in_eq.brokerage"] == D("0") and b.lines["zerodha_in_eq.gst"] == D("0")
    assert b.total == D("118.7406")
    s = cost_for(ZIN, "sell", 2500, 40, product="delivery", on=on, multiplier=1)
    assert s.total == D("103.7406")


def test_costs_use_the_rate_set_in_force_on_the_trade_date():
    # 2024-10-01 is the first statutory set: the day before has no rate at all.
    with pytest.raises(While25Error) as e:
        cost_for(ZIN, "sell", 2500, 40, product="intraday", on=date(2024, 9, 30), multiplier=1)
    assert code(e) == "COSTS_UNKNOWN"
    c = cost_for(ZIN, "sell", 2500, 40, product="intraday", on=date(2024, 10, 1), multiplier=1)
    assert c.lines["in_nse_eq.exchange_txn"] == D("2.97") and c.lines["in_nse_eq.ipft"] == D("0.1")
    assert c.rate_set == "2024-10-01+2026-10-24" and c.backdated is True
    # The 2026-03-01 set takes over on its day, not before.
    assert cost_for(ZIN, "sell", 2500, 40, product="intraday", on=date(2026, 2, 28),
                    multiplier=1).lines["in_nse_eq.exchange_txn"] == D("2.97")
    assert cost_for(ZIN, "sell", 2500, 40, product="intraday", on=date(2026, 3, 1),
                    multiplier=1).lines["in_nse_eq.exchange_txn"] == D("3.0699")


def test_no_rate_set_raises_never_zero():
    for key in (ZIN, CostKey("US", "NASDAQ", "EQ", "ibkr")):
        with pytest.raises(While25Error) as e:
            cost_for(key, "buy", 100, 1, product="intraday", on=date(2000, 1, 1), multiplier=1)
        assert code(e) == "COSTS_UNKNOWN"


def test_in_fut_stt_boundary_2026_04_01():
    k = CostKey("IN", "NFO", "FUT", "zerodha")
    before = cost_for(k, "sell", 25000, 75, product="intraday", on=date(2026, 3, 31), multiplier=1)
    assert before.lines == {
        "in_nse_fut.stt": D("375"), "in_nse_fut.exchange_txn": D("34.310625"),
        "in_nse_fut.ipft": D("0.001875"), "in_nse_fut.sebi_fee": D("1.875"),
        "in_nse_fut.gst": D("6.51375"), "zerodha_in_fut.brokerage": D("20"),
        "zerodha_in_fut.gst": D("3.6")}
    on = cost_for(k, "sell", 25000, 75, product="intraday", on=date(2026, 4, 1), multiplier=1)
    assert on.lines["in_nse_fut.stt"] == D("937.5")
    assert on.total - before.total == D("562.5")
    buy = cost_for(k, "buy", 25000, 75, product="delivery", on=date(2026, 4, 1), multiplier=1)
    assert "in_nse_fut.stt" not in buy.lines and buy.lines["in_nse_fut.stamp_duty"] == D("37.5")


def test_in_fut_turnover_uses_the_multiplier():
    k = CostKey("IN", "NFO", "FUT", "zerodha")
    a = cost_for(k, "sell", 250, 75, product="intraday", on=date(2026, 4, 1), multiplier=100)
    assert a.lines["in_nse_fut.stt"] == D("937.5")


def test_in_opt_premium_basis_and_stt_boundary():
    k = CostKey("IN", "NFO", "OPT", "zerodha")
    s = cost_for(k, "sell", 120, 75, product="intraday", on=date(2026, 4, 1), multiplier=1)
    assert s.lines == {
        "in_nse_opt.stt": D("13.5"), "in_nse_opt.exchange_txn": D("3.197691"),
        "in_nse_opt.ipft": D("0.000009"), "in_nse_opt.sebi_fee": D("0.009"),
        "in_nse_opt.gst": D("0.577206"), "zerodha_in_opt.brokerage": D("20"),
        "zerodha_in_opt.gst": D("3.6")}
    assert cost_for(k, "sell", 120, 75, product="intraday", on=date(2026, 3, 31),
                    multiplier=1).lines["in_nse_opt.stt"] == D("9")


@pytest.mark.parametrize("broker,brokerage", [("upstox", D("100"))])
def test_in_eq_every_real_broker(broker, brokerage):
    c = cost_for(CostKey("IN", "NSE", "EQ", broker, "RELIANCE"), "buy", 2500, 40, product="intraday",
                 on=date(2026, 10, 24), multiplier=1)
    assert c.lines[f"{broker}_in_eq.brokerage"] == min(brokerage, D("20"))


def test_upstox_delivery_is_per_order():
    c = cost_for(CostKey("IN", "NSE", "EQ", "upstox", "RELIANCE"), "buy", 2500, 40, product="delivery",
                 on=date(2026, 10, 24), multiplier=1)
    assert c.lines["upstox_in_eq.brokerage"] == D("20") and c.lines["upstox_in_eq.gst"] == D("3.6")


IB = CostKey("US", "NASDAQ", "EQ", "ibkr")


def test_us_eq_sec_fee_is_sell_only_and_the_commission_minimum():
    on = date(2026, 6, 1)
    s = cost_for(IB, "sell", 200, 100, product="intraday", on=on, multiplier=1)
    assert s.lines == {"us_eq.sec_fee": D("0.412"), "us_eq.finra_taf": D("0.0195"),
                       "ibkr_us_eq.commission": D("1.0"), "ibkr_us_eq.cat_fee": D("0.0003")}
    assert s.total == D("1.4318") and s.currency == "USD"
    b = cost_for(IB, "buy", 200, 100, product="intraday", on=on, multiplier=1)
    assert b.lines == {"ibkr_us_eq.commission": D("1.0"), "ibkr_us_eq.cat_fee": D("0.0003")}


def test_us_eq_taf_cap():
    s = cost_for(IB, "sell", 10, 100_000, product="delivery", on=date(2026, 6, 1), multiplier=1)
    assert s.lines["us_eq.finra_taf"] == D("9.79")
    assert s.lines["ibkr_us_eq.commission"] == D("500")


def test_the_finra_pause_and_its_until_boundary():
    def taf(d):
        return cost_for(IB, "sell", 200, 100, product="intraday", on=d, multiplier=1).lines["us_eq.finra_taf"]
    assert taf(date(2026, 9, 30)) == D("0.0195")
    assert taf(date(2026, 10, 1)) == D("0")
    assert taf(date(2026, 12, 31)) == D("0")
    assert taf(date(2027, 1, 1)) == D("0.0195")


@pytest.mark.parametrize("ex", ["NYSE", "NASDAQ", "ARCA", "AMEX", "BATS"])
def test_every_us_equity_exchange_has_the_same_statutory_schedule(ex):
    c = cost_for(CostKey("US", ex, "EQ", "ibkr"), "sell", 200, 100, product="intraday",
                 on=date(2026, 6, 1), multiplier=1)
    assert c.schedule == "us_eq+ibkr_us_eq"


def test_us_sec_fee_2025_zero_is_an_explicit_line():
    c = cost_for(IB, "sell", 200, 100, product="intraday", on=date(2025, 6, 1), multiplier=1)
    assert c.lines["us_eq.sec_fee"] == D("0") and c.lines["us_eq.finra_taf"] == D("0.0166")


def test_us_opt_per_contract_and_premium():
    k = CostKey("US", "OPRA", "OPT", "alpaca")
    s = cost_for(k, "sell", 2.5, 10, product="intraday", on=date(2026, 6, 1), multiplier=100)
    assert s.lines == {"us_opt.sec_fee": D("0.0515"), "us_opt.finra_taf": D("0.0329"),
                       "alpaca_us_opt.commission": D("0"), "alpaca_us_opt.orf": D("0.15"),
                       "alpaca_us_opt.occ_clearing": D("0.25"), "alpaca_us_opt.cat_fee": D("0.003")}
    assert s.total == D("0.4874")


def test_us_crypto_taker_with_no_statutory_charges():
    k = CostKey("US", "CRYPTO", "CRYPTO", "alpaca")
    for side in ("buy", "sell"):
        c = cost_for(k, side, 65000, D("0.5"), product="intraday", on=date(2026, 10, 24), multiplier=1)
        assert c.lines == {"alpaca_us_crypto.commission": D("81.25")} and c.total == D("81.25")
        assert c.schedule == "us_crypto+alpaca_us_crypto"
    with pytest.raises(While25Error) as e:
        cost_for(k, "buy", 65000, 1, product="intraday", on=date(2024, 5, 21), multiplier=1)
    assert code(e) == "COSTS_UNKNOWN"


def test_a_bse_fill_is_refused_never_costed_as_nse():
    with pytest.raises(While25Error) as e:
        cost_for(CostKey("IN", "BSE", "EQ", "zerodha"), "buy", 100, 1, product="intraday",
                 on=date(2026, 10, 24), multiplier=1)
    assert code(e) == "COSTS_UNKNOWN" and "BSE" in str(e.value)


@pytest.mark.parametrize("ex", ["BFO", "MCX", "CDS"])
def test_other_unscheduled_indian_exchanges_refuse(ex):
    with pytest.raises(While25Error) as e:
        cost_for(CostKey("IN", ex, "FUT", "zerodha"), "buy", 100, 1, product="intraday",
                 on=date(2026, 10, 24), multiplier=1)
    assert code(e) == "COSTS_UNKNOWN"


def test_otc_is_refused():
    with pytest.raises(While25Error) as e:
        cost_for(CostKey("US", "OTC", "EQ", "ibkr"), "buy", 1, 1, product="intraday",
                 on=date(2026, 10, 24), multiplier=1)
    assert code(e) == "COSTS_UNKNOWN"


@pytest.mark.parametrize("key", [CostKey("US", "NASDAQ", "EQ", "zerodha"),
                                 CostKey("IN", "NSE", "EQ", "ibkr", "RELIANCE"),
                                 CostKey("IN", "NSE", "EQ", "nobody", "RELIANCE"),
                                 CostKey("IN", "NSE", "EQ", "", "RELIANCE"),
                                 CostKey("US", "OPRA", "OPT", "ibkr")])
def test_a_missing_broker_schedule_is_refused(key):
    with pytest.raises(While25Error) as e:
        cost_for(key, "buy", 100, 1, product="intraday", on=date(2026, 10, 24), multiplier=1)
    assert code(e) == "COSTS_UNKNOWN"


def test_a_costs_unknown_names_the_way_out_once():
    # Binance USD-M futures has no cost schedule: the user states the costs,
    # and the refusal says how. Its broker is "binance", the one account (no
    # "binance_futures" broker any more).
    k = CostKey("GLOBAL", "CRYPTO", "FUT", "binance")
    with pytest.raises(While25Error) as e:
        cost_for(k, "buy", 80000, D("0.01"), product="intraday", on=date(2026, 11, 5), multiplier=1)
    msg = str(e.value)
    assert code(e) == "COSTS_UNKNOWN" and "refused rather than costed as zero" in msg
    assert msg.count("zero or custom costs need no cost schedule") == 1
    assert "Settings, Backtest, Costs" in msg and 'backtest.assume(costs="zero")' in msg
    assert e.value.message == msg
    # costs() reaches cost_for(): the way out is still said once.
    perp = replace(inst(tick="0.1", key="PERP:GLOBAL:BTC-USDT@BINA"), country_code="GLOBAL",
                   exchange="CRYPTO", instrument_type="FUTURE", broker_id="binance",
                   quote_currency="USDT", settlement_currency="USDT")
    with pytest.raises(While25Error) as e:
        costs(perp, "buy", 80000, D("0.01"), product="intraday", on=date(2026, 11, 5))
    assert code(e) == "COSTS_UNKNOWN"
    assert str(e.value).count("zero or custom costs need no cost schedule") == 1


def test_a_backdated_broker_tariff_is_flagged_and_names_its_set():
    c = cost_for(ZIN, "buy", 2500, 40, product="intraday", on=date(2026, 10, 23), multiplier=1)
    assert c.backdated is True and c.rate_set.endswith("+2026-10-24")
    assert c.derivation["backdated"] is True
    assert c.derivation["rate_sets"] == {"in_nse_eq": "2026-03-01", "zerodha_in_eq": "2026-10-24"}
    assert cost_for(ZIN, "buy", 2500, 40, product="intraday", on=date(2026, 10, 24),
                    multiplier=1).backdated is False


def test_cost_inputs_are_validated():
    on = date(2026, 10, 24)
    cases = [
        (dict(side="hold"), "BAD_SIDE"),
        (dict(product="any"), "BAD_PRODUCT"),
        (dict(product="mtf"), "BAD_PRODUCT"),
        (dict(qty=0), "BAD_QTY"),
        (dict(qty=-1), "BAD_QTY"),
        (dict(qty=float("nan")), "BAD_QTY"),
        (dict(price=0), "BAD_PRICE"),
        (dict(price=-5), "BAD_PRICE"),
        (dict(price=float("inf")), "BAD_PRICE"),
        (dict(on="2026-10-24"), "BAD_DATE"),
        (dict(on=datetime(2026, 10, 24, tzinfo=timezone.utc)), "BAD_DATE"),
        (dict(multiplier=None), "RULES_UNKNOWN"),
        (dict(multiplier=0), "RULES_UNKNOWN"),
    ]
    for over, want in cases:
        kw = dict(side="buy", price=2500, qty=40, product="intraday", on=on, multiplier=1)
        kw.update(over)
        with pytest.raises(While25Error) as e:
            cost_for(ZIN, kw.pop("side"), kw.pop("price"), kw.pop("qty"), **kw)
        assert code(e) == want, over


def test_a_temporary_rate_set_past_its_until_with_no_successor_refuses(tmp_path, monkeypatch):
    sched = [
        {"schedule": "x_stat", "country": "IN", "segment": "EQ", "currency": "INR", "broker": None,
         "non_equity": {"as_of": "2026-10-23", "sources": ["https://x"], "symbols": {"ETF": ["NIFTYBEES"]}}, 
         "exchanges": ["NSE"], "rate_sets": [{"effective_from": "2026-01-01", "until": "2026-01-31",
                                               "source": "s", "charges": []}]},
        {"schedule": "x_brk", "country": "IN", "segment": "EQ", "currency": "INR", "broker": "zerodha",
         "rate_sets": [{"effective_from": "2026-01-01", "source": "s", "charges": []}]},
    ]
    (tmp_path / "x.json").write_text(json.dumps(sched))
    monkeypatch.setattr(bt, "_BUNDLED", tmp_path)
    bt._schedules.cache_clear()
    try:
        assert cost_for(ZIN, "buy", 1, 1, product="intraday", on=date(2026, 1, 31), multiplier=1).total == 0
        with pytest.raises(While25Error) as e:
            cost_for(ZIN, "buy", 1, 1, product="intraday", on=date(2026, 2, 1), multiplier=1)
        assert code(e) == "COSTS_UNKNOWN"
    finally:
        bt._schedules.cache_clear()


def test_a_test_only_broker_schedule_is_refused_for_a_real_broker(tmp_path, monkeypatch):
    sched = [
        {"schedule": "x_stat", "country": "IN", "segment": "EQ", "currency": "INR", "broker": None,
         "non_equity": {"as_of": "2026-10-23", "sources": ["https://x"], "symbols": {"ETF": ["NIFTYBEES"]}}, 
         "exchanges": ["NSE"], "rate_sets": [{"effective_from": "2026-01-01", "source": "s", "charges": []}]},
        {"schedule": "x_brk", "country": "IN", "segment": "EQ", "currency": "INR", "broker": "zerodha",
         "test_only": True,
         "rate_sets": [{"effective_from": "2026-01-01", "source": "test fixture", "charges": []}]},
    ]
    (tmp_path / "x.json").write_text(json.dumps(sched))
    monkeypatch.setattr(bt, "_BUNDLED", tmp_path)
    bt._schedules.cache_clear()
    try:
        with pytest.raises(While25Error) as e:
            cost_for(ZIN, "buy", 1, 1, product="intraday", on=date(2026, 2, 1), multiplier=1)
        assert code(e) == "COSTS_UNKNOWN"
    finally:
        bt._schedules.cache_clear()


def test_cost_derivation_records_everything_to_recompute():
    c = cost_for(ZIN, "buy", 2500, 40, product="intraday", on=date(2026, 10, 24), multiplier=1)
    assert c.derivation == {
        "key": {"country": "IN", "exchange": "NSE", "segment": "EQ", "broker": "zerodha",
                "symbol": "RELIANCE"},
        "side": "buy", "price": D("2500"), "qty": D("40"), "multiplier": D("1"),
        "product": "intraday", "on": "2026-10-24",
        "schedules": ["in_nse_eq", "zerodha_in_eq"],
        "rate_sets": {"in_nse_eq": "2026-03-01", "zerodha_in_eq": "2026-10-24"},
        "backdated": False}


def test_costs_are_identical_on_a_rerun():
    a = cost_for(IB, "sell", 200.37, 137, product="intraday", on=date(2026, 6, 1), multiplier=1)
    with localcontext() as ctx:
        ctx.prec = 3
        b = cost_for(IB, "sell", 200.37, 137, product="intraday", on=date(2026, 6, 1), multiplier=1)
    assert asdict(a) == asdict(b)
    assert a.lines["us_eq.sec_fee"] == D("0.0000206") * D("200.37") * 137


# ---- trade arithmetic, through the explicit-key seam ----------------------------------------

DAY = date(2026, 10, 24)


def _t(i, side, qty, entry, exit_, key=ZIN, product="intraday", on_in=None, on_out=None):
    # A fill's cost date is its bar's exchange date; these move it.
    if on_in and isinstance(entry, Fill):
        entry = replace(entry, date=on_in.isoformat())
    if on_out and isinstance(exit_, Fill):
        exit_ = replace(exit_, date=on_out.isoformat())
    return bt._trade(key, i, side, qty, entry, exit_, product=product)


def _fills(i, o_in, o_out, side="buy"):
    other = "sell" if side == "buy" else "buy"
    return (fill(bar(o_in, o_in + 1, o_in - 1, o_in, t=1_000), side, "open", instrument=i),
            fill(bar(o_out, o_out + 1, o_out - 1, o_out, t=2_000), other, "open", instrument=i))


def test_trade_pnl_is_gross_minus_both_sides_costs():
    i = inst()
    a, b = _fills(i, 2500, 2510)
    t = _t(i, "buy", 40, a, b)
    assert t["gross"] == D("400")
    cin = cost_for(ZIN, "buy", D("2500"), 40, product="intraday", on=DAY, multiplier=1)
    cout = cost_for(ZIN, "sell", D("2510"), 40, product="intraday", on=DAY, multiplier=1)
    assert t["costs_in"] == cin and t["costs_out"] == cout
    assert t["pnl"] == D("400") - cin.total - cout.total
    assert (t["instrument"], t["side"], t["qty"], t["entry_time"], t["exit_time"]) == \
        ("EQ:IN:RELIANCE", "buy", D("40"), 1_000, 2_000)
    assert (t["entry"], t["exit"], t["multiplier"]) == (D("2500"), D("2510"), D("1"))


def test_short_trade_sign():
    i = inst()
    a, b = _fills(i, 2510, 2500, side="sell")
    t = _t(i, "sell", 40, a, b)
    assert t["gross"] == D("400")
    assert t["costs_in"].derivation["side"] == "sell" and t["costs_out"].derivation["side"] == "buy"
    a, b = _fills(i, 2500, 2510, side="sell")
    assert _t(i, "sell", 40, a, b)["gross"] == D("-400")


def test_a_futures_lot_multiplier_scales_gross_and_turnover():
    i = inst(mult="50", key="FUT:IN:NIFTY:20261027")
    a, b = _fills(i, 25000, 25010)
    k = CostKey("IN", "NFO", "FUT", "zerodha")
    t = _t(i, "buy", 2, a, b, key=k)
    assert t["gross"] == D("1000") and t["multiplier"] == D("50")
    assert t["costs_out"].lines["in_nse_fut.stt"] == D("0.0005") * D("25010") * 2 * 50


def test_pnl_is_exact_decimal():
    i = inst(tick="0.01", key="EQ:US:AAPL")
    a, b = _fills(i, 100.1, 100.3)
    t = _t(i, "buy", 3, a, b, key=IB, on_in=date(2026, 6, 1), on_out=date(2026, 6, 1))
    assert t["gross"] == D("0.6") and isinstance(t["pnl"], D)
    assert t["pnl"] == D("0.6") - t["costs_in"].total - t["costs_out"].total


def test_unknown_multiplier_raises():
    i = inst(mult=None)
    a, b = _fills(i, 100, 110)
    with pytest.raises(While25Error) as e:
        _t(i, "buy", 1, a, b)
    assert code(e) == "RULES_UNKNOWN"


def test_trade_derivation_names_both_fills_and_the_schedules():
    i = inst()
    a = fill(bar(2500, 2501, 2499, 2500, t=1_000, day="2026-10-23"), "buy", "open", instrument=i,
             slippage=Slippage.bps(5))
    b = fill(bar(2510, 2511, 2509, 2510, t=2_000), "sell", "limit", instrument=i, price=2505)
    t = _t(i, "buy", 40, a, b, product="delivery")   # held overnight
    d = t["derivation"]
    assert d["entry"] == asdict(a) and d["exit"] == asdict(b)
    assert d["slippage"] == {"entry": "bps:5", "exit": "none"}
    assert d["product"] == "delivery" and d["broker"] == "zerodha"
    assert d["schedules"] == {"entry": ["in_nse_eq", "zerodha_in_eq"], "exit": ["in_nse_eq", "zerodha_in_eq"]}
    assert d["rate_sets"]["entry"] == {"in_nse_eq": "2026-03-01", "zerodha_in_eq": "2026-10-24"}
    assert d["backdated"] == {"entry": True, "exit": False}
    assert d["on"] == {"entry": "2026-10-23", "exit": "2026-10-24"}


def test_trade_refuses_mismatched_fills():
    i = inst()
    a, b = _fills(i, 100, 110)
    other = fill(bar(110, 111, 109, 110, t=2_000), "sell", "open", instrument=inst(key="EQ:IN:INFY"))
    cases = [
        (dict(exit_=other), "BAD_FILL"),                 # another instrument's fill
        (dict(entry=b, exit_=a), "BAD_FILL"),            # sides swapped
        (dict(side="sell"), "BAD_FILL"),                 # trade side is not the entry's side
        (dict(side="long"), "BAD_SIDE"),
        (dict(qty=0), "BAD_QTY"),
        (dict(qty=-1), "BAD_QTY"),
        (dict(entry=None), "BAD_FILL"),
    ]
    for over, want in cases:
        kw = dict(side="buy", qty=1, entry=a, exit_=b)
        kw.update(over)
        with pytest.raises(While25Error) as e:
            _t(i, kw["side"], kw["qty"], kw["entry"], kw["exit_"])
        assert code(e) == want, over


def test_exit_before_entry_is_refused_and_same_bar_is_accepted():
    i = inst()
    a = fill(bar(100, 101, 99, 100, t=2_000), "buy", "open", instrument=i)
    b = fill(bar(110, 111, 109, 110, t=1_000), "sell", "open", instrument=i)
    with pytest.raises(While25Error) as e:
        _t(i, "buy", 1, a, b)
    assert code(e) == "BAD_FILL"
    with pytest.raises(While25Error) as e:
        _t(i, "buy", 1, a, a.__class__(**{**asdict(b), "time": 2_000}), on_in=DAY, on_out=date(2026, 10, 23))
    assert code(e) == "BAD_FILL"
    same = fill(bar(100, 105, 99, 104, t=2_000), "sell", "close", instrument=i)
    assert _t(i, "buy", 1, a, same)["gross"] == D("4")


def test_a_trade_is_identical_on_a_rerun():
    i = inst()
    a, b = _fills(i, 2500.05, 2511.35)
    assert _t(i, "buy", 7, a, b) == _t(i, "buy", 7, a, b)


# ---- sessions -----------------------------------------------------------------------------

def _ms(y, mo, d, h=0, mi=0):
    return int(datetime(y, mo, d, h, mi, tzinfo=timezone.utc).timestamp() * 1000)


def _answer(times, interval, calendar, tz, regular=True):
    return {"bars": [{"time": t, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
                      "volume": 1.0, "regular": regular} for t in times],
            "interval": interval, "calendar": calendar, "calendar_tz": tz}


def test_sessions_group_by_exchange_date():
    # XBOM: 03:45 UTC is 09:15 IST, 09:55 UTC is 15:25 IST — the same exchange day.
    times = [_ms(2026, 10, 22, 3, 45), _ms(2026, 10, 22, 9, 55), _ms(2026, 10, 23, 3, 45)]
    got = sessions(_answer(times, "5m", "XBOM", "Asia/Kolkata"))
    assert [s.date for s in got] == [date(2026, 10, 22), date(2026, 10, 23)]
    assert [len(s.bars) for s in got] == [2, 1]
    assert got[0].regular == got[0].bars


def test_sessions_xnys_across_a_dst_change():
    # Fri 2026-03-06 09:30 ET = 14:30 UTC (EST); Mon 2026-03-09 09:30 ET = 13:30 UTC (EDT).
    fri = [_ms(2026, 3, 6, 14, 30) + k * 1_800_000 for k in range(13)]
    mon = [_ms(2026, 3, 9, 13, 30) + k * 1_800_000 for k in range(13)]
    got = sessions(_answer(fri + mon, "30m", "XNYS", "America/New_York"))
    assert [(s.date, len(s.bars)) for s in got] == [(date(2026, 3, 6), 13), (date(2026, 3, 9), 13)]


def test_sessions_a_cme_evening_bar_belongs_to_the_next_day():
    # Sun 2026-10-18 17:00 CDT (22:00 UTC) .. Mon 15:00 CDT is Monday's session;
    # Mon 17:00 CDT .. Tue 15:00 CDT is Tuesday's.
    mon = [_ms(2026, 10, 18, 22) + k * 3_600_000 for k in range(23)]
    tue = [_ms(2026, 10, 19, 22) + k * 3_600_000 for k in range(23)]
    got = sessions(_answer(mon + tue, "1h", "CMES", "America/Chicago"))
    assert [(s.date, len(s.bars)) for s in got] == [(date(2026, 10, 19), 23), (date(2026, 10, 20), 23)]
    assert got[0].bars[0]["time"] == _ms(2026, 10, 18, 22)


def test_sessions_round_the_clock_by_utc_day():
    times = [_ms(2026, 10, 22, 23), _ms(2026, 10, 23, 0), _ms(2026, 10, 23, 1)]
    got = sessions(_answer(times, "1h", "24/7", "UTC"))
    assert [(s.date, len(s.bars)) for s in got] == [(date(2026, 10, 22), 1), (date(2026, 10, 23), 2)]


def test_sessions_daily_bars_by_their_trading_date():
    times = [_ms(2026, 10, 22), _ms(2026, 10, 23)]
    got = sessions(_answer(times, "1D", "XNYS", "America/New_York"))
    assert [s.date for s in got] == [date(2026, 10, 22), date(2026, 10, 23)]


@pytest.mark.parametrize("ans", [{"bars": [], "interval": "1D", "calendar": "XNYS", "calendar_tz": None},
                                 {"bars": [], "interval": "1D", "calendar": "XNYS"},
                                 {"bars": [], "interval": "1D", "calendar": "X", "calendar_tz": "Not/AZone"}])
def test_sessions_without_a_clock_refuse_never_utc(ans):
    with pytest.raises(While25Error) as e:
        sessions(ans)
    assert code(e) == "CALENDAR_UNKNOWN"


@pytest.mark.parametrize("interval", [None, "", "2h"])
def test_sessions_without_a_known_interval_refuse(interval):
    with pytest.raises(While25Error) as e:
        sessions(_answer([_ms(2026, 10, 22)], interval, "XNYS", "America/New_York"))
    assert code(e) == "UNKNOWN_INTERVAL"


def test_sessions_regular_is_the_regular_bars_and_unknown_stays_unknown():
    times = [_ms(2026, 10, 22, 13, 0), _ms(2026, 10, 22, 13, 30), _ms(2026, 10, 22, 14, 0)]
    a = _answer(times, "30m", "XNYS", "America/New_York")
    a["bars"][0]["regular"] = False
    s = sessions(a)[0]
    assert [b["time"] for b in s.regular] == times[1:]
    a["bars"][1]["regular"] = None
    assert sessions(a)[0].regular is None


def test_sessions_of_no_bars_is_empty():
    assert sessions(_answer([], "5m", "XBOM", "Asia/Kolkata")) == []


def test_sessions_copy_and_sort_never_touch_the_answer():
    times = [_ms(2026, 10, 23, 3, 45), _ms(2026, 10, 22, 3, 45)]
    a = _answer(times, "5m", "XBOM", "Asia/Kolkata")
    before = json.dumps(a, sort_keys=True)
    got = sessions(a)
    assert [s.date for s in got] == [date(2026, 10, 22), date(2026, 10, 23)]
    got[0].bars[0]["open"] = 99
    assert json.dumps(a, sort_keys=True) == before
    assert sessions(a) == sessions(a)


def test_backtest_is_exported_from_the_package():
    assert while25.backtest is bt


# ---- fix round 1 ---------------------------------------------------------------------------

@pytest.mark.parametrize("slip,o,tick", [(Slippage.bps(20000), 100, "0.05"),
                                         (Slippage.bps(10000), 100, "0.05"),
                                         (Slippage.bps(9997), 100, "0.05"),   # 0.03 snaps down to 0.00
                                         (Slippage.ticks(40), 1, "0.05"),
                                         (Slippage.ticks(20), 1, "0.05")])
def test_a_sell_slipped_to_zero_or_below_is_refused(slip, o, tick):
    with pytest.raises(While25Error) as e:
        fill(bar(o, o, o, o), "sell", "open", instrument=inst(tick=tick), slippage=slip)
    assert code(e) == "BAD_SLIPPAGE"


def test_a_sell_slipped_to_one_tick_above_zero_is_accepted():
    assert fill(bar(100, 100, 100, 100), "sell", "open", instrument=inst(),
                slippage=Slippage.bps(9995)).price == D("0.05")
    assert fill(bar(1, 1, 1, 1), "sell", "open", instrument=inst(),
                slippage=Slippage.ticks(19)).price == D("0.05")


def test_a_buy_with_huge_slippage_stays_a_price():
    assert fill(bar(100, 100, 100, 100), "buy", "open", instrument=inst(),
                slippage=Slippage.bps(20000)).price == D("300.00")
    assert fill(bar(1, 1, 1, 1), "buy", "open", instrument=inst(),
                slippage=Slippage.ticks(40)).price == D("3.00")


def test_a_level_fill_records_its_level_and_an_open_fill_none():
    i = inst()
    f = fill(bar(98, 99, 97, 98.5), "buy", "limit", instrument=i, price=100)
    assert f.level == D("100") and f.raw == D("98")
    s = fill(bar(95, 96, 94, 95.5), "sell", "stop", instrument=i, price=97)
    assert s.level == D("97")
    assert fill(bar(98, 99, 97, 98.5), "buy", "open", instrument=i).level is None


def test_the_trade_derivation_carries_the_levels():
    i = inst()
    a = fill(bar(2500, 2501, 2499, 2500, t=1_000), "buy", "open", instrument=i)
    b = fill(bar(2510, 2511, 2509, 2510, t=2_000), "sell", "limit", instrument=i, price=2505)
    d = bt._trade(ZIN, i, "buy", 1, a, b, product="intraday")["derivation"]
    assert d["entry"]["level"] is None and d["exit"]["level"] == D("2505")


@pytest.mark.parametrize("text", ["ticks:²", "ticks:٣"])
def test_parse_refuses_non_ascii_digits(text):
    with pytest.raises(While25Error) as e:
        Slippage.parse(text)
    assert code(e) == "BAD_SLIPPAGE"


@pytest.mark.parametrize("t", [None, "1000", 1.5, True])
def test_sessions_refuses_a_bad_bar_time(t):
    a = _answer([_ms(2026, 10, 22, 3, 45)], "5m", "XBOM", "Asia/Kolkata")
    a["bars"][0]["time"] = t
    with pytest.raises(While25Error) as e:
        sessions(a)
    assert code(e) == "BAD_BAR"


def test_sessions_refuses_a_bar_without_a_time():
    a = _answer([_ms(2026, 10, 22, 3, 45)], "5m", "XBOM", "Asia/Kolkata")
    del a["bars"][0]["time"]
    with pytest.raises(While25Error) as e:
        sessions(a)
    assert code(e) == "BAD_BAR"


def test_a_schedule_handed_out_cannot_be_changed():
    before = cost_for(ZIN, "sell", 2500, 40, product="intraday", on=DAY, multiplier=1)
    s = next(x for x in bt._schedules() if x["schedule"] == "in_nse_eq")
    with pytest.raises(TypeError):
        s["rate_sets"][-1]["charges"][0]["rate"] = D(0)
    with pytest.raises((TypeError, AttributeError)):
        s["rate_sets"][-1]["charges"].append({})
    assert cost_for(ZIN, "sell", 2500, 40, product="intraday", on=DAY, multiplier=1) == before


def _registry(tmp_path, monkeypatch, schedules):
    (tmp_path / "x.json").write_text(json.dumps(schedules))
    monkeypatch.setattr(bt, "_BUNDLED", tmp_path)
    bt._schedules.cache_clear()


def _stat(**kw):
    s = {"schedule": "x_stat", "country": "IN", "segment": "EQ", "currency": "INR", "broker": None,
         "non_equity": {"as_of": "2026-10-23", "sources": ["https://x"], "symbols": {"ETF": ["NIFTYBEES"]}}, 
         "exchanges": ["NSE"], "rate_sets": [{"effective_from": "2026-01-01", "source": "s", "charges": []}]}
    s.update(kw)
    return s


def _brk(**kw):
    s = {"schedule": "x_brk", "country": "IN", "segment": "EQ", "currency": "INR", "broker": "zerodha",
         "rate_sets": [{"effective_from": "2026-01-01", "source": "s", "charges": []}]}
    s.update(kw)
    return s


@pytest.fixture
def clear_registry():
    yield
    bt._schedules.cache_clear()


@pytest.mark.parametrize("schedules,word", [
    ([_stat(), _stat(schedule="x_stat2"), _brk()], "x_stat2"),
    ([_stat(), _brk(), _brk(schedule="x_brk2")], "x_brk2"),
])
def test_more_than_one_matching_schedule_is_refused(tmp_path, monkeypatch, clear_registry, schedules, word):
    _registry(tmp_path, monkeypatch, schedules)
    with pytest.raises(While25Error) as e:
        cost_for(ZIN, "buy", 1, 1, product="intraday", on=DAY, multiplier=1)
    assert code(e) == "COSTS_UNKNOWN" and word in str(e.value)


def test_a_currency_mismatch_between_schedules_is_refused(tmp_path, monkeypatch, clear_registry):
    _registry(tmp_path, monkeypatch, [_stat(), _brk(currency="USD")])
    with pytest.raises(While25Error) as e:
        cost_for(ZIN, "buy", 1, 1, product="intraday", on=DAY, multiplier=1)
    assert code(e) == "COSTS_UNKNOWN" and "USD" in str(e.value)


def test_an_unknown_basis_is_refused(tmp_path, monkeypatch, clear_registry):
    charge = {"name": "odd", "basis": "per_moon", "side": "both", "product": "any", "rate": 1,
              "min": None, "max": None, "on": None}
    _registry(tmp_path, monkeypatch, [
        _stat(rate_sets=[{"effective_from": "2026-01-01", "source": "s", "charges": [charge]}]), _brk()])
    with pytest.raises(While25Error) as e:
        cost_for(ZIN, "buy", 1, 1, product="intraday", on=DAY, multiplier=1)
    assert code(e) == "COSTS_UNKNOWN" and "per_moon" in str(e.value)
