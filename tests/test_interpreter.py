"""Core interpreter execution tests."""

from nanocode import NanoEngine


def _run(code: str, inputs: list[str] | None = None) -> tuple[list[str], object]:
    out: list[str] = []
    it = iter(inputs or [])
    engine = NanoEngine(output_fn=out.append, input_fn=lambda prompt: next(it))
    result = engine.run(code)
    return out, result


def test_variables_operators_and_compound_assign():
    out, _ = _run("""
let a = 10
let b = 3
print a + b, a - b, a * b, a % b, 2 ** 4
a += 5
a -= 2
a *= 2
print a
""")
    assert out == ["13 7 30 1 16", "26"]


def test_power_and_unary_semantics():
    _, res1 = _run("-2 ** 2")
    _, res2 = _run("2 ** -1")
    assert res1 == -4
    assert res2 == 0.5


def test_fstrings_and_escaped_braces():
    out, _ = _run("""
let name = "Nano"
let x = 21
print f"Hi {name}, answer={x * 2}, braces={{ok}}"
""")
    assert out == ["Hi Nano, answer=42, braces={ok}"]


def test_booleans_none_and_short_circuit():
    out, _ = _run("""
let hits = 0
fn bump()
    hits += 1
    give true
end
print false and bump()
print true or bump()
print hits
print true == 1
print false == 0
print none == none
print not false
""")
    assert out == ["false", "true", "0", "false", "false", "true", "true"]


def test_ask_expression():
    out, _ = _run("""
let name = ask "Name? "
let age = int(ask("Age? "))
print f"{name}:{age + 1}"
""", inputs=["Asha", "25"])
    assert out == ["Asha:26"]


def test_conditionals_and_truthiness():
    out, _ = _run("""
fn classify(n)
    if n < 0
        give "neg"
    elif n == 0
        give "zero"
    else if n < 10
        give "small"
    else
        give "big"
    end
end
print classify(-3), classify(0), classify(5), classify(99)
""")
    assert out == ["neg zero small big"]


def test_loop_repeat_stop_skip():
    out, _ = _run("""
let sum_a = 0
repeat 5 as i
    sum_a += i
end

let sum_b = 0
repeat x in 1..6
    if x == 3
        skip
    end
    sum_b += x
end

let n = 0
loop
    n += 1
    if n == 4
        stop
    end
end

let chars = []
repeat c in "hi!"
    chars.push(c)
end

print sum_a, sum_b, n, chars.join("-")
""")
    assert out == ["10 12 4 h-i-!"]


def test_builtins_and_methods():
    out, _ = _run("""
print upper("nano"), lower("CODE"), trim("  ok  ")
print replace("a-b-c", "-", ":"), startswith("nanocode", "nano"), endswith("nanocode", "code")
print abs(-7), floor(3.9), ceil(3.1), sqrt(81), round(3.14159, 2)
print type(42), type(3.14), type("s"), type(true), type(none), type([1]), type({a: 1})
assert(2 + 2 == 4, "math works")
""")
    assert out == [
        "NANO code ok",
        "a:b:c true true",
        "7 3 4 9.0 3.14",
        "int float str bool none list map",
    ]
