"""Calculators a backtest script calls, one trade at a time.

None of these loops over bars, holds a position or decides when a trade
happens: the script decides, and asks here what a fill on THIS bar costs and
returns. Each answer is exact Decimal, computed under a fixed Decimal context
(never the script's), with no clock and no randomness, and carries what it was
derived from, so the platform can recompute every trade a script reports
and refuse one that does not match.

    f_in  = backtest.fill(bar, "buy", "limit", instrument=inst, price=100,
                          slippage=backtest.Slippage.bps(5))
    f_out = backtest.exit_fill(bar2, "buy", instrument=inst, stop=95, target=110)
    t     = backtest.trade(inst, "buy", 10, f_in, f_out, product="intraday")

exit_fill (not first_exit then fill) records the bracket, so the parent
re-checks which level a bar touching both reached first; a plain fill() exit
is not checked, and the sealed block says how many such exits it holds.

A block of trades built here is sealed by the platform or refused with
a rule id (R-SHAPE, R-DATA, R-WINDOW, R-TRADE-DERIVED, R-PRICE, R-FACTS,
R-CURRENCY, R-FLAT, R-TIME; see while25.ui.backtest_block).

Real costs come only from the dated cost registry (bundled as
while25/_costs): a missing schedule or rate is refused
(COSTS_UNKNOWN), never zero. Zero or custom costs are an assumption the
backtest states (backtest.assume / the user's defaults), recorded on every trade.
"""
from __future__ import annotations

import functools
import json
import math
import numbers
import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, is_dataclass, replace
from datetime import date, datetime
from decimal import (ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, InvalidOperation,
                     Overflow, localcontext)
from pathlib import Path
from types import MappingProxyType
from typing import Any, ParamSpec, TypeVar, cast
from zoneinfo import ZoneInfo

from . import _days
from ._api import Figure
from .errors import While25Error
from .instruments import Instrument, _as_decimal
from .universes import _registry

# Wide enough that every product here (price x qty x multiplier x rate) is
# exact; fixed so a script's own decimal.getcontext() changes nothing.
_CTX = Context(prec=60, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Overflow])

_SIDES = ("buy", "sell")
_HOWS = ("open", "close", "limit", "stop")
_PRODUCTS = ("intraday", "delivery")
_RULES = ("stop_first", "target_first")
# Inside one bar an open comes first, a limit / stop somewhere inside it, the
# close last; a close is known only at the bar's end.
_RANK = {"open": 0, "limit": 1, "stop": 1, "close": 2}
# A daily bar's length; intraday lengths are _days.STEP_MS.
_DAY_MS = 86_400_000

_P = ParamSpec("_P")
_R = TypeVar("_R")


def _side(side: str) -> str:
    if side not in _SIDES:
        raise While25Error(f"side must be 'buy' or 'sell', not {side!r}", "BAD_SIDE")
    return side


def _positive(x: object, what: str, code: str) -> Decimal:
    """A finite, positive figure as an exact Decimal, or the refusal `code`."""
    # ponytail: a price at or below 0 is refused, which also refuses a real
    # negative futures price (WTI, 2020-04-20); a per-instrument "may go
    # negative" venue fact is the upgrade path if such a contract is traded.
    try:
        d = _as_decimal(x, what)
    except (ValueError, TypeError) as exc:
        raise While25Error(str(exc), code) from None
    if not d.is_finite() or d <= 0:
        raise While25Error(f"{what} must be a finite number above 0, not {x!r}", code)
    return d


def _bar(bar: Mapping[str, Any]) -> tuple[int, Decimal, Decimal, Decimal, Decimal]:
    """(time, open, high, low, close) of one bar, exact, or BAD_BAR."""
    if not isinstance(bar, dict):
        raise While25Error(f"a bar is a dict, not {type(bar).__name__}", "BAD_BAR")
    t = bar.get("time")
    if isinstance(t, bool) or not isinstance(t, numbers.Integral):
        raise While25Error(f"bar time must be integer epoch ms, not {t!r}", "BAD_BAR")
    o, h, l, c = (_positive(bar.get(k), f"bar {k}", "BAD_BAR") for k in ("open", "high", "low", "close"))
    if not (l <= min(o, c) and max(o, c) <= h):
        raise While25Error(f"bar is inconsistent: open {o} high {h} low {l} close {c}", "BAD_BAR")
    return int(t), o, h, l, c


def _iso_date(d: object) -> date:
    """A stamped trading date. None or "": CALENDAR_UNKNOWN (no clock, so no
    date to cost on); not YYYY-MM-DD: BAD_BAR."""
    if d is None or d == "":
        raise While25Error("no exchange trading date (the answer named no exchange clock); "
                           "it cannot be costed", "CALENDAR_UNKNOWN")
    try:
        if isinstance(d, str) and len(d) == 10:
            return date.fromisoformat(d)
    except ValueError:
        pass
    raise While25Error(f"bar date must be YYYY-MM-DD, not {d!r}", "BAD_BAR")


def _bar_date(bar: Mapping[str, Any]) -> str:
    """The bar's exchange trading date as the platform stamped it."""
    if bar.get("interval") in ("1W", "1M"):
        raise While25Error(f"a {bar['interval']} bar spans many trading days and cannot date a "
                           f"fill; use daily or intraday bars", "BAD_BAR")
    return _iso_date(bar.get("date")).isoformat()


def _bar_end(bar: Mapping[str, Any], t: int) -> int:
    """When the bar ends: its time plus its interval's length. A bar naming
    no known interval has no end, so no fill on it can be ordered: BAD_BAR."""
    iv = bar.get("interval")
    period = _days.STEP_MS.get(iv) if isinstance(iv, str) else None
    if iv == "1D":
        period = _DAY_MS
    if period is None:
        raise While25Error(f"the bar names no interval of known length ({iv!r}); a fill on it "
                           f"cannot be put in time order", "BAD_BAR")
    return t + period


