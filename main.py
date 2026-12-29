import sys
from lexer import tokenize
from parser import Parser
from interpreter import Interpreter


KEYWORDS = {
    "let",
    "print",
    "ask",
    "fn",
    "give",
    "if",
    "else",
    "loop",
    "repeat",
    "break",
    "continue",
    "end",
    "use",
    "true",
    "false",
    "none",
}





def main():
    if len(sys.argv) != 2:
        print("Usage: python nanocode.py <file.nano>")
        return

    filename = sys.argv[1]

    with open(filename, "r", encoding="utf-8") as file:
        source = file.read()

    try:
        tokens = tokenize(source)

        parser = Parser(tokens)

        ast = parser.parse()

        interpreter = Interpreter()

        interpreter.run(ast)

    except (SyntaxError, RuntimeError) as error:
        print(f"NanoCode Error: {error}")





if __name__ == "__main__":
    main()
