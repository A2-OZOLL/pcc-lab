from __future__ import annotations

import pytest

from pcc.parser import parse_source
from pcc.types import typecheck
from pcc.vcgen import FragmentError, generate, static_claims, written_names


def claims(source: str):
    return generate(typecheck(parse_source(source)))


def kinds(source: str):
    return [claim.kind for claim in claims(source)]


def test_static_claims_come_first():
    program = typecheck(parse_source("fn main() -> int { return 0; }"))
    statics = static_claims(program)
    assert [c.id for c in statics] == ["program#type", "main#init"]
    assert statics[0].goal is None


def test_loop_claims():
    source = """
    fn main() -> int {
      var i: int = 0;
      while (i < 3) invariant 0 <= i && i <= 3 variant 3 - i { i = i + 1; }
      return i;
    }
    """
    got = kinds(source)
    assert "termination" in got
    assert got.count("invariant-entry") == 2
    assert got.count("invariant-preserved") == 2
    assert "variant-nonneg" in got
    assert "variant-decrease" in got


def test_bounds_claims_for_read_and_write():
    source = """
    fn main() -> int {
      var a: int[3];
      var i: int = 0;
      a[i] = 1;
      return a[i];
    }
    """
    got = kinds(source)
    assert got.count("bounds") == 4


def test_division_claim():
    source = """
    fn f(a: int, b: int) -> int requires b > 0 { return a / b; }
    fn main() -> int { return f(4, 2); }
    """
    assert "divzero" in kinds(source)


def test_assert_claim_per_conjunct():
    source = "fn main() -> int { var x: int = 1; assert x > 0 && x < 5; return x; }"
    assert kinds(source).count("assert") == 2


def test_requires_claim_at_call_site():
    source = """
    fn f(x: int) -> int requires x >= 0 { return x; }
    fn main() -> int { return f(2); }
    """
    assert "requires" in kinds(source)


def test_ensures_claim_at_return():
    source = """
    fn f(x: int) -> int requires x >= 0 ensures result >= 0 { return x; }
    fn main() -> int { return f(2); }
    """
    assert "ensures" in kinds(source)


def test_claim_ids_are_unique():
    source = """
    fn main() -> int {
      var a: int[2];
      var i: int = 0;
      while (i < 2) invariant 0 <= i && i <= 2 variant 2 - i { a[i] = i; i = i + 1; }
      return a[1];
    }
    """
    ids = [claim.id for claim in claims(source)]
    assert len(ids) == len(set(ids))


def test_loop_without_invariant():
    source = """
    fn main() -> int {
      var i: int = 0;
      while (i < 3) variant 3 - i { i = i + 1; }
      return i;
    }
    """
    with pytest.raises(FragmentError, match="needs an invariant"):
        claims(source)


def test_loop_without_variant():
    source = """
    fn main() -> int {
      var i: int = 0;
      while (i < 3) invariant i >= 0 { i = i + 1; }
      return i;
    }
    """
    with pytest.raises(FragmentError, match="needs a variant"):
        claims(source)


def test_disjunctive_invariant_is_rejected():
    source = """
    fn main() -> int {
      var i: int = 0;
      while (i < 3) invariant i == 0 || i > 0 variant 3 - i { i = i + 1; }
      return i;
    }
    """
    with pytest.raises(FragmentError, match="disjunction"):
        claims(source)


def test_array_reads_in_invariants_are_rejected():
    source = """
    fn main() -> int {
      var a: int[3];
      var i: int = 0;
      while (i < 3) invariant a[i] >= 0 variant 3 - i { i = i + 1; }
      return i;
    }
    """
    with pytest.raises(FragmentError, match="no theory of arrays"):
        claims(source)


def test_calls_in_conditions_are_rejected():
    source = """
    fn f() -> int { return 1; }
    fn main() -> int { if (f() > 0) { return 1; } return 0; }
    """
    with pytest.raises(FragmentError, match="function calls may not appear"):
        claims(source)


def test_non_linear_multiplication_is_rejected():
    source = """
    fn main() -> int {
      var x: int = 2;
      var y: int = 3;
      assert x * y > 0;
      return 0;
    }
    """
    with pytest.raises(FragmentError, match="multiplication of two variables"):
        claims(source)


def test_multiplication_by_a_constant_is_fine():
    source = "fn main() -> int { var x: int = 2; assert 3 * x > 0; return x; }"
    assert "assert" in kinds(source)


def test_written_names():
    program = typecheck(
        parse_source(
            "fn main() -> int { var a: int[2]; var i: int = 0;"
            " while (i < 2) invariant i >= 0 variant 2 - i { a[i] = 1; i = i + 1; }"
            " return i; }"
        )
    )
    body = program.functions[0].body
    loop = body[2]
    scalars, arrays = written_names(loop.body)
    assert scalars == {"i"}
    assert arrays == {"a"}
