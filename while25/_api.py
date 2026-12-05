"""The shapes of the package-level API, for type checkers and editors.

`while25.data`, `while25.orders`, `while25.portfolio`, `while25.market`,
`while25.chart`, `while25.viz` and `while25.ai` resolve each call on the
running module only when it is made (see `while25/__init__.py`), so nothing
here runs: these Protocols say what each name offers, so an editor completes
`while25.orders.place(` and a type checker reads its arguments. `Context` is
the `ctx` a handler receives.

The TypedDicts are the dicts the guide documents field by field: a tick, a
closed bar, a candle row and a quote. Annotate a handler with them to have
its keys completed:

    @on.tick("EQ:US:AAPL")
    def on_tick(self, ctx: while25.Context, tick: while25.Tick) -> None: ...

Every other answer is a plain dict, typed `dict[str, Any]`: its keys are in
the guide.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Protocol, TypeAlias, TypedDict, overload

if TYPE_CHECKING:
    from datetime import date

    from .instruments import Instrument
    from .money import Money

#: A price or a size as every order and leg takes it: a Decimal, an int,
#: plain decimal text, or a float.
Figure: TypeAlias = "Decimal | float | str"


class Tick(TypedDict):
    """What an `@on.tick` handler (and a `subscribe(key, on_tick=)` method)
    receives. `bid`, `ask` and `timestamp_ms` are None when the venue has not
    sent them, never 0; `as_of` is when While25 last saw data for the
    instrument, in epoch milliseconds."""
    symbol: str
    ltp: float
    bid: float | None
    ask: float | None
    timestamp_ms: int | None
    as_of: int | None


class Bar(TypedDict):
    """A closed bar, as an `@on.bar` handler receives it, a `Bars` line holds
    it and `warmup()` returns it. `hours` is "" for the regular session and
    "eth" for the full one; `time_ms` is the bar's start, epoch milliseconds."""
    symbol: str
    interval: str
    hours: str
    time_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float


class Candle(TypedDict):
    """One row of `candles()` / `historical()` / `intraday()`, and of
    `while25.bars`, the series a chart hands an indicator. `time` is the
    bar's start in epoch milliseconds; `volume` is None where the vendor
    states none."""
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float | None


class Quote(TypedDict):
    """What `quote()` returns for a symbol While25 has data for. Every figure
    is None until seen, never 0. `ltp` is the last TRADED price; `time` the
    venue's stamp and `as_of` when While25 last saw data, both epoch
    milliseconds; `market_open` None when it cannot say."""
    symbol: str
    ltp: float | None
    bid: float | None
    ask: float | None
    open: float | None
    high: float | None
    low: float | None
    prev_close: float | None
    volume: float | None
    time: int | None
    as_of: int | None
    market_open: bool | None


class CandleRows(list[Candle]):
    """The list `candles()` returns: the rows oldest first, plus what the
    answer stated about them. `adjustment` None means NOT STATED, never raw."""
    session: str
    adjustment: str | None
    effective_start: str
    note: str


class WarmupRows(list[Bar]):
    """The list `warmup()` returns: finished bars oldest first, in the shape an
    `@on.bar` handler receives, plus what the answer stated about them."""
    session: str
    adjustment: str | None
    vendor: str
    calendar: str


class NewsRows(list[dict[str, Any]]):
    """The list `news()` returns. `truncated`: the page cap was hit, older
    articles may exist. `errors`: {instrument_key: "FAILED" | "PARTIAL"}."""
    truncated: bool
    errors: dict[str, str]


class Data(Protocol):
    """`while25.data`: market data and reference data. See the guide's
    "Market data"."""

    def candles(self, symbol: str, interval: str = "1D", *, start: str = "", end: str = "",
                limit: int = 0, source: str = "live", hours: str | None = None,
                adjust: str | None = None, price: str | None = None) -> CandleRows: ...

    def historical(self, symbol: str, interval: str = "1D", *, start: str = "", end: str = "",
                   limit: int = 0, hours: str | None = None,
                   adjust: str | None = None) -> CandleRows: ...

    def intraday(self, symbol: str, interval: str = "5m", *, limit: int = 0,
                 hours: str | None = None, adjust: str | None = None) -> CandleRows: ...

    def history(self, symbol: str, interval: str = "1D", *, start: str = "", end: str = "",
                limit: int = 0, hours: str | None = None, adjust: str | None = None,
                price: str | None = None) -> CandleRows: ...

    def history_span(self, symbol: str, interval: str, start: str, end: str, *,
                     hours: str | None = None, adjust: str | None = None,
                     price: str | None = None) -> dict[str, Any]: ...

    def warmup(self, symbol: str, interval: str, bars: int, *,
               hours: str | None = None) -> WarmupRows: ...

    def quote(self, symbol: str) -> Quote | None: ...

    def quotes(self, symbols: Iterable[str]) -> list[Quote | None]: ...

    def news(self, symbols: str | Iterable[str] | None = None, *, query: str = "",
             start: str | int = "", end: str | int = "", source: str = "",
             limit: int = 0) -> NewsRows: ...

    def instrument(self, key: str) -> Instrument: ...

    def instruments(self, keys: Iterable[str]) -> list[Instrument]: ...

    def catalog(self, query: str | None = None, category: str | None = None,
                market: str | None = None) -> list[dict[str, Any]]: ...

    def describe(self, command: str) -> dict[str, Any]: ...

    def fetch(self, command: str, **params: Any) -> Any: ...

    def get(self, dataset_id: str, *, offset: int = 0, limit: int | None = None,
            columns: list[str] | None = None,
            filter: dict[str, Any] | None = None) -> Any: ...


