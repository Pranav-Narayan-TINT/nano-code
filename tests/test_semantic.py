"""Tests for NanoCode semantic analysis."""

import pytest

from nanocode import NanoEngine, NanoSemanticError, SemanticAnalyzer, parse


def test_undefined_variable_with_suggestion():
    src = "let count = 10\nprint conut"
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile(src)
    err = exc_info.value
    assert err.code == "E308"
    assert "count" in (err.hint or "")


def test_assign_to_undeclared_variable():
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("x = 5")
    assert exc_info.value.code == "E304"


def test_duplicate_declaration_in_same_scope():
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("let x = 1\nlet x = 2")
    assert exc_info.value.code == "E301"


def test_give_outside_function():
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("give 42")
    assert exc_info.value.code == "E305"


def test_stop_and_skip_outside_loop():
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("stop")
    assert exc_info.value.code == "E306"

    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("skip")
    assert exc_info.value.code == "E307"


def test_stop_inside_function_inside_loop_rejected():
    src = """
repeat 3
    fn helper()
        stop
    end
end
"""
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile(src)
    assert exc_info.value.code == "E306"


def test_arity_and_parameter_checks():
    src = """
fn add(a, b)
    give a + b
end
add(1)
"""
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile(src)
    assert exc_info.value.code == "E310"

    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("fn f(a, a)\n  give a\nend")
    assert exc_info.value.code == "E302"

    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("fn f(a = 1, b)\n  give a + b\nend")
    assert exc_info.value.code == "E303"


def test_literal_type_mismatch_caught_statically():
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile('let x = "hello" - 1')
    assert exc_info.value.code == "E311"


def test_warnings_unreachable_and_div_zero():
    src = """
fn f()
    give 1
    print "never"
end
let y = 10 / 0
"""
    prog = parse(src)
    result = SemanticAnalyzer(builtin_names=frozenset({"print"})).analyze(prog)
    codes = {d.code for d in result.warnings}
    assert "W302" in codes
    assert "W303" in codes


def test_strict_mode_treats_warnings_as_errors():
    engine = NanoEngine(strict=True)
    with pytest.raises(NanoSemanticError):
        engine.compile("let y = 1 / 0")


def test_self_reference_in_let_caught():
    with pytest.raises(NanoSemanticError) as exc_info:
        NanoEngine().compile("let x = x + 1")
    assert exc_info.value.code == "E308"


def test_mutual_recursion_allowed_by_semantic_analyzer():
    src = """
fn is_even(n)
    if n == 0
        give true
    end
    give is_odd(n - 1)
end

fn is_odd(n)
    if n == 0
        give false
    end
    give is_even(n - 1)
end

print is_even(6)
"""
    out = []
    engine = NanoEngine(output_fn=out.append)
    engine.run(src)
    assert out == ["true"]
