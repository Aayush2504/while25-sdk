"""The examples: every file loads, reads as documented, and its logic holds.

Runs against the installed `while25` package alone (no platform, no network):
each example is executed as the platform would load it, its docstring shape
is checked, and the pure functions the examples are built on are tested with
plain data. Handlers that only call the SDK are driven with a small fake
context bound by `while25.use()`.
"""
import importlib.util
import math
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

import while25
from while25 import Instrument, Money, backtest, ui
from while25.backtest import Slippage

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FILES = sorted(p for p in EXAMPLES.rglob("*.py") if "__pycache__" not in p.parts)
NY = ZoneInfo("America/New_York")


def _load(path: Path):
    """Execute one example as its own module, with the workspace folders the
    platform puts on sys.path: the examples root (`from indicators... import`)
    and, for a plugin, its own folder (`from lib... import`)."""
    extra = [str(EXAMPLES)]
    if (path.parent / "plugin.toml").is_file():
        extra.insert(0, str(path.parent))
    name = "example_" + "_".join(path.relative_to(EXAMPLES).with_suffix("").parts).replace("-", "_")
    saved_path, saved_flag = list(sys.path), sys.dont_write_bytecode
    sys.path[:0] = extra
    sys.dont_write_bytecode = True          # leave no __pycache__ in the examples
    for m in [m for m in sys.modules if m == "lib" or m.startswith("lib.")]:
        del sys.modules[m]
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.dont_write_bytecode = saved_flag
        ui.reset()


def ex(rel: str):
    return _load(EXAMPLES / rel)


# ---- every file ---------------------------------------------------------------------

@pytest.mark.parametrize("path", FILES, ids=[str(p.relative_to(EXAMPLES)) for p in FILES])
def test_every_example_loads(path):
    mod = _load(path)
    assert mod.__doc__, f"{path.name} has no module docstring"


@pytest.mark.parametrize("path", FILES, ids=[str(p.relative_to(EXAMPLES)) for p in FILES])
def test_docstring_shape(path):
    """Line 1 a short title, a blank line, the description, and at most one
    `Shows:` line, last."""
    doc = _load(path).__doc__.strip("\n")
    lines = doc.splitlines()
    assert lines[0].strip() and not lines[0].endswith("."), "line 1 is a title"
    assert len(lines[0]) <= 80
    assert lines[1] == "", "a blank line after the title"
    shows = [i for i, line in enumerate(lines) if line.startswith("Shows:")]
    assert len(shows) <= 1
    if shows:
        assert shows[0] == len(lines) - 1, "Shows: is the last line"
        assert lines[shows[0] - 1] == ""
    body = [line for line in lines[2:(shows[0] if shows else None)] if line.strip()]
    assert body, "a description after the title"


@pytest.mark.parametrize("path", FILES, ids=[str(p.relative_to(EXAMPLES)) for p in FILES])
def test_examples_speak_of_the_platform(path):
    text = path.read_text().lower()
    assert "terminal" not in text
    assert ":in:" not in text, "the examples are on US markets"


def test_every_module_class_has_an_id():
    for path in FILES:
        mod = _load(path)
        for obj in vars(mod).values():
            if (isinstance(obj, type) and issubclass(obj, while25.Module)
                    and obj.__module__ == mod.__name__):
                assert obj.id, f"{path.name}: {obj.__name__} has no id"
                assert not obj.missing(), f"{path.name}: {obj.__name__} lacks {obj.missing()}"


def test_plugin_manifest():
    import tomllib
    plugins = [p.parent for p in EXAMPLES.rglob("plugin.toml")]
    assert plugins
    for folder in plugins:
        m = tomllib.loads((folder / "plugin.toml").read_text())
        assert m["name"] == folder.name
        assert m["version"] and (folder / m["entrypoint"]).is_file()
        assert isinstance(m["requires"], list)


def test_readme_lists_every_example():
    readme = (EXAMPLES / "README.md").read_text()
    for path in FILES:
        if path.parent.name == "lib":
            continue
        rel = path.relative_to(EXAMPLES).as_posix()
        target = rel if "index-breadth" not in rel else "apps/index-breadth/"
        assert target in readme, f"README.md does not list {rel}"


# ---- fakes --------------------------------------------------------------------------

AAPL = Instrument(
    instrument_key="EQ:US:AAPL", symbol="AAPL", size_increment=Decimal(1), min_qty=Decimal(1),
    max_qty=None, lot_multiple=None, price_increment=Decimal("0.01"),
    sub_band_price_increment=None, price_band_floor=None, multiplier=Decimal(1),
    min_notional=None, quote_currency="USD", settlement_currency="USD", tradeable=True,
    untradeable_reason="", exchange="NASDAQ", instrument_type="EQ", country_code="US",
    broker_id="ibkr")