class Orders(Protocol):
    """`while25.orders`: a Strategy's orders. See the guide's "Orders"."""

    def place(self, instrument_key: str, side: str, quantity: Figure | None = None, *,
              amount: Figure | None = None, order_type: str = "MKT",
              price: Figure | None = None, trigger_price: Figure | None = None,
              reduce_only: bool = False, post_only: bool = False,
              held_by: str | None = None, product: str = "delivery",
              validity: str | None = None, hours: str | None = None,
              good_till: str | int | None = None, symbol: str = "",
              disclosed_quantity: Figure | None = None, is_amo: bool = False,
              slice: bool = False, tag: str = "", idempotency_key: str = "",
              take_profit: Figure | None = None, stop_loss: Figure | None = None,
              trail_amount: Figure | None = None, trail_percent: float = 0.0,
              trail_limit_offset: Figure | None = None, group: str = "",
              group_id: str = "", parent_order_id: str = "",
              linked_order_id: str = "") -> dict[str, Any]: ...

    def buy(self, instrument_key: str, quantity: Figure | None = None,
            **kw: Any) -> dict[str, Any]: ...

    def sell(self, instrument_key: str, quantity: Figure | None = None,
             **kw: Any) -> dict[str, Any]: ...

    def bracket(self, instrument_key: str, side: str, quantity: Figure | None = None, *,
                stop_loss: Figure, take_profit: Figure | None = None,
                **kw: Any) -> dict[str, Any]: ...

    def combo(self, legs: Sequence[dict[str, Any]], lots: int = 1, *,
              order_type: str = "MKT", product: str = "delivery",
              validity: str | None = None, hours: str | None = None, name: str = "",
              tag: str = "", idempotency_key: str = "") -> dict[str, Any]: ...

    def cancel(self, order_id: str) -> dict[str, Any]: ...

    def square_off(self, bracket_id: str) -> dict[str, Any]: ...

    def modify(self, order_id: str, *, quantity: Figure | None = None,
               price: Figure | None = None, trigger_price: Figure | None = None,
               trail_amount: Figure | None = None, trail_percent: float | None = None,
               trail_limit_offset: Figure | None = None) -> dict[str, Any]: ...

    def mine(self, instrument_key: str | None = None) -> list[dict[str, Any]]: ...


class Portfolio(Protocol):
    """`while25.portfolio`: the account and what this module holds. See the
    guide's "Portfolio"."""

    def snapshot(self) -> dict[str, Any]: ...

    def positions(self) -> list[dict[str, Any]]: ...

    def position(self, symbol: str) -> dict[str, Any] | None: ...

    def funds(self) -> dict[str, Any] | None: ...

    def funds_unavailable_reason(self) -> str: ...

    def day_pnl(self) -> Money | None: ...

    def realised_pnl(self) -> Money | None: ...

    def unrealised_pnl(self) -> Money | None: ...

    def my_position(self, key: str) -> dict[str, Any] | None: ...

    def my_positions(self) -> list[dict[str, Any]]: ...


class Market(Protocol):
    """`while25.market`: where an instrument's session is."""

    def is_open(self, instrument_key: str) -> bool | None: ...


class Chart(Protocol):
    """`while25.chart`: drawings and lines on the chart."""

    def indicator(self, label: str, times: Sequence[int], plots: dict[str, Any],
                  style: dict[str, Any], *, instrument: str = "", interval: str = "",
                  chart_id: int | None = None, attach_id: str | None = None) -> None: ...

    def draw(self, name: str, tool_type: str, anchors: Sequence[Any], *,
             config: dict[str, Any] | None = None, style: dict[str, Any] | None = None,
             label: str = "", instrument: str = "", interval: str = "") -> None: ...

    def tools(self) -> list[dict[str, Any]]: ...

    def erase(self, name: str = "") -> None: ...

    def hline(self, name: str, price: float, *, label: str = "", color: str = "",
              **kw: Any) -> None: ...

    def trendline(self, name: str, t1: int, p1: float, t2: int, p2: float, *,
                  label: str = "", color: str = "", **kw: Any) -> None: ...

    def box(self, name: str, t1: int, p1: float, t2: int, p2: float, *,
            label: str = "", color: str = "", **kw: Any) -> None: ...

    def label(self, name: str, time_ms: int, price: float, text: str, *,
              color: str = "", **kw: Any) -> None: ...

    def plot(self, name: str, values: Iterable[float], times: Iterable[int] | None = None, *,
             overlay: bool = True, instrument: str = "", interval: str = "") -> None: ...


