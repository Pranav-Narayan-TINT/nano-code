"""Token definitions for the NanoCode programming language."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Any

from .errors import SourceSpan


class TokenType(Enum):
    """All token kinds recognized by the NanoCode lexer."""

    # Literals
    INT = auto()
    FLOAT = auto()
    STRING = auto()
    FSTRING = auto()
    IDENT = auto()

    # Keywords
    LET = auto()
    FN = auto()
    GIVE = auto()
    PRINT = auto()
    ASK = auto()
    IF = auto()
    ELIF = auto()
    ELSE = auto()
    LOOP = auto()
    REPEAT = auto()
    IN = auto()
    AS = auto()
    END = auto()
    STOP = auto()
    SKIP = auto()
    TRUE = auto()
    FALSE = auto()
    NONE = auto()
    AND = auto()
    OR = auto()
    NOT = auto()
    USE = auto()

    # Operators
    PLUS = auto()         # +
    MINUS = auto()        # -
    STAR = auto()         # *
    SLASH = auto()        # /
    PERCENT = auto()      # %
    STAR_STAR = auto()    # **
    EQ = auto()           # =
    PLUS_EQ = auto()      # +=
    MINUS_EQ = auto()     # -=
    STAR_EQ = auto()      # *=
    SLASH_EQ = auto()     # /=
    EQ_EQ = auto()        # ==
    BANG_EQ = auto()      # !=
    LT = auto()           # <
    LT_EQ = auto()        # <=
    GT = auto()           # >
    GT_EQ = auto()        # >=
    DOT = auto()          # .
    DOT_DOT = auto()      # ..

    # Delimiters
    LPAREN = auto()       # (
    RPAREN = auto()       # )
    LBRACKET = auto()     # [
    RBRACKET = auto()     # ]
    LBRACE = auto()       # {
    RBRACE = auto()       # }
    COMMA = auto()        # ,
    COLON = auto()        # :
    SEMICOLON = auto()    # ;

    # Structure
    NEWLINE = auto()
    EOF = auto()


KEYWORDS: dict[str, TokenType] = {
    "let": TokenType.LET,
    "fn": TokenType.FN,
    "give": TokenType.GIVE,
    "print": TokenType.PRINT,
    "ask": TokenType.ASK,
    "if": TokenType.IF,
    "elif": TokenType.ELIF,
    "else": TokenType.ELSE,
    "loop": TokenType.LOOP,
    "repeat": TokenType.REPEAT,
    "in": TokenType.IN,
    "as": TokenType.AS,
    "end": TokenType.END,
    "stop": TokenType.STOP,
    "skip": TokenType.SKIP,
    "true": TokenType.TRUE,
    "false": TokenType.FALSE,
    "none": TokenType.NONE,
    "and": TokenType.AND,
    "or": TokenType.OR,
    "not": TokenType.NOT,
    "use": TokenType.USE,
}

BLOCK_OPEN_TOKENS: frozenset[TokenType] = frozenset({
    TokenType.FN,
    TokenType.IF,
    TokenType.LOOP,
    TokenType.REPEAT,
})


@dataclass(frozen=True, slots=True)
class Token:
    """A single lexical token with its literal value and source span."""

    type: TokenType
    lexeme: str
    literal: Any = None
    span: SourceSpan = SourceSpan()

    def to_dict(self) -> dict[str, Any]:
        """Serialize token metadata for inspection and AI tooling."""
        return {
            "type": self.type.name,
            "lexeme": self.lexeme,
            "literal": self.literal,
            "span": self.span.to_dict(),
        }

    def __repr__(self) -> str:
        if self.literal is not None:
            return f"Token({self.type.name}, {self.lexeme!r}, literal={self.literal!r}, {self.span})"
        return f"Token({self.type.name}, {self.lexeme!r}, {self.span})"
