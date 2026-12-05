"""The one exception type engine calls raise.

Every ctx.data / ctx.portfolio / ctx.orders call is a round-trip to the engine,
and the engine answers a refusal with a machine-readable CODE and a
human-readable message. The code is the part a strategy can act on: NO_SERIES
means "subscribe it and retry", BAD_ORDER_TYPE means "your input is wrong and
retrying will not help". Raising a bare RuntimeError threw the code away and
left authors matching on message substrings, which breaks the moment wording
changes.

Subclasses RuntimeError so existing `except RuntimeError` keeps working.
"""
from collections.abc import Iterable
from typing import Any


class While25Error(RuntimeError):
    def __init__(self, message: str, code: str = "",
                 answer: "dict[str, Any] | None" = None) -> None:
        super().__init__(message or code or "the engine refused the call")
        self.code = code
        self.message = message
        # A history span cut short (TOO_WIDE mid-walk, VENDOR_PACING, REFUSED)
        # still brings the bars it got: the whole reply, bars and
        # covered_from/to included, for the script to inspect. It has no id,
        # so a backtest can never be sealed on it. None otherwise.
        self.answer = answer
        # On a TIMEOUT from an order call (2026-10-25): the idempotency key the
        # order went out with, so a retry can carry it and never place the
        # order twice. None on every other error.
        self.idempotency_key: "str | None" = None

    def __repr__(self) -> str:          # pragma: no cover - debugging aid
        return f"While25Error(code={self.code!r}, message={self.message!r})"


class OrderRightsError(While25Error):
    """A module of a kind that may not place orders reached for `ctx.orders`.

    Only a Strategy — or an App whose file imports a Strategy class — has order
    rights. An Indicator, a Monitor or any other App calling
    buy/sell/place/bracket/cancel/modify gets this — in the worker, before any
    frame leaves for the engine — so the kind boundary is enforced at the call
    site and not only by the engine's grant gate. Subclasses While25Error so an
    existing `except While25Error` keeps catching it; `code` is ORDER_RIGHTS.
    """

    CODE = "ORDER_RIGHTS"

    def __init__(self, kind: str) -> None:
        hint = " unless their file imports a Strategy class" if kind == "app" else ""
        super().__init__(f"{kind or 'module'} modules cannot place orders{hint}", self.CODE)
        self.kind = kind


class SubscriptionError(While25Error):
    """While25 is not subscribed to an instrument this script asked for.

    A module IS a market-data holder: ctx.subscribe() takes its own reference
    in the engine and returns at once, so this is never raised for a timeout —
    there is nothing to wait for, and a raise inside a handler would halt a
    module that may still need to exit a position.

    It carries what the runtime refuses at once: NOT_RUNNING (the
    module is stopping or stopped - a subscribe from on_start is fine, the
    module is starting then), BAD_REQUEST (not a key). The engine's own
    refusals - SUB_CAP (over the plan's limit), NO_VENUE (no vendor serves the
    key), BAD_INTERVAL and SERIES_UNAVAILABLE for a bar - arrive after the
    call returned True, as a warning on the module, which keeps running with
    the keys it did get.
    """

    CODE = "SUB_CAP"

    def __init__(self, keys: Iterable[str], code: str = CODE, message: str = "") -> None:
        self.keys = list(keys)
        super().__init__(
            message or ("While25 is not subscribed to " + ", ".join(self.keys)
                        + " - add them in Market Watch, or confirm the prompt"),
            code or self.CODE)
