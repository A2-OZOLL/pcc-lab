"""The verifier: prove every claim, or refuse to certify the program."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .ast import Program
from .certificate import build_certificate, claim_to_json
from .errors import VerificationError
from .linear import Goal, LinExpr, format_lin
from .parser import parse_file, parse_source
from .prover import prove
from .types import typecheck
from .vcgen import VC, generate


@dataclass
class Failure:
    vc: VC
    reason: str

    @property
    def line(self) -> int:
        return self.vc.line

    @property
    def id(self) -> str:
        return self.vc.id

    def render(self) -> str:
        goal = self.vc.goal.render() if self.vc.goal else ""
        return (
            f"line {self.vc.line}: {self.vc.kind}: {goal} "
            f"({self.vc.detail}): {self.reason}"
        )


@dataclass
class VerificationResult:
    program: Program
    claims: list[VC]
    proofs: dict[str, list[tuple[int, object]]] = field(default_factory=dict)
    failures: list[Failure] = field(default_factory=list)
    certificate: dict | None = None

    @property
    def ok(self) -> bool:
        return not self.failures

    def by_kind(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for claim in self.claims:
            out[claim.kind] = out.get(claim.kind, 0) + 1
        return dict(sorted(out.items()))


def verify_program(
    program: Program,
    source_text: str,
    source_name: str = "<source>",
    tool_version: str = "0.1.0",
) -> VerificationResult:
    typecheck(program)
    claims = generate(program)
    result = VerificationResult(program=program, claims=claims)
    for vc in claims:
        if vc.goal is None:
            continue
        terms = prove(vc.premises, vc.goal)
        if terms is None:
            result.failures.append(Failure(vc=vc, reason="not provable in this fragment"))
        else:
            result.proofs[vc.id] = terms
    if result.ok:
        payload = [claim_to_json(vc, result.proofs.get(vc.id)) for vc in claims]
        result.certificate = build_certificate(payload, source_name, source_text, tool_version)
    return result


def verify_source(
    source_text: str, source_name: str = "<source>", tool_version: str = "0.1.0"
) -> VerificationResult:
    program = parse_source(source_text, source_name)
    return verify_program(program, source_text, source_name, tool_version)


def verify_file(path: str | Path, tool_version: str = "0.1.0") -> VerificationResult:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    program = parse_file(p)
    return verify_program(program, text, str(p), tool_version)


def require_verified(result: VerificationResult) -> dict:
    if not result.ok:
        raise VerificationError(result.failures)
    assert result.certificate is not None
    return result.certificate


def describe_goal(goal: Goal) -> str:
    return f"{format_lin(goal.expr)} ({goal.kind})"


def premise_count(premises: list[LinExpr]) -> int:
    return len(premises)