def _trade_date(f: "Fill") -> date:
    """The date a fill is costed on: its bar's exchange trading date."""
    return _iso_date(f.date)


def _tick_or_refuse(inst: Instrument, p: Decimal) -> Decimal:
    tick = inst.tick_for(p)
    if tick is None:
        raise While25Error(f"the venue states no tick for {inst.instrument_key or inst.symbol}; "
                           f"a fill cannot be put on its price grid", "RULES_UNKNOWN")
    return tick


def _jsonable(o: object) -> Any:
    """json.dumps(default=) for what a backtest hands the view: a Fill or
    Costs as its fields, a Decimal as its exact string. ctx.ui.push encodes
    with it, and the platform compares a re-derived trade in the same
    form."""
    if is_dataclass(o) and not isinstance(o, type):
        return asdict(o)
    return str(o)


# ---- slippage ---------------------------------------------------------------------

@dataclass(frozen=True)
class Slippage:
    """Always against the trader: a buy pays more, a sell gets less. ticks:
    n x the tick at the price; on a ladder (price_steps), n prices along its
    grid from the price put on it against the trader, as Instrument.offset
    walks them."""
    kind: str = "none"           # "none" | "bps" | "ticks"
    n: Decimal = Decimal(0)

    @staticmethod
    def none() -> "Slippage":
        return Slippage()

    @staticmethod
    def bps(n: Figure) -> "Slippage":
        try:
            d = _as_decimal(n, "bps")
        except (ValueError, TypeError) as exc:
            raise While25Error(str(exc), "BAD_SLIPPAGE") from None
        if not d.is_finite() or d < 0:
            raise While25Error(f"slippage bps must be finite and 0 or more, not {n!r}", "BAD_SLIPPAGE")
        return Slippage("bps", d)

    @staticmethod
    def ticks(n: int) -> "Slippage":
        if isinstance(n, bool) or not isinstance(n, numbers.Integral) or n < 0:
            raise While25Error(f"slippage ticks must be a whole number 0 or more, not {n!r}", "BAD_SLIPPAGE")
        return Slippage("ticks", Decimal(int(n)))

    @staticmethod
    def parse(text: str) -> "Slippage":
        """describe()'s text back into the slippage (what a verifier re-applies)."""
        if text == "none":
            return Slippage.none()
        kind, _, n = str(text).partition(":")
        try:
            if kind == "bps" and n:
                return Slippage.bps(Decimal(n))
            if kind == "ticks" and n.isascii() and n.isdigit():
                return Slippage.ticks(int(n))
        except InvalidOperation:
            pass
        raise While25Error(f"unreadable slippage {text!r} (none, bps:<n> or ticks:<n>)", "BAD_SLIPPAGE")

    def describe(self) -> str:
        # Plain, never an exponent: a recorded assumption parses back as is.
        return "none" if self.kind == "none" else f"{self.kind}:{format(self.n, 'f')}"

    def apply(self, price: Decimal, side: str, inst: Instrument) -> Decimal:
        sign = 1 if _side(side) == "buy" else -1
        with localcontext(_CTX):
            if self.kind == "bps":
                return price + sign * price * self.n / 10000
            if self.kind == "ticks":
                tick = _tick_or_refuse(inst, price)
                if inst.price_steps:
                    # n x one tick would cross a step edge on the wrong
                    # increment (a sell from 3.10 three ticks down a 0.05 /
                    # 0.10 ladder is 2.90, not 2.80).
                    # A tick is stated (above), so both land on the grid.
                    start = cast(Decimal, inst.snap(price, mode="up" if sign > 0 else "down"))
                    return cast(Decimal, inst.offset(start, sign * int(self.n)))
                return price + sign * self.n * tick
            return price


# ---- fills ------------------------------------------------------------------------

@dataclass(frozen=True)
class Fill:
    time: int                    # the bar's time
    how: str                     # open | close | limit | stop
    raw: Decimal                 # the price before slippage and rounding
    slippage: str                # Slippage.describe()
    price: Decimal               # after slippage, on the tick against the trader
    side: str
    instrument_key: str = ""     # whose bar; trade() refuses a mixed pair
    level: "Decimal | None" = None   # the limit / stop price asked; None for open / close
    date: str = ""               # the bar's exchange trading date: the cost date
    end: "int | None" = None     # the bar's end (time + interval): a close is known then
    slippage_stated: bool = True     # False: the assumption's default slippage applied
    fills: str = "touch"             # the fill style: touch | through
    bracket: "dict[str, str | None] | None" = None    # exit_fill: {"stop", "target", "rule"} as strings
    assume: str = ""                 # Assumptions.fingerprint() the fill was made under


def _assumed(assume: object) -> "Assumptions":
    """assume= or, when None, the run's defaults(); anything else BAD_INPUT."""
    a = defaults() if assume is None else assume
    if not isinstance(a, Assumptions):
        raise While25Error(f"assume must be a backtest.Assumptions (backtest.defaults() or "
                           f"backtest.assume(...)), not {type(assume).__name__}", "BAD_INPUT")
    return a


