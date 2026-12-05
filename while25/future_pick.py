"""Turning a futures root into one dated contract (2026-10-24).

The pure half of `while25.future()`: reading which contract the author asked
for ("front", "next", "2027-03") and choosing it from the root's live
contracts as the engine lists them. Nothing here talks to the platform, so
the rules are tested on their own:

- "front" is the contract the chart's continuous line for the root is on now,
  so it rolls when that line rolls: on IBKR and Upstox after the first full
  session in which the next contract traded more (at the latest after its last
  trading day), on Zerodha at expiry. A venue that draws no such line has no
  front to follow, and is never given a guessed one.
- "next" is the first listed contract of a later month than the front.
- A month ("2027-03", "202703") is that month's contract, as its key names it.

Malformed input raises ValueError (the author's mistake, nothing was asked);
a lookup that cannot be answered raises While25Error with a code — never a
neighbouring contract instead.
"""
from __future__ import annotations

import re
from typing import Any

from .errors import While25Error

_MONTH = re.compile(r"^(\d{4})-?(\d{2})$")


def parse_expiry(expiry: object) -> str:
    """"front", "next", or a contract month as "YYYY-MM" ("2027-03" or
    "202703"), in any capitals."""
    text = "front" if expiry is None else str(expiry).strip().lower()
    if text in ("front", "next"):
        return text
    m = _MONTH.match(text)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{m.group(1)}-{m.group(2)}"
    raise ValueError(
        f'expiry must be "front", "next" or a contract month like "2027-03", not {expiry!r}')


def _months(contracts: list[dict[str, Any]]) -> str:
    return ", ".join(c["month"] for c in contracts) or "none"


def pick(spec: str, contracts: list[dict[str, Any]], front_key: str, has_line: bool,
         root: str) -> dict[str, Any]:
    """The one contract `spec` names among `contracts` (live ones, by contract
    month, as the engine lists them)."""
    if spec in ("front", "next"):
        if not has_line:
            raise While25Error(
                f"the connected venue draws no continuous line for {root}, so there is no "
                f"front contract to follow: name a month ({_months(contracts)})", "NO_FRONT")
        at = next((i for i, c in enumerate(contracts) if c["key"] == front_key), None)
        if at is None:
            raise While25Error(
                f"the chart's continuous {root} is on {front_key or 'no contract yet'}, which the "
                f"venue does not list as live - try again", "NOT_LISTED")
        front = contracts[at]
        if spec == "front":
            return front
        later = [c for c in contracts[at + 1:] if c["month"] > front["month"]]
        if not later:
            raise While25Error(
                f"no {root} contract after {front['symbol']} ({front['month']}) is listed yet",
                "NO_NEXT")
        return later[0]
    same = [c for c in contracts if c["month"] == spec]
    if not same:
        raise While25Error(
            f"{root} lists no {spec} contract: it lists {_months(contracts)}", "NOT_LISTED")
    if len(same) > 1:
        raise While25Error(
            f"{root} lists more than one contract in {spec} "
            f"({', '.join(c['symbol'] for c in same)}): order one of them by its key",
            "AMBIGUOUS_MONTH")
    return same[0]
