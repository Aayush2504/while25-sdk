"""Panel declaration.

A plugin declares its layout ONCE, at import, and afterwards only pushes values
into named slots (`ctx.ui.push`).

Display-only. `html` is the default: the app's own page, author-owned markup
and CSS rendered as written in a sandboxed frame on While25's brand theme
(scripts never run). `view` is a whole panel described as WHAT to show (a block
tree the platform renders in its own components — the backtest view among
them); `metric` / `chart` / `table` / `text` show single values. None of them
accept input or call back into Python. The interaction model is a separate design pass (open question 4), and
adding a half-considered one now would freeze a callback contract that has to
hold for third parties.

Declaration is module-level and happens at import, exactly like the `@on.*`
decorators — so a panel exists as soon as its file is run, before the module is
ever started. That is what lets While25 show a plugin's panel in the
picker without running its code on a cadence.
"""
import math
import numbers
import sys
import threading
from collections.abc import Iterable, Sequence
from decimal import Decimal
from dataclasses import dataclass, field
from typing import Any, Literal, cast

CONTAINER_KINDS = frozenset({"row"})
LEAF_KINDS = frozenset({"metric", "chart", "table", "text", "html"})


class DeclarationError(Exception):
    """A layout that cannot be rendered as written."""


@dataclass
class Widget:
    kind: str
    slot: str = ""
    label: str = ""
    children: "list[Widget]" = field(default_factory=list)
    # chart only: True promises data-rate redraws and buys the lightweight SVG
    # fast path; False (default) renders the interactive Wiz chart with hover.
    live: bool = False


@dataclass
class Panel:
    panel_id: str
    label: str
    root: Widget | None = None


# Keyed by thread: runs execute on a pool, so two files can be executing at
# once. A single global would let one file's ui.layout() land in another's
# declaration — a panel silently belonging to the wrong plugin.
_declared: dict[int, Panel] = {}


def _key() -> int:
    return threading.get_ident()


def panel(panel_id: str, label: str = "") -> None:
    """Name the panel this file declares."""
    pid = str(panel_id).strip()
    if not pid:
        raise DeclarationError("a panel needs an id")
    _declared[_key()] = Panel(panel_id=pid, label=str(label or pid))


def layout(*widgets: Widget) -> None:
    """Set the panel's contents. Multiple widgets stack vertically."""
    current = _declared.get(_key())
    if current is None:
        # Inventing a panel id here would produce a panel the author never named
        # and therefore cannot target from ctx.ui.push().
        raise DeclarationError("call ui.panel(...) before ui.layout(...)")

    root = Widget(kind="column", children=list(widgets))
    _check_slots(root)
    current.root = root


def row(*children: Widget) -> Widget:
    return Widget(kind="row", children=list(children))


def metric(slot: str, label: str = "") -> Widget:
    return _leaf("metric", slot, label)


def chart(slot: str, label: str = "", *, live: bool = False) -> Widget:
    """A chart slot.

    `live=False` (the default) renders an INTERACTIVE chart — hover, tooltips,
    legend — right for anything a person reads. `live=True` promises data-rate
    redraws (every tick / every second) and buys the lightweight SVG fast path
    with axis min/max labels instead; use it only when the chart genuinely
    streams.

    Push EITHER a bare list of numbers (a sparkline) or a Wiz-shaped spec:

        ctx.ui.push("profile", {
            "kind": "grouped_bar",          # 11 kinds — see below
            "rows": [{"price": 30190, "mnq": 412, "nq": 980}, ...],
            "x": "price", "y": ["mnq", "nq"],
        })

    A slot REPLACES its value, so the chart redraws on every push. This is
    where a chart belongs: nothing in While25 displays `while25.viz`
    (the console says so when a script calls it).

    Long form works too — `"series": "contract"` with a single `y` splits one
    measure column into a series per distinct value.

    Kinds: line, area, bar, grouped_bar, stacked_bar, scatter, bubble, pie,
    donut, histogram, heatmap. pie/donut take one measure and drop
    non-positives (a negative has no share of a whole); histogram bins one
    measure; heatmap is long form (series = rows, x = columns, y = value).
    """
    w = _leaf("chart", slot, label)
    w.live = bool(live)
    return w