def fill(bar: Mapping[str, Any], side: str, how: str, *, instrument: Instrument,
         price: Figure | None = None, slippage: "Slippage | None" = None,
         assume: "Assumptions | None" = None) -> "Fill | None":
    """The fill of one order on one bar, or None when the bar never reaches it.

    open / close: at that price (no `price`). limit: a buy fills iff
    low <= price, at min(open, price); a sell iff high >= price, at
    max(open, price). stop: a buy iff high >= price, at max(open, price); a
    sell iff low <= price, at min(open, price) — a gap fills at the open,
    worse than the stop. Under fills "through" a limit / stop must trade
    past its price (strict <, >), not just touch it. Then slippage (None:
    the assumption's default, recorded as not stated), then the venue's tick
    against the trader (a buy up, a sell down). No tick stated: RULES_UNKNOWN.
    `assume` None reads the run's defaults()."""
    _side(side)
    a = _assumed(assume)
    stated = slippage is not None
    if not stated:
        slippage = a.slippage
    elif not isinstance(slippage, Slippage):
        raise While25Error(f"slippage must be a backtest.Slippage (Slippage.none(), "
                           f"Slippage.bps(n) or Slippage.ticks(n)), not {slippage!r}", "BAD_SLIPPAGE")
    through = a.fills == "through"
    if how not in _HOWS:
        raise While25Error(f"how must be one of {', '.join(_HOWS)}, not {how!r}", "BAD_HOW")
    t, o, h, l, c = _bar(bar)
    day = _bar_date(bar)
    end = _bar_end(bar, t)
    with localcontext(_CTX):
        if how in ("open", "close"):
            if price is not None:
                raise While25Error(f"a {how} fill takes no price", "BAD_PRICE")
            raw = o if how == "open" else c
            level: Decimal | None = None
        else:
            if price is None:
                raise While25Error(f"a {how} fill needs its price", "BAD_PRICE")
            p = level = _positive(price, f"{how} price", "BAD_PRICE")
            # A buy limit and a sell stop are reached from above, the others from below.
            from_above = (how == "limit") == (side == "buy")
            if from_above:
                if l > p or (through and l == p):
                    return None
                raw = min(o, p)
            else:
                if h < p or (through and h == p):
                    return None
                raw = max(o, p)
        slipped = slippage.apply(raw, side, instrument)
        final = instrument.snap(slipped, mode="up" if side == "buy" else "down")
    if final is None:
        _tick_or_refuse(instrument, slipped)
    final = cast(Decimal, final)    # None only with no tick stated, refused above
    if final <= 0:
        raise While25Error(f"slippage {slippage.describe()} takes a {side} at {raw} to {final}, "
                           f"which is no price", "BAD_SLIPPAGE")
    return Fill(time=t, how=how, raw=raw, slippage=slippage.describe(), price=final,
                side=side, instrument_key=instrument.instrument_key, level=level,
                date=day, end=end, slippage_stated=stated, fills=a.fills,
                assume=a.fingerprint())


def first_exit(bar: Mapping[str, Any], side: str, *, stop: Figure | None,
               target: Figure | None, rule: "str | None" = None,
               assume: "Assumptions | None" = None) -> "str | None":
    """Which of a position's exits this bar reaches first: "stop", "target" or
    None. `side` is the position's entry side ("buy" = long). A bar that opens
    through a level reached it first, whatever the rule; when both are touched
    inside the bar, the order within it is unknowable and `rule` says which
    to assume ("stop_first", the conservative default, or "target_first";
    None: the assumption's same_bar). Under fills "through" a level is
    reached only when traded past (strict <, >)."""
    _side(side)
    a = _assumed(assume)
    if rule is None:
        rule = a.same_bar
    if rule not in _RULES:
        raise While25Error(f"rule must be 'stop_first' or 'target_first', not {rule!r}", "BAD_RULE")
    _t, o, h, l, _c = _bar(bar)
    s = None if stop is None else _positive(stop, "stop", "BAD_PRICE")
    g = None if target is None else _positive(target, "target", "BAD_PRICE")
    long = side == "buy"
    if s is not None and g is not None and (s >= g if long else s <= g):
        raise While25Error(f"a {'long' if long else 'short'} position's stop {s} is on the wrong "
                           f"side of its target {g}", "BAD_PRICE")

    def past(x: Decimal, lvl: Decimal | None, below: bool) -> bool:
        # x reached lvl from above (below=True) or from below
        if lvl is None:
            return False
        if a.fills == "through":
            return x < lvl if below else x > lvl
        return x <= lvl if below else x >= lvl

    at_open = "stop" if past(o, s, long) else "target" if past(o, g, not long) else None
    hit_s, hit_g = past(l if long else h, s, long), past(h if long else l, g, not long)
    if at_open:
        return at_open
    if hit_s and hit_g:
        return "stop" if rule == "stop_first" else "target"
    return "stop" if hit_s else "target" if hit_g else None


def exit_fill(bar: Mapping[str, Any], side: str, *, instrument: Instrument,
              stop: Figure | None, target: Figure | None,
              slippage: "Slippage | None" = None,
              assume: "Assumptions | None" = None) -> "Fill | None":
    """A position's bracket exit on this bar, or None when neither level is
    reached. `side` is the POSITION's entry side; first_exit (under the
    assumption's same_bar rule and fill style) picks the level, and the
    opposite side fills there: the stop as a stop, the target as a limit.
    The Fill records `bracket` {"stop", "target", "rule"} (strings; an absent
    level None)."""
    a = _assumed(assume)
    which = first_exit(bar, side, stop=stop, target=target, assume=a)
    if which is None:
        return None
    lvl = stop if which == "stop" else target
    f = fill(bar, "sell" if side == "buy" else "buy", "stop" if which == "stop" else "limit",
             instrument=instrument, price=lvl, slippage=slippage, assume=a)
    plain = {k: None if v is None else format(_positive(v, k, "BAD_PRICE"), "f")
             for k, v in (("stop", stop), ("target", target))}
    # first_exit() found the level reached, so the fill there exists.
    return replace(cast(Fill, f), bracket={**plain, "rule": a.same_bar})


# ---- costs ------------------------------------------------------------------------

