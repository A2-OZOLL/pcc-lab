"""Exact linear integer arithmetic: expressions, goals, and rendering.

Everything here uses :class:`fractions.Fraction` so that no rounding can ever
turn an invalid proof into a valid-looking one.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


def fmt_frac(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


class LinExpr:
    """A linear expression over named variables plus a constant."""

    __slots__ = ("coeffs", "const")

    def __init__(self, coeffs: dict[str, Fraction] | None = None, const: object = 0):
        self.coeffs: dict[str, Fraction] = {}
        for name, coeff in (coeffs or {}).items():
            f = Fraction(coeff)
            if f != 0:
                self.coeffs[name] = f
        self.const = Fraction(const)

    @staticmethod
    def symbol(name: str) -> LinExpr:
        return LinExpr({name: Fraction(1)})

    @staticmethod
    def constant(value: object) -> LinExpr:
        return LinExpr({}, value)

    def add(self, other: LinExpr) -> LinExpr:
        out = dict(self.coeffs)
        for name, coeff in other.coeffs.items():
            out[name] = out.get(name, Fraction(0)) + coeff
        return LinExpr(out, self.const + other.const)

    def sub(self, other: LinExpr) -> LinExpr:
        return self.add(other.neg())

    def neg(self) -> LinExpr:
        return LinExpr({name: -c for name, c in self.coeffs.items()}, -self.const)

    def scale(self, factor: object) -> LinExpr:
        f = Fraction(factor)
        return LinExpr({name: c * f for name, c in self.coeffs.items()}, self.const * f)

    @property
    def is_const(self) -> bool:
        return not self.coeffs

    def coeff(self, name: str) -> Fraction:
        return self.coeffs.get(name, Fraction(0))

    def variables(self) -> set[str]:
        return set(self.coeffs)

    def evaluate(self, env: dict[str, Fraction]) -> Fraction:
        total = self.const
        for name, coeff in self.coeffs.items():
            total += coeff * Fraction(env.get(name, 0))
        return total

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, LinExpr):
            return NotImplemented
        return self.coeffs == other.coeffs and self.const == other.const

    def __hash__(self) -> int:
        return hash((tuple(sorted(self.coeffs.items())), self.const))

    def __repr__(self) -> str:
        return f"LinExpr({format_lin(self)})"

    def canonical(self) -> str:
        return format_lin(self)


def format_lin(expr: LinExpr) -> str:
    """Render an expression in a stable, human-readable form."""
    parts: list[str] = []
    for name in sorted(expr.coeffs):
        coeff = expr.coeffs[name]
        negative = coeff < 0
        magnitude = -coeff if negative else coeff
        body = name if magnitude == 1 else f"{fmt_frac(magnitude)}*{name}"
        if not parts:
            parts.append(("-" if negative else "") + body)
        else:
            parts.append((" - " if negative else " + ") + body)
    if not parts:
        return fmt_frac(expr.const)
    if expr.const != 0:
        negative = expr.const < 0
        magnitude = -expr.const if negative else expr.const
        parts.append((" - " if negative else " + ") + fmt_frac(magnitude))
    return "".join(parts)


@dataclass(frozen=True)
class Goal:
    """A claim of the form ``expr >= 0`` or ``expr != 0``."""

    kind: str
    expr: LinExpr

    def __post_init__(self) -> None:
        if self.kind not in ("ge0", "ne0"):
            raise ValueError(f"unknown goal kind {self.kind!r}")

    def render(self) -> str:
        text = format_lin(self.expr)
        if self.kind == "ge0":
            return f"{text} >= 0"
        return f"{text} != 0"


def negated_goal_atoms(goal: Goal) -> list[LinExpr]:
    """The premises that hold when the goal is false, as ``expr >= 0`` atoms.

    ``not (e >= 0)`` is ``e <= -1`` over the integers, which is the atom
    ``-e - 1 >= 0``. ``not (e != 0)`` is ``e == 0``, which is two atoms.
    """
    if goal.kind == "ge0":
        return [goal.expr.neg().sub(LinExpr.constant(1))]
    return [goal.expr, goal.expr.neg()]


def check_combination(atoms: list[LinExpr], terms: list[tuple[int, Fraction]]) -> str | None:
    """Verify a Farkas combination: non-negative multipliers whose sum has no
    variables and a negative constant. Returns an error message, or None."""
    if not terms:
        return "the proof has no terms"
    total = LinExpr.constant(0)
    positive = False
    for idx, mult in terms:
        if not isinstance(mult, Fraction):
            return f"multiplier {mult!r} is not a rational"
        if mult < 0:
            return f"multiplier for atom {idx} is negative"
        if mult > 0:
            positive = True
        if idx < 0 or idx >= len(atoms):
            return f"atom index {idx} is out of range"
        total = total.add(atoms[idx].scale(mult))
    if not positive:
        return "every multiplier is zero"
    if total.coeffs:
        return "the combination still contains variables: " + ", ".join(sorted(total.coeffs))
    if total.const >= 0:
        return f"the combination reduces to {total.const} >= 0, which is not a contradiction"
    return None
