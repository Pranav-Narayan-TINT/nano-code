"""Command-line interface for the NanoCode programming language."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .ai.context import AIContextBuilder
from .ai.interfaces import TracingHook
from .ast_nodes import ast_to_dict
from .errors import NanoError, NanoExit
from .pipeline import NanoEngine
from .repl import NanoREPL


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nanocode",
        description="NanoCode — Powerful underneath. Simple on the surface.",
    )
    parser.add_argument("--version", action="version", version=f"nanocode {__version__}")
    parser.add_argument(
        "-c",
        "--command",
        metavar="CODE",
        help="Execute inline NanoCode snippet and exit.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat semantic warnings as errors.",
    )
    parser.add_argument(
        "--allow-py",
        action="append",
        default=[],
        metavar="MODULE",
        help="Allow an additional Python module for 'use py.<module>' (repeatable).",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI colors in diagnostic output.",
    )
    parser.add_argument(
        "--trace",
        action="store_true",
        help="Print lifecycle trace events while compiling and running.",
    )

    subparsers = parser.add_subparsers(dest="subcommand")

    # run
    p_run = subparsers.add_parser("run", help="Run a .nano source file.")
    p_run.add_argument("file", help="Path to the .nano source file.")
    p_run.add_argument("args", nargs=argparse.REMAINDER, help="Arguments passed to the program as ARGS.")

    # check
    p_check = subparsers.add_parser("check", help="Lex, parse, and semantically check a .nano file.")
    p_check.add_argument("file", help="Path to the .nano source file.")
    p_check.add_argument("--json", action="store_true", help="Output diagnostics in JSON format.")

    # tokens
    p_tokens = subparsers.add_parser("tokens", help="Display tokens for a .nano source file.")
    p_tokens.add_argument("file", help="Path to the .nano source file.")
    p_tokens.add_argument("--json", action="store_true", help="Output tokens in JSON format.")

    # ast
    p_ast = subparsers.add_parser("ast", help="Display the AST for a .nano source file.")
    p_ast.add_argument("file", help="Path to the .nano source file.")
    p_ast.add_argument("--no-spans", action="store_true", help="Omit source span metadata from AST output.")

    # context (AI-friendly full bundle)
    p_ctx = subparsers.add_parser("context", help="Export full JSON context (tokens, AST, symbols, diagnostics).")
    p_ctx.add_argument("file", help="Path to the .nano source file.")

    # eval
    p_eval = subparsers.add_parser("eval", help="Evaluate an inline NanoCode snippet.")
    p_eval.add_argument("code", help="NanoCode source code to execute.")

    # repl
    subparsers.add_parser("repl", help="Start the interactive NanoCode REPL.")

    # version
    subparsers.add_parser("version", help="Print the NanoCode version.")

    return parser


def _make_engine(args: argparse.Namespace) -> NanoEngine:
    engine = NanoEngine(strict=args.strict)
    for mod in args.allow_py:
        engine.allow_module(mod)
    if args.trace:
        engine.register_hook(TracingHook(emit=lambda msg: print(msg, file=sys.stderr)))
    return engine


def _read_source(file_arg: str) -> tuple[Path, str] | None:
    path = Path(file_arg)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return None
    try:
        return path, path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"error: could not read {path}: {exc}", file=sys.stderr)
        return None


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``nanocode`` CLI."""
    raw_args = list(sys.argv[1:] if argv is None else argv)

    # Shorthand: `nanocode script.nano arg1 arg2` -> `nanocode run script.nano arg1 arg2`
    known_subcommands = {"run", "check", "tokens", "ast", "context", "eval", "repl", "version"}
    rewritten: list[str] = []
    i = 0
    while i < len(raw_args):
        tok = raw_args[i]
        if tok in ("-h", "--help", "--version"):
            rewritten.append(tok)
            i += 1
            continue
        if tok in ("-c", "--command", "--allow-py"):
            rewritten.append(tok)
            if i + 1 < len(raw_args):
                rewritten.append(raw_args[i + 1])
                i += 2
            else:
                i += 1
            continue
        if tok.startswith("-"):
            rewritten.append(tok)
            i += 1
            continue
        if tok not in known_subcommands and (tok.endswith(".nano") or Path(tok).is_file()):
            rewritten.append("run")
            rewritten.extend(raw_args[i:])
            break
        rewritten.extend(raw_args[i:])
        break

    parser = _build_parser()
    args = parser.parse_args(rewritten)
    use_color = (not args.no_color) and sys.stderr.isatty()
    engine = _make_engine(args)

    # Inline -c / --command flag
    if args.command is not None:
        try:
            engine.run(args.command, filename="<eval>")
            return 0
        except NanoExit as exc:
            return exc.exit_code
        except NanoError as exc:
            print(exc.format(source=args.command, color=use_color), file=sys.stderr)
            return 1

    sub = args.subcommand

    if sub is None or sub == "repl":
        repl = NanoREPL(engine=engine, color=use_color)
        return repl.run()

    if sub == "version":
        print(f"nanocode {__version__}")
        return 0

    if sub == "eval":
        try:
            engine.run(args.code, filename="<eval>")
            return 0
        except NanoExit as exc:
            return exc.exit_code
        except NanoError as exc:
            print(exc.format(source=args.code, color=use_color), file=sys.stderr)
            return 1

    if sub == "run":
        loaded = _read_source(args.file)
        if loaded is None:
            return 1
        path, source = loaded
        if path.suffix != ".nano":
            print(f"warning: '{path.name}' does not have the '.nano' extension", file=sys.stderr)
        engine.register_value("ARGS", list(args.args))
        try:
            engine.run(source, filename=str(path))
            return 0
        except NanoExit as exc:
            return exc.exit_code
        except NanoError as exc:
            print(exc.format(source=source, color=use_color), file=sys.stderr)
            return 1

    if sub == "check":
        loaded = _read_source(args.file)
        if loaded is None:
            return 1
        path, source = loaded
        try:
            compiled = engine.compile(source, filename=str(path), raise_on_error=False)
            diags = compiled.analysis.diagnostics
            blocking = compiled.analysis.diagnostics if args.strict else compiled.analysis.errors
            if args.json:
                print(json.dumps({"ok": not blocking, "diagnostics": [d.to_dict() for d in diags]}, indent=2))
            else:
                for d in diags:
                    print(d.format(source=source, color=use_color), file=sys.stderr)
                if not blocking:
                    warn_note = f" ({len(compiled.analysis.warnings)} warning(s))" if compiled.analysis.warnings else ""
                    print(f"OK: {path}{warn_note}")
            return 1 if blocking else 0
        except NanoError as exc:
            if args.json:
                print(json.dumps({"ok": False, "diagnostics": [exc.to_dict()]}, indent=2))
            else:
                print(exc.format(source=source, color=use_color), file=sys.stderr)
            return 1

    if sub == "tokens":
        loaded = _read_source(args.file)
        if loaded is None:
            return 1
        path, source = loaded
        try:
            from .lexer import Lexer

            tokens = Lexer(source, filename=str(path)).tokenize()
            if args.json:
                print(json.dumps([t.to_dict() for t in tokens], indent=2))
            else:
                for tok in tokens:
                    print(tok)
            return 0
        except NanoError as exc:
            print(exc.format(source=source, color=use_color), file=sys.stderr)
            return 1

    if sub == "ast":
        loaded = _read_source(args.file)
        if loaded is None:
            return 1
        path, source = loaded
        try:
            compiled = engine.compile(source, filename=str(path), raise_on_error=False)
            print(json.dumps(ast_to_dict(compiled.program, include_spans=not args.no_spans), indent=2))
            return 0
        except NanoError as exc:
            print(exc.format(source=source, color=use_color), file=sys.stderr)
            return 1

    if sub == "context":
        loaded = _read_source(args.file)
        if loaded is None:
            return 1
        path, source = loaded
        ctx = engine.inspect(source, filename=str(path))
        print(ctx.to_json())
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
