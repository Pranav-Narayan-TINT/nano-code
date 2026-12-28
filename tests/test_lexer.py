"""Tests for the NanoCode lexer / tokenizer."""

import pytest

from nanocode import Lexer, NanoLexError
from nanocode.tokens import TokenType


def test_keywords_and_identifiers():
    source = "let fn give print ask if elif else loop repeat in as end stop skip true false none and or not use my_var"
    tokens = Lexer(source).tokenize()
    types = [t.type for t in tokens[:-1]]
    assert types == [
        TokenType.LET,
        TokenType.FN,
        TokenType.GIVE,
        TokenType.PRINT,
        TokenType.ASK,
        TokenType.IF,
        TokenType.ELIF,
        TokenType.ELSE,
        TokenType.LOOP,
        TokenType.REPEAT,
        TokenType.IN,
        TokenType.AS,
        TokenType.END,
        TokenType.STOP,
        TokenType.SKIP,
        TokenType.TRUE,
        TokenType.FALSE,
        TokenType.NONE,
        TokenType.AND,
        TokenType.OR,
        TokenType.NOT,
        TokenType.USE,
        TokenType.IDENT,
    ]
    assert tokens[-1].type == TokenType.EOF


def test_numbers_and_ranges():
    tokens = Lexer("42 1_000 3.14 1e5 2.5e-3 0..5").tokenize()
    assert [(t.type, t.literal) for t in tokens[:-1]] == [
        (TokenType.INT, 42),
        (TokenType.INT, 1000),
        (TokenType.FLOAT, 3.14),
        (TokenType.FLOAT, 1e5),
        (TokenType.FLOAT, 2.5e-3),
        (TokenType.INT, 0),
        (TokenType.DOT_DOT, None),
        (TokenType.INT, 5),
    ]


def test_strings_and_escapes():
    tokens = Lexer(r'"hello\nworld" ' + "'it\\'s ok'").tokenize()
    assert tokens[0].type == TokenType.STRING
    assert tokens[0].literal == "hello\nworld"
    assert tokens[1].type == TokenType.STRING
    assert tokens[1].literal == "it's ok"


def test_fstring_token():
    tokens = Lexer('f"Hello, {name}!"').tokenize()
    assert tokens[0].type == TokenType.FSTRING
    assert tokens[0].literal[0] == "Hello, {name}!"


def test_comments_and_newlines_inside_brackets():
    source = """# leading comment
let xs = [
    1, # item 1
    2,
    3,
]
"""
    tokens = Lexer(source).tokenize()
    # Inside brackets newlines are ignored, so only one NEWLINE after ']'
    types = [t.type for t in tokens]
    assert types == [
        TokenType.LET,
        TokenType.IDENT,
        TokenType.EQ,
        TokenType.LBRACKET,
        TokenType.INT,
        TokenType.COMMA,
        TokenType.INT,
        TokenType.COMMA,
        TokenType.INT,
        TokenType.COMMA,
        TokenType.RBRACKET,
        TokenType.NEWLINE,
        TokenType.EOF,
    ]


def test_operators_and_delimiters():
    source = "+ - * / % ** = += -= *= /= == != < <= > >= . .. ( ) [ ] { } , : ;"
    tokens = Lexer(source).tokenize()
    expected = [
        TokenType.PLUS, TokenType.MINUS, TokenType.STAR, TokenType.SLASH,
        TokenType.PERCENT, TokenType.STAR_STAR, TokenType.EQ, TokenType.PLUS_EQ,
        TokenType.MINUS_EQ, TokenType.STAR_EQ, TokenType.SLASH_EQ, TokenType.EQ_EQ,
        TokenType.BANG_EQ, TokenType.LT, TokenType.LT_EQ, TokenType.GT,
        TokenType.GT_EQ, TokenType.DOT, TokenType.DOT_DOT, TokenType.LPAREN,
        TokenType.RPAREN, TokenType.LBRACKET, TokenType.RBRACKET, TokenType.LBRACE,
        TokenType.RBRACE, TokenType.COMMA, TokenType.COLON, TokenType.SEMICOLON,
    ]
    assert [t.type for t in tokens[:-1]] == expected


def test_source_locations_are_accurate():
    source = "let x = 1\nlet bad = @"
    with pytest.raises(NanoLexError) as exc_info:
        Lexer(source, filename="test.nano").tokenize()
    err = exc_info.value
    assert err.span.file == "test.nano"
    assert err.span.line == 2
    assert err.span.column == 11


@pytest.mark.parametrize("bad_src,expected_hint", [
    ('"unterminated', "closing"),
    ("f'unterminated", "closing"),
    (r'"bad\q"', "Valid escapes"),
    ("12abc", "start with a digit"),
    ("!flag", "not"),
    ("a && b", "and"),
    ("a || b", "or"),
])
def test_lexer_error_messages_and_hints(bad_src, expected_hint):
    with pytest.raises(NanoLexError) as exc_info:
        Lexer(bad_src).tokenize()
    assert expected_hint in (exc_info.value.hint or "")
