"""A worked example.

Declares a panel, then refreshes it on a cadence. It needs no market
subscription at all — a schedule is a first-class way to be woken.
"""
import while25
from while25 import App, on, ui

from lib.mood import describe

ui.panel("sensex_pulse", label="Sensex Pulse")
ui.layout(
    ui.row(ui.metric("level"), ui.metric("chg"), ui.metric("mood")),
    ui.chart("series"),
    ui.table("headlines"),
)


class SensexPulse(App):
    id = "sensex_pulse"
    label = "Sensex Pulse"
    version = "1.0.0"

    def on_start(self, ctx):
        # Instance state, not module-level: a module is restarted without the
        # file being re-imported, so anything at module scope would survive a
        # stop/start and carry stale values into the new run.
        self.history: list[float] = []
        while25.log("sensex-pulse started")

    @on.schedule(every="10m")
    def refresh(self, ctx):
        level = 81_234.5          # replace with while25.quote(...)
        change = 0.42

        self.history.append(level)
        del self.history[:-60]    # bounded: an unbounded list is a slow leak

        while25.ui.push("level", level)
        while25.ui.push("chg", f"{change:+.2f}%")
        while25.ui.push("mood", describe(change))
        while25.ui.push("series", self.history)
        while25.ui.push("headlines", [{"headline": "example", "at": "now"}])
