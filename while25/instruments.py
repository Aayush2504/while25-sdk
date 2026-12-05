"""One instrument's size and price rules (while25.data.instrument).

Mirrors the engine's venue rules: the same catalog
row, the same two checks (check_size / check_price), so a script can size an
order it already knows the engine will accept instead of discovering the rule
from a rejection. `check()` here is a LOCAL, ADVISORY re-implementation of
that C++ — the ENGINE re-checks every order regardless, and its verdict is the
one that counts; this exists so an author sizing a strategy does not need a
live round trip (and a rejection) to find a lot size.
"""
from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN
from typing import NamedTuple, cast

from ._figures import _canon
from .money import Money

#: A price ladder as Instrument._ladder() reads it: ((from_price, increment),
#: ...), lowest first, the first row's from_price None.
_Row = tuple["Decimal | None", Decimal]
_Ladder = tuple[_Row, ...]


def _as_decimal(x: object, what: str = "price") -> Decimal:
    """A price as an exact Decimal, for snapping — the ONE place a noisy float
    is welcome. A float is read by its shortest round-trip form: the tape's
    100.05 (stored as 100.0499999999999971) reads back as 100.05, and a
    computed 99.94999999999999 reads as exactly that, to be put on the tick
    next. Nothing is rounded here; snap() does the rounding, on the venue's
    tick, out loud. The shortest form comes from float.__repr__, not repr():
    NumPy 2 prints a float64 (a float, and what pandas hands a script) as
    "np.float64(100.05)", which is no decimal at all."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, bool):
        raise ValueError(f"{what} must be a number, not {x!r}")
    if isinstance(x, numbers.Integral):
        # An int, or a NumPy integer (not an int subclass, but Integral).
        return Decimal(int(x))
    if isinstance(x, float):
        if not math.isfinite(x):
            raise ValueError(f"{what} must be a finite number, not {x!r}")
        return Decimal(float.__repr__(x))
    if isinstance(x, str):
        try:
            return Decimal(x.strip())
        except InvalidOperation:
            raise ValueError(f"{what} is not a valid decimal: {x!r}") from None
    raise ValueError(f"{what} must be a Decimal, int, float or str, not {type(x).__name__}")


class PriceStep(NamedTuple):
    """One step of a price ladder: from `from_price`
    up to the next step's, prices move in steps of `increment`. Both exact
    Decimals, as the wire states them."""
    from_price: Decimal
    increment: Decimal


@dataclass(frozen=True)
class Instrument:
    """The venue's own statement of one instrument's rules. Every figure is
    Decimal | None — absent means the venue stated no rule, not zero — and
    price_steps is () when it states no ladder."""
    instrument_key: str
    symbol: str
    size_increment: "Decimal | None"
    min_qty: "Decimal | None"
    max_qty: "Decimal | None"
    lot_multiple: "Decimal | None"
    price_increment: "Decimal | None"
    sub_band_price_increment: "Decimal | None"
    price_band_floor: "Decimal | None"
    multiplier: "Decimal | None"
    min_notional: "Money | None"
    quote_currency: str
    settlement_currency: str
    tradeable: bool
    untradeable_reason: str
    # The first rule the venue did not state ("size_increment", "min_qty",
    # "lot_multiple", "price_increment", "multiplier", "currency"), or ""
    # when every rule is on file. A gap does NOT make the row untradeable:
    # an order goes to the venue as typed, and the engine's
    # reply names what it could not verify. notice() says the same locally.
    rules_gap: str = ""
    # What the engine's catalog and profile state about where it trades, ""
    # where they state nothing (never guessed from the key): the exchange code
    # ("NSE", "NFO", "NASDAQ", ...), the catalog's type ("EQ", "FUT", "OPT",
    # "CRYPTO", ...), the market's country ("IN", "US", ...) and the
    # execution broker's id. A cost lookup needs all four.
    exchange: str = ""
    instrument_type: str = ""
    country_code: str = ""
    broker_id: str = ""
    # The tick by price where it changes with the price (IBKR's price rule for
    # the contract), lowest first: each step's increment applies from its
    # from_price up to the next step's. Non-empty, it governs every price in
    # place of price_increment and the band, as the engine reads it; () = the venue states none, and those govern.
    price_steps: "tuple[PriceStep, ...]" = ()
    # The venue's minimum order size and value apply to BUY orders only
    # (Alpaca, 2026-11-08: "Sell orders do not have this validation, so you
    # can close any open position"): a sell below them goes to the venue, and
    # check(side="SELL") spares it. False = the minimum applies both ways.
    minimum_buys_only: bool = False
    # The venue states its least order value (min_notional) for an order sized
    # by amount only (Coinbase's quote_min_size, 2026-11-08: stated for the
    # quote asset alone): an order sized in units below it is sent, for the
    # venue to answer. check() does not hold a quantity to min_notional where
    # this is True, and notice() names it.
    min_notional_amount_orders_only: bool = False

    @property
    def step(self) -> "Decimal | None":
        """The size an order's quantity must sit on: the lot, else the plain
        increment, exactly as the engine computes it."""
        if self.lot_multiple is not None and self.lot_multiple > 0:
            return self.lot_multiple
        if self.size_increment is not None and self.size_increment > 0:
            return self.size_increment
        return None

    def tick_for(self, price: Decimal | float | str) -> Decimal | None:
        """The tick that governs THIS price. On a ladder (price_steps): the
        increment of the last step whose from_price is at or below the price,
        the lowest step's for a price below them all. Else band-aware: below
        price_band_floor the finer sub_band_price_increment applies, when the
        venue states both. Absent when the venue states no tick at all."""
        return self._tick_at(Decimal(_canon(price, "price")))

    def _tick_at(self, p: Decimal) -> "Decimal | None":
        # THE tick-for-price rule, the engine's own: every
        # price rule here reads its tick through this, or, walking a ladder's
        # grid, picks its step with the same _step_at.
        if self.price_steps:
            ladder = self._ladder()
            return None if ladder is None else ladder[_step_at(ladder, p)][1]
        # A tick of 0 or below is no tick, as the engine's catalog reads it
        # (it keeps only positive ones, so only a hand-built row can carry
        # one): a finer band tick that is not positive is no band, and a main
        # tick that is not positive is no grid at all. Never a "tick" that
        # notice() would call stated while check() and snap() skip it.
        # NaN and the infinities are not positive figures either: the wire
        # text "NaN" decodes, and comparing it raised out of every caller.
        sub = self.sub_band_price_increment
        if (self.price_band_floor is not None and sub is not None
                and sub.is_finite() and sub > 0 and p < self.price_band_floor):
            return sub
        tick = self.price_increment
        return tick if tick is not None and tick.is_finite() and tick > 0 else None

    def _ladder(self) -> _Ladder | None:
        """price_steps as the rows a ladder is read by: ((from_price,
        increment), ...), each from_price above the last and the first one
        None — that row also governs every price below the second's — with no
        two neighbours on one increment. Read as the engine reads
        its steps: lowest first (its catalog sorts them; a
        hand-built row is sorted here), a from_price stated twice governed by
        the later step.
        None when any step is no step: a from_price or an increment that is
        not a finite Decimal, or an increment not above 0. The engine never
        sends one (its catalog keeps a venue's ladder whole or not at all),
        so only a hand-built row or a garbled wire carries one, and a ladder
        that cannot be read is no rule to judge by: no tick at any price,
        never price_increment standing in for the steps the venue stated."""
        steps: list[tuple[Decimal, Decimal]] = []
        for start, inc in self.price_steps:
            if not (isinstance(start, Decimal) and isinstance(inc, Decimal)
                    and start.is_finite() and inc.is_finite() and inc > 0):
                return None
            steps.append((start, inc))
        steps.sort(key=lambda s: s[0])      # stable: a later twin stays later
        rows: list[_Row] = [(None, steps[0][1])]
        for start, inc in steps:
            if rows[-1][0] == start:        # stated twice: the later one governs
                rows.pop()
            if rows[-1][1] != inc:
                rows.append((start, inc))
        return tuple(rows)

    # ---- exactness at the point of use ---------------------------------------
    # Tape prices reach a script as floats and stay floats (indicators want
    # them so, and converting every field of every tick would pay for maths
    # done in a few lines). These three are those lines: they turn a float
    # into the exact tick-grid Decimal ONCE, where a price becomes a decision
    # or an order, so "two ticks below" and "how many ticks apart" are exact.

    def snap(self, price: Decimal | float | str, *, mode: str = "nearest") -> Decimal | None:
        """The tick-grid price for `price` (a float from the feed, a str, an
        int or a Decimal), exact. `mode`: "nearest" (half to even — the
        engine's own rounding), "down" (a buyer's limit), "up" (a seller's).
        On a ladder (price_steps) the grid is every price on the tick that
        governs it, so a price just under a step edge may snap onto the edge.
        None when the venue states no tick for this price: there is no grid
        to snap to. Raises ValueError for a non-finite or unreadable price."""
        p = _as_decimal(price)
        if self.price_steps:
            return self._snap_on_ladder(p, mode)
        tick = self._tick_at(p)
        if tick is None or tick <= 0:
            return None
        steps = p / tick
        if mode == "nearest":
            n = steps.to_integral_value(rounding=ROUND_HALF_EVEN)
        elif mode == "down":
            n = steps.to_integral_value(rounding=ROUND_FLOOR)
        elif mode == "up":
            n = steps.to_integral_value(rounding=ROUND_CEILING)
        else:
            raise ValueError(f"snap mode {mode!r}: use 'nearest', 'down' or 'up'")
        return (n * tick).quantize(tick)

    def _snap_on_ladder(self, p: Decimal, mode: str) -> "Decimal | None":
        # p's two neighbours on the grid, found step by step (an edge need not
        # sit on either step's grid): "down" is the highest grid price at or
        # below p, "up" the lowest at or above it. Where each edge sits on
        # both steps' grids, that is the price the tick at p snaps to, the
        # half-to-even tie included.
        ladder = self._ladder()
        if ladder is None:
            return None
        if mode not in ("nearest", "down", "up"):
            raise ValueError(f"snap mode {mode!r}: use 'nearest', 'down' or 'up'")
        if not p.is_finite():
            raise ValueError(f"price must be a finite number, not {p!r}")
        i = _step_at(ladder, p)
        below = _grid_down(ladder, i, p, False) if mode != "up" else None
        above = _grid_up(ladder, i, p, False) if mode != "down" else None
        if below is None or above is None:
            # One side is asked for, so one is there.
            row, out = cast("tuple[int, Decimal]", below or above)
        elif p - below[1] != above[1] - p:
            row, out = below if p - below[1] < above[1] - p else above
        else:
            # Halfway: the side half to even on the tick at p takes.
            tick = ladder[i][1]
            half = (p / tick).to_integral_value(rounding=ROUND_HALF_EVEN) * tick
            row, out = below if half < p else above
        return out.quantize(ladder[row][1])

    def offset(self, price: Decimal | float | str, ticks: int) -> Decimal | None:
        """`ticks` ticks above (positive) or below (negative) `price`, exact,
        from the snapped price. None when the venue states no tick.
        On a ladder (price_steps) a tick is one step along the venue's grid —
        the prices that sit on the tick governing them — so the move changes
        increment AT a step edge: on a 0 -> 0.05 / 3 -> 0.10 ladder
        offset(2.95, 2) is 3.10 (2.95, 3.00, 3.10) and offset(3.10, -2) is
        2.95, never the 2.90 a 0.10 step down from 3.00 would reach. Without
        one, the move is ticks x the tick AT `price`; a move that crosses a
        band floor is the caller's to re-snap if it cares.
        `ticks` must be a whole number (an int, or a NumPy integer): 2.7 ticks
        is no move a venue can make, so it raises ValueError rather than
        quietly moving 2."""
        # bool is an int subclass; refused first, as _canon refuses it.
        if isinstance(ticks, bool) or not isinstance(ticks, numbers.Integral):
            raise ValueError(f"ticks must be a whole number of ticks, not {ticks!r}")
        base = self.snap(price)
        if base is None:
            return None
        # base was snapped, so the ladder reads and the tick is stated.
        if self.price_steps:
            ladder = cast(_Ladder, self._ladder())
            row, out = _walk(ladder, base, int(ticks))
            return out.quantize(ladder[row][1])
        tick = cast(Decimal, self._tick_at(base))
        return (base + tick * int(ticks)).quantize(tick)

    def ticks_between(self, a: Decimal | float | str,
                      b: Decimal | float | str) -> int | None:
        """Whole ticks from `a` to `b` (negative when b is below a), exact,
        between the snapped prices. On a ladder (price_steps) they are counted
        along the grid as offset() walks it: 2.95 to 3.10 on a 0 -> 0.05 /
        3 -> 0.10 ladder is 2. None when the venue states no tick, or, without
        a ladder, when the two prices are governed by different ticks (across
        a band floor): that distance is not one number of one tick."""
        pa = self.snap(a)
        pb = self.snap(b)
        if pa is None or pb is None:
            return None
        # Both were snapped, so the ladder reads and each tick is stated.
        if self.price_steps:
            ladder = cast(_Ladder, self._ladder())
            return _count(ladder, pa, pb) if pa <= pb else -_count(ladder, pb, pa)
        ta = self._tick_at(pa)
        tb = self._tick_at(pb)
        if ta != tb:
            return None
        return int((pb - pa) / cast(Decimal, ta))

    def notice(self, *, quantity: Decimal | float | str | None = None,
               price: Decimal | float | str | None = None) -> str | None:
        """What the engine will NOT be able to verify about this order, in
        the engine's own words, or None when every rule the
        order touches is on file. EVERY gap is named, size first and then
        price, joined the way the engine's size check joins them: naming
        only the first would hide a later one. An order with a notice is
        still sent, as typed, for the venue to judge; the engine's placement
        reply carries the same notice. Named here so a script can log it
        before sending.
        """
        key = self.instrument_key or self.symbol
        gaps: list[str] = []
        if quantity is not None:
            if self.step is None:
                gaps.append(f"the venue states no size step for {key}; the "
                            f"quantity is sent as typed for the venue to judge.")
            elif self.min_qty is None:
                gaps.append(f"the venue states no minimum size for {key}; the "
                            f"quantity is sent as typed for the venue to judge.")
            # A floor in another currency than the order's value: check()
            # does not compare it (no FX conversion), so it is the venue's.
            # Needs a price, as check() does, to be an order value at all.
            if (price is not None and self.min_notional is not None
                    and self.min_notional.currency != self.quote_currency):
                gaps.append(
                    f"the venue's minimum order value is stated in "
                    f"{self.min_notional.currency} and the order value in "
                    f"{self.quote_currency or 'an unknown currency'}; the "
                    f"floor is the venue's to judge.")
            # A least value the venue states for orders by amount only: a
            # quantity below it is the venue's to judge, as check() leaves it.
            if (price is not None and self.min_notional is not None
                    and self.min_notional_amount_orders_only
                    and self.min_notional.currency == self.quote_currency):
                q = Decimal(_canon(quantity, "quantity"))
                p = Decimal(_canon(price, "price"))
                mult = self.multiplier if self.multiplier is not None else Decimal(1)
                if q * p * mult < self.min_notional.value:
                    gaps.append(
                        f"the venue states its least order value "
                        f"{self.min_notional.value} {self.min_notional.currency} "
                        f"for an order sized by amount; whether it holds an order "
                        f"of {q * p * mult} {self.quote_currency} sized in units is "
                        f"the venue's to judge.")
        if price is not None:
            p = Decimal(_canon(price, "price"))
            if self._tick_at(p) is None:
                gaps.append(f"the venue states no tick for {key}; the price is "
                            f"sent as typed for the venue to judge.")
        return " ".join(gaps) if gaps else None

    def check(self, *, quantity: Decimal | float | str | None = None,
              price: Decimal | float | str | None = None,
              side: str | None = None) -> str | None:
        """A local pre-check, mirroring check_size / check_price. Returns a
        refusal message, or None when the order would pass every rule this
        can judge. ADVISORY ONLY — the engine re-checks and its answer is
        authoritative; this exists so a script can size an order without a
        round trip and a rejection first.

        Only a rule the venue STATED is judged: a size step
        or minimum the venue does not publish refuses nothing, and neither
        does a min_notional stated in another currency than the order's
        value (no FX conversion) — the order is sent as typed for the venue
        to judge, and notice() names the gap.
        Checked, in order, when `quantity` is given: positive; on-step, when
        the venue states a step; at or above the minimum, when it states
        one; at or below the maximum, when it states one; at or above
        min_notional, when the venue states one in the order's own currency
        AND a `price` is also given (min_notional needs a price to turn a
        quantity into a value), unless the venue states that value for
        orders by amount only (min_notional_amount_orders_only, Coinbase's
        quote_min_size): a quantity is then not held to it, goes to the
        venue, and notice() names it. Where the venue states its minimum for buys
        only (minimum_buys_only, Alpaca), `side="SELL"` is spared the minimum
        size and value: such a sell goes to the venue, which answers. An
        order sized by `amount=` is not checked here: the venue sizes it.
        Checked, when `price` is given: on the tick that governs it
        (tick_for: the ladder's step, else the band's), when the venue
        states one.
        """
        q = Decimal(_canon(quantity, "quantity")) if quantity is not None else None
        p = Decimal(_canon(price, "price")) if price is not None else None
        # A minimum the venue states for buys only is not judged on a sell.
        minimum_judged = not (self.minimum_buys_only
                              and str(side or "").upper() == "SELL")

        if q is not None:
            step = self.step
            if q <= 0:
                return f"quantity {q} is not positive"
            if step is not None and q % step != 0:
                return f"quantity {q} is not a multiple of lot size {step}"
            if minimum_judged and self.min_qty is not None and q < self.min_qty:
                return f"quantity {q} is below the venue minimum {self.min_qty}"
            if self.max_qty is not None and q > self.max_qty:
                return f"quantity {q} is above the venue maximum {self.max_qty}"
            # A floor in another currency is not compared and never
            # converted: the engine's size check passes the order
            # unverified and the venue judges it; notice() names it.
            if (minimum_judged and self.min_notional is not None and p is not None
                    and not self.min_notional_amount_orders_only
                    and self.min_notional.currency == self.quote_currency):
                mult = self.multiplier if self.multiplier is not None else Decimal(1)
                notional_value = q * p * mult
                if notional_value < self.min_notional.value:
                    return (
                        f"order value {notional_value} {self.quote_currency} "
                        f"is below the venue minimum {self.min_notional.value} "
                        f"{self.min_notional.currency}")

        if p is not None:
            tick = self.tick_for(p)
            if tick is not None and tick > 0 and p % tick != 0:
                return f"price {p} is not a multiple of tick size {tick}"

        return None


# ---- a ladder's grid ------------------------------------------------------------
# The rows are Instrument._ladder()'s: ((from_price, increment), ...), the
# first from_price None. The grid is every price that sits on the increment
# of the row it falls in. A row is crossed in one step wherever it can be, so
# even a move of 10**20 ticks costs one pass over the rows, never 10**20.

def _step_at(ladder: _Ladder, p: Decimal) -> int:
    """The row that governs price `p`: the last whose from_price is at or
    below it, the first for every price below the second's, as the engine
    reads the ladder, row for row."""
    at = 0
    for i in range(1, len(ladder)):
        if p < cast(Decimal, ladder[i][0]):     # only the first row's is None
            break
        at = i
    return at


def _grid_down(ladder: _Ladder, i: int, x: Decimal, strict: bool) -> tuple[int, Decimal]:
    """(row, price): the highest grid price at or below `x` (below it, when
    `strict`), looking from row i down. A row holding no multiple of its
    increment between its from_price and `x` is passed for the row under it."""
    while True:
        start, inc = ladder[i]
        q = x / inc
        n = (q.to_integral_value(rounding=ROUND_CEILING) - 1 if strict
             else q.to_integral_value(rounding=ROUND_FLOOR))
        if start is None or n * inc >= start:
            return i, n * inc
        i, x, strict = i - 1, start, True


def _grid_up(ladder: _Ladder, i: int, x: Decimal, strict: bool) -> tuple[int, Decimal]:
    """(row, price): the lowest grid price at or above `x` (above it, when
    `strict`), looking from row i up. A row holding no multiple of its
    increment between `x` and the next row's from_price is passed for that
    next row."""
    while True:
        inc = ladder[i][1]
        q = x / inc
        n = (q.to_integral_value(rounding=ROUND_FLOOR) + 1 if strict
             else q.to_integral_value(rounding=ROUND_CEILING))
        end = ladder[i + 1][0] if i + 1 < len(ladder) else None
        if end is None or n * inc < end:
            return i, n * inc
        i, x, strict = i + 1, end, False


def _walk(ladder: _Ladder, p: Decimal, n: int) -> tuple[int, Decimal]:
    """(row, price): grid price `p` moved `n` grid prices, up for n > 0."""
    i = _step_at(ladder, p)
    while n > 0:
        inc = ladder[i][1]
        end = ladder[i + 1][0] if i + 1 < len(ladder) else None
        if end is None:
            return i, p + inc * n
        # The grid prices left in this row above p: multiples of inc below end.
        room = int(((end - p) / inc).to_integral_value(rounding=ROUND_CEILING)) - 1
        if n <= room:
            return i, p + inc * n
        i, p = _grid_up(ladder, i, p + inc * room, True)
        n -= room + 1
    while n < 0:
        start, inc = ladder[i]
        if start is None:
            return i, p + inc * n
        # The grid prices left in this row below p: multiples of inc from start.
        room = int(((p - start) / inc).to_integral_value(rounding=ROUND_FLOOR))
        if -n <= room:
            return i, p + inc * n
        i, p = _grid_down(ladder, i, p - inc * room, True)
        n += room + 1
    return i, p


def _count(ladder: _Ladder, a: Decimal, b: Decimal) -> int:
    """How many grid prices from grid price `a` up to grid price `b` (a <= b):
    _walk read backwards."""
    i, n = _step_at(ladder, a), 0
    while True:
        inc = ladder[i][1]
        end = ladder[i + 1][0] if i + 1 < len(ladder) else None
        if end is None or b < end:
            return n + int((b - a) / inc)
        room = int(((end - a) / inc).to_integral_value(rounding=ROUND_CEILING)) - 1
        i, a = _grid_up(ladder, i, a + inc * room, True)
        n += room + 1