def inst(key, symbol=None):
    return Instrument(**{**AAPL.__dict__, "instrument_key": key, "symbol": symbol or key.split(":")[-1]})


class Orders:
    def __init__(self, mine=()):
        self.calls, self._mine, self.fail = [], list(mine), {}

    def _do(self, what, *args, **kw):
        self.calls.append((what, args, kw))
        if what in self.fail:
            raise self.fail.pop(what)
        return {"order_id": f"OID-{len(self.calls)}", "ok": True}

    def buy(self, key, quantity=None, **kw):
        return self._do("buy", key, quantity, **kw)

    def sell(self, key, quantity=None, **kw):
        return self._do("sell", key, quantity, **kw)

    def bracket(self, key, side, quantity=None, **kw):
        return self._do("bracket", key, side, quantity, **kw)

    def modify(self, order_id, **kw):
        return self._do("modify", order_id, **kw)

    def cancel(self, order_id):
        return self._do("cancel", order_id)

    def square_off(self, bracket_id):
        return self._do("square_off", bracket_id)

    def mine(self, instrument_key=None):
        return list(self._mine)


class Fake:
    """Just enough of a running module's context for a handler to run."""

    def __init__(self, params=None, mine=None, orders=None, instrument=AAPL, **extra):
        self.params = params or {}
        self.logs, self.notices, self.emitted = [], [], []
        self.orders = orders or Orders()
        held = mine or {}
        self.portfolio = SimpleNamespace(my_position=lambda key: held.get(key),
                                         **extra.pop("portfolio", {}))
        self.data = SimpleNamespace(instrument=lambda key: instrument, **extra.pop("data", {}))
        for k, v in extra.items():
            setattr(self, k, v)

    def log(self, message, level="info"):
        self.logs.append((level, message))

    def notify(self, message, title="", level="info", symbol=""):
        self.notices.append((title, message, level, symbol))

    def emit(self, name, payload):
        self.emitted.append((name, payload))


def err(code, key=None):
    e = while25.While25Error(code.lower(), code)
    e.idempotency_key = key
    return e


def ms(dt):
    return int(dt.timestamp() * 1000)


def daily_bars(closes, start=date(2024, 1, 2), spread=1.0):
    """Daily bars on weekdays, open at the previous close, as history_span gives them."""
    out, d, prev = [], start, closes[0]
    for c in closes:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        o = prev
        out.append({"time": ms(datetime(d.year, d.month, d.day, tzinfo=NY)), "date": d.isoformat(),
                    "interval": "1D", "open": o, "high": max(o, c) + spread,
                    "low": min(o, c) - spread, "close": c, "volume": 1000, "regular": True})
        prev, d = c, d + timedelta(days=1)
    return out


def m15_bars(day, closes, spread=0.2):
    """Regular-session 15-minute bars from 9:30 New York."""
    t0 = datetime(day.year, day.month, day.day, 9, 30, tzinfo=NY)
    out, prev = [], closes[0]
    for i, c in enumerate(closes):
        o = prev
        out.append({"time": ms(t0 + timedelta(minutes=15 * i)), "date": day.isoformat(),
                    "interval": "15m", "open": o, "high": max(o, c) + spread,
                    "low": min(o, c) - spread, "close": c, "volume": 100, "regular": True})
        prev = c
    return out


def live_bars(closes, t0=datetime(2026, 3, 2, 9, 30, tzinfo=NY), minutes=5, spread=0.1):
    """Bars as an @on.bar handler gets them (time_ms)."""
    return [{"time_ms": ms(t0 + timedelta(minutes=minutes * i)), "open": c, "high": c + spread,
             "low": c - spread, "close": c, "volume": 100, "symbol": "EQ:US:AAPL"}
            for i, c in enumerate(closes)]


ZERO = backtest.assume(costs="zero")


# ---- strategies ---------------------------------------------------------------------

def test_sma_trend_targets_and_orders():
    m = ex("strategies/sma_trend.py")
    assert m.target_shares([1, 2, 3], 2, 5, 10) is None
    assert m.target_shares([1, 2, 3, 4, 5], 2, 5, 10) == 10
    assert m.target_shares([5, 4, 3, 2, 1], 2, 5, 10) == 0
    s = m.SmaTrend()
    s.msft.rows = [{"close": float(c), "time_ms": i} for i, c in enumerate(range(1, 120))]
    fake = Fake({"fast": 5, "slow": 20, "shares": 7}, mine={"EQ:US:MSFT": {"quantity": Decimal(2)}})
    with while25.use(fake):
        s.on_bar(fake, s.msft.last)
    assert fake.orders.calls == [("buy", ("EQ:US:MSFT", Decimal(5)), {"tag": "sma_trend"})]


