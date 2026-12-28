"""Lexer / tokenizer for the NanoCode programming language."""

from __future__ import annotations

from .errors import NanoLexError, SourceSpan
from .tokens import KEYWORDS, Token, TokenType

_ESCAPE_MAP: dict[str, str] = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "\\": "\\",
    '"': '"',
    "'": "'",
    "0": "\0",
}


class Lexer:
    """Converts NanoCode source text into a stream of :class:`Token` objects."""

    def __init__(
        self,
        source: str,
        filename: str = "<stdin>",
        *,
        start_line: int = 1,
        start_column: int = 1,
    ) -> None:
        # Normalize Windows / legacy CR line endings while keeping column tracking accurate.
        self.source = source.replace("\r\n", "\n").replace("\r", "\n")
        self.filename = filename
        self.pos = 0
        self.line = start_line
        self.column = start_column
        self.length = len(self.source)
        self._bracket_depth = 0

    def _span(self, start_line: int, start_col: int) -> SourceSpan:
        return SourceSpan(
            file=self.filename,
            line=start_line,
            column=start_col,
            end_line=self.line,
            end_column=max(start_col + 1, self.column),
        )

    def _is_at_end(self) -> bool:
        return self.pos >= self.length

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        if idx >= self.length:
            return "\0"
        return self.source[idx]

    def _advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    def _match(self, expected: str) -> bool:
        if self._is_at_end() or self.source[self.pos] != expected:
            return False
        self._advance()
        return True

    def tokenize(self) -> list[Token]:
        """Scan the full source text and return a list of tokens ending in ``EOF``."""
        tokens: list[Token] = []

        while not self._is_at_end():
            ch = self._peek()

            # Horizontal whitespace
            if ch in (" ", "\t"):
                self._advance()
                continue

            # Comments
            if ch == "#":
                while not self._is_at_end() and self._peek() != "\n":
                    self._advance()
                continue

            # Newlines (significant outside brackets/parens/braces)
            if ch == "\n":
                start_line, start_col = self.line, self.column
                self._advance()
                if self._bracket_depth == 0:
                    if not tokens or tokens[-1].type != TokenType.NEWLINE:
                        tokens.append(
                            Token(
                                TokenType.NEWLINE,
                                "\n",
                                span=SourceSpan(
                                    file=self.filename,
                                    line=start_line,
                                    column=start_col,
                                    end_line=start_line,
                                    end_column=start_col + 1,
                                ),
                            )
                        )
                continue

            # Format strings: f"..." or f'...'
            if ch == "f" and self._peek(1) in ('"', "'"):
                tokens.append(self._scan_fstring())
                continue

            # Strings
            if ch in ('"', "'"):
                tokens.append(self._scan_string(is_fstring=False))
                continue

            # Numbers
            if ch.isdigit():
                tokens.append(self._scan_number())
                continue

            # Identifiers & keywords
            if ch.isalpha() or ch == "_":
                tokens.append(self._scan_identifier())
                continue

            # Operators & delimiters
            tokens.append(self._scan_symbol())

        eof_span = SourceSpan(
            file=self.filename,
            line=self.line,
            column=self.column,
            end_line=self.line,
            end_column=self.column,
        )
        tokens.append(Token(TokenType.EOF, "", span=eof_span))
        return tokens

    def _scan_fstring(self) -> Token:
        start_line, start_col = self.line, self.column
        self._advance()  # consume 'f'
        return self._scan_string(is_fstring=True, override_start=(start_line, start_col))

    def _scan_string(
        self,
        *,
        is_fstring: bool,
        override_start: tuple[int, int] | None = None,
    ) -> Token:
        start_line, start_col = override_start or (self.line, self.column)
        quote = self._advance()
        raw_start = self.pos - (2 if is_fstring else 1)

        if is_fstring:
            # Preserve inner raw content (keeping escapes for literal chunks and braces intact
            # so the parser can accurately split `{expr}` segments).
            chars: list[str] = []
            brace_depth = 0
            while not self._is_at_end():
                ch = self._peek()
                if ch == quote and brace_depth == 0:
                    self._advance()
                    raw = self.source[raw_start : self.pos]
                    span = self._span(start_line, start_col)
                    return Token(
                        TokenType.FSTRING,
                        raw,
                        literal=("".join(chars), start_line, start_col + 2),
                        span=span,
                    )
                if ch == "\\":
                    chars.append(self._advance())
                    if not self._is_at_end():
                        chars.append(self._advance())
                    continue
                if ch == "{":
                    brace_depth += 1
                    chars.append(self._advance())
                    continue
                if ch == "}":
                    if brace_depth > 0:
                        brace_depth -= 1
                    chars.append(self._advance())
                    continue
                chars.append(self._advance())
            raise NanoLexError(
                "Unterminated formatted string literal",
                self._span(start_line, start_col),
                code="E101",
                hint=f"Add a closing {quote} before the end of the file.",
                source=self.source,
            )

        chars = []
        while not self._is_at_end():
            ch = self._peek()
            if ch == quote:
                self._advance()
                raw = self.source[raw_start : self.pos]
                return Token(
                    TokenType.STRING,
                    raw,
                    literal="".join(chars),
                    span=self._span(start_line, start_col),
                )
            if ch == "\\":
                esc_line, esc_col = self.line, self.column
                self._advance()
                if self._is_at_end():
                    break
                esc = self._advance()
                if esc in _ESCAPE_MAP:
                    chars.append(_ESCAPE_MAP[esc])
                else:
                    raise NanoLexError(
                        f"Unknown escape sequence '\\{esc}'",
                        self._span(esc_line, esc_col),
                        code="E102",
                        hint="Valid escapes are \\n, \\t, \\r, \\\\, \\\", \\', \\0.",
                        source=self.source,
                    )
                continue
            chars.append(self._advance())

        raise NanoLexError(
            "Unterminated string literal",
            self._span(start_line, start_col),
            code="E101",
            hint=f"Add a closing {quote} before the end of the file.",
            source=self.source,
        )

    def _scan_number(self) -> Token:
        start_line, start_col = self.line, self.column
        start_pos = self.pos
        is_float = False

        while self._peek().isdigit() or self._peek() == "_":
            self._advance()

        # Check for decimal point, ensuring `0..5` stays INT DOT_DOT INT.
        if self._peek() == "." and self._peek(1) != "." and self._peek(1).isdigit():
            is_float = True
            self._advance()  # consume '.'
            while self._peek().isdigit() or self._peek() == "_":
                self._advance()

        # Scientific notation: e.g. 1e5, 2.5e-3
        if self._peek() in ("e", "E"):
            next_ch = self._peek(1)
            next_next = self._peek(2)
            if next_ch.isdigit() or (next_ch in ("+", "-") and next_next.isdigit()):
                is_float = True
                self._advance()  # consume e/E
                if self._peek() in ("+", "-"):
                    self._advance()
                while self._peek().isdigit() or self._peek() == "_":
                    self._advance()

        lexeme = self.source[start_pos : self.pos]
        cleaned = lexeme.replace("_", "")
        span = self._span(start_line, start_col)

        # Reject immediately trailing identifier char like `12abc`
        if self._peek().isalpha() or self._peek() == "_":
            bad_ch = self._advance()
            raise NanoLexError(
                f"Invalid numeric literal '{lexeme}{bad_ch}'",
                self._span(start_line, start_col),
                code="E103",
                hint="Variable names cannot start with a digit.",
                source=self.source,
            )

        if is_float:
            return Token(TokenType.FLOAT, lexeme, literal=float(cleaned), span=span)
        return Token(TokenType.INT, lexeme, literal=int(cleaned), span=span)

    def _scan_identifier(self) -> Token:
        start_line, start_col = self.line, self.column
        start_pos = self.pos
        while self._peek().isalnum() or self._peek() == "_":
            self._advance()
        lexeme = self.source[start_pos : self.pos]
        tok_type = KEYWORDS.get(lexeme, TokenType.IDENT)
        literal: object = None
        if tok_type == TokenType.TRUE:
            literal = True
        elif tok_type == TokenType.FALSE:
            literal = False
        return Token(tok_type, lexeme, literal=literal, span=self._span(start_line, start_col))

    def _scan_symbol(self) -> Token:
        start_line, start_col = self.line, self.column
        ch = self._advance()

        if ch == "+":
            if self._match("="):
                return Token(TokenType.PLUS_EQ, "+=", span=self._span(start_line, start_col))
            return Token(TokenType.PLUS, "+", span=self._span(start_line, start_col))
        if ch == "-":
            if self._match("="):
                return Token(TokenType.MINUS_EQ, "-=", span=self._span(start_line, start_col))
            return Token(TokenType.MINUS, "-", span=self._span(start_line, start_col))
        if ch == "*":
            if self._match("*"):
                return Token(TokenType.STAR_STAR, "**", span=self._span(start_line, start_col))
            if self._match("="):
                return Token(TokenType.STAR_EQ, "*=", span=self._span(start_line, start_col))
            return Token(TokenType.STAR, "*", span=self._span(start_line, start_col))
        if ch == "/":
            if self._match("="):
                return Token(TokenType.SLASH_EQ, "/=", span=self._span(start_line, start_col))
            return Token(TokenType.SLASH, "/", span=self._span(start_line, start_col))
        if ch == "%":
            return Token(TokenType.PERCENT, "%", span=self._span(start_line, start_col))
        if ch == "=":
            if self._match("="):
                return Token(TokenType.EQ_EQ, "==", span=self._span(start_line, start_col))
            return Token(TokenType.EQ, "=", span=self._span(start_line, start_col))
        if ch == "!":
            if self._match("="):
                return Token(TokenType.BANG_EQ, "!=", span=self._span(start_line, start_col))
            raise NanoLexError(
                "Unexpected character '!'",
                self._span(start_line, start_col),
                code="E104",
                hint="Use 'not' for logical negation or '!=' for inequality.",
                source=self.source,
            )
        if ch == "<":
            if self._match("="):
                return Token(TokenType.LT_EQ, "<=", span=self._span(start_line, start_col))
            return Token(TokenType.LT, "<", span=self._span(start_line, start_col))
        if ch == ">":
            if self._match("="):
                return Token(TokenType.GT_EQ, ">=", span=self._span(start_line, start_col))
            return Token(TokenType.GT, ">", span=self._span(start_line, start_col))
        if ch == ".":
            if self._match("."):
                return Token(TokenType.DOT_DOT, "..", span=self._span(start_line, start_col))
            return Token(TokenType.DOT, ".", span=self._span(start_line, start_col))
        if ch == "(":
            self._bracket_depth += 1
            return Token(TokenType.LPAREN, "(", span=self._span(start_line, start_col))
        if ch == ")":
            self._bracket_depth = max(0, self._bracket_depth - 1)
            return Token(TokenType.RPAREN, ")", span=self._span(start_line, start_col))
        if ch == "[":
            self._bracket_depth += 1
            return Token(TokenType.LBRACKET, "[", span=self._span(start_line, start_col))
        if ch == "]":
            self._bracket_depth = max(0, self._bracket_depth - 1)
            return Token(TokenType.RBRACKET, "]", span=self._span(start_line, start_col))
        if ch == "{":
            self._bracket_depth += 1
            return Token(TokenType.LBRACE, "{", span=self._span(start_line, start_col))
        if ch == "}":
            self._bracket_depth = max(0, self._bracket_depth - 1)
            return Token(TokenType.RBRACE, "}", span=self._span(start_line, start_col))
        if ch == ",":
            return Token(TokenType.COMMA, ",", span=self._span(start_line, start_col))
        if ch == ":":
            return Token(TokenType.COLON, ":", span=self._span(start_line, start_col))
        if ch == ";":
            return Token(TokenType.SEMICOLON, ";", span=self._span(start_line, start_col))

        # Friendly hints for common syntax from other languages
        if ch == "&" and self._peek() == "&":
            self._advance()
            raise NanoLexError(
                "Unexpected operator '&&'",
                self._span(start_line, start_col),
                code="E104",
                hint="Use the keyword 'and' instead of '&&'.",
                source=self.source,
            )
        if ch == "|" and self._peek() == "|":
            self._advance()
            raise NanoLexError(
                "Unexpected operator '||'",
                self._span(start_line, start_col),
                code="E104",
                hint="Use the keyword 'or' instead of '||'.",
                source=self.source,
            )

        raise NanoLexError(
            f"Unexpected character {ch!r}",
            self._span(start_line, start_col),
            code="E105",
            source=self.source,
        )


def tokenize(source: str, filename: str = "<stdin>") -> list[Token]:
    """Convenience function to tokenize NanoCode source text."""
    return Lexer(source, filename=filename).tokenize()


def decode_escapes(text: str, span: SourceSpan, source: str) -> str:
    """Decode standard escape sequences in a raw string chunk."""
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 1
            if i >= len(text):
                raise NanoLexError(
                    "Trailing backslash in formatted string literal",
                    span,
                    code="E102",
                    source=source,
                )
            esc = text[i]
            if esc in _ESCAPE_MAP:
                out.append(_ESCAPE_MAP[esc])
            else:
                raise NanoLexError(
                    f"Unknown escape sequence '\\{esc}'",
                    span,
                    code="E102",
                    hint="Valid escapes are \\n, \\t, \\r, \\\\, \\\", \\', \\0.",
                    source=source,
                )
        else:
            out.append(ch)
        i += 1
    return "".join(out)
