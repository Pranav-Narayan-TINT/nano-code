"""Orchestrated compilation pipeline and high-level embedding API for NanoCode."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .ai.context import AIContextBuilder, ProgramContext
from .ai.interfaces import AIProvider, PluginRegistry, RuntimeHook
from .ast_nodes import Program
from .errors import NanoError, NanoSemanticError
from .interop import InteropPolicy
from .interpreter import Interpreter
from .lexer import Lexer
from .parser import Parser
from .semantic import AnalysisResult, SemanticAnalyzer, Symbol
from .tokens import Token
from .values import NanoFunction


@dataclass(slots=True)
class CompileResult:
    """Artifacts produced by lexing, parsing, and analyzing NanoCode source."""

    filename: str
    source: str
    tokens: list[Token]
    program: Program
    analysis: AnalysisResult

    def to_ai_context(self, *, include_spans: bool = True) -> ProgramContext:
        """Export this compilation result as an AI-friendly :class:`ProgramContext`."""
        return AIContextBuilder.build(
            self.source,
            filename=self.filename,
            tokens=self.tokens,
            program=self.program,
            analysis=self.analysis,
            include_spans=include_spans,
        )


class NanoEngine:
    """High-level facade for compiling, checking, and executing NanoCode programs.

    Use this class to embed NanoCode inside Python applications with safe
    interoperability and extensible AI/tooling hooks.
    """

    def __init__(
        self,
        *,
        input_fn: Callable[[str], str] | None = None,
        output_fn: Callable[[str], None] | None = None,
        interop_policy: InteropPolicy | None = None,
        ai_provider: AIProvider | None = None,
        allow_redeclare_globals: bool = False,
        strict: bool = False,
        max_recursion_depth: int = 500,
    ) -> None:
        self.plugins = PluginRegistry(ai_provider=ai_provider)
        self.policy = interop_policy or InteropPolicy()
        self.allow_redeclare_globals = allow_redeclare_globals
        self.strict = strict
        self.interpreter = Interpreter(
            input_fn=input_fn,
            output_fn=output_fn,
            interop_policy=self.policy,
            plugins=self.plugins,
            max_recursion_depth=max_recursion_depth,
        )
        self._known_globals: dict[str, Symbol] = {}

    def register_hook(self, hook: RuntimeHook) -> None:
        """Register a compiler/runtime lifecycle hook."""
        self.plugins.register_hook(hook)

    def set_ai_provider(self, provider: AIProvider) -> None:
        """Configure the pluggable AI backend."""
        self.plugins.set_ai_provider(provider)

    def allow_module(self, module_name: str) -> None:
        """Allow NanoCode code to import *module_name* via ``use py.<module>``."""
        self.policy.allow_module(module_name)

    def register_value(self, name: str, value: Any) -> None:
        """Expose a Python value to NanoCode programs as a global variable."""
        self.interpreter.define_global(name, value)
        self._known_globals[name] = Symbol(name=name, kind="var", used=True)

    def register_function(self, name: str, func: Callable[..., Any], *, doc: str = "") -> None:
        """Expose a host Python function safely as a NanoCode callable."""
        wrapped = self.interpreter.bridge.wrap_host_function(name, func, doc=doc)
        self.interpreter.globals.define(name, wrapped)
        self._known_globals[name] = Symbol(name=name, kind="builtin", used=True)

    def reset(self) -> None:
        """Reset all user-defined globals while preserving builtins and host registrations."""
        keep = set(self.interpreter.builtins.keys()) | set(self._known_globals.keys())
        self.interpreter.globals.values = {
            k: v for k, v in self.interpreter.globals.values.items() if k in keep
        }

    def compile(
        self,
        source: str,
        *,
        filename: str = "<stdin>",
        persist_globals: bool = False,
        raise_on_error: bool = True,
    ) -> CompileResult:
        """Lex, parse, and semantically analyze NanoCode source text."""
        try:
            tokens = Lexer(source, filename=filename).tokenize()
            self.plugins.emit_after_lex(tokens, filename)

            program = Parser(tokens, source=source, filename=filename).parse()
            self.plugins.emit_after_parse(program, filename)

            initial_syms: dict[str, Symbol] = dict(self._known_globals)
            if persist_globals:
                for name, val in self.interpreter.user_globals.items():
                    if isinstance(val, NanoFunction):
                        min_a = sum(1 for p in val.params if p.name not in val.defaults)
                        initial_syms[name] = Symbol(
                            name=name,
                            kind="fn",
                            min_arity=min_a,
                            max_arity=len(val.params),
                            used=True,
                        )
                    else:
                        initial_syms[name] = Symbol(name=name, kind="var", used=True)

            analyzer = SemanticAnalyzer(
                builtin_names=self.interpreter.builtin_names,
                source=source,
                allow_redeclare_globals=self.allow_redeclare_globals,
                initial_globals=initial_syms,
            )
            analysis = analyzer.analyze(program, raise_on_error=False)
            self.plugins.emit_after_analyze(analysis, filename)

            blocking = analysis.diagnostics if self.strict else analysis.errors
            if raise_on_error and blocking:
                first = blocking[0]
                err = NanoSemanticError(
                    first.message,
                    first.span,
                    diagnostics=blocking,
                    code=first.code,
                    hint=first.hint,
                    source=source,
                )
                self.plugins.emit_error(err, source)
                raise err

            return CompileResult(
                filename=filename,
                source=source,
                tokens=tokens,
                program=program,
                analysis=analysis,
            )
        except NanoSemanticError:
            raise
        except NanoError as exc:
            self.plugins.emit_error(exc, source)
            raise

    def run(
        self,
        source: str,
        *,
        filename: str = "<stdin>",
        persist_globals: bool = False,
    ) -> Any:
        """Compile and execute NanoCode source text, returning the last expression value."""
        compiled = self.compile(
            source,
            filename=filename,
            persist_globals=persist_globals,
            raise_on_error=True,
        )
        return self.interpreter.execute(compiled.program, filename=filename, source=source)

    def run_file(self, path: str | Path, *, args: list[str] | None = None) -> Any:
        """Load and execute a ``.nano`` source file."""
        file_path = Path(path)
        source = file_path.read_text(encoding="utf-8")
        if args is not None:
            self.register_value("ARGS", list(args))
        return self.run(source, filename=str(file_path))

    def eval(self, source: str, *, persist_globals: bool = False) -> Any:
        """Evaluate a NanoCode expression or snippet and return a Python value."""
        result = self.run(source, filename="<eval>", persist_globals=persist_globals)
        return self.interpreter.bridge.to_python(result)

    def inspect(self, source: str, *, filename: str = "<stdin>") -> ProgramContext:
        """Return an AI-friendly structured snapshot of source compilation."""
        try:
            tokens = Lexer(source, filename=filename).tokenize()
            program = Parser(tokens, source=source, filename=filename).parse()
            analyzer = SemanticAnalyzer(
                builtin_names=self.interpreter.builtin_names,
                source=source,
                allow_redeclare_globals=self.allow_redeclare_globals,
                initial_globals=self._known_globals,
            )
            analysis = analyzer.analyze(program, raise_on_error=False)
            return AIContextBuilder.build(
                source,
                filename=filename,
                tokens=tokens,
                program=program,
                analysis=analysis,
            )
        except NanoError as exc:
            return AIContextBuilder.build(
                source,
                filename=filename,
                diagnostics=[exc.diagnostic],
            )
