"""The While25 Python SDK.

User code imports `while25`, never the platform's runtime — this package is
the artifact published to PyPI, and the runtime around it is an implementation detail.

The package IS the API. Inside a running module every call is a package-level
call on the module the platform is running:

    import while25
    from while25 import Strategy, on

    class Breakout(Strategy):
        id = "breakout"

        @on.bar("IDX:IN:NIFTY", interval="5m")
        def bar(self, ctx, bar):
            rows = while25.candles("IDX:IN:NIFTY", "5m", limit=50)
            if while25.market.is_open("IDX:IN:NIFTY") and bar["close"] > rows[-2]["high"]:
                while25.buy("IDX:IN:NIFTY", 1, stop_loss=bar["low"])
            while25.log("checked")

Shorten it yourself if you like (`import while25 as w25`); the package keeps
its full name. The `ctx` a handler receives is the same object the package
acts on, kept for explicit use and for tests.

The package is typed (PEP 561): `while25.Context` is that `ctx`, and
`while25.Tick`, `Bar`, `Candle` and `Quote` are the dicts the guide documents,
for annotating a handler.
"""
from __future__ import annotations

import typing as _typing

from . import _runtime, backtest, inputs, plots, ui
from ._api import Bar, Candle, Context, Quote, Tick
from ._runtime import use
from .errors import OrderRightsError, SubscriptionError, While25Error
from .instruments import Instrument
from .money import Money
from .plots import Band, Fill, Level, Plot
# NOT a file named bars.py: importing one would bind the submodule as
# `while25.bars`, in front of the live `while25.bars` an indicator reads
# (_LIVE_ATTRS below), and every indicator would be handed a module object.
from .barline import Bars
from .modules import App, Indicator, Module, Monitor, Strategy, Subscription, on
from .universes import universe, universe_info, universes
# A combo's leg (2026-10-25): a plain dict, built and checked with no module
# running, so a strategy can write its legs anywhere, and a test can too.
from .combo_legs import leg

if _typing.TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence
    from datetime import date
    from decimal import Decimal
    from typing import Any

    from ._api import (Ai, CandleRows, Chart, Data, Figure, Market, NewsRows, Orders,
                       Portfolio, Viz, WarmupRows)

SDK_VERSION = "0.1.2"


def _ctx() -> Context:
    return _runtime.current()


class _Namespace:
    """`while25.orders`, `while25.data`, ...: the running module's own."""

    def __init__(self, name: str) -> None:
        self._name = name

    def __getattr__(self, attr: str) -> Any:
        try:
            ctx = _ctx()
        except RuntimeError:
            if self._name == "data" and attr in ("catalog", "describe", "fetch", "get"):
                raise RuntimeError(f"while25.data.{attr} runs inside the While25 desktop app") from None
            raise
        return getattr(getattr(ctx, self._name), attr)

    def __dir__(self) -> list[str]:
        """What this name really offers: the running module's own calls
        (2026-11-14). It resolves each name only when called, so a listing
        (`dir()`, `help()`, an editor's completion) used to show nothing: the
        in-app assistant listed `while25.ai`, saw no function and told its
        user that asking the AI did not exist. PUBLIC names only. A listing
        grants nothing: every call is judged when it is made, by the runtime
        and not by this package."""
        try:
            target = getattr(_ctx(), self._name)
        except Exception:       # noqa: BLE001 — no module running: nothing to list from
            return sorted(super().__dir__())
        return sorted(n for n in dir(target) if not n.startswith("_"))

    def __repr__(self) -> str:      # pragma: no cover - debugging aid
        return f"<while25.{self._name}>"


