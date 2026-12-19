"""Type checking, definite assignment and call-graph checks.

The result of a successful run is a program whose expression nodes carry a
``type`` attribute. Everything downstream (verification, compilation) assumes
that annotation is present.
"""

from __future__ import annotations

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
    TyBool,
    TyInt,
    Type,
    Unary,
    Var,
    VarDecl,
    While,
)
from .errors import Diagnostics

ARITH_OPS = {"+", "-", "*", "/", "%"}
ORDER_OPS = {"<", "<=", ">", ">="}
EQUALITY_OPS = {"==", "!="}
LOGIC_OPS = {"&&", "||"}


def free_vars(expr: Expr) -> set[str]:
    if isinstance(expr, Var):
        return {expr.name}
    if isinstance(expr, Index):
        return {expr.name} | free_vars(expr.index)
    if isinstance(expr, Unary):
        return free_vars(expr.operand)
    if isinstance(expr, Binary):
        return free_vars(expr.left) | free_vars(expr.right)
    if isinstance(expr, Call):
        out: set[str] = set()
        for a in expr.args:
            out |= free_vars(a)
        return out
    return set()


class TypeChecker:
    def __init__(self, program: Program):
        self.program = program
        self.diags = Diagnostics()
        self.functions: dict[str, Function] = {}
        self.returns: Type | None = None
        self.result_allowed = False

    # -- entry point -----------------------------------------------------
    def run(self) -> Program:
        self.collect_functions()
        self.check_call_graph()
        if self.program.function("main") is None:
            self.diags.add("a function named 'main' is required")
        else:
            main = self.program.function("main")
            assert main is not None
            if main.params:
                self.diags.add("'main' must not take parameters", line=main.line)
        for fn in self.program.functions:
            self.check_function(fn)
        self.diags.raise_if_any()
        return self.program

    def collect_functions(self) -> None:
        for fn in self.program.functions:
            if fn.name in self.functions:
                self.diags.add(f"duplicate function '{fn.name}'", line=fn.line)
                continue
            self.functions[fn.name] = fn

    def check_call_graph(self) -> None:
        graph: dict[str, set[str]] = {fn.name: set() for fn in self.program.functions}
        for fn in self.program.functions:
            for stmt in _walk(fn.body):
                for call in _calls_in_stmt(stmt):
                    if call.name in graph:
                        graph[fn.name].add(call.name)
        # Depth-first search for a cycle; recursion is outside the fragment.
        state: dict[str, int] = {}

        def visit(name: str, path: list[str]) -> None:
            state[name] = 1
            path.append(name)
            for callee in sorted(graph[name]):
                if state.get(callee) == 1:
                    if callee in path:
                        cycle = path[path.index(callee) :] + [callee]
                        fn = self.functions[name]
                        self.diags.add(
                            "recursion is not supported: " + " -> ".join(cycle),
                            line=fn.line,
                        )
                    continue
                if state.get(callee, 0) == 0:
                    visit(callee, path)
            path.pop()
            state[name] = 2

        for fn in self.program.functions:
            if state.get(fn.name, 0) == 0:
                visit(fn.name, [])

    # -- functions -------------------------------------------------------
    def check_function(self, fn: Function) -> None:
        self.scope: dict[str, Type] = {}
        self.returns = fn.ret
        self.result_allowed = fn.ret is not None
        for p in fn.params:
            if p.name in self.scope:
                self.diags.add(f"duplicate parameter '{p.name}'", line=p.line)
                continue
            self.scope[p.name] = p.ty
        param_names = set(self.scope)
        for clause in fn.requires:
            if self.expr_type(clause) != TyBool():
                self.diags.add("'requires' must be a boolean expression", line=clause.line)
            extra = free_vars(clause) - param_names
            if extra:
                self.diags.add(
                    "'requires' may only mention parameters, not "
                    + ", ".join(sorted(extra)),
                    line=clause.line,
                )
        if fn.ret is not None:
            self.scope["result"] = fn.ret
        for clause in fn.ensures:
            if self.expr_type(clause) != TyBool():
                self.diags.add("'ensures' must be a boolean expression", line=clause.line)
            allowed = set(param_names)
            if self.result_allowed:
                allowed.add("result")
            extra = free_vars(clause) - allowed
            if extra:
                self.diags.add(
                    "'ensures' may only mention parameters and 'result', not "
                    + ", ".join(sorted(extra)),
                    line=clause.line,
                )
        self.scope.pop("result", None)
        self.check_body(fn.body)
        if fn.ret is not None and not always_returns(fn.body):
            self.diags.add(
                f"function '{fn.name}' must return a value on every path", line=fn.line
            )
        self.check_definite_assignment(fn)

    def check_body(self, body: list[Stmt]) -> None:
        for stmt in body:
            self.check_stmt(stmt)

    def check_stmt(self, stmt: Stmt) -> None:
        if isinstance(stmt, VarDecl):
            if stmt.name in self.scope:
                self.diags.add(
                    f"variable '{stmt.name}' is already declared in this function",
                    line=stmt.line,
                )
            if stmt.init is not None:
                init_ty = self.expr_type(stmt.init)
                if init_ty != stmt.ty:
                    self.diags.add(
                        f"cannot initialise '{stmt.name}' of type {stmt.ty} "
                        f"with a value of type {init_ty}",
                        line=stmt.line,
                    )
            self.scope[stmt.name] = stmt.ty
        elif isinstance(stmt, Assign):
            target_ty = self.lvalue_type(stmt.target)
            value_ty = self.expr_type(stmt.value)
            if target_ty != value_ty:
                self.diags.add(
                    f"cannot assign a value of type {value_ty} to {target_ty}",
                    line=stmt.line,
                )
        elif isinstance(stmt, If):
            if self.expr_type(stmt.cond) != TyBool():
                self.diags.add("'if' condition must be boolean", line=stmt.line)
            self.check_body(stmt.then_body)
            if stmt.else_body is not None:
                self.check_body(stmt.else_body)
        elif isinstance(stmt, While):
            if self.expr_type(stmt.cond) != TyBool():
                self.diags.add("'while' condition must be boolean", line=stmt.line)
            for inv in stmt.invariants:
                if self.expr_type(inv) != TyBool():
                    self.diags.add("loop invariants must be boolean", line=inv.line)
            if stmt.variant is not None and self.expr_type(stmt.variant) != TyInt():
                self.diags.add("loop variants must be integers", line=stmt.variant.line)
            self.check_body(stmt.body)
        elif isinstance(stmt, Assert):
            if self.expr_type(stmt.cond) != TyBool():
                self.diags.add("'assert' expects a boolean", line=stmt.line)
        elif isinstance(stmt, Print):
            ty = self.expr_type(stmt.value)
            if ty not in (TyInt(), TyBool()):
                self.diags.add("'print' expects an int or a bool", line=stmt.line)
        elif isinstance(stmt, Return):
            if self.returns is None:
                if stmt.value is not None:
                    self.diags.add("this function does not return a value", line=stmt.line)
            else:
                if stmt.value is None:
                    self.diags.add(
                        f"this function must return a value of type {self.returns}",
                        line=stmt.line,
                    )
                else:
                    value_ty = self.expr_type(stmt.value)
                    if value_ty != self.returns:
                        self.diags.add(
                            f"returning {value_ty} from a function that returns {self.returns}",
                            line=stmt.line,
                        )
        elif isinstance(stmt, CallStmt):
            self.expr_type(stmt.call)

    def lvalue_type(self, target: Var | Index) -> Type:
        if isinstance(target, Var):
            if target.name not in self.scope:
                self.diags.add(f"unknown variable '{target.name}'", line=target.line)
                return TyInt()
            ty = self.scope[target.name]
            target.type = ty
            return ty
        base = self.scope.get(target.name)
        if base is None:
            self.diags.add(f"unknown array '{target.name}'", line=target.line)
            return TyInt()
        if not isinstance(base, TyArray):
            self.diags.add(f"'{target.name}' is not an array", line=target.line)
            return TyInt()
        idx_ty = self.expr_type(target.index)
        if idx_ty != TyInt():
            self.diags.add("array index must be an integer", line=target.line)
        target.type = TyInt()
        return TyInt()

    def expr_type(self, expr: Expr) -> Type:
        ty = self._expr_type(expr)
        expr.type = ty
        return ty

    def _expr_type(self, expr: Expr) -> Type:
        if isinstance(expr, IntLit):
            return TyInt()
        if isinstance(expr, BoolLit):
            return TyBool()
        if isinstance(expr, Var):
            if expr.name not in self.scope:
                self.diags.add(f"unknown variable '{expr.name}'", line=expr.line)
                return TyInt()
            return self.scope[expr.name]
        if isinstance(expr, Index):
            base = self.scope.get(expr.name)
            if base is None:
                self.diags.add(f"unknown array '{expr.name}'", line=expr.line)
                return TyInt()
            if not isinstance(base, TyArray):
                self.diags.add(f"'{expr.name}' is not an array", line=expr.line)
                return TyInt()
            if self.expr_type(expr.index) != TyInt():
                self.diags.add("array index must be an integer", line=expr.line)
            return TyInt()
        if isinstance(expr, Unary):
            operand = self.expr_type(expr.operand)
            if expr.op == "-":
                if operand != TyInt():
                    self.diags.add("unary '-' expects an integer", line=expr.line)
                return TyInt()
            if operand != TyBool():
                self.diags.add("'!' expects a boolean", line=expr.line)
            return TyBool()
        if isinstance(expr, Binary):
            return self._binary_type(expr)
        if isinstance(expr, Call):
            return self._call_type(expr)
        raise AssertionError(f"unhandled expression {expr!r}")

    def _binary_type(self, expr: Binary) -> Type:
        left = self.expr_type(expr.left)
        right = self.expr_type(expr.right)
        op = expr.op
        if op in ARITH_OPS:
            if left != TyInt() or right != TyInt():
                self.diags.add(f"operator '{op}' expects integers", line=expr.line)
            return TyInt()
        if op in ORDER_OPS:
            if left != TyInt() or right != TyInt():
                self.diags.add(f"operator '{op}' expects integers", line=expr.line)
            return TyBool()
        if op in EQUALITY_OPS:
            if left != right:
                self.diags.add(
                    f"'==' and '!=' need both sides to have the same type, "
                    f"got {left} and {right}",
                    line=expr.line,
                )
            return TyBool()
        if op in LOGIC_OPS:
            if left != TyBool() or right != TyBool():
                self.diags.add(f"operator '{op}' expects booleans", line=expr.line)
            return TyBool()
        raise AssertionError(f"unhandled operator {op}")

    def _call_type(self, expr: Call) -> Type:
        fn = self.functions.get(expr.name)
        if fn is None:
            self.diags.add(f"unknown function '{expr.name}'", line=expr.line)
            return TyInt()
        if len(expr.args) != len(fn.params):
            self.diags.add(
                f"'{expr.name}' takes {len(fn.params)} argument(s), "
                f"got {len(expr.args)}",
                line=expr.line,
            )
            return fn.ret or TyInt()
        for arg, param in zip(expr.args, fn.params, strict=False):
            arg_ty = self.expr_type(arg)
            if arg_ty != param.ty:
                self.diags.add(
                    f"argument '{param.name}' of '{expr.name}' expects {param.ty}, "
                    f"got {arg_ty}",
                    line=arg.line,
                )
        if fn.ret is None:
            return TyInt()
        return fn.ret

    # -- definite assignment --------------------------------------------
    def check_definite_assignment(self, fn: Function) -> None:
        assigned = {p.name for p in fn.params}
        self._da_body(fn.body, assigned)

    def _da_body(self, body: list[Stmt], assigned: set[str]) -> set[str]:
        current = set(assigned)
        for stmt in body:
            current = self._da_stmt(stmt, current)
        return current

    def _da_read(self, expr: Expr, assigned: set[str]) -> None:
        if isinstance(expr, Var):
            if expr.name not in assigned:
                self.diags.add(
                    f"variable '{expr.name}' may be used before it is initialised",
                    line=expr.line,
                )
        elif isinstance(expr, Index):
            self._da_read(expr.index, assigned)
        elif isinstance(expr, Unary):
            self._da_read(expr.operand, assigned)
        elif isinstance(expr, Binary):
            self._da_read(expr.left, assigned)
            self._da_read(expr.right, assigned)
        elif isinstance(expr, Call):
            for a in expr.args:
                self._da_read(a, assigned)

    def _da_stmt(self, stmt: Stmt, assigned: set[str]) -> set[str]:
        if isinstance(stmt, VarDecl):
            if stmt.init is not None:
                self._da_read(stmt.init, assigned)
                return assigned | {stmt.name}
            if isinstance(stmt.ty, TyArray):
                # Arrays are zero-initialised by the machine model.
                return assigned | {stmt.name}
            return assigned | set()
        if isinstance(stmt, Assign):
            self._da_read(stmt.value, assigned)
            if isinstance(stmt.target, Index):
                self._da_read(stmt.target.index, assigned)
                return assigned
            return assigned | {stmt.target.name}
        if isinstance(stmt, If):
            self._da_read(stmt.cond, assigned)
            then_out = self._da_body(stmt.then_body, assigned)
            if stmt.else_body is None:
                return assigned
            else_out = self._da_body(stmt.else_body, assigned)
            return then_out & else_out
        if isinstance(stmt, While):
            self._da_read(stmt.cond, assigned)
            for inv in stmt.invariants:
                self._da_read(inv, assigned)
            if stmt.variant is not None:
                self._da_read(stmt.variant, assigned)
            # The body runs an unknown number of times; only what was already
            # assigned before the loop is still known afterwards.
            self._da_body(stmt.body, assigned)
            return assigned
        if isinstance(stmt, Assert):
            self._da_read(stmt.cond, assigned)
            return assigned
        if isinstance(stmt, Print):
            self._da_read(stmt.value, assigned)
            return assigned
        if isinstance(stmt, Return):
            if stmt.value is not None:
                self._da_read(stmt.value, assigned)
            return assigned
        if isinstance(stmt, CallStmt):
            self._da_read(stmt.call, assigned)
            return assigned
        raise AssertionError(f"unhandled statement {stmt!r}")