def table(slot: str, label: str = "") -> Widget:
    return _leaf("table", slot, label)


def text(slot: str, label: str = "") -> Widget:
    return _leaf("text", slot, label)


def view(slot: str, label: str = "") -> Widget:
    """A whole panel described as WHAT to show — reach for this first.

    Push a dict with a `blocks` list and While25 renders it in its own
    components: the same tiles, tables and badges every built-in panel uses.
    You name TONES, never colours; While25 formats every number, shows
    the absent marker for a missing value, and applies its type scale. There
    is no HTML and no CSS to get wrong, so every app looks like While25.

        ui.layout(ui.view("main"))
        ...
        while25.ui.push("main", {"blocks": [
            {"kind": "header", "title": "Desk", "stamp": "every 10s",
             "badges": [{"text": "live", "tone": "active"}]},
            {"kind": "tiles", "items": [
                {"label": "Open positions", "value": len(positions)},
            ]},
            {"kind": "table", "title": "Positions", "rows": positions,
             "columns": ["symbol", "quantity",
                         {"key": "pnl", "label": "P&L", "tone": "money"}]},
        ]})

    Blocks (v1): `header` {title, subtitle?, stamp?, badges?}, `tiles`
    {items: [{label, value, tone?, sub?}], columns?}, `kv` {title?, items:
    [{label, value, tone?}]}, `table` {title?, rows, columns?: [name or {key,
    label?, tone?, align?}]}, `badges` {items: [{text, tone?}]}, `text` {text,
    tone?}, `progress` {label?, value, max?, text?, tone?}, `chart` {title?,
    spec or points, live?} — interactive Wiz unless `live` is true, which
    promises data-rate redraws and buys the SVG fast path — `backtest` (a
    whole results view — build it with `backtest_block`, never by hand),
    `html` {title?, html} for one sandboxed section of your own markup,
    `section` {title, blocks}, `row` {blocks}, `divider`. An unknown kind
    renders visibly as unsupported.

    Tones: `money` (coloured by SIGN — the only tone that reads the value),
    `profit`, `loss`, `active`, `attention`, `error`, `muted`, `neutral`.
    Pass raw numbers, not pre-formatted strings; pass None for "not known
    yet", never 0. Limits: 400 blocks, nesting depth 5, 500 table rows.

    `label` is optional, as for `html`: the tree usually carries its own
    header. Declared as the layout's ONLY widget, the view becomes the WHOLE
    PANEL; mixed with other widgets it is one section among them.

    On the wire this is the same widget kind as `html` — the payload decides
    how it renders — so an older While25 shows the dict as text rather than
    nothing.
    """
    s = str(slot).strip()
    if not s:
        raise DeclarationError("view needs a slot name")
    return Widget(kind="html", slot=s, label=str(label))


