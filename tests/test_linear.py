from __future__ import annotations

from fractions import Fraction

import pytest

from pcc.linear import Goal, LinExpr, check_combination, format_lin, negated_goal_atoms


def sym(name):
    return LinExpr.symbol(name)


def test_arithmetic():
    x, y = sym("x"), sym("y")
    assert format_lin(x.add(y)) == "x + y"
    assert format_lin(x.sub(y)) == "x - y"
    assert format_lin(x.scale(3)) == "3*x"
    assert format_lin(x.neg()) == "-x"
    assert format_lin(LinExpr.constant(5)) == "5"


def test_coefficients_are_fractions():
    expr = sym("x").scale(Fraction(1, 3))
    assert expr.coeff("x") == Fraction(1, 3)
    assert format_lin(expr) == "1/3*x"


def test_zero_coefficients_vanish():
    expr = sym("x").sub(sym("x"))
    assert expr.is_const
    assert expr.const == 0
    assert format_lin(expr) == "0"


def test_constants_combine():
    expr = LinExpr.constant(3).sub(LinExpr.constant(5))
    assert expr.const == -2
    assert format_lin(expr) == "-2"


def test_negative_constant_rendering():
    expr = sym("x").sub(LinExpr.constant(4))
    assert format_lin(expr) == "x - 4"


def test_multiple_variables_sorted():
    expr = sym("b").add(sym("a").scale(2)).sub(LinExpr.constant(1))
    assert format_lin(expr) == "2*a + b - 1"


def test_canonical_is_stable():
    a = sym("x").add(sym("y")).add(LinExpr.constant(2))
    b = LinExpr.constant(2).add(sym("y")).add(sym("x"))
    assert a.canonical() == b.canonical()


def test_equality_and_hash():
    assert sym("x").add(sym("y")) == sym("y").add(sym("x"))
    assert len({sym("x").add(sym("y")), sym("y").add(sym("x"))}) == 1


def test_evaluate():
    expr = sym("x").scale(2).add(sym("y")).sub(LinExpr.constant(1))
    assert expr.evaluate({"x": 3, "y": 4}) == 9


def test_goal_rendering():
    assert Goal("ge0", sym("x")).render() == "x >= 0"
    assert Goal("ne0", sym("x")).render() == "x != 0"


def test_unknown_goal_kind():
    with pytest.raises(ValueError):
        Goal("lt0", sym("x"))


def test_negated_ge0_is_integer_complement():
    atoms = negated_goal_atoms(Goal("ge0", sym("x")))
    assert [format_lin(a) for a in atoms] == ["-x - 1"]


def test_negated_ne0_is_equality():
    atoms = negated_goal_atoms(Goal("ne0", sym("x")))
    assert [format_lin(a) for a in atoms] == ["x", "-x"]


def test_check_combination_accepts_a_valid_proof():
    atoms = [sym("x"), sym("x").neg().sub(LinExpr.constant(1))]
    problem = check_combination(atoms, [(0, Fraction(1)), (1, Fraction(1))])
    assert problem is None


def test_check_combination_rejects_negative_multiplier():
    atoms = [sym("x")]
    problem = check_combination(atoms, [(0, Fraction(-1))])
    assert problem is not None and "negative" in problem


def test_check_combination_rejects_zero_multipliers():
    atoms = [sym("x")]
    assert check_combination(atoms, [(0, Fraction(0))]) is not None


def test_check_combination_rejects_leftover_variables():
    atoms = [sym("x"), sym("y")]
    assert "variables" in check_combination(atoms, [(0, Fraction(1))])


def test_check_combination_rejects_out_of_range():
    atoms = [sym("x")]
    assert "out of range" in check_combination(atoms, [(5, Fraction(1))])


def test_check_combination_rejects_non_contradiction():
    atoms = [LinExpr.constant(1)]
    assert check_combination(atoms, [(0, Fraction(1))]) is not None