_BUNDLED = Path(__file__).resolve().parent / "_costs"
_IN_TREE: Path | None = None    # a test may point this at a directory; else $WHILE25_REGISTRY/costs


def _dir() -> Path:
    """The bundled registry first (staged into the package), else a source
    checkout's, named by $WHILE25_REGISTRY."""
    for d in (_BUNDLED, _IN_TREE or _registry("costs")):
        if d and d.is_dir():
            return d
    raise While25Error(f"no cost registry found: expected {_BUNDLED} (bundled) or "
                       f"$WHILE25_REGISTRY/costs (source checkout)", "COSTS_UNKNOWN")


@functools.lru_cache(maxsize=1)
def _schedules() -> tuple[Mapping[str, Any], ...]:
    """Every schedule in the registry, rates as exact Decimals. Read once."""
    out: list[dict[str, Any]] = []
    for path in sorted(_dir().rglob("*.json")):
        doc = json.loads(path.read_text(), parse_float=Decimal, parse_int=Decimal)
        out.extend(doc if isinstance(doc, list) else [doc])
    for s in out:
        if isinstance(s.get("non_equity"), dict):
            s["non_equity"]["symbols"] = {k: frozenset(v) for k, v in s["non_equity"]["symbols"].items()}
    # Frozen: a script holding a schedule cannot change what a later cost_for reads.
    return tuple(_freeze(s) for s in out)


def _freeze(x: Any) -> Any:
    if isinstance(x, dict):
        return MappingProxyType({k: _freeze(v) for k, v in x.items()})
    if isinstance(x, list):
        return tuple(_freeze(v) for v in x)
    return x


@dataclass(frozen=True)
class CostKey:
    """What identifies a fill to the cost registry (README "Lookup")."""
    country: str                 # the market profile's country_code
    exchange: str                # the instrument's exchange code: NSE, NFO, NYSE, ...
    segment: str                 # EQ | FUT | OPT | CRYPTO
    broker: str                  # the execution broker id
    symbol: str = ""             # the exchange's symbol: a listed non-equity uses its class's schedules


@dataclass
class Costs:
    lines: "dict[str, Decimal]"  # "<schedule>.<charge>" -> amount, unrounded
    total: Decimal
    currency: str
    schedule: str                # "<statutory>+<broker>"
    rate_set: str                # "<statutory effective_from>+<broker effective_from>"
    backdated: bool = False      # the broker's first rate set used before its date
    derivation: "dict[str, Any]" = field(default_factory=dict)


def _one(matches: list[Mapping[str, Any]], what: str) -> Mapping[str, Any]:
    if not matches:
        raise While25Error(f"no {what} cost schedule; refused rather than costed as zero", "COSTS_UNKNOWN")
    if len(matches) > 1:
        raise While25Error(f"{len(matches)} {what} cost schedules match: "
                           f"{', '.join(m['schedule'] for m in matches)}", "COSTS_UNKNOWN")
    return matches[0]


def _rate_set(sched: Mapping[str, Any], on: date, *,
              may_backdate: bool) -> tuple[Mapping[str, Any], bool]:
    """The last rate set in force on `on`, and whether it was backdated.
    Only a broker tariff (undated pages) may be backdated to its first set."""
    sets = sched["rate_sets"]
    picked = [rs for rs in sets if date.fromisoformat(rs["effective_from"]) <= on]
    if not picked:
        if may_backdate:
            return sets[0], True
        raise While25Error(f"{sched['schedule']} has no rate in force on {on.isoformat()} (first: "
                           f"{sets[0]['effective_from']}); refused, never zero", "COSTS_UNKNOWN")
    rs = picked[-1]
    if rs.get("until") and on > date.fromisoformat(rs["until"]):
        raise While25Error(f"{sched['schedule']}'s temporary rate set ended {rs['until']} and no "
                           f"later one is on file", "COSTS_UNKNOWN")
    return rs, False


def _charges(sched: Mapping[str, Any], rs: Mapping[str, Any], side: str, product: str,
             price: Decimal, qty: Decimal, mult: Decimal) -> dict[str, Decimal]:
    """Every charge of one rate set that applies to this fill. No rounding:
    the registry states none."""
    value = price * qty * mult
    applies = [c for c in rs["charges"] if c["side"] in (side, "both") and c["product"] in (product, "any")]
    amounts: dict[str, Decimal] = {}

    def clamp(c: Mapping[str, Any], amount: Decimal) -> Decimal:
        if c["min"] is not None:
            amount = max(amount, c["min"])
        if c["max"] is not None:
            amount = min(amount, c["max"])
        return amount

    for c in applies:
        if c["basis"] == "tax":
            continue
        # Quantity convention: a contract instrument (multiplier > 1, a US option's
        # 100) counts qty in contracts; a unit instrument (multiplier 1) in
        # shares or units. A charge whose unit the instrument cannot state is refused.
        if c["basis"] == "per_contract" and not mult > 1:
            raise While25Error(f"{sched['schedule']}.{c['name']} is charged per contract and the "
                               f"venue states a multiplier of {mult}: contracts cannot be told from "
                               f"units", "RULES_UNKNOWN")
        if c["basis"] == "per_share" and mult != 1:
            raise While25Error(f"{sched['schedule']}.{c['name']} is charged per share and the venue "
                               f"states a multiplier of {mult}: shares cannot be told from "
                               f"contracts", "RULES_UNKNOWN")
        base = {"turnover": value, "premium": value, "per_contract": qty, "per_share": qty,
                "per_order": Decimal(1)}.get(c["basis"])
        if base is None:
            raise While25Error(f"{sched['schedule']}: unknown basis {c['basis']!r}", "COSTS_UNKNOWN")
        amounts[c["name"]] = amounts.get(c["name"], Decimal(0)) + clamp(c, c["rate"] * base)
    for c in applies:
        if c["basis"] == "tax":
            base = sum((amounts.get(n, Decimal(0)) for n in c["on"]), Decimal(0))
            amounts[c["name"]] = amounts.get(c["name"], Decimal(0)) + clamp(c, c["rate"] * base)
    return {f"{sched['schedule']}.{n}": a for n, a in amounts.items()}