def _walk(body: list[Stmt]):
    from .ast import walk_stmts

    return walk_stmts(body)


def _calls_in_stmt(stmt: Stmt) -> list[Call]:
    calls: list[Call] = []

    def visit(expr: Expr) -> None:
        if isinstance(expr, Call):
            calls.append(expr)
            for a in expr.args:
                visit(a)
        elif isinstance(expr, Binary):
            visit(expr.left)
            visit(expr.right)
        elif isinstance(expr, Unary):
            visit(expr.operand)
        elif isinstance(expr, Index):
            visit(expr.index)

    if isinstance(stmt, VarDecl) and stmt.init is not None:
        visit(stmt.init)
    elif isinstance(stmt, Assign):
        visit(stmt.value)
        if isinstance(stmt.target, Index):
            visit(stmt.target.index)
    elif isinstance(stmt, If):
        visit(stmt.cond)
    elif isinstance(stmt, While):
        visit(stmt.cond)
        for inv in stmt.invariants:
            visit(inv)
        if stmt.variant is not None:
            visit(stmt.variant)
    elif isinstance(stmt, Assert):
        visit(stmt.cond)
    elif isinstance(stmt, Print) or isinstance(stmt, Return) and stmt.value is not None:
        visit(stmt.value)
    elif isinstance(stmt, CallStmt):
        visit(stmt.call)
    return calls


def always_returns(body: list[Stmt]) -> bool:
    for stmt in body:
        if isinstance(stmt, Return):
            return True
        if (
            isinstance(stmt, If)
            and stmt.else_body is not None
            and always_returns(stmt.then_body)
            and always_returns(stmt.else_body)
        ):
            return True
    return False


def typecheck(program: Program) -> Program:
    """Annotate every expression with its type, or raise TypeCheckError."""
    return TypeChecker(program).run()