# Each is typed as the calls it offers (while25/_api.py), so an editor completes
# `while25.orders.place(` although the name is resolved only when called.
data = _typing.cast("Data", _Namespace("data"))
orders = _typing.cast("Orders", _Namespace("orders"))
portfolio = _typing.cast("Portfolio", _Namespace("portfolio"))
market = _typing.cast("Market", _Namespace("market"))
chart = _typing.cast("Chart", _Namespace("chart"))
viz = _typing.cast("Viz", _Namespace("viz"))
# while25.ai.ask(question, data=, choices=, timeout=): one question for the
# AI, from a Monitor only (2026-11-13).
ai = _typing.cast("Ai", _Namespace("ai"))


# ---- the module itself ----

def log(message: str, level: str = "info") -> None:
    """Write to the module's console."""
    return _ctx().log(message, level)


def notify(message: str, *, title: str = "", level: str = "info", symbol: str = "") -> None:
    """Tell the trader: a notice in the app, kept in its Monitors panel.
    `level` "info" | "warn" | "error"; `symbol` the instrument it is about."""
    return _ctx().notify(message, title=title, level=level, symbol=symbol)


def emit(name: str, payload: Any = None) -> None:
    """Publish a signal another module can `@on.signal(name)`."""
    return _ctx().emit(name, payload)


def subscribe(key: str, on_tick: Callable[..., Any] | None = None) -> bool:
    """Ask the platform to make `key` live for this module.

    Returns at once — the ask IS the subscription, so there is no verdict to
    wait for and this can never time out. Raises SubscriptionError only for
    what the engine refuses immediately (over the lane's cap, no vendor for
    the key).

    `on_tick=self.some_method` calls that method with (ctx, tick) on every
    tick of `key`, as `@on.tick` does for a symbol written in the file — for a
    symbol known only while running (a setting, an option from `option()`).
    TypeError when it is not one of the strategy's own methods."""
    if on_tick is None:
        return _ctx().subscribe(key)
    return _ctx().subscribe(key, on_tick=on_tick)


def unsubscribe(key: str) -> bool:
    """Give `key` back. A key this module never held is a no-op."""
    return _ctx().unsubscribe(key)


def option(underlying: str, expiry: str | int | date, right: str, strike: str | float | Decimal,
           *, settlement: str = "pm", atm_from: str = "options") -> dict[str, Any]:
    """One listed option contract from a description:

        c = while25.option("AAPL", expiry="26th", right="CALL", strike="ATM+2")
        while25.buy(c["instrument_key"], c["lot_size"])

    `strike` is a listed price or ATM / ATM+N / ATM-N (N strikes higher or
    lower than the one nearest the money, calls and puts alike).
    `settlement` "pm" (default) or "am"; `atm_from` "options" (default, the
    forward the option prices place) or "spot" (the underlying's price).
    See the guide's "Options" section for what it returns and refuses."""
    return _ctx().option(underlying, expiry, right, strike,
                         settlement=settlement, atm_from=atm_from)


def future(root: str, expiry: str = "front") -> dict[str, Any]:
    """One dated futures contract of a root:

        c = while25.future("MNQ")            # the chart's continuous MNQ's contract now
        while25.buy(c["instrument_key"], 1)
        while25.future("MNQ", "next")        # the one after it, for a roll
        while25.future("MNQ", "2027-03")     # a named contract month

    "front" rolls when the chart's continuous line rolls. Nothing is rolled
    for you: call it again, and when the front has moved on, close the old
    contract and open the new one. See the guide's "Futures" section."""
    return _ctx().future(root, expiry)


def indicator(cls: type[Any], *, bars: Sequence[Any] | None = None, forming: bool = False,
              instrument: str = "", interval: str = "", **params: Any) -> dict[str, Any]:
    """Work another indicator out here, from the bars you hand it, drawing
    nothing; returns what its compute() returned:

        rsi = while25.indicator(MyRsi, bars=self.rows, length=14)["rsi"]

    `bars`: your own, oldest first (warm-up and @on.bar bars, or candles()
    rows); only a chart hands an indicator bars by itself. `forming=True`:
    also the bar still forming on that @on.bar line, as While25 last sampled
    it. `instrument` / `interval`: what it reads as
    while25.instrument / interval, the bars' own when left out. Every other
    keyword is one of its inputs. See the guide's "An indicator's numbers in
    a strategy"."""
    # Only what was asked for goes on: a test's stand-in ctx written before
    # these two existed takes every other keyword as one of the inputs.
    own: dict[str, Any] = {}
    if bars is not None:
        own["bars"] = bars
    if forming:
        own["forming"] = True
    return _ctx().indicator(cls, instrument=instrument, interval=interval, **own, **params)


