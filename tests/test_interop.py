"""Tests for safe Python interoperability and host embedding."""

import pytest

from nanocode import InteropPolicy, NanoEngine, NanoInteropError


def test_allowlisted_python_stdlib_module():
    out: list[str] = []
    engine = NanoEngine(output_fn=out.append)
    engine.run("""
use py.math as math
use py.statistics as stats
use py.json as json

print math.sqrt(25), round(math.pi, 2)
print stats.mean([2, 4, 6])
let encoded = json.dumps({a: 1, b: [2, 3]})
print json.loads(encoded).a
""")
    assert out == ["5.0 3.14", "4", "1"]


def test_blocked_dangerous_module_rejected():
    engine = NanoEngine()
    with pytest.raises(NanoInteropError) as exc_info:
        engine.run("use py.os\nprint os.getcwd()")
    assert exc_info.value.code == "E501"


def test_private_dunder_attribute_blocked():
    engine = NanoEngine()
    with pytest.raises(NanoInteropError) as exc_info:
        engine.run("use py.math as math\nprint math.__name__")
    assert exc_info.value.code == "E502"


def test_host_registered_function_and_value():
    out: list[str] = []
    engine = NanoEngine(output_fn=out.append)
    engine.register_value("APP_NAME", "NanoTest")
    engine.register_function("double_sum", lambda a, b: (a + b) * 2, doc="Double the sum of two numbers.")
    engine.run('print APP_NAME, double_sum(3, 7)')
    assert out == ["NanoTest 20"]


def test_custom_policy_allows_explicit_module():
    policy = InteropPolicy()
    policy.allow_module("fractions")
    engine = NanoEngine(interop_policy=policy)
    result = engine.eval("""
use py.fractions as fr
let q = fr.Fraction(1, 2)
str(q)
""")
    assert result == "1/2"


def test_nano_callback_passed_to_python_host():
    engine = NanoEngine()
    engine.register_function("apply_twice", lambda fn, x: fn(fn(x)))
    res = engine.eval("""
fn inc(v)
    give v + 10
end
apply_twice(inc, 5)
""")
    assert res == 25
