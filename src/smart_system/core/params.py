"""Framework-free parameter declaration, validation and snapshots.

The kernel defines the mechanism only.  Concrete parameter definitions live
in ``app.domain.params``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class ParamSpec:
    code: str
    label: str
    kind: str  # int | float | time | str
    default: str
    minimum: int | float | None = None
    maximum: int | float | None = None
    unit: str = ""

    def describe(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "label": self.label,
            "kind": self.kind,
            "default": self.default,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "unit": self.unit,
        }


@dataclass(frozen=True, slots=True)
class ConsistencyRule:
    code: str
    message: str
    predicate: Callable[["ParamSet"], bool]


def _format_time(parsed: datetime) -> str:
    return parsed.strftime("%H:%M")


def validate_value(spec: ParamSpec, raw: Any) -> str:
    """Validate and normalise one value; raise ``ValueError`` on failure."""

    spec_kind = spec.kind
    if spec_kind == "int":
        try:
            value: int | float = int(str(raw).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{spec.label} must be an integer") from exc
    elif spec_kind == "float":
        try:
            value = float(str(raw).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{spec.label} must be a number") from exc
    elif spec_kind == "time":
        text = str(raw).strip()
        try:
            parsed = datetime.strptime(text, "%H:%M")
        except ValueError as exc:
            raise ValueError(f"{spec.label} must use HH:MM") from exc
        return _format_time(parsed)
    elif spec_kind == "str":
        value = "" if raw is None else str(raw)
        length = len(value)
        if spec.minimum is not None and length < spec.minimum:
            raise ValueError(f"{spec.label} must have at least {spec.minimum} characters")
        if spec.maximum is not None and length > spec.maximum:
            raise ValueError(f"{spec.label} must have at most {spec.maximum} characters")
        return value
    else:
        raise ValueError(f"Unsupported parameter kind: {spec_kind}")

    if spec.minimum is not None and value < spec.minimum:
        raise ValueError(f"{spec.label} must be >= {spec.minimum}")
    if spec.maximum is not None and value > spec.maximum:
        raise ValueError(f"{spec.label} must be <= {spec.maximum}")
    if spec_kind == "int":
        return str(int(value))
    return str(value)


class ParamSet:
    """Immutable view over a validated set of parameters."""

    __slots__ = ("_specs", "_index", "_values")

    def __init__(
        self,
        specs: Sequence[ParamSpec],
        values: Mapping[str, Any] | None = None,
    ) -> None:
        index: dict[str, ParamSpec] = {}
        for spec in specs:
            if spec.code in index:
                raise ValueError(f"Duplicate parameter code: {spec.code}")
            index[spec.code] = spec
        supplied = values or {}
        merged: dict[str, str] = {}
        for code, spec in index.items():
            raw = supplied.get(code, spec.default)
            merged[code] = validate_value(spec, raw)
        self._specs = tuple(index.values())
        self._index = index
        self._values = merged

    @property
    def specs(self) -> tuple[ParamSpec, ...]:
        return self._specs

    def spec(self, code: str) -> ParamSpec:
        try:
            return self._index[code]
        except KeyError as exc:
            raise KeyError(f"Unknown parameter: {code}") from exc

    def int(self, code: str) -> int:
        if self.spec(code).kind != "int":
            raise TypeError(f"{code} is not an integer parameter")
        return int(self._values[code])

    def float(self, code: str) -> float:
        if self.spec(code).kind != "float":
            raise TypeError(f"{code} is not a float parameter")
        return float(self._values[code])

    def text(self, code: str) -> str:
        return self._values[code]

    def snapshot(self) -> dict[str, str]:
        return dict(self._values)

    def overridden(self, **overrides: Any) -> "ParamSet":
        values = dict(self._values)
        for code, value in overrides.items():
            key = code.replace("__", ".")
            if key not in self._index:
                raise KeyError(f"Unknown parameter: {key}")
            values[key] = str(value)
        return ParamSet(self._specs, values)

    def as_list(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for spec in self._specs:
            item = spec.describe()
            item["value"] = self._values[spec.code]
            items.append(item)
        return items

    def check_consistency(self, rules: Sequence[ConsistencyRule]) -> list[str]:
        return [rule.message for rule in rules if not rule.predicate(self)]

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ParamSet) and self._values == other._values

    def __repr__(self) -> str:  # pragma: no cover - diagnostic
        return f"ParamSet({len(self._values)} values)"
