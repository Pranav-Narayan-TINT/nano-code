"""Semantic analysis and lexical scope resolution for NanoCode."""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from .ast_nodes import (
    AskExpr,
    AssignStmt,
    AttrAssignStmt,
    AttrExpr,
    BinaryExpr,
    CallExpr,
    Expr,
    ExprStmt,
    FnDeclStmt,
    FnExpr,
    FStringExpr,
    GiveStmt,
    IdentifierExpr,
    IfStmt,
    IndexAssignStmt,
    IndexExpr,
    LetStmt,
    ListExpr,
    LiteralExpr,
    LoopStmt,
    MapExpr,
    Param,
    PrintStmt,
    Program,
    RangeExpr,
    RepeatCountStmt,
    RepeatEachStmt,
    SkipStmt,
    Stmt,
    StopStmt,
    UnaryExpr,
    UseStmt,
)
from .errors import Diagnostic, NanoSemanticError, SourceSpan


@dataclass(slots=True)
class Symbol:
    """Metadata for a declared variable, function, parameter, or module."""

    name: str
    kind: str  # "var" | "fn" | "param" | "module" | "builtin"
    span: SourceSpan = field(default_factory=SourceSpan)
    min_arity: int | None = None
    max_arity: int | None = None
    used: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "span": self.span.to_dict(),
            "min_arity": self.min_arity,
            "max_arity": self.max_arity,
            "used": self.used,
        }


class Scope:
    """A single lexical scope containing declared symbols."""

    def __init__(self, name: str, parent: Scope | None = None) -> None:
        self.name = name
        self.parent = parent
        self.symbols: dict[str, Symbol] = {}
        self.children: list[Scope] = []
        if parent is not None:
            parent.children.append(self)

    def define(self, symbol: Symbol) -> None:
        self.symbols[symbol.name] = symbol

    def resolve_local(self, name: str) -> Symbol | None:
        return self.symbols.get(name)

    def resolve(self, name: str) -> Symbol | None:
        if name in self.symbols:
            return self.symbols[name]
        if self.parent is not None:
            return self.parent.resolve(name)
        return None

    def all_visible_names(self) -> list[str]:
        names = set(self.symbols.keys())
        cur = self.parent
        while cur is not None:
            names.update(cur.symbols.keys())
            cur = cur.parent
        return sorted(names)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope": self.name,
            "symbols": [sym.to_dict() for sym in self.symbols.values()],
            "children": [child.to_dict() for child in self.children],
        }


@dataclass(slots=True)
class AnalysisResult:
    """Outcome of semantic analysis, holding diagnostics and symbol table."""

    diagnostics: list[Diagnostic]
    global_scope: Scope

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def symbols_to_dict(self) -> dict[str, Any]:
        return self.global_scope.to_dict()


def derive_module_alias(target: str, is_python: bool) -> str:
    """Derive the default variable name bound by a ``use`` statement."""
    if is_python:
        return target.split(".")[-1]
    stem = PurePosixPath(target.replace("\\", "/")).stem
    # Replace hyphens/spaces so the alias is a valid identifier fallback.
    sanitized = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in stem)
    return sanitized or "module"


def _literal_type(expr: Expr) -> str | None:
    if not isinstance(expr, LiteralExpr):
        return None
    val = expr.value
    if val is None:
        return "none"
    if isinstance(val, bool):
        return "bool"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    if isinstance(val, str):
        return "str"
    return None


