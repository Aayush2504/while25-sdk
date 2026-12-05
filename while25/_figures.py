"""Exact decimal figures, at the one boundary that touches the wire.

Everything the engine calls a quantity, a price or an amount rides the wire as
a CANONICAL decimal string (the engine's decimal-quantity
contract): optional leading '-', digits, an optional '.' followed by
digits, no exponent, no trailing zeros, "0" not "-0", at most nine fraction
digits. Money adds a currency.

Lives in `while25`, not the runtime: this is the SDK's own figure policy — what
a script may pass in and what it reads back — and `while25` has to enforce it
even when a script drives it directly through `ctx._call`, past the
runtime's own use of these same functions. The runtime imports this module (the way they already import `while25._runtime`)
rather than duplicating it, so the runtime and the standalone package can
never disagree about what a figure means.

Three functions do the whole conversion:

  _canon(x, what)   USER CODE -> wire text. Runs before a figure ever becomes
                    a JSON dict key crossing the worker -> parent pipe — a
                    Decimal is not JSON-safe, so this is also where a figure
                    stops being "whatever the author handed us" and starts
                    being the one string the engine's own parser accepts.
  _dec(text)        wire text -> Decimal | None. "" is not a number; it is
                    what an absent optional string reads back as, so it
                    decodes to None rather than Decimal("0") — a strategy
                    must never read "the broker did not say" as "zero".
  _money(m)         a wire Money submessage -> Money | None. Presence lives
                    on the CONTAINING optional field (Money itself has no
                    presence bit), so the call site passes `None` for
                    absence: `_money(r.day_pnl if r.HasField("day_pnl") else
                    None)`.

WHY A FLOAT NEEDS EXTRA SCRUTINY: `0.1 + 0.2` is `0.30000000000000004` in
binary floating point — a real value, not a typo, and rounding it to "fix" it
would make a wrong number look like a right one, exactly the failure mode this
whole design exists to close. So a float is accepted only when ITS OWN
shortest repr is already exact to nine fraction digits or fewer; anything
noisier is refused, with a hint at the value the author probably meant when
the excess is float noise and nothing else.

A float's shortest repr is read through float.__repr__, never repr(): NumPy 2
prints a float64 (a float subclass, and what pandas hands a script) as
"np.float64(0.1)". The repr's exponent form ("5e-05", "1e+16") is only how
Python prints a number under 1e-4 or from 1e16 up: notation, not noise, so it
is read as the value it is (0.00005) and never refused for its spelling.
"""
from __future__ import annotations

import math
import numbers
import re
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from .money import Money

#: The wire's own limit (money.proto): "at most nine fraction digits".
MAX_FRACTION_DIGITS = 9

#: The engine's decimal parser takes at most 27 digits
#: before the point; a larger figure is no figure the wire carries.
MAX_WHOLE_DIGITS = 27

#: How far, in units in the last place, a float may sit from its 9-digit
#: rounding for the difference to count as binary noise (0.1 + 0.2 is one).
_NOISE_ULPS = 4

#: A refused float's plain digits are shown beside its exponent repr only up
#: to this length ("1e-10 (0.0000000001)"); 5e-324 would be 326 characters.
_PLAIN_SHOWN_MAX = 30

#: What "str (plain decimal text)" means: an optional single leading '-',
#: then digits, an optional '.', more digits — a leading or trailing '.' is
#: fine ("...5" is not, ".5" and "5." are), but there must be at least one
#: digit somewhere. No exponent, no '+', no whitespace inside, no "nan" / "inf".
_PLAIN_DECIMAL = re.compile(r"^-?(\d+\.\d*|\.\d+|\d+)$")


def _float_hint(x: float) -> "str | None":
    """The value a noisy float probably MEANT, for the refusal message only.

    Rounding to the wire's own 9-fraction-digit limit collapses binary noise
    like 0.1 + 0.2's trailing ...004 back to the float the author actually
    typed (0.3) — but only when the excess IS noise: the rounded value must
    sit within a few units in the last place of the float. Real digits past
    the ninth (0.1234567891, or 1.5e-9 below the grid) are not noise, and a
    rounded "suggestion" would be a different number, so none is offered;
    nor is one when the rounding reaches zero. Written in plain digits
    ("0.00003", never "3e-05", which a str figure refuses). A HINT, never a
    fallback: the caller still refuses the original value.
    """
    f = float(x)
    try:
        rounded = round(f, MAX_FRACTION_DIGITS)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(rounded) or rounded == 0:
        return None
    if abs(rounded - f) > _NOISE_ULPS * math.ulp(f):
        return None
    return _normalise(Decimal(float.__repr__(rounded)))


def _fraction_digits(d: Decimal) -> int:
    """How many digits after the point d's VALUE needs. Trailing zeros do
    not count, as the engine's parser does not count them ("1.0000000000"
    is 1). Read off the digit tuple, never by writing the number out, so an
    absurd exponent costs nothing to refuse."""
    if d == 0:
        return 0
    _, digits, exp = d.as_tuple()
    # A finite value's exponent is an int ("n", "N", "F" are NaN and infinity).
    exponent = cast(int, exp)
    if exponent >= 0:
        return 0
    trailing = 0
    for digit in reversed(digits):
        if digit != 0:
            break
        trailing += 1
    return max(0, -exponent - trailing)


