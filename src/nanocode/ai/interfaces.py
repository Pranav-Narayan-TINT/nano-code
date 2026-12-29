"""Extensible AI integration protocols, hooks, and provider interfaces."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, runtime_checkable

from ..ast_nodes import Program, Stmt
from ..errors import Diagnostic, NanoError
from ..semantic import AnalysisResult
from ..tokens import Token


@dataclass(frozen=True, slots=True)
class AIResponse:
    """Structured result returned by an :class:`AIProvider`."""

    available: bool
    provider: str
    content: str
    suggestions: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class AIProvider(Protocol):
    """Protocol for pluggable AI backends integrated with NanoCode.

    Implementations may wrap local LLMs, cloud APIs, or rule-based analyzers.
    NanoCode's core runtime has no dependency on any specific AI vendor.
    """

    @property
    def name(self) -> str: ...

    def complete(self, prompt: str, *, context: dict[str, Any] | None = None) -> AIResponse: ...

    def explain_error(self, error: NanoError, *, source: str = "") -> AIResponse: ...

    def suggest_fix(self, error: NanoError, *, source: str = "") -> AIResponse: ...


class NullAIProvider:
    """Default offline provider that honestly reports no AI backend is configured."""

    @property
    def name(self) -> str:
        return "none"

    def complete(self, prompt: str, *, context: dict[str, Any] | None = None) -> AIResponse:
        return AIResponse(
            available=False,
            provider=self.name,
            content="No AI provider is configured. Register a custom AIProvider to enable completions.",
            metadata={"prompt_length": len(prompt), "has_context": context is not None},
        )

    def explain_error(self, error: NanoError, *, source: str = "") -> AIResponse:
        return AIResponse(
            available=False,
            provider=self.name,
            content=f"No AI provider is configured. Raw diagnostic:\n{error.format(source=source)}",
            metadata={"code": error.code},
        )

    def suggest_fix(self, error: NanoError, *, source: str = "") -> AIResponse:
        suggestions = [error.hint] if error.hint else []
        return AIResponse(
            available=False,
            provider=self.name,
            content="No AI provider is configured to generate automated fixes.",
            suggestions=suggestions,
            metadata={"code": error.code},
        )


@runtime_checkable
class RuntimeHook(Protocol):
    """Lifecycle hook protocol for linters, tracers, optimizers, and AI agents."""

    def on_after_lex(self, tokens: list[Token], filename: str) -> None: ...

    def on_after_parse(self, program: Program, filename: str) -> None: ...

    def on_after_analyze(self, result: AnalysisResult, filename: str) -> None: ...

    def on_before_stmt(self, stmt: Stmt) -> None: ...

    def on_error(self, error: NanoError, source: str) -> None: ...


class BaseRuntimeHook:
    """No-op base class so extensions only override the hooks they need."""

    def on_after_lex(self, tokens: list[Token], filename: str) -> None:
        pass

    def on_after_parse(self, program: Program, filename: str) -> None:
        pass

    def on_after_analyze(self, result: AnalysisResult, filename: str) -> None:
        pass

    def on_before_stmt(self, stmt: Stmt) -> None:
        pass

    def on_error(self, error: NanoError, source: str) -> None:
        pass


class TracingHook(BaseRuntimeHook):
    """Built-in lifecycle hook that records execution trace events."""

    def __init__(self, emit: Callable[[str], None] | None = None) -> None:
        self.events: list[str] = []
        self._emit = emit

    def _record(self, message: str) -> None:
        self.events.append(message)
        if self._emit is not None:
            self._emit(message)

    def on_after_lex(self, tokens: list[Token], filename: str) -> None:
        self._record(f"[trace] lexed {len(tokens)} token(s) from {filename}")

    def on_after_parse(self, program: Program, filename: str) -> None:
        self._record(f"[trace] parsed {len(program.statements)} top-level statement(s) from {filename}")

    def on_after_analyze(self, result: AnalysisResult, filename: str) -> None:
        self._record(
            f"[trace] analyzed {filename}: {len(result.errors)} error(s), {len(result.warnings)} warning(s)"
        )

    def on_before_stmt(self, stmt: Stmt) -> None:
        self._record(f"[trace] exec {type(stmt).__name__} at {stmt.span}")

    def on_error(self, error: NanoError, source: str) -> None:
        self._record(f"[trace] error {error.code} at {error.span}: {error.message}")


class PluginRegistry:
    """Manages registered AI providers, lifecycle hooks, and host extensions."""

    def __init__(self, ai_provider: AIProvider | None = None) -> None:
        self._ai_provider: AIProvider = ai_provider or NullAIProvider()
        self._hooks: list[RuntimeHook] = []

    @property
    def ai_provider(self) -> AIProvider:
        return self._ai_provider

    def set_ai_provider(self, provider: AIProvider) -> None:
        """Replace the active AI provider."""
        self._ai_provider = provider

    def register_hook(self, hook: RuntimeHook) -> None:
        """Attach a :class:`RuntimeHook` to the pipeline."""
        self._hooks.append(hook)

    def unregister_hook(self, hook: RuntimeHook) -> None:
        """Detach a previously registered hook if present."""
        if hook in self._hooks:
            self._hooks.remove(hook)

    @property
    def hooks(self) -> list[RuntimeHook]:
        return list(self._hooks)

    def emit_after_lex(self, tokens: list[Token], filename: str) -> None:
        for hook in self._hooks:
            hook.on_after_lex(tokens, filename)

    def emit_after_parse(self, program: Program, filename: str) -> None:
        for hook in self._hooks:
            hook.on_after_parse(program, filename)

    def emit_after_analyze(self, result: AnalysisResult, filename: str) -> None:
        for hook in self._hooks:
            hook.on_after_analyze(result, filename)

    def emit_before_stmt(self, stmt: Stmt) -> None:
        for hook in self._hooks:
            hook.on_before_stmt(stmt)

    def emit_error(self, error: NanoError, source: str) -> None:
        for hook in self._hooks:
            hook.on_error(error, source)


def diagnostics_to_list(diagnostics: list[Diagnostic]) -> list[dict[str, Any]]:
    """Serialize a list of diagnostics for AI repair loops or IDE tools."""
    return [d.to_dict() for d in diagnostics]