def test_opening_range_and_sizing():
    m = ex("strategies/opening_range_breakout.py")
    bars = live_bars([100, 101, 102, 101, 103, 104, 105])
    assert m.opening_range(bars[:3], 15) is None          # the range is not finished
    assert m.opening_range(bars, 15) == (102.1, 99.9)
    assert m.opening_range(bars, 30) == (104.1, 99.9)
    stop, target = m.bracket_levels(AAPL, 103.0, 102.1, 99.9, 2.0)
    assert (stop, target) == (Decimal("99.90"), Decimal("107.40"))
    assert m.shares_for(200, 103.0, stop, AAPL.step) == 64
    assert m.shares_for(200, 99.0, stop, AAPL.step) == 0


def test_opening_range_moves_the_stop_to_break_even():
    m = ex("strategies/opening_range_breakout.py")
    s = m.OpeningRangeBreakout()
    fake = Fake({"range_minutes": 15, "risk_usd": 200.0, "reward": 2.0},
                orders=Orders(), warmup=None)
    bars = live_bars([100, 101, 102, 101, 103, 104, 105, 106])
    with while25.use(fake):
        s.inst, s.bars, s.day = AAPL, [], None
        s.entry_id = s.entry_price = None
        s.at_break_even = False
        for b in bars[:7]:
            s.on_bar(fake, b)
        assert [c[0] for c in fake.orders.calls] == ["bracket"]
        assert fake.orders.calls[0][2]["stop_loss"] == Decimal("99.90")
        s.on_order(fake, {"event": "FILL", "order_id": s.entry_id, "average_price": Decimal("103.00")})
        s.on_bar(fake, {**bars[7], "close": 106.5})
    assert fake.orders.calls[-1] == ("modify", (s.entry_id + "-SL",), {"trigger_price": Decimal("103.00")})


def test_limit_entry_pegging():
    m = ex("strategies/limit_entry_modify_cancel.py")
    assert m.peg_price(AAPL, 190.004, 2) == Decimal("189.98")
    assert m.needs_repeg(AAPL, Decimal("189.98"), Decimal("190.03"), 3) is True
    assert m.needs_repeg(AAPL, Decimal("189.98"), Decimal("190.00"), 3) is False
    assert m.timed_out(None, 999, 10) is False and m.timed_out(0, 10, 10) is True


def test_trailing_stop_is_placed_on_the_entry_fill():
    m = ex("strategies/trailing_stop_exit.py")
    bars = [{"high": 10 + i, "low": 8 + i, "close": 9 + i} for i in range(30)]
    assert m.atr(bars, 14) == pytest.approx(2.0)
    assert m.breaks_out(bars[:-1] + [{"high": 50, "low": 40, "close": 49}], 20)
    assert m.trail_distance(AAPL, 2.0049, 3) == Decimal("6.02")
    s = m.TrailingBreakout()
    s.inst = AAPL
    s.daily.rows = bars
    params = {"atr_length": 14, "atr_mult": 3.0, "broker_held": True}
    fake = Fake(params)
    with while25.use(fake):
        s.on_fill(fake, {"side": "BUY", "status": "COMPLETE", "filled_quantity": Decimal(10)})
    what, args, kw = fake.orders.calls[0]
    assert (what, args) == ("sell", ("EQ:US:AAPL", Decimal(10)))
    assert kw["order_type"] == "TRAIL" and kw["reduce_only"] and kw["trail_amount"] == Decimal("6.00")
    assert kw["held_by"] == "broker" and kw["validity"] == "gtc"


def test_weekly_buys_once_and_falls_back_to_shares(tmp_path, monkeypatch):
    m = ex("strategies/weekly_cash_buys.py")
    monday = datetime(2026, 11, 30, 10, 0, tzinfo=NY)
    assert m.due(monday, "Monday", None) and not m.due(monday, "Monday", m.week_of(monday.date()))
    assert not m.due(monday, "Tuesday", None)
    assert m.whole_shares(500, 160.0, Decimal(1)) == 3 and m.whole_shares(500, None, None) == 0
    state = tmp_path / "s.json"
    m.save_state({"last_week": "2026-W49"}, state)
    assert m.load_state(state) == {"last_week": "2026-W49"}
    assert m.load_state(tmp_path / "missing.json") == {}

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(m, "datetime", SimpleNamespace(now=lambda tz: monday))
    s = m.WeeklyCashBuys()
    orders = Orders()
    orders.fail["buy"] = err("AMOUNT_NOT_TAKEN")
    fake = Fake({"symbol": "EQ:US:SPY", "dollars": 1000.0, "weekday": "Monday"}, orders=orders,
                market=SimpleNamespace(is_open=lambda k: True))
    fake.data.quote = lambda k: {"ltp": 600.0}
    with while25.use(fake):
        s.key, s.state = "EQ:US:SPY", {}
        s.check(fake)
        s.check(fake)                                       # the same week: nothing more
    assert [c[0] for c in orders.calls] == ["buy", "buy"]
    assert orders.calls[0][2] == {"amount": 1000.0, "tag": "weekly_buy"}
    assert orders.calls[1][1] == ("EQ:US:SPY", Decimal(1))
    assert m.load_state()["last_week"] == m.week_of(monday.date())