def html(slot: str, label: str = "") -> Widget:
    """The app's page, in HTML — the default for an app's panel.

    Push a markup string. You own the page, structure AND look; your CSS
    renders as written:

        ui.layout(ui.html("view"))
        ...
        ctx.ui.push("view",
            "<div class='page stack'>"
            "  <div class='header'><h3>Ladder</h3><span class='stamp'>1s</span></div>"
            "  <div class='tiles'><div class='tile'>"
            "    <div class='k'>Day P&L</div><div class='v profit'>1,234.50</div>"
            "  </div></div>"
            "</div>")

    Build on the brand theme: the platform's live tokens resolve inside
    (`var(--color-amber)`, `--color-profit`, `--color-loss`, `--color-text-dim`,
    `--color-surface-2`, ...) and follow its light/dark switch; bare <h1>-<h4>,
    <table>, <p>, <small>, <pre>, <hr> and <a> are already styled; and the
    class catalog (`.page`, `.stack`, `.tiles` > `.tile` > `.k` / `.v`, `.card`,
    `.badge-*`, `.c-profit` / `.c-loss`, ... — the guide's "HTML" section) is there to
    compose from. The brand sheet sits in a lower cascade layer, so any CSS you
    write wins over it; nothing is snapped or stripped. Charts are yours to
    draw — inline <svg> built in Python, or CSS bars; a `chart` block beside an
    `html` block in a `view` adds hover, and is optional.

    `label` is OPTIONAL here, unlike the other widgets: pass one to get the
    platform's small caption above the view, omit it and the markup stands on
    its own. Declare `ui.html` as the layout's ONLY widget and the view
    becomes the WHOLE PANEL — full height, no caption, no padding. Mix it
    with other widgets and each html leaf is one section among them.

    While25 renders it in a sandboxed frame: scripts NEVER run —
    `<script>`, `on*` handlers and `javascript:` URLs are all inert. HTML and
    CSS only; compute in Python and push new markup. Links are opened by the
    platform in the system browser (https only).
    """
    s = str(slot).strip()
    if not s:
        raise DeclarationError("html needs a slot name")
    return Widget(kind="html", slot=s, label=str(label))


_RETIRED = ("equity", "stats", "drawdown", "benchmark", "currency")


#: backtest_block(logic=) limits: sections, lines per section, chars per name and per line.
LOGIC_SECTIONS, LOGIC_LINES, LOGIC_NAME, LOGIC_LINE = 10, 12, 40, 240


def check_logic(sections: object, fn: str = "") -> None:
    """Raises TypeError / ValueError naming the field unless `sections` is the
    `logic` backtest_block records: [{"name": str, "lines": [str, ...]}]
    within the limits. The parent's seal runs this same check (R-SHAPE)."""
    if not isinstance(sections, list):
        raise TypeError(f"{fn}logic must be a list of {{name, lines}} sections")
    if len(sections) > LOGIC_SECTIONS:
        raise ValueError(f"{fn}logic has {len(sections)} sections; at most {LOGIC_SECTIONS}")
    for n, sec in enumerate(sections):
        w = f"{fn}logic[{n}]"
        if not isinstance(sec, dict) or set(sec) != {"name", "lines"}:
            raise TypeError(f"{w} must be {{name, lines}}")
        name, lines = sec["name"], sec["lines"]
        if not isinstance(name, str):
            raise TypeError(f"{w}.name must be a str")
        if len(name) > LOGIC_NAME:
            raise ValueError(f"{w}.name is {len(name)} characters; at most {LOGIC_NAME}")
        if not isinstance(lines, list):
            raise TypeError(f"{w}.lines must be a str or a list of str")
        if not 1 <= len(lines) <= LOGIC_LINES:
            raise ValueError(f"{w}.lines holds {len(lines)} lines; 1 to {LOGIC_LINES}")
        for j, line in enumerate(lines):
            if not isinstance(line, str):
                raise TypeError(f"{w}.lines[{j}] must be a str")
            if not line.strip():
                raise ValueError(f"{w}.lines[{j}] must be a non-empty str")
            if len(line) > LOGIC_LINE:
                raise ValueError(f"{w}.lines[{j}] is {len(line)} characters; at most {LOGIC_LINE}")


def _logic(logic: object) -> list[dict[str, Any]] | None:
    """backtest_block's `logic` as [{"name", "lines"}]: a dict (its order the
    display order) or (name, lines) pairs; a line value one str or a list."""
    if logic is None:
        return None
    if isinstance(logic, dict):
        pairs = list(logic.items())
    elif isinstance(logic, (list, tuple)):
        pairs = list(logic)
    else:
        raise TypeError("backtest_block() logic must be a dict {name: lines} or a list of "
                        "(name, lines) pairs")
    out: list[dict[str, Any]] = []
    for n, pair in enumerate(pairs):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise TypeError(f"backtest_block() logic[{n}] must be a (name, lines) pair")
        name, lines = pair
        out.append({"name": name, "lines": [lines] if isinstance(lines, str)
                    else list(lines) if isinstance(lines, (list, tuple)) else lines})
    check_logic(out, "backtest_block() ")
    return out


