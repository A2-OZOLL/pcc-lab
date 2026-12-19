"""The checker: verify a certificate without trusting the verifier.

This module deliberately does not import :mod:`pcc.prover` or
:mod:`pcc.verifier`. It regenerates the claims from the source, compares them
with the certificate, and then verifies each arithmetic proof itself with exact
rational arithmetic.

What it shares with the verifier: the parser, the type checker, and the
claim generator. What it does not share: the proof search. A certificate whose
proof terms do not check out is rejected even if the verifier would have found
a different, valid proof.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

from .certificate import program_hash, validate_shape
from .errors import CheckError
from .linear import Goal, LinExpr, check_combination, format_lin, negated_goal_atoms
from .parser import parse_source
from .types import typecheck
from .vcgen import VC, generate


@dataclass
class CheckReport:
    ok: bool
    checked: int
    errors: list[str] = field(default_factory=list)
    source: str = ""

    def render(self) -> str:
        if self.ok:
            return f"certificate accepted: {self.checked} claim(s) verified"
        lines = [f"certificate rejected: {len(self.errors)} problem(s)"]
        lines.extend("  " + err for err in self.errors)
        return "\n".join(lines)


def _parse_mult(text: object) -> Fraction:
    if not isinstance(text, str):
        raise CheckError(f"multiplier {text!r} is not a string")
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise CheckError(f"multiplier {text!r} is not a rational number") from exc


def _expected(claim: VC) -> dict[str, object]:
    if claim.goal is None:
        return {"goal": None, "premises": []}
    return {
        "goal": {"kind": claim.goal.kind, "expr": format_lin(claim.goal.expr)},
        "premises": [format_lin(atom) for atom in claim.premises],
    }


def check_certificate(source_text: str, certificate: object, source_name: str = "") -> CheckReport:
    errors: list[str] = []
    try:
        cert = validate_shape(certificate)
    except CheckError as exc:
        return CheckReport(ok=False, checked=0, errors=[exc.message], source=source_name)

    digest = program_hash(source_text)
    if digest != cert["source"]["sha256"]:
        return CheckReport(
            ok=False,
            checked=0,
            errors=[
                "the certificate is about a different program: "
                f"certificate hash {cert['source']['sha256'][:16]}..., "
                f"source hash {digest[:16]}..."
            ],
            source=source_name,
        )

    try:
        program = parse_source(source_text, source_name or "<source>")
        typecheck(program)
        claims = generate(program)
    except Exception as exc:  # noqa: BLE001 - any failure means "cannot check"
        render = getattr(exc, "render", None)
        message = render() if render is not None else str(exc)
        return CheckReport(ok=False, checked=0, errors=[str(message)], source=source_name)

    expected = {claim.id: claim for claim in claims}
    given = {claim["id"]: claim for claim in cert["claims"]}
    missing = sorted(set(expected) - set(given))
    extra = sorted(set(given) - set(expected))
    if missing:
        errors.append("the certificate is missing claim(s): " + ", ".join(missing))
    if extra:
        errors.append("the certificate has claim(s) the program does not need: " + ", ".join(extra))

    checked = 0
    for claim_id, claim in expected.items():
        entry = given.get(claim_id)
        if entry is None:
            continue
        if entry["kind"] != claim.kind:
            errors.append(f"{claim_id}: kind {entry['kind']!r} should be {claim.kind!r}")
            continue
        want = _expected(claim)
        if entry["goal"] != want["goal"]:
            errors.append(
                f"{claim_id}: goal {entry['goal']!r} does not match the claim "
                f"{want['goal']!r}"
            )
            continue
        if list(entry["premises"]) != want["premises"]:
            errors.append(f"{claim_id}: the premises do not match the program")
            continue
        proof = entry["proof"]
        if proof["rule"] == "replay":
            if proof.get("verdict") != "pass":
                errors.append(f"{claim_id}: replay claim does not record a pass")
                continue
            checked += 1
            continue
        if claim.goal is None:
            errors.append(f"{claim_id}: a replay claim cannot carry an arithmetic proof")
            continue
        atoms = list(claim.premises) + negated_goal_atoms(claim.goal)
        try:
            terms = [
                (_parse_int(term["atom"]), _parse_mult(term["mult"]))
                for term in proof["terms"]
            ]
        except CheckError as exc:
            errors.append(f"{claim_id}: {exc.message}")
            continue
        problem = check_combination(atoms, terms)
        if problem is not None:
            errors.append(f"{claim_id}: {problem}")
            continue
        checked += 1

    return CheckReport(ok=not errors, checked=checked, errors=errors, source=source_name)


def _parse_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CheckError(f"atom index {value!r} is not an integer")
    return value


def check_goal_is_entailed(
    premises: list[LinExpr], goal: Goal, terms: list[tuple[int, Fraction]]
) -> str | None:
    """Small public helper used by the tests: verify one combination."""
    return check_combination(list(premises) + negated_goal_atoms(goal), terms)
