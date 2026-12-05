"""A strategy's combo legs (2026-10-25).

The pure half of `while25.combo()`: reading the legs an author wrote, each a
`while25.leg(...)` or a plain dict, into the one shape the wire carries, and
refusing in words, before anything is sent, what the engine would refuse
anyway. Nothing here talks to the platform, so the rules are tested on their
own:

- A leg is a contract (an option's instrument key, or the dict
  `while25.option()` returned), a side (BUY or SELL, in any capitals), a ratio
  (a whole number of lots of it per lot of the combo, 1 or more) and, on a
  limit combo, its own limit price.
- A combo is 2 to 10 legs, what the engine's combo placer takes, and names
  each contract once.
- One order type for every leg, the order ticket's name written exactly so.
  On an "LMT" combo every leg states its own price, above 0; on an "MKT"
  combo none does. Where the broker takes the
  combo as ONE order, its limit is those prices netted by ratio: a leg with no
  price would leave that limit unset, and a price on a market leg would put a
  limit on an order nobody priced.
- A leg's size is never written: it is the combo's lots x the leg's ratio x
  the contract's own lot size, which the engine reads from its instrument
  list. So a leg dict carrying any key but the four above is refused rather
  than read: a "qty" or "lots" quietly dropped would leave a leg of ratio 1
  that its author believed was sized some other way.

Malformed input raises ValueError (the author's mistake: nothing was sent).
"""
from __future__ import annotations

import numbers
from decimal import Decimal
from typing import Any

from ._figures import _canon

#: How many legs a combo takes: the engine's combo placer (the one Deploy in
#: Options Execution uses) places 2 to 10.
MIN_LEGS = 2
MAX_LEGS = 10

#: The largest ratio and lot count the wire carries (CmdPyPlaceCombo: an int32
#: ratio, int64 lots). A larger one is refused here, because the parent could
#: build no frame from it and the call would only time out.
MAX_RATIO = 2 ** 31 - 1
MAX_LOTS = 2 ** 63 - 1

#: The engine's own bounds (BAD_TAG, BAD_NAME): the tag every leg's order
#: carries, and the name Options Execution, Open orders and the Positions tab
#: show the combo by.
MAX_TAG = 20
MAX_NAME = 64

#: Every key a leg dict may hold, in the order a leg is written.
LEG_KEYS = ("instrument_key", "side", "ratio", "price")

ORDER_TYPES = ("MKT", "LMT")
SIDES = ("BUY", "SELL")


def contract_key(contract: object) -> str:
    """The instrument key a leg's contract names: the key itself, or the
    "instrument_key" of the dict while25.option() returned ("key" on a
    contract row as a lookup lists it)."""
    key: object = contract
    if isinstance(contract, dict):
        key = contract.get("instrument_key") or contract.get("key")
        if not key:
            raise ValueError(
                "the contract dict names no instrument_key: pass the dict "
                "while25.option() returned, or the contract's instrument key")
    if not isinstance(key, str) or not key.strip():
        raise ValueError(
            "a leg's contract is an option's instrument key "
            '("OPT:US:SPY:20261120:600.00:C") or the dict while25.option() '
            f"returned, not {contract!r}")
    return key.strip()


def side_word(side: object, where: str = "a leg") -> str:
    """BUY or SELL, from either in any capitals."""
    word = str(side if side is not None else "").strip().upper()
    if word not in SIDES:
        raise ValueError(f"{where}: side must be BUY or SELL, not {side!r}")
    return word


