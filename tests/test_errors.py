"""Tests for NanoCode diagnostic formatting and runtime error handling."""

import pytest

from nanocode import NanoEngine, NanoRuntimeError


def test_runtime_division_by_zero_with_source_snippet():
    src = "let a = 10\nlet b = 0\nprint a / b\n"
    with pytest.raises(NanoRuntimeError) as exc_info:
        NanoEngine().run(src, filename="math.nano")
    formatted = exc_info.value.format(source=src)
    assert "E418" in formatted
    assert "math.nano:3:" in formatted
    assert "print a / b" in formatted
    assert "^" in formatted


def test_runtime_call_stack_trace():
    src = """fn inner()
    let x = [1]
    give x[5]
end

fn outer()
    give inner()
end

outer()
"""
    with pytest.raises(NanoRuntimeError) as exc_info:
        NanoEngine().run(src, filename="stack.nano")
    formatted = exc_info.value.format(source=src)
    assert "traceback" in formatted
    assert "at outer" in formatted
    assert "at inner" in formatted


def test_diagnostic_to_dict_structure():
    src = "let x = unknown_var\n"
    with pytest.raises(Exception) as exc_info:
        NanoEngine().compile(src, filename="diag.nano")
    data = exc_info.value.to_dict()
    assert data["severity"] == "error"
    assert data["code"] == "E308"
    assert data["span"]["file"] == "diag.nano"
    assert data["span"]["line"] == 1
    assert "hint" in data


def test_map_missing_key_and_non_numeric_errors():
    engine = NanoEngine()
    with pytest.raises(NanoRuntimeError) as exc1:
        engine.run('let m = {a: 1}\nprint m["b"]')
    assert exc1.value.code == "E404"

    with pytest.raises(NanoRuntimeError) as exc2:
        engine.run('let x = 1\nlet y = "two"\nprint x + y')
    assert exc2.value.code == "E409"

    with pytest.raises(NanoRuntimeError) as exc3:
        engine.run("repeat -1\n  print 1\nend")
    assert exc3.value.code == "E406"
