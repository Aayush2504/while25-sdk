"""A bar line a module holds, as one object (2026-11-14).

    class TslaRsi(Strategy):
        id = "tsla_rsi"
        tsla = Bars("EQ:US:TSLA", "5m", keep=100)

        @on.bar(tsla)
        def on_bar(self, ctx, bar):
            rsi = self.tsla.indicator(MyRsi, length=14)["rsi"]

Every strategy that decides on bars did the same four things by hand: fetch
the history before its first bar, keep a list, add each bar as it closes, and
cut the list so it does not grow for ever. `Bars` does them. Declared on the
class, it is the line's subscription; when the module starts, its last `keep`
finished bars are there before `on_start` runs; each closed bar is added
before the module's own handlers see it; and no more than `keep` are kept.

Declared on the CLASS, held per INSTANCE: `Bars(...)` in the class body is the
declaration, and `self.tsla` is that module's own line with its own bars.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING, Any, overload

from . import _runtime
from .errors import While25Error

if TYPE_CHECKING:
    from ._api import Bar

#: The most bars one line may keep: what one warm-up may fetch.
MAX_KEEP = 10_000


def bar_args(symbol: str, interval: str, hours: str | None = None) -> dict[str, str]:
    """One bar line as its subscription carries it: {"symbol", "interval"},
    and "hours": "eth" for the full session. The ONE place the session word is
    judged, for `@on.bar(symbol, interval, hours=)` and `Bars(...)` alike.

    `hours` is the session the bars come from, in the word an order uses:
    left out = the venue's regular session, for every instrument (futures
    included); "eth" = the full session, pre and post market included. "rth"
    is not a choice: leave hours out for regular hours."""
    args = {"symbol": symbol, "interval": interval}
    if hours:
        text = str(hours).lower()
        if text == "rth":
            raise While25Error(
                "hours='rth' is not a choice — leave hours out for regular "
                "hours, or state 'eth' for extended hours too", "BAD_HOURS")
        if text != "eth":
            raise While25Error(
                f"unknown trading hours: {hours!r} (eth = extended hours "
                f"too; leave it out for regular hours)", "BAD_HOURS")
        # Only when extended: a regular subscription declares exactly what
        # it always has.
        args["hours"] = "eth"
    return args


class BarLine:
    """One module's bars of one line: `self.<name>` for a `Bars` declared on
    its class. A list of bar dicts, oldest first, each as an `@on.bar` handler
    receives it."""

    def __init__(self, symbol: str, interval: str, hours: str | None, keep: int) -> None:
        self.symbol = symbol
        self.interval = interval
        self.hours = hours
        self.keep = keep
        #: The bars, oldest first. Read it; the runtime writes it.
        self.rows: list[Bar] = []

    # ---- reading ----

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self) -> Iterator[Bar]:
        return iter(self.rows)

    @overload
    def __getitem__(self, index: int) -> Bar: ...

    @overload
    def __getitem__(self, index: slice) -> list[Bar]: ...

    def __getitem__(self, index: int | slice) -> Bar | list[Bar]:
        return self.rows[index]

    @property
    def last(self) -> Bar | None:
        """The newest finished bar, or None before there is one."""
        return self.rows[-1] if self.rows else None

    @property
    def closes(self) -> list[float]:
        """Every bar's close, oldest first."""
        return [r["close"] for r in self.rows]

    def indicator(self, cls: type[Any], *, forming: bool = False,
                  **params: Any) -> dict[str, Any]:
        """Work an indicator out from these bars: what its compute() returns.
        `forming=True` also counts the bar still forming on this line. Every
        other keyword is one of the indicator's inputs."""
        own: dict[str, Any] = {"forming": True} if forming else {}
        return _runtime.current().indicator(cls, bars=self.rows, **own, **params)

    # ---- written by the runtime ----

    def _load(self, rows: Iterable[Bar]) -> None:
        """The warm-up's bars, as the line starts."""
        self.rows = list(rows)[-self.keep:]

    def _take(self, bar: Bar) -> bool:
        """A bar that has just closed. True when it was added: not when it is
        one the line already holds (the bar reaches this once per handler on
        the line, and a warm-up may have brought it)."""
        t: int | None = bar.get("time_ms")
        if self.rows and t is not None and t <= self.rows[-1].get("time_ms", t - 1):
            return False
        self.rows.append(bar)
        del self.rows[:-self.keep]
        return True

    def __repr__(self) -> str:      # pragma: no cover - debugging aid
        return f"<Bars {self.symbol} {self.interval}: {len(self.rows)} of {self.keep}>"


class Bars:
    """Declare a bar line on a module's class.

    `Bars(symbol, interval, *, hours=None, keep=200)`: the symbol and interval
    as `@on.bar` takes them, `hours="eth"` for the full session, and how many
    finished bars to hold (1 to 10,000). Give it to `@on.bar(...)` to wake a
    handler on each of its bars; without one the line is still subscribed,
    warmed up and kept, for a tick handler to read."""

    def __init__(self, symbol: str, interval: str, *, hours: str | None = None,
                 keep: int = 200) -> None:
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Bars(symbol, interval): the symbol is the instrument's key, "
                             "written out")
        if not isinstance(interval, str) or not interval.strip():
            raise ValueError(f"Bars({symbol!r}, interval): the interval is one @on.bar takes, "
                             f"such as \"5m\"")
        if isinstance(keep, bool) or not isinstance(keep, int) or not 1 <= keep <= MAX_KEEP:
            raise ValueError(f"Bars(keep=): a whole number from 1 to {MAX_KEEP:,}, not {keep!r}")
        self.symbol = symbol.strip()
        self.interval = interval.strip()
        # Judged here, as the class body is read: a wrong session word is a
        # declaration error, said when the file is saved.
        self.args = bar_args(self.symbol, self.interval, hours)
        self.hours: str | None = self.args.get("hours")
        self.keep = keep
        self._name = ""

    def __set_name__(self, owner: type, name: str) -> None:
        self._name = name

    @overload
    def __get__(self, instance: None, owner: type | None = None) -> Bars: ...

    @overload
    def __get__(self, instance: object, owner: type | None = None) -> BarLine: ...

    def __get__(self, instance: object | None, owner: type | None = None) -> Bars | BarLine:
        if instance is None:
            return self                 # on the class: the declaration itself
        key = f"_w25_bars_{self._name or id(self)}"
        line: BarLine | None = instance.__dict__.get(key)
        if line is None:
            line = instance.__dict__[key] = BarLine(self.symbol, self.interval,
                                                    self.hours, self.keep)
        return line

    def __repr__(self) -> str:      # pragma: no cover - debugging aid
        return f"Bars({self.symbol!r}, {self.interval!r}, keep={self.keep})"
