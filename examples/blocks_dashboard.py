"""A whole panel described as WHAT to show — the terminal draws it.

Run this file in the Code panel, then place it as a custom panel. `ui.view` is
the layout's ONLY widget, so the view takes the panel's full height with no
caption — the panel IS this tree.

There is no HTML and no CSS here. The app pushes a dict of blocks and names
TONES ("money", "active", "attention"); the terminal renders them in the same
tiles, tables and badges its built-in panels use, formats every number, and
shows the absent marker for a value that is not known yet. Two apps written by
two people look like one terminal.
"""
import while25
from while25 import App, on, ui

ui.panel("blocks_dashboard", "Desk")
ui.layout(ui.view("main"))


class BlocksDashboard(App):
    id = "blocks_dashboard"

    @on.schedule(every="5s")
    def draw(self, ctx):
        positions = while25.portfolio.positions() or []

        # funds() is None when the broker has not stated them — Upstox refuses
        # the route outside its service hours. Pass that None straight through:
        # the terminal draws its absent marker, which is the honest reading.
        # Substituting 0 here would render a funded account as empty, and the
        # trader has no way to tell that apart from a real zero balance.
        funds = while25.portfolio.funds()

        while25.ui.push("main", {"blocks": [
            {"kind": "header", "title": "Desk", "stamp": "refreshes every 5s",
             "badges": [{"text": "live", "tone": "active"}]},
            {"kind": "tiles", "items": [
                {"label": "Open positions", "value": len(positions)},
                {"label": "Available margin", "tone": "money",
                 "value": None if funds is None else funds["margin_available"]},
            ]},
            {"kind": "section", "title": "Positions", "blocks": [
                {"kind": "table", "rows": positions[:12],
                 "columns": ["symbol", "quantity",
                             {"key": "pnl", "label": "P&L", "tone": "money"}]},
            ]},
        ]})
