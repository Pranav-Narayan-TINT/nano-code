class Interpreter:
    def __init__(self):
        self.variables = {}

    def run(self, program):
        for statement in program:
            self.execute(statement)

    def execute(self, node):
        node_type = node["type"]

        if node_type == "let":
            value = self.evaluate(node["value"])
            self.variables[node["name"]] = value
            return

        if node_type == "print":
            value = self.evaluate(node["value"])
            print(value)
            return

        if node_type == "if":
            condition = self.evaluate(node["condition"])

            if condition:
                for statement in node["body"]:
                    self.execute(statement)

            return

        raise RuntimeError(
            f"Unknown AST node: {node_type}"
        )

    def evaluate(self, node):
        node_type = node["type"]

        if node_type == "number":
            return node["value"]

        if node_type == "string":
            return node["value"]

        if node_type == "boolean":
            return node["value"]

        if node_type == "none":
            return None

        if node_type == "binary":
            left = self.evaluate(node["left"])
            right = self.evaluate(node["right"])

            operator = node["operator"]

            if operator == "+":
                return left + right

            if operator == "-":
                return left - right
            if operator == "*":
                return left * right

            if operator == "/":
                return left / right

            if operator == "%":
                return left % right

            if operator == "**":
                return left ** right

            raise RuntimeError(
                f"Unknown operator: {operator}"
            )




        if node_type == "identifier":
            name = node["name"]

            if name not in self.variables:
                raise RuntimeError(
                    f"Variable '{name}' does not exist"
                )

            return self.variables[name]

        if node_type == "comparison":
            left = self.evaluate(node["left"])
            right = self.evaluate(node["right"])

            operator = node["operator"]

            if operator == "<":
                return left < right

            if operator == ">":
                return left > right

            if operator == "==":
                return left == right

            if operator == "!=":
                return left != right

            if operator == "<=":
                return left <= right

            if operator == ">=":
                return left >= right

        raise RuntimeError(
            f"Unknown expression: {node_type}"
        )
