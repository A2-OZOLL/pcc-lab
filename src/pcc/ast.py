"""Abstract syntax tree for the PCC language.

Every node carries the source line it came from so that diagnostics, claims
and certificates can point back at the program text.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TyInt:
    def __str__(self) -> str:
        return "int"


@dataclass(frozen=True)
class TyBool:
    def __str__(self) -> str:
        return "bool"


@dataclass(frozen=True)
class TyArray:
    length: int

    def __str__(self) -> str:
        return f"int[{self.length}]"


Type = TyInt | TyBool | TyArray


@dataclass
class Param:
    name: str
    ty: Type
    line: int


@dataclass
class IntLit:
    value: int
    line: int
    type: Type | None = field(default=None, compare=False)


@dataclass
class BoolLit:
    value: bool
    line: int
    type: Type | None = field(default=None, compare=False)


@dataclass
class Var:
    name: str
    line: int
    type: Type | None = field(default=None, compare=False)


@dataclass
class Index:
    name: str
    index: Expr
    line: int
    type: Type | None = field(default=None, compare=False)


@dataclass
class Unary:
    op: str
    operand: Expr
    line: int
    type: Type | None = field(default=None, compare=False)


@dataclass
class Binary:
    op: str
    left: Expr
    right: Expr
    line: int
    type: Type | None = field(default=None, compare=False)


@dataclass
class Call:
    name: str
    args: list[Expr]
    line: int
    type: Type | None = field(default=None, compare=False)


Expr = IntLit | BoolLit | Var | Index | Unary | Binary | Call


@dataclass
class VarDecl:
    name: str
    ty: Type
    init: Expr | None
    line: int


@dataclass
class Assign:
    target: Var | Index
    value: Expr
    line: int


@dataclass
class If:
    cond: Expr
    then_body: list[Stmt]
    else_body: list[Stmt] | None
    line: int


@dataclass
class While:
    cond: Expr
    invariants: list[Expr]
    variant: Expr | None
    body: list[Stmt]
    line: int


@dataclass
class Assert:
    cond: Expr
    line: int


@dataclass
class Print:
    value: Expr
    line: int


@dataclass
class Return:
    value: Expr | None
    line: int


@dataclass
class CallStmt:
    call: Call
    line: int


Stmt = VarDecl | Assign | If | While | Assert | Print | Return | CallStmt


@dataclass
class Function:
    name: str
    params: list[Param]
    ret: Type | None
    requires: list[Expr]
    ensures: list[Expr]
    body: list[Stmt]
    line: int


@dataclass
class Program:
    functions: list[Function]

    def function(self, name: str) -> Function | None:
        for fn in self.functions:
            if fn.name == name:
                return fn
        return None


def walk_stmts(body: list[Stmt]):
    """Yield every statement in a body, depth first, including nested ones."""
    for stmt in body:
        yield stmt
        if isinstance(stmt, If):
            yield from walk_stmts(stmt.then_body)
            if stmt.else_body:
                yield from walk_stmts(stmt.else_body)
        elif isinstance(stmt, While):
            yield from walk_stmts(stmt.body)
