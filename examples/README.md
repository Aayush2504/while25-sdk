# Examples

Working modules for US markets, one idea each. Drop a file into the same
folder of your workspace (`strategies/`, `indicators/`, `monitors/`, `apps/`)
and start it from the Code panel. Every file keeps its logic in plain
functions, so `tests/test_examples.py` can test it on `pip install while25`
alone, with no platform running.

## strategies/

- [`sma_trend.py`](strategies/sma_trend.py): MSFT fast/slow average trend on a warmed-up `Bars` line, sized from `my_position()`.
- [`opening_range_breakout.py`](strategies/opening_range_breakout.py): NVDA opening-range bracket, stop moved to break-even through its `-SL` id, squared off at 15:55.
- [`limit_entry_modify_cancel.py`](strategies/limit_entry_modify_cancel.py): an AAPL limit buy pegged under the bid on the tick grid, moved with `modify()`, cancelled on a timeout.
- [`trailing_stop_exit.py`](strategies/trailing_stop_exit.py): AAPL daily breakout with an ATR trailing stop, held by While25 or by the broker.
- [`weekly_cash_buys.py`](strategies/weekly_cash_buys.py): a fixed dollar amount of SPY each week by `amount=`, with a whole-share fallback and a state file.
- [`idempotent_retry.py`](strategies/idempotent_retry.py): placing an order exactly once through a `TIMEOUT`, with `idempotency_key=` and `DUPLICATE_ORDER`.
- [`risk_sized_entry.py`](strategies/risk_sized_entry.py): an MSFT stop-limit entry sized from the broker's "available" funds figure and checked against the venue's rules.
- [`atm_call_breakout.py`](strategies/atm_call_breakout.py): an AAPL call picked by description (`option()`), managed on its own ticks via `subscribe(on_tick=)`.
- [`spy_bull_call_spread.py`](strategies/spy_bull_call_spread.py): a SPY bull call spread as one limit `combo()`, cancelled or squared off whole.
- [`index_futures_trend.py`](strategies/index_futures_trend.py): ES / MES / NQ / MNQ trend from `future()`, with a manual roll and resume after a redeploy.
- [`two_strategies_one_account.py`](strategies/two_strategies_one_account.py): two strategies on NVDA, each with its own tag and its own part.
- [`ai_checked_dip_buyer.py`](strategies/ai_checked_dip_buyer.py): a monitor inside a strategy asks the AI about a QQQ dip and signals the strategy to buy.
- [`scale_in_with_restart.py`](strategies/scale_in_with_restart.py): SPY scale-in whose plan survives a restart, reconciled with what the strategy holds.
- [`keltner_breakout.py`](strategies/keltner_breakout.py): AAPL breakout read from `indicators/keltner_channel.py` on the strategy's own bars, intrabar with `forming=True`.
- [`ma_cross.py`](strategies/ma_cross.py): a 20/50-day AAPL crossover whose desk draws price, both averages and every cross on one chart, with `while25.page`.

## indicators/

- [`trend_significance.py`](indicators/trend_significance.py): the t-statistic of the slope through the last N closes, as a histogram with +/-2 lines.
- [`keltner_channel.py`](indicators/keltner_channel.py): an exponential average with ATR bands on the price, the space between them filled.
- [`session_vwap.py`](indicators/session_vwap.py): VWAP since the New York open with one- and two-sigma bands, intraday charts only.
- [`return_zscore.py`](indicators/return_zscore.py): how unusual the latest return is, in its own fixed-scale pane, recomputed as the bar forms.

## monitors/

- [`breakout_watch.py`](monitors/breakout_watch.py): 20-bar breakouts on AAPL, MSFT and NVDA, each checked by the AI before a notice.
- [`news_alerts.py`](monitors/news_alerts.py): keyword alerts on live news, with a one-day backfill and the no-vendor case.
- [`gap_scanner.py`](monitors/gap_scanner.py): the Nasdaq-100's biggest opening gaps from the dated member list.
- [`sec_filings_watch.py`](monitors/sec_filings_watch.py): new 8-K, 10-Q and 10-K filings from the SEC through the open-data registry.
- [`fill_journal.py`](monitors/fill_journal.py): every fill on the account appended to a CSV in `data/`.
- [`watchlist_from_settings.py`](monitors/watchlist_from_settings.py): move alerts on symbols picked in the settings, subscribed at run time.

## apps/

- [`blocks_dashboard.py`](apps/blocks_dashboard.py): an account desk built from `ui.view` blocks; start here for a dashboard.
- [`html_dashboard.py`](apps/html_dashboard.py): the same desk as one HTML page on the brand classes.
- [`heat_map.py`](apps/heat_map.py): a live heat map of every name's move today, by sector, drawn with `while25.page`.
- [`portfolio_risk.py`](apps/portfolio_risk.py): the book priced back a year against cost, risk share beside money share, beta and drawdown.
- [`market_view.py`](apps/market_view.py): SPY's session with VWAP and yesterday's close, the movers, breadth and a live board.
- [`scanner.py`](apps/scanner.py): a five-rule trend scanner, scored and ranked, with a trend-vs-momentum scatter.
- [`account_overview.py`](apps/account_overview.py): every funds figure the broker states, the day's P&L and an inline SVG of P&L by position.
- [`quote_recorder.py`](apps/quote_recorder.py): a `run()` loop that records ETF quotes to a CSV per day.
- [`strategy_desk.py`](apps/strategy_desk.py): a SPY pullback strategy with its own desk of reconciled figures, rules, levels and a timeline.
- [`apps/index-breadth/`](apps/index-breadth/): a plugin (`plugin.toml`, `main.py`, `lib/`) showing S&P 500 or Nasdaq-100 breadth. Copy the folder, keep its name equal to `name` in `plugin.toml`, and install it from the plugin panel.

## backtests/

- [`sma_crossover_costs.py`](backtests/sma_crossover_costs.py): AAPL daily crossover with real costs and slippage, filled at the next open.
- [`pairs_spy_qqq.py`](backtests/pairs_spy_qqq.py): a SPY / QQQ ratio trade, two instruments in one sealed result.
- [`daily_trend_15m_entries.py`](backtests/daily_trend_15m_entries.py): a daily filter over 15-minute entries that reads only daily bars already closed.
- [`walk_forward_logistic.py`](backtests/walk_forward_logistic.py): a numpy logistic model refit walk-forward, trained only on the past.
- [`compare_fill_assumptions.py`](backtests/compare_fill_assumptions.py): one limit strategy under "touch" and "through" fills, side by side.
