"""Structured diagnostics, source locations, and error types for NanoCode."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """Represents a half-open span inside a NanoCode source file.

    Lines and columns are 1-based for human-readable diagnostics.
    """

    file: str = "<stdin>"
    line: int = 1
    column: int = 1
    end_line: int = 1
    end_column: int = 1

    def to_dict(self) -> dict[str, Any]:
        """Serialize the span to a JSON-compatible dictionary."""
        return {
            "file": self.file,
            "line": self.line,
            "column": self.column,
            "end_line": self.end_line,
            "end_column": self.end_column,
        }

    def __str__(self) -> str:
        return f"{self.file}:{self.line}:{self.column}"


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """A structured compiler or runtime diagnostic message.

    Designed for both crisp terminal rendering and machine consumption
    by editors, test harnesses, and AI-assisted repair pipelines.
    """

    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    span: SourceSpan = field(default_factory=SourceSpan)
    hint: str | None = None
    source_line: str | None = None

    def format(self, source: str | None = None, *, color: bool = False) -> str:
        """Render the diagnostic with source context and caret underline."""
        header_label = f"{self.severity}[{self.code}]"
        if color:
            ansi = "\033[1;31m" if self.severity == "error" else "\033[1;33m"
            reset = "\033[0m"
            dim = "\033[2m"
            cyan = "\033[36m"
            header = f"{ansi}{header_label}{reset}: {self.message}"
            location = f"  {dim}-->{reset} {self.span}"
        else:
            header = f"{header_label}: {self.message}"
            location = f"  --> {self.span}"

        parts = [header, location]
        line_text = self.source_line
        if line_text is None and source is not None:
            lines = source.splitlines()
            if 1 <= self.span.line <= len(lines):
                line_text = lines[self.span.line - 1]

        if line_text is not None:
            gutter = str(self.span.line)
            pad = " " * len(gutter)
            col = max(1, self.span.column)
            if self.span.end_line == self.span.line and self.span.end_column > col:
                width = self.span.end_column - col
            else:
                width = 1
            caret = " " * (col - 1) + "^" * max(1, width)
            if color:
                parts.append(f"  {dim}{pad} |{reset}")
                parts.append(f"  {dim}{gutter} |{reset} {line_text}")
                parts.append(f"  {dim}{pad} |{reset} {ansi}{caret}{reset}")
            else:
                parts.append(f"  {pad} |")
                parts.append(f"  {gutter} | {line_text}")
                parts.append(f"  {pad} | {caret}")

        if self.hint:
            if color:
                parts.append(f"  {cyan}hint{reset}: {self.hint}")
            else:
                parts.append(f"  hint: {self.hint}")

        return "\n".join(parts)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the diagnostic to a JSON-compatible dictionary."""
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "span": self.span.to_dict(),
            "hint": self.hint,
        }


class NanoError(Exception):
    """Base exception for all NanoCode language errors."""

    default_code: str = "E000"

    def __init__(
        self,
        message: str,
        span: SourceSpan | None = None,
        *,
        code: str | None = None,
        hint: str | None = None,
        source: str | None = None,
    ) -> None:
        self.message = message
        self.span = span or SourceSpan()
        self.code = code or self.default_code
        self.hint = hint
        self.source = source
        self.diagnostic = Diagnostic(
            severity="error",
            code=self.code,
            message=message,
            span=self.span,
            hint=hint,
        )
        super().__init__(self.format(source=source))

    def format(self, source: str | None = None, *, color: bool = False) -> str:
        """Format this error with source context."""
        return self.diagnostic.format(source=source or self.source, color=color)

    def to_dict(self) -> dict[str, Any]:
        """Return a structured representation for tooling and AI integrations."""
        return self.diagnostic.to_dict()


class NanoLexError(NanoError):
    """Raised when the lexer encounters invalid source characters or literals."""

    default_code = "E100"


class NanoParseError(NanoError):
    """Raised when the parser encounters invalid syntax."""

    default_code = "E200"


class NanoSemanticError(NanoError):
    """Raised when semantic analysis finds one or more errors."""

    default_code = "E300"

    def __init__(
        self,
        message: str,
        span: SourceSpan | None = None,
        *,
        diagnostics: list[Diagnostic] | None = None,
        code: str | None = None,
        hint: str | None = None,
        source: str | None = None,
    ) -> None:
        self.diagnostics = diagnostics or []
        super().__init__(message, span, code=code, hint=hint, source=source)

    def format(self, source: str | None = None, *, color: bool = False) -> str:
        if not self.diagnostics:
            return super().format(source=source, color=color)
        src = source or self.source
        return "\n\n".join(d.format(source=src, color=color) for d in self.diagnostics)


class NanoRuntimeError(NanoError):
    """Raised when an error occurs during program execution."""

    default_code = "E400"

    def __init__(
        self,
        message: str,
        span: SourceSpan | None = None,
        *,
        call_stack: list[tuple[str, SourceSpan]] | None = None,
        code: str | None = None,
        hint: str | None = None,
        source: str | None = None,
    ) -> None:
        self.call_stack = call_stack or []
        super().__init__(message, span, code=code, hint=hint, source=source)

    def format(self, source: str | None = None, *, color: bool = False) -> str:
        base = super().format(source=source, color=color)
        if not self.call_stack:
            return base
        frames = ["  traceback (most recent call last):"]
        for fn_name, frame_span in self.call_stack:
            frames.append(f"    at {fn_name} ({frame_span})")
        return base + "\n" + "\n".join(frames)


class NanoInteropError(NanoRuntimeError):
    """Raised when Python interoperability violates safety policy or fails."""

    default_code = "E500"


class NanoImportError(NanoRuntimeError):
    """Raised when a NanoCode module cannot be located or loaded."""

    default_code = "E510"


class NanoExit(Exception):
    """Internal exception raised by the ``exit()`` built-in."""

    def __init__(self, exit_code: int = 0) -> None:
        self.exit_code = exit_code
        super().__init__(f"Program exited with code {exit_code}")
