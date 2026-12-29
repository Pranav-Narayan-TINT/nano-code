# Contributing to NanoCode

Thank you for your interest in contributing to **NanoCode**!

## Philosophy

NanoCode is guided by a single principle:

> **"Powerful underneath. Simple on the surface."**

Changes should preserve readability, clarity, clean modular boundaries, and strong automated test coverage.

## Development Setup

```bash
git clone https://github.com/Pranav-Narayan-TINT/nano-code.git
cd nano-code
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Run the test suite:

```bash
pytest
```

## Architecture Overview

- `src/nanocode/tokens.py` — Token types, keywords, and `Token` dataclass.
- `src/nanocode/errors.py` — Source spans, diagnostics, and exception hierarchy.
- `src/nanocode/lexer.py` — Tokenizer and string/f-string lexer.
- `src/nanocode/ast_nodes.py` — Typed AST node definitions and JSON serialization.
- `src/nanocode/parser.py` — Recursive-descent parser.
- `src/nanocode/semantic.py` — Lexical scope resolution and semantic analysis.
- `src/nanocode/values.py` — Runtime values and Python/NanoCode conversion.
- `src/nanocode/builtins.py` — Standard built-in functions and value methods.
- `src/nanocode/interop.py` — Sandboxed Python interoperability layer.
- `src/nanocode/interpreter.py` — Tree-walking interpreter and runtime environment.
- `src/nanocode/ai/` — Extensible AI provider protocols, hooks, and context builders.
- `src/nanocode/pipeline.py` — Orchestrated compilation pipeline and `NanoEngine` API.
- `src/nanocode/repl.py` — Interactive multi-line REPL.
- `src/nanocode/cli.py` — Command-line interface.

## Guidelines

1. **Add type hints and docstrings** to all new public modules, classes, and functions.
2. **Keep zero mandatory runtime dependencies** for the core language package.
3. **Write tests** for every new syntax rule, semantic check, builtin, and edge case.
4. **Update documentation** in `docs/` and `README.md` when changing language behavior.
5. **Respect safety boundaries** in `interop.py`; never bypass attribute or module policies.

## Submitting a Pull Request

1. Fork the repository and create a feature branch from `main`.
2. Make focused, well-tested commits.
3. Run `pytest` and ensure all tests pass.
4. Open a pull request describing the motivation, design, and test coverage.

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
