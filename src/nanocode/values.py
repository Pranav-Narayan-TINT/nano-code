"""Runtime value types, formatting, and conversion helpers for NanoCode."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from .ast_nodes import Param, Stmt
    from .interpreter import Environment


@dataclass(slots=True)
class NanoFunction:
    """A first-class NanoCode user-defined function or closure."""

    name: str
    params: list[Param]
    body: list[Stmt]
    closure: Environment
    defaults: dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:
        return f"<fn {self.name}>"


@dataclass(slots=True)
class NanoBuiltin:
    """A built-in or host-registered callable exposed to NanoCode."""

    name: str
    func: Callable[..., Any]
    doc: str = ""

    def __repr__(self) -> str:
        return f"<builtin {self.name}>"


@dataclass(frozen=True, slots=True)
class NanoRange:
    """An integer range ``start..end`` (start inclusive, end exclusive)."""

    start: int
    end: int
    step: int = 1

    def __iter__(self):
        return iter(range(self.start, self.end, self.step))

    def __len__(self) -> int:
        return len(range(self.start, self.end, self.step))

    def __contains__(self, item: object) -> bool:
        if isinstance(item, bool) or not isinstance(item, int):
            return False
        return item in range(self.start, self.end, self.step)

    def to_list(self) -> list[int]:
        return list(range(self.start, self.end, self.step))

    def __repr__(self) -> str:
        if self.step == 1:
            return f"{self.start}..{self.end}"
        return f"range({self.start}, {self.end}, {self.step})"


@dataclass(slots=True)
class NanoModule:
    """Namespace object representing an imported NanoCode module."""

    name: str
    exports: dict[str, Any]
    path: str | None = None

    def __repr__(self) -> str:
        return f"<module {self.name}>"


def is_truthy(value: Any) -> bool:
    """Return NanoCode truthiness of a runtime value."""
    if value is None or value is False:
        return False
    if value is True:
        return True
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, (str, list, dict, NanoRange)):
        return len(value) > 0
    return True


def is_number(value: Any) -> bool:
    """Return True if *value* is an ``int`` or ``float`` (excluding ``bool``)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def nano_type_name(value: Any) -> str:
    """Return the canonical NanoCode type name for a runtime value."""
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "map"
    if isinstance(value, NanoRange):
        return "range"
    if isinstance(value, (NanoFunction, NanoBuiltin)):
        return "fn"
    if isinstance(value, NanoModule):
        return "module"
    return type(value).__name__


def format_value(value: Any, *, repr_strings: bool = False) -> str:
    """Format a NanoCode runtime value for ``print`` or ``str()``."""
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return repr(value) if repr_strings else value
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        inner = ", ".join(format_value(v, repr_strings=True) for v in value)
        return f"[{inner}]"
    if isinstance(value, dict):
        inner = ", ".join(
            f"{format_value(k, repr_strings=True)}: {format_value(v, repr_strings=True)}"
            for k, v in value.items()
        )
        return "{" + inner + "}"
    if isinstance(value, NanoRange):
        return repr(value)
    if isinstance(value, (NanoFunction, NanoBuiltin, NanoModule)):
        return repr(value)
    return str(value)


def values_equal(left: Any, right: Any) -> bool:
    """Compare two NanoCode values for equality without Python's bool==int quirk."""
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    return left == right
