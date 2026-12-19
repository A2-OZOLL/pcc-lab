from __future__ import annotations

import json

import pytest
from conftest import EXAMPLES, INVALID

from pcc.cli import main


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "pcc" in capsys.readouterr().out


def test_verify_writes_a_certificate(tmp_path, capsys):
    out = tmp_path / "sum.cert.json"
    code = main(["verify", str(EXAMPLES / "sum.pcc"), "-o", str(out)])
    assert code == 0
    assert out.exists()
    payload = json.loads(out.read_text())
    assert payload["certificate_version"] == 1
    assert "verified" in capsys.readouterr().out


def test_verify_json_output(tmp_path, capsys):
    out = tmp_path / "sum.cert.json"
    code = main(["verify", str(EXAMPLES / "sum.pcc"), "-o", str(out), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["claims"] == 13


def test_verify_failure_exit_code(tmp_path, capsys):
    code = main(["verify", str(INVALID / "out_of_bounds.pcc"), "-o", str(tmp_path / "x.json")])
    assert code == 1
    out = capsys.readouterr().out
    assert "verification failed" in out
    assert "bounds" in out


def test_verify_missing_file_exit_code(capsys):
    code = main(["verify", "/nonexistent-file.pcc"])
    assert code == 2
    assert "error" in capsys.readouterr().err


def test_check_accepts(tmp_path, capsys):
    cert = tmp_path / "sum.cert.json"
    main(["verify", str(EXAMPLES / "sum.pcc"), "-o", str(cert)])
    capsys.readouterr()
    code = main(["check", str(EXAMPLES / "sum.pcc"), str(cert)])
    assert code == 0
    assert "accepted" in capsys.readouterr().out


def test_check_rejects_tampering(tmp_path, capsys):
    cert = tmp_path / "sum.cert.json"
    main(["verify", str(EXAMPLES / "sum.pcc"), "-o", str(cert)])
    payload = json.loads(cert.read_text())
    payload["claims"][0]["kind"] = "assert"
    cert.write_text(json.dumps(payload))
    capsys.readouterr()
    code = main(["check", str(EXAMPLES / "sum.pcc"), str(cert)])
    assert code == 1
    assert "rejected" in capsys.readouterr().out


def test_check_missing_file(capsys):
    code = main(["check", str(EXAMPLES / "sum.pcc"), "/nope.json"])
    assert code == 2


def test_check_bad_json(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    code = main(["check", str(EXAMPLES / "sum.pcc"), str(bad)])
    assert code == 2
    assert "JSON" in capsys.readouterr().err


def test_run_prints_the_return_value(capsys):
    code = main(["run", str(EXAMPLES / "gcd.pcc")])
    assert code == 0
    assert "returned 6" in capsys.readouterr().out


def test_run_reports_traps(capsys):
    code = main(["run", str(INVALID / "div_by_zero.pcc")])
    assert code == 1
    assert "division by zero" in capsys.readouterr().err


def test_run_with_entry_and_args(capsys):
    code = main(["run", str(EXAMPLES / "gcd.pcc"), "--entry", "gcd", "--args", "12,18"])
    assert code == 0
    assert "returned 6" in capsys.readouterr().out


def test_compile_to_stdout(capsys):
    code = main(["compile", str(EXAMPLES / "sum.pcc")])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["format"] == "pcc-bytecode/1"
    assert payload["instructions"]


def test_compile_to_file(tmp_path, capsys):
    out = tmp_path / "prog.json"
    code = main(["compile", str(EXAMPLES / "sum.pcc"), "-o", str(out)])
    assert code == 0
    assert "instructions" in capsys.readouterr().out
    assert json.loads(out.read_text())["entry"] == "main"


def test_explain_lists_claims(capsys):
    code = main(["explain", str(EXAMPLES / "sum.pcc")])
    assert code == 0
    out = capsys.readouterr().out
    assert "claim(s)" in out
    assert "bounds" in out
    assert "assume" in out


def test_explain_json(capsys):
    code = main(["explain", str(EXAMPLES / "sum.pcc"), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload, list)
    assert {"id", "kind", "line", "goal", "premises"} <= set(payload[0])


def test_explain_fragment_error(capsys):
    code = main(["explain", str(INVALID / "nonlinear.pcc")])
    assert code == 2
    assert "linear fragment" in capsys.readouterr().err


def test_unknown_command_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        main(["nonsense"])
    assert exc.value.code == 2
