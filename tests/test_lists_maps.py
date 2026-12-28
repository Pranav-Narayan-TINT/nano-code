"""Tests for lists, maps, indexing, ranges, and collection methods."""

from nanocode import NanoEngine


def _run(code: str) -> list[str]:
    out: list[str] = []
    NanoEngine(output_fn=out.append).run(code)
    return out


def test_list_operations_and_negative_indexing():
    out = _run("""
let xs = [3, 1, 2]
xs.push(4)
xs[0] = 9
print xs, xs[-1], len(xs)
let last = xs.pop()
print last, xs.sort(), xs.reverse()
print slice(xs, 0, 2)
print insert([1, 3], 1, 2)
print remove([10, 20, 30], 20)
print [1, 2] + [3, 4]
print 2 in [1, 2, 3]
""")
    assert out == [
        "[9, 1, 2, 4] 4 4",
        "4 [1, 2, 9] [2, 1, 9]",
        "[9, 1]",
        "[1, 2, 3]",
        "[10, 30]",
        "[1, 2, 3, 4]",
        "true",
    ]


def test_map_operations_and_dot_access():
    out = _run("""
let user = {name: "Priya", score: 10}
user.score += 5
user["role"] = "admin"
print user.name, user.score, user["role"]
print user.has("name"), user.has("missing")
print len(user.keys()), sum([10, 20, 30])
user.remove("role")
print keys(user)
""")
    assert out == [
        "Priya 15 admin",
        "true false",
        "3 60",
        "['name', 'score']",
    ]


def test_range_operations():
    out = _run("""
let r = 1..5
print r, len(r), 3 in r, 5 in r, r.to_list()
print list(range(0, 10, 3))
""")
    assert out == [
        "1..5 4 true false [1, 2, 3, 4]",
        "[0, 3, 6, 9]",
    ]


def test_module_import_via_use(tmp_path):
    mod_file = tmp_path / "math_mod.nano"
    mod_file.write_text("fn triple(n)\n  give n * 3\nend\nlet FACTOR = 3\n", encoding="utf-8")

    main_file = tmp_path / "main.nano"
    main_file.write_text('use "math_mod.nano" as m\nprint m.triple(7), m.FACTOR\n', encoding="utf-8")

    out: list[str] = []
    NanoEngine(output_fn=out.append).run_file(main_file)
    assert out == ["21 3"]


def test_circular_import_detected(tmp_path):
    a = tmp_path / "a.nano"
    b = tmp_path / "b.nano"
    a.write_text('use "b.nano"\n', encoding="utf-8")
    b.write_text('use "a.nano"\n', encoding="utf-8")

    from nanocode import NanoImportError
    import pytest

    with pytest.raises(NanoImportError) as exc_info:
        NanoEngine().run_file(a)
    assert exc_info.value.code == "E512"
