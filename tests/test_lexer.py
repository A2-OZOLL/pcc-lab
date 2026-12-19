from __future__ import annotations

import pytest

from pcc.errors import LexError
from pcc.lexer import tokenize


def kinds(source):
    return [(t.kind, t.value) for t in tokenize(source)]


def test_keywords_and_names():
    toks = kinds("fn main")
    assert toks[0] == ("kw", "fn")
    assert toks[1] == ("name", "main")
    assert toks[-1][0] == "eof"


def test_integers_and_operators():
    toks = kinds("12 <= 3 + 4")
    assert ("int", "12") in toks
    assert ("op", "<=") in toks
    assert ("op", "+") in toks


def test_two_character_operators_win():
    toks = [v for k, v in kinds("<= >= == != && || ->")]
    assert toks[:7] == ["<=", ">=", "==", "!=", "&&", "||", "->"]


def test_line_and_column_tracking():
    toks = tokenize("fn main()\n  return 1;")
    ret = [t for t in toks if t.value == "return"][0]
    assert ret.line == 2
    assert ret.col == 3


def test_comments_are_skipped():
    toks = kinds("// a comment\nfn main")
    assert toks[0] == ("kw", "fn")


def test_comment_at_end_of_file():
    toks = kinds("fn main // trailing")
    assert toks[-1][0] == "eof"


def test_unknown_character_reports_position():
    with pytest.raises(LexError) as exc:
        tokenize("fn main() { var x: int = 1 $ 2; }")
    assert exc.value.line == 1
    assert "$" in exc.value.message


def test_underscore_names():
    toks = kinds("_tmp1")
    assert toks[0] == ("name", "_tmp1")