def _shown(x: object, d: Decimal) -> str:
    """The refused figure as the author passed it, for the message: a
    float's repr, plus its plain digits when the repr hid them behind an
    exponent and they are short enough to read ("1e-10 (0.0000000001)").
    Only a float's digits are written out; its exponent is bounded."""
    if not isinstance(x, float):
        return str(d)
    text = float.__repr__(x)
    if "e" in text or "E" in text:
        plain = _normalise(d)
        if len(plain) <= _PLAIN_SHOWN_MAX:
            return f"{x!r} ({plain})"
    return repr(x)


def _canon(x: object, what: str) -> str:
    """One user-supplied figure, as the engine's canonical wire text.

    Accepts a Decimal, an int (a NumPy integer too), a str of plain decimal
    text, or a float, read by its own shortest repr in whatever notation
    Python prints it (5e-05 is 0.00005). Refuses (ValueError, naming `what` and the value) a bool, NaN,
    an infinity, a str in exponent notation, a value needing more than nine
    fraction digits (trailing zeros do not count: "1.0000000000" is 1) or
    more than 27 whole digits, or any other type — never by rounding: a
    figure this cannot represent exactly is a figure it will not guess at.
    """
    # bool is an int subclass; caught first or `True` would silently become 1.
    if isinstance(x, bool):
        raise ValueError(f"{what} must be a number, not a bool ({x!r})")

    if isinstance(x, Decimal):
        d = x
    elif isinstance(x, numbers.Integral):
        # Python's int, or a NumPy integer (np.int64 is what a pandas integer
        # column hands a script): a whole number, exact through int(). A bool
        # is Integral too and was refused above; a NumPy bool is not Integral
        # at all, and is refused below as the wrong type.
        d = Decimal(int(x))
    elif isinstance(x, str):
        text = x.strip()
        if not _PLAIN_DECIMAL.match(text):
            raise ValueError(
                f"{what} is not a plain decimal number: {x!r} — no exponent, "
                f"no currency symbol, no thousands separator, at most one "
                f"leading '-'")
        try:
            d = Decimal(text)
        except InvalidOperation:
            raise ValueError(f"{what} is not a valid decimal: {x!r}") from None
    elif isinstance(x, float):
        if not math.isfinite(x):
            raise ValueError(f"{what} must be a finite number, not {x!r}")
        # float.__repr__, not repr(): NumPy 2 prints a float64 (a float) as
        # "np.float64(0.1)". An exponent in the shortest repr ("5e-05") is
        # notation, and Decimal reads it exactly; the digit bounds below judge
        # the value, as they do for every other type.
        d = Decimal(float.__repr__(x))
    else:
        raise ValueError(
            f"{what} must be a Decimal, int, str or float, not "
            f"{type(x).__name__} ({x!r})")

    if not d.is_finite():
        raise ValueError(f"{what} must be a finite number, not {x!r}")
    # Both bounds are read off the Decimal's digits and exponent, never by
    # writing the number out: Decimal("1E-999999999") is refused at once, not
    # spelled to a billion characters first.
    if d != 0 and d.adjusted() >= MAX_WHOLE_DIGITS:
        raise ValueError(
            f"{what}={_shown(x, d)} has more than {MAX_WHOLE_DIGITS} whole "
            f"digits — larger than any figure the wire carries")
    if _fraction_digits(d) > MAX_FRACTION_DIGITS:
        hint = _float_hint(x) if isinstance(x, float) else None
        suggestion = (f" — pass Decimal({hint!r}) or {hint!r} instead"
                      if hint is not None else "")
        raise ValueError(
            f"{what}={_shown(x, d)} has more than {MAX_FRACTION_DIGITS} "
            f"fraction digits{suggestion}")
    return _normalise(d)


def _normalise(d: Decimal) -> str:
    """A finite Decimal as canonical text: no exponent, no trailing zeros or
    trailing dot, "-0" reads as "0"."""
    if d == 0:
        return "0"
    sign = "-" if d < 0 else ""
    text = format(d.copy_abs(), "f")     # fixed-point, never an exponent
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return sign + text


def _dec(text: str | None) -> Decimal | None:
    """Wire text as a Decimal, or None for an absent optional figure (an
    empty string is never a zero — it is the proto3 default an unset
    optional/required-in-name-only string field reads back as)."""
    if not text:
        return None
    return Decimal(text)


def _money(m: Any) -> Money | None:
    """A wire Money submessage as a while25.Money, or None when there is
    none. Money carries no presence of its own — `optional Money` presence
    lives on the field that holds it — so the call site resolves that first:
    `_money(resp.day_pnl if resp.HasField("day_pnl") else None)`.
    A Money whose value is empty is no figure either: it is what an unset
    submessage reads back as, never a zero, and Decimal("") would raise and
    take the whole call that carried it (portfolio(), say) down with it.
    """
    if m is None or not m.value:
        return None
    from .money import Money
    return Money(Decimal(m.value), m.currency)
