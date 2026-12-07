"""Data models and project loading for woodcut."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Mapping, Optional

Grain = str
GRAIN_CHOICES = ("length", "width", "none")
_GRAIN_ALIASES = {
    "long": "length",
    "length": "length",
    "along length": "length",
    "grain length": "length",
    "width": "width",
    "cross": "width",
    "along width": "width",
    "grain width": "width",
    "none": "none",
    "any": "none",
    "ignore": "none",
}


class ValidationError(ValueError):
    """Raised when project input is missing or physically impossible."""


def _as_positive_float(value: Any, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a number, got {value!r}") from None
    if not math.isfinite(number) or number <= 0:
        raise ValidationError(f"{label} must be greater than zero, got {value!r}")
    return number


def _as_nonnegative_float(value: Any, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a number, got {value!r}") from None
    if not math.isfinite(number) or number < 0:
        raise ValidationError(f"{label} must be zero or greater, got {value!r}")
    return number


def _as_quantity(value: Any, label: str) -> int:
    if isinstance(value, bool):
        raise ValidationError(f"{label} must be a whole number, got {value!r}")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        try:
            value = int(str(value).strip())
        except (TypeError, ValueError):
            raise ValidationError(
                f"{label} must be a whole number, got {value!r}"
            ) from None
    if value < 1:
        raise ValidationError(f"{label} must be at least 1, got {value!r}")
    return value


def _as_optional_quantity(value: Any, label: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"", "unlimited", "inf", "infinite", "none"}:
            return None
    return _as_quantity(value, label)


def normalize_grain(value: Any, label: str) -> str:
    if value is None:
        return "none"
    text = str(value).strip().lower()
    normalized = _GRAIN_ALIASES.get(text)
    if normalized is None:
        choices = ", ".join(GRAIN_CHOICES)
        raise ValidationError(f"{label} must be one of {choices}, got {value!r}")
    return normalized


def _as_name(value: Any, label: str) -> str:
    text = str(value if value is not None else "").strip()
    if not text:
        raise ValidationError(f"{label} must not be blank")
    return text


@dataclass(frozen=True)
class Part:
    """A finished rectangle that must be cut from a board.

    ``length`` and ``width`` are the finished dimensions. ``grain`` says
    which dimension must follow the board's grain: ``length``, ``width``, or
    ``none`` for either orientation.
    """

    name: str
    length: float
    width: float
    thickness: float
    quantity: int = 1
    grain: str = "none"
    material: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _as_name(self.name, "part name"))
        object.__setattr__(self, "length", _as_positive_float(self.length, "part length"))
        object.__setattr__(self, "width", _as_positive_float(self.width, "part width"))
        object.__setattr__(
            self, "thickness", _as_positive_float(self.thickness, "part thickness")
        )
        object.__setattr__(self, "quantity", _as_quantity(self.quantity, "part quantity"))
        object.__setattr__(self, "grain", normalize_grain(self.grain, "part grain"))
        object.__setattr__(self, "material", str(self.material or "").strip())

    @property
    def area(self) -> float:
        return self.length * self.width

    def label(self, instance: int) -> str:
        if self.quantity == 1:
            return self.name
        return f"{self.name} #{instance}"


@dataclass(frozen=True)
class Board:
    """A rectangular board available for cutting.

    ``quantity=None`` means unlimited. ``price`` is the price of one board;
    when omitted the optimizer compares boards by area instead.
    """

    name: str
    length: float
    width: float
    thickness: float
    quantity: Optional[int] = None
    price: Optional[float] = None
    grain: str = "length"

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _as_name(self.name, "board name"))
        object.__setattr__(self, "length", _as_positive_float(self.length, "board length"))
        object.__setattr__(self, "width", _as_positive_float(self.width, "board width"))
        object.__setattr__(
            self, "thickness", _as_positive_float(self.thickness, "board thickness")
        )
        object.__setattr__(
            self, "quantity", _as_optional_quantity(self.quantity, "board quantity")
        )
        if self.price is not None:
            object.__setattr__(
                self, "price", _as_nonnegative_float(self.price, "board price")
            )
        object.__setattr__(self, "grain", normalize_grain(self.grain, "board grain"))

    @property
    def area(self) -> float:
        return self.length * self.width

    @property
    def unit_cost(self) -> float:
        return self.price if self.price is not None else self.area


@dataclass
class Project:
    """A complete cut-list request."""

    parts: List[Part]
    boards: List[Board]
    kerf: float = 0.125
    units: str = "in"
    source: str = "<memory>"

    def __post_init__(self) -> None:
        self.parts = list(self.parts)
        self.boards = list(self.boards)
        if not self.parts:
            raise ValidationError("project must contain at least one part")
        if not self.boards:
            raise ValidationError("project must contain at least one board")
        self.kerf = _as_nonnegative_float(self.kerf, "kerf")
        self.units = _as_name(self.units, "units")
        names = [board.name for board in self.boards]
        if len(set(names)) != len(names):
            raise ValidationError("board names must be unique")

    @property
    def part_count(self) -> int:
        return sum(part.quantity for part in self.parts)


def project_from_mapping(data: Mapping[str, Any], source: str = "<memory>") -> Project:
    if not isinstance(data, Mapping):
        raise ValidationError("project JSON must be an object")

    raw_parts = data.get("parts")
    raw_boards = data.get("boards")
    if not isinstance(raw_parts, list) or not raw_parts:
        raise ValidationError("project JSON must include a non-empty 'parts' list")
    if not isinstance(raw_boards, list) or not raw_boards:
        raise ValidationError("project JSON must include a non-empty 'boards' list")

    parts: List[Part] = []
    for index, raw in enumerate(raw_parts):
        if not isinstance(raw, Mapping):
            raise ValidationError(f"parts[{index}] must be an object")
        try:
            parts.append(
                Part(
                    name=raw.get("name", ""),
                    length=raw.get("length"),
                    width=raw.get("width"),
                    thickness=raw.get("thickness"),
                    quantity=raw.get("quantity", 1),
                    grain=raw.get("grain", "none"),
                    material=raw.get("material", ""),
                )
            )
        except ValidationError as exc:
            raise ValidationError(f"parts[{index}]: {exc}") from None

    boards: List[Board] = []
    for index, raw in enumerate(raw_boards):
        if not isinstance(raw, Mapping):
            raise ValidationError(f"boards[{index}] must be an object")
        try:
            boards.append(
                Board(
                    name=raw.get("name", ""),
                    length=raw.get("length"),
                    width=raw.get("width"),
                    thickness=raw.get("thickness"),
                    quantity=raw.get("quantity"),
                    price=raw.get("price"),
                    grain=raw.get("grain", "length"),
                )
            )
        except ValidationError as exc:
            raise ValidationError(f"boards[{index}]: {exc}") from None

    return Project(
        parts=parts,
        boards=boards,
        kerf=data.get("kerf", 0.125),
        units=data.get("units", "in"),
        source=source,
    )


def load_project(path: str | Path) -> Project:
    """Load and validate a project JSON file."""

    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValidationError(f"cannot read {file_path}: {exc}") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError(
            f"{file_path} is not valid JSON (line {exc.lineno}, column {exc.colno})"
        ) from None
    return project_from_mapping(data, source=str(file_path))