#: (country, segment) whose statutory schedule must carry `non_equity` (the
#: validator's NON_EQUITY_REQUIRED): its cash segment lists ETFs, SGBs and
#: G-secs typed as equity. Without the list, or without a symbol to look up,
#: a cost there is refused, never costed as equity (fails closed).
_NON_EQUITY_REQUIRED = {("IN", "EQ")}


def _norm_symbol(symbol: str) -> str:
    """The exchange's own spelling: NFKC (full-width letters), no format
    characters (zero-width, BOM), no whitespace anywhere, no "NSE:"-style
    prefix, no " EQ" / "-EQ" series word, no ".NSE" / ".NS" / ".BO" suffix,
    upper case."""
    s = "".join(ch for ch in unicodedata.normalize("NFKC", symbol or "")
                if unicodedata.category(ch) != "Cf").strip().upper()
    s = re.sub(r"[\s-]+EQ$", "", s.rsplit(":", 1)[-1].strip())   # a separated EQ only: EQUITAS stays
    s = "".join(s.split())
    for suffix in (".NSE", ".NS", ".BO"):
        if s.endswith(suffix):
            s = s[:-len(suffix)]
    return s


def _class_of(stat: Mapping[str, Any], key: CostKey) -> str | None:
    """The kind the statutory schedule's `non_equity` list gives the symbol
    (equity_etf, other_etf, SGB, ...), or None for an equity. COSTS_UNKNOWN
    where the list is required and missing, or there is no symbol."""
    ne = stat.get("non_equity")
    norm = _norm_symbol(key.symbol)
    if (stat["country"], stat["segment"]) in _NON_EQUITY_REQUIRED:
        if not ne:
            raise While25Error(f"{stat['schedule']}: the non-equity list is missing, so an ETF "
                               f"cannot be told from an equity; refused", "COSTS_UNKNOWN")
        if not norm:
            raise While25Error(f"no symbol to look up on {stat['schedule']}'s non-equity list; "
                               f"refused rather than costed as equity", "COSTS_UNKNOWN")
    if not ne or not norm:
        return None
    # ponytail: a broker's series suffix ("SGBAUG28V-GB") is cut at the last
    # "-"; only a listed symbol can match, so "BAJAJ-AUTO" is never refused.
    symbols: Mapping[str, frozenset[str]] = ne["symbols"]
    for sym in dict.fromkeys((norm, norm.rsplit("-", 1)[0])):
        for kind, listed in symbols.items():
            if sym in listed:
                return kind
    return None


#: Said with every COSTS_UNKNOWN from the real-costs path:
#: zero and custom costs read no cost registry, so a run the registry cannot
#: cost runs once its costs are stated. The default is real costs, and the
#: refusal alone did not say so.
# backtest.assume() only RETURNS the choice: a script that called it and passed
# it nowhere (2026-11-25, a BITO run read this hint and did just that, twice)
# was still costed under real costs, so the hint names where it goes.
_COSTS_WAY_OUT = ("; zero or custom costs need no cost schedule: choose them in Settings, "
                  "Backtest, Costs, or in the script with a = backtest.assume(costs=\"zero\") "
                  "(or costs=\"custom\", custom_flat=..., custom_pct=...) passed as assume=a to "
                  "every backtest.fill(), exit_fill() and trade() call and to ui.backtest_block(); "
                  "calling backtest.assume() alone changes nothing. The backtest records the "
                  "choice on every trade")


def _says_the_way_out(fn: Callable[_P, _R]) -> Callable[_P, _R]:
    """A COSTS_UNKNOWN leaving `fn` carries _COSTS_WAY_OUT, once (costs()
    calls cost_for()). The same error, its code and traceback kept."""
    @functools.wraps(fn)
    def wrapped(*args: _P.args, **kwargs: _P.kwargs) -> _R:
        try:
            return fn(*args, **kwargs)
        except While25Error as e:
            if e.code == "COSTS_UNKNOWN" and _COSTS_WAY_OUT not in (e.message or ""):
                e.message = (e.message or "") + _COSTS_WAY_OUT
                e.args = (e.message,)
            raise
    return wrapped