def backtest_block(trades: Iterable[dict[str, Any]] | None, *retired: Any,
                   data: str | Sequence[str] | None = None, start_equity: float = 0.0,
                   capital: float | None = None, title: str | None = None,
                   subtitle: str | None = None, notes: str | None = None, assume: Any = None,
                   logic: dict[str, str | list[str]] | Sequence[tuple[str, str | list[str]]] | None = None,
                   **unknown: Any) -> dict[str, Any]:
    """The results of a backtest as ONE block — the platform draws the whole view.

    You hand over the trades and the history you built them on; the platform
    computes everything else and seals it, or refuses it with the rule it broke.

        span = while25.data.history_span("EQ:US:AAPL", "15m", "2025-01-01", "2025-06-30")
        ...                                   # your logic decides every trade
        f_in = backtest.fill(bar, "buy", "open", instrument=inst)
        f_out = backtest.fill(later, "sell", "stop", instrument=inst, price=stop)
        if f_out is not None:
            product = "intraday" if f_in.date == f_out.date else "delivery"
            trades.append(backtest.trade(inst, "buy", 10, f_in, f_out, product=product))
        ...
        while25.ui.push("main", {"blocks": [
            while25.ui.backtest_block(trades, data=[span["id"]], capital=100_000,
                                      title="RSI(14) mean reversion")]})

    `trades`: what `while25.backtest.trade()` returned, every position closed
    (close what is still open at the end as a last trade). `data`: the id (or
    ids) of the `history_span` answers the trades were filled on.
    `start_equity`: where the curve starts (0 = cumulative P&L). `capital`:
    switches on the percentage figures (None: your default capital, if set).
    `assume`: the assumptions every trade was built under (None: the run's
    backtest.defaults(); else backtest.assume(...)). Declare them once for the
    whole backtest: a trade built under others is refused (R-TRADE-DERIVED),
    and the sealed block states each assumption with its source (built-in,
    your default, this backtest).
    `logic`: the strategy's rules in your words, shown above the figures as
    "from the script": a dict {"Entry": ["RSI(14) < 30", ...], "Exit": "..."}
    (its order is the display order) or a list of (name, lines) pairs; a
    line value is one str or a list of str. Any section name (Universe,
    Model, Legs, Hedge ratio, ...). At most 10 sections and 12 lines per
    section, a name at most 40 characters and a line at most 240, every line
    a non-empty str: else TypeError or ValueError naming the field (the seal
    refuses a malformed one, R-SHAPE). The seal never interprets the words.

    The platform re-derives every trade from the bars it delivered and
    the venue's own facts, and computes the per-bar marked-to-market equity
    curve, drawdown, statistics and monthly table itself. A trade that does
    not re-derive, a price outside its bar, an id this module was never given
    or an open position refuses the whole block, naming the rule.

    The rules (a refused block names one; none is drawn): R-SHAPE (not a block
    this function builds), R-DATA (a data id never given, or a trade on an
    instrument no answer covers), R-WINDOW (a trade outside the covered
    window), R-TRADE-DERIVED (not what backtest.trade() gives on the recorded
    bars, or what trade() refuses: an impossible fill order, intraday held
    overnight, a quantity off the venue's step, a symbol listed as not
    equity; a trade built under other assumptions than the block declares,
    a bracketed exit against its same-bar rule, a `your default` your
    defaults do not hold), R-PRICE (at or below 0, or outside its bar), R-FACTS (the venue
    states no multiplier, tick or currency, or the trade is costed on another
    broker than the account's), R-CURRENCY (more than one),
    R-FLAT (an open trade), R-TIME (not epoch ms). Real costs come from the
    dated registry or the trade is refused (COSTS_UNKNOWN), never zero; zero
    or custom costs are an assumption the block states.

    `equity`, `stats`, `drawdown`, `benchmark` and `currency` are no longer
    accepted: passing one raises TypeError naming it, because nothing the
    script computes reaches the view. The seal cannot see look-ahead in your
    own logic or a best-of-many parameter sweep.
    """
    if retired:
        raise TypeError("backtest_block() takes the trades only: the equity curve (and stats, "
                        "drawdown, benchmark, currency) is computed by the platform; build each "
                        "trade with while25.backtest.trade() and pass data=[answer ids]")
    for k in unknown:
        if k in _RETIRED:
            raise TypeError(f"backtest_block() no longer accepts {k!r}: the platform computes it "
                            f"from the trades; build each trade with while25.backtest.trade()")
        raise TypeError(f"backtest_block() got an unexpected keyword argument {k!r}")
    if data is None:
        raise TypeError("backtest_block() needs data=: the id(s) of the history_span answers "
                        "the trades were built on (answer['id'])")
    from .backtest import _assumed
    return {"kind": "backtest", "trades": [] if trades is None else list(trades),
            "data": [data] if isinstance(data, str) else list(data),
            "start_equity": start_equity, "capital": capital, "title": title,
            "subtitle": subtitle, "notes": notes, "assume": _assumed(assume).as_dict(),
            "logic": _logic(logic)}