def test_place_once():
    m = ex("strategies/idempotent_retry.py")
    sent = []

    def send_timeout_then_dup(key):
        sent.append(key)
        raise err("TIMEOUT", key="K-1") if len(sent) == 1 else err("DUPLICATE_ORDER")

    assert m.place_once(send_timeout_then_dup, "K-0", sleep=lambda s: None) is None
    assert sent == ["K-0", "K-1"]

    calls = []

    def busy_then_ok(key):
        calls.append(key)
        if len(calls) == 1:
            raise err("BUSY")
        return {"order_id": "OID-9"}

    assert m.place_once(busy_then_ok, "K", sleep=lambda s: None) == {"order_id": "OID-9"}
    with pytest.raises(while25.While25Error):
        m.place_once(lambda k: (_ for _ in ()).throw(err("NO_LIVE_GRANT")), "K", sleep=lambda s: None)
    assert m.order_key(date(2026, 12, 1)) == "msft_daily-2026-12-01"


def test_risk_sizing_from_the_available_figure():
    m = ex("strategies/risk_sized_entry.py")
    funds = {"figures": [{"roles": [], "value": Decimal(5), "currency": "USD"},
                         {"roles": ["available"], "value": Decimal("40000"), "currency": "USD"}]}
    assert m.available_money(funds) == (Decimal("40000"), "USD")
    assert m.available_money(None) is None
    assert m.available_money({"figures": []}) is None
    trigger, limit, stop = m.entry_levels(AAPL, 420.004, 410.016, 1, 5)
    assert (trigger, limit, stop) == (Decimal("420.01"), Decimal("420.06"), Decimal("410.00"))
    assert m.risk_shares(Decimal("40000"), 0.5, limit, stop, Decimal(1)) == 19


def test_option_exit_rules():
    m = ex("strategies/atm_call_breakout.py")
    assert m.exit_reason(Decimal("4.00"), 6.0, 50, 30) == "take"
    assert m.exit_reason(Decimal("4.00"), 2.79, 50, 30) == "stop"
    assert m.exit_reason(Decimal("4.00"), 4.5, 50, 30) is None
    assert m.exit_reason(None, 4.5, 50, 30) is None
    bars = live_bars([100, 101, 100.5, 102], minutes=15)
    assert m.new_session_high(bars) and not m.new_session_high(bars[:3])


def test_spread_pricing():
    m = ex("strategies/spy_bull_call_spread.py")
    assert m.mid(AAPL, {"bid": 4.1, "ask": 4.3}) == Decimal("4.20")
    assert m.mid(AAPL, {"bid": None, "ask": 4.3}) is None
    assert m.net_debit(Decimal("4.20"), Decimal("1.70")) == Decimal("2.50")


def test_futures_trend_and_roll():
    m = ex("strategies/index_futures_trend.py")
    up = [{"close": float(c), "high": c + 1, "low": c - 1} for c in range(1, 40)]
    assert m.wanted(up, 20) == "long" and m.wanted(up[::-1], 20) == "flat"
    assert m.wanted(up[:5], 20) is None
    assert m.needs_roll("FUT:US:MES:202612", "FUT:US:MES:202703")
    assert not m.needs_roll(None, "FUT:US:MES:202703")


def test_futures_close_handles_an_unfilled_entry():
    m = ex("strategies/index_futures_trend.py")
    s = m.IndexFuturesTrend()
    orders = Orders()
    orders.fail["square_off"] = err("NOTHING_HELD")
    fake = Fake({}, orders=orders)
    with while25.use(fake):
        s.held_key, s.bracket_id = "FUT:US:MES:202612", "B-1"
        s.close()
    assert [c[0] for c in orders.calls] == ["square_off", "cancel"]
    assert s.bracket_id is None


