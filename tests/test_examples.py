from __future__ import annotations

import pytest
from conftest import EXAMPLES, INVALID, run_program

from pcc.checker import check_certificate
from pcc.errors import PCCError, VerificationError
from pcc.verifier import verify_source

GOOD = sorted(EXAMPLES.glob("*.pcc"))
BAD = sorted(INVALID.glob("*.pcc"))


def test_there_are_examples():
    assert len(GOOD) >= 5
    assert len(BAD) >= 5


@pytest.mark.parametrize("path", GOOD, ids=lambda p: p.name)
def test_example_verifies_and_checks(path):
    source = path.read_text(encoding="utf-8")
    result = verify_source(source, path.name)
    assert result.ok, [f.render() for f in result.failures]
    report = check_certificate(source, result.certificate, path.name)
    assert report.ok, report.errors


@pytest.mark.parametrize("path", GOOD, ids=lambda p: p.name)
def test_example_runs(path):
    result, _ = run_program(path.read_text(encoding="utf-8"))
    assert isinstance(result.value, int)


@pytest.mark.parametrize("path", GOOD, ids=lambda p: p.name)
def test_example_starts_with_a_comment(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("//")


@pytest.mark.parametrize("path", BAD, ids=lambda p: p.name)
def test_invalid_examples_are_rejected(path):
    source = path.read_text(encoding="utf-8")
    with pytest.raises((PCCError, VerificationError)):
        result = verify_source(source, path.name)
        raise VerificationError(result.failures)


def test_out_of_bounds_is_rejected_for_bounds():
    source = (INVALID / "out_of_bounds.pcc").read_text(encoding="utf-8")
    result = verify_source(source)
    assert not result.ok
    assert {f.vc.kind for f in result.failures} == {"bounds"}


def test_div_by_zero_is_rejected_for_divzero():
    source = (INVALID / "div_by_zero.pcc").read_text(encoding="utf-8")
    result = verify_source(source)
    assert not result.ok
    assert {f.vc.kind for f in result.failures} == {"divzero"}


def test_wrong_ensures_is_rejected_for_ensures():
    source = (INVALID / "wrong_ensures.pcc").read_text(encoding="utf-8")
    result = verify_source(source)
    assert not result.ok
    assert {f.vc.kind for f in result.failures} == {"ensures"}


def test_missing_requires_is_rejected_for_requires():
    source = (INVALID / "missing_requires.pcc").read_text(encoding="utf-8")
    result = verify_source(source)
    assert not result.ok
    assert {f.vc.kind for f in result.failures} == {"requires"}
