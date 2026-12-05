"""Module base classes and the subscription decorators.

A strategy IS a class, so it is declared as one: typed contracts, IDE
completion, real inheritance for shared logic, and metadata visible as class
attributes rather than hidden in a dict.

Kinds differ ONLY in what they may emit and how the platform presents them.
They do NOT differ in what wakes them — that is declared per-module, and market
data is one source among several rather than a requirement.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeVar

from .barline import Bars, bar_args
from .inputs import InputSpec

if TYPE_CHECKING:
    from ._api import Context
    from .plots import Band, Fill, Level, Plot

#: A handler: each decorator hands back the very function it was given.
F = TypeVar("F", bound=Callable[..., Any])

_SUBS_ATTR = "__while25_subs__"
#: The handler a `Bars` line is subscribed under: Module._w25_bars, which does
#: nothing. The runtime adds the bar to the line before any handler runs.
BARS_HANDLER = "_w25_bars"


@dataclass
class Subscription:
    source: str                       # bar|tick|schedule|signal|order|fill|position
    args: dict[str, Any] = field(default_factory=dict)
    handler: str = ""                 # method name on the class
    #: The `Bars` line an `@on.bar(line)` handler was tagged with. The class's
    #: CURRENT line of that name decides the symbol and interval
    #: (Module.subscriptions), so it is no part of what is declared or sent.
    line: Any = field(default=None, repr=False, compare=False)


def _attach(source: str, _line: Any = None, **args: Any) -> Callable[[F], F]:
    def deco(fn: F) -> F:
        subs = list(getattr(fn, _SUBS_ATTR, []))
        subs.append(Subscription(source=source, args=args, handler=fn.__name__, line=_line))
        setattr(fn, _SUBS_ATTR, subs)
        return fn
    return deco


def _required(fn: F) -> F:
    """Marks a method every module of a kind must write itself: the base's
    version is a placeholder, and a class still holding it is refused when its
    file is saved (Module.missing)."""
    setattr(fn, "__w25_required__", True)
    return fn


class on:
    """Subscription decorators. A module declares what wakes it; the runtime
    delivers. `signal` is the extension point — a new source is a publisher,
    not an SDK revision."""

    @staticmethod
    def bar(symbol: str | Bars, interval: str | None = None, *,
            hours: str | None = None) -> Callable[[F], F]:
        """Wake on each closed bar of `symbol` at `interval`, or of a `Bars`
        line declared on the class: `@on.bar(tsla)`. A handler on a line
        follows the LINE: a subclass that declares `tsla` again, on another
        symbol or interval, moves the handler with it.

        `hours` — the session the bars come from, in the word an order uses:
        left out = the venue's regular session, for every instrument (futures
        included); "eth" = the full session, pre and post market included.
        "rth" is not a choice: leave hours out for regular hours. A regular
        and an "eth" subscription on one symbol and interval are two series,
        each delivered only to its own subscribers."""
        if isinstance(symbol, Bars):
            # The line says its own interval and session.
            if interval is not None or hours:
                raise TypeError("@on.bar(line): a Bars line already says its interval "
                                "and hours")
            return _attach("bar", _line=symbol, **dict(symbol.args))
        if interval is None:
            raise TypeError("@on.bar(symbol, interval): the interval is missing")
        return _attach("bar", **bar_args(symbol, interval, hours))

    @staticmethod
    def tick(symbol: str) -> Callable[[F], F]:
        """Wake on every tick of `symbol`, uncoalesced: the handler receives
        (ctx, tick), a `while25.Tick`."""
        return _attach("tick", symbol=symbol)

    @staticmethod
    def news(symbol: str) -> Callable[[F], F]:
        """Wake on a live news article for `symbol`. The handler receives the
        article as a plain dict (CompanyNewsData fields; absent fields are
        absent keys). Requires a news provider on the engine — without one the
        subscription is accepted and simply never fires."""
        return _attach("news", symbol=symbol)

    @staticmethod
    def schedule(cron: str = "", *, every: str = "", tz: str = "") -> Callable[[F], F]:
        """Wake on a cadence: `every="10m"` ("250ms", "5s", "2h"). The
        handler receives (ctx). `cron=` and `tz=` are not implemented: a
        schedule with no `every=` is refused at registration."""
        return _attach("schedule", cron=cron, every=every, tz=tz)

    @staticmethod
    def signal(name: str, *, sender: str | type[Module] | None = None,
               **filters: Any) -> Callable[[F], F]:
        """Wake on another module's `while25.emit(name, payload)`.

        `sender` names the ONE module this handler listens to: its class
        (`sender=DipWatch`) or its id. A signal of that name from any other
        module does not reach it. Left out, the name alone decides, among the
        senders the runtime lets through (see `while25.emit` in the guide)."""
        args: dict[str, Any] = {"name": name, "filters": filters}
        if sender is not None:
            sid = sender if isinstance(sender, str) else getattr(sender, "id", "")
            if not isinstance(sid, str) or not sid.strip():
                raise TypeError("@on.signal(sender=): a module's class, or its id")
            args["sender"] = sid.strip()
        return _attach("signal", **args)

    @staticmethod
    def order(**filters: Any) -> Callable[[F], F]:
        """Wake on order lifecycle events: `tag=` and `symbol=`, each an exact
        match; left out, every event on the account. The handler receives
        (ctx, ev)."""
        return _attach("order", filters=filters)

    @staticmethod
    def fill(**filters: Any) -> Callable[[F], F]:
        """The `@on.order` stream, narrowed to executions."""
        return _attach("fill", filters=filters)

    @staticmethod
    def position(**filters: Any) -> Callable[[F], F]:
        """Not deliverable: a module declaring one is refused at registration."""
        return _attach("position", filters=filters)


class Module:
    """Shared base. `kind` is set by each concrete base below."""

    id: str = ""
    label: str = ""
    version: str = "0.0.0"
    inputs: list[InputSpec] = []
    kind: str = "module"
    #: The monitors that are PART of a module that trades (2026-11-14): its
    #: classes, `monitors = [DipWatch]`. Each starts when the module is
    #: deployed and stops when it stops, and among the modules that trade its
    #: signals reach this one alone. Said HERE, on the class, and not by which
    #: file a Monitor happens to sit in: moving a class to another file
    #: changes nothing, and a Monitor nobody lists is nobody's part. Only a
    #: Strategy, or an App that trades, may list any.
    monitors: list[type[Monitor]] = []

    # Lifecycle — run and stop, and nothing else (S18: no resume).
    def on_start(self, ctx: Context) -> None: ...

    def _w25_bars(self, ctx: Context, bar: dict[str, Any]) -> None:
        """What a `Bars` line is subscribed under (BARS_HANDLER). Nothing to
        do here: the runtime has already added the bar to the line."""

    def on_stop(self, ctx: Context) -> None:
        """Runs once when the module is stopped (2026-10-17): by its Stop, a
        stop on its panel, a restart of its code, or the app closing
        (the platform ends the runtime the clean way). A crash or a
        kill of the process runs none of it.

        Handlers still waiting to run when the stop came are skipped, and
        `while25.alive()` reads False from that moment. on_stop then has TWO
        SECONDS before the process is ended, finished or not. It cannot trade: every order call (buy, sell, place,
        bracket, cancel, modify) raises While25Error with code
        MODULE_STOPPING, and is not to be retried — the trader's Stop decides
        what happens to the module's orders. It may log, save its own files
        and read what the module holds (`while25.portfolio.my_positions()`,
        `while25.orders.mine()`). A raise in it is logged; it halts
        nothing."""

    @classmethod
    def missing(cls) -> list[str]:
        """The methods this module's kind requires that the class has not
        written: it still holds the base's placeholder (`_required`). Empty
        for a class that may be registered. Read from the classes' own
        attributes, so no property or descriptor of the module is run."""
        absent: list[str] = []
        seen: set[str] = set()
        for klass in cls.__mro__:
            for name, attr in vars(klass).items():
                if name in seen:
                    continue                    # a class nearer the module already decided it
                seen.add(name)
                if getattr(attr, "__w25_required__", False):
                    absent.append(name)
        return sorted(absent)

    @classmethod
    def bar_lines(cls) -> list[tuple[str, Bars]]:
        """Every `Bars` line declared on this class and its bases, as
        (attribute name, declaration), in definition order. A subclass that
        declares the same name again replaces the base's line; one that puts
        anything else under that name takes the line away."""
        found: dict[str, Bars] = {}
        for klass in reversed(cls.__mro__):
            for name, attr in vars(klass).items():
                if isinstance(attr, Bars):
                    found.pop(name, None)       # re-declared: its place is the subclass's
                    found[name] = attr
                elif name in found:
                    del found[name]
        return list(found.items())

    @classmethod
    def subscriptions(cls) -> list[Subscription]:
        """Every subscription declared on this class and its bases: its `Bars`
        lines first, then its handlers in definition order. Discoverable
        WITHOUT instantiating, so registration can validate a module before
        its __init__ ever runs.

        A SUBCLASS OVERRIDES BY NAME (2026-11-14). A method a subclass tags
        again REPLACES what its bases declared for that method; one it
        overrides without a tag keeps the base's declaration and is the
        method that gets called. Before, both declarations were kept, and a
        strategy that inherited from another and tagged its override was
        called twice for every bar: two orders. Nothing is ever declared
        twice: the same source, arguments and handler count once.

        A HANDLER ON A LINE FOLLOWS THE LINE. `@on.bar(tsla)` means "the bars
        of the line this class calls `tsla`", so a subclass that declares
        `tsla` again moves the handler to its symbol and interval (_on_line)."""
        by_handler: dict[str, list[Subscription]] = {}
        for klass in reversed(cls.__mro__):
            taken: set[int] = set()
            for _name, attr in vars(klass).items():
                subs = getattr(attr, _SUBS_ATTR, None)
                if not subs or id(attr) in taken:
                    continue                    # untagged, or the same function under a second name
                taken.add(id(attr))
                handler = subs[0].handler
                by_handler.pop(handler, None)   # this class's word for the method stands
                by_handler[handler] = list(subs)
        lines = dict(cls.bar_lines())
        found: list[Subscription] = [
            Subscription(source="bar", args=dict(line.args), handler=BARS_HANDLER)
            for line in lines.values()]
        for subs in by_handler.values():
            found.extend(sub if sub.line is None else cls._on_line(sub, lines) for sub in subs)
        once: list[Subscription] = []
        seen: set[str] = set()
        for sub in found:
            mark = repr((sub.source, sorted(sub.args.items(), key=lambda kv: kv[0]), sub.handler))
            if mark not in seen:
                seen.add(mark)
                once.append(sub)
        return once

    @classmethod
    def _on_line(cls, sub: Subscription, lines: dict[str, Bars]) -> Subscription:
        """An `@on.bar(line)` handler's subscription as THIS class declares
        the line (`lines`: its bar lines by name). The line the class holds
        under that name now decides, which is the one `self.<name>` reads. A
        class that took the line away while a handler is still on it is a
        declaration error, said when its file is saved. A line that is not an
        attribute of the class at all (written inline, or another class's) is
        only a way of writing its symbol and interval."""
        name = getattr(sub.line, "_name", "")
        current = lines.get(name) if name else None
        if current is None:
            if name and any(vars(k).get(name) is sub.line for k in cls.__mro__):
                raise TypeError(
                    f"{cls.__name__}.{sub.handler} is on the bar line `{name}`, which "
                    f"{cls.__name__} no longer declares. Declare the line, or give "
                    f"{sub.handler} its own @on.bar.")
            return Subscription(source="bar", args=dict(sub.args), handler=sub.handler)
        return Subscription(source="bar", args=dict(current.args), handler=sub.handler)

    @classmethod
    def has_run(cls) -> bool:
        """True when the module defines the run() escape hatch itself — the
        base does not, so a bare subclass does not inherit invocability."""
        return any("run" in vars(k) for k in cls.__mro__)

    @classmethod
    def has_on_start(cls) -> bool:
        """True when the module defines on_start itself.

        on_start IS an entry point — it is the one the runtime has always
        called. The base declares it as a no-op, so `in vars(k)` and not
        hasattr: a subclass that never wrote one has nothing to invoke."""
        return any("on_start" in vars(k) for k in cls.__mro__ if k is not Module)

    @classmethod
    def describe_inputs(cls) -> list[dict[str, Any]]:
        return [i.describe() for i in cls.inputs]


class Strategy(Module):
    """May place orders, behind the human deploy-confirm.

    THE STRATEGY IS WHAT IS DEPLOYED (2026-11-14). What belongs to it is said
    on its class, and each part runs as its own kind with only its own rights:
    `monitors = [AiGate]` watch and may ask the AI; `desk = BtcDesk` is its
    panel, an App that shows and never trades. Deploying the strategy starts
    them with it and opens the desk's panel; stopping it stops them."""
    kind = "strategy"
    #: Its panel: an App class. Its `ui.strategy_block()` shows this strategy,
    #: and what it emits reaches this strategy (its buttons) when it was
    #: started with it.
    desk: type[App] | None = None


class Indicator(Module):
    """Produces one or more named series for the chart.

    ONE indicator, ONE label, N lines. Declare the shape as class attributes and
    return a dict of series from `compute()`:

        class MyBollinger(Indicator):
            id      = "my_bb"
            label   = "My Bollinger"
            overlay = True
            inputs  = [Int("length", default=20, minimum=2, maximum=500),
                       Float("mult", default=2.0, step=0.1)]
            plots   = [Plot("basis", color="#e0a34a"),
                       Plot("upper", color="#4aa3e0", style="dashed"),
                       Plot("lower", color="#4aa3e0", style="dashed")]
            fills   = [Fill("upper", "lower", color="#4aa3e0", opacity=0.08)]

            def compute(self, ctx):
                n = ctx.params["length"]
                ...
                return {"basis": basis, "upper": up, "lower": lo}

    Declared rather than drawn: the author says what the shape IS and While25
    renders it, which is what stops a plugin breaking the chart's look or its
    rendering performance. Every colour, width and line style declared here is
    a DEFAULT — the user can override any of them in the chart's settings
    dialog, exactly as for a built-in indicator.
    """
    kind = "indicator"

    # Appearance. Empty `plots` means the indicator has not declared its shape,
    # which register-time validation refuses rather than drawing nothing.
    plots: list[Plot] = []
    fills: list[Fill] = []
    levels: list[Level] = []
    bands: list[Band] = []
    overlay: bool = True
    # Recompute as the bar FORMS, not only when it closes.
    #
    # The chart drives this from the candle it is already drawing, so it costs
    # no subscription and lands on the chart that asked. Off by default: a full
    # recompute per tick is real work, and most indicators say all they have to
    # say once a bar is final.
    intrabar: bool = False
    y_min: float | None = None
    y_max: float | None = None
    precision: int | None = None

    @_required
    def compute(self, ctx: Context) -> dict[str, Any]:
        """Return {plot name: values} for the bars in `while25.bars`.

        The one method every indicator must write itself. A class that leaves
        it out is refused when its file is saved (Module.missing), where it
        used to register, sit in the chart's list and fail on the first chart
        that asked it for a line."""
        raise NotImplementedError(
            f"{type(self).__name__} has no compute(self, ctx): an indicator returns "
            f"its plots from it")

    @classmethod
    def describe_style(cls) -> dict[str, Any]:
        """The declaration, flattened for the wire.

        Serialized in the CHILD, because the parent never sees the class.
        """
        return {
            "plots": [{
                "name": p.name, "color": p.color, "width": p.width,
                "style": p.style, "plot_type": p.plot_type,
                "color_down": p.color_down, "opacity": p.opacity,
                "overlay": cls.overlay if p.overlay is None else p.overlay,
                "visible": p.visible,
            } for p in cls.plots],
            "fills": [{"upper": f.upper, "lower": f.lower,
                       "color": f.color, "opacity": f.opacity}
                      for f in cls.fills],
            "levels": [{"value": l.value, "color": l.color,
                        "width": l.width, "style": l.style}
                       for l in cls.levels],
            "bands": [{"top": b.top, "bottom": b.bottom,
                       "color": b.color, "opacity": b.opacity}
                      for b in cls.bands],
            "overlay": cls.overlay,
            "y_min": cls.y_min,
            "y_max": cls.y_max,
            "precision": cls.precision,
        }

    @classmethod
    def validate_style(cls) -> None:
        from .plots import validate
        validate(cls.plots, cls.fills, cls.levels, cls.bands)


class Monitor(Module):
    """Produces verdicts / notifications. Cannot obtain order rights."""
    kind = "monitor"


class App(Module):
    """Drives a custom panel."""
    kind = "app"