class SemanticAnalyzer:
    """Performs scope checking, control-flow validation, and static diagnostics."""

    def __init__(
        self,
        builtin_names: frozenset[str] = frozenset(),
        *,
        source: str = "",
        allow_redeclare_globals: bool = False,
        initial_globals: dict[str, Symbol] | None = None,
    ) -> None:
        self.builtin_names = builtin_names
        self.source = source
        self.allow_redeclare_globals = allow_redeclare_globals
        self.initial_globals = initial_globals or {}
        self.diagnostics: list[Diagnostic] = []
        self.global_scope = Scope("<global>")
        self._scope = self.global_scope
        self._function_depth = 0
        self._loop_depth = 0

    def analyze(self, program: Program, *, raise_on_error: bool = False) -> AnalysisResult:
        """Analyze a parsed :class:`Program` AST and return diagnostics + symbols."""
        self.diagnostics = []
        self.global_scope = Scope("<global>")
        self._scope = self.global_scope
        self._function_depth = 0
        self._loop_depth = 0

        for name in sorted(self.builtin_names):
            self.global_scope.define(Symbol(name=name, kind="builtin", used=True))

        for name, sym in self.initial_globals.items():
            self.global_scope.define(
                Symbol(
                    name=name,
                    kind=sym.kind,
                    span=sym.span,
                    min_arity=sym.min_arity,
                    max_arity=sym.max_arity,
                    used=True,
                )
            )

        self._analyze_block_stmts(program.statements, is_global=True)

        result = AnalysisResult(diagnostics=list(self.diagnostics), global_scope=self.global_scope)
        if raise_on_error and result.errors:
            first = result.errors[0]
            raise NanoSemanticError(
                first.message,
                first.span,
                diagnostics=result.errors,
                code=first.code,
                hint=first.hint,
                source=self.source,
            )
        return result

    # ------------------------------------------------------------------
    # Diagnostic helpers
    # ------------------------------------------------------------------

    def _error(self, code: str, message: str, span: SourceSpan, *, hint: str | None = None) -> None:
        self.diagnostics.append(
            Diagnostic(severity="error", code=code, message=message, span=span, hint=hint)
        )

    def _warn(self, code: str, message: str, span: SourceSpan, *, hint: str | None = None) -> None:
        self.diagnostics.append(
            Diagnostic(severity="warning", code=code, message=message, span=span, hint=hint)
        )

    def _suggest_name(self, name: str) -> str | None:
        candidates = self._scope.all_visible_names()
        matches = difflib.get_close_matches(name, candidates, n=1, cutoff=0.6)
        if matches:
            return f"Did you mean '{matches[0]}'?"
        return None

    def _declare(
        self,
        name: str,
        kind: str,
        span: SourceSpan,
        *,
        min_arity: int | None = None,
        max_arity: int | None = None,
        allow_redeclare: bool = False,
    ) -> None:
        existing = self._scope.resolve_local(name)
        if existing is not None and not allow_redeclare:
            if not (self._scope is self.global_scope and self.allow_redeclare_globals):
                if existing.kind == "builtin":
                    self._warn(
                        "W301",
                        f"Declaration '{name}' shadows a built-in symbol",
                        span,
                        hint=f"Consider choosing a different name than built-in '{name}'.",
                    )
                else:
                    self._error(
                        "E301",
                        f"Symbol '{name}' is already declared in this scope",
                        span,
                        hint=f"Use '{name} = ...' to reassign it, or choose a different name.",
                    )
                    return
        self._scope.define(
            Symbol(
                name=name,
                kind=kind,
                span=span,
                min_arity=min_arity,
                max_arity=max_arity,
            )
        )

    # ------------------------------------------------------------------
    # Block & statement traversal
    # ------------------------------------------------------------------

    def _analyze_block_stmts(self, stmts: list[Stmt], *, is_global: bool = False) -> None:
        # Pre-declare functions in the same block to support recursion and mutual recursion.
        for stmt in stmts:
            if isinstance(stmt, FnDeclStmt):
                min_a, max_a = self._check_params_signature(stmt.params, stmt.name)
                self._declare(
                    stmt.name,
                    "fn",
                    stmt.span,
                    min_arity=min_a,
                    max_arity=max_a,
                    allow_redeclare=is_global and self.allow_redeclare_globals,
                )

        terminated = False
        warned_unreachable = False
        for stmt in stmts:
            if terminated and not warned_unreachable:
                self._warn(
                    "W302",
                    "Unreachable code after control-flow transfer",
                    stmt.span,
                    hint="Statements after 'give', 'stop', or 'skip' in the same block will not run.",
                )
                warned_unreachable = True
            self._analyze_stmt(stmt)
            if isinstance(stmt, (GiveStmt, StopStmt, SkipStmt)):
                terminated = True

    def _check_params_signature(self, params: list[Param], fn_name: str) -> tuple[int, int]:
        seen: set[str] = set()
        seen_default = False
        min_arity = 0
        for p in params:
            if p.name in seen:
                self._error(
                    "E302",
                    f"Duplicate parameter name '{p.name}' in function '{fn_name}'",
                    p.span,
                )
            seen.add(p.name)
            if p.default is not None:
                seen_default = True
            else:
                if seen_default:
                    self._error(
                        "E303",
                        f"Required parameter '{p.name}' cannot follow a parameter with a default value",
                        p.span,
                        hint="Move parameters with default values to the end of the parameter list.",
                    )
                min_arity += 1
        return min_arity, len(params)

    def _analyze_stmt(self, stmt: Stmt) -> None:
        if isinstance(stmt, LetStmt):
            # Analyze RHS before binding so `let x = x + 1` catches undefined `x` cleanly.
            self._analyze_expr(stmt.value)
            self._declare(stmt.name, "var", stmt.span)
            return

        if isinstance(stmt, AssignStmt):
            sym = self._scope.resolve(stmt.name)
            if sym is None:
                self._error(
                    "E304",
                    f"Cannot assign to undeclared variable '{stmt.name}'",
                    stmt.span,
                    hint=self._suggest_name(stmt.name) or f"Declare it first with 'let {stmt.name} = ...'.",
                )
            else:
                sym.used = True
            self._analyze_expr(stmt.value)
            return

        if isinstance(stmt, IndexAssignStmt):
            self._analyze_expr(stmt.target)
            self._analyze_expr(stmt.index)
            self._analyze_expr(stmt.value)
            return

        if isinstance(stmt, AttrAssignStmt):
            self._analyze_expr(stmt.target)
            self._analyze_expr(stmt.value)
            return

        if isinstance(stmt, FnDeclStmt):
            self._analyze_fn_body(stmt.name, stmt.params, stmt.body)
            return

        if isinstance(stmt, GiveStmt):
            if self._function_depth == 0:
                self._error(
                    "E305",
                    "'give' can only be used inside a function",
                    stmt.span,
                    hint="Wrap this code in a 'fn ... end' block or use 'print' to output a value.",
                )
            if stmt.value is not None:
                self._analyze_expr(stmt.value)
            return

        if isinstance(stmt, PrintStmt):
            for arg in stmt.args:
                self._analyze_expr(arg)
            return

        if isinstance(stmt, IfStmt):
            for branch in stmt.branches:
                self._analyze_expr(branch.condition)
                self._push_block(f"if@{branch.span.line}", branch.body)
            if stmt.else_body is not None:
                self._push_block(f"else@{stmt.span.line}", stmt.else_body)
            return

        if isinstance(stmt, LoopStmt):
            if stmt.condition is not None:
                self._analyze_expr(stmt.condition)
            self._loop_depth += 1
            try:
                self._push_block(f"loop@{stmt.span.line}", stmt.body)
            finally:
                self._loop_depth -= 1
            return

        if isinstance(stmt, RepeatCountStmt):
            self._analyze_expr(stmt.count)
            self._loop_depth += 1
            prev = self._scope
            self._scope = Scope(f"repeat@{stmt.span.line}", parent=prev)
            try:
                if stmt.index_var is not None:
                    self._declare(stmt.index_var, "var", stmt.span)
                self._analyze_block_stmts(stmt.body)
            finally:
                self._scope = prev
                self._loop_depth -= 1
            return

        if isinstance(stmt, RepeatEachStmt):
            self._analyze_expr(stmt.iterable)
            self._loop_depth += 1
            prev = self._scope
            self._scope = Scope(f"repeat@{stmt.span.line}", parent=prev)
            try:
                self._declare(stmt.item_var, "var", stmt.span)
                self._analyze_block_stmts(stmt.body)
            finally:
                self._scope = prev
                self._loop_depth -= 1
            return

        if isinstance(stmt, StopStmt):
            if self._loop_depth == 0:
                self._error(
                    "E306",
                    "'stop' can only be used inside a 'loop' or 'repeat' block",
                    stmt.span,
                )
            return

        if isinstance(stmt, SkipStmt):
            if self._loop_depth == 0:
                self._error(
                    "E307",
                    "'skip' can only be used inside a 'loop' or 'repeat' block",
                    stmt.span,
                )
            return

        if isinstance(stmt, UseStmt):
            alias = stmt.alias or derive_module_alias(stmt.target, stmt.is_python)
            self._declare(alias, "module", stmt.span, allow_redeclare=True)
            return

        if isinstance(stmt, ExprStmt):
            self._analyze_expr(stmt.expression)
            return

    def _push_block(self, name: str, body: list[Stmt]) -> None:
        prev = self._scope
        self._scope = Scope(name, parent=prev)
        try:
            self._analyze_block_stmts(body)
        finally:
            self._scope = prev

    def _analyze_fn_body(self, name: str, params: list[Param], body: list[Stmt]) -> None:
        # Default expressions are evaluated in the enclosing scope.
        for p in params:
            if p.default is not None:
                self._analyze_expr(p.default)

        prev_scope = self._scope
        prev_loop_depth = self._loop_depth
        self._scope = Scope(f"fn:{name}", parent=prev_scope)
        self._function_depth += 1
        self._loop_depth = 0  # `stop`/`skip` cannot escape a function boundary
        try:
            seen: set[str] = set()
            for p in params:
                if p.name not in seen:
                    self._scope.define(Symbol(name=p.name, kind="param", span=p.span))
                    seen.add(p.name)
            self._analyze_block_stmts(body)
        finally:
            self._scope = prev_scope
            self._function_depth -= 1
            self._loop_depth = prev_loop_depth

    # ------------------------------------------------------------------
    # Expression traversal
    # ------------------------------------------------------------------

    def _analyze_expr(self, expr: Expr) -> None:
        if isinstance(expr, LiteralExpr):
            return

        if isinstance(expr, IdentifierExpr):
            sym = self._scope.resolve(expr.name)
            if sym is None:
                self._error(
                    "E308",
                    f"Undefined name '{expr.name}'",
                    expr.span,
                    hint=self._suggest_name(expr.name) or f"Declare '{expr.name}' with 'let {expr.name} = ...'.",
                )
            else:
                sym.used = True
            return

        if isinstance(expr, AskExpr):
            if expr.prompt is not None:
                self._analyze_expr(expr.prompt)
            return

        if isinstance(expr, FStringExpr):
            for part in expr.parts:
                if isinstance(part, Expr):
                    self._analyze_expr(part)
            return

        if isinstance(expr, ListExpr):
            for el in expr.elements:
                self._analyze_expr(el)
            return

        if isinstance(expr, MapExpr):
            for k, v in expr.entries:
                self._analyze_expr(k)
                self._analyze_expr(v)
            return

        if isinstance(expr, FnExpr):
            self._check_params_signature(expr.params, "<anonymous>")
            self._analyze_fn_body("<anonymous>", expr.params, expr.body)
            return

        if isinstance(expr, UnaryExpr):
            self._analyze_expr(expr.operand)
            t = _literal_type(expr.operand)
            if expr.operator == "-" and t in ("str", "none", "bool"):
                self._error(
                    "E309",
                    f"Cannot apply unary '-' to literal of type '{t}'",
                    expr.span,
                )
            return

        if isinstance(expr, BinaryExpr):
            self._analyze_expr(expr.left)
            self._analyze_expr(expr.right)
            self._check_binary_literals(expr)
            return

        if isinstance(expr, RangeExpr):
            self._analyze_expr(expr.start)
            self._analyze_expr(expr.end)
            return

        if isinstance(expr, CallExpr):
            self._analyze_expr(expr.callee)
            for arg in expr.args:
                self._analyze_expr(arg)
            if isinstance(expr.callee, IdentifierExpr):
                sym = self._scope.resolve(expr.callee.name)
                if sym is not None and sym.kind == "fn" and sym.min_arity is not None and sym.max_arity is not None:
                    argc = len(expr.args)
                    if argc < sym.min_arity or argc > sym.max_arity:
                        expected = (
                            f"{sym.min_arity}"
                            if sym.min_arity == sym.max_arity
                            else f"{sym.min_arity}..{sym.max_arity}"
                        )
                        self._error(
                            "E310",
                            f"Function '{sym.name}' expects {expected} argument(s), got {argc}",
                            expr.span,
                        )
            return

        if isinstance(expr, IndexExpr):
            self._analyze_expr(expr.target)
            self._analyze_expr(expr.index)
            return

        if isinstance(expr, AttrExpr):
            self._analyze_expr(expr.target)
            return

    def _check_binary_literals(self, expr: BinaryExpr) -> None:
        if expr.operator in ("/", "%"):
            if isinstance(expr.right, LiteralExpr) and expr.right.value in (0, 0.0) and not isinstance(expr.right.value, bool):
                self._warn(
                    "W303",
                    f"Division or modulo by literal zero ({expr.operator} 0)",
                    expr.span,
                    hint="This will raise a runtime error if executed.",
                )

        lt = _literal_type(expr.left)
        rt = _literal_type(expr.right)
        if lt is None or rt is None:
            return

        if expr.operator in ("-", "/", "%", "**"):
            if lt not in ("int", "float") or rt not in ("int", "float"):
                self._error(
                    "E311",
                    f"Operator '{expr.operator}' cannot be applied to '{lt}' and '{rt}'",
                    expr.span,
                )
        elif expr.operator == "+":
            numeric = {lt, rt}.issubset({"int", "float"})
            both_str = lt == "str" and rt == "str"
            if not (numeric or both_str):
                self._error(
                    "E311",
                    f"Operator '+' cannot be applied to '{lt}' and '{rt}'",
                    expr.span,
                    hint="Convert values explicitly with str(...), int(...), or float(...).",
                )
        elif expr.operator == "*":
            numeric = {lt, rt}.issubset({"int", "float"})
            str_repeat = (lt == "str" and rt == "int") or (lt == "int" and rt == "str")
            if not (numeric or str_repeat):
                self._error(
                    "E311",
                    f"Operator '*' cannot be applied to '{lt}' and '{rt}'",
                    expr.span,
                )
