# The While25 SDK guide

**Read it on the docs site: [while25.com/docs](https://www.while25.com/docs)**, with search, a page per topic, and every
example explained. The pages below are the same text: the site is built from this folder.

For AI assistants: [llms.txt](https://www.while25.com/docs/llms.txt) lists every page, and [llms-full.txt](https://www.while25.com/docs/llms-full.txt)
holds the whole guide in one file.

## Writing modules

- **[Your first module](https://www.while25.com/docs/modules/first-module)**: A module is a Python class; While25 runs it and renders what it produces. The package is the API. ([source](modules/first-module.md))
- **[What wakes a module](https://www.while25.com/docs/modules/what-wakes-a-module)**: Ticks, closed bars, schedules, signals, orders, fills and news: the decorators that call your code. ([source](modules/what-wakes-a-module.md))
- **[Start and stop](https://www.while25.com/docs/modules/start-and-stop)**: on_start, run() and on_stop: what happens when a module starts and when it is asked to stop. ([source](modules/start-and-stop.md))
- **[Typed inputs](https://www.while25.com/docs/modules/typed-inputs)**: Settings the user edits in a form, validated before your code runs, read as while25.params. ([source](modules/typed-inputs.md))

## Market data

- **[Market data](https://www.while25.com/docs/data/market-data)**: Candles, quotes, whole spans of history, bar lines, warm-up, news and index members. ([source](data/market-data.md))
- **[Live market data](https://www.while25.com/docs/data/live-market-data)**: Turn prices on while a module runs, for symbols known only at run time. ([source](data/live-market-data.md))
- **[Open data](https://www.while25.com/docs/data/open-data)**: Public filings and registers (SEC today), live from the source, through the same registry the AI reads. ([source](data/open-data.md))
- **[Files and packages](https://www.while25.com/docs/data/files-and-packages)**: Your workspace folder, the files you drop in, and the packages you install with pip. ([source](data/files-and-packages.md))

## Trading

- **[Orders](https://www.while25.com/docs/trading/orders)**: Market, limit, stop, bracket, trailing and cash-amount orders; modify, cancel, and what a timeout means. ([source](trading/orders.md))
- **[Positions and funds](https://www.while25.com/docs/trading/positions-and-funds)**: Positions, funds and P&L as exact figures, and what this module itself holds. ([source](trading/positions-and-funds.md))
- **[Instrument rules](https://www.while25.com/docs/trading/instrument-rules)**: A venue's size and price rules for one instrument: lot sizes, price steps, what it accepts. ([source](trading/instrument-rules.md))
- **[Options](https://www.while25.com/docs/trading/options)**: One option contract from a description: expiry, strike or delta, call or put. ([source](trading/options.md))
- **[Combos](https://www.while25.com/docs/trading/combos)**: Several option legs sent as one order: spreads, straddles and the rest. ([source](trading/combos.md))
- **[Futures](https://www.while25.com/docs/trading/futures)**: One futures contract from its root, such as ES or NQ, and how rolls are handled. ([source](trading/futures.md))
- **[Two strategies, one account](https://www.while25.com/docs/trading/two-strategies-one-account)**: Tags, my_position() and order streams that keep strategies on one account apart. ([source](trading/two-strategies-one-account.md))

## Output and panels

- **[Output](https://www.while25.com/docs/output/output)**: Logging, the console, and a module's messages to the platform. ([source](output/output.md))
- **[Monitors](https://www.while25.com/docs/output/monitors)**: Code that watches the market and notifies you, including asking the AI. ([source](output/monitors.md))
- **[Indicators](https://www.while25.com/docs/output/indicators)**: Lines, histograms and zones drawn on the chart, and an indicator's numbers inside a strategy. ([source](output/indicators.md))
- **[Panels](https://www.while25.com/docs/output/panels)**: A panel of your own: blocks, HTML in the platform's theme, and desk blocks. ([source](output/panels.md))

## Backtesting

- **[Backtests](https://www.while25.com/docs/backtesting/backtests)**: Any logic, any model, any mix of instruments and timeframes: you write the loop, the platform seals the result. ([source](backtesting/backtests.md))
- **[Without peeking ahead](https://www.while25.com/docs/backtesting/peeking-ahead)**: The leaks that make a backtest look better than it can trade, and how to avoid each one. ([source](backtesting/peeking-ahead.md))

## Reference

- **[Testing](https://www.while25.com/docs/reference/testing)**: Run your module under pytest with a fake you control: while25.use(). ([source](reference/testing.md))
- **[Errors](https://www.while25.com/docs/reference/errors)**: What an exception does to a module, and the While25Error codes. ([source](reference/errors.md))
- **[Limits](https://www.while25.com/docs/reference/limits)**: Threads, coalescing, timeouts, memory and message sizes. ([source](reference/limits.md))
- **[What the SDK does not do](https://www.while25.com/docs/reference/what-the-sdk-does-not-do)**: No network calls of its own, no installs while running, no sandbox promises. ([source](reference/what-the-sdk-does-not-do.md))

## Examples

Ready-to-run US examples, each with what it shows: [while25.com/docs/examples](https://www.while25.com/docs/examples).
The code itself is in [examples/](../examples).
