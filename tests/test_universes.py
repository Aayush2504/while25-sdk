"""while25.universe(): a file read of the constituent registry, never a guess."""
import sys

import pytest

import while25
import while25.universes  # noqa: F401 — the package exports a FUNCTION named universes

U = sys.modules["while25.universes"]


def test_lists_the_registries_that_exist():
    ids = while25.universes()
    assert "nifty50" in ids and "sp500" in ids
    assert ids == sorted(ids)


def test_members_carry_symbol_name_and_canonical_id():
    rows = while25.universe("nifty50")
    assert len(rows) == 50
    reliance = next(r for r in rows if r["symbol"] == "RELIANCE")
    assert reliance["canonical_id"] == "EQ:IN:RELIANCE"
    assert reliance["name"]
    assert set(rows[0]) == {"symbol", "name", "canonical_id"}


def test_index_lookup_is_case_insensitive():
    assert while25.universe("SP500")[0]["canonical_id"].startswith("EQ:US:")


def test_an_unknown_index_raises_and_names_what_exists():
    with pytest.raises(ValueError, match="no registry for index 'ftse100'; available: .*nifty50"):
        while25.universe("ftse100")


def test_info_is_the_registry_header_dated_and_sourced():
    info = while25.universe_info("banknifty")
    assert info["count"] == len(while25.universe("banknifty"))
    assert info["country"] == "IN"
    assert info["as_of"].count("-") == 2
    assert info["source"].startswith("https://")


def test_bundled_layout_is_the_fallback(tmp_path, monkeypatch):
    # No in-tree registry → the copy staged inside the package is read.
    monkeypatch.setattr(U, "_IN_TREE", tmp_path / "missing")
    bundled = tmp_path / "_universes"
    bundled.mkdir()
    (bundled / "tiny.json").write_text(
        '{"index":"tiny","name":"Tiny","country":"US","as_of":"2026-01-01","source":"x","count":1,'
        '"rows":[{"symbol":"A","name":"A Inc","canonical_id":"EQ:US:A"}]}')
    monkeypatch.setattr(U, "_BUNDLED", bundled)
    assert while25.universes() == ["tiny"]
    assert while25.universe("tiny") == [{"symbol": "A", "name": "A Inc", "canonical_id": "EQ:US:A"}]


def test_no_registry_anywhere_says_where_it_looked(tmp_path, monkeypatch):
    monkeypatch.setattr(U, "_IN_TREE", tmp_path / "a")
    monkeypatch.setattr(U, "_BUNDLED", tmp_path / "b")
    with pytest.raises(RuntimeError, match="no constituent registry found"):
        while25.universes()
