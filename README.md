# while25

**Write your own trading strategies, chart indicators and dashboards in plain Python,
and run them inside the [While25](https://while25.com) trading platform.**

[![PyPI](https://img.shields.io/pypi/v/while25)](https://pypi.org/project/while25/)
[![Python](https://img.shields.io/pypi/pyversions/while25)](https://pypi.org/project/while25/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

![A strategy in the code editor, beside the chart it trades](docs/images/workspace.webp)

## What you can build

| | What it is | Example |
|---|---|---|
| **Strategy** | Code that places orders when your rules say so | Buy when the price closes above last month's high |
| **Indicator** | A line, histogram or zone drawn on the chart | Your own moving average or oscillator |
| **Monitor** | Code that watches the market and alerts you | Tell me when my stock falls 3% in a day |
| **App** | A panel of your own in the platform | A dashboard of your positions and P&L |

You write a Python class. While25 feeds it prices, sends its orders to your broker,
and draws what it produces.

## Install

```bash
pip install while25
```

Python 3.11 or newer. The package has no dependencies, so you can write and test
your code on any computer. To run it against live markets, use the
[While25 desktop app](https://while25.com/download).

## A strategy in 10 lines

```python
import while25
from while25 import Strategy, on

class BuyTheDip(Strategy):
    id = "buy_the_dip"
    label = "Buy the dip"

    @on.bar("EQ:US:AAPL", "1D")              # runs once a day, when the bar closes
    def on_day(self, ctx, bar):
        if bar["close"] < bar["open"] * 0.97:   # fell 3% today
            while25.buy("EQ:US:AAPL", 10)
```

Open the **Code Editor** in While25, paste it, and press **Run**. The platform
shows the strategy as armed and lists every order it sends.

![A strategy running in the code editor](docs/images/strategy.webp)

## An indicator

```python
import math
import while25
from while25 import Indicator, Plot
from while25.inputs import Int

class MyAverage(Indicator):
    id = "my_average"
    label = "My average"
    overlay = True                                   # draw it on the price chart
    inputs = [Int("length", default=20, minimum=2)]  # the user can change it
    plots = [Plot("avg", color="#e0a34a", width=2)]
    warmup = 20

    def compute(self, ctx):
        n = while25.params["length"]
        closes = [r["close"] for r in while25.bars]
        self.times = [r["time"] for r in while25.bars]
        avg = [math.nan] * len(closes)
        for i in range(n - 1, len(closes)):
            avg[i] = sum(closes[i - n + 1:i + 1]) / n
        return {"avg": avg}
```

Run it once in the **Code Editor** and it appears in the chart's indicator menu,
with its settings in the same dialog as the built-in indicators.

![A custom indicator below the price chart](docs/images/indicator.webp)

## Test it without the platform

Your strategy is an ordinary class, so `pytest` can run it. `while25.use()`
swaps the platform for a fake you control:

```python
import while25

def test_it_buys_after_a_big_fall():
    sent = []

    class FakeOrders:
        def buy(self, symbol, qty, **kw): sent.append((symbol, qty))

    class FakePlatform:
        params = {}
        orders = FakeOrders()

    fake = FakePlatform()
    with while25.use(fake):
        BuyTheDip().on_day(fake, {"open": 100.0, "close": 95.0})
    assert sent == [("EQ:US:AAPL", 10)]
```

## Learn more

The [guide](docs/guide.md) covers everything, one topic at a time:

- [When your code runs](docs/guide.md#what-can-wake-a-module): every tick, each closed bar, on a timer, on news
- [Market data](docs/guide.md#market-data): history, live prices, news, index members
- [Orders](docs/guide.md#orders): market, limit, stop, bracket and trailing orders
- [Positions and funds](docs/guide.md#positions-and-funds)
- [Options](docs/guide.md#options-one-contract-from-a-description), [combos](docs/guide.md#combos-several-option-legs-as-one-order) and [futures](docs/guide.md#futures-one-contract-from-a-root)
- [Indicators](docs/guide.md#indicators) and [monitors](docs/guide.md#monitors), including asking the AI
- [Panels and dashboards](docs/guide.md#a-panel)
- [Backtests](docs/guide.md#the-backtest-block), and [backtesting without peeking ahead](docs/guide.md#backtesting-without-peeking-ahead)
- [Limits](docs/guide.md#limits) and [what the SDK does not do](docs/guide.md#what-the-sdk-does-not-do)

Ready-to-run code is in [examples/](examples).

## Contributing

Bug reports and ideas are welcome in [Issues](../../issues). Run the tests with:

```bash
pip install -r requirements-dev.txt
pytest
```

## License

[Apache-2.0](LICENSE)