class Viz(Protocol):
    """`while25.viz`: charts and tables in the module's output. `rows` is a
    list of dicts (or a DataFrame); `x`, `y`, `value`, ... name its columns."""

    def show(self, kind: str, rows: Any, *, title: str = "", x: str = "", y: str = "",
             series: str = "", value: str = "", y2: str = "", measure: str = "") -> None: ...

    def table(self, rows: Any, title: str = "") -> None: ...

    def line(self, rows: Any, title: str = "", *, x: str = "", y: str = "") -> None: ...

    def area(self, rows: Any, title: str = "", *, x: str = "", y: str = "") -> None: ...

    def scatter(self, rows: Any, title: str = "", *, x: str = "", y: str = "") -> None: ...

    def bubble(self, rows: Any, title: str = "", *, x: str = "", y: str = "",
               value: str = "") -> None: ...

    def bar(self, rows: Any, title: str = "", *, x: str = "", y: str = "") -> None: ...

    def grouped_bar(self, rows: Any, title: str = "", *, x: str = "", y: str = "",
                    series: str = "") -> None: ...

    def stacked_bar(self, rows: Any, title: str = "", *, x: str = "", y: str = "",
                    series: str = "") -> None: ...

    def histogram(self, rows: Any, title: str = "", *, x: str = "") -> None: ...

    def box(self, rows: Any, title: str = "", *, x: str = "", y: str = "") -> None: ...

    def heatmap(self, rows: Any, title: str = "", *, x: str = "", y: str = "",
                value: str = "") -> None: ...

    def pie(self, rows: Any, title: str = "", *, x: str = "", value: str = "") -> None: ...

    def donut(self, rows: Any, title: str = "", *, x: str = "", value: str = "") -> None: ...

    def treemap(self, rows: Any, title: str = "", *, x: str = "", y: str = "",
                value: str = "") -> None: ...

    def waterfall(self, rows: Any, title: str = "", *, x: str = "", y: str = "",
                  measure: str = "") -> None: ...

    def combo(self, rows: Any, title: str = "", *, x: str = "", y: str = "",
              y2: str = "") -> None: ...

    def metric(self, rows: Any, title: str = "") -> None: ...


class Ai(Protocol):
    """`while25.ai`: one question for the AI, from a Monitor only. Without
    `then` it waits and returns the answer (None when there is none); with
    `then=self.method` it returns at once, True when the question was asked,
    and the answer comes later as `method(ctx, answer, tag)`."""

    @overload
    def ask(self, question: str, *, data: Any = None, choices: Sequence[str] | None = None,
            timeout: float = ..., then: None = None, tag: Any = None) -> str | None: ...

    @overload
    def ask(self, question: str, *, data: Any = None, choices: Sequence[str] | None = None,
            timeout: float = ..., then: Callable[..., Any], tag: Any = None) -> bool: ...


class Ui(Protocol):
    """`ctx.ui`: the running module's panel (`while25.ui.push` calls it)."""

    def push(self, slot: str, value: Any) -> None: ...


class Context(Protocol):
    """The running module, as `ctx` in every handler and as the package-level
    calls (`while25.log(...)` is `ctx.log(...)`)."""

    data: Data
    orders: Orders
    portfolio: Portfolio
    market: Market
    chart: Chart
    viz: Viz
    ai: Ai
    ui: Ui
    #: The module's settings, each typed by its declared input.
    params: dict[str, Any]
    #: The instrument key and interval the module runs on ("" when none).
    instrument: str
    interval: str
    #: What an indicator's candles are built from: "last", or "mark".
    price: str
    #: An indicator's series: the chart's bars oldest first, the bar still
    #: forming (None when none is), and the chart's projected future times.
    bars: list[Candle]
    forming: Candle | None
    future_times: list[int]

    @property
    def alive(self) -> bool: ...

    def log(self, message: str, level: str = "info") -> None: ...

    def notify(self, message: str, *, title: str = "", level: str = "info",
               symbol: str = "") -> None: ...

    def emit(self, name: str, payload: Any = None) -> None: ...

    def subscribe(self, key: str, on_tick: Callable[..., Any] | None = None) -> bool: ...

    def unsubscribe(self, key: str) -> bool: ...

    def option(self, underlying: str, expiry: str | int | date, right: str,
               strike: str | float | Decimal, *,
               settlement: str = "pm", atm_from: str = "options") -> dict[str, Any]: ...

    def future(self, root: str, expiry: str = "front") -> dict[str, Any]: ...

    def indicator(self, cls: type[Any], *, instrument: str = "", interval: str = "",
                  bars: Sequence[Any] | None = None, forming: bool = False,
                  **params: Any) -> dict[str, Any]: ...