@_says_the_way_out
def cost_for(key: CostKey, side: str, price: Figure, qty: Figure, *, product: str, on: date,
             multiplier: Figure | None) -> Costs:
    """What one fill costs: the statutory schedule for (country, segment,
    exchange) plus the broker's for (country, segment, broker), each at the
    rate set in force on `on` (the fill's exchange-local trade date). Either
    missing, or no statutory rate on `on`: COSTS_UNKNOWN. A test_only schedule
    serves only broker "test_broker". A symbol on the statutory schedule's
    non_equity list is costed from the schedules naming its class instead."""
    _side(side)
    if product not in _PRODUCTS:
        raise While25Error(f"product must be 'intraday' or 'delivery', not {product!r}", "BAD_PRODUCT")
    if isinstance(on, datetime) or not isinstance(on, date):
        raise While25Error(f"on must be a date (the exchange-local trade date), not {on!r}", "BAD_DATE")
    p = _positive(price, "price", "BAD_PRICE")
    q = _positive(qty, "qty", "BAD_QTY")
    if multiplier is None:
        raise While25Error("the venue states no multiplier; a turnover cannot be computed", "RULES_UNKNOWN")
    m = _positive(multiplier, "multiplier", "RULES_UNKNOWN")

    pool = [s for s in _schedules() if s["country"] == key.country and s["segment"] == key.segment]

    def usable(s: Mapping[str, Any]) -> Mapping[str, Any]:
        if s.get("test_only") and key.broker != "test_broker":
            raise While25Error(f"{s['schedule']} is test_only and serves only test_broker, not "
                               f"{key.broker!r}", "COSTS_UNKNOWN")
        return s

    def of(cls: str | None) -> list[Mapping[str, Any]]:
        return [s for s in pool if cls in (s.get("classes") or (None,))]

    stat = usable(_one([s for s in of(None) if s["broker"] is None
                        and key.exchange in (s.get("exchanges") or ())],
                       f"statutory {key.country} {key.segment} {key.exchange}"))
    cls = _class_of(stat, key)
    if cls is not None:
        # A listed non-equity is costed only from its class's own schedules.
        listed = (f"{key.symbol} is listed as {cls} on {key.exchange} ({stat['schedule']}, as of "
                  f"{stat['non_equity']['as_of']}): its charges are not equity charges")
        stats = [s for s in of(cls) if s["broker"] is None and key.exchange in (s.get("exchanges") or ())]
        if not stats:
            raise While25Error(f"{listed}, and no schedule for {cls} is in the registry",
                               "COSTS_UNKNOWN")
        stat = usable(_one(stats, f"statutory {key.country} {key.segment} {key.exchange} {cls}"))
        brks = [s for s in of(cls) if s["broker"] is not None and s["broker"] == key.broker]
        if not brks:
            raise While25Error(f"{listed}, and broker {key.broker!r} has no {cls} schedule (its "
                               f"published tariff states none)", "COSTS_UNKNOWN")
        brk = usable(_one(brks, f"broker {key.broker!r} {key.country} {key.segment} {cls}"))
    else:
        brk = usable(_one([s for s in of(None) if s["broker"] is not None and s["broker"] == key.broker],
                          f"broker {key.broker!r} {key.country} {key.segment}"))
    if stat["currency"] != brk["currency"]:
        raise While25Error(f"{stat['schedule']} is in {stat['currency']} and {brk['schedule']} in "
                           f"{brk['currency']}", "COSTS_UNKNOWN")
    with localcontext(_CTX):
        rs_s, _ = _rate_set(stat, on, may_backdate=False)
        rs_b, backdated = _rate_set(brk, on, may_backdate=True)
        lines = {**_charges(stat, rs_s, side, product, p, q, m), **_charges(brk, rs_b, side, product, p, q, m)}
        total = sum(lines.values(), Decimal(0))
    return Costs(
        lines=lines, total=total, currency=stat["currency"],
        schedule=f"{stat['schedule']}+{brk['schedule']}",
        rate_set=f"{rs_s['effective_from']}+{rs_b['effective_from']}", backdated=backdated,
        derivation={"key": asdict(key), "side": side, "price": p, "qty": q, "multiplier": m,
                    "product": product, "on": on.isoformat(),
                    "schedules": [stat["schedule"], brk["schedule"]],
                    "rate_sets": {stat["schedule"]: rs_s["effective_from"],
                                  brk["schedule"]: rs_b["effective_from"]},
                    "backdated": backdated})


#: The catalog's instrument type -> cost segment (registry/costs README
#: "Lookup"). Both spellings the engine uses: canonical ids (EQ/FUT/OPT/
#: CRYPTO) and the catalog's (EQUITY/FUTURE/OPTION). Anything else has no
#: segment and is refused, never costed as its nearest neighbour.
_SEGMENTS = {"EQ": "EQ", "EQUITY": "EQ", "FUT": "FUT", "FUTURE": "FUT",
             "OPT": "OPT", "OPTION": "OPT", "CRYPTO": "CRYPTO"}


def _broker(instrument: Instrument, broker: str | None) -> str:
    """The broker given, else the account's ("" when not stated)."""
    if broker is not None and (not isinstance(broker, str) or not broker):
        raise While25Error(f"broker must be a broker id or None (the account's), not {broker!r}",
                           "BAD_BROKER")
    return broker if broker is not None else instrument.broker_id


def _cost_key(instrument: Instrument, broker: str | None) -> CostKey:
    """The registry key, from what the engine states; never from the key."""
    brk = _broker(instrument, broker)
    missing = [name for name, v in (("exchange", instrument.exchange),
                                    ("instrument type", instrument.instrument_type),
                                    ("country", instrument.country_code),
                                    ("broker", brk)) if not v]
    if missing:
        raise While25Error(f"cannot cost {instrument.instrument_key or instrument.symbol}: "
                           f"While25 states no {', '.join(missing)}", "RULES_UNKNOWN")
    t = instrument.instrument_type
    # The US CRYPTO venue's catalog types its pairs as currency (README).
    seg = _SEGMENTS.get(t) or ("CRYPTO" if t == "CURRENCY" and instrument.exchange == "CRYPTO" else None)
    if seg is None:
        raise While25Error(f"no cost segment for a {t} on {instrument.exchange}", "COSTS_UNKNOWN")
    return CostKey(instrument.country_code, instrument.exchange, seg, brk, instrument.symbol)


@_says_the_way_out
def costs(instrument: Instrument, side: str, price: Figure, qty: Figure, *, product: str,
          on: date, broker: str | None = None) -> Costs:
    """cost_for() with the key read from the instrument and the account
    (broker None = the account's broker)."""
    return cost_for(_cost_key(instrument, broker), side, price, qty, product=product, on=on,
                    multiplier=instrument.multiplier)


# ---- trades -----------------------------------------------------------------------