# ---- desk blocks (2026-10-27) ----

_OPEN = ("auto", "holds", "working", "combos", "log")
_SECTIONS = ("holds", "working", "combos", "log")
_OPS = frozenset({"<", "<=", ">", ">=", "==", "between", "crosses_above", "crosses_below"})
_TONES = frozenset({"money", "profit", "loss", "active", "attention", "error", "muted", "neutral"})


def strategy_block(strategy: str | None = None, *, open: str | Literal[False] = "auto",
                   sections: Sequence[str] | None = None, title: str | None = None,
                   capital: float | None = None, **unknown: Any) -> dict[str, Any]:
    """A live strategy's reconciled figures as ONE block, drawn by the platform.

    The platform fills it from the same data as the Live Strategies panel
    (holdings, working orders, combos, log, Open P&L, and this run's Closed /
    Total P&L since its deploy), so the two never disagree. The script says
    WHERE it goes and nothing else.

        while25.ui.push("main", {"blocks": [while25.ui.strategy_block()]})

    `strategy`: a module id; None is the module doing the push (the platform stamps
    it). `open`: which tab the details open on ("auto" | "holds" | "working" |
    "combos" | "log"), or False for folded. `sections`: a subset of
    ["holds", "working", "combos", "log"]; the platform fixes their order.
    `title`: the display name (None: the module's label).
    `capital`: what the strategy was given to trade, in the currency it trades
    in (e.g. 5000). The platform draws its equity curve from it: capital plus
    the platform's own Total P&L for this run (each deploy starts the curve
    again), the % read against it, the capital shown as declared by the
    script. A positive number; None: no curve baseline.

    No figure may be passed: any other keyword raises TypeError naming it, and
    the platform drops every other key from a hand-built {"kind": "strategy"}.
    Capital is the one stated INPUT, never a result the platform shows as its own.
    """
    for k in unknown:
        raise TypeError(f"strategy_block() got an unexpected keyword argument {k!r}: its figures "
                        f"come from the platform, never the script")
    if strategy is not None:
        if not isinstance(strategy, str):
            raise TypeError("strategy_block() strategy must be a module id (str) or None")
        if not strategy.strip():
            raise ValueError("strategy_block() strategy must not be blank (None: this module)")
    if sections is not None:
        if isinstance(sections, (str, bytes, dict)) or not isinstance(sections, (list, tuple)):
            raise TypeError("strategy_block() sections must be a list")
        sections = list(sections)
        if any(s not in _SECTIONS for s in sections) or len(set(sections)) != len(sections):
            raise ValueError(f"strategy_block() sections must be distinct names from {list(_SECTIONS)}")
    if not (open is False or (isinstance(open, str) and open in _OPEN)):
        raise ValueError(f"strategy_block() open must be one of {list(_OPEN)} or False")
    if sections is not None and open not in (False, "auto") and open not in sections:
        raise ValueError(f"strategy_block() open={open!r} is not among the sections")
    _str_or_none("strategy_block", "title", title)
    if capital is not None:
        if isinstance(capital, bool) or not isinstance(capital, (int, float)):
            raise TypeError("strategy_block() capital must be a number")
        if not math.isfinite(capital) or capital <= 0:
            raise ValueError("strategy_block() capital must be a positive, finite number")
    return {"kind": "strategy", "strategy": strategy, "open": open, "sections": sections,
            "title": title, "capital": capital}