def alive() -> bool:
    """False once the platform has asked this module to stop — what a run()
    loop checks to return in time.

    The running module's ctx states it as a property (`ctx.alive`); calling
    that bool raised TypeError, so every `while25.alive()` failed. A ctx a
    test hands in may state it as a method instead: both are read."""
    state: Any = _ctx().alive
    return bool(state() if callable(state) else state)


# ---- market data, one level up ----

def candles(symbol: str, interval: str = "1D", **kw: Any) -> CandleRows:
    """while25.data.candles: start=, end=, limit=, source=, hours= ("eth" for
    the full session; left out = the regular session), adjust= ("split"
    for split-adjusted prices where the vendor states them) and price=
    ("mark" for a Binance USD-M futures contract's mark candles; left out =
    the last trade)."""
    return _ctx().data.candles(symbol, interval, **kw)


def history(symbol: str, interval: str = "1D", **kw: Any) -> CandleRows:
    return _ctx().data.history(symbol, interval, **kw)


def history_span(symbol: str, interval: str, start: str, end: str,
                 **kw: Any) -> dict[str, Any]:
    """while25.data.history_span: every bar of one series over [start, end],
    fetched strictly through the engine's history service, with progress in
    the module's log and the trading days it is missing. Blocks: call it from
    on_start, a schedule or a run, never from a tick handler."""
    return _ctx().data.history_span(symbol, interval, start, end, **kw)


def warmup(symbol: str, interval: str, bars: int, *, hours: str | None = None) -> WarmupRows:
    """while25.data.warmup: the last `bars` finished bars of one of this
    strategy's @on.bar lines, fetched the way a backtest's history is and
    checked before it is handed on (no trading day missing, no bar still
    forming, one grid with the line's live bars, no bar left out at the
    join), in the shape an @on.bar handler's bar has. Call it in on_start;
    a refusal raises and the start fails with the reason. A live bar it
    already gave is not delivered to the line's handlers again."""
    return _ctx().data.warmup(symbol, interval, bars, hours=hours)


def historical(symbol: str, interval: str = "1D", **kw: Any) -> CandleRows:
    """while25.data.historical: candles(source="historical"), same hours= and
    adjust=. Intraday intervals stay within a bar budget (about 17 days of
    1m): a backtest's data comes from history_span()."""
    return _ctx().data.historical(symbol, interval, **kw)


def intraday(symbol: str, interval: str = "5m", **kw: Any) -> CandleRows:
    """while25.data.intraday: candles(source="intraday"), same hours=."""
    return _ctx().data.intraday(symbol, interval, **kw)


def quote(symbol: str) -> Quote | None:
    return _ctx().data.quote(symbol)


def quotes(symbols: Iterable[str]) -> list[Quote | None]:
    return _ctx().data.quotes(symbols)


def news(symbols: str | Iterable[str] | None = None, **kw: Any) -> NewsRows:
    return _ctx().data.news(symbols, **kw)


# ---- orders, one level up (Strategy only; the kind is enforced underneath) ----
#
# `quantity` is optional HERE because it is optional underneath: an order is
# sized by `quantity=` or by `amount=` (a cash amount), exactly one. A required
# positional here made `while25.buy(key, amount=5000)` a TypeError before the
# order code was ever reached, while the same call on `ctx.orders` worked. The
# "exactly one" rule is place()'s to state, in words, not Python's.

