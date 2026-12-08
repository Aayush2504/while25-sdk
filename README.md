# while25

**Write your own trading strategies, chart indicators and dashboards in plain Python,
and run them inside the [While25](https://www.while25.com) trading platform.**

**[Documentation](https://www.while25.com/docs)** ·
**[Examples](https://www.while25.com/docs/examples)** ·
**[Download While25](https://www.while25.com/download)** ·
[Discord](https://discord.gg/S3KhztGQy)

[![PyPI](https://img.shields.io/pypi/v/while25)](https://pypi.org/project/while25/)
[![Python](https://img.shields.io/pypi/pyversions/while25)](https://pypi.org/project/while25/)
[![Docs](https://img.shields.io/badge/docs-while25.com%2Fdocs-E8A817)](https://www.while25.com/docs)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](https://www.apache.org/licenses/LICENSE-2.0)

![A strategy in the code editor, beside the chart it trades](https://www.while25.com/docs-assets/workspace.webp)

## What you can build

| | What it is | Read more |
|---|---|---|
| **Strategy** | Code that places orders when your rules say so | [Your first module](https://www.while25.com/docs/modules/first-module) |
| **Indicator** | A line, histogram or zone drawn on the chart | [Indicators](https://www.while25.com/docs/output/indicators) |
| **Monitor** | Code that watches the market and alerts you | [Monitors](https://www.while25.com/docs/output/monitors) |
| **App** | A panel of your own in the platform | [Panels](https://www.while25.com/docs/output/panels) |
| **Backtest** | Any logic, any model, any mix of instruments and timeframes | [Backtests](https://www.while25.com/docs/backtesting/backtests) |

You write a Python class. While25 feeds it prices, sends its orders to your broker,
and draws what it produces.

## Install

```bash
pip install while25
```

Python 3.11 or newer, no dependencies, fully typed. You can write and test your code
on any computer; to run it against live markets, use
[While25 Desktop](https://www.while25.com/download).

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

## Documentation

The full guide is at **[while25.com/docs](https://www.while25.com/docs)**: a page per
topic, search, and every example explained.

- [What wakes a module](https://www.while25.com/docs/modules/what-wakes-a-module): every tick, each closed bar, on a timer, on news
- [Market data](https://www.while25.com/docs/data/market-data): history, live prices, news, index members
- [Orders](https://www.while25.com/docs/trading/orders): market, limit, stop, bracket and trailing orders
- [Options](https://www.while25.com/docs/trading/options), [combos](https://www.while25.com/docs/trading/combos) and [futures](https://www.while25.com/docs/trading/futures)
- [Backtests](https://www.while25.com/docs/backtesting/backtests), and [backtesting without peeking ahead](https://www.while25.com/docs/backtesting/peeking-ahead)
- [Testing your code with pytest](https://www.while25.com/docs/reference/testing), without the platform

Using an AI assistant? Have it read [AGENTS.md](AGENTS.md), and point it at [llms.txt](https://www.while25.com/docs/llms.txt), or
[llms-full.txt](https://www.while25.com/docs/llms-full.txt) for the whole guide in one file.

The guide's Markdown sources are in [docs/](docs), and the examples' code in [examples/](examples).

## Contributing

Bug reports and ideas are welcome in [Issues](https://github.com/Aayush2504/while25-sdk/issues).
Run the tests with:

```bash
pip install -r requirements-dev.txt
pytest
```

## License

[Apache-2.0](LICENSE)
