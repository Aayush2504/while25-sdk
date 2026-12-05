"""What a backtest assumes: costs, slippage, fills, same-bar order, risk-free
rate, capital, and where each came from.

The parent snapshots the user's defaults (BacktestDefaults on run / eval /
start) when the run arrives; a script reads that snapshot with
backtest.defaults() and layers its own choices with backtest.assume(). Every
value carries its source: `built-in`, `your default` or `this backtest`. A
script can never produce `your default`: only the parent's snapshot does.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field, replace
from decimal import Decimal
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any, cast

from . import _runtime
from .backtest import Slippage
from .errors import While25Error
from .instruments import _as_decimal

BUILT_IN, YOURS, THIS = "built-in", "your default", "this backtest"
SOURCES = (BUILT_IN, YOURS, THIS)
#: The assumptions that carry a source (custom_flat / custom_pct ride costs').
NAMES = ("costs", "slippage", "fills", "same_bar", "risk_free", "capital")
FIELDS = ("costs", "custom_flat", "custom_pct", "slippage", "fills", "same_bar",
          "risk_free", "capital")
_OVERRIDABLE = FIELDS[:-1]       # capital is backtest_block(capital=)
_CHOICES = {"costs": ("real", "zero", "custom"), "fills": ("touch", "through"),
            "same_bar": ("stop_first", "target_first")}
_PLAIN = re.compile(r"[0-9]+(\.[0-9]+)?")


def _bad(p: str, name: str, value: object, why: str) -> While25Error:
    return While25Error(f"{p} {name} {value!r} {why}", "BAD_INPUT")


def _plain(d: Decimal | None) -> str | None:
    # Normalized: one value, one spelling ("6.50" and "6.5" fingerprint alike);
    # "f" keeps it plain (100 is "100", never "1E+2").
    return None if d is None else format(d.normalize(), "f")


def _slip(s: Slippage) -> str:
    return "none" if s.kind == "none" else f"{s.kind}:{_plain(s.n)}"


@dataclass(frozen=True)
class Assumptions:
    costs: str = "real"
    custom_flat: "Decimal | None" = None
    custom_pct: "Decimal | None" = None
    slippage: Slippage = Slippage()
    fills: str = "touch"
    same_bar: str = "stop_first"
    risk_free: Decimal = Decimal(0)        # percent per year
    capital: "Decimal | None" = None
    sources: Mapping[str, str] = field(
        default_factory=lambda: MappingProxyType(dict.fromkeys(NAMES, BUILT_IN)))

    def __post_init__(self) -> None:
        """A hand-built (or replace()d) one is held to from_defaults' rules:
        BAD_INPUT naming the field, never a figure made under it."""
        p = "backtest.Assumptions"
        for name, choices in _CHOICES.items():
            if getattr(self, name) not in choices:
                raise _bad(p, name, getattr(self, name), f"is not one of {', '.join(choices)}")
        if not isinstance(self.slippage, Slippage):
            raise _bad(p, "slippage", self.slippage, "must be a backtest.Slippage")
        for name, optional, positive, hi in (("custom_flat", True, False, None),
                                              ("custom_pct", True, False, None),
                                              ("risk_free", False, False, 100),
                                              ("capital", True, True, None)):
            x = getattr(self, name)
            if x is None and optional:
                continue
            if (not isinstance(x, Decimal) or not x.is_finite() or x < 0
                    or (positive and x == 0) or (hi is not None and x > hi)):
                limit = ("above 0" if positive else "0 or more") + (f", {hi} or less" if hi else "")
                raise _bad(p, name, x, f"must be a finite Decimal {limit}")
        figures = (self.custom_flat, self.custom_pct)
        if self.costs == "custom" and None in figures:
            raise _bad(p, "costs", self.costs, "needs both custom_flat and custom_pct")
        if self.costs != "custom" and figures != (None, None):
            n = "custom_flat" if self.custom_flat is not None else "custom_pct"
            raise _bad(p, n, getattr(self, n), f"applies only when costs is custom, not {self.costs!r}")
        src = self.sources
        if (not isinstance(src, Mapping) or set(src) != set(NAMES)
                or any(v not in SOURCES for v in src.values())):
            raise _bad(p, "sources", src, f"must give each of {', '.join(NAMES)} "
                       f"one of {', '.join(SOURCES)}")

    def as_dict(self) -> dict[str, Any]:
        """Wire strings: plain decimals (no exponent), None when unset."""
        return {"costs": self.costs, "custom_flat": _plain(self.custom_flat),
                "custom_pct": _plain(self.custom_pct), "slippage": _slip(self.slippage),
                "fills": self.fills, "same_bar": self.same_bar,
                "risk_free": _plain(self.risk_free), "capital": _plain(self.capital),
                "sources": dict(self.sources)}

    def fingerprint(self) -> str:
        """Values AND sources, as stable JSON."""
        return json.dumps(self.as_dict(), sort_keys=True, separators=(",", ":"))


_BUILT_INS = Assumptions()


def _num(p: str, name: str, x: object, wire: bool, *, positive: bool = False,
         hi: int | None = None) -> Decimal:
    if wire:
        if not isinstance(x, str) or not _PLAIN.fullmatch(x):
            raise _bad(p, name, x, "is not a plain decimal (digits, an optional point)")
        d = Decimal(x)
    else:
        try:
            d = _as_decimal(x, name)
        except (ValueError, TypeError):
            raise _bad(p, name, x, "is not a number") from None
        if not d.is_finite():
            raise _bad(p, name, x, "must be finite")
    if d < 0 or (positive and d == 0):
        raise _bad(p, name, x, "must be above 0" if positive else "must be 0 or more")
    if hi is not None and d > hi:
        raise _bad(p, name, x, f"must be {hi} or less")
    return d.copy_abs()          # -0 reads 0


def _slippage(p: str, x: object, wire: bool) -> Slippage:
    if not wire:
        if not isinstance(x, Slippage):
            raise _bad(p, "slippage", x, "must be a backtest.Slippage "
                       "(Slippage.none(), Slippage.bps(n) or Slippage.ticks(n))")
        return x
    kind, _, n = x.partition(":") if isinstance(x, str) else ("", "", "")
    if x != "none" and not (kind in ("bps", "ticks") and _PLAIN.fullmatch(n)):
        raise _bad(p, "slippage", x, "is not none, bps:<n> or ticks:<n>")
    try:
        return Slippage.parse(cast(str, x))     # the check above refused a non-str
    except While25Error as exc:
        raise _bad(p, "slippage", x, exc.message) from None


def _values(get: Callable[[str], Any], p: str, wire: bool) -> dict[str, Any]:
    """The fields `get` names (None = absent), each validated."""
    out: dict[str, Any] = {}
    for name in FIELDS:
        x = get(name)
        if x is None:
            continue
        if name in _CHOICES:
            if not isinstance(x, str) or x not in _CHOICES[name]:
                raise _bad(p, name, x, f"is not one of {', '.join(_CHOICES[name])}")
            out[name] = x
        elif name == "slippage":
            out[name] = _slippage(p, x, wire)
        else:
            out[name] = _num(p, name, x, wire, positive=name == "capital",
                             hi=100 if name == "risk_free" else None)
    return out


def _layer(base: Assumptions, vals: dict[str, Any], source: str, p: str, *,
           stray_ok: bool) -> Assumptions:
    costs = vals.get("costs", base.costs)
    figures = {"custom_flat", "custom_pct"} & vals.keys()
    if costs == "custom":
        flat = vals.get("custom_flat", base.custom_flat)
        pct = vals.get("custom_pct", base.custom_pct)
        if flat is None or pct is None:
            raise _bad(p, "costs", costs, "needs both custom_flat and custom_pct")
    else:
        if figures and not stray_ok:
            n = sorted(figures)[0]
            raise _bad(p, n, vals[n], f"applies only when costs is custom, not {costs!r}")
        flat = pct = None        # remembered figures that do not apply
    sources = dict(base.sources)
    for name in NAMES:
        if name in vals or (name == "costs" and costs == "custom" and figures):
            sources[name] = source
    return Assumptions(
        costs=costs, custom_flat=flat, custom_pct=pct,
        slippage=vals.get("slippage", base.slippage), fills=vals.get("fills", base.fills),
        same_bar=vals.get("same_bar", base.same_bar),
        risk_free=vals.get("risk_free", base.risk_free),
        capital=vals.get("capital", base.capital), sources=MappingProxyType(sources))


def from_defaults(msg: Any) -> Assumptions:
    """The user's BacktestDefaults (proto or dict of wire strings) as a
    snapshot: set fields `your default`, the rest `built-in`. None or absent
    reads all built-in. Malformed: BAD_INPUT naming the field."""
    p = "backtest default"
    if msg is None:
        return Assumptions()
    get: Callable[[str], Any]
    if isinstance(msg, Mapping):
        if extra := sorted(set(msg) - set(FIELDS)):
            raise _bad(p, extra[0], msg[extra[0]], f"is not one of {', '.join(FIELDS)}")
        get = cast("Callable[[str], Any]", msg.get)
    else:
        def _field(n: str) -> Any:
            return getattr(msg, n) if msg.HasField(n) else None
        get = _field
    return _layer(_BUILT_INS, _values(get, p, wire=True), YOURS, p, stray_ok=True)


def from_dict(d: object) -> Assumptions:
    """as_dict()'s inverse, validated like from_defaults, keeping the recorded
    sources. What the parent rebuilds from a trade's record."""
    p = "recorded assumptions"
    if not isinstance(d, Mapping):
        raise While25Error(f"{p} must be a mapping, not {type(d).__name__}", "BAD_INPUT")
    if extra := sorted(set(d) - set(FIELDS) - {"sources"}):
        raise _bad(p, extra[0], d[extra[0]], f"is not one of {', '.join(FIELDS)}")
    src = d.get("sources")
    if (not isinstance(src, Mapping) or set(src) != set(NAMES)
            or any(v not in SOURCES for v in src.values())):
        raise _bad(p, "sources", src, f"must give each of {', '.join(NAMES)} "
                   f"one of {', '.join(SOURCES)}")
    a = _layer(_BUILT_INS, _values(d.get, p, wire=True), YOURS, p, stray_ok=False)
    for name in NAMES:
        if src[name] == BUILT_IN and getattr(a, name) != getattr(_BUILT_INS, name):
            raise _bad(p, name, d.get(name), "is not the built-in value its source claims")
    return replace(a, sources=MappingProxyType(dict(src)))


