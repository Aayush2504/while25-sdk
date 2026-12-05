"""The README's code runs as written: it is the first code anyone copies."""
import re
from pathlib import Path

import while25

_ROOT = Path(__file__).resolve().parents[1]
# upstream/README.md in the source it is exported from; README.md in the public repo.
_README = next(p for p in (_ROOT / "upstream" / "README.md", _ROOT / "README.md") if p.exists())


def _examples() -> dict:
    ns: dict = {}
    for block in re.findall(r"```python\n(.*?)```", _README.read_text(), re.S):
        exec(block, ns)
    return ns


def _run(open_, close):
    sent = []

    class FakeOrders:
        def buy(self, symbol, qty, **kw): sent.append((symbol, qty))

    class FakePlatform:
        params = {}
        orders = FakeOrders()

    with while25.use(FakePlatform()) as fake:
        _examples()["BuyTheDip"]().on_day(fake, {"open": open_, "close": close})
    return sent


def test_the_strategy_buys_after_a_big_fall():
    assert _run(100.0, 95.0) == [("EQ:US:AAPL", 10)]


def test_the_strategy_holds_on_a_small_fall():
    assert _run(100.0, 98.0) == []
