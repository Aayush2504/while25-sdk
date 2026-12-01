# Example plugins

Copy a directory, rename it (the folder name must match `name` in
`plugin.toml`), and install it from the terminal.

- **`trend_significance.py`** — an indicator: an OLS line through the last N
  closes, its slope divided by its own standard error, drawn as a histogram
  around zero with the +/-2 line shaded. Shows the indicator surface —
  `plots` / `levels` / `bands`, a declared `warmup`, and the series arriving
  on `while25.bars` — and keeps its arithmetic in plain functions so the
  maths can be tested without a chart.
- **`sensex-pulse/`** — a scheduled app with its own panel and a vendored
  `lib/`. Shows the whole surface: declaration, cadence, slot pushes, and
  cross-file imports without a packaging step.
- **`blocks_dashboard.py`** — a whole panel as a `ui.view` block tree: the app
  says WHAT to show and names tones, the terminal draws it. No HTML, no CSS.
  Start here for any dashboard.
- **`html_dashboard.py`** — the same desk laid out in HTML with the terminal's
  own classes and no stylesheet, for when the arrangement needs markup.

Everything here runs on `pip install while25` alone, so you can unit-test a
plugin before the terminal ever sees it.
