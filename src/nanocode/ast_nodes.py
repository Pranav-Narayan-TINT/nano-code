"""Abstract Syntax Tree (AST) node definitions for NanoCode."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from typing import Any

from .errors import SourceSpan


@dataclass(slots=True)
class Node:
    """Base class for all AST nodes."""

    span: SourceSpan = field(default_factory=SourceSpan, repr=False, kw_only=True)


# ---------------------------------------------------------------------------
# Program & Statements
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class Program(Node):
    """Root AST node containing top-level statements."""

    statements: list[Stmt]


class Stmt(Node):
    """Base marker class for statements."""


@dataclass(slots=True)
class LetStmt(Stmt):
    """Variable declaration: ``let name = value``."""

    name: str
    value: Expr


@dataclass(slots=True)
class AssignStmt(Stmt):
    """Variable assignment: ``name = value`` or ``name += value``."""

    name: str
    operator: str
    value: Expr


@dataclass(slots=True)
class IndexAssignStmt(Stmt):
    """Index assignment: ``target[index] = value``."""

    target: Expr
    index: Expr
    operator: str
    value: Expr


@dataclass(slots=True)
class AttrAssignStmt(Stmt):
    """Attribute assignment: ``target.attr = value``."""

    target: Expr
    attr: str
    operator: str
    value: Expr


@dataclass(slots=True)
class Param:
    """Function parameter definition with optional default value."""

    name: str
    default: Expr | None = None
    span: SourceSpan = field(default_factory=SourceSpan)


@dataclass(slots=True)
class FnDeclStmt(Stmt):
    """Function declaration: ``fn name(params...) body... end``."""

    name: str
    params: list[Param]
    body: list[Stmt]


@dataclass(slots=True)
class GiveStmt(Stmt):
    """Return statement: ``give expr`` or bare ``give``."""

    value: Expr | None = None


@dataclass(slots=True)
class PrintStmt(Stmt):
    """Output statement: ``print expr, ...``."""

    args: list[Expr]


@dataclass(slots=True)
class IfBranch:
    """A single ``if`` or ``elif``/``else if`` branch."""

    condition: Expr
    body: list[Stmt]
    span: SourceSpan = field(default_factory=SourceSpan)


@dataclass(slots=True)
class IfStmt(Stmt):
    """Conditional statement: ``if ... elif/else if ... else ... end``."""

    branches: list[IfBranch]
    else_body: list[Stmt] | None = None


@dataclass(slots=True)
class LoopStmt(Stmt):
    """Conditional or infinite loop: ``loop [cond] body... end``."""

    condition: Expr | None
    body: list[Stmt]


@dataclass(slots=True)
class RepeatCountStmt(Stmt):
    """Counted loop: ``repeat count [as index_var] body... end``."""

    count: Expr
    index_var: str | None
    body: list[Stmt]


@dataclass(slots=True)
class RepeatEachStmt(Stmt):
    """Collection loop: ``repeat item in iterable body... end``."""

    item_var: str
    iterable: Expr
    body: list[Stmt]


@dataclass(slots=True)
class StopStmt(Stmt):
    """Break statement inside a loop: ``stop``."""


@dataclass(slots=True)
class SkipStmt(Stmt):
    """Continue statement inside a loop: ``skip``."""


@dataclass(slots=True)
class UseStmt(Stmt):
    """Module import statement: ``use "mod.nano" [as alias]`` or ``use py.math [as m]``."""

    target: str
    is_python: bool
    alias: str | None = None


@dataclass(slots=True)
class ExprStmt(Stmt):
    """Expression evaluated as a statement."""

    expression: Expr


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------


class Expr(Node):
    """Base marker class for expressions."""


@dataclass(slots=True)
class LiteralExpr(Expr):
    """Literal value: int, float, str, bool, or none."""

    value: Any


@dataclass(slots=True)
class IdentifierExpr(Expr):
    """Variable or symbol reference."""

    name: str


@dataclass(slots=True)
class AskExpr(Expr):
    """Interactive user input expression: ``ask [prompt]``."""

    prompt: Expr | None = None


@dataclass(slots=True)
class FStringExpr(Expr):
    """Interpolated format string containing literal text and expressions."""

    parts: list[str | Expr]


@dataclass(slots=True)
class ListExpr(Expr):
    """List literal: ``[e1, e2, ...]``."""

    elements: list[Expr]


@dataclass(slots=True)
class MapExpr(Expr):
    """Map (dictionary) literal: ``{k1: v1, k2: v2, ...}``."""

    entries: list[tuple[Expr, Expr]]


@dataclass(slots=True)
class FnExpr(Expr):
    """Anonymous function expression: ``fn(params...) body... end``."""

    params: list[Param]
    body: list[Stmt]


@dataclass(slots=True)
class UnaryExpr(Expr):
    """Unary operator expression: ``-x`` or ``not x``."""

    operator: str
    operand: Expr


@dataclass(slots=True)
class BinaryExpr(Expr):
    """Binary operator expression: ``left op right``."""

    left: Expr
    operator: str
    right: Expr


@dataclass(slots=True)
class RangeExpr(Expr):
    """Range expression: ``start..end`` (start inclusive, end exclusive)."""

    start: Expr
    end: Expr


@dataclass(slots=True)
class CallExpr(Expr):
    """Function or method call: ``callee(args...)``."""

    callee: Expr
    args: list[Expr]


@dataclass(slots=True)
class IndexExpr(Expr):
    """Indexing expression: ``target[index]``."""

    target: Expr
    index: Expr


@dataclass(slots=True)
class AttrExpr(Expr):
    """Attribute/property access: ``target.attr``."""

    target: Expr
    attr: str


# ---------------------------------------------------------------------------
# Serialization for AI / Tooling Inspection
# ---------------------------------------------------------------------------


def ast_to_dict(value: Any, *, include_spans: bool = True) -> Any:
    """Recursively convert an AST node into a JSON-serializable structure."""
    if isinstance(value, Node):
        data: dict[str, Any] = {"kind": type(value).__name__}
        for f in fields(value):
            if f.name == "span":
                if include_spans:
                    data["span"] = value.span.to_dict()
                continue
            data[f.name] = ast_to_dict(getattr(value, f.name), include_spans=include_spans)
        return data
    if isinstance(value, (Param, IfBranch)):
        data = {"kind": type(value).__name__}
        for f in fields(value):
            if f.name == "span":
                if include_spans:
                    data["span"] = value.span.to_dict()
                continue
            data[f.name] = ast_to_dict(getattr(value, f.name), include_spans=include_spans)
        return data
    if isinstance(value, list):
        return [ast_to_dict(item, include_spans=include_spans) for item in value]
    if isinstance(value, tuple):
        return [ast_to_dict(item, include_spans=include_spans) for item in value]
    if is_dataclass(value):
        return {f.name: ast_to_dict(getattr(value, f.name), include_spans=include_spans) for f in fields(value)}
    return value