def rule(label: str, value: Any, op: str, target: Any, *, prev: Any = None, near: Any = None,
         unit: str | None = None, fmt: str | None = None) -> dict[str, Any]:
    """One rule of a `conditions` block. The platform judges it, never the script.

    `op`: < <= > >= == between crosses_above crosses_below. `between` takes
    `target=[lo, hi]` with lo <= hi; a crossing needs `prev` (the value one step
    earlier): crosses_above is met when prev <= target < value. `near`: an
    absolute amount in the value's units, the band the progress bar fills
    across. `unit`: a word after the distance ("+32 pts"). `fmt`: a suffix the
    platform glues onto every figure of the rule, its value, target and
    distance (fmt="x" shows "1.8x"); not a number format. `value=None` is "not
    known yet" (shown as the absent marker and not met), never 0.

    Any real number works, numpy and Decimal included; a NaN, pd.NA or
    infinite value, target, prev or near (an indicator still warming up) becomes None,
    "not known yet", so a draw never halts on one. A wrong `op`, a `between`
    target that is not [lo, hi], or a crossing with no `prev` still raises.
    """
    _label("rule", label)
    if op not in _OPS:
        raise ValueError(f"rule() op must be one of {sorted(_OPS)}, not {op!r}")
    value = _num("rule", "value", value, none_ok=True)
    if op == "between":
        if (not isinstance(target, (list, tuple)) or len(target) != 2
                or any(t is None or not _is_num(t) for t in target)):
            raise ValueError("rule() target for 'between' must be [lo, hi]")
        target = [_num("rule", "target", t) for t in target]
        if None not in target and target[0] > target[1]:
            raise ValueError("rule() target for 'between' needs lo <= hi")
    else:
        target = _num("rule", "target", target)
    if op.startswith("crosses_") and prev is None:
        raise ValueError(f"rule() op {op!r} needs prev, the value one step earlier")
    prev = _num("rule", "prev", prev, none_ok=True)
    near = _num("rule", "near", near, none_ok=True)
    if near is not None and near <= 0:
        raise ValueError("rule() near must be greater than 0")
    _str_or_none("rule", "unit", unit)
    _str_or_none("rule", "fmt", fmt)
    out: dict[str, Any] = {"label": label, "value": value, "op": op, "target": target}
    out.update({k: v for k, v in (("prev", prev), ("near", near), ("unit", unit), ("fmt", fmt))
                if v is not None})
    return out


def conditions(title: str, rules: Sequence[dict[str, Any]], *,
               need: str | int = "all") -> dict[str, Any]:
    """How close the strategy is to its signal: rules built with `rule()`.

    `need`: "all", "any", or how many must be met (an int of 1 or more; more
    than the rules is simply never met, so leaving an unknown rule out never
    raises). The platform shows each rule met or not yet, its distance, and
    "k of n met".
    """
    _str_or_none("conditions", "title", title, none_ok=False)
    if not isinstance(rules, (list, tuple)) or not all(isinstance(r, dict) for r in rules):
        raise TypeError("conditions() rules must be a list of rule() results")
    ok = need in ("all", "any") if isinstance(need, str) else (
        isinstance(need, numbers.Integral) and not isinstance(need, bool) and need >= 1)
    if not ok:
        raise ValueError("conditions() need must be 'all', 'any' or an int of 1 or more")
    need = need if isinstance(need, str) else int(need)
    return {"kind": "conditions", "title": title, "need": need, "rules": list(rules)}


