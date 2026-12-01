"""An exact amount, in a currency.

Wire Money (money.proto) is a canonical decimal string plus a currency code.
This is the SDK's own view of it: a Decimal so arithmetic is exact, frozen so
a strategy cannot mutate a figure it read off a position. Nothing here adds
two Money values in different currencies by assumption — the runtime's
position() combiner is the one place that has to decide what
"cannot honestly be summed" means.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Money:
    """value is exact; currency is the ISO or venue code it is stated in
    ("INR", "USD", "USDT", "BTC")."""
    value: Decimal
    currency: str

    def __str__(self) -> str:      # "1234.5 USD"
        return f"{self.value} {self.currency}"
