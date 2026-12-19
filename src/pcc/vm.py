"""A toy stack machine for compiled PCC programs.

The machine has unbounded integers (Python ints), fixed-size arrays of them,
and no heap. With ``checks=True`` every array access is bounds-checked and every
division is checked for a zero divisor; with ``checks=False`` those checks are
omitted, which is only sound for a program whose certificate covers them.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import TextIO

from .codegen import Bytecode
from .errors import Trap

DEFAULT_MAX_STEPS = 2_000_000


@dataclass
class RunResult:
    value: object
    steps: int
    output: list[str] = field(default_factory=list)


class VM:
    def __init__(
        self,
        code: Bytecode,
        checks: bool | None = None,
        max_steps: int = DEFAULT_MAX_STEPS,
        out: TextIO | None = None,
    ):
        self.code = code
        self.checks = code.checks if checks is None else checks
        self.max_steps = max_steps
        self.out = out if out is not None else sys.stdout
        self.slots: list[object] = [0] * max(1, _slot_total(code))
        self.stack: list[object] = []
        self.output: list[str] = []

    def _element(
        self,
        array: list,
        idx: object,
        length: int,
        line: int,
        pc: int,
        store: object | None = None,
    ) -> object:
        if not isinstance(idx, int):
            raise Trap("array index is not an integer", line=line, pc=pc)
        if not 0 <= idx < length:
            if self.checks:
                raise Trap(
                    f"array index {idx} out of bounds for length {length}", line=line, pc=pc
                )
            raise Trap(
                f"array index {idx} out of bounds for length {length} "
                "(checks elided; the certificate said this cannot happen)",
                line=line,
                pc=pc,
            )
        if store is not None:
            array[idx] = store
            return store
        return array[idx]

    def _top(self) -> object:
        return self.stack[-1] if self.stack else 0

    def run(self, args: list[int] | None = None, entry: str | None = None) -> RunResult:
        name = entry or self.code.entry
        info = self.code.functions.get(name)
        if info is None:
            raise Trap(f"no function named '{name}' in the bytecode")
        if args:
            if len(args) != len(info["params"]):
                raise Trap(f"'{name}' takes {len(info['params'])} argument(s)")
            for slot, value in zip(info["params"], args, strict=False):
                self.slots[slot] = int(value)
        return_pc: list[int] = []
        pc = info["entry"] if entry else 0
        steps = 0
        instructions = self.code.instructions
        lines = self.code.lines
        while True:
            steps += 1
            if steps > self.max_steps:
                raise Trap(
                    f"step limit of {self.max_steps} exceeded at line {lines[pc]}",
                    line=lines[pc],
                    pc=pc,
                )
            ins = instructions[pc]
            op = ins[0]
            try:
                if op == "push":
                    self.stack.append(ins[1])
                elif op == "load":
                    self.stack.append(self.slots[ins[1]])
                elif op == "store":
                    self.slots[ins[1]] = self.stack.pop()
                elif op == "pop":
                    self.stack.pop()
                elif op == "add":
                    b = self.stack.pop()
                    a = self.stack.pop()
                    self.stack.append(a + b)
                elif op == "sub":
                    b = self.stack.pop()
                    a = self.stack.pop()
                    self.stack.append(a - b)
                elif op == "mul":
                    b = self.stack.pop()
                    a = self.stack.pop()
                    self.stack.append(a * b)
                elif op == "div":
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if b == 0:
                        raise Trap(
                            _zero_message(self.checks),
                            line=lines[pc],
                            pc=pc,
                        )
                    self.stack.append(_idiv(a, b))
                elif op == "mod":
                    b = self.stack.pop()
                    a = self.stack.pop()
                    if b == 0:
                        raise Trap(
                            _zero_message(self.checks),
                            line=lines[pc],
                            pc=pc,
                        )
                    self.stack.append(a - b * _idiv(a, b))
                elif op == "neg":
                    self.stack.append(-self.stack.pop())
                elif op in ("lt", "le", "gt", "ge", "eq", "ne"):
                    b = self.stack.pop()
                    a = self.stack.pop()
                    self.stack.append(1 if _compare(op, a, b) else 0)
                elif op == "not":
                    self.stack.append(0 if self.stack.pop() else 1)
                elif op == "jmp":
                    pc = ins[1]
                    continue
                elif op == "jmpf":
                    if not self.stack.pop():
                        pc = ins[1]
                        continue
                elif op == "jmpif":
                    if self.stack.pop():
                        pc = ins[1]
                        continue
                elif op == "newarr":
                    self.slots[ins[1]] = [0] * int(ins[2])
                elif op == "aload":
                    idx = self.stack.pop()
                    array = self.slots[ins[1]]
                    self.stack.append(self._element(array, idx, ins[2], lines[pc], pc))
                elif op == "astore":
                    value = self.stack.pop()
                    idx = self.stack.pop()
                    array = self.slots[ins[1]]
                    self._element(array, idx, ins[2], lines[pc], pc, store=value)
                elif op == "print":
                    text = str(self.stack.pop())
                    self.output.append(text)
                    print(text, file=self.out)
                elif op == "fail":
                    raise Trap(f"{ins[1]}", line=lines[pc], pc=pc)
                elif op == "call":
                    return_pc.append(pc + 1)
                    pc = self.code.functions[ins[1]]["entry"]
                    continue
                elif op == "ret":
                    if not return_pc:
                        return RunResult(value=self._top(), steps=steps, output=self.output)
                    pc = return_pc.pop()
                    continue
                elif op == "halt":
                    return RunResult(value=self._top(), steps=steps, output=self.output)
                else:
                    raise Trap(f"unknown instruction {op!r}", line=lines[pc], pc=pc)
            except IndexError as exc:
                raise Trap(
                    f"stack underflow at line {lines[pc]}", line=lines[pc], pc=pc
                ) from exc
            except ZeroDivisionError as exc:
                raise Trap(
                    "division by zero (the certificate said this cannot happen)",
                    line=lines[pc],
                    pc=pc,
                ) from exc
            pc += 1


def _zero_message(checks: bool) -> str:
    if checks:
        return "division by zero"
    return "division by zero (checks elided; the certificate said this cannot happen)"


def _idiv(a: int, b: int) -> int:
    """Integer division that truncates towards zero, like C."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _compare(op: str, a: object, b: object) -> bool:
    if op == "lt":
        return a < b
    if op == "le":
        return a <= b
    if op == "gt":
        return a > b
    if op == "ge":
        return a >= b
    if op == "eq":
        return a == b
    return a != b


def _slot_total(code: Bytecode) -> int:
    """Slots are allocated per function, so the machine needs them all."""
    return sum(int(info.get("slots", 0)) for info in code.functions.values())


def run_code(
    code: Bytecode,
    args: list[int] | None = None,
    entry: str | None = None,
    checks: bool | None = None,
    max_steps: int = DEFAULT_MAX_STEPS,
    out: TextIO | None = None,
) -> RunResult:
    return VM(code, checks=checks, max_steps=max_steps, out=out).run(args=args, entry=entry)