def test_two_strategies_size_from_their_own_part():
    m = ex("strategies/two_strategies_one_account.py")
    assert m.own_quantity(None) == 0 and m.own_quantity({"quantity": Decimal(5)}) == 5
    assert m.zscore([1, 1, 1], 3) is None
    assert m.zscore([1, 2, 3], 3) == pytest.approx(1.2247, abs=1e-4)
    s = m.NvdaReversion()
    s.fast.rows = [{"close": c} for c in [100.0] * 29 + [110.0]]
    fake = Fake(mine={"EQ:US:NVDA": {"quantity": Decimal(5)}})
    with while25.use(fake):
        s.on_bar(fake, s.fast.last)
    assert fake.orders.calls == [("sell", ("EQ:US:NVDA", Decimal(5)), {"tag": "nvda_revert"})]
    assert m.NvdaTrend.id != m.NvdaReversion.id


def test_ai_dip_measure_and_signal():
    m = ex("strategies/ai_checked_dip_buyer.py")
    rows = live_bars([100, 99, 98.4])
    assert m.dip_pct(rows) == pytest.approx(1.6)
    assert m.dip_pct(rows[:1]) is None
    assert set(m.compact(rows)[0]) == {"t", "o", "h", "l", "c", "v"}
    assert m.AiCheckedDipBuyer.monitors == [m.DipWatch]
    w = m.DipWatch()
    fake = Fake()
    with while25.use(fake):
        w.judged(fake, "drop", 98.4)
        w.judged(fake, None, 98.4)
    assert fake.emitted == [("dip_ok", {"close": 98.4})]


def test_scale_in_plan():
    m = ex("strategies/scale_in_with_restart.py")
    assert m.next_action({}, 0, 600, 1, 1, 3) == "buy"
    plan = {"first": 600.0, "done": 1, "avg": 600.0}
    assert m.next_action(plan, 10, 594, 1, 1, 3) == "buy"        # the second tranche, 1% under
    assert m.next_action(plan, 10, 595, 1, 1, 3) is None
    assert m.next_action({"first": 600.0, "done": 3, "avg": 594.0}, 30, 580, 1, 1, 3) is None
    assert m.next_action({"first": 600.0, "done": 2, "avg": 597.0}, 20, 603, 1, 1, 3) == "sell"
    assert m.reconcile(plan, Decimal(0)) == {} and m.reconcile(plan, Decimal(10)) == plan


def test_keltner_breakout_imports_the_indicator():
    m = ex("strategies/keltner_breakout.py")
    assert m.KeltnerChannel.id == "keltner_channel"
    assert m.last([]) is None and m.last([1, 2]) == 2


# ---- indicators ---------------------------------------------------------------------

def chart_bars(closes, start=datetime(2026, 3, 2, 9, 30, tzinfo=NY), minutes=5, volume=100.0):
    return [{"time": ms(start + timedelta(minutes=minutes * i)), "open": c, "high": c + 1,
             "low": c - 1, "close": c, "volume": volume} for i, c in enumerate(closes)]


def compute(cls, bars, params, interval="5m", forming=None):
    fake = SimpleNamespace(bars=bars, params=params, instrument="EQ:US:AAPL",
                           interval=interval, forming=forming, log=lambda *a, **k: None)
    ind = cls()
    with while25.use(fake):
        out = ind.compute(fake)
    assert all(len(v) == len(ind.times) for v in out.values())
    return out


