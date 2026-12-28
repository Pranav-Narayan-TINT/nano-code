"""Interactive multi-line Read-Eval-Print Loop (REPL) for NanoCode."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable

from .ast_nodes import ast_to_dict
from .errors import NanoError, NanoExit, NanoLexError
from .lexer import Lexer
from .pipeline import NanoEngine
from .tokens import BLOCK_OPEN_TOKENS, TokenType
from .values import format_value

try:
    import readline  # noqa: F401
except ImportError:
    pass

REPL_HELP = """\
NanoCode REPL Commands:
  :help             Show this help message
  :vars             List user-defined variables and functions
  :tokens <code>    Inspect tokenized output for a snippet
  :ast <code>       Inspect AST JSON for a snippet
  :load <file>      Execute a .nano file inside the current session
  :reset            Clear all user-defined variables and functions
  :quit / :exit     Leave the REPL
"""


def needs_more_input(source: str) -> bool:
    """Return True if *source* has unclosed blocks or delimiters."""
    try:
        tokens = Lexer(source, filename="<repl>").tokenize()
    except NanoLexError:
        # Let the parser/compiler report the real lexical error immediately.
        return False

    block_depth = 0
    paren_depth = 0
    bracket_depth = 0
    brace_depth = 0

    for tok in tokens:
        if tok.type in BLOCK_OPEN_TOKENS:
            block_depth += 1
        elif tok.type == TokenType.END:
            block_depth = max(0, block_depth - 1)
        elif tok.type == TokenType.LPAREN:
            paren_depth += 1
        elif tok.type == TokenType.RPAREN:
            paren_depth = max(0, paren_depth - 1)
        elif tok.type == TokenType.LBRACKET:
            bracket_depth += 1
        elif tok.type == TokenType.RBRACKET:
            bracket_depth = max(0, bracket_depth - 1)
        elif tok.type == TokenType.LBRACE:
            brace_depth += 1
        elif tok.type == TokenType.RBRACE:
            brace_depth = max(0, brace_depth - 1)

    return block_depth > 0 or paren_depth > 0 or bracket_depth > 0 or brace_depth > 0


class NanoREPL:
    """Interactive REPL session backed by a persistent :class:`NanoEngine`."""

    def __init__(
        self,
        engine: NanoEngine | None = None,
        *,
        input_fn: Callable[[str], str] | None = None,
        output_fn: Callable[[str], None] | None = None,
        color: bool | None = None,
        banner: bool = True,
    ) -> None:
        self.output_fn: Callable[[str], None] = output_fn or print
        self.input_fn: Callable[[str], str] = input_fn or input
        self.color = sys.stderr.isatty() if color is None else color
        self.banner = banner
        self.engine = engine or NanoEngine(
            input_fn=self.input_fn,
            output_fn=self.output_fn,
            allow_redeclare_globals=True,
        )
        # Always allow top-level redeclarations interactively.
        self.engine.allow_redeclare_globals = True

    def run(self) -> int:
        """Start the REPL loop and return an exit status code."""
        if self.banner:
            from . import __version__

            self.output_fn(f"NanoCode {__version__} — Powerful underneath. Simple on the surface.")
            self.output_fn("Type ':help' for commands, ':quit' to exit.")

        buffer: list[str] = []
        while True:
            prompt = "... " if buffer else "nano> "
            try:
                line = self.input_fn(prompt)
            except EOFError:
                self.output_fn("")
                return 0
            except KeyboardInterrupt:
                buffer.clear()
                self.output_fn("")
                self.output_fn("(input cancelled)")
                continue

            stripped = line.strip()
            if not buffer and not stripped:
                continue

            if not buffer and stripped.startswith(":"):
                should_exit = self._handle_command(stripped)
                if should_exit:
                    return 0
                continue

            buffer.append(line)
            combined = "\n".join(buffer)
            if needs_more_input(combined):
                continue

            buffer.clear()
            try:
                result = self.engine.run(combined, filename="<repl>", persist_globals=True)
                if result is not None:
                    self.output_fn(format_value(result, repr_strings=True))
            except NanoExit as exc:
                return exc.exit_code
            except NanoError as exc:
                self.output_fn(exc.format(source=combined, color=self.color))

    def _handle_command(self, cmd_line: str) -> bool:
        parts = cmd_line.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in (":quit", ":exit", ":q"):
            return True
        if cmd in (":help", ":h"):
            self.output_fn(REPL_HELP.rstrip())
            return False
        if cmd == ":reset":
            self.engine.reset()
            self.output_fn("Session reset.")
            return False
        if cmd == ":vars":
            user_globals = self.engine.interpreter.user_globals
            if not user_globals:
                self.output_fn("(no user-defined variables)")
            else:
                for name, val in sorted(user_globals.items()):
                    self.output_fn(f"  {name} = {format_value(val, repr_strings=True)}")
            return False
        if cmd == ":tokens":
            if not arg:
                self.output_fn("Usage: :tokens <code>")
                return False
            try:
                tokens = Lexer(arg, filename="<repl>").tokenize()
                for tok in tokens:
                    self.output_fn(f"  {tok}")
            except NanoError as exc:
                self.output_fn(exc.format(source=arg, color=self.color))
            return False
        if cmd == ":ast":
            if not arg:
                self.output_fn("Usage: :ast <code>")
                return False
            try:
                compiled = self.engine.compile(arg, filename="<repl>", persist_globals=True, raise_on_error=False)
                self.output_fn(json.dumps(ast_to_dict(compiled.program, include_spans=False), indent=2))
            except NanoError as exc:
                self.output_fn(exc.format(source=arg, color=self.color))
            return False
        if cmd == ":load":
            if not arg:
                self.output_fn("Usage: :load <file.nano>")
                return False
            path = Path(arg)
            if not path.is_file():
                self.output_fn(f"File not found: {path}")
                return False
            try:
                source = path.read_text(encoding="utf-8")
                self.engine.run(source, filename=str(path), persist_globals=True)
                self.output_fn(f"Loaded {path}")
            except NanoError as exc:
                self.output_fn(exc.format(color=self.color))
            return False

        self.output_fn(f"Unknown command '{cmd}'. Type ':help' for available commands.")
        return False
