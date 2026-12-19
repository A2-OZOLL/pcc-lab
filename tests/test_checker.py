from __future__ import annotations

import copy
import inspect

import pytest
from conftest import EXAMPLES

from pcc import checker as checker_module
from pcc.checker import check_certificate
from pcc.verifier import verify_source


def load(name: str = "sum.pcc"):
    source = (EXAMPLES / name).read_text(encoding="utf-8")
    result = verify_source(source, name)
    assert result.ok, [f.render() for f in result.failures]
    return source, result.certificate


def find(cert, kind):
    return next(c for c in cert["claims"] if c["kind"] == kind)


def test_accepts_a_valid_certificate():
    source, cert = load()
    report = check_certificate(source, cert)
    assert report.ok, report.errors
    assert report.checked == len(cert["claims"])


@pytest.mark.parametrize("name", ["sum.pcc", "gcd.pcc", "clamp.pcc", "walkthrough.pcc"])
def test_accepts_every_example(name):
    source, cert = load(name)
    assert check_certificate(source, cert).ok


def test_rejects_a_doubled_multiplier():
    source, cert = load()
    bad = copy.deepcopy(cert)
    claim = find(bad, "invariant-entry")
    claim["proof"]["terms"][0]["mult"] = "2"
    report = check_certificate(source, bad)
    assert not report.ok


def test_rejects_a_negative_multiplier():
    source, cert = load()
    bad = copy.deepcopy(cert)
    claim = find(bad, "invariant-entry")
    claim["proof"]["terms"][0]["mult"] = "-1"
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("negative" in e for e in report.errors)


def test_rejects_a_changed_goal():
    source, cert = load()
    bad = copy.deepcopy(cert)
    find(bad, "bounds")["goal"]["expr"] = "i@1 + 1"
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("goal" in e for e in report.errors)


def test_rejects_a_changed_premise():
    source, cert = load()
    bad = copy.deepcopy(cert)
    claim = find(bad, "bounds")
    claim["premises"] = ["0"]
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("premises" in e for e in report.errors)


def test_rejects_a_changed_kind():
    source, cert = load()
    bad = copy.deepcopy(cert)
    find(bad, "bounds")["kind"] = "assert"
    report = check_certificate(source, bad)
    assert not report.ok


def test_rejects_a_missing_claim():
    source, cert = load()
    bad = copy.deepcopy(cert)
    bad["claims"].pop(3)
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("missing claim" in e for e in report.errors)


def test_rejects_an_extra_claim():
    source, cert = load()
    bad = copy.deepcopy(cert)
    extra = copy.deepcopy(bad["claims"][0])
    extra["id"] = "main#999"
    bad["claims"].append(extra)
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("does not need" in e for e in report.errors)


def test_rejects_a_duplicate_claim_id():
    source, cert = load()
    bad = copy.deepcopy(cert)
    bad["claims"].append(copy.deepcopy(bad["claims"][0]))
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("duplicate" in e for e in report.errors)


def test_rejects_an_unknown_certificate_version():
    source, cert = load()
    bad = copy.deepcopy(cert)
    bad["certificate_version"] = 99
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("version" in e for e in report.errors)


def test_rejects_a_certificate_for_another_program():
    source, cert = load()
    other = source.replace("var a: int[5];", "var a: int[6];")
    report = check_certificate(other, cert)
    assert not report.ok
    assert any("different program" in e for e in report.errors)


def test_rejects_a_modified_program():
    source, cert = load()
    report = check_certificate(source + "\n", cert)
    assert not report.ok


def test_rejects_an_unknown_rule():
    source, cert = load()
    bad = copy.deepcopy(cert)
    find(bad, "bounds")["proof"] = {"rule": "because-i-say-so", "terms": []}
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("unknown proof rule" in e for e in report.errors)


def test_rejects_a_failed_replay_claim():
    source, cert = load()
    bad = copy.deepcopy(cert)
    find(bad, "type")["proof"]["verdict"] = "fail"
    report = check_certificate(source, bad)
    assert not report.ok


def test_rejects_empty_claims():
    source, cert = load()
    bad = copy.deepcopy(cert)
    bad["claims"] = []
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("no claims" in e for e in report.errors)


def test_rejects_a_non_object_certificate():
    source, _ = load()
    report = check_certificate(source, ["not", "a", "certificate"])
    assert not report.ok
    assert any("JSON object" in e for e in report.errors)


def test_rejects_a_non_rational_multiplier():
    source, cert = load()
    bad = copy.deepcopy(cert)
    find(bad, "bounds")["proof"]["terms"][0]["mult"] = "one half"
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("rational" in e for e in report.errors)


def test_rejects_an_out_of_range_atom():
    source, cert = load()
    bad = copy.deepcopy(cert)
    find(bad, "bounds")["proof"]["terms"][0]["atom"] = 999
    report = check_certificate(source, bad)
    assert not report.ok
    assert any("out of range" in e for e in report.errors)


def test_claim_order_does_not_matter():
    source, cert = load()
    shuffled = copy.deepcopy(cert)
    shuffled["claims"] = list(reversed(shuffled["claims"]))
    assert check_certificate(source, shuffled).ok


def test_a_different_file_name_is_fine():
    source, cert = load()
    assert check_certificate(source, cert, "another-name.pcc").ok


def test_report_rendering():
    source, cert = load()
    assert "accepted" in check_certificate(source, cert).render()
    bad = copy.deepcopy(cert)
    bad["certificate_version"] = 42
    assert "rejected" in check_certificate(source, bad).render()


def test_checker_does_not_import_the_verifier():
    source = inspect.getsource(checker_module)
    assert "from .prover" not in source
    assert "from .verifier" not in source
    assert "import prover" not in source
    assert "import verifier" not in source
