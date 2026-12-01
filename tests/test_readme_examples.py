"""The README's code runs as written: it is the first code anyone copies."""
import math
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


def test_the_strategy_buys_after_a_big_fall():
    _examples()["test_it_buys_after_a_big_fall"]()


def test_the_strategy_holds_on_a_small_fall():
    ns, sent = _examples(), []

    class FakeOrders:
        def buy(self, symbol, qty, **kw): sent.append((symbol, qty))

    class FakeTerminal:
        params = {}
        orders = FakeOrders()

    with while25.use(FakeTerminal()) as fake:
        ns["BuyTheDip"]().on_day(fake, {"open": 100.0, "close": 98.0})
    assert sent == []


def test_the_indicator_averages_after_its_warm_up():
    class FakeChart:
        params = {"length": 3}
        bars = [{"time": t, "close": c} for t, c in enumerate([1.0, 2.0, 3.0, 4.0])]

    ind = _examples()["MyAverage"]()
    with while25.use(FakeChart()) as fake:
        out = ind.compute(fake)
    assert [math.isnan(v) for v in out["avg"][:2]] == [True, True]
    assert out["avg"][2:] == [2.0, 3.0]
    assert ind.times == [0, 1, 2, 3]
