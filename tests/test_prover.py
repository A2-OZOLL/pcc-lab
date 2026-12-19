from __future__ import annotations

from fractions import Fraction

from pcc.linear import Goal, LinExpr, check_combination, negated_goal_atoms
from pcc.prover import farkas, prove


def sym(name):
    return LinExpr.symbol(name)


def test_prove_upper_bound():
    i, n = sym("i"), sym("n")
    premises = [i, n.sub(i).sub(LinExpr.constant(1))]
    assert prove(premises, Goal("ge0", n.sub(i))) is not None


def test_prove_constant_goal():
    assert prove([], Goal("ge0", LinExpr.constant(3))) is not None


def test_unprovable_goal():
    i = sym("i")
    assert prove([i], Goal("ge0", i.sub(LinExpr.constant(1)))) is None


def test_inconsistent_premises_prove_anything():
    x = sym("x")
    premises = [x.sub(LinExpr.constant(1)), x.neg()]
    assert prove(premises, Goal("ge0", LinExpr.constant(-5))) is not None


def test_non_zero_goal():
    d = sym("d")
    assert prove([d.sub(LinExpr.constant(1))], Goal("ne0", d)) is not None
    assert prove([d], Goal("ne0", d)) is None


def test_two_eliminations_needed():
    x, y = sym("x"), sym("y")
    one = LinExpr.constant(1)
    premises = [x, y, one.sub(x).sub(y)]
    assert prove(premises, Goal("ge0", LinExpr.constant(0))) is not None


def test_multipliers_are_non_negative():
    i = sym("i")
    terms = prove([i], Goal("ge0", i))
    assert terms
    assert all(mult >= 0 for _, mult in terms)
    assert any(mult > 0 for _, mult in terms)


def test_multipliers_are_fractions():
    terms = prove([sym("x")], Goal("ge0", sym("x")))
    assert all(isinstance(mult, Fraction) for _, mult in terms)


def test_every_proof_rechecks():
    i, n = sym("i"), sym("n")
    one = LinExpr.constant(1)
    systems = [
        ([i, n.sub(i).sub(one)], Goal("ge0", n.sub(i))),
        ([i.sub(LinExpr.constant(2))], Goal("ge0", i)),
        ([i, n.sub(i)], Goal("ge0", n)),
    ]
    for premises, goal in systems:
        terms = prove(premises, goal)
        assert terms is not None
        atoms = premises + negated_goal_atoms(goal)
        assert check_combination(atoms, terms) is None


def test_farkas_returns_none_when_no_contradiction():
    x = sym("x")
    assert farkas([x, LinExpr.constant(1)]) is None


def test_farkas_finds_a_negative_constant():
    terms = farkas([LinExpr.constant(-1)])
    assert terms == [(0, Fraction(1))]
