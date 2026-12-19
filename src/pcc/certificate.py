"""The certificate format.

A certificate is a JSON document: the hash of the program it is about, plus one
entry per claim. Each arithmetic claim carries a Farkas combination the checker
can verify by exact rational arithmetic; each syntactic claim records that the
corresponding analysis was replayed and passed.
"""

from __future__ import annotations

import hashlib
from typing import Any

from .errors import CheckError
from .linear import fmt_frac, format_lin
from .vcgen import VC

CERTIFICATE_VERSION = 1
RULES = ("farkas", "replay")


def program_hash(source_text: str) -> str:
    """SHA-256 of the program text, exactly as the verifier read it."""
    return hashlib.sha256(source_text.encode("utf-8")).hexdigest()


def claim_to_json(vc: VC, proof: list[tuple[int, object]] | None) -> dict[str, Any]:
    claim: dict[str, Any] = {
        "id": vc.id,
        "kind": vc.kind,
        "line": vc.line,
        "detail": vc.detail,
    }
    if vc.goal is None:
        claim["goal"] = None
        claim["premises"] = []
        claim["proof"] = {"rule": "replay", "verdict": "pass"}
        return claim
    claim["goal"] = {"kind": vc.goal.kind, "expr": format_lin(vc.goal.expr)}
    claim["premises"] = [format_lin(atom) for atom in vc.premises]
    terms = [] if proof is None else proof
    claim["proof"] = {
        "rule": "farkas",
        "terms": [{"atom": idx, "mult": fmt_frac(mult)} for idx, mult in terms],
    }
    return claim


def build_certificate(
    claims: list[dict[str, Any]],
    source_name: str,
    source_text: str,
    tool_version: str,
) -> dict[str, Any]:
    by_kind: dict[str, int] = {}
    for claim in claims:
        by_kind[claim["kind"]] = by_kind.get(claim["kind"], 0) + 1
    return {
        "certificate_version": CERTIFICATE_VERSION,
        "tool": {"name": "pcc", "version": tool_version},
        "source": {"name": source_name, "sha256": program_hash(source_text)},
        "summary": {
            "claims": len(claims),
            "by_kind": dict(sorted(by_kind.items())),
            "logic": "linear integer arithmetic with Farkas certificates",
        },
        "claims": claims,
    }


def validate_shape(cert: object) -> dict[str, Any]:
    """Reject anything that is not a well-formed certificate, before use."""
    if not isinstance(cert, dict):
        raise CheckError("the certificate is not a JSON object")
    version = cert.get("certificate_version")
    if version != CERTIFICATE_VERSION:
        raise CheckError(
            f"unsupported certificate version {version!r}; "
            f"this checker understands version {CERTIFICATE_VERSION}"
        )
    source = cert.get("source")
    if not isinstance(source, dict) or not isinstance(source.get("sha256"), str):
        raise CheckError("the certificate has no source hash")
    if len(source["sha256"]) != 64:
        raise CheckError("the source hash is not a SHA-256 hex digest")
    claims = cert.get("claims")
    if not isinstance(claims, list) or not claims:
        raise CheckError("the certificate has no claims")
    seen: set[str] = set()
    for claim in claims:
        if not isinstance(claim, dict):
            raise CheckError("a claim is not a JSON object")
        for key in ("id", "kind", "line", "goal", "premises", "proof"):
            if key not in claim:
                raise CheckError(f"a claim is missing the '{key}' field")
        if claim["id"] in seen:
            raise CheckError(f"duplicate claim id {claim['id']!r}")
        seen.add(claim["id"])
        proof = claim["proof"]
        if not isinstance(proof, dict) or proof.get("rule") not in RULES:
            raise CheckError(f"claim {claim['id']!r} has an unknown proof rule")
        if proof["rule"] == "farkas":
            terms = proof.get("terms")
            if not isinstance(terms, list) or not terms:
                raise CheckError(f"claim {claim['id']!r} has no proof terms")
            for term in terms:
                if not isinstance(term, dict) or "atom" not in term or "mult" not in term:
                    raise CheckError(f"claim {claim['id']!r} has a malformed proof term")
    return cert
