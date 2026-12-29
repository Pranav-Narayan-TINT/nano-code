import sys

sys.path.insert(0, ".")

from lexer import tokenize
from parser import Parser
from interpreter import Interpreter

SOURCES = [
    'let a = 2 + 3 * 4\nprint(a)\n',
    'let s = "hi"\nprint(s + " there")\n',
    'let b = 3 > 2\nprint(b)\n',
    'let x = 5\nif x > 1\n    print("big")\nend\n',
    'let x = 1\nif x > 5\n    print("no")\nelse\n    print("else branch")\nend\n',
    'let x = 3\nloop\n    print(x)\n    break\nend\n',
    'fn add(a, b)\n    return a + b\nend\n',
    'let y = add(1, 2)\nprint(y)\n',
    'let x = 5\ngive x = 7\nprint(x)\n',
    'let x = ask\nprint(x)\n',
    'int x = 5\nprint(x)\n',
    'repeat 3\n    print("hi")\nend\n',
    'use "other.nano"\n',
]

for src in SOURCES:
    print("=" * 60)
    print("SOURCE:")
    print(src)
    try:
        tokens = tokenize(src)
        print("TOKENS:", tokens)
    except Exception as e:
        print("LEX ERROR:", type(e).__name__, e)
        continue
    try:
        ast = Parser(tokens).parse()
        print("AST:", ast)
    except Exception as e:
        print("PARSE ERROR:", type(e).__name__, e)
        continue
    try:
        interp = Interpreter()
        interp.run(ast)
    except Exception as e:
        print("RUN ERROR:", type(e).__name__, e)
