from __future__ import annotations

import io
import json

import pytest
from conftest import example, run_program

from pcc.codegen import Bytecode, compile_program
from pcc.errors import Trap
from pcc.parser import parse_source
from pcc.types import typecheck
from pcc.vm import VM, run_code


def compile_source(source: str, checks: bool = True):
    return compile_program(typecheck(parse_source(source)), checks=checks)


@pytest.mark.parametrize(
    "name, expected",
    [
        ("sum.pcc", 10),
        ("gcd.pcc", 6),
        ("clamp.pcc", 5),
        ("divsafe.pcc", 0),
        ("maxarray.pcc", 10),
        ("walkthrough.pcc", 4),
    ],
)
def test_examples_return_the_expected_value(name, expected):
    result, _ = run_program(example(name))
    assert result.value == expected


def test_print_output_is_captured():
    _, out = run_program(example("sum.pcc"))
    assert out.strip() == "10"


def test_arguments_and_entry_point():
    source = """
    fn add(a: int, b: int) -> int { return a + b; }
    fn main() -> int { return add(1, 2); }
    """
    result, _ = run_program(source, args=[20, 22], entry="add")
    assert result.value == 42


def test_calls_and_return_values():
    source = """
    fn twice(x: int) -> int { return 2 * x; }
    fn four(x: int) -> int { return twice(twice(x)); }
    fn main() -> int { return four(3); }
    """
    result, _ = run_program(source)
    assert result.value == 12


def test_void_function_call_statement():
    source = """
    fn note(x: int) { print(x); }
    fn main() -> int { note(7); return 0; }
    """
    result, out = run_program(source)
    assert out.strip() == "7"
    assert result.value == 0


def test_bounds_check_traps():
    source = "fn main() -> int { var a: int[2]; return a[5]; }"
    with pytest.raises(Trap) as exc:
        run_program(source)
    assert "out of bounds" in str(exc.value)


def test_bounds_check_can_be_elided():
    source = "fn main() -> int { var a: int[2]; return a[5]; }"
    with pytest.raises(Trap) as exc:
        run_program(source, checks=False)
    assert "checks elided" in str(exc.value)


def test_negative_index_traps():
    source = "fn main() -> int { var a: int[2]; var i: int = 0 - 1; return a[i]; }"
    with pytest.raises(Trap):
        run_program(source)


def test_division_by_zero_traps():
    source = "fn main() -> int { var a: int = 1; var b: int = 0; return a / b; }"
    with pytest.raises(Trap) as exc:
        run_program(source)
    assert "division by zero" in str(exc.value)


def test_division_by_zero_traps_without_checks():
    source = "fn main() -> int { var a: int = 1; var b: int = 0; return a / b; }"
    with pytest.raises(Trap) as exc:
        run_program(source, checks=False)
    assert "checks elided" in str(exc.value)


def test_assert_failure_traps():
    source = "fn main() -> int { assert 1 > 2; return 0; }"
    with pytest.raises(Trap) as exc:
        run_program(source)
    assert "assertion failed" in str(exc.value)


def test_step_limit():
    source = """
    fn main() -> int {
      var i: int = 0;
      while (i < 1000) invariant i >= 0 variant 1000 - i { i = i + 1; }
      return i;
    }
    """
    with pytest.raises(Trap) as exc:
        run_program(source, max_steps=100)
    assert "step limit" in str(exc.value)


def test_integer_division_truncates_towards_zero():
    source = """
    fn main() -> int {
      print(0 - 7 / 2);
      print(7 / (0 - 2));
      print((0 - 7) % 2);
      print(7 % (0 - 2));
      return 0;
    }
    """
    _, out = run_program(source)
    assert out.split() == ["-3", "-3", "-1", "1"]


@pytest.mark.parametrize(
    "name", ["sum.pcc", "gcd.pcc", "clamp.pcc", "maxarray.pcc", "walkthrough.pcc"]
)
def test_eliding_checks_does_not_change_behaviour(name):
    source = example(name)
    checked, out_checked = run_program(source, checks=True)
    elided, out_elided = run_program(source, checks=False)
    assert checked.value == elided.value
    assert out_checked == out_elided


def test_bytecode_json_round_trip():
    code = compile_source(example("gcd.pcc"))
    payload = json.loads(json.dumps(code.to_json()))
    restored = Bytecode.from_json(payload)
    out = io.StringIO()
    first = run_code(code, out=out).value
    second = run_code(restored, out=out).value
    assert first == second == 6


def test_unknown_entry_point():
    code = compile_source("fn main() -> int { return 0; }")
    with pytest.raises(Trap):
        VM(code).run(entry="nope")


def test_wrong_argument_count_for_entry():
    code = compile_source("fn f(a: int) -> int { return a; } fn main() -> int { return f(1); }")
    with pytest.raises(Trap):
        VM(code).run(args=[1, 2], entry="f")
