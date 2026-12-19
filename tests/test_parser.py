from __future__ import annotations

import pytest

from pcc.ast import (
    Binary,
    Call,
    Function,
    If,
    Index,
    IntLit,
    TyArray,
    TyBool,
    TyInt,
    Unary,
    Var,
    While,
)
from pcc.errors import ParseError
from pcc.parser import parse_source


def parse(source: str):
    return parse_source(source)


def test_minimal_function():
    program = parse("fn main() -> int { return 0; }")
    assert len(program.functions) == 1
    fn = program.functions[0]
    assert isinstance(fn, Function)
    assert fn.name == "main"
    assert isinstance(fn.ret, TyInt)
    assert fn.params == []


def test_parameters_and_bool_return():
    program = parse("fn f(a: int, b: bool) -> bool { return b; } fn main() -> int { return 0; }")
    fn = program.functions[0]
    assert [p.name for p in fn.params] == ["a", "b"]
    assert isinstance(fn.params[1].ty, TyBool)


def test_array_type():
    program = parse("fn main() -> int { var a: int[7]; return 0; }")
    decl = program.functions[0].body[0]
    assert isinstance(decl.ty, TyArray)
    assert decl.ty.length == 7


def test_requires_and_ensures_are_collected():
    source = """
    fn f(x: int) -> int
      requires x > 0
      requires x < 10
      ensures result >= x
    { return x; }
    fn main() -> int { return f(1); }
    """
    fn = parse(source).functions[0]
    assert len(fn.requires) == 2
    assert len(fn.ensures) == 1


def test_loop_clauses():
    source = """
    fn main() -> int {
      var i: int = 0;
      while (i < 3) invariant 0 <= i invariant i <= 3 variant 3 - i { i = i + 1; }
      return i;
    }
    """
    loop = parse(source).functions[0].body[1]
    assert isinstance(loop, While)
    assert len(loop.invariants) == 2
    assert loop.variant is not None


def test_multiplication_binds_tighter_than_addition():
    program = parse("fn main() -> int { return 1 + 2 * 3; }")
    expr = program.functions[0].body[0].value
    assert isinstance(expr, Binary) and expr.op == "+"
    assert isinstance(expr.right, Binary) and expr.right.op == "*"


def test_comparison_binds_tighter_than_and():
    program = parse("fn main() -> bool { return 1 < 2 && 3 < 4; }")
    expr = program.functions[0].body[0].value
    assert isinstance(expr, Binary) and expr.op == "&&"
    assert isinstance(expr.left, Binary) and expr.left.op == "<"


def test_not_binds_tighter_than_and():
    source = "fn main() -> bool { var a: bool = true; var b: bool = false; return !a && b; }"
    program = parse(source)
    expr = program.functions[0].body[2].value
    assert isinstance(expr, Binary) and expr.op == "&&"
    assert isinstance(expr.left, Unary) and expr.left.op == "!"


def test_unary_minus():
    program = parse("fn main() -> int { var x: int = 1; return -x + 1; }")
    expr = program.functions[0].body[1].value
    assert isinstance(expr, Binary)
    assert isinstance(expr.left, Unary)


def test_index_expression():
    program = parse("fn main() -> int { var a: int[3]; var i: int = 0; return a[i + 1]; }")
    expr = program.functions[0].body[2].value
    assert isinstance(expr, Index)
    assert isinstance(expr.index, Binary)


def test_call_arguments():
    source = "fn f(a: int, b: int) -> int { return a; } fn main() -> int { return f(1, 2); }"
    program = parse(source)
    expr = program.functions[1].body[0].value
    assert isinstance(expr, Call)
    assert len(expr.args) == 2


def test_else_branch():
    program = parse("fn main() -> int { if (true) { return 1; } else { return 2; } }")
    stmt = program.functions[0].body[0]
    assert isinstance(stmt, If)
    assert stmt.else_body is not None


def test_int_literal_value():
    program = parse("fn main() -> int { return 42; }")
    assert isinstance(program.functions[0].body[0].value, IntLit)
    assert program.functions[0].body[0].value.value == 42


def test_var_node():
    program = parse("fn main() -> int { var x: int = 1; return x; }")
    assert isinstance(program.functions[0].body[1].value, Var)


@pytest.mark.parametrize(
    "source, message",
    [
        ("fn main() -> int { return 1 < 2 < 3; }", "chained comparisons"),
        ("fn main() -> int { return 1; ", "unterminated block"),
        ("fn main() -> int { var x: int = ; return 0; }", "expected an expression"),
        ("", "empty program"),
        ("fn main() -> int { var a: int[0]; return 0; }", "array length must be positive"),
        ("fn main() -> int { return 1 }", "expected ';'"),
        ("fn main() -> int { var x: int = 1 return x; }", "expected ';'"),
    ],
)
def test_parse_errors(source, message):
    with pytest.raises(ParseError) as exc:
        parse(source)
    assert message in exc.value.message


def test_parse_error_has_a_line():
    with pytest.raises(ParseError) as exc:
        parse("fn main() -> int {\n  return 1\n}\n")
    assert exc.value.line == 3
