"""A whole panel laid out in HTML, styled by the terminal.

Run this file in the Code panel, then place it as a custom panel. Because
`ui.html` is the layout's ONLY widget, the view takes the panel's full height
with no caption and no padding — the panel IS this page.

Prefer `ui.view` (see blocks_dashboard.py) unless the arrangement needs HTML.
When it does, you own the STRUCTURE and the terminal owns the LOOK: this file
writes no stylesheet at all. Every class here — `.page`, `.stack`, `.header`,
`.stamp`, `.tiles`, `.tile`, `.k`, `.v`, `.badge`, `.card`, `.num`, `.profit`,
`.loss`, `.muted` — comes from the terminal, so the panel matches every other
panel and follows a theme switch. A literal colour, a font, a shadow or an
emoji would be stripped by the renderer and reported in the console.

Scripts never run inside the frame (the sandbox has no script permission), so
every value is computed in Python and pushed as new markup.
"""
import while25
from while25 import App, on, ui

ui.panel("html_dashboard", "Desk (HTML)")
ui.layout(ui.html("view"))


def _row(pos: dict) -> str:
    pnl = pos.get("pnl")
    if pnl is None:
        shown, cls = "—", "muted"
    else:
        shown, cls = f"{pnl:,.2f}", ("profit" if pnl >= 0 else "loss")
    return (f"<tr><td>{pos.get('symbol', '—')}</td>"
            f"<td class='num'>{pos.get('quantity', '—')}</td>"
            f"<td class='num {cls}'>{shown}</td></tr>")


class HtmlDashboard(App):
    id = "html_dashboard"

    @on.schedule(every="5s")
    def draw(self, ctx):
        positions = while25.portfolio.positions() or []

        # Funds are ABSENT, not zero, when the broker has not stated them —
        # Upstox refuses the route outside its service hours. Rendering the
        # word rather than a number is the whole point: "0.00" over a funded
        # account is a lie the trader cannot see through, and this tile is
        # exactly where they would read it.
        funds = while25.portfolio.funds()
        if funds is None:
            margin, margin_cls = "Unavailable", "muted"
        elif funds["margin_available"] is None:
            # The venue states no such figure (Alpaca): a word, never 0.00.
            margin, margin_cls = "Not stated", "muted"
        else:
            margin, margin_cls = f"{funds['margin_available']:,.2f}", "num"

        rows = "".join(_row(p) for p in positions[:12]) or (
            "<tr><td colspan='3' class='muted'>No open positions</td></tr>")

        while25.ui.push("view", f"""
          <div class="page stack">
            <div class="header">
              <h3>Desk</h3>
              <span class="badge badge-active">live</span>
              <span class="stamp">refreshes every 5s</span>
            </div>

            <div class="tiles">
              <div class="tile">
                <div class="k">Open positions</div>
                <div class="v">{len(positions)}</div>
              </div>
              <div class="tile">
                <div class="k">Available margin</div>
                <div class="v {margin_cls}">{margin}</div>
              </div>
            </div>

            <div class="card">
              <table>
                <thead><tr><th>Symbol</th><th class="num">Qty</th><th class="num">P&L</th></tr></thead>
                <tbody>{rows}</tbody>
              </table>
            </div>
          </div>
        """)
