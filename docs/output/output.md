---
title: "Output"
description: "Logging, the console, and a module's messages to the platform."
---

> Read this page on the While25 docs site: [www.while25.com/docs/output/output](https://www.while25.com/docs/output/output)

```python
while25.log("something happened")            # the console
while25.notify("RSI crossed 70")             # a notice to the trader
while25.chart.plot("sma", values, times)     # a series on the price chart
while25.ui.push("results", rows)             # a table / chart / backtest in your app's own panel
```

Your app's own panel is the one place results show. `while25.viz` is not displayed anywhere —
a call only prints a console line saying so.

`while25.notify(message, *, title="", level="info", symbol="")` tells the
trader: a notice on screen, kept in the Monitors panel's Notices list. Any
kind of module may call it; it returns nothing and never raises.
`level` is `"info"`, `"warn"` or `"error"` (anything else goes as `"info"` and
the console says so); `warn` and `error` stay on screen longer and are also
kept in the app's Warnings & errors list. `title` is a short heading (120
characters), `message` holds 2,000, `symbol` is the instrument it is about.
A module may send 10 at once, then one every 2 seconds; past that they are
dropped and the console says how many. In a one-off Run the notice is printed
to the console and not sent.

While no While25 window is in front, each notice is also a notification from
the computer itself (on Windows, a Windows notification), with its sound. Your
script decides when: the app adds no spacing of its own. The Monitors panel
has a tick for the notifications and one for the sound, both on at first.
Every notice is also kept in the log on this computer (see "Monitors").

`while25.log(message, level="info")` writes one console line; `level` is
`"info"`, `"warn"` or `"error"`, and a line over 8 MiB is cut and says so.
`while25.chart.plot(name, values, times, overlay=True)` puts a series on the
price chart; `while25.chart.draw(name, tool_type, anchors, config=, style=,
label=)` puts a drawing on it — `anchors` is a list of `(time_ms, price)`
pairs — with `hline(name, price)`, `trendline(name, t1, p1, t2, p2)`,
`box(name, t1, p1, t2, p2)` and `label(name, time_ms, price, text)` as the
usual shapes, `erase(name="")` to remove one drawing or every one the module
made, and `tools()` for every tool type the chart knows. Drawing a name again
replaces that drawing; a bad anchor or tool type is reported in the console,
never raised. `while25.ui.push(slot, value)` is dropped with a console
warning for a slot the layout did not declare or a value that is not JSON;
one message to the platform may be at most 16 MiB.

Output has a budget, per module. `print` and `while25.log` together may send
100 lines (256 KiB) a second, in bursts of up to 1,000 lines (1 MiB); past it
lines are dropped and the console says how many, once a second. A plot, a
drawing, an indicator or a `ui.push` slot updates at most 10 times a second,
newest value wins, and the last value always arrives. Orders, data calls and
signals are never counted, so printing in a loop slows nothing but the
console. A message the platform cannot handle (`while25.log(msg,
logging.WARNING)`, say: the level must be a word) is dropped with an error
line naming why; the module keeps running.
