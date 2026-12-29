class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.position = 0

    def current(self):
        if self.position >= len(self.tokens):
            return None

        return self.tokens[self.position]

    def advance(self):
        token = self.current()
        self.position += 1
        return token

    def expect(self, token_type):
        token = self.current()

        if token is None:
            raise SyntaxError(
                f"Expected {token_type}, but reached end of file"
            )

        if token[0] != token_type:
            raise SyntaxError(
                f"Expected {token_type}, but got {token[0]}"
            )

        return self.advance()

    def skip_newlines(self):
        while self.current() and self.current()[0] == "NEWLINE":
            self.advance()

    def parse(self):
        statements = []

        self.skip_newlines()

        while self.current() is not None:
            statements.append(self.statement())
            self.skip_newlines()

        return statements

    def statement(self):
        token = self.current()

        if token is None:
            return None

        if token[0] == "LET":
            return self.let_statement()

        if token[0] == "PRINT":
            return self.print_statement()

        if token[0] == "IF":
            return self.if_statement()

        raise SyntaxError(
            f"Unexpected token: {token[0]}"
        )

    def let_statement(self):
        self.expect("LET")


        name = self.expect("IDENTIFIER")[1]

        self.expect("=")

        value = self.expression()

        self.expect("NEWLINE")

        return {
            "type": "let",
            "name": name,
            "value": value
        }

    def print_statement(self):
        self.expect("PRINT")

        self.expect("(")

        value = self.expression()

        self.expect(")")

        self.expect("NEWLINE")

        return {
            "type": "print",
            "value": value
        }

    def if_statement(self):
        self.expect("IF")

        condition = self.comparison()

        self.expect("NEWLINE")

        body = []

        self.skip_newlines()

        while self.current() is not None:

            if self.current()[0] == "END":
                break

            body.append(self.statement())

            self.skip_newlines()

        self.expect("END")

        if self.current() and self.current()[0] == "NEWLINE":
            self.advance()

        return {
            "type": "if",
            "condition": condition,
            "body": body
        }

    def comparison(self):
        left = self.expression()

        token = self.current()

        if token and token[0] in (
            "<",
            ">",
            "==",
            "!=",
            "<=",
            ">="
        ):
            operator = self.advance()[0]

            right = self.expression()

            return {
                "type": "comparison",
                "operator": operator,
                "left": left,
                "right": right
            }

        return left

    def expression(self):
        return self.addition()



    def addition(self):
       left = self.multiplication()

       while self.current() and self.current()[0] in ("+", "-"):
           operator = self.advance()[0]

           right = self.multiplication()

           left = {
               "type": "binary",
               "operator": operator,
               "left": left,
               "right": right
           }

       return left


    def multiplication(self):
        left = self.power()

        while self.current() and self.current()[0] in ("*", "/", "%"):
            operator = self.advance()[0]

            right = self.power()

            left = {
                "type": "binary",
                "operator": operator,
                "left": left,
                "right": right
            }

        return left

    def power(self):
        left = self.primary()

        if self.current() and self.current()[0] == "**":
            operator = self.advance()[0]
            right = self.power()

            return {
                "type": "binary",
                "operator": operator,
                "left": left,
                "right": right
            }

        return left


    def primary(self):
        token = self.current()



        if token is None:
            raise SyntaxError(
                "Expected expression, but reached end of file"
            )

        if token[0] == "(":
            self.advance()

            value = self.expression()

            self.expect(")")

            return value


        if token[0] == "NUMBER":
            self.advance()

            return {
                "type": "number",
                "value": int(token[1])
            }

        if token[0] == "STRING":
            self.advance()

            return {
                "type": "string",
                "value": token[1]
            }

        if token[0] == "IDENTIFIER":
            self.advance()

            return {
                "type": "identifier",
                "name": token[1]
            }

        if token[0] == "TRUE":
            self.advance()

            return {
                "type": "boolean",
                "value": True
            }

        if token[0] == "FALSE":
            self.advance()

            return {
                "type": "boolean",
                "value": False
            }

        if token[0] == "NONE":
            self.advance()

            return {
                "type": "none",
                "value": None
            }

        raise SyntaxError(
            f"Unexpected expression: {token[0]}"
        )
