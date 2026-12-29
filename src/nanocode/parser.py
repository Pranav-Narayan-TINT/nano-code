"""Recursive-descent parser for the NanoCode programming language."""

from __future__ import annotations

from .ast_nodes import (
    AskExpr,
    AssignStmt,
    AttrAssignStmt,
    AttrExpr,
    BinaryExpr,
    CallExpr,
    Expr,
    ExprStmt,
    FnDeclStmt,
    FnExpr,
    FStringExpr,
    GiveStmt,
    IdentifierExpr,
    IfBranch,
    IfStmt,
    IndexAssignStmt,
    IndexExpr,
    LetStmt,
    ListExpr,
    LiteralExpr,
    LoopStmt,
    MapExpr,
    Param,
    PrintStmt,
    Program,
    RangeExpr,
    RepeatCountStmt,
    RepeatEachStmt,
    SkipStmt,
    Stmt,
    StopStmt,
    UnaryExpr,
    UseStmt,
)
from .errors import NanoParseError, SourceSpan
from .lexer import Lexer, decode_escapes
from .tokens import Token, TokenType

_ASSIGN_OPS: dict[TokenType, str] = {
    TokenType.EQ: "=",
    TokenType.PLUS_EQ: "+=",
    TokenType.MINUS_EQ: "-=",
    TokenType.STAR_EQ: "*=",
    TokenType.SLASH_EQ: "/=",
}

_STMT_TERMINATORS: frozenset[TokenType] = frozenset({
    TokenType.NEWLINE,
    TokenType.SEMICOLON,
    TokenType.EOF,
    TokenType.END,
    TokenType.ELSE,
    TokenType.ELIF,
})

_BLOCK_TERMINATORS: frozenset[TokenType] = frozenset({
    TokenType.END,
    TokenType.ELSE,
    TokenType.ELIF,
    TokenType.EOF,
})


def _merge_spans(start: SourceSpan, end: SourceSpan) -> SourceSpan:
    return SourceSpan(
        file=start.file,
        line=start.line,
        column=start.column,
        end_line=end.end_line,
        end_column=end.end_column,
    )


