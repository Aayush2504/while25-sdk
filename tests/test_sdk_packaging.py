"""The properties that make `pip install while25` worth doing.

These are not style checks. Each one guards a promise the README makes to
someone who does not have the platform.
"""
import ast
import sys

import tomllib
from pathlib import Path

import while25

REPO = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((REPO / "pyproject.toml").read_text())
#: What the SDK may import: the standard library, itself, and the optional
#: `report` extras (imported only by while25.report).
ALLOWED = set(sys.stdlib_module_names) | {"while25", "reportlab", "matplotlib", "pandas"}


def test_the_sdk_has_no_runtime_dependencies():
    # The whole point: an author can write and unit-test a strategy on a plain
    # Python install. One dependency here and that stops being true.
    assert PYPROJECT["project"]["dependencies"] == []


def test_the_sdk_still_declares_nothing():
    """Adding to the runtime's environment must never leak into the SDK's own
    dependency list — `pip install while25` staying dependency-free is what lets
    an author unit-test a strategy without the platform."""
    assert PYPROJECT["project"]["dependencies"] == []


def test_the_sdk_never_imports_the_runtime():
    # The runtime imports `while25`, never the other way round. A single stray
    # import would make the published package unusable off-platform — and would
    # do it silently, because it would keep working in-tree. So the SDK may
    # import nothing but ALLOWED: no runtime package needs naming here.
    for path in (REPO / "while25").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            for name in names:
                assert name.split(".")[0] in ALLOWED, f"{path.name} imports {name}"


def test_only_the_sdk_is_packaged():
    # Shipping the runtime would drag protobuf and generated stubs into an install
    # nobody writing a strategy has a use for.
    assert PYPROJECT["tool"]["setuptools"]["packages"] == ["while25"]


def test_the_declared_version_matches_the_package():
    # Two places to bump is one place to forget; this is the check that catches
    # a release whose metadata disagrees with its code.
    assert PYPROJECT["project"]["version"] == while25.SDK_VERSION


def test_the_readme_the_package_ships_actually_exists():
    readme = REPO / PYPROJECT["project"]["readme"]
    assert readme.is_file()
    assert "pip install while25" in readme.read_text()


def test_everything_the_readme_imports_is_exported():
    # A README example that does not import is worse than no README.
    for name in ("Strategy", "Indicator", "Monitor", "App", "on", "ui", "inputs"):
        assert hasattr(while25, name), f"README uses while25.{name}"
        assert name in while25.__all__


def test_the_readme_strategy_example_works():
    from while25 import Strategy, on

    class MeanReversion(Strategy):
        id = "mean_reversion"
        label = "Mean Reversion"
        version = "1.0.0"

        @on.bar("EQ:US:AAPL", interval="5m")
        def on_bar(self, ctx, bar):
            if bar["close"] < bar["open"]:
                ctx.log(f"down bar at {bar['close']}")

    subs = MeanReversion.subscriptions()
    assert [s.source for s in subs] == ["bar"]
    assert subs[0].args["symbol"] == "EQ:US:AAPL"
    assert subs[0].args["interval"] == "5m"


def test_the_readme_inputs_example_works():
    from while25 import Strategy
    from while25.inputs import Float, Int, Symbol

    class Breakout(Strategy):
        id = "breakout"
        # Imported directly on purpose: inside a class body the `inputs`
        # attribute shadows the module, so `inputs.Int` raises NameError. The
        # README says so because this test found it.
        inputs = [
            Int("length", default=20, minimum=2, maximum=200),
            Float("threshold", default=1.5),
            Symbol("instrument"),
        ]

    assert [i.name for i in Breakout.inputs] == ["length", "threshold", "instrument"]


def test_the_readme_panel_example_works():
    from while25 import App, on, ui

    ui.reset()
    ui.panel("sensex_pulse", label="Sensex Pulse")
    ui.layout(
        ui.row(ui.metric("level"), ui.metric("chg")),
        ui.table("headlines"),
    )

    class SensexPulse(App):
        id = "sensex_pulse"

        @on.schedule(every="10m")
        def refresh(self, ctx):
            ctx.ui.push("level", 81_234.5)

    declared = ui.take_declaration()
    assert declared.panel_id == "sensex_pulse"
    assert ui.declared_slots(declared) == {"level", "chg", "headlines"}
    assert [s.source for s in SensexPulse.subscriptions()] == ["schedule"]


def test_the_readme_testing_example_works():
    # The README tells authors they can unit-test a module with a fake ctx. If
    # that stops being true the SDK's main selling point is a lie.
    from while25 import Strategy, on

    class MeanReversion(Strategy):
        id = "mr"

        @on.bar("EQ:US:AAPL", interval="5m")
        def on_bar(self, ctx, bar):
            if bar["close"] < bar["open"]:
                ctx.log(f"down bar at {bar['close']}")

    seen = []

    class FakeCtx:
        params: dict = {}

        def log(self, msg, level="info"):
            seen.append(msg)

    MeanReversion().on_bar(FakeCtx(), {"open": 2.0, "close": 1.0})
    assert seen == ["down bar at 1.0"]


def test_package_data_declares_the_cost_schedules():
    # backtest._dir() reads while25/_costs/**/*.json first; a pip-installed
    # while25 carries them only if package-data names both levels.
    data = PYPROJECT["tool"]["setuptools"]["package-data"]["while25"]
    assert "_costs/*.json" in data and "_costs/brokers/*.json" in data


def test_package_data_declares_the_universes():
    # universes._dir() falls back to while25/_universes; a pip install carries
    # it only if package-data names it.
    assert "_universes/*.json" in PYPROJECT["tool"]["setuptools"]["package-data"]["while25"]


def test_the_cost_and_universe_registries_load():
    # Bundled in a pip install, $WHILE25_REGISTRY in the platform's source tree:
    # either way a cost lookup and universe() have data to read.
    from while25 import backtest, universe, universes
    assert backtest._schedules()
    assert universes() and universe(universes()[0])
