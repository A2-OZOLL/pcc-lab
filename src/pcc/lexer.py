"""Tokenizer for the PCC language."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import LexError

KEYWORDS = {
    "fn",
    "var",
    "if",
    "else",
    "while",
    "invariant",
    "variant",
    "return",
    "assert",
    "print",
    "requires",
    "ensures",
    "true",
    "false",
    "int",
    "bool",
}

# Longest operators first so that <= wins over <.
OPERATORS = [
    "->",
    "<=",
    ">=",
    "==",
    "!=",
    "&&",
    "||",
    "+",
    "-",
    "*",
    "/",
    "%",
    "<",
    ">",
    "!",
    "=",
    "(",
    ")",
    "{",
    "}",
    "[",
    "]",
    ";",
    ",",
    ":",
]


@dataclass(frozen=True)
class Token:
    kind: str  # "name", "int", "kw", "op", "eof"
    value: str
    line: int
    col: int

    def describe(self) -> str:
        if self.kind == "eof":
            return "end of file"
        if self.kind == "int":
            return f"integer {self.value}"
        if self.kind == "kw":
            return f"keyword '{self.value}'"
        if self.kind == "name":
            return f"name '{self.value}'"
        return f"'{self.value}'"


def tokenize(source: str) -> list[Token]:
    toks: list[Token] = []
    i = 0
    line = 1
    col = 1
    n = len(source)
    while i < n:
        ch = source[i]
        if ch == "\n":
            i += 1
            line += 1
            col = 1
            continue
        if ch in " \t\r":
            i += 1
            col += 1
            continue
        if source.startswith("//", i):
            while i < n and source[i] != "\n":
                i += 1
            continue
        if ch.isalpha() or ch == "_":
            start = i
            start_col = col
            while i < n and (source[i].isalnum() or source[i] == "_"):
                i += 1
                col += 1
            word = source[start:i]
            kind = "kw" if word in KEYWORDS else "name"
            toks.append(Token(kind, word, line, start_col))
            continue
        if ch.isdigit():
            start = i
            start_col = col
            while i < n and source[i].isdigit():
                i += 1
                col += 1
            toks.append(Token("int", source[start:i], line, start_col))
            continue
        for op in OPERATORS:
            if source.startswith(op, i):
                toks.append(Token("op", op, line, col))
                i += len(op)
                col += len(op)
                break
        else:
            raise LexError(f"unexpected character {ch!r}", line=line, col=col)
    toks.append(Token("eof", "", line, col))
    return toks