def buy(instrument_key: str, quantity: Figure | None = None, **kw: Any) -> dict[str, Any]:
    return _ctx().orders.buy(instrument_key, quantity, **kw)


def sell(instrument_key: str, quantity: Figure | None = None, **kw: Any) -> dict[str, Any]:
    return _ctx().orders.sell(instrument_key, quantity, **kw)


def place(instrument_key: str, side: str, quantity: Figure | None = None,
          **kw: Any) -> dict[str, Any]:
    return _ctx().orders.place(instrument_key, side, quantity, **kw)


def bracket(instrument_key: str, side: str, quantity: Figure | None = None,
            **kw: Any) -> dict[str, Any]:
    return _ctx().orders.bracket(instrument_key, side, quantity, **kw)


def cancel(order_id: str) -> dict[str, Any]:
    return _ctx().orders.cancel(order_id)


def square_off(bracket_id: str) -> dict[str, Any]:
    return _ctx().orders.square_off(bracket_id)


def combo(legs: Sequence[dict[str, Any]], lots: int = 1, **kw: Any) -> dict[str, Any]:
    """while25.orders.combo: two to ten option legs placed as ONE combo
    (2026-10-25), the way Deploy in Options Execution places a design:

        legs = [while25.leg(put_far, "BUY"), while25.leg(put_near, "SELL"),
                while25.leg(call_near, "SELL"), while25.leg(call_far, "BUY")]
        c = while25.combo(legs, lots=1, name="Iron condor")

    order_type="MKT" (no leg states a price) or "LMT" (every leg its own
    limit); also product=, validity=, hours=, name=, tag=, idempotency_key=.
    See the guide's "Combos" section for how each broker takes it."""
    return _ctx().orders.combo(legs, lots, **kw)


def modify(order_id: str, **kw: Any) -> dict[str, Any]:
    return _ctx().orders.modify(order_id, **kw)


# `while25.params`, `while25.instrument`, `while25.interval`, `while25.bars`,
# `while25.forming` and `while25.future_times` read the running module's own
# values at access time (PEP 562).
#
# `bars` / `forming` / `future_times` are what an INDICATOR is handed: the exact
# series the chart is drawing (scrollback included), the bucket still forming,
# and the projected grid a forecast must land on. They are package-level like
# everything else — the package IS the API, and an author should not have to
# switch spelling half-way through a file to reach the one thing compute() is
# actually about.
_LIVE_ATTRS = ("params", "instrument", "interval", "price",
               "bars", "forming", "future_times")

if _typing.TYPE_CHECKING:
    # What __getattr__ below hands back, declared for type checkers and
    # editors only: at run time each is read from the running module.
    params: dict[str, Any]
    instrument: str
    interval: str
    price: str
    bars: list[Candle]
    forming: Candle | None
    future_times: list[int]


def __getattr__(name: str) -> Any:
    if name in _LIVE_ATTRS:
        return getattr(_ctx(), name)
    raise AttributeError(f"module 'while25' has no attribute {name!r}")


__all__ = [
    "App", "Indicator", "Module", "Monitor", "Strategy", "Subscription", "Bars",
    "Plot", "Fill", "Level", "Band", "backtest", "inputs", "plots", "on", "ui", "use",
    "While25Error", "OrderRightsError", "SubscriptionError",
    "Money", "Instrument",
    "data", "orders", "portfolio", "market", "chart", "viz", "ai",
    "log", "notify", "emit", "subscribe", "unsubscribe", "option", "future", "indicator",
    "alive",
    "candles", "history", "history_span", "warmup", "historical", "intraday", "quote", "quotes",
    "news",
    "bars", "forming", "future_times",
    "buy", "sell", "place", "bracket", "cancel", "modify", "square_off",
    "combo", "leg",
    "params", "instrument", "interval", "price",
    "universe", "universe_info", "universes",
    "Context", "Tick", "Bar", "Candle", "Quote",
]
