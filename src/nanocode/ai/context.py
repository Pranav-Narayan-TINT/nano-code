"""Structured context builders that make NanoCode natively AI-friendly."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..ast_nodes import Program, ast_to_dict
from ..errors import Diagnostic
from ..semantic import AnalysisResult
from ..tokens import KEYWORDS, Token

NANOCODE_LANGUAGE_SPEC: str = """\
NanoCode Syntax Summary (compact reference for AI tools):
- Variables: let x = 10; x = x + 1 (also +=, -=, *=, /=)
- Functions: fn name(a, b = 1) ... give result ... end
- Anonymous functions: fn(x) give x * 2 end
- Output: print expr1, expr2   (or print(expr1, expr2))
- Input: let name = ask "Prompt: "
- Conditions: if cond ... elif cond2 ... else ... end  (or 'else if')
- Loops:
    loop cond ... end
    loop ... stop ... end
    repeat 5 ... end
    repeat 5 as i ... end
    repeat item in collection ... end
    Control flow: stop (break), skip (continue)
- Types: int, float, str, f"Hello {name}", bool (true/false), none, list [...], map {k: v}, range a..b
- Logical ops: and, or, not; Equality: ==, !=; Membership: in; Power: **
- Modules & Safe Python Interop:
    use "helpers.nano" as h
    use py.math as m
- Comments start with '#'
"""


@dataclass(slots=True)
class ProgramContext:
    """Machine-readable snapshot of a NanoCode program for AI agents and tooling."""

    filename: str
    source: str
    tokens: list[dict[str, Any]] = field(default_factory=list)
    ast: dict[str, Any] | None = None
    symbols: dict[str, Any] | None = None
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    language_spec: str = NANOCODE_LANGUAGE_SPEC

    def to_dict(self) -> dict[str, Any]:
        """Serialize the complete program context to a dictionary."""
        return {
            "filename": self.filename,
            "source": self.source,
            "tokens": self.tokens,
            "ast": self.ast,
            "symbols": self.symbols,
            "diagnostics": self.diagnostics,
            "language_spec": self.language_spec,
        }

    def to_json(self, *, indent: int = 2) -> str:
        """Serialize the program context as formatted JSON."""
        return json.dumps(self.to_dict(), indent=indent)


class AIContextBuilder:
    """Builds compact, structured snapshots of NanoCode compilation state."""

    @staticmethod
    def language_overview() -> dict[str, Any]:
        """Return machine-readable metadata about the NanoCode language."""
        return {
            "name": "NanoCode",
            "extension": ".nano",
            "philosophy": "Powerful underneath. Simple on the surface.",
            "keywords": sorted(KEYWORDS.keys()),
            "spec": NANOCODE_LANGUAGE_SPEC,
        }

    @staticmethod
    def build(
        source: str,
        *,
        filename: str = "<stdin>",
        tokens: list[Token] | None = None,
        program: Program | None = None,
        analysis: AnalysisResult | None = None,
        diagnostics: list[Diagnostic] | None = None,
        include_spans: bool = True,
    ) -> ProgramContext:
        """Assemble a :class:`ProgramContext` from whichever pipeline outputs exist."""
        diag_list: list[Diagnostic] = []
        if analysis is not None:
            diag_list.extend(analysis.diagnostics)
        if diagnostics:
            diag_list.extend(diagnostics)

        return ProgramContext(
            filename=filename,
            source=source,
            tokens=[t.to_dict() for t in tokens] if tokens is not None else [],
            ast=ast_to_dict(program, include_spans=include_spans) if program is not None else None,
            symbols=analysis.symbols_to_dict() if analysis is not None else None,
            diagnostics=[d.to_dict() for d in diag_list],
        )
