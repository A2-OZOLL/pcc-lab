"""Recursive-descent parser for the PCC language."""

from __future__ import annotations

from pathlib import Path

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
    Param,
    Print,
    Program,
    Return,
    Stmt,
    TyArray,
    TyBool,
    TyInt,
    Type,
    Unary,
    Var,
    VarDecl,
    While,
)
from .errors import ParseError
from .lexer import Token, tokenize

COMPARISONS = {"<", "<=", ">", ">=", "==", "!="}


class Parser:
    def __init__(self, tokens: list[Token], filename: str = "<source>"):
        self.toks = tokens
        self.pos = 0
        self.filename = filename

    # -- token helpers ---------------------------------------------------
    def peek(self, k: int = 0) -> Token:
        idx = min(self.pos + k, len(self.toks) - 1)
        return self.toks[idx]

    def at_eof(self) -> bool:
        return self.peek().kind == "eof"

    def at_op(self, op: str) -> bool:
        t = self.peek()
        return t.kind == "op" and t.value == op

    def at_kw(self, kw: str) -> bool:
        t = self.peek()
        return t.kind == "kw" and t.value == kw

    def take(self) -> Token:
        t = self.peek()
        self.pos += 1
        return t

    def expect_op(self, op: str) -> Token:
        if not self.at_op(op):
            t = self.peek()
            raise ParseError(f"expected '{op}' but found {t.describe()}", line=t.line, col=t.col)
        return self.take()

    def expect_kw(self, kw: str) -> Token:
        if not self.at_kw(kw):
            t = self.peek()
            raise ParseError(f"expected '{kw}' but found {t.describe()}", line=t.line, col=t.col)
        return self.take()

    def expect_name(self) -> Token:
        t = self.peek()
        if t.kind != "name":
            raise ParseError(f"expected a name but found {t.describe()}", line=t.line, col=t.col)
        return self.take()

    # -- program ---------------------------------------------------------
    def parse_program(self) -> Program:
        functions: list[Function] = []
        while not self.at_eof():
            functions.append(self.parse_function())
        if not functions:
            raise ParseError("empty program: at least one function is required", line=1, col=1)
        return Program(functions)

    def parse_function(self) -> Function:
        start = self.expect_kw("fn")
        name = self.expect_name()
        self.expect_op("(")
        params: list[Param] = []
        if not self.at_op(")"):
            while True:
                p = self.expect_name()
                self.expect_op(":")
                ty = self.parse_type()
                params.append(Param(p.value, ty, p.line))
                if self.at_op(","):
                    self.take()
                    continue
                break
        self.expect_op(")")
        ret: Type | None = None
        if self.at_op("->"):
            self.take()
            ret = self.parse_type()
        requires: list[Expr] = []
        ensures: list[Expr] = []
        while True:
            if self.at_kw("requires"):
                self.take()
                requires.append(self.parse_expr())
            elif self.at_kw("ensures"):
                self.take()
                ensures.append(self.parse_expr())
            else:
                break
        body = self.parse_block()
        return Function(name.value, params, ret, requires, ensures, body, start.line)

    def parse_type(self) -> Type:
        if self.at_kw("int"):
            self.take()
            if self.at_op("["):
                self.take()
                tok = self.peek()
                if tok.kind != "int":
                    raise ParseError(
                        "array length must be an integer literal", line=tok.line, col=tok.col
                    )
                self.take()
                length = int(tok.value)
                self.expect_op("]")
                if length <= 0:
                    raise ParseError(
                        "array length must be positive", line=tok.line, col=tok.col
                    )
                return TyArray(length)
            return TyInt()
        if self.at_kw("bool"):
            self.take()
            return TyBool()
        t = self.peek()
        raise ParseError(f"expected a type but found {t.describe()}", line=t.line, col=t.col)

    def parse_block(self) -> list[Stmt]:
        self.expect_op("{")
        stmts: list[Stmt] = []
        while not self.at_op("}"):
            if self.at_eof():
                t = self.peek()
                raise ParseError("unterminated block", line=t.line, col=t.col)
            stmts.append(self.parse_statement())
        self.expect_op("}")
        return stmts

    def parse_statement(self) -> Stmt:
        t = self.peek()
        if t.kind == "kw":
            if t.value == "var":
                return self.parse_var_decl()
            if t.value == "if":
                return self.parse_if()
            if t.value == "while":
                return self.parse_while()
            if t.value == "assert":
                self.take()
                cond = self.parse_expr()
                self.expect_op(";")
                return Assert(cond, t.line)
            if t.value == "print":
                self.take()
                value = self.parse_expr()
                self.expect_op(";")
                return Print(value, t.line)
            if t.value == "return":
                self.take()
                value = None
                if not self.at_op(";"):
                    value = self.parse_expr()
                self.expect_op(";")
                return Return(value, t.line)
        return self.parse_assign_or_call()

    def parse_var_decl(self) -> VarDecl:
        start = self.expect_kw("var")
        name = self.expect_name()
        self.expect_op(":")
        ty = self.parse_type()
        init = None
        if self.at_op("="):
            self.take()
            init = self.parse_expr()
        self.expect_op(";")
        return VarDecl(name.value, ty, init, start.line)

    def parse_if(self) -> If:
        start = self.expect_kw("if")
        self.expect_op("(")
        cond = self.parse_expr()
        self.expect_op(")")
        then_body = self.parse_block()
        else_body = None
        if self.at_kw("else"):
            self.take()
            else_body = self.parse_block()
        return If(cond, then_body, else_body, start.line)

    def parse_while(self) -> While:
        start = self.expect_kw("while")
        self.expect_op("(")
        cond = self.parse_expr()
        self.expect_op(")")
        invariants: list[Expr] = []
        variant: Expr | None = None
        while True:
            if self.at_kw("invariant"):
                self.take()
                invariants.append(self.parse_expr())
            elif self.at_kw("variant"):
                self.take()
                variant = self.parse_expr()
            else:
                break
        body = self.parse_block()
        return While(cond, invariants, variant, body, start.line)

    def parse_assign_or_call(self) -> Stmt:
        t = self.peek()
        if t.kind != "name":
            raise ParseError(
                f"expected a statement but found {t.describe()}", line=t.line, col=t.col
            )
        name = self.take()
        if self.at_op("("):
            call = self.finish_call(name.value, name.line)
            self.expect_op(";")
            return CallStmt(call, name.line)
        target: Var | Index
        if self.at_op("["):
            self.take()
            idx = self.parse_expr()
            self.expect_op("]")
            target = Index(name.value, idx, name.line)
        else:
            target = Var(name.value, name.line)
        self.expect_op("=")
        value = self.parse_expr()
        self.expect_op(";")
        return Assign(target, value, name.line)

    def finish_call(self, name: str, line: int) -> Call:
        self.expect_op("(")
        args: list[Expr] = []
        if not self.at_op(")"):
            while True:
                args.append(self.parse_expr())
                if self.at_op(","):
                    self.take()
                    continue
                break
        self.expect_op(")")
        return Call(name, args, line)

    # -- expressions -----------------------------------------------------
    def parse_expr(self) -> Expr:
        return self.parse_or()

    def parse_or(self) -> Expr:
        left = self.parse_and()
        while self.at_op("||"):
            t = self.take()
            right = self.parse_and()
            left = Binary("||", left, right, t.line)
        return left

    def parse_and(self) -> Expr:
        left = self.parse_not()
        while self.at_op("&&"):
            t = self.take()
            right = self.parse_not()
            left = Binary("&&", left, right, t.line)
        return left

    def parse_not(self) -> Expr:
        if self.at_op("!"):
            t = self.take()
            return Unary("!", self.parse_not(), t.line)
        return self.parse_comparison()

    def parse_comparison(self) -> Expr:
        left = self.parse_additive()
        t = self.peek()
        if t.kind == "op" and t.value in COMPARISONS:
            self.take()
            right = self.parse_additive()
            nxt = self.peek()
            if nxt.kind == "op" and nxt.value in COMPARISONS:
                raise ParseError(
                    "chained comparisons are not supported; use '&&'",
                    line=nxt.line,
                    col=nxt.col,
                )
            return Binary(t.value, left, right, t.line)
        return left

    def parse_additive(self) -> Expr:
        left = self.parse_multiplicative()
        while True:
            t = self.peek()
            if t.kind == "op" and t.value in {"+", "-"}:
                self.take()
                right = self.parse_multiplicative()
                left = Binary(t.value, left, right, t.line)
            else:
                return left

    def parse_multiplicative(self) -> Expr:
        left = self.parse_unary()
        while True:
            t = self.peek()
            if t.kind == "op" and t.value in {"*", "/", "%"}:
                self.take()
                right = self.parse_unary()
                left = Binary(t.value, left, right, t.line)
            else:
                return left

    def parse_unary(self) -> Expr:
        if self.at_op("-"):
            t = self.take()
            return Unary("-", self.parse_unary(), t.line)
        return self.parse_primary()

    def parse_primary(self) -> Expr:
        t = self.peek()
        if t.kind == "int":
            self.take()
            return IntLit(int(t.value), t.line)
        if t.kind == "kw" and t.value in {"true", "false"}:
            self.take()
            return BoolLit(t.value == "true", t.line)
        if t.kind == "name":
            self.take()
            if self.at_op("("):
                return self.finish_call(t.value, t.line)
            if self.at_op("["):
                self.take()
                idx = self.parse_expr()
                self.expect_op("]")
                return Index(t.value, idx, t.line)
            return Var(t.value, t.line)
        if self.at_op("("):
            self.take()
            inner = self.parse_expr()
            self.expect_op(")")
            return inner
        raise ParseError(f"expected an expression but found {t.describe()}", line=t.line, col=t.col)


def parse_source(source: str, filename: str = "<source>") -> Program:
    return Parser(tokenize(source), filename).parse_program()


def parse_file(path: str | Path) -> Program:
    p = Path(path)
    return parse_source(p.read_text(encoding="utf-8"), str(p))
