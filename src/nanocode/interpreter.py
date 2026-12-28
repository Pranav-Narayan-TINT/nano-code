"""Tree-walking interpreter and runtime environment for NanoCode."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .ai.interfaces import PluginRegistry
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
from .builtins import create_builtins, resolve_method
from .errors import NanoExit, NanoImportError, NanoInteropError, NanoRuntimeError, SourceSpan
from .interop import InteropPolicy, PyCallableProxy, PyObjectProxy, PythonBridge
from .lexer import Lexer
from .parser import Parser
from .semantic import SemanticAnalyzer, derive_module_alias
from .values import (
    NanoBuiltin,
    NanoFunction,
    NanoModule,
    NanoRange,
    format_value,
    is_number,
    is_truthy,
    nano_type_name,
    values_equal,
)


class _GiveSignal(Exception):
    """Internal control-flow signal for ``give``."""

    def __init__(self, value: Any) -> None:
        self.value = value


class _StopSignal(Exception):
    """Internal control-flow signal for ``stop``."""


class _SkipSignal(Exception):
    """Internal control-flow signal for ``skip``."""


class Environment:
    """Lexically chained runtime variable environment."""

    def __init__(self, parent: Environment | None = None) -> None:
        self.parent = parent
        self.values: dict[str, Any] = {}

    def define(self, name: str, value: Any) -> None:
        self.values[name] = value

    def get(self, name: str, span: SourceSpan | None = None) -> Any:
        if name in self.values:
            return self.values[name]
        if self.parent is not None:
            return self.parent.get(name, span)
        raise NanoRuntimeError(f"Undefined variable '{name}'", span, code="E401")

    def assign(self, name: str, value: Any, span: SourceSpan | None = None) -> None:
        if name in self.values:
            self.values[name] = value
            return
        if self.parent is not None:
            self.parent.assign(name, value, span)
            return
        raise NanoRuntimeError(
            f"Cannot assign to undeclared variable '{name}'",
            span,
            code="E401",
            hint=f"Declare it first with 'let {name} = ...'.",
        )

    def snapshot_user_bindings(self) -> dict[str, Any]:
        """Return a shallow copy of bindings in this scope frame."""
        return dict(self.values)


def _default_output(text: str) -> None:
    print(text)


def _default_input(prompt: str) -> str:
    return input(prompt)


class Interpreter:
    """Executes validated NanoCode ASTs."""

    def __init__(
        self,
        *,
        input_fn: Callable[[str], str] | None = None,
        output_fn: Callable[[str], None] | None = None,
        interop_policy: InteropPolicy | None = None,
        plugins: PluginRegistry | None = None,
        max_recursion_depth: int = 500,
    ) -> None:
        self.input_fn: Callable[[str], str] = input_fn or _default_input
        self.output_fn: Callable[[str], None] = output_fn or _default_output
        self.plugins = plugins or PluginRegistry()
        self.max_recursion_depth = max_recursion_depth

        self.bridge = PythonBridge(policy=interop_policy, nano_caller=self.call_value)
        self.builtins: dict[str, NanoBuiltin] = create_builtins(self.call_value)
        self.globals = Environment()
        self._env = self.globals

        for name, builtin in self.builtins.items():
            self.globals.define(name, builtin)

        self._call_stack: list[tuple[str, SourceSpan]] = []
        self._module_cache: dict[Path, NanoModule] = {}
        self._loading_modules: set[Path] = set()
        self._file_stack: list[Path | None] = [None]
        self._last_value: Any = None
        self._source_map: dict[str, str] = {}

    @property
    def builtin_names(self) -> frozenset[str]:
        return frozenset(self.builtins.keys())

    @property
    def user_globals(self) -> dict[str, Any]:
        """Return non-builtin top-level bindings currently defined."""
        return {k: v for k, v in self.globals.values.items() if k not in self.builtins}

    def register_source(self, filename: str, source: str) -> None:
        """Associate source text with a filename for richer runtime diagnostics."""
        self._source_map[filename] = source

    def define_global(self, name: str, value: Any) -> None:
        """Expose a Python value or wrapped callable in NanoCode's global scope."""
        self.globals.define(name, self.bridge.to_nano(value))

    def execute(
        self,
        program: Program,
        *,
        filename: str | None = None,
        source: str = "",
    ) -> Any:
        """Execute a :class:`Program` AST and return the value of its final expression."""
        if filename is not None and source:
            self._source_map[filename] = source
        path = Path(filename).resolve() if filename and filename not in ("<stdin>", "<repl>", "<eval>") else None
        self._file_stack.append(path)
        self._last_value = None
        try:
            # Pre-bind top-level functions in the current environment for mutual recursion.
            self._prebind_functions(program.statements, self._env)
            for stmt in program.statements:
                self._exec_stmt(stmt)
            return self._last_value
        except NanoExit:
            raise
        except NanoRuntimeError as exc:
            if not exc.call_stack and self._call_stack:
                exc.call_stack = list(self._call_stack)
            if not exc.source:
                exc.source = self._source_map.get(exc.span.file, source or None)
            self.plugins.emit_error(exc, exc.source or source)
            raise
        finally:
            self._file_stack.pop()

    # ------------------------------------------------------------------
    # Statement execution
    # ------------------------------------------------------------------

    def _prebind_functions(self, stmts: list[Stmt], env: Environment) -> None:
        for stmt in stmts:
            if isinstance(stmt, FnDeclStmt):
                defaults = {p.name: self._eval_expr(p.default) for p in stmt.params if p.default is not None}
                env.define(
                    stmt.name,
                    NanoFunction(
                        name=stmt.name,
                        params=stmt.params,
                        body=stmt.body,
                        closure=env,
                        defaults=defaults,
                    ),
                )

    def _exec_block(self, stmts: list[Stmt], env: Environment) -> None:
        prev = self._env
        self._env = env
        try:
            self._prebind_functions(stmts, env)
            for stmt in stmts:
                self._exec_stmt(stmt)
        finally:
            self._env = prev

    def _exec_stmt(self, stmt: Stmt) -> None:
        self.plugins.emit_before_stmt(stmt)

        if isinstance(stmt, LetStmt):
            value = self._eval_expr(stmt.value)
            self._env.define(stmt.name, value)
            self._last_value = None
            return

        if isinstance(stmt, AssignStmt):
            if stmt.operator == "=":
                value = self._eval_expr(stmt.value)
            else:
                current = self._env.get(stmt.name, stmt.span)
                rhs = self._eval_expr(stmt.value)
                value = self._apply_binary(stmt.operator[0], current, rhs, stmt.span)
            self._env.assign(stmt.name, value, stmt.span)
            self._last_value = None
            return

        if isinstance(stmt, IndexAssignStmt):
            target = self._eval_expr(stmt.target)
            index = self._eval_expr(stmt.index)
            rhs = self._eval_expr(stmt.value)
            if isinstance(target, list):
                if isinstance(index, bool) or not isinstance(index, int):
                    raise NanoRuntimeError(
                        f"List index must be int, got {nano_type_name(index)}",
                        stmt.span,
                        code="E402",
                    )
                try:
                    new_val = rhs if stmt.operator == "=" else self._apply_binary(stmt.operator[0], target[index], rhs, stmt.span)
                    target[index] = new_val
                except IndexError as exc:
                    raise NanoRuntimeError(
                        f"List index {index} out of range (length {len(target)})",
                        stmt.span,
                        code="E403",
                    ) from exc
            elif isinstance(target, dict):
                if stmt.operator == "=":
                    target[index] = rhs
                else:
                    if index not in target:
                        raise NanoRuntimeError(
                            f"Key {format_value(index, repr_strings=True)} not found in map",
                            stmt.span,
                            code="E404",
                        )
                    target[index] = self._apply_binary(stmt.operator[0], target[index], rhs, stmt.span)
            else:
                raise NanoRuntimeError(
                    f"Cannot assign by index to type '{nano_type_name(target)}'",
                    stmt.span,
                    code="E402",
                )
            self._last_value = None
            return

        if isinstance(stmt, AttrAssignStmt):
            target = self._eval_expr(stmt.target)
            rhs = self._eval_expr(stmt.value)
            if isinstance(target, dict):
                if stmt.operator == "=":
                    target[stmt.attr] = rhs
                else:
                    if stmt.attr not in target:
                        raise NanoRuntimeError(
                            f"Key '{stmt.attr}' not found in map",
                            stmt.span,
                            code="E404",
                        )
                    target[stmt.attr] = self._apply_binary(stmt.operator[0], target[stmt.attr], rhs, stmt.span)
            else:
                raise NanoRuntimeError(
                    f"Cannot assign attribute '.{stmt.attr}' on type '{nano_type_name(target)}'",
                    stmt.span,
                    code="E405",
                )
            self._last_value = None
            return

        if isinstance(stmt, FnDeclStmt):
            # Already pre-bound at block entry; refresh defaults in case enclosing vars changed.
            existing = self._env.values.get(stmt.name)
            if isinstance(existing, NanoFunction):
                existing.defaults = {p.name: self._eval_expr(p.default) for p in stmt.params if p.default is not None}
            else:
                defaults = {p.name: self._eval_expr(p.default) for p in stmt.params if p.default is not None}
                self._env.define(
                    stmt.name,
                    NanoFunction(
                        name=stmt.name,
                        params=stmt.params,
                        body=stmt.body,
                        closure=self._env,
                        defaults=defaults,
                    ),
                )
            self._last_value = None
            return

        if isinstance(stmt, GiveStmt):
            value = self._eval_expr(stmt.value) if stmt.value is not None else None
            raise _GiveSignal(value)

        if isinstance(stmt, PrintStmt):
            rendered = " ".join(format_value(self._eval_expr(arg)) for arg in stmt.args)
            self.output_fn(rendered)
            self._last_value = None
            return

        if isinstance(stmt, IfStmt):
            for branch in stmt.branches:
                if is_truthy(self._eval_expr(branch.condition)):
                    self._exec_block(branch.body, Environment(self._env))
                    return
            if stmt.else_body is not None:
                self._exec_block(stmt.else_body, Environment(self._env))
            return

        if isinstance(stmt, LoopStmt):
            while True:
                if stmt.condition is not None and not is_truthy(self._eval_expr(stmt.condition)):
                    break
                try:
                    self._exec_block(stmt.body, Environment(self._env))
                except _SkipSignal:
                    continue
                except _StopSignal:
                    break
            self._last_value = None
            return

        if isinstance(stmt, RepeatCountStmt):
            count = self._eval_expr(stmt.count)
            if isinstance(count, bool) or not isinstance(count, int):
                raise NanoRuntimeError(
                    f"'repeat' count must be an int, got {nano_type_name(count)}",
                    stmt.span,
                    code="E406",
                )
            if count < 0:
                raise NanoRuntimeError(
                    f"'repeat' count cannot be negative (got {count})",
                    stmt.span,
                    code="E406",
                )
            for i in range(count):
                loop_env = Environment(self._env)
                if stmt.index_var is not None:
                    loop_env.define(stmt.index_var, i)
                try:
                    self._exec_block(stmt.body, loop_env)
                except _SkipSignal:
                    continue
                except _StopSignal:
                    break
            self._last_value = None
            return

        if isinstance(stmt, RepeatEachStmt):
            iterable = self._eval_expr(stmt.iterable)
            if isinstance(iterable, (list, str, NanoRange)):
                items: Any = iterable
            elif isinstance(iterable, dict):
                items = iterable.keys()
            else:
                raise NanoRuntimeError(
                    f"Cannot iterate over type '{nano_type_name(iterable)}'",
                    stmt.span,
                    code="E407",
                    hint="You can iterate over list, str, map, or range (e.g., 0..5).",
                )
            for item in items:
                loop_env = Environment(self._env)
                loop_env.define(stmt.item_var, item)
                try:
                    self._exec_block(stmt.body, loop_env)
                except _SkipSignal:
                    continue
                except _StopSignal:
                    break
            self._last_value = None
            return

        if isinstance(stmt, StopStmt):
            raise _StopSignal()

        if isinstance(stmt, SkipStmt):
            raise _SkipSignal()

        if isinstance(stmt, UseStmt):
            self._exec_use(stmt)
            self._last_value = None
            return

        if isinstance(stmt, ExprStmt):
            self._last_value = self._eval_expr(stmt.expression)
            return

        raise NanoRuntimeError(f"Unsupported statement node: {type(stmt).__name__}", stmt.span)

    def _exec_use(self, stmt: UseStmt) -> None:
        alias = stmt.alias or derive_module_alias(stmt.target, stmt.is_python)
        if stmt.is_python:
            mod_proxy = self.bridge.import_module(stmt.target, span=stmt.span)
            self._env.define(alias, mod_proxy)
            return

        mod_path = self._resolve_module_path(stmt.target, stmt.span)
        if mod_path in self._module_cache:
            self._env.define(alias, self._module_cache[mod_path])
            return
        if mod_path in self._loading_modules:
            raise NanoImportError(
                f"Circular import detected while loading '{mod_path.name}'",
                stmt.span,
                code="E512",
            )

        try:
            source = mod_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise NanoImportError(
                f"Cannot read module '{mod_path}': {exc}",
                stmt.span,
                code="E511",
            ) from exc

        self._loading_modules.add(mod_path)
        try:
            sub_interp = Interpreter(
                input_fn=self.input_fn,
                output_fn=self.output_fn,
                interop_policy=self.bridge.policy,
                plugins=self.plugins,
                max_recursion_depth=self.max_recursion_depth,
            )
            # Share module cache and active loading set to detect cross-module cycles.
            sub_interp._module_cache = self._module_cache
            sub_interp._loading_modules = self._loading_modules
            filename = str(mod_path)
            tokens = Lexer(source, filename=filename).tokenize()
            program = Parser(tokens, source=source, filename=filename).parse()
            analyzer = SemanticAnalyzer(builtin_names=sub_interp.builtin_names, source=source)
            analyzer.analyze(program, raise_on_error=True)
            sub_interp.execute(program, filename=filename, source=source)
            module = NanoModule(name=alias, exports=sub_interp.user_globals, path=filename)
            self._module_cache[mod_path] = module
            self._env.define(alias, module)
        finally:
            self._loading_modules.discard(mod_path)

    def _resolve_module_path(self, target: str, span: SourceSpan) -> Path:
        candidate = Path(target)
        if candidate.suffix == "":
            candidate = Path(target.replace(".", "/") + ".nano")
        if candidate.is_absolute():
            if candidate.is_file():
                return candidate.resolve()
            raise NanoImportError(f"Module file not found: '{target}'", span, code="E511")

        base_file = self._file_stack[-1] if self._file_stack else None
        search_dirs = [base_file.parent] if base_file is not None else []
        search_dirs.append(Path.cwd())

        for directory in search_dirs:
            full = (directory / candidate).resolve()
            if full.is_file():
                return full
        raise NanoImportError(
            f"Module '{target}' not found",
            span,
            code="E511",
            hint="Verify the relative path to your .nano file.",
        )

    # ------------------------------------------------------------------
    # Expression evaluation
    # ------------------------------------------------------------------

    def _eval_expr(self, expr: Expr) -> Any:
        if isinstance(expr, LiteralExpr):
            return expr.value

        if isinstance(expr, IdentifierExpr):
            return self._env.get(expr.name, expr.span)

        if isinstance(expr, AskExpr):
            prompt = format_value(self._eval_expr(expr.prompt)) if expr.prompt is not None else ""
            try:
                return self.input_fn(prompt)
            except EOFError:
                return ""

        if isinstance(expr, FStringExpr):
            chunks: list[str] = []
            for part in expr.parts:
                if isinstance(part, str):
                    chunks.append(part)
                else:
                    chunks.append(format_value(self._eval_expr(part)))
            return "".join(chunks)

        if isinstance(expr, ListExpr):
            return [self._eval_expr(el) for el in expr.elements]

        if isinstance(expr, MapExpr):
            result: dict[Any, Any] = {}
            for k_expr, v_expr in expr.entries:
                key = self._eval_expr(k_expr)
                try:
                    hash(key)
                except TypeError as exc:
                    raise NanoRuntimeError(
                        f"Map key of type '{nano_type_name(key)}' is not hashable",
                        k_expr.span,
                        code="E408",
                    ) from exc
                result[key] = self._eval_expr(v_expr)
            return result

        if isinstance(expr, FnExpr):
            defaults = {p.name: self._eval_expr(p.default) for p in expr.params if p.default is not None}
            return NanoFunction(
                name="<anonymous>",
                params=expr.params,
                body=expr.body,
                closure=self._env,
                defaults=defaults,
            )

        if isinstance(expr, UnaryExpr):
            operand = self._eval_expr(expr.operand)
            if expr.operator == "-":
                if not is_number(operand):
                    raise NanoRuntimeError(
                        f"Unary '-' requires int or float, got {nano_type_name(operand)}",
                        expr.span,
                        code="E409",
                    )
                return -operand
            if expr.operator == "not":
                return not is_truthy(operand)
            raise NanoRuntimeError(f"Unknown unary operator '{expr.operator}'", expr.span)

        if isinstance(expr, BinaryExpr):
            if expr.operator == "and":
                left = self._eval_expr(expr.left)
                return self._eval_expr(expr.right) if is_truthy(left) else left
            if expr.operator == "or":
                left = self._eval_expr(expr.left)
                return left if is_truthy(left) else self._eval_expr(expr.right)
            left = self._eval_expr(expr.left)
            right = self._eval_expr(expr.right)
            return self._apply_binary(expr.operator, left, right, expr.span)

        if isinstance(expr, RangeExpr):
            start = self._eval_expr(expr.start)
            end = self._eval_expr(expr.end)
            if isinstance(start, bool) or not isinstance(start, int) or isinstance(end, bool) or not isinstance(end, int):
                raise NanoRuntimeError(
                    f"Range bounds must be int, got {nano_type_name(start)}..{nano_type_name(end)}",
                    expr.span,
                    code="E406",
                )
            return NanoRange(start, end, 1)

        if isinstance(expr, CallExpr):
            callee = self._eval_expr(expr.callee)
            args = [self._eval_expr(arg) for arg in expr.args]
            return self.call_value(callee, args, expr.span)

        if isinstance(expr, IndexExpr):
            target = self._eval_expr(expr.target)
            index = self._eval_expr(expr.index)
            if isinstance(target, (list, str)):
                if isinstance(index, bool) or not isinstance(index, int):
                    raise NanoRuntimeError(
                        f"Index for {nano_type_name(target)} must be int, got {nano_type_name(index)}",
                        expr.span,
                        code="E402",
                    )
                try:
                    return target[index]
                except IndexError as exc:
                    raise NanoRuntimeError(
                        f"Index {index} out of range for {nano_type_name(target)} of length {len(target)}",
                        expr.span,
                        code="E403",
                    ) from exc
            if isinstance(target, dict):
                if index not in target:
                    raise NanoRuntimeError(
                        f"Key {format_value(index, repr_strings=True)} not found in map",
                        expr.span,
                        code="E404",
                    )
                return target[index]
            raise NanoRuntimeError(
                f"Type '{nano_type_name(target)}' is not indexable",
                expr.span,
                code="E402",
            )

        if isinstance(expr, AttrExpr):
            target = self._eval_expr(expr.target)
            if isinstance(target, NanoModule):
                if expr.attr in target.exports:
                    return target.exports[expr.attr]
                raise NanoRuntimeError(
                    f"Module '{target.name}' has no export '{expr.attr}'",
                    expr.span,
                    code="E405",
                )
            if isinstance(target, PyObjectProxy):
                return target.get_attr(expr.attr, expr.span)
            if isinstance(target, dict):
                if expr.attr in target:
                    return target[expr.attr]
                method = resolve_method(target, expr.attr, self.call_value, self.builtins)
                if method is not None:
                    return method
                raise NanoRuntimeError(
                    f"Map has no key or method '{expr.attr}'",
                    expr.span,
                    code="E404",
                )
            method = resolve_method(target, expr.attr, self.call_value, self.builtins)
            if method is not None:
                return method
            raise NanoRuntimeError(
                f"Type '{nano_type_name(target)}' has no attribute or method '{expr.attr}'",
                expr.span,
                code="E405",
            )

        raise NanoRuntimeError(f"Unsupported expression node: {type(expr).__name__}", expr.span)

    def _apply_binary(self, op: str, left: Any, right: Any, span: SourceSpan) -> Any:
        if op == "==":
            return values_equal(left, right)
        if op == "!=":
            return not values_equal(left, right)
        if op == "in":
            if isinstance(right, (list, str, dict, NanoRange)):
                return left in right
            raise NanoRuntimeError(
                f"Right operand of 'in' must be a collection, got {nano_type_name(right)}",
                span,
                code="E409",
            )
        if op in ("<", "<=", ">", ">="):
            if (is_number(left) and is_number(right)) or (isinstance(left, str) and isinstance(right, str)):
                if op == "<":
                    return left < right
                if op == "<=":
                    return left <= right
                if op == ">":
                    return left > right
                return left >= right
            raise NanoRuntimeError(
                f"Cannot compare '{nano_type_name(left)}' and '{nano_type_name(right)}' with '{op}'",
                span,
                code="E409",
            )
        if op == "+":
            if is_number(left) and is_number(right):
                return left + right
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if isinstance(left, list) and isinstance(right, list):
                return left + right
            raise NanoRuntimeError(
                f"Operator '+' not supported between '{nano_type_name(left)}' and '{nano_type_name(right)}'",
                span,
                code="E409",
                hint="Convert explicitly with str(...), int(...), or float(...).",
            )
        if op == "-":
            if is_number(left) and is_number(right):
                return left - right
        elif op == "*":
            if is_number(left) and is_number(right):
                return left * right
            if isinstance(left, str) and isinstance(right, int) and not isinstance(right, bool):
                return left * right
            if isinstance(left, int) and not isinstance(left, bool) and isinstance(right, str):
                return left * right
        elif op == "/":
            if is_number(left) and is_number(right):
                if right == 0:
                    raise NanoRuntimeError("Division by zero", span, code="E418")
                return left / right
        elif op == "%":
            if is_number(left) and is_number(right):
                if right == 0:
                    raise NanoRuntimeError("Modulo by zero", span, code="E418")
                return left % right
        elif op == "**":
            if is_number(left) and is_number(right):
                return left ** right

        raise NanoRuntimeError(
            f"Operator '{op}' not supported between '{nano_type_name(left)}' and '{nano_type_name(right)}'",
            span,
            code="E409",
        )

    def call_value(self, callee: Any, args: list[Any], span: SourceSpan | None = None) -> Any:
        """Invoke a NanoCode function, built-in, or Python callable proxy."""
        call_span = span or SourceSpan()

        if isinstance(callee, NanoBuiltin):
            try:
                return callee.func(*args)
            except NanoExit:
                raise
            except NanoInteropError as exc:
                if span is not None and exc.span == SourceSpan():
                    exc.span = span
                raise
            except NanoRuntimeError as exc:
                if span is not None and exc.span == SourceSpan():
                    exc.span = span
                raise

        if isinstance(callee, PyCallableProxy):
            return callee.call(args, span=call_span)

        if isinstance(callee, NanoFunction):
            if len(self._call_stack) >= self.max_recursion_depth:
                raise NanoRuntimeError(
                    f"Maximum recursion depth ({self.max_recursion_depth}) exceeded in '{callee.name}'",
                    call_span,
                    code="E419",
                )
            required = sum(1 for p in callee.params if p.name not in callee.defaults)
            if len(args) < required or len(args) > len(callee.params):
                expected = f"{required}" if required == len(callee.params) else f"{required}..{len(callee.params)}"
                raise NanoRuntimeError(
                    f"Function '{callee.name}' expects {expected} argument(s), got {len(args)}",
                    call_span,
                    code="E410",
                )

            fn_env = Environment(callee.closure)
            for idx, param in enumerate(callee.params):
                if idx < len(args):
                    fn_env.define(param.name, args[idx])
                else:
                    fn_env.define(param.name, callee.defaults[param.name])

            self._call_stack.append((callee.name, call_span))
            try:
                self._exec_block(callee.body, fn_env)
                return None
            except _GiveSignal as sig:
                return sig.value
            finally:
                self._call_stack.pop()

        raise NanoRuntimeError(
            f"Value of type '{nano_type_name(callee)}' is not callable",
            call_span,
            code="E410",
        )
