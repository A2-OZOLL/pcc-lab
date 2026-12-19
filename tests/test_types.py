from __future__ import annotations

import pytest

from pcc.ast import TyInt
from pcc.errors import TypeCheckError
from pcc.parser import parse_source
from pcc.types import always_returns, free_vars, typecheck


def check(source: str):
    return typecheck(parse_source(source))


def fails(source: str, message: str):
    with pytest.raises(TypeCheckError) as exc:
        check(source)
    assert message in str(exc.value), str(exc.value)


def test_types_are_annotated():
    program = check("fn main() -> int { var x: int = 1 + 2; return x; }")
    expr = program.functions[0].body[0].init
    assert expr.type == TyInt()


def test_unknown_variable():
    fails("fn main() -> int { return y; }", "unknown variable 'y'")


def test_duplicate_declaration():
    fails(
        "fn main() -> int { var x: int = 1; var x: int = 2; return x; }",
        "already declared",
    )


def test_duplicate_function():
    fails(
        "fn f() -> int { return 1; } fn f() -> int { return 2; } fn main() -> int { return 0; }",
        "duplicate function 'f'",
    )


def test_bad_initialiser_type():
    fails("fn main() -> int { var x: int = true; return 0; }", "cannot initialise")


def test_bad_assignment_type():
    fails(
        "fn main() -> int { var b: bool = true; b = 3; return 0; }",
        "cannot assign a value of type int to bool",
    )


def test_boolean_arithmetic():
    fails("fn main() -> int { return true + 1; }", "expects integers")


def test_array_index_must_be_integer():
    fails(
        "fn main() -> int { var a: int[3]; return a[true]; }",
        "array index must be an integer",
    )


def test_indexing_a_scalar():
    fails("fn main() -> int { var x: int = 1; return x[0]; }", "is not an array")


def test_unknown_function():
    fails("fn main() -> int { return f(1); }", "unknown function 'f'")


def test_wrong_argument_count():
    fails(
        "fn f(a: int) -> int { return a; } fn main() -> int { return f(); }",
        "takes 1 argument",
    )


def test_wrong_argument_type():
    fails(
        "fn f(a: int) -> int { return a; } fn main() -> int { return f(true); }",
        "expects int",
    )


def test_recursion_is_rejected():
    fails(
        "fn f(n: int) -> int { if (n <= 0) { return 0; } return f(n - 1); }"
        " fn main() -> int { return f(3); }",
        "recursion is not supported",
    )


def test_mutual_recursion_is_rejected():
    fails(
        "fn a(n: int) -> int { return b(n); } fn b(n: int) -> int { return a(n); }"
        " fn main() -> int { return a(1); }",
        "recursion is not supported",
    )


def test_main_is_required():
    fails("fn f() -> int { return 1; }", "a function named 'main' is required")


def test_main_takes_no_parameters():
    fails("fn main(x: int) -> int { return x; }", "'main' must not take parameters")


def test_missing_return_on_some_path():
    fails(
        "fn f() -> int { if (true) { return 1; } } fn main() -> int { return 0; }",
        "must return a value on every path",
    )


def test_ensures_cannot_mention_locals():
    fails(
        "fn f() -> int ensures q >= 0 { var q: int = 1; return q; }"
        " fn main() -> int { return f(); }",
        "'ensures' may only mention parameters and 'result'",
    )


def test_requires_cannot_mention_locals():
    fails(
        "fn f() -> int requires q >= 0 { var q: int = 1; return q; }"
        " fn main() -> int { return f(); }",
        "'requires' may only mention parameters",
    )


def test_result_only_in_value_functions():
    fails(
        "fn f() ensures result >= 0 { return; } fn main() -> int { f(); return 0; }",
        "may only mention parameters and 'result', not result",
    )


def test_use_before_assignment():
    fails("fn main() -> int { var x: int; return x; }", "may be used before it is initialised")


def test_assignment_in_one_branch_is_not_enough():
    fails(
        "fn main() -> int { var x: int; if (true) { x = 1; } return x; }",
        "may be used before it is initialised",
    )


def test_assignment_in_both_branches_is_enough():
    check(
        "fn main() -> int { var x: int; if (true) { x = 1; } else { x = 2; } return x; }"
    )


def test_loop_body_assignment_does_not_leak_out():
    fails(
        "fn main() -> int { var x: int; var i: int = 0;"
        " while (i < 2) invariant i >= 0 variant 2 - i { x = 1; i = i + 1; } return x; }",
        "may be used before it is initialised",
    )


def test_arrays_are_zero_initialised():
    check("fn main() -> int { var a: int[3]; return a[0]; }")


def test_while_condition_must_be_boolean():
    fails(
        "fn main() -> int { var i: int = 0; while (i) invariant i >= 0 variant 1 - i { i = i + 1; }"
        " return i; }",
        "'while' condition must be boolean",
    )


def test_assert_needs_a_boolean():
    fails("fn main() -> int { assert 1; return 0; }", "'assert' expects a boolean")


def test_print_rejects_arrays():
    fails(
        "fn main() -> int { var a: int[2]; print(a); return 0; }",
        "'print' expects an int or a bool",
    )


def test_return_value_from_void_function():
    fails("fn f() { return 1; } fn main() -> int { f(); return 0; }", "does not return a value")


def test_missing_return_value():
    fails(
        "fn f() -> int { return; } fn main() -> int { return 0; }",
        "must return a value of type int",
    )


def test_equality_needs_matching_types():
    fails("fn main() -> int { return 1 == true; }", "same type")


def test_free_vars():
    program = parse_source("fn main() -> int { var a: int[2]; var i: int = 0; return a[i]; }")
    expr = program.functions[0].body[2].value
    assert free_vars(expr) == {"a", "i"}


def test_always_returns():
    assert always_returns(parse_source("fn f() -> int { return 1; }").functions[0].body)
    assert not always_returns(
        parse_source("fn f() -> int { if (true) { return 1; } }").functions[0].body
    )