def _in_order(entry: Fill, exit: Fill) -> None:
    """BAD_FILL unless the exit can follow the entry. An entry known only at
    its bar's end (limit, stop, close) allows no exit on a bar starting before
    that end, whatever its interval; only the very same bar is judged by the
    one-bar order: open before limit / stop before close (never a close, then
    anything)."""
    same_bar = exit.time == entry.time and exit.end == entry.end
    # trade() refuses a fill with no end before it asks this.
    if entry.how != "open" and exit.time < cast(int, entry.end) and not (same_bar and entry.how != "close"):
        raise While25Error(f"the {exit.how} exit at {exit.time} comes before the {entry.how} entry "
                           f"is known (its bar ends at {entry.end})", "BAD_FILL")
    if same_bar and _RANK.get(entry.how) == _RANK.get(exit.how) == 1:
        raise While25Error(f"a {entry.how} entry and a {exit.how} exit on one bar: the order of "
                           f"the high and low inside one bar is unknowable; use a finer interval",
                           "BAD_FILL")
    if exit.time == entry.time and _RANK.get(exit.how, -1) < _RANK.get(entry.how, 3):
        raise While25Error(f"on one bar a {exit.how} exit comes before a {entry.how} entry "
                           f"(open, then limit / stop, then close)", "BAD_FILL")


def _venue_qty(inst: Instrument, q: Decimal) -> None:
    """BAD_QTY for a quantity off the venue's stated step (lot, else
    increment) or under its stated minimum; a rule not stated is not judged."""
    step = inst.step
    with localcontext(_CTX):
        if step is not None and step.is_finite() and q % step != 0:
            raise While25Error(f"qty {q} is not a multiple of the venue's size step {step}", "BAD_QTY")
    if inst.min_qty is not None and q < inst.min_qty:
        raise While25Error(f"qty {q} is under the venue's minimum {inst.min_qty}", "BAD_QTY")


def _stated_costs(a: "Assumptions", instrument: Instrument, side: str, price: Decimal, q: Decimal,
                  m: Decimal, product: str, on: date) -> Costs:
    """One fill's zero or custom costs: no registry, no broker. Custom is
    flat + pct/100 x price x qty x multiplier, one line named `custom`."""
    if product not in _PRODUCTS:
        raise While25Error(f"product must be 'intraday' or 'delivery', not {product!r}", "BAD_PRODUCT")
    if not instrument.quote_currency:
        raise While25Error(f"the venue states no currency for {instrument.instrument_key}; its "
                           f"costs cannot be stated", "RULES_UNKNOWN")
    lines: dict[str, Decimal]
    if a.costs == "zero":
        name, lines = "zero", {}
    else:
        name = f"custom: {_plain(a.custom_flat)} per order + {_plain(a.custom_pct)}% of turnover"
        # Assumptions refuses custom costs without both figures.
        flat, pct = cast(Decimal, a.custom_flat), cast(Decimal, a.custom_pct)
        with localcontext(_CTX):
            lines = {"custom": flat + pct / 100 * price * q * m}
    with localcontext(_CTX):
        total = sum(lines.values(), Decimal(0))
    return Costs(lines=lines, total=total, currency=instrument.quote_currency, schedule=name,
                 rate_set="", derivation={"side": side, "price": price, "qty": q, "multiplier": m,
                                          "product": product, "on": on.isoformat(),
                                          "schedules": [name], "rate_sets": {}, "backdated": False})


def _trade(key: "CostKey | None", instrument: Instrument, side: str, qty: Figure, entry: Fill,
           exit: Fill, *, product: str, a: "Assumptions | None" = None,
           broker: "str | None" = None) -> dict[str, Any]:
    """trade()'s arithmetic on an explicit cost key (None: costs `a` states,
    recorded on `broker`); each side costed on its fill's exchange trading date.
    `a` None reads the run's defaults()."""
    a = _assumed(a)
    _side(side)
    out_side = "sell" if side == "buy" else "buy"
    mine = a.fingerprint()
    for f, want, what in ((entry, side, "entry"), (exit, out_side, "exit")):
        if not isinstance(f, Fill):
            raise While25Error(f"{what} must be a Fill, not {type(f).__name__}", "BAD_FILL")
        if f.assume != mine:
            raise While25Error(f"the {what} fill was built under different assumptions than the "
                               f"trade; make both fills and the trade under one", "BAD_FILL")
        if f.side != want:
            raise While25Error(f"a {side} trade's {what} is a {want} fill, not {f.side}", "BAD_FILL")
        if f.instrument_key != instrument.instrument_key:
            raise While25Error(f"the {what} fill is on {f.instrument_key!r}, not "
                               f"{instrument.instrument_key!r}", "BAD_FILL")
        if isinstance(f.end, bool) or not isinstance(f.end, int) or f.end <= f.time:
            raise While25Error(f"the {what} fill names no bar end after its time "
                               f"({f.end!r}); make it with fill()", "BAD_FILL")
    on_entry, on_exit = _trade_date(entry), _trade_date(exit)
    if exit.time < entry.time or on_exit < on_entry:
        raise While25Error("the exit is before the entry", "BAD_FILL")
    _in_order(entry, exit)
    if product == "intraday" and on_entry != on_exit:
        raise While25Error(f"an intraday trade closes on its own trading date: entry "
                           f"{on_entry.isoformat()}, exit {on_exit.isoformat()}; a position held "
                           f"overnight is product 'delivery'", "BAD_PRODUCT")
    q = _positive(qty, "qty", "BAD_QTY")
    _venue_qty(instrument, q)
    if instrument.multiplier is None:
        raise While25Error(f"the venue states no multiplier for {instrument.instrument_key}", "RULES_UNKNOWN")
    m = _positive(instrument.multiplier, "multiplier", "RULES_UNKNOWN")
    if key is None:
        c_in = _stated_costs(a, instrument, side, entry.price, q, m, product, on_entry)
        c_out = _stated_costs(a, instrument, out_side, exit.price, q, m, product, on_exit)
    else:
        c_in = cost_for(key, side, entry.price, q, product=product, on=on_entry, multiplier=m)
        c_out = cost_for(key, out_side, exit.price, q, product=product, on=on_exit, multiplier=m)
    with localcontext(_CTX):
        gross = (exit.price - entry.price) * q * m * (1 if side == "buy" else -1)
        pnl = gross - c_in.total - c_out.total
    return {
        "instrument": instrument.instrument_key, "side": side, "qty": q,
        "entry_time": entry.time, "exit_time": exit.time, "entry": entry.price, "exit": exit.price,
        "multiplier": m, "gross": gross, "costs_in": c_in, "costs_out": c_out, "pnl": pnl,
        "derivation": {
            "entry": asdict(entry), "exit": asdict(exit),
            "slippage": {"entry": entry.slippage, "exit": exit.slippage},
            "product": product, "broker": key.broker if key is not None else broker,
            "on": {"entry": on_entry.isoformat(), "exit": on_exit.isoformat()},
            "schedules": {"entry": c_in.derivation["schedules"], "exit": c_out.derivation["schedules"]},
            "rate_sets": {"entry": c_in.derivation["rate_sets"], "exit": c_out.derivation["rate_sets"]},
            "backdated": {"entry": c_in.backdated, "exit": c_out.backdated},
            "costs_mode": a.costs, "assume": a.as_dict(),
        },
    }


