"""Proof search: find a Farkas certificate for a linear goal.

The search is Fourier-Motzkin elimination with provenance tracking. Every
derived inequality remembers the non-negative combination of the original
atoms it came from, so when the search derives ``0 >= c`` with ``c < 0`` the
same combination is a certificate a checker can verify by arithmetic alone.

The verifier uses this module. The checker does not: it only verifies the
combination it is handed.
"""

from __future__ import annotations

from fractions import Fraction

from .linear import Goal, LinExpr, negated_goal_atoms

MAX_ATOMS = 1500


def _scale(expr: LinExpr) -> Fraction:
    """A positive factor that keeps the coefficients of a derived atom small."""
    biggest = abs(expr.const)
    for coeff in expr.coeffs.values():
        biggest = max(biggest, abs(coeff))
    if biggest == 0:
        return Fraction(1)
    return biggest


def _merge(
    left: dict[int, Fraction],
    left_factor: Fraction,
    right: dict[int, Fraction],
    right_factor: Fraction,
) -> dict[int, Fraction]:
    out: dict[int, Fraction] = {}
    for idx, mult in left.items():
        out[idx] = out.get(idx, Fraction(0)) + mult * left_factor
    for idx, mult in right.items():
        out[idx] = out.get(idx, Fraction(0)) + mult * right_factor
    return {idx: m for idx, m in out.items() if m != 0}


def farkas(atoms: list[LinExpr], max_atoms: int = MAX_ATOMS) -> list[tuple[int, Fraction]] | None:
    """Return ``[(atom_index, multiplier), ...]`` proving the atoms infeasible.

    All atoms are read as ``expr >= 0``. The multipliers are non-negative, at
    least one is positive, the variable coefficients of the combination cancel
    exactly, and the constant term is negative. Every derived atom carries the
    combination of *original* atoms it came from, so scaling an atom never
    invalidates its provenance.
    """
    pool: list[tuple[LinExpr, dict[int, Fraction]]] = []
    seen: set[str] = set()
    for idx, atom in enumerate(atoms):
        factor = _scale(atom)
        norm = atom.scale(Fraction(1, 1) / factor)
        provenance = {idx: Fraction(1, 1) / factor}
        key = norm.canonical()
        if key in seen:
            continue
        seen.add(key)
        if norm.is_const and norm.const < 0:
            return sorted(provenance.items())
        pool.append((norm, provenance))

    variables = sorted({v for expr, _ in pool for v in expr.variables()})
    for var in variables:
        positive = [(e, m) for e, m in pool if e.coeff(var) > 0]
        negative = [(e, m) for e, m in pool if e.coeff(var) < 0]
        zero = [(e, m) for e, m in pool if e.coeff(var) == 0]
        if not positive or not negative:
            pool = zero + positive + negative
            continue
        fresh: list[tuple[LinExpr, dict[int, Fraction]]] = []
        seen = set()
        for p_expr, p_mult in positive:
            p_coeff = p_expr.coeff(var)
            for n_expr, n_mult in negative:
                n_coeff = n_expr.coeff(var)
                raw = p_expr.scale(-n_coeff).add(n_expr.scale(p_coeff))
                factor = _scale(raw)
                combined = raw.scale(Fraction(1, 1) / factor)
                key = combined.canonical()
                if key in seen:
                    continue
                seen.add(key)
                mult = _merge(
                    p_mult,
                    -n_coeff / factor,
                    n_mult,
                    p_coeff / factor,
                )
                if combined.is_const and combined.const < 0:
                    return sorted(mult.items())
                fresh.append((combined, mult))
        pool = zero + fresh
        if len(pool) > max_atoms:
            return None

    for expr, mult in pool:
        if expr.is_const and expr.const < 0:
            return sorted(mult.items())
    return None


def prove(premises: list[LinExpr], goal: Goal) -> list[tuple[int, Fraction]] | None:
    """Prove ``goal`` from ``premises``, or return None when this fragment cannot."""
    atoms = list(premises) + negated_goal_atoms(goal)
    return farkas(atoms)
