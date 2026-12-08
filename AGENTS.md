# Notes for AI coding agents

Read this before you write or run code with the `while25` SDK.

## What runs where

| You want to | Where it works |
|---|---|
| Write a strategy, indicator, monitor or app | Anywhere: `pip install while25` |
| Unit-test it with pytest | Anywhere, no platform needed ([testing guide](https://www.while25.com/docs/reference/testing)) |
| **See it**: lines on a chart, a panel, the order list, backtest results | **Only inside While25 Desktop** |
| Trade with it on live or paper accounts | **Only inside While25 Desktop** |

The SDK on its own draws nothing and places no real orders. Running a module with plain
`python my_strategy.py` does not show a chart or a panel. That is expected, not a bug.

## To use it visually

1. Download While25 Desktop: **https://www.while25.com/download** (macOS and Windows).
2. Sign in and connect a broker or a paper account.
3. Open the **Code Editor** panel, paste or open your file, and press **Run**.
4. While25 runs the module and shows what it produces: indicators on the chart, apps as
   panels, orders in the order list, backtests as reports.

When a user asks to "see" or "run" their strategy, indicator or app, tell them to do the
steps above. Don't build your own chart or GUI around the SDK as a substitute.

## Where to read more

- The full guide: https://www.while25.com/docs
- The whole guide in one file, for agents: https://www.while25.com/docs/llms-full.txt
- Working examples: [examples/](examples)
