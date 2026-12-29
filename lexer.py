KEYWORDS = {
    "int",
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

def tokenize(source):
    tokens = []
    lines = source.splitlines()

    for line_number, line in enumerate(lines, start=1):

        # Ignore completely empty lines
        if not line.strip():
            continue

        # Comments
        stripped = line.lstrip()

        if stripped.startswith("||"):
            continue

        # Count indentation
        spaces = len(line) - len(stripped)

        if spaces % 4 != 0:
            raise SyntaxError(
                f"Line {line_number}: indentation must use multiples of 4 spaces"
            )

        i = spaces

        while i < len(line):
            char = line[i]

            # Comment
            if char == "|" and i + 1 < len(line) and line[i + 1] == "|":
                break

            # Whitespace
            if char.isspace():
                i += 1
                continue

            # Two-character operators
            two_char = line[i:i + 2]

            if two_char in ("==", "!=", ">=", "<=", "**"):
                tokens.append((two_char, two_char))
                i += 2
                continue

            # Number
            if char.isdigit():
                number = ""

                while i < len(line) and line[i].isdigit():
                    number += line[i]
                    i += 1

                tokens.append(("NUMBER", number))
                continue

            # Identifier / keyword
            if char.isalpha() or char == "_":
                word = ""

                while i < len(line) and (
                    line[i].isalnum() or line[i] == "_"
                ):
                    word += line[i]
                    i += 1

                if word in KEYWORDS:
                    tokens.append((word.upper(), word))
                else:
                    tokens.append(("IDENTIFIER", word))

                continue

            # String
            if char == '"':
                i += 1
                string = ""

                while i < len(line) and line[i] != '"':
                    string += line[i]
                    i += 1

                if i >= len(line):
                    raise SyntaxError(
                        f"Line {line_number}: unclosed string"
                    )

                i += 1

                tokens.append(("STRING", string))
                continue

            # Operators and punctuation
            if char in "+-*/%><=(),[]":
                tokens.append((char, char))
                i += 1
                continue

            raise SyntaxError(
                f"Line {line_number}: unknown character '{char}'"
            )

        tokens.append(("NEWLINE", "\\n"))

    return tokens
