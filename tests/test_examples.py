"""Integration tests verifying every example .nano file executes cleanly."""

from pathlib import Path

from nanocode import NanoEngine

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def _run_example(name: str, inputs: list[str] | None = None) -> list[str]:
    out: list[str] = []
    it = iter(inputs or [])
    engine = NanoEngine(output_fn=out.append, input_fn=lambda prompt: next(it))
    engine.run_file(EXAMPLES_DIR / name)
    return out


def test_hello_example():
    assert _run_example("hello.nano") == [
        "Hello, NanoCode!",
        "Powerful underneath. Simple on the surface.",
    ]


def test_variables_and_math_example():
    assert _run_example("variables_and_math.nano") == [
        "Rectangle: 12 x 8",
        "Area: 96",
        "Perimeter: 40",
        "Final counter: 7",
        "Power check: 2 ** 10 = 1024",
    ]


def test_interactive_greeter_example():
    out = _run_example("interactive_greeter.nano", inputs=["Rohan", "16"])
    assert out == [
        "Nice to meet you, Rohan!",
        "You will turn 18 in 2 year(s).",
    ]


def test_functions_and_recursion_example():
    assert _run_example("functions_and_recursion.nano") == [
        "Hello, World!",
        "Hello, NanoCode — welcome aboard!",
        "6! = 720",
        "add_ten(32) = 42",
    ]


def test_loops_example():
    assert _run_example("loops.nano") == [
        "Sum of 1..5 = 15",
        "Even numbers: [0, 2, 4, 6, 8]",
        "T-minus 3",
        "T-minus 2",
        "T-minus 1",
        "Liftoff!",
    ]


def test_lists_and_data_example():
    assert _run_example("lists_and_data.nano") == [
        "Scores: [72, 95, 88, 61, 99, 84]",
        "High scores (>= 85): [95, 88, 99]",
        "Curved scores: [75, 98, 91, 64, 100, 87]",
        "Average: 83.17",
        "Student: Maya, top score: 99",
    ]


def test_fibonacci_example():
    assert _run_example("fibonacci.nano") == [
        "First 10 Fibonacci numbers: [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]",
        "fib_recursive(10) = 55",
    ]


def test_python_interop_example():
    assert _run_example("python_interop.nano") == [
        "sqrt(144) = 12.0",
        "pi ≈ 3.1416",
        "mean = 30",
        "median = 30",
    ]


def test_using_modules_example():
    assert _run_example("using_modules.nano") == [
        "square(7) = 49",
        "cube(4) = 64",
        "golden ratio ≈ 1.618",
    ]


def test_todo_list_example():
    out = _run_example("todo_list.nano")
    assert out == [
        "[x] 1. Design NanoCode syntax\n[x] 2. Build lexer, parser, and runtime\n[ ] 3. Write tests and docs"
    ]