@_says_the_way_out
def trade(instrument: Instrument, side: str, qty: Figure, entry: Fill, exit: Fill, *,
          product: str, broker: str | None = None,
          assume: "Assumptions | None" = None) -> dict[str, Any]:
    """One round trip: gross = (exit - entry) x qty x multiplier (negated for
    a short), pnl = gross - both sides' costs.

    Refused (BAD_FILL) when the exit cannot follow the entry: on one bar an
    open comes first, a limit / stop inside, the close last; after a limit,
    stop or close entry no other bar starting before the entry bar's end may
    exit (any interval), and a close entry never exits on its own bar; a
    limit / stop entry and a limit / stop exit on one bar are refused (the
    order of its high and low is unknowable). COSTS_UNKNOWN also for an IN
    equity cost with no symbol or no non-equity list to check it against.
    BAD_PRODUCT: "intraday" with entry and exit on different trading dates.
    BAD_QTY: qty off the venue's stated step (lot, else increment) or under
    its stated minimum. A symbol the registry lists as a non-equity (ETF,
    SGB, G-sec, InvIT, REIT) is costed from its class's own statutory and
    broker schedules; COSTS_UNKNOWN when either is not in the registry.

    Costs follow `assume` (None: the run's defaults()): "real" as above;
    "zero" charges nothing and "custom" each fill flat + pct/100 x price x
    qty x multiplier (one line, `custom`), neither reading the registry nor
    needing a broker. Every other check stands; the venue's multiplier and
    currency are still required (RULES_UNKNOWN). BAD_FILL: a fill made under
    other assumptions than the trade's."""
    a = _assumed(assume)
    if a.costs == "real":
        return _trade(_cost_key(instrument, broker), instrument, side, qty, entry, exit,
                      product=product, a=a)
    return _trade(None, instrument, side, qty, entry, exit, product=product, a=a,
                  broker=_broker(instrument, broker) or None)


# ---- sessions ---------------------------------------------------------------------

@dataclass(frozen=True)
class Session:
    date: date
    bars: "list[dict[str, Any]]"
    regular: "list[dict[str, Any]] | None"   # the regular-session bars; None when a flag is unknown


def sessions(answer: Mapping[str, Any]) -> list[Session]:
    """A history_span() answer's bars grouped by exchange trading day, on the
    clock the answer names (calendar_tz) and by the same rule its
    missing_days uses: an intraday series by its own daily pauses (a CME
    evening bar is the next day's), round-the-clock by UTC day, daily bars by
    their date. No clock stated: CALENDAR_UNKNOWN, never UTC."""
    tz = answer.get("calendar_tz")
    if not tz:
        raise While25Error("the answer names no exchange clock (calendar_tz); its bars cannot be "
                           "put on trading days", "CALENDAR_UNKNOWN")
    try:
        ZoneInfo(tz)
    except Exception:            # noqa: BLE001 — an unknown name or no tz database
        raise While25Error(f"unknown exchange clock {tz!r}", "CALENDAR_UNKNOWN") from None
    interval = answer.get("interval")
    if interval not in _days.DAILY and interval not in _days.STEP_MS:
        raise While25Error(f"unknown interval {interval!r}", "UNKNOWN_INTERVAL")
    bars = [dict(b) for b in answer.get("bars") or ()]
    for b in bars:
        t = b.get("time")
        if isinstance(t, bool) or not isinstance(t, numbers.Integral):
            raise While25Error(f"bar time must be integer epoch ms, not {t!r}", "BAD_BAR")
    bars.sort(key=lambda b: b["time"])
    times = [int(b["time"]) for b in bars]
    days = _days.trading_dates(times, interval, answer.get("calendar") == "24/7", tz)
    grouped: dict[date, list[dict[str, Any]]] = {}
    for d, b in zip(days, bars):
        grouped.setdefault(d, []).append(b)
    return [Session(date=d, bars=bs,
                    regular=None if any(b.get("regular") is None for b in bs)
                    else [b for b in bs if b["regular"]])
            for d, bs in sorted(grouped.items())]


# What a backtest assumes (defined in while25.assume, which needs Slippage).
from .assume import Assumptions, _plain, assume, defaults  # noqa: E402,F401
