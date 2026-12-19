from __future__ import annotations

import pytest
from conftest import EXAMPLES, INVALID

from pcc.errors import PCCError, TypeCheckError, VerificationError
from pcc.verifier import require_verified, verify_source

GOOD = sorted(EXAMPLES.glob("*.pcc"))
BAD = sorted(INVALID.glob("*.pcc"))


@pytest.mark.parametrize("path", GOOD, ids=lambda p: p.name)
def test_examples_verify(path):
    result = verify_source(path.read_text(encoding="utf-8"), path.name)
    assert result.ok, [f.render() for f in result.failures]
    assert result.certificate is not None
    assert result.certificate["certificate_version"] == 1
    assert len(result.certificate["source"]["sha256"]) == 64
    assert result.certificate["summary"]["claims"] == len(result.claims)
    assert sum(result.certificate["summary"]["by_kind"].values()) == len(result.claims)


@pytest.mark.parametrize("path", BAD, ids=lambda p: p.name)
def test_invalid_examples_fail(path):
    source = path.read_text(encoding="utf-8")
    with pytest.raises((PCCError, VerificationError)):
        result = verify_source(source, path.name)
        if not result.ok:
            raise VerificationError(result.failures)
        raise AssertionError("this program should not verify")


def test_failed_verification_has_no_certificate():
    result = verify_source("fn main() -> int { var a: int[2]; return a[5]; }")
    assert not result.ok
    assert result.certificate is None
    assert result.failures[0].vc.kind == "bounds"
    assert result.failures[0].line == 1


def test_failure_render_mentions_the_goal():
    result = verify_source("fn main() -> int { var a: int[2]; return a[5]; }")
    text = result.failures[0].render()
    assert "bounds" in text
    assert "line 1" in text


def test_require_verified_raises_on_failure():
    result = verify_source("fn main() -> int { var a: int[2]; return a[5]; }")
    with pytest.raises(VerificationError):
        require_verified(result)


def test_require_verified_returns_the_certificate():
    result = verify_source("fn main() -> int { return 0; }")
    certificate = require_verified(result)
    assert certificate["claims"]


def test_certificates_are_deterministic():
    source = (EXAMPLES / "gcd.pcc").read_text(encoding="utf-8")
    first = verify_source(source).certificate
    second = verify_source(source).certificate
    assert first == second


def test_type_errors_propagate():
    with pytest.raises(TypeCheckError):
        verify_source("fn main() -> int { return y; }")


def test_claims_cover_every_kind_the_docs_promise():
    source = (EXAMPLES / "sum.pcc").read_text(encoding="utf-8")
    result = verify_source(source)
    by_kind = result.by_kind()
    for kind in ("bounds", "termination", "invariant-entry", "invariant-preserved", "type", "init"):
        assert kind in by_kind


def test_sum_example_claim_count_is_stable():
    source = (EXAMPLES / "sum.pcc").read_text(encoding="utf-8")
    assert len(verify_source(source).claims) == 13
