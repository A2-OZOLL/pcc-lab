"""Compile a PCC program to a toy stack bytecode.

The bytecode is deliberately small: a stack machine with flat slots, no
garbage collector and no heap beyond fixed-size arrays. Every local variable of
every function gets its own slot, so a call can never clobber its caller.

The compiler is *not* verified. That is the honest limit of this lab: the
certificate is about the source program, and the compiler sits in the trusted
base. ``docs/trusted-base.md`` says so in one sentence, and the differential
tests compare compiled execution against the source semantics on random inputs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .ast import (
    Assert,
    Assign,
    Binary,
    BoolLit,
    Call,
    CallStmt,
    Expr,
    Function,
    If,
    Index,
    IntLit,
    Print,
    Program,
    Return,
    Stmt,
    TyArray,
    Unary,
    Var,
    VarDecl,
    While,
)

BINARY_OPS = {
    "+": "add",
    "-": "sub",
    "*": "mul",
    "/": "div",
    "%": "mod",
    "<": "lt",
    "<=": "le",
    ">": "gt",
    ">=": "ge",
    "==": "eq",
    "!=": "ne",
}


@dataclass
class Bytecode:
    instructions: list[list] = field(default_factory=list)
    lines: list[int] = field(default_factory=list)
    functions: dict[str, dict] = field(default_factory=dict)
    entry: str = "main"
    checks: bool = True

    def to_json(self) -> dict:
        return {
            "format": "pcc-bytecode/1",
            "entry": self.entry,
            "checks": self.checks,
            "functions": self.functions,
            "instructions": self.instructions,
            "lines": self.lines,
        }

    @staticmethod
    def from_json(data: dict) -> Bytecode:
        return Bytecode(
            instructions=[list(i) for i in data["instructions"]],
            lines=list(data["lines"]),
            functions=data["functions"],
            entry=data.get("entry", "main"),
            checks=bool(data.get("checks", True)),
        )


class Compiler:
    def __init__(self, program: Program, checks: bool = True):
        self.program = program
        self.code = Bytecode(checks=checks)
        self.slot_base: dict[str, int] = {}
        self.slots: dict[str, dict[str, int]] = {}
        self.slot_count = 0
        self.labels = 0

    # -- helpers ---------------------------------------------------------
    def emit(self, op: str, *args: object, line: int = 0) -> int:
        self.code.instructions.append([op, *args])
        self.code.lines.append(line)
        return len(self.code.instructions) - 1

    def here(self) -> int:
        return len(self.code.instructions)

    def patch(self, index: int, target: int) -> None:
        self.code.instructions[index][1] = target

    def alloc(self, fn: Function, name: str) -> int:
        table = self.slots.setdefault(fn.name, {})
        if name in table:
            return table[name]
        slot = self.slot_base[fn.name] + len(table)
        table[name] = slot
        return slot

    def slot(self, fn: Function, name: str) -> int:
        table = self.slots.get(fn.name, {})
        if name not in table:
            raise KeyError(f"unknown variable '{name}' in {fn.name}")
        return table[name]

    # -- program ---------------------------------------------------------
    def compile(self) -> Bytecode:
        offset = 0
        for fn in self.program.functions:
            self.slot_base[fn.name] = offset
            self.slots[fn.name] = {}
            for param in fn.params:
                self.alloc(fn, param.name)
            for stmt in fn.body:
                self.alloc_decls(fn, stmt)
            offset += len(self.slots[fn.name])
        self.slot_count = offset
        self.emit("call", "main", line=0)
        self.emit("halt", line=0)
        for fn in self.program.functions:
            self.compile_function(fn)
        self.code.entry = "main"
        return self.code

    def alloc_decls(self, fn: Function, stmt: Stmt) -> None:
        if isinstance(stmt, VarDecl):
            self.alloc(fn, stmt.name)
        elif isinstance(stmt, If):
            for s in stmt.then_body:
                self.alloc_decls(fn, s)
            for s in stmt.else_body or []:
                self.alloc_decls(fn, s)
        elif isinstance(stmt, While):
            for s in stmt.body:
                self.alloc_decls(fn, s)

    def compile_function(self, fn: Function) -> None:
        self.code.functions[fn.name] = {
            "entry": self.here(),
            "slots": len(self.slots[fn.name]),
            "params": [self.slot(fn, p.name) for p in fn.params],
            "returns": fn.ret is not None,
        }
        for stmt in fn.body:
            self.compile_stmt(fn, stmt)
        if fn.ret is not None:
            self.emit("push", 0, line=fn.line)
        self.emit("ret", line=fn.line)

    # -- statements ------------------------------------------------------
    def compile_stmt(self, fn: Function, stmt: Stmt) -> None:
        if isinstance(stmt, VarDecl):
            if isinstance(stmt.ty, TyArray):
                self.emit("newarr", self.slot(fn, stmt.name), stmt.ty.length, line=stmt.line)
                return
            if stmt.init is not None:
                self.compile_expr(fn, stmt.init)
            else:
                self.emit("push", 0, line=stmt.line)
            self.emit("store", self.slot(fn, stmt.name), line=stmt.line)
            return
        if isinstance(stmt, Assign):
            if isinstance(stmt.target, Var):
                self.compile_expr(fn, stmt.value)
                self.emit("store", self.slot(fn, stmt.target.name), line=stmt.line)
                return
            self.compile_expr(fn, stmt.target.index)
            self.compile_expr(fn, stmt.value)
            length = _array_len(fn, stmt.target.name)
            self.emit("astore", self.slot(fn, stmt.target.name), length, line=stmt.line)
            return
        if isinstance(stmt, If):
            self.compile_expr(fn, stmt.cond)
            jump_else = self.emit("jmpf", 0, line=stmt.line)
            for s in stmt.then_body:
                self.compile_stmt(fn, s)
            if stmt.else_body is None:
                self.patch(jump_else, self.here())
                return
            jump_end = self.emit("jmp", 0, line=stmt.line)
            self.patch(jump_else, self.here())
            for s in stmt.else_body:
                self.compile_stmt(fn, s)
            self.patch(jump_end, self.here())
            return
        if isinstance(stmt, While):
            top = self.here()
            self.compile_expr(fn, stmt.cond)
            jump_end = self.emit("jmpf", 0, line=stmt.line)
            for s in stmt.body:
                self.compile_stmt(fn, s)
            self.emit("jmp", top, line=stmt.line)
            self.patch(jump_end, self.here())
            return
        if isinstance(stmt, Assert):
            self.compile_expr(fn, stmt.cond)
            jump_ok = self.emit("jmpif", 0, line=stmt.line)
            self.emit("fail", f"assertion failed at line {stmt.line}", line=stmt.line)
            self.patch(jump_ok, self.here())
            return
        if isinstance(stmt, Print):
            self.compile_expr(fn, stmt.value)
            self.emit("print", line=stmt.line)
            return
        if isinstance(stmt, Return):
            if stmt.value is not None:
                self.compile_expr(fn, stmt.value)
            self.emit("ret", line=stmt.line)
            return
        if isinstance(stmt, CallStmt):
            self.compile_call(fn, stmt.call)
            callee = self.program.function(stmt.call.name)
            if callee is not None and callee.ret is not None:
                self.emit("pop", line=stmt.line)
            return
        raise NotImplementedError(f"unhandled statement {stmt!r}")

    def compile_call(self, fn: Function, call: Call) -> None:
        callee = self.program.function(call.name)
        assert callee is not None
        for arg, param in zip(call.args, callee.params, strict=False):
            self.compile_expr(fn, arg)
            self.emit("store", self.slot(callee, param.name), line=call.line)
        self.emit("call", callee.name, line=call.line)

    def compile_expr(self, fn: Function, expr: Expr) -> None:
        if isinstance(expr, IntLit):
            self.emit("push", expr.value, line=expr.line)
            return
        if isinstance(expr, BoolLit):
            self.emit("push", 1 if expr.value else 0, line=expr.line)
            return
        if isinstance(expr, Var):
            self.emit("load", self.slot(fn, expr.name), line=expr.line)
            return
        if isinstance(expr, Index):
            self.compile_expr(fn, expr.index)
            self.emit("aload", self.slot(fn, expr.name), _array_len(fn, expr.name), line=expr.line)
            return
        if isinstance(expr, Unary):
            self.compile_expr(fn, expr.operand)
            self.emit("neg" if expr.op == "-" else "not", line=expr.line)
            return
        if isinstance(expr, Binary):
            if expr.op in ("&&", "||"):
                self.compile_logic(fn, expr)
                return
            self.compile_expr(fn, expr.left)
            self.compile_expr(fn, expr.right)
            self.emit(BINARY_OPS[expr.op], line=expr.line)
            return
        if isinstance(expr, Call):
            self.compile_call(fn, expr)
            return
        raise NotImplementedError(f"unhandled expression {expr!r}")

    def compile_logic(self, fn: Function, expr: Binary) -> None:
        if expr.op == "&&":
            self.compile_expr(fn, expr.left)
            jump_false = self.emit("jmpf", 0, line=expr.line)
            self.compile_expr(fn, expr.right)
            jump_end = self.emit("jmp", 0, line=expr.line)
            self.patch(jump_false, self.here())
            self.emit("push", 0, line=expr.line)
            self.patch(jump_end, self.here())
            return
        self.compile_expr(fn, expr.left)
        jump_next = self.emit("jmpf", 0, line=expr.line)
        self.emit("push", 1, line=expr.line)
        jump_end = self.emit("jmp", 0, line=expr.line)
        self.patch(jump_next, self.here())
        self.compile_expr(fn, expr.right)
        self.patch(jump_end, self.here())


def _array_len(fn: Function, name: str) -> int:
    for stmt in fn.body:
        length = _find_array(stmt, name)
        if length is not None:
            return length
    raise KeyError(f"unknown array '{name}'")


def _find_array(stmt: Stmt, name: str) -> int | None:
    if isinstance(stmt, VarDecl) and stmt.name == name and isinstance(stmt.ty, TyArray):
        return stmt.ty.length
    if isinstance(stmt, If):
        for s in stmt.then_body:
            found = _find_array(s, name)
            if found is not None:
                return found
        for s in stmt.else_body or []:
            found = _find_array(s, name)
            if found is not None:
                return found
    if isinstance(stmt, While):
        for s in stmt.body:
            found = _find_array(s, name)
            if found is not None:
                return found
    return None


def compile_program(program: Program, checks: bool = True) -> Bytecode:
    return Compiler(program, checks=checks).compile()