def level(label: str, value: Any, *, tone: str | None = None) -> dict[str, Any]:
    """One level of a `levels` block. Tone a stop `loss` and a target `profit`
    and the platform shows reward/risk. `value=None` (or a NaN): not placed
    yet, e.g. a stop computed from a price that has not arrived. A display
    helper never halts the strategy over a level it cannot place yet."""
    _label("level", label)
    out: dict[str, Any] = {"label": label, "value": _num("level", "value", value, none_ok=True)}
    if tone is not None:
        out["tone"] = _tone("level", tone)
    return out


def levels(*, price: Any, levels: Sequence[dict[str, Any]],
           title: str | None = None) -> dict[str, Any]:
    """The price against the strategy's own levels (built with `level()`), on
    one line with each distance in points and %. `price=None` (or a NaN):
    not known yet."""
    if not isinstance(levels, (list, tuple)) or not all(isinstance(x, dict) for x in levels):
        raise TypeError("levels() levels must be a list of level() results")
    _str_or_none("levels", "title", title)
    out: dict[str, Any] = {"kind": "levels", "price": _num("levels", "price", price, none_ok=True),
           "levels": list(levels)}
    if title is not None:
        out["title"] = title
    return out


def timeline(events: Sequence[Sequence[Any]], *, title: str | None = None) -> dict[str, Any]:
    """What the strategy did and why. `events`: (t_ms, text) or
    (t_ms, text, tone) with `t_ms` an int (numpy's too) of epoch milliseconds;
    the platform shows them newest first in the app's own time format."""
    if not isinstance(events, (list, tuple)):
        raise TypeError("timeline() events must be a list of (t_ms, text[, tone])")
    _str_or_none("timeline", "title", title)
    out_events: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, (list, tuple)) or len(ev) not in (2, 3):
            raise ValueError(f"timeline() events must be (t_ms, text[, tone]), not {ev!r}")
        t, text, tone = (*ev, None)[:3]
        if not isinstance(t, numbers.Integral) or isinstance(t, bool):
            raise TypeError(f"timeline() t must be an int of epoch ms, not {type(t).__name__}")
        t = int(t)
        if t < 0:
            raise ValueError("timeline() t must be epoch ms, not negative")
        if not isinstance(text, str):
            raise TypeError("timeline() text must be a str")
        e: dict[str, Any] = {"t": t, "text": text}
        if tone is not None:
            e["tone"] = _tone("timeline", tone)
        out_events.append(e)
    head: dict[str, Any] = {"kind": "timeline"} if title is None else {"kind": "timeline", "title": title}
    return {**head, "events": out_events}


def chart_block(spec: dict[str, Any] | Sequence[float], *, title: str | None = None,
                live: bool = False) -> dict[str, Any]:
    """The `chart` block: a Wiz-shaped spec dict (see `ui.chart`), or a bare
    list of numbers for a sparkline. `live=True` buys the SVG fast path."""
    out: dict[str, Any]
    if isinstance(spec, dict):
        out = {"kind": "chart", "spec": spec}
    elif isinstance(spec, (list, tuple)):
        out = {"kind": "chart", "points": list(spec)}
    else:
        raise TypeError("chart_block() spec must be a Wiz spec dict or a list of numbers")
    if not isinstance(live, bool):
        raise TypeError("chart_block() live must be True or False")
    _str_or_none("chart_block", "title", title)
    out["live"] = live
    if title is not None:
        out["title"] = title
    return out


