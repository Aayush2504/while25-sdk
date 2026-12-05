"""Typed input specs.

Declared on a module class; the platform renders them as a config dialog and
rejects out-of-range values BEFORE a run, rather than at line 40 of someone's
compute.
"""
import math
from dataclasses import dataclass, field
from typing import Any


class InputSpec:
    name: str

    def validate(self, value: Any) -> Any:  # pragma: no cover - interface
        raise NotImplementedError

    def describe(self) -> dict[str, Any]:  # pragma: no cover - interface
        raise NotImplementedError


@dataclass
class Int(InputSpec):
    name: str
    default: int = 0
    minimum: int | None = None
    maximum: int | None = None
    # The increment the platform's config dialog steps by, matching what native
    # indicators declare. Absent means the dialog picks a sensible default.
    step: int | None = None
    label: str = ""

    def __post_init__(self) -> None:
        # A default outside its own bounds is a declaration bug; catching it
        # here beats catching it at run time when nobody is looking at the file.
        self.validate(self.default)

    def validate(self, value: Any) -> int:
        try:
            v = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{self.name}: {value!r} is not a whole number")
        if self.minimum is not None and v < self.minimum:
            raise ValueError(f"{self.name}: {v} is below the minimum {self.minimum}")
        if self.maximum is not None and v > self.maximum:
            raise ValueError(f"{self.name}: {v} is above the maximum {self.maximum}")
        return v

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "type": "int", "default": self.default,
                "minimum": self.minimum, "maximum": self.maximum,
                "step": self.step, "label": self.label or self.name}


@dataclass
class Float(InputSpec):
    name: str
    default: float = 0.0
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    label: str = ""

    def __post_init__(self) -> None:
        self.validate(self.default)

    def validate(self, value: Any) -> float:
        try:
            v = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{self.name}: {value!r} is not a number")
        # NaN and infinity parse as floats and slip past both bounds, because
        # every comparison with NaN is False: "nan" went through as a valid
        # length and the indicator drew nothing (2026-09-19).
        if not math.isfinite(v):
            raise ValueError(f"{self.name}: {value!r} is not a finite number")
        if self.minimum is not None and v < self.minimum:
            raise ValueError(f"{self.name}: {v} is below the minimum {self.minimum}")
        if self.maximum is not None and v > self.maximum:
            raise ValueError(f"{self.name}: {v} is above the maximum {self.maximum}")
        return v

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "type": "float", "default": self.default,
                "minimum": self.minimum, "maximum": self.maximum,
                "step": self.step, "label": self.label or self.name}


@dataclass
class Bool(InputSpec):
    name: str
    default: bool = False
    # What the platform's settings form calls it. Every input type takes one
    # (2026-10-17): a Start or Deploy window names each field, and only Int and
    # Float could be named anything but their key.
    label: str = ""

    def validate(self, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return bool(value)

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "type": "bool", "default": self.default,
                "label": self.label or self.name}


@dataclass
class Str(InputSpec):
    name: str
    default: str = ""
    label: str = ""

    def validate(self, value: Any) -> str:
        return "" if value is None else str(value)

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "type": "str", "default": self.default,
                "label": self.label or self.name}


@dataclass
class Enum(InputSpec):
    name: str
    choices: list[str] = field(default_factory=list)
    default: str = ""
    label: str = ""

    def __post_init__(self) -> None:
        if self.default and self.default not in self.choices:
            raise ValueError(
                f"{self.name}: default {self.default!r} is not one of {self.choices}")

    def validate(self, value: Any) -> str:
        v = str(value)
        if v not in self.choices:
            raise ValueError(f"{self.name}: {v!r} is not one of {self.choices}")
        return v

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "type": "enum", "default": self.default,
                "choices": list(self.choices), "label": self.label or self.name}


@dataclass
class Symbol(InputSpec):
    name: str
    default: str = ""
    label: str = ""

    def validate(self, value: Any) -> str:
        v = str(value or "").strip()
        if not v:
            raise ValueError(f"{self.name}: a symbol is required")
        return v

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "type": "symbol", "default": self.default,
                "label": self.label or self.name}


def spec_from_description(d: dict[str, Any]) -> InputSpec | None:
    """Rebuild an input spec from its own describe() output.

    The platform's runtime holds no module classes, only the registry's
    descriptions of them, yet it has to judge a value BEFORE it answers the
    chart. Rebuilding the spec lets it run the very same validate() the worker
    runs, rather than a second copy of the rules that could drift. None for a
    type this build does not know, which the caller then leaves unchecked.
    """
    kind = d.get("type")
    name = d.get("name") or ""
    if not name:
        return None
    try:
        if kind == "int":
            return Int(name, d.get("default", 0), d.get("minimum"), d.get("maximum"))
        if kind == "float":
            return Float(name, d.get("default", 0.0), d.get("minimum"), d.get("maximum"))
        if kind == "bool":
            return Bool(name, d.get("default", False))
        if kind == "str":
            return Str(name, d.get("default", ""))
        if kind == "enum":
            return Enum(name, list(d.get("choices") or []), d.get("default", ""))
        if kind == "symbol":
            return Symbol(name, d.get("default", ""))
    except (TypeError, ValueError):
        # A description that no longer rebuilds is a registry problem, not the
        # user's value; the worker still applies the real spec on its own.
        return None
    return None


def check_values(descriptions: list[dict[str, Any]], raw: dict[str, Any]) -> list[str]:
    """Every declared input in `raw` that its own spec refuses, as messages.

    Empty means every value the caller sent is acceptable. An input the
    caller did not send takes its declared default later and is not judged
    here; an undeclared key rides through untouched, as it does in the worker.
    """
    problems: list[str] = []
    for d in descriptions or []:
        if not isinstance(d, dict) or d.get("name") not in (raw or {}):
            continue
        spec = spec_from_description(d)
        if spec is None:
            continue
        try:
            spec.validate(raw[d["name"]])
        except ValueError as exc:
            problems.append(str(exc))
    return problems
