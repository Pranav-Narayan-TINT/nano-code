"""Tests for the NanoCode parser and AST generation."""

import pytest

from nanocode import NanoParseError, ast_to_dict, parse
from nanocode.ast_nodes import (
    AskExpr,
    BinaryExpr,
    FnDeclStmt,
    FStringExpr,
    IfStmt,
    LetStmt,
    LoopStmt,
    PrintStmt,
    RepeatCountStmt,
    RepeatEachStmt,
    UnaryExpr,
    UseStmt,
)


def test_parse_let_and_precedence():
    prog = parse("let x = 1 + 2 * 3 ** 2")
    assert len(prog.statements) == 1
    stmt = prog.statements[0]
    assert isinstance(stmt, LetStmt)
    assert isinstance(stmt.value, BinaryExpr)
    assert stmt.value.operator == "+"
    assert isinstance(stmt.value.right, BinaryExpr)
    assert stmt.value.right.operator == "*"
    assert isinstance(stmt.value.right.right, BinaryExpr)
    assert stmt.value.right.right.operator == "**"


def test_parse_unary_and_power_precedence():
    prog = parse("-2 ** 2")
    expr = prog.statements[0].expression
    assert isinstance(expr, UnaryExpr)
    assert expr.operator == "-"
    assert isinstance(expr.operand, BinaryExpr)
    assert expr.operand.operator == "**"


def test_parse_print_variants():
    assert isinstance(parse("print").statements[0], PrintStmt)
    assert parse("print").statements[0].args == []
    assert len(parse('print "a", "b"').statements[0].args) == 2
    assert len(parse('print("a", "b")').statements[0].args) == 2
    assert len(parse("print()").statements[0].args) == 0
    expr_print = parse("print (1 + 2) * 3").statements[0]
    assert isinstance(expr_print, PrintStmt)
    assert len(expr_print.args) == 1
    assert isinstance(expr_print.args[0], BinaryExpr)
    assert expr_print.args[0].operator == "*"


def test_parse_ask_forms():
    s1 = parse('let a = ask "Name? "').statements[0]
    s2 = parse('let b = ask("Age? ")').statements[0]
    s3 = parse("let c = ask").statements[0]
    assert isinstance(s1.value, AskExpr) and s1.value.prompt is not None
    assert isinstance(s2.value, AskExpr) and s2.value.prompt is not None
    assert isinstance(s3.value, AskExpr) and s3.value.prompt is None


def test_parse_if_elif_else_if_else():
    src = """
if a == 1
    print "one"
elif a == 2
    print "two"
else if a == 3
    print "three"
else
    print "other"
end
"""
    stmt = parse(src).statements[0]
    assert isinstance(stmt, IfStmt)
    assert len(stmt.branches) == 3
    assert stmt.else_body is not None


def test_parse_loops_and_repeats():
    assert isinstance(parse("loop x < 5\n  x += 1\nend").statements[0], LoopStmt)
    assert parse("loop\n  stop\nend").statements[0].condition is None
    r1 = parse("repeat 5\n  print 1\nend").statements[0]
    assert isinstance(r1, RepeatCountStmt) and r1.index_var is None
    r2 = parse("repeat 5 as i\n  print i\nend").statements[0]
    assert isinstance(r2, RepeatCountStmt) and r2.index_var == "i"
    r3 = parse("repeat item in items\n  print item\nend").statements[0]
    assert isinstance(r3, RepeatEachStmt) and r3.item_var == "item"


def test_parse_fn_and_defaults():
    src = """
fn greet(name, greeting = "Hi")
    give f"{greeting}, {name}"
end
"""
    stmt = parse(src).statements[0]
    assert isinstance(stmt, FnDeclStmt)
    assert stmt.name == "greet"
    assert len(stmt.params) == 2
    assert stmt.params[1].default is not None
    assert isinstance(stmt.body[0].value, FStringExpr)


def test_parse_use_statements():
    u1 = parse('use "helpers.nano" as h').statements[0]
    u2 = parse("use py.math as m").statements[0]
    assert isinstance(u1, UseStmt) and not u1.is_python and u1.alias == "h"
    assert isinstance(u2, UseStmt) and u2.is_python and u2.target == "math" and u2.alias == "m"


def test_ast_serialization():
    prog = parse("let x = 1 + 2")
    data = ast_to_dict(prog, include_spans=False)
    assert data["kind"] == "Program"
    assert data["statements"][0]["kind"] == "LetStmt"
    assert data["statements"][0]["value"]["operator"] == "+"


@pytest.mark.parametrize("bad_src", [
    "if true\n  print 1",
    "end",
    "let = 5",
    "fn foo(a b)\nend",
    "1 = 2",
    'f"unclosed {x"',
    'f"empty {}"',
])
def test_parse_errors(bad_src):
    with pytest.raises(NanoParseError):
        parse(bad_src)
