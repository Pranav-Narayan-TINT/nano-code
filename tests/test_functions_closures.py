"""Tests for functions, closures, defaults, recursion, and higher-order calls."""

import pytest

from nanocode import NanoEngine, NanoRuntimeError


def _run(code: str) -> list[str]:
    out: list[str] = []
    NanoEngine(output_fn=out.append).run(code)
    return out


def test_recursion_and_bare_give():
    out = _run("""
fn fact(n)
    if n <= 1
        give 1
    end
    give n * fact(n - 1)
end

fn maybe_print(flag)
    if not flag
        give
    end
    print "yes"
end

print fact(7)
print maybe_print(false)
maybe_print(true)
""")
    assert out == ["5040", "none", "yes"]


def test_closures_capture_mutable_state():
    out = _run("""
fn make_counter(start = 0)
    let count = start
    give fn(step = 1)
        count += step
        give count
    end
end

let c = make_counter(10)
print c(), c(5), c(-3)
""")
    assert out == ["11 16 13"]


def test_default_params_evaluated_at_definition():
    out = _run("""
fn greet(who, punct = "!")
    give f"Hi {who}{punct}"
end
print greet("Ada"), greet("Ada", "?")
""")
    assert out == ["Hi Ada! Hi Ada?"]


def test_higher_order_map_filter_reduce():
    out = _run("""
let nums = [1, 2, 3, 4, 5]
let doubled = map(nums, fn(x) give x * 2 end)
let big = filter(doubled, fn(x) give x > 5 end)
let total = reduce(big, fn(acc, x) give acc + x end, 0)
print doubled, big, total
""")
    assert out == ["[2, 4, 6, 8, 10] [6, 8, 10] 24"]


def test_recursion_limit_guard():
    engine = NanoEngine(max_recursion_depth=40)
    with pytest.raises(NanoRuntimeError) as exc_info:
        engine.run("fn boom(n)\n  give boom(n + 1)\nend\nboom(0)")
    assert exc_info.value.code == "E419"
    assert exc_info.value.call_stack