def custom(title: str, *, html: str) -> dict[str, Any]:
    """Your own markup as one block, framed and labelled "From the script ·
    custom". Sandboxed, scripts never run. Text claiming "Reconciled by
    While25" or "Sealed by While25" is refused (R-IMPERSONATE)."""
    _str_or_none("custom", "title", title, none_ok=False)
    _str_or_none("custom", "html", html, none_ok=False)
    return {"kind": "custom", "title": title, "html": html}


def _is_num(v: object) -> bool:
    """A real number: int, float, Decimal, numpy's, or pandas' missing value
    (pd.NA, a nullable column's NaN); never a bool (numpy's bool_ is no
    numbers.Real either)."""
    return (isinstance(v, (numbers.Real, Decimal)) and not isinstance(v, bool)) or _is_na(v)


def _is_na(v: object) -> bool:
    """pd.NA, read without importing pandas: only a script that already
    imported it can hold one."""
    na = getattr(sys.modules.get("pandas"), "NA", None)
    return na is not None and v is na


def _num(fn: str, field: str, v: Any, *, none_ok: bool = False) -> int | float | None:
    """A plain int or float for the JSON (a Decimal or numpy number becomes
    one: a display figure), or None when allowed. A NaN or infinite number is
    None too, "not known yet": a pandas indicator is NaN while it warms up, and
    a display helper must never halt the strategy over it. Absent stays None,
    never 0."""
    if v is None and none_ok:
        return None
    if not _is_num(v):
        raise TypeError(f"{fn}() {field} must be a number, not {type(v).__name__}")
    if _is_na(v) or (isinstance(v, Decimal) and not v.is_finite()):
        return None                # pd.NA, Decimal NaN / sNaN / Infinity (float() raises on sNaN)
    if isinstance(v, numbers.Integral):
        return int(v)
    f = float(cast(Any, v))
    return f if math.isfinite(f) else None


def _str_or_none(fn: str, field: str, v: object, *, none_ok: bool = True) -> None:
    if not (isinstance(v, str) or (none_ok and v is None)):
        raise TypeError(f"{fn}() {field} must be a str")


def _label(fn: str, label: str) -> None:
    _str_or_none(fn, "label", label, none_ok=False)
    if not label.strip():
        raise ValueError(f"{fn}() label must not be blank")


def _tone(fn: str, tone: str) -> str:
    if tone not in _TONES:
        raise ValueError(f"{fn}() tone must be one of {sorted(_TONES)}")
    return tone


# ---- internals ----


def _leaf(kind: str, slot: str, label: str) -> Widget:
    s = str(slot).strip()
    if not s:
        raise DeclarationError(f"{kind} needs a slot name")
    return Widget(kind=kind, slot=s, label=str(label or s))


def _check_slots(root: Widget) -> None:
    """Reject a duplicate slot: two widgets bound to one name would both update
    on every push, and the author could not tell which one they meant."""
    seen: set[str] = set()
    stack = [root]
    while stack:
        w = stack.pop()
        if w.slot:
            if w.slot in seen:
                raise DeclarationError(f"slot {w.slot!r} is used more than once")
            seen.add(w.slot)
        stack.extend(w.children)


def push(slot: str, value: Any) -> None:
    """Push a value into a declared slot of the running module's panel.

    The declaration (`ui.panel`, `ui.layout`) and the runtime push live under
    one name on purpose: `while25.ui` is the whole panel story."""
    from . import _runtime
    return _runtime.current().ui.push(slot, value)


def declared_slots(p: Panel) -> set[str]:
    if p.root is None:
        return set()
    out: set[str] = set()
    stack = [p.root]
    while stack:
        w = stack.pop()
        if w.slot:
            out.add(w.slot)
        stack.extend(w.children)
    return out


def take_declaration() -> Panel | None:
    """Read and clear THIS thread's declaration. Called by the runtime after a
    run, on the same thread that executed the file."""
    return _declared.pop(_key(), None)


def reset() -> None:
    """Drop THIS thread's declaration."""
    _declared.pop(_key(), None)
