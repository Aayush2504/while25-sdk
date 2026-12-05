"""Index members from While25's constituent registry.

A pure file read — no engine round trip — of the same JSON the AI's
list_universe tool reads. Two layouts, checked in order:

  in-tree   $WHILE25_REGISTRY/universes             (a source checkout)
  bundled   while25/_universes                       (staged into the package
                                                      by the client's build)

Reference data, dated. It is the honest answer to "the S&P 500 members":
IBKR resolves contracts on demand and holds no catalogue, and a script that
hard-codes 500 tickers is stale the day it is written.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

_IN_TREE: "Path | None" = None    # a test may point this at a directory; else $WHILE25_REGISTRY/universes
_BUNDLED = Path(__file__).resolve().parent / "_universes"


def _registry(name: str) -> "Path | None":
    """A source checkout's registry folder: the platform's runtime sets
    WHILE25_REGISTRY; a pip install never does, and reads the bundled copy."""
    root = os.environ.get("WHILE25_REGISTRY")
    return Path(root, name) if root else None


def _dir() -> Path:
    for d in (_IN_TREE or _registry("universes"), _BUNDLED):
        if d and d.is_dir():
            return d
    raise RuntimeError(
        "no constituent registry found — expected "
        f"$WHILE25_REGISTRY/universes (source checkout) or {_BUNDLED} (bundled)"
    )


def universes() -> list[str]:
    """The index ids the registry holds, e.g. ['banknifty', 'ndx100', ...]."""
    return sorted(p.stem for p in _dir().glob("*.json"))


def universe(index: str) -> list[dict[str, str]]:
    """Members of `index`: [{"symbol", "name", "canonical_id"}, ...].

    Raises ValueError naming the ids that DO exist — never an empty list,
    which a script would read as "the index has no members".
    """
    key = str(index).strip().lower()
    path = _dir() / f"{key}.json"
    if not path.is_file():
        raise ValueError(
            f"no registry for index {index!r}; available: {', '.join(universes())}")
    doc = json.loads(path.read_text())
    return [dict(symbol=r["symbol"], name=r["name"], canonical_id=r["canonical_id"])
            for r in doc["rows"]]


def universe_info(index: str) -> dict[str, Any]:
    """The registry's own header for `index`: name, country, as_of, source, count."""
    key = str(index).strip().lower()
    path = _dir() / f"{key}.json"
    if not path.is_file():
        raise ValueError(
            f"no registry for index {index!r}; available: {', '.join(universes())}")
    doc = json.loads(path.read_text())
    return {k: doc[k] for k in ("index", "name", "country", "as_of", "source", "count")}