class Parser:
    """Parses a stream of NanoCode tokens into a :class:`Program` AST."""

    def __init__(
        self,
        tokens: list[Token],
        source: str = "",
        filename: str = "<stdin>",
    ) -> None:
        self.tokens = tokens
        self.source = source
        self.filename = filename
        self.pos = 0

    # ------------------------------------------------------------------
    # Token stream helpers
    # ------------------------------------------------------------------

    def _is_at_end(self) -> bool:
        return self._peek().type == TokenType.EOF

    def _peek(self, offset: int = 0) -> Token:
        idx = self.pos + offset
        if idx >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[idx]

    def _previous(self) -> Token:
        return self.tokens[max(0, self.pos - 1)]

    def _advance(self) -> Token:
        tok = self._peek()
        if not self._is_at_end():
            self.pos += 1
        return tok

    def _check(self, *types: TokenType) -> bool:
        return self._peek().type in types

    def _match(self, *types: TokenType) -> Token | None:
        if self._peek().type in types:
            return self._advance()
        return None

    def _expect(self, tok_type: TokenType, message: str, *, hint: str | None = None) -> Token:
        if self._peek().type == tok_type:
            return self._advance()
        tok = self._peek()
        raise NanoParseError(
            message,
            tok.span,
            code="E201",
            hint=hint,
            source=self.source,
        )

    def _skip_separators(self) -> None:
        while self._match(TokenType.NEWLINE, TokenType.SEMICOLON) is not None:
            pass

    def _expect_stmt_end(self, context: str = "statement") -> None:
        if self._peek().type in _STMT_TERMINATORS:
            self._match(TokenType.NEWLINE, TokenType.SEMICOLON)
            return
        tok = self._peek()
        raise NanoParseError(
            f"Unexpected token {tok.lexeme!r} after {context}",
            tok.span,
            code="E202",
            hint="Put each statement on its own line or separate with ';'.",
            source=self.source,
        )

    # ------------------------------------------------------------------
    # Entry point & statements
    # ------------------------------------------------------------------

    def parse(self) -> Program:
        """Parse the complete token stream into a :class:`Program`."""
        statements: list[Stmt] = []
        self._skip_separators()
        while not self._is_at_end():
            if self._check(TokenType.END, TokenType.ELSE, TokenType.ELIF):
                tok = self._peek()
                raise NanoParseError(
                    f"Unexpected '{tok.lexeme}' without a matching block",
                    tok.span,
                    code="E203",
                    hint="Ensure every 'end', 'else', or 'elif' matches an opening 'fn', 'if', 'loop', or 'repeat'.",
                    source=self.source,
                )
            statements.append(self._parse_statement())
            self._skip_separators()

        span = SourceSpan(file=self.filename, line=1, column=1, end_line=1, end_column=1)
        if statements:
            span = _merge_spans(statements[0].span, statements[-1].span)
        return Program(statements=statements, span=span)

    def parse_expression_only(self) -> Expr:
        """Parse a single standalone expression (used for f-strings and helpers)."""
        self._skip_separators()
        expr = self._parse_expression()
        self._skip_separators()
        if not self._is_at_end():
            tok = self._peek()
            raise NanoParseError(
                f"Unexpected token {tok.lexeme!r} in expression",
                tok.span,
                code="E204",
                source=self.source,
            )
        return expr

    def _parse_block(self, opener: str, stop_tokens: frozenset[TokenType] = _BLOCK_TERMINATORS) -> list[Stmt]:
        stmts: list[Stmt] = []
        self._skip_separators()
        while self._peek().type not in stop_tokens:
            if self._is_at_end():
                break
            stmts.append(self._parse_statement())
            self._skip_separators()
        if self._is_at_end() and TokenType.EOF not in stop_tokens:
            raise NanoParseError(
                f"Unclosed '{opener}' block",
                self._peek().span,
                code="E205",
                hint=f"Close this '{opener}' block with 'end'.",
                source=self.source,
            )
        return stmts

    def _parse_statement(self) -> Stmt:
        tok = self._peek()

        if tok.type == TokenType.LET:
            return self._parse_let()
        if tok.type == TokenType.FN and self._peek(1).type == TokenType.IDENT:
            return self._parse_fn_decl()
        if tok.type == TokenType.GIVE:
            return self._parse_give()
        if tok.type == TokenType.PRINT:
            return self._parse_print()
        if tok.type == TokenType.IF:
            return self._parse_if()
        if tok.type == TokenType.LOOP:
            return self._parse_loop()
        if tok.type == TokenType.REPEAT:
            return self._parse_repeat()
        if tok.type == TokenType.STOP:
            self._advance()
            self._expect_stmt_end("'stop'")
            return StopStmt(span=tok.span)
        if tok.type == TokenType.SKIP:
            self._advance()
            self._expect_stmt_end("'skip'")
            return SkipStmt(span=tok.span)
        if tok.type == TokenType.USE:
            return self._parse_use()

        return self._parse_expr_or_assign_stmt()

    def _parse_let(self) -> LetStmt:
        start = self._advance()  # let
        name_tok = self._expect(
            TokenType.IDENT,
            "Expected variable name after 'let'",
            hint="Example: let count = 0",
        )
        self._expect(
            TokenType.EQ,
            f"Expected '=' after variable name '{name_tok.lexeme}'",
            hint=f"Example: let {name_tok.lexeme} = value",
        )
        value = self._parse_expression()
        self._expect_stmt_end("variable declaration")
        return LetStmt(name=name_tok.lexeme, value=value, span=_merge_spans(start.span, value.span))

    def _parse_params(self) -> list[Param]:
        self._expect(TokenType.LPAREN, "Expected '(' to start parameter list")
        params: list[Param] = []
        if not self._check(TokenType.RPAREN):
            while True:
                p_tok = self._expect(TokenType.IDENT, "Expected parameter name")
                default: Expr | None = None
                p_end = p_tok.span
                if self._match(TokenType.EQ) is not None:
                    default = self._parse_expression()
                    p_end = default.span
                params.append(Param(name=p_tok.lexeme, default=default, span=_merge_spans(p_tok.span, p_end)))
                if self._match(TokenType.COMMA) is None:
                    break
                if self._check(TokenType.RPAREN):
                    break  # allow trailing comma
        self._expect(TokenType.RPAREN, "Expected ')' after parameter list")
        return params

    def _parse_fn_decl(self) -> FnDeclStmt:
        start = self._advance()  # fn
        name_tok = self._expect(TokenType.IDENT, "Expected function name after 'fn'")
        params = self._parse_params()
        body = self._parse_block("fn", frozenset({TokenType.END}))
        end_tok = self._expect(
            TokenType.END,
            f"Expected 'end' to close function '{name_tok.lexeme}'",
            hint="Every 'fn' declaration must be closed with 'end'.",
        )
        self._expect_stmt_end("function declaration")
        return FnDeclStmt(
            name=name_tok.lexeme,
            params=params,
            body=body,
            span=_merge_spans(start.span, end_tok.span),
        )

    def _parse_give(self) -> GiveStmt:
        start = self._advance()  # give
        if self._peek().type in _STMT_TERMINATORS:
            self._match(TokenType.NEWLINE, TokenType.SEMICOLON)
            return GiveStmt(value=None, span=start.span)
        value = self._parse_expression()
        self._expect_stmt_end("'give' statement")
        return GiveStmt(value=value, span=_merge_spans(start.span, value.span))

    def _parse_print(self) -> PrintStmt:
        start = self._advance()  # print
        if self._peek().type in _STMT_TERMINATORS:
            self._match(TokenType.NEWLINE, TokenType.SEMICOLON)
            return PrintStmt(args=[], span=start.span)

        # Support both `print a, b` and call-style `print(a, b)` cleanly without
        # breaking `print (1 + 2) * 3`.
        if self._check(TokenType.LPAREN) and self._is_print_call_form():
            self._advance()  # consume '('
            args: list[Expr] = []
            if not self._check(TokenType.RPAREN):
                while True:
                    args.append(self._parse_expression())
                    if self._match(TokenType.COMMA) is None:
                        break
                    if self._check(TokenType.RPAREN):
                        break
            end_tok = self._expect(TokenType.RPAREN, "Expected ')' after print arguments")
            self._expect_stmt_end("'print' statement")
            return PrintStmt(args=args, span=_merge_spans(start.span, end_tok.span))

        args = [self._parse_expression()]
        while self._match(TokenType.COMMA) is not None:
            args.append(self._parse_expression())
        self._expect_stmt_end("'print' statement")
        return PrintStmt(args=args, span=_merge_spans(start.span, args[-1].span))

    def _is_print_call_form(self) -> bool:
        """Look ahead to see if ``print(...)`` wraps the entire print argument list."""
        depth = 0
        i = self.pos
        while i < len(self.tokens):
            t = self.tokens[i].type
            if t == TokenType.LPAREN:
                depth += 1
            elif t == TokenType.RPAREN:
                depth -= 1
                if depth == 0:
                    next_t = self.tokens[i + 1].type if i + 1 < len(self.tokens) else TokenType.EOF
                    return next_t in _STMT_TERMINATORS
            elif t == TokenType.EOF:
                return False
            i += 1
        return False

    def _parse_if(self) -> IfStmt:
        start = self._advance()  # if
        branches: list[IfBranch] = []

        cond = self._parse_expression()
        body = self._parse_block("if", frozenset({TokenType.ELIF, TokenType.ELSE, TokenType.END}))
        branches.append(IfBranch(condition=cond, body=body, span=_merge_spans(start.span, cond.span)))

        else_body: list[Stmt] | None = None
        while self._check(TokenType.ELIF, TokenType.ELSE):
            kw = self._advance()
            if kw.type == TokenType.ELIF:
                elif_cond = self._parse_expression()
                elif_body = self._parse_block("elif", frozenset({TokenType.ELIF, TokenType.ELSE, TokenType.END}))
                branches.append(
                    IfBranch(condition=elif_cond, body=elif_body, span=_merge_spans(kw.span, elif_cond.span))
                )
            elif self._check(TokenType.IF):
                self._advance()  # consume 'if' in 'else if'
                elif_cond = self._parse_expression()
                elif_body = self._parse_block("else if", frozenset({TokenType.ELIF, TokenType.ELSE, TokenType.END}))
                branches.append(
                    IfBranch(condition=elif_cond, body=elif_body, span=_merge_spans(kw.span, elif_cond.span))
                )
            else:
                else_body = self._parse_block("else", frozenset({TokenType.END}))
                break

        end_tok = self._expect(
            TokenType.END,
            "Expected 'end' to close 'if' block",
            hint="Every 'if' statement must be closed with 'end'.",
        )
        self._expect_stmt_end("'if' statement")
        return IfStmt(branches=branches, else_body=else_body, span=_merge_spans(start.span, end_tok.span))

    def _parse_loop(self) -> LoopStmt:
        start = self._advance()  # loop
        condition: Expr | None = None
        if not self._check(TokenType.NEWLINE, TokenType.SEMICOLON, TokenType.END, TokenType.EOF):
            condition = self._parse_expression()
        body = self._parse_block("loop", frozenset({TokenType.END}))
        end_tok = self._expect(
            TokenType.END,
            "Expected 'end' to close 'loop' block",
            hint="Every 'loop' statement must be closed with 'end'.",
        )
        self._expect_stmt_end("'loop' statement")
        return LoopStmt(condition=condition, body=body, span=_merge_spans(start.span, end_tok.span))

    def _parse_repeat(self) -> RepeatCountStmt | RepeatEachStmt:
        start = self._advance()  # repeat

        # Form 1: repeat item in iterable ... end
        if self._check(TokenType.IDENT) and self._peek(1).type == TokenType.IN:
            item_tok = self._advance()
            self._advance()  # consume 'in'
            iterable = self._parse_expression()
            body = self._parse_block("repeat", frozenset({TokenType.END}))
            end_tok = self._expect(
                TokenType.END,
                "Expected 'end' to close 'repeat' block",
                hint="Every 'repeat' loop must be closed with 'end'.",
            )
            self._expect_stmt_end("'repeat' statement")
            return RepeatEachStmt(
                item_var=item_tok.lexeme,
                iterable=iterable,
                body=body,
                span=_merge_spans(start.span, end_tok.span),
            )

        # Form 2: repeat count [as index_var] ... end
        count = self._parse_expression()
        index_var: str | None = None
        if self._match(TokenType.AS) is not None:
            idx_tok = self._expect(
                TokenType.IDENT,
                "Expected loop index variable name after 'as'",
                hint="Example: repeat 5 as i",
            )
            index_var = idx_tok.lexeme
        body = self._parse_block("repeat", frozenset({TokenType.END}))
        end_tok = self._expect(
            TokenType.END,
            "Expected 'end' to close 'repeat' block",
            hint="Every 'repeat' loop must be closed with 'end'.",
        )
        self._expect_stmt_end("'repeat' statement")
        return RepeatCountStmt(
            count=count,
            index_var=index_var,
            body=body,
            span=_merge_spans(start.span, end_tok.span),
        )

    def _parse_use(self) -> UseStmt:
        start = self._advance()  # use
        alias: str | None = None
        end_span = start.span

        if self._check(TokenType.STRING):
            path_tok = self._advance()
            target = str(path_tok.literal)
            is_python = False
            end_span = path_tok.span
        elif self._check(TokenType.IDENT):
            first = self._advance()
            parts = [first.lexeme]
            end_span = first.span
            while self._match(TokenType.DOT) is not None:
                part = self._expect(TokenType.IDENT, "Expected module name after '.'")
                parts.append(part.lexeme)
                end_span = part.span
            if parts[0] == "py":
                if len(parts) < 2:
                    raise NanoParseError(
                        "Expected Python module name after 'py.'",
                        end_span,
                        code="E206",
                        hint="Example: use py.math",
                        source=self.source,
                    )
                target = ".".join(parts[1:])
                is_python = True
            else:
                target = ".".join(parts)
                is_python = False
        else:
            tok = self._peek()
            raise NanoParseError(
                "Expected module path or name after 'use'",
                tok.span,
                code="E206",
                hint='Examples: use "helpers.nano" or use py.math',
                source=self.source,
            )

        if self._match(TokenType.AS) is not None:
            alias_tok = self._expect(TokenType.IDENT, "Expected alias name after 'as'")
            alias = alias_tok.lexeme
            end_span = alias_tok.span

        self._expect_stmt_end("'use' statement")
        return UseStmt(
            target=target,
            is_python=is_python,
            alias=alias,
            span=_merge_spans(start.span, end_span),
        )

    def _parse_expr_or_assign_stmt(self) -> Stmt:
        expr = self._parse_expression()
        op_tok = self._peek()
        if op_tok.type in _ASSIGN_OPS:
            op = _ASSIGN_OPS[self._advance().type]
            value = self._parse_expression()
            self._expect_stmt_end("assignment")
            span = _merge_spans(expr.span, value.span)
            if isinstance(expr, IdentifierExpr):
                return AssignStmt(name=expr.name, operator=op, value=value, span=span)
            if isinstance(expr, IndexExpr):
                return IndexAssignStmt(target=expr.target, index=expr.index, operator=op, value=value, span=span)
            if isinstance(expr, AttrExpr):
                return AttrAssignStmt(target=expr.target, attr=expr.attr, operator=op, value=value, span=span)
            raise NanoParseError(
                "Invalid assignment target",
                expr.span,
                code="E207",
                hint="You can assign to variables (x = 1), list/map entries (a[0] = 1), or attributes (m.k = 1).",
                source=self.source,
            )
        self._expect_stmt_end("expression")
        return ExprStmt(expression=expr, span=expr.span)

    # ------------------------------------------------------------------
    # Expressions (precedence climbing / recursive descent)
    # ------------------------------------------------------------------

    def _parse_expression(self) -> Expr:
        return self._parse_or()

    def _parse_or(self) -> Expr:
        expr = self._parse_and()
        while self._match(TokenType.OR) is not None:
            right = self._parse_and()
            expr = BinaryExpr(left=expr, operator="or", right=right, span=_merge_spans(expr.span, right.span))
        return expr

    def _parse_and(self) -> Expr:
        expr = self._parse_equality()
        while self._match(TokenType.AND) is not None:
            right = self._parse_equality()
            expr = BinaryExpr(left=expr, operator="and", right=right, span=_merge_spans(expr.span, right.span))
        return expr

    def _parse_equality(self) -> Expr:
        expr = self._parse_comparison()
        while True:
            tok = self._match(TokenType.EQ_EQ, TokenType.BANG_EQ)
            if tok is None:
                break
            right = self._parse_comparison()
            expr = BinaryExpr(left=expr, operator=tok.lexeme, right=right, span=_merge_spans(expr.span, right.span))
        return expr

    def _parse_comparison(self) -> Expr:
        expr = self._parse_range()
        while True:
            tok = self._match(TokenType.LT, TokenType.LT_EQ, TokenType.GT, TokenType.GT_EQ, TokenType.IN)
            if tok is None:
                break
            right = self._parse_range()
            expr = BinaryExpr(left=expr, operator=tok.lexeme, right=right, span=_merge_spans(expr.span, right.span))
        return expr

    def _parse_range(self) -> Expr:
        expr = self._parse_additive()
        if self._match(TokenType.DOT_DOT) is not None:
            end = self._parse_additive()
            return RangeExpr(start=expr, end=end, span=_merge_spans(expr.span, end.span))
        return expr

    def _parse_additive(self) -> Expr:
        expr = self._parse_multiplicative()
        while True:
            tok = self._match(TokenType.PLUS, TokenType.MINUS)
            if tok is None:
                break
            right = self._parse_multiplicative()
            expr = BinaryExpr(left=expr, operator=tok.lexeme, right=right, span=_merge_spans(expr.span, right.span))
        return expr

    def _parse_multiplicative(self) -> Expr:
        expr = self._parse_unary()
        while True:
            tok = self._match(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT)
            if tok is None:
                break
            right = self._parse_unary()
            expr = BinaryExpr(left=expr, operator=tok.lexeme, right=right, span=_merge_spans(expr.span, right.span))
        return expr

    def _parse_unary(self) -> Expr:
        tok = self._match(TokenType.MINUS, TokenType.NOT)
        if tok is not None:
            operand = self._parse_unary()
            return UnaryExpr(operator=tok.lexeme, operand=operand, span=_merge_spans(tok.span, operand.span))
        return self._parse_power()

    def _parse_power(self) -> Expr:
        expr = self._parse_postfix()
        if self._match(TokenType.STAR_STAR) is not None:
            right = self._parse_unary()
            return BinaryExpr(left=expr, operator="**", right=right, span=_merge_spans(expr.span, right.span))
        return expr

    def _parse_postfix(self) -> Expr:
        expr = self._parse_primary()
        while True:
            if self._match(TokenType.LPAREN) is not None:
                args: list[Expr] = []
                if not self._check(TokenType.RPAREN):
                    while True:
                        args.append(self._parse_expression())
                        if self._match(TokenType.COMMA) is None:
                            break
                        if self._check(TokenType.RPAREN):
                            break
                end_tok = self._expect(TokenType.RPAREN, "Expected ')' after arguments")
                expr = CallExpr(callee=expr, args=args, span=_merge_spans(expr.span, end_tok.span))
            elif self._match(TokenType.LBRACKET) is not None:
                index = self._parse_expression()
                end_tok = self._expect(TokenType.RBRACKET, "Expected ']' after index expression")
                expr = IndexExpr(target=expr, index=index, span=_merge_spans(expr.span, end_tok.span))
            elif self._match(TokenType.DOT) is not None:
                attr_tok = self._expect(TokenType.IDENT, "Expected attribute name after '.'")
                expr = AttrExpr(target=expr, attr=attr_tok.lexeme, span=_merge_spans(expr.span, attr_tok.span))
            else:
                break
        return expr

    def _parse_primary(self) -> Expr:
        tok = self._peek()

        if tok.type in (TokenType.INT, TokenType.FLOAT, TokenType.STRING, TokenType.TRUE, TokenType.FALSE):
            self._advance()
            return LiteralExpr(value=tok.literal, span=tok.span)

        if tok.type == TokenType.NONE:
            self._advance()
            return LiteralExpr(value=None, span=tok.span)

        if tok.type == TokenType.FSTRING:
            self._advance()
            return self._parse_fstring(tok)

        if tok.type == TokenType.IDENT:
            self._advance()
            return IdentifierExpr(name=tok.lexeme, span=tok.span)

        if tok.type == TokenType.ASK:
            return self._parse_ask()

        if tok.type == TokenType.FN:
            return self._parse_fn_expr()

        if tok.type == TokenType.LPAREN:
            self._advance()
            expr = self._parse_expression()
            self._expect(TokenType.RPAREN, "Expected ')' to close grouped expression")
            return expr

        if tok.type == TokenType.LBRACKET:
            return self._parse_list()

        if tok.type == TokenType.LBRACE:
            return self._parse_map()

        if tok.type == TokenType.EOF:
            raise NanoParseError(
                "Unexpected end of file while expecting an expression",
                tok.span,
                code="E208",
                source=self.source,
            )

        raise NanoParseError(
            f"Unexpected token {tok.lexeme!r} while expecting an expression",
            tok.span,
            code="E208",
            source=self.source,
        )

    def _parse_ask(self) -> AskExpr:
        start = self._advance()  # ask
        if self._match(TokenType.LPAREN) is not None:
            prompt: Expr | None = None
            if not self._check(TokenType.RPAREN):
                prompt = self._parse_expression()
            end_tok = self._expect(TokenType.RPAREN, "Expected ')' after 'ask' prompt")
            return AskExpr(prompt=prompt, span=_merge_spans(start.span, end_tok.span))

        if self._peek().type in _STMT_TERMINATORS or self._peek().type in (
            TokenType.RPAREN,
            TokenType.RBRACKET,
            TokenType.RBRACE,
            TokenType.COMMA,
            TokenType.COLON,
        ):
            return AskExpr(prompt=None, span=start.span)

        prompt = self._parse_expression()
        return AskExpr(prompt=prompt, span=_merge_spans(start.span, prompt.span))

    def _parse_fn_expr(self) -> FnExpr:
        start = self._advance()  # fn
        params = self._parse_params()
        body = self._parse_block("fn", frozenset({TokenType.END}))
        end_tok = self._expect(
            TokenType.END,
            "Expected 'end' to close anonymous function",
            hint="Every 'fn(...) ... end' expression must end with 'end'.",
        )
        return FnExpr(params=params, body=body, span=_merge_spans(start.span, end_tok.span))

    def _parse_list(self) -> ListExpr:
        start = self._advance()  # [
        elements: list[Expr] = []
        if not self._check(TokenType.RBRACKET):
            while True:
                elements.append(self._parse_expression())
                if self._match(TokenType.COMMA) is None:
                    break
                if self._check(TokenType.RBRACKET):
                    break  # allow trailing comma
        end_tok = self._expect(TokenType.RBRACKET, "Expected ']' to close list literal")
        return ListExpr(elements=elements, span=_merge_spans(start.span, end_tok.span))

    def _parse_map(self) -> MapExpr:
        start = self._advance()  # {
        entries: list[tuple[Expr, Expr]] = []
        if not self._check(TokenType.RBRACE):
            while True:
                if self._check(TokenType.IDENT) and self._peek(1).type == TokenType.COLON:
                    # Shorthand bare key: {name: "Nano"} treats key as string "name".
                    key_tok = self._advance()
                    key_expr: Expr = LiteralExpr(value=key_tok.lexeme, span=key_tok.span)
                else:
                    key_expr = self._parse_expression()
                self._expect(TokenType.COLON, "Expected ':' between map key and value")
                val_expr = self._parse_expression()
                entries.append((key_expr, val_expr))
                if self._match(TokenType.COMMA) is None:
                    break
                if self._check(TokenType.RBRACE):
                    break  # allow trailing comma
        end_tok = self._expect(TokenType.RBRACE, "Expected '}' to close map literal")
        return MapExpr(entries=entries, span=_merge_spans(start.span, end_tok.span))

    def _parse_fstring(self, tok: Token) -> FStringExpr:
        content, base_line, base_col = tok.literal
        parts: list[str | Expr] = []
        buf: list[str] = []
        i = 0
        line = base_line
        col = base_col

        def _flush_buf() -> None:
            if buf:
                parts.append(decode_escapes("".join(buf), tok.span, self.source))
                buf.clear()

        while i < len(content):
            ch = content[i]
            if ch == "{":
                if i + 1 < len(content) and content[i + 1] == "{":
                    buf.append("{")
                    i += 2
                    col += 2
                    continue
                _flush_buf()
                i += 1
                col += 1
                expr_line, expr_col = line, col
                expr_start = i
                depth = 1
                in_quote: str | None = None
                while i < len(content) and depth > 0:
                    c = content[i]
                    if in_quote:
                        if c == "\\":
                            i += 2
                            col += 2
                            continue
                        if c == in_quote:
                            in_quote = None
                    else:
                        if c in ('"', "'"):
                            in_quote = c
                        elif c == "{":
                            depth += 1
                        elif c == "}":
                            depth -= 1
                            if depth == 0:
                                break
                    if c == "\n":
                        line += 1
                        col = 1
                    else:
                        col += 1
                    i += 1
                if depth != 0:
                    raise NanoParseError(
                        "Unclosed '{' in formatted string",
                        tok.span,
                        code="E209",
                        hint="Close every interpolation expression with '}' or escape literal braces with '{{'.",
                        source=self.source,
                    )
                expr_src = content[expr_start:i]
                if not expr_src.strip():
                    raise NanoParseError(
                        "Empty expression '{}' in formatted string",
                        tok.span,
                        code="E209",
                        source=self.source,
                    )
                sub_tokens = Lexer(
                    expr_src,
                    filename=self.filename,
                    start_line=expr_line,
                    start_column=expr_col,
                ).tokenize()
                sub_parser = Parser(sub_tokens, source=self.source, filename=self.filename)
                parts.append(sub_parser.parse_expression_only())
                i += 1  # consume closing '}'
                col += 1
                continue
            if ch == "}":
                if i + 1 < len(content) and content[i + 1] == "}":
                    buf.append("}")
                    i += 2
                    col += 2
                    continue
                raise NanoParseError(
                    "Unmatched '}' in formatted string",
                    tok.span,
                    code="E209",
                    hint="Escape literal closing braces with '}}'.",
                    source=self.source,
                )
            buf.append(ch)
            if ch == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

        _flush_buf()
        return FStringExpr(parts=parts, span=tok.span)


def parse(source: str, filename: str = "<stdin>") -> Program:
    """Convenience function to lex and parse NanoCode source into a :class:`Program`."""
    tokens = Lexer(source, filename=filename).tokenize()
    return Parser(tokens, source=source, filename=filename).parse()