def test_keltner_channel():
    m = ex("indicators/keltner_channel.py")
    assert m.ema([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    out = compute(m.KeltnerChannel, chart_bars([100.0] * 30),
                  {"length": 20, "atr_length": 10, "mult": 2.0})
    assert out["basis"][-1] == pytest.approx(100.0)
    assert out["upper"][-1] == pytest.approx(104.0) and out["lower"][-1] == pytest.approx(96.0)
    assert out["upper"][5] is None
    assert m.KeltnerChannel.warmup({"length": 30, "atr_length": 10}) == 30


def test_session_vwap_restarts_each_session():
    m = ex("indicators/session_vwap.py")
    day1 = chart_bars([100.0, 102.0])
    day2 = chart_bars([200.0], start=datetime(2026, 3, 3, 9, 30, tzinfo=NY))
    vwap, sd = m.session_vwap(day1 + day2)
    assert vwap[1] == pytest.approx(101.0) and vwap[2] == pytest.approx(200.0)
    assert sd[2] == 0.0
    out = compute(m.SessionVwap, day1 + day2, {}, interval="1D")
    assert out["vwap"] == [None, None, None]
    out = compute(m.SessionVwap, chart_bars([10.0, 12.0], volume=0.0), {})
    assert out["vwap"] == [None, None]


def test_return_zscore_counts_the_forming_bar():
    m = ex("indicators/return_zscore.py")
    closes = [100 * math.exp(0.001 * ((-1) ** i)) for i in range(40)]
    bars = chart_bars(closes)
    forming = {**chart_bars([120.0])[0], "time": bars[-1]["time"] + 300_000}
    out = compute(m.ReturnZScore, bars, {"horizon": 1, "window": 20}, forming=forming)
    assert len(out["z"]) == 41 and out["z"][-1] == 4.0      # clipped to the pane
    assert m.zscores([1.0, 1.0, 1.0], 2) == [None, None, None]


# ---- monitors -----------------------------------------------------------------------

def test_breakout_watch_window():
    m = ex("monitors/breakout_watch.py")
    window = [{"high": 10}, {"high": 12}]
    assert m.is_breakout(window, {"close": 12.5}) and not m.is_breakout(window, {"close": 12})
    assert not m.is_breakout([], {"close": 1})
    assert len(m.push([{}] * 20, {"high": 1})) == 20


def test_news_keywords():
    m = ex("monitors/news_alerts.py")
    words = m.keywords(" Guidance, ,SEC ")
    assert words == ["guidance", "sec"]
    assert m.matches({"title": "Apple raises guidance"}, words)
    assert m.matches({"title": "Quiet day", "excerpt": "an SEC filing"}, words)
    assert not m.matches({"title": "Quiet day"}, words)
    assert m.matches({"title": "anything"}, [])


def test_gap_scanner_never_reads_missing_as_zero():
    m = ex("monitors/gap_scanner.py")
    assert m.gap_pct({"open": 103.0, "prev_close": 100.0}) == pytest.approx(3.0)
    assert m.gap_pct({"open": None, "prev_close": 100.0}) is None
    assert m.gap_pct(None) is None
    members = [{"symbol": s} for s in ("AAPL", "MSFT", "NVDA")]
    quotes = [{"open": 97.0, "prev_close": 100.0}, None, {"open": 101.0, "prev_close": 100.0}]
    assert m.biggest_gaps(members, quotes, 2.0, 5) == [("AAPL", pytest.approx(-3.0))]


def test_sec_new_filings():
    pd = pytest.importorskip("pandas")
    m = ex("monitors/sec_filings_watch.py")
    df = pd.DataFrame({"filing_date": [date(2026, 12, 1), date(2026, 11, 2), date(2026, 12, 2)],
                       "report_type": ["8-K", "10-Q", "4"],
                       "report_url": ["u1", "u2", "u3"]})
    got = m.new_filings(df, date(2026, 11, 30))
    assert list(got["report_url"]) == ["u1"]


def test_fill_journal_row(tmp_path):
    m = ex("monitors/fill_journal.py")
    ev = {"timestamp_ms": 1_764_000_000_000, "order_id": "OID-1", "symbol": "AAPL", "side": "BUY",
          "order_type": "LMT", "last_fill_quantity": Decimal(5), "last_fill_price": Decimal("190.10"),
          "filled_quantity": Decimal(5), "average_price": None, "tag": None, "held_by": "",
          "combo_id": None}
    row = m.journal_row(ev)
    assert row["price"] == "190.10" and row["order_average"] == "" and row["tag"] == ""
    path = tmp_path / "j.csv"
    m.append(row, path)
    m.append(row, path)
    assert path.read_text().count("OID-1") == 2 and path.read_text().startswith("time_utc,")


def test_watchlist_key_lookup():
    m = ex("monitors/watchlist_from_settings.py")
    keys = {"EQ:US:AAPL": 1, "EQ:US:MSFT": 2}
    assert m.key_for("EQ:US:MSFT", keys) == "EQ:US:MSFT"
    assert m.key_for("AAPL", keys) == "EQ:US:AAPL" and m.key_for("NVDA", keys) is None
    assert m.moved_pct(100, 103) == pytest.approx(3.0) and m.moved_pct(None, 1) is None


# ---- apps ---------------------------------------------------------------------------

USD = lambda v: Money(Decimal(str(v)), "USD")       # noqa: E731


def test_blocks_dashboard_passes_numbers():
    m = ex("apps/blocks_dashboard.py")
    assert m.figure(None) is None and m.figure(USD("12.5")) == 12.5
    rows = m.position_rows([{"symbol": "AAPL", "quantity": Decimal(3), "pnl": USD(-4)},
                            {"symbol": "MSFT", "quantity": None, "pnl": None}])
    assert rows == [{"symbol": "AAPL", "quantity": 3.0, "pnl": -4.0},
                    {"symbol": "MSFT", "quantity": None, "pnl": None}]


def test_html_dashboard_never_shows_absent_as_zero():
    m = ex("apps/html_dashboard.py")
    assert m.margin_text(None) == ("Unavailable", "c-dim")
    assert m.margin_text({"margin_available": None}) == ("Not stated", "c-dim")
    assert m.money_cell(USD(-3)) == ("-3.00 USD", "c-loss")
    page = m.page([{"symbol": "<b>", "quantity": Decimal(1), "pnl": None}], None)
    assert "&lt;b&gt;" in page and "Unavailable" in page


def test_account_overview_page():
    m = ex("apps/account_overview.py")
    assert m.money_text(None) == ("not stated", "c-dim")
    assert m.figure_text({"kind": "text", "text": "Cash", "value": None}) == "Cash"
    assert m.figure_text({"kind": "money", "value": None}) == "not stated"
    assert m.figure_text({"kind": "percent", "value": Decimal("12.5")}) == "12.50%"
    svg = m.pnl_bars([{"symbol": "AAPL", "pnl": USD(10)}, {"symbol": "MSFT", "pnl": None}])
    assert svg.startswith("<svg") and "P&amp;L not known" in svg
    funds = {"figures": [{"section": "Account", "label": "Buying power", "column": "", "kind": "money",
                          "value": Decimal(1000), "text": None, "currency": "USD", "roles": ["available"]}],
             "assets": []}
    page = m.page(funds, None, {"Day P&L": m.money_text(USD(1))}, [])
    assert "Buying power" in page and "available" in page
    assert "broker has not stated" in m.page(None, "outside service hours", {}, [])


def test_quote_recorder_rows():
    m = ex("apps/quote_recorder.py")
    q = {"ltp": 1.0, "bid": None, "ask": 1.1, "volume": None, "as_of": 5}
    rows = m.rows_for(["EQ:US:SPY", "EQ:US:QQQ"], [q, None], "t")
    assert len(rows) == 1 and rows[0]["symbol"] == "EQ:US:SPY"
    assert m.day_file(date(2026, 12, 1)).as_posix() == "data/quotes/2026-12-01.csv"


def test_strategy_desk_rules():
    m = ex("apps/strategy_desk.py")
    pullback = [{"close": 99.0, "low": 97.0}, {"close": 102.0, "low": 101.0}]
    s = m.signals([{"close": 100.0, "low": 99.0}] * 60 + pullback)
    assert s["dipped"] and m.wants_entry(s) is True
    falling = [{"close": 110.0, "low": 109.0}] * 40 + [{"close": 100.0, "low": 99.0}] * 20
    assert m.wants_entry(m.signals(falling + pullback)) is False   # 20-bar under the 60-bar
    rules = m.entry_rules(m.signals(pullback[:1]))
    assert [r["label"] for r in rules] == ["Previous bar dipped below the average"]
    assert m.PullbackDesk.id and m.SpyPullback.desk is m.PullbackDesk


def test_index_breadth_lib():
    b = ex("apps/index-breadth/lib/breadth.py")
    assert b.above_average([1, 2, 3], 5) is None and b.above_average([1, 2, 3], 3) is True
    assert b.at_extreme([1, 2, 3], 3) == "high" and b.at_extreme([3, 2, 1], 3) == "low"
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(5)]
    series = {"UP": list(zip(days, [1, 2, 3, 4, 5])), "DOWN": list(zip(days, [5, 4, 3, 2, 1])),
              "NEW": [(days[-1], 10)]}
    snap = b.snapshot(series, short=3, long=5, extreme=5)
    assert snap["above_short"] == 50.0 and snap["new_highs"] == 1 and snap["new_lows"] == 1
    assert snap["changes"]["NEW"] is None and snap["advancing"] == 50.0
    hist = b.above_history(series, 3, 3)
    assert [p for _, p in hist] == [50.0, 50.0, 50.0]
    best, worst = b.leaders(snap["changes"], k=1)
    assert best[0][0] == "UP" and worst[0][0] == "DOWN"


# ---- backtests ----------------------------------------------------------------------

def test_crossover_backtest_fills_next_open_and_ends_flat():
    m = ex("backtests/sma_crossover_costs.py")
    closes = [100 - i * 0.5 for i in range(30)] + [85 + i for i in range(30)] + [114 - i for i in range(30)]
    bars = daily_bars(closes)
    trades = m.crossover_trades(bars, AAPL, ZERO, fast=5, slow=20, qty=10)
    assert trades
    by_time = {b["time"]: b for b in bars}
    for t in trades:
        assert t["entry"] == by_time[t["entry_time"]]["open"]     # filled at a bar's open
        assert t["exit_time"] > t["entry_time"]
    a = backtest.assume(costs="custom", custom_flat=1, custom_pct=0)
    costed = m.crossover_trades(bars, AAPL, a, fast=5, slow=20, qty=10)
    assert costed[0]["pnl"] == costed[0]["gross"] - 2


def test_pairs_backtest_trades_both_legs():
    m = ex("backtests/pairs_spy_qqq.py")
    n = 120
    a_closes = [400 + 0.1 * i for i in range(n)]
    b_closes = [300 + 0.1 * i for i in range(n)]
    b_closes[80] = 285                                       # one sharp dislocation
    spy, qqq = daily_bars(a_closes, spread=0.5), daily_bars(b_closes, spread=0.5)
    pairs = m.align(spy, qqq[:-1])
    assert len(pairs) == n - 1
    i_spy, i_qqq = inst("EQ:US:SPY"), inst("EQ:US:QQQ")
    a = backtest.assume(costs="custom", custom_flat=1.0, custom_pct=0)
    trades = m.pair_trades(m.align(spy, qqq), i_spy, i_qqq, a, window=60)
    assert len(trades) % 2 == 0 and trades
    sides = {(t["instrument"], t["side"]) for t in trades[:2]}
    assert sides == {("EQ:US:SPY", "sell"), ("EQ:US:QQQ", "buy")}   # QQQ cheap against SPY
    assert m.shares(50_000, 400.0, Decimal(1)) == 125


def test_daily_filter_never_reads_the_day_it_trades():
    m = ex("backtests/daily_trend_15m_entries.py")
    day = date(2024, 3, 22)                                  # a Friday
    falling = daily_bars([200 - i for i in range(59)] + [400], start=date(2024, 1, 1))
    assert falling[-1]["date"] == day.isoformat()
    bars = m15_bars(day, [100, 101, 102, 103, 104, 105, 106])
    # Only today's own daily bar would turn the trend up: no trade.
    assert m.session_trades(bars, falling, AAPL, ZERO) == []
    known = m.closed_by(falling, "1D", bars[2]["time"] + m.STEP_MS["15m"])
    assert known[-1]["date"] < day.isoformat()
    # The same bars after a rising run of CLOSED days: one trade, filled next open.
    rising = daily_bars([100 + i for i in range(60)], start=date(2024, 1, 1))
    trades = m.session_trades(bars, rising, AAPL, ZERO)
    assert len(trades) == 1 and trades[0]["entry_time"] == bars[3]["time"]
    assert trades[0]["derivation"]["product"] == "intraday"


def test_walk_forward_trains_only_on_the_past():
    np = pytest.importorskip("numpy")
    m = ex("backtests/walk_forward_logistic.py")
    assert m.windows(10, 4, 3) == [(0, 4, 7), (3, 7, 10)]
    rng = np.random.default_rng(0)
    closes = list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 400))))
    bars = daily_bars(closes)
    X, y = m.features(bars), m.labels(bars)
    assert np.isnan(X[:50]).all() and not np.isnan(X[50:]).any()
    assert np.isnan(y[-1]) and set(np.unique(y[:-1])) <= {0.0, 1.0}
    # Changing every bar from a test window on cannot change that window's
    # first decision: the model and its scaling saw nothing from it.
    first = m.walk_forward(bars, train=200, test=50, threshold=0.0)
    t1 = min(first)
    changed = bars[:t1 + 1] + daily_bars([c * 3 for c in closes[t1 + 1:]], start=date(2030, 1, 1))
    again = m.walk_forward(changed, train=200, test=50, threshold=0.0)
    assert again[t1] == pytest.approx(first[t1])
    trades = m.model_trades(bars, AAPL, ZERO, train=200, test=50, threshold=0.0)
    assert trades and all(t["entry_time"] == t["exit_time"] for t in trades)


def test_fill_through_is_stricter_than_touch():
    m = ex("backtests/compare_fill_assumptions.py")
    bars = daily_bars([100, 99, 100, 98, 100], spread=0.0)
    for b, low in zip(bars, [100, 99.0, 99.0, 98.0, 97.02]):
        b["low"] = low
    touch = m.dip_trades(bars, AAPL, backtest.assume(costs="zero", fills="touch"))
    through = m.dip_trades(bars, AAPL, backtest.assume(costs="zero", fills="through"))
    assert len(through) < len(touch)
    assert all(t["derivation"]["product"] == "intraday" for t in touch)


def test_backtest_blocks_build():
    """Each backtest's block is accepted by the SDK's own builder."""
    a = backtest.assume(costs="zero", slippage=Slippage.bps(2))
    block = ui.backtest_block([], data=["ds_1"], capital=100_000, assume=a,
                              logic={"Entry": "x", "Exit": "y"})
    assert block["kind"] == "backtest" and block["assume"]["costs"] == "zero"