# ---- the script's read-only copy ---------------------------------------------

_cache: tuple[Any, Assumptions | None] = (None, None)     # (ctx, Assumptions): one fetch per running module
_lock = threading.Lock()


def defaults() -> Assumptions:
    """The run's snapshot of the user's defaults, asked of the parent once and
    kept. With no parent link (the parent itself, a plain import) all built-in."""
    global _cache
    try:
        ctx = _runtime.current()
    except RuntimeError:
        return Assumptions()
    call = getattr(ctx, "_call", None)
    if call is None:
        return Assumptions()
    with _lock:
        if _cache[0] is not ctx:
            reply = call("backtest_defaults", {})
            _cache = (ctx, from_dict(reply.get("assumptions")))
        return cast(Assumptions, _cache[1])     # set above for this ctx


def assume(**overrides: Any) -> Assumptions:
    """defaults() with this backtest's own choices on top; each overridden
    assumption reads `this backtest`. Keys: costs, custom_flat, custom_pct,
    slippage (a Slippage), fills, same_bar, risk_free. Capital is
    backtest_block(capital=)."""
    p = "backtest.assume"
    for k, v in overrides.items():
        if k not in _OVERRIDABLE:
            raise _bad(p, k, v, f"is not an assumption ({', '.join(_OVERRIDABLE)}; "
                       f"capital is backtest_block(capital=))")
        if v is None:
            raise _bad(p, k, v, "must be a value; leave it out to keep the default")
    return _layer(defaults(), _values(overrides.get, p, wire=False), THIS, p, stray_ok=False)
