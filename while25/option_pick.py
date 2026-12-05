"""Turning a description of an option into one listed contract (2026-10-24).

The pure half of `while25.option()`: reading what the author wrote ("26th",
"ATM+2", "CE"), and choosing the expiry and the strike from the lists the
platform answers with. Nothing here talks to the platform, so the rules are
tested on their own — and they are the Options Builder's:

- ATM is the listed strike nearest the money, a tie going to the HIGHER strike
  (the same rule the app and the engine use).
- ATM+N is N strikes HIGHER and ATM-N is N strikes LOWER, for calls and puts
  alike (the app's strikeIndexAtOffset). A step is one listed strike, not a
  fixed price distance: a list can step 50 near the money and 100 further out.
- A money beyond the listed strikes is no ATM at all — the end strike is not
  the money just because it is the nearest one listed.

Malformed input raises ValueError (the author's mistake, nothing was asked);
a lookup that cannot be answered raises While25Error with a code.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime
from collections.abc import Iterable, Sequence
from decimal import Decimal, InvalidOperation

from .errors import While25Error

# What a call or a put may be written as: the words, the letters, and the
# Indian venues' CE / PE.
_RIGHTS = {"CALL": "C", "C": "C", "CE": "C", "PUT": "P", "P": "P", "PE": "P"}

_ATM = re.compile(r"^ATM(?:([+-])(\d+))?$")
_DAY = re.compile(r"^(\d{1,2})(?:ST|ND|RD|TH)?$")
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


def parse_right(right: object) -> str:
    """'C' or 'P'. CALL / PUT, C / P, CE / PE, in any capitals."""
    letter = _RIGHTS.get(str(right or "").strip().upper())
    if letter is None:
        raise ValueError(f"right must be CALL or PUT (C / P, CE / PE), not {right!r}")
    return letter


@dataclass(frozen=True)
class StrikeSpec:
    """A listed strike by its price, or a count of strikes from the money."""
    price: "Decimal | None" = None
    offset: "int | None" = None


def parse_strike(strike: object) -> StrikeSpec:
    """"ATM", "ATM+2", "ATM-2" (spaces and capitals as you like), or a price —
    a number or plain decimal text ("5000", 152.5, Decimal("24500"))."""
    if isinstance(strike, bool):
        raise ValueError(f"strike must be a price or ATM / ATM+N / ATM-N, not {strike!r}")
    if isinstance(strike, str):
        text = strike.replace(" ", "").upper()
        m = _ATM.match(text)
        if m:
            n = int(m.group(2) or 0)
            return StrikeSpec(offset=-n if m.group(1) == "-" else n)
        try:
            price = Decimal(text)
        except InvalidOperation:
            raise ValueError(
                f"strike must be a price or ATM / ATM+N / ATM-N, not {strike!r}") from None
    elif isinstance(strike, (int, Decimal)):
        price = Decimal(strike)
    elif isinstance(strike, float):
        price = Decimal(repr(strike))        # its shortest form: 152.5, not 152.4999...
    else:
        raise ValueError(f"strike must be a price or ATM / ATM+N / ATM-N, not {strike!r}")
    if not price.is_finite() or price <= 0:
        raise ValueError(f"a strike must be a price above 0, not {strike!r}")
    return StrikeSpec(price=price)


def parse_settlement(settlement: object) -> str:
    """'pm' (the default: settles at the close) or 'am' (settles on the
    morning's opening prices — SPX monthlies)."""
    if settlement is None or str(settlement).strip() == "":
        return "pm"
    word = str(settlement).strip().lower()
    if word not in ("am", "pm"):
        raise ValueError(f'settlement must be "am" or "pm", not {settlement!r}')
    return word


def parse_atm_from(atm_from: object) -> str:
    """'options' (the default — the forward the option prices place, as the
    Options Builder centres on) or 'spot' (the underlying's own price, as the
    Option Chain panel marks by default)."""
    if atm_from is None or str(atm_from).strip() == "":
        return "options"
    word = str(atm_from).strip().lower()
    if word not in ("options", "spot"):
        raise ValueError(f'atm_from must be "options" or "spot", not {atm_from!r}')
    return word


def next_day_of_month(day: int, today: date) -> date:
    """The next calendar date on or after `today` whose day of the month is
    `day` — a month without that day (the 31st in a 30-day month) is passed."""
    if not 1 <= day <= 31:
        raise ValueError(f"a day of the month is 1 to 31, not {day}")
    year, month = today.year, today.month
    for _ in range(13):
        if day <= calendar.monthrange(year, month)[1]:
            candidate = date(year, month, day)
            if candidate >= today:
                return candidate
        month += 1
        if month > 12:
            month, year = 1, year + 1
    raise ValueError(f"no date falls on day {day}")    # unreachable: every year has a 31st


def target_date(expiry: object, today: date) -> date:
    """The date an expiry spec names. A date ("2026-11-20", "20261120", a
    `date` or `datetime`), or a day of the month ("26", "26th", 26): the next
    date on or after today that falls on it."""
    if isinstance(expiry, datetime):
        return expiry.date()
    if isinstance(expiry, date):
        return expiry
    if isinstance(expiry, bool):
        raise ValueError(f"expiry must be a date or a day of the month, not {expiry!r}")
    if isinstance(expiry, int):
        return next_day_of_month(expiry, today)
    text = str(expiry or "").strip().upper()
    for pattern in (_ISO, _COMPACT):
        m = pattern.match(text)
        if m:
            try:
                return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                raise ValueError(f"{expiry!r} is not a real date") from None
    m = _DAY.match(text)
    if m:
        return next_day_of_month(int(m.group(1)), today)
    raise ValueError(
        f'expiry must be a date ("2026-11-20") or a day of the month ("26", "26th"), '
        f"not {expiry!r}")


def board_for(target: date, settlement: str, expiries: Iterable[str],
              morning_expiries: Iterable[str], underlying: str) -> str:
    """The board to read for `target`: "YYYY-MM-DD AM" for the morning-settled
    board of a date that lists both kinds, else the plain date. Refused
    (NO_EXPIRY) when the date lists no expiry, naming the nearest that do."""
    iso = target.isoformat()
    if settlement == "am" and f"{iso} AM" in set(morning_expiries):
        return f"{iso} AM"
    if iso in set(expiries):
        return iso
    dates = sorted(set(expiries) | {e.split(" ")[0] for e in morning_expiries})
    before = [d for d in dates if d < iso]
    after = [d for d in dates if d > iso]
    near = " and ".join(x for x in (before[-1] if before else "", after[0] if after else "") if x)
    raise While25Error(
        f"{underlying} has no expiry on {iso}" + (f" - the nearest are {near}" if near else ""),
        "NO_EXPIRY")


def nearest_index(strikes: Iterable[Decimal], money: Decimal) -> int:
    """Index of the listed strike nearest `money`, a tie going to the higher
    strike, whichever order the list is in. -1 for an empty list."""
    best: int = -1
    gap: Decimal | None = None
    best_strike: Decimal | None = None
    for i, k in enumerate(strikes):
        g = abs(k - money)
        # best_strike is set whenever gap is: the check is for the type checker.
        if gap is None or g < gap or (g == gap and best_strike is not None
                                      and k > best_strike):
            best, gap, best_strike = i, g, k
    return best


def within_list(strikes: Iterable[Decimal], money: Decimal) -> bool:
    """Whether `money` lies on the listed strikes, half a step past either end
    included — the Options Builder's rule: past that, the end strike is not
    the money."""
    ks = sorted(strikes)
    if len(ks) < 2:
        return True
    low_step = ks[1] - ks[0]
    high_step = ks[-1] - ks[-2]
    return ks[0] - low_step / 2 <= money <= ks[-1] + high_step / 2


def pick_strike_index(strikes: Sequence[Decimal], spec: StrikeSpec,
                      money: Decimal | None) -> int:
    """Index into `strikes` (ascending) of the strike `spec` names.

    A price must be one that is listed — never rounded onto a neighbour
    (NO_STRIKE names the nearest listed). An ATM offset counts listed strikes
    from the one nearest `money`; running off either end is OFF_THE_LIST."""
    if spec.price is not None:
        for i, k in enumerate(strikes):
            if k == spec.price:
                return i
        below = [k for k in strikes if k < spec.price]
        above = [k for k in strikes if k > spec.price]
        near = " and ".join(str(x) for x in ([below[-1]] if below else []) + ([above[0]] if above else []))
        raise While25Error(
            f"{spec.price} is not a listed strike" + (f" - the nearest are {near}" if near else ""),
            "NO_STRIKE")
    if money is None:
        raise While25Error("there is no price to count strikes from the money", "NO_PRICE")
    if not strikes:
        raise While25Error("the board lists no strikes", "NO_STRIKE")
    if not within_list(strikes, money):
        raise While25Error(
            f"the money ({money}) is beyond the listed strikes ({strikes[0]} to "
            f"{strikes[-1]}): there is no strike at the money", "OFF_THE_LIST")
    atm = nearest_index(strikes, money)
    i = atm + int(spec.offset or 0)
    if not 0 <= i < len(strikes):
        raise While25Error(
            f"ATM{spec.offset:+d} runs off the strike list: ATM is {strikes[atm]}, and the "
            f"list runs from {strikes[0]} to {strikes[-1]}", "OFF_THE_LIST")
    return i
