"""How an indicator declares what it draws.

ONE indicator, ONE label, N lines. A custom Bollinger is a single entry on the
chart with three plots under it — not three unrelated series the user has to
recognise as belonging together and configure one at a time.

Everything here maps onto what the platform's own indicators already use, so a
Python indicator is not a second-class citizen: the same settings dialog edits
it, the same style overrides apply, and a user can recolour or re-thickness any
line exactly as they would for a built-in.

Declared, not drawn. The author says what the shape IS; While25 renders it. That
is what keeps a plugin from being able to break the chart's look or its
rendering performance.
"""
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

# Matches the chart's LineStyleKey exactly. A value outside this set would be
# silently dropped at render time, so it is refused here where the author can
# see it.
LINE_STYLES = ("solid", "dotted", "dashed", "large-dashed", "sparse-dotted")

# How a plot is drawn. `line` is the default; `histogram` and `area` are the
# shapes that a line genuinely cannot express (MACD bars, filled envelopes).
PLOT_TYPES = ("line", "histogram", "area", "stepline")


class PlotError(ValueError):
    """A declaration the chart could not render as written."""


@dataclass
class Plot:
    """One line of an indicator.

    `name` is both the key `compute()` returns and the label shown in the
    settings dialog and the legend — one name, so an author cannot end up with a
    series called "upper" that displays as something else.
    """
    name: str
    color: str = ""             # "" = the chart's rotating palette picks one
    width: int = 1
    style: str = "solid"
    plot_type: str = "line"
    # Histogram / bi-colour down-colour. Absent means "same as color".
    color_down: str = ""
    opacity: float = 1.0
    overlay: bool | None = None   # None = follow the indicator's own setting
    visible: bool = True

    def __post_init__(self) -> None:
        if not str(self.name).strip():
            raise PlotError("a plot needs a name")
        if self.style not in LINE_STYLES:
            raise PlotError(
                f"unknown line style {self.style!r}; expected one of {', '.join(LINE_STYLES)}")
        if self.plot_type not in PLOT_TYPES:
            raise PlotError(
                f"unknown plot type {self.plot_type!r}; expected one of {', '.join(PLOT_TYPES)}")
        # The chart clamps to 1..4 at apply time; refusing here tells the author
        # rather than silently drawing something they did not ask for.
        if not 1 <= int(self.width) <= 4:
            raise PlotError(f"width must be 1-4, not {self.width}")
        if not 0.0 <= float(self.opacity) <= 1.0:
            raise PlotError(f"opacity must be 0-1, not {self.opacity}")


@dataclass
class Fill:
    """A translucent band between two named plots — the Bollinger envelope."""
    upper: str
    lower: str
    color: str = ""
    opacity: float = 0.08

    def __post_init__(self) -> None:
        if not self.upper or not self.lower:
            raise PlotError("a fill needs an upper and a lower plot name")
        if self.upper == self.lower:
            raise PlotError("a fill needs two DIFFERENT plots")


@dataclass
class Level:
    """A horizontal reference line — RSI's 30 and 70."""
    value: float
    color: str = ""
    width: int = 1
    style: str = "dashed"

    def __post_init__(self) -> None:
        if self.style not in LINE_STYLES:
            raise PlotError(f"unknown line style {self.style!r}")


@dataclass
class Band:
    """Shading between two levels — RSI's overbought zone."""
    top: float
    bottom: float
    color: str = ""
    opacity: float = 0.06


@dataclass
class Style:
    """The whole appearance of an indicator, as declared."""
    plots: list[Plot] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)
    levels: list[Level] = field(default_factory=list)
    bands: list[Band] = field(default_factory=list)
    overlay: bool = True
    # A fixed scale for bounded indicators (RSI 0-100), so the pane does not
    # autoscale to whatever the data happens to span.
    y_min: float | None = None
    y_max: float | None = None
    precision: int | None = None


def validate(plots: Sequence[Plot], fills: Iterable[Fill] = (), levels: Iterable[Level] = (),
             bands: Iterable[Band] = ()) -> None:
    """Refuse a declaration the chart cannot honour, at DECLARATION time.

    Catching it here means the author sees it when they run the file, rather
    than discovering at render time that one of their lines silently vanished.
    """
    names = [p.name for p in plots]
    if not names:
        raise PlotError("an indicator must declare at least one plot")

    seen = set()
    for n in names:
        if n in seen:
            # Two plots under one name: compute() returns a dict, so one would
            # simply overwrite the other with no way to tell which won.
            raise PlotError(f"plot {n!r} is declared more than once")
        seen.add(n)

    for f in fills:
        for side in (f.upper, f.lower):
            if side not in seen:
                raise PlotError(
                    f"fill references {side!r}, which is not one of the declared plots")

    for b in bands:
        if b.top <= b.bottom:
            raise PlotError(
                f"band top ({b.top}) must be above its bottom ({b.bottom})")
