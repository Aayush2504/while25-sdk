"""The module context behind the package-level API.

`while25.log(...)`, `while25.subscribe(...)`, `while25.orders.buy(...)` all act
on the module that is running. Each module runs in its own worker process,
so "the module that is running" is one object per process — installed by the
worker when the module starts. An indicator computed in-process for a caller
(`while25.indicator(cls)`) gets its own view for the duration of that call,
on the calling thread only, so a schedule firing on another thread keeps
seeing the module's own context.

Tests bind a fake with `use(ctx)`; user code never touches this module.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ._api import Context

_process_ctx: Any = None
_thread = threading.local()


def bind(ctx: Any) -> None:
    """Install the module's context for this process (the worker does this)."""
    global _process_ctx
    _process_ctx = ctx


def current() -> Context:
    """The running module's context: the thread's override, else the process's."""
    ctx: Context | None = getattr(_thread, "override", None)
    if ctx is None:
        ctx = _process_ctx
    if ctx is None:
        raise RuntimeError(
            "while25.* called outside a running module. The package-level API acts on "
            "the module the platform is running; in a test, wrap the call in "
            "`with while25.use(fake_ctx):`.")
    return ctx


@contextmanager
def use(ctx: Any) -> Iterator[Any]:
    """Make `ctx` the current context on THIS thread for the block."""
    prev = getattr(_thread, "override", None)
    _thread.override = ctx
    try:
        yield ctx
    finally:
        _thread.override = prev
