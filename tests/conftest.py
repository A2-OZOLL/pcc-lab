"""Shared helpers for the test suite."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from pcc.codegen import compile_program
from pcc.parser import parse_source
from pcc.types import typecheck
from pcc.verifier import verify_source
from pcc.vm import run_code

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
INVALID = EXAMPLES / "invalid"


def run_program(source: str, args: list[int] | None = None, entry: str | None = None,
                checks: bool = True, max_steps: int = 100_000):
    program = typecheck(parse_source(source))
    code = compile_program(program, checks=checks)
    out = io.StringIO()
    result = run_code(code, args=args, entry=entry, checks=checks, max_steps=max_steps, out=out)
    return result, out.getvalue()


def verify(source: str, name: str = "<test>"):
    return verify_source(source, name)


def example(name: str) -> str:
    return (EXAMPLES / name).read_text(encoding="utf-8")


@pytest.fixture
def tmp_cert(tmp_path):
    return tmp_path / "out.cert.json"
