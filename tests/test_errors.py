"""An engine refusal must reach user code with its CODE intact.

The engine answers every refusal with a machine-readable code and a prose
message. The worker used to raise a bare RuntimeError built from the message
alone, so a strategy could only tell NO_SERIES from BAD_ORDER_TYPE by matching
substrings — which silently breaks the moment the wording is edited, and the
two demand opposite responses: one means "subscribe and retry", the other means
"your input is wrong, retrying will not help".
"""
import pytest

from while25 import While25Error


def test_it_carries_the_code():
    e = While25Error("no bar series for that symbol", "NO_SERIES")
    assert e.code == "NO_SERIES"
    assert e.message == "no bar series for that symbol"


def test_it_is_still_a_runtime_error():
    # Existing scripts catch RuntimeError. Narrowing that would break them.
    assert issubclass(While25Error, RuntimeError)
    with pytest.raises(RuntimeError):
        raise While25Error("boom", "NOT_READY")


def test_str_is_the_human_message():
    # What lands in a traceback the author reads.
    assert str(While25Error("market data is not available yet", "NOT_READY")) \
        == "market data is not available yet"


def test_an_empty_message_falls_back_to_the_code():
    # A refusal with no prose must still say something useful.
    assert str(While25Error("", "NOT_RUNNING")) == "NOT_RUNNING"


def test_a_bare_refusal_still_reads():
    assert str(While25Error("", "")) == "the engine refused the call"


def test_code_defaults_to_empty_not_none():
    # `except While25Error as e: if e.code == "..."` must not blow up on None.
    e = While25Error("something went wrong")
    assert e.code == ""


def test_it_is_exported_from_the_package_root():
    # Authors import from `while25`, not from a private module path.
    import while25
    assert "While25Error" in while25.__all__
    assert while25.While25Error is While25Error