def whole_count(value: object, what: str, top: int) -> int:
    """A whole number from 1 to `top`: an int, or a NumPy integer, never a
    bool, a float or text. 1.5 lots, or a ratio of True, is no count of
    anything, and a float that happens to be whole is refused with the rest
    rather than trusted to stay whole."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise ValueError(f"{what} must be a whole number, 1 or more, not {value!r}")
    n = int(value)
    if n < 1:
        raise ValueError(f"{what} must be 1 or more, not {n}")
    if n > top:
        raise ValueError(f"{what} must be at most {top}, not {n}")
    return n


def limit_text(price: object, where: str = "a leg") -> str | None:
    """A leg's own limit as wire text, by place()'s rule for every price: None
    when absent; when stated, the canonical text of a figure above 0. A stated
    0 or less is no price, and is refused rather than sent."""
    if price is None:
        return None
    text = _canon(price, f"{where} price")
    if Decimal(text) <= 0:
        raise ValueError(f"{where}: {text} is not a price")
    return text


def order_type_word(order_type: object) -> str:
    """"MKT" or "LMT", the order ticket's name written exactly so: every leg's."""
    word = str(order_type if order_type is not None else "")
    if word not in ORDER_TYPES:
        raise ValueError(
            "a combo's order_type is 'MKT' (no leg states a price) or 'LMT' "
            f"(every leg states its own limit), not {order_type!r}")
    return word


def bounded_text(value: object, what: str, top: int) -> str:
    """`value` as text ("" for None), refused past `top` characters."""
    text = "" if value is None else str(value)
    if len(text) > top:
        raise ValueError(
            f"a combo's {what} is at most {top} characters, not {len(text)} ({text!r})")
    return text


def leg(contract: str | dict[str, Any], side: str, ratio: int = 1,
        price: Decimal | float | str | None = None) -> dict[str, Any]:
    """One leg of a combo, for while25.combo():

        while25.leg(while25.option("SPY", "2026-11-20", "CALL", "ATM+2"), "SELL")
        while25.leg("OPT:US:SPY:20261120:600.00:C", "BUY", ratio=2, price="1.25")

    `contract`: an option's instrument key, or the dict while25.option()
    returned. `side`: BUY or SELL, in any capitals. `ratio`: how many lots of
    this leg per lot of the combo, a whole number, 1 or more. `price`: this
    leg's own limit, on a combo placed with order_type="LMT" only: the same
    figures every price takes (a Decimal, an int, plain decimal text, or a
    float exact to 9 fraction digits), above 0.

    Returns {"instrument_key", "side", "ratio", "price"}, the price an exact
    Decimal or None: a plain dict, checked here so that a mistake is named
    on the line that made it. combo() checks every leg again, against the
    combo's order type. ValueError for anything a leg cannot be.
    """
    key = contract_key(contract)
    word = side_word(side)
    count = whole_count(ratio, "a leg's ratio", MAX_RATIO)
    text = limit_text(price)
    return {"instrument_key": key, "side": word, "ratio": count,
            "price": Decimal(text) if text is not None else None}


def _legs_named(nums: list[int]) -> str:
    """"leg 2", "legs 2 and 3", "legs 1, 2 and 4"."""
    if len(nums) == 1:
        return f"leg {nums[0]}"
    return "legs " + ", ".join(str(n) for n in nums[:-1]) + f" and {nums[-1]}"


def wire_legs(legs: Any, order_type: object) -> list[dict[str, Any]]:
    """The combo's legs as CmdPyPlaceCombo carries them, in the order given:
    [{"instrument_key", "side", "ratio", "price"}], `price` the canonical text
    of the leg's own limit on an "LMT" combo, None on an "MKT" one.

    `legs` is a list (any sequence) of while25.leg() dicts or plain dicts with
    those keys. Refused (ValueError) in words: not a list, not 2 to 10 legs, a
    leg that is no dict or holds another key, a contract named twice, a bad
    side, ratio or price, a limit combo with a leg stating no price and a
    market combo with a leg stating one."""
    kind = order_type_word(order_type)
    rows: list[Any] | None
    if isinstance(legs, (str, bytes, dict)):
        rows = None
    else:
        try:
            rows = list(legs)
        except TypeError:
            rows = None
    if rows is None:
        raise ValueError(
            "combo() takes a list of legs, e.g. [while25.leg(put, 'BUY'), "
            f"while25.leg(call, 'SELL')], not {legs!r}")
    if not MIN_LEGS <= len(rows) <= MAX_LEGS:
        why = f"a combo is {MIN_LEGS} to {MAX_LEGS} legs, not {len(rows)}"
        if len(rows) == 1:
            why += ": one contract is an order of its own (while25.buy / while25.sell)"
        raise ValueError(why)
    out: list[dict[str, Any]] = []
    first_at: dict[str, int] = {}
    for n, raw in enumerate(rows, start=1):
        where = f"leg {n}"
        if not isinstance(raw, dict):
            raise ValueError(
                f"{where} is not a leg: build it with while25.leg(contract, side), or "
                f"write a dict of {', '.join(LEG_KEYS)} (got {raw!r})")
        extra = sorted(repr(k) for k in raw if k not in LEG_KEYS)
        if extra:
            # The dict while25.option() returned, handed over as a leg: it
            # names a contract and no side, so say how to make it one.
            hint = (": it is a contract, not a leg - write while25.leg(contract, 'BUY')"
                    if "side" not in raw and "instrument_key" in raw else "")
            raise ValueError(
                f"{where} holds {', '.join(extra)}, which a leg does not take{hint}. A "
                f"leg is {', '.join(LEG_KEYS)}, and its size is the combo's lots x its "
                f"ratio x its contract's lot size")
        try:
            key = contract_key(raw.get("instrument_key"))
        except ValueError as exc:
            raise ValueError(f"{where}: {exc}") from None
        if key in first_at:
            raise ValueError(
                f"{where} names {key} again ({_legs_named([first_at[key]])} has it): "
                f"a combo takes each contract once")
        first_at[key] = n
        out.append({"instrument_key": key,
                    "side": side_word(raw.get("side"), where),
                    "ratio": whole_count(raw.get("ratio", 1), f"{where} ratio", MAX_RATIO),
                    "price": limit_text(raw.get("price"), where)})
    if kind == "LMT":
        unpriced = [n for n, row in enumerate(out, start=1) if row["price"] is None]
        if unpriced:
            raise ValueError(
                f"a limit combo takes every leg's own limit, and {_legs_named(unpriced)} "
                f"{'states' if len(unpriced) == 1 else 'state'} none: give each leg "
                f"price=..., or place the combo with order_type='MKT'")
    else:
        priced = [n for n, row in enumerate(out, start=1) if row["price"] is not None]
        if priced:
            raise ValueError(
                f"a market combo states no prices, and {_legs_named(priced)} "
                f"{'states' if len(priced) == 1 else 'state'} one: leave the prices out, "
                f"or place the combo with order_type='LMT' and every leg's own limit")
    return out
