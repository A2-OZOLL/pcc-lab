"""Verification-condition generation by symbolic execution.

The program is walked with a symbolic state: every scalar variable is bound to
a versioned symbol (``i@0``, ``i@1``, ...) and every assignment adds the two
atoms that define the new symbol in terms of the old ones. Array reads become
opaque symbols keyed by the array's write epoch, so a write to an array can
never be confused with the value read before it.

Every claim the verifier makes is recorded as a :class:`VC`: a goal that must
hold, the premises it may use, and the source line it came from. The verifier
proves these; the checker regenerates them and re-proves nothing.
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
from .errors import PCCError
from .linear import Goal, LinExpr, format_lin

COMPARISONS = {"<", "<=", ">", ">=", "==", "!="}
MAX_STATES = 64


class FragmentError(PCCError):
    """The program is outside the fragment the verifier can reason about."""


@dataclass
class VC:
    id: str
    kind: str
    line: int
    goal: Goal | None
    premises: list[LinExpr] = field(default_factory=list)
    detail: str = ""


@dataclass
class State:
    premises: list[LinExpr]
    env: dict[str, LinExpr]
    versions: dict[str, int]
    arrays: dict[str, int]
    array_len: dict[str, int]
    content: dict[tuple[str, int, str], LinExpr]
    path: str = ""

    def copy(self) -> State:
        return State(
            premises=list(self.premises),
            env=dict(self.env),
            versions=dict(self.versions),
            arrays=dict(self.arrays),
            array_len=dict(self.array_len),
            content=dict(self.content),
            path=self.path,
        )

    def fresh(self, name: str) -> LinExpr:
        n = self.versions.get(name, 0)
        self.versions[name] = n + 1
        return LinExpr.symbol(f"{name}@{n}")


def written_names(body: list[Stmt]) -> tuple[set[str], set[str]]:
    """Names of scalars and arrays the body may write, at any depth."""
    scalars: set[str] = set()
    arrays: set[str] = set()

    def visit(stmts: list[Stmt]) -> None:
        for stmt in stmts:
            if isinstance(stmt, Assign):
                if isinstance(stmt.target, Var):
                    scalars.add(stmt.target.name)
                else:
                    arrays.add(stmt.target.name)
            elif isinstance(stmt, If):
                visit(stmt.then_body)
                if stmt.else_body:
                    visit(stmt.else_body)
            elif isinstance(stmt, While):
                visit(stmt.body)

    visit(body)
    return scalars, arrays


def static_claims(program: Program) -> list[VC]:
    """Claims that come from checks the checker can replay on its own."""
    claims = [
        VC(
            id="program#type",
            kind="type",
            line=1,
            goal=None,
            detail="the program parses and type checks",
        )
    ]
    for fn in program.functions:
        claims.append(
            VC(
                id=f"{fn.name}#init",
                kind="init",
                line=fn.line,
                goal=None,
                detail=f"every scalar in '{fn.name}' is assigned before it is read",
            )
        )
    return claims


class VCGen:
    def __init__(self, program: Program, fn: Function):
        self.program = program
        self.fn = fn
        self.vcs: list[VC] = []
        self.counter = 0
        self.param_symbols: dict[str, LinExpr] = {}

    # -- bookkeeping -----------------------------------------------------
    def add(self, kind: str, line: int, goal: Goal, premises: list[LinExpr], detail: str) -> None:
        self.counter += 1
        self.vcs.append(
            VC(
                id=f"{self.fn.name}#{self.counter}",
                kind=kind,
                line=line,
                goal=goal,
                premises=list(premises),
                detail=detail,
            )
        )

    # -- linearisation ---------------------------------------------------
    def to_lin(
        self, expr: Expr, state: State, allow_arrays: bool = True, where: str = ""
    ) -> LinExpr:
        """Linearise an expression that may not contain function calls."""
        return self.eval_expr(
            expr, state, allow_arrays=allow_arrays, allow_calls=False, where=where
        )

    def eval_expr(
        self,
        expr: Expr,
        state: State,
        allow_arrays: bool = True,
        allow_calls: bool = True,
        where: str = "",
    ) -> LinExpr:
        if isinstance(expr, IntLit):
            return LinExpr.constant(expr.value)
        if isinstance(expr, Var):
            if expr.name not in state.env:
                raise FragmentError(f"unknown variable '{expr.name}'", line=expr.line)
            return state.env[expr.name]
        if isinstance(expr, Index):
            if not allow_arrays:
                raise FragmentError(
                    f"array reads are not allowed in {where or 'this position'}: "
                    "the logic has no theory of arrays",
                    line=expr.line,
                )
            return self.read_array(expr, state, allow_calls)
        if isinstance(expr, Unary):
            inner = self.eval_expr(expr.operand, state, allow_arrays, allow_calls, where)
            if expr.op == "-":
                return inner.neg()
            raise FragmentError(f"unexpected unary operator '{expr.op}'", line=expr.line)
        if isinstance(expr, Binary):
            left = self.eval_expr(expr.left, state, allow_arrays, allow_calls, where)
            right = self.eval_expr(expr.right, state, allow_arrays, allow_calls, where)
            if expr.op == "+":
                return left.add(right)
            if expr.op == "-":
                return left.sub(right)
            if expr.op == "*":
                if left.is_const:
                    return right.scale(left.const)
                if right.is_const:
                    return left.scale(right.const)
                raise FragmentError(
                    "multiplication of two variables is not in the linear fragment",
                    line=expr.line,
                )
            if expr.op in ("/", "%"):
                self.add(
                    "divzero",
                    expr.line,
                    Goal("ne0", right),
                    state.premises,
                    f"divisor of '{expr.op}' must be non-zero",
                )
                if right.is_const and right.const in (1, -1):
                    return left.scale(right.const)
                # A quotient is not linear in its operands, so it becomes an
                # unknown value. Sound, and deliberately imprecise.
                return state.fresh(f"{expr.op}@{expr.line}")
            raise FragmentError(f"operator '{expr.op}' is not arithmetic", line=expr.line)
        if isinstance(expr, BoolLit):
            raise FragmentError("a boolean cannot be used as a number", line=expr.line)
        if isinstance(expr, Call):
            if not allow_calls:
                raise FragmentError(
                    "function calls may not appear in conditions, invariants or variants",
                    line=expr.line,
                )
            result = self.do_call(state, expr)
            if result is None:
                raise FragmentError(f"'{expr.name}' does not return a value", line=expr.line)
            return result
        raise FragmentError(f"unhandled expression {expr!r}", line=getattr(expr, "line", None))

    def read_array(self, node: Index, state: State, allow_calls: bool = True) -> LinExpr:
        idx = self.eval_expr(node.index, state, allow_calls=allow_calls)
        if node.name not in state.array_len:
            raise FragmentError(f"unknown array '{node.name}'", line=node.line)
        length = state.array_len[node.name]
        self.add(
            "bounds",
            node.line,
            Goal("ge0", idx),
            state.premises,
            f"read from {node.name}[{length}]",
        )
        self.add(
            "bounds",
            node.line,
            Goal("ge0", LinExpr.constant(length - 1).sub(idx)),
            state.premises,
            f"read from {node.name}[{length}]",
        )
        key = (node.name, state.arrays[node.name], idx.canonical())
        if key in state.content:
            return state.content[key]
        symbol = LinExpr.symbol(f"{node.name}#{state.arrays[node.name]}[{idx.canonical()}]")
        state.content[key] = symbol
        return symbol

    def check_index(self, node: Index, state: State, what: str) -> LinExpr:
        idx = self.eval_expr(node.index, state)
        length = state.array_len[node.name]
        self.add(
            "bounds",
            node.line,
            Goal("ge0", idx),
            state.premises,
            f"{what} {node.name}[{length}]",
        )
        self.add(
            "bounds",
            node.line,
            Goal("ge0", LinExpr.constant(length - 1).sub(idx)),
            state.premises,
            f"{what} {node.name}[{length}]",
        )
        return idx

    # -- boolean structure ----------------------------------------------
    def to_dnf(
        self, expr: Expr, state: State, negate: bool = False, allow_arrays: bool = True
    ) -> list[list[LinExpr]]:
        if isinstance(expr, BoolLit):
            truth = expr.value != negate
            return [[]] if truth else []
        if isinstance(expr, Unary) and expr.op == "!":
            return self.to_dnf(expr.operand, state, not negate, allow_arrays)
        if isinstance(expr, Binary) and expr.op in ("&&", "||"):
            conjunctive = (expr.op == "&&") != negate
            left = self.to_dnf(expr.left, state, negate, allow_arrays)
            right = self.to_dnf(expr.right, state, negate, allow_arrays)
            if conjunctive:
                return [a + b for a in left for b in right]
            return left + right
        if isinstance(expr, Binary) and expr.op in COMPARISONS:
            return self.comparison_dnf(expr, state, negate, allow_arrays)
        raise FragmentError(
            "expected a comparison or a boolean combination of comparisons",
            line=getattr(expr, "line", None),
        )

    def comparison_dnf(
        self, expr: Binary, state: State, negate: bool, allow_arrays: bool = True
    ) -> list[list[LinExpr]]:
        left = self.to_lin(expr.left, state, allow_arrays=allow_arrays)
        right = self.to_lin(expr.right, state, allow_arrays=allow_arrays)
        diff = left.sub(right)
        one = LinExpr.constant(1)
        op = expr.op
        if op == "<":
            return [[diff.neg().sub(one)]] if not negate else [[diff]]
        if op == "<=":
            return [[diff.neg()]] if not negate else [[diff.sub(one)]]
        if op == ">":
            return [[diff.sub(one)]] if not negate else [[diff.neg()]]
        if op == ">=":
            return [[diff]] if not negate else [[diff.neg().sub(one)]]
        if op == "==":
            if not negate:
                return [[diff, diff.neg()]]
            return [[diff.sub(one)], [diff.neg().sub(one)]]
        if op == "!=":
            if not negate:
                return [[diff.sub(one)], [diff.neg().sub(one)]]
            return [[diff, diff.neg()]]
        raise FragmentError(f"unhandled comparison '{op}'", line=expr.line)

    def conjunct_atoms(
        self, expr: Expr, state: State, what: str, allow_arrays: bool = True
    ) -> list[LinExpr]:
        clauses = self.to_dnf(expr, state, allow_arrays=allow_arrays)
        if not clauses:
            raise FragmentError(f"this {what} is always false", line=expr.line)
        if len(clauses) > 1:
            raise FragmentError(
                f"this {what} is a disjunction; only conjunctions of comparisons "
                "are supported in the verified fragment",
                line=expr.line,
            )
        return clauses[0]

    # -- statements ------------------------------------------------------
    def exec_block(self, states: list[State], body: list[Stmt]) -> list[State]:
        for stmt in body:
            out: list[State] = []
            for state in states:
                out.extend(self.exec_stmt(state, stmt))
            states = out
            if not states:
                return []
            if len(states) > MAX_STATES:
                raise FragmentError(
                    "this function splits into too many paths; simplify the conditions",
                    line=stmt.line,
                )
        return states

    def exec_stmt(self, state: State, stmt: Stmt) -> list[State]:
        if isinstance(stmt, VarDecl):
            self.exec_decl(state, stmt)
            return [state]
        if isinstance(stmt, Assign):
            self.exec_assign(state, stmt)
            return [state]
        if isinstance(stmt, If):
            return self.exec_if(state, stmt)
        if isinstance(stmt, While):
            return self.exec_while(state, stmt)
        if isinstance(stmt, Assert):
            atoms = self.conjunct_atoms(stmt.cond, state, "assertion")
            for atom in atoms:
                self.add("assert", stmt.line, Goal("ge0", atom), state.premises, "assertion")
            return [state]
        if isinstance(stmt, Print):
            self.eval_expr(stmt.value, state)
            return [state]
        if isinstance(stmt, Return):
            # A return ends this path: nothing after it is reachable.
            self.exec_return(state, stmt)
            return []
        if isinstance(stmt, CallStmt):
            self.do_call(state, stmt.call)
            return [state]
        raise FragmentError(f"unhandled statement {stmt!r}", line=getattr(stmt, "line", None))

    def exec_decl(self, state: State, stmt: VarDecl) -> None:
        if isinstance(stmt.ty, TyArray):
            state.arrays[stmt.name] = 0
            state.array_len[stmt.name] = stmt.ty.length
            return
        if stmt.init is None:
            state.env[stmt.name] = state.fresh(stmt.name)
            return
        value = self.eval_expr(stmt.init, state)
        self.bind(state, stmt.name, value)

    def bind(self, state: State, name: str, value: LinExpr) -> None:
        symbol = state.fresh(name)
        state.premises.append(symbol.sub(value))
        state.premises.append(value.sub(symbol))
        state.env[name] = symbol

    def exec_assign(self, state: State, stmt: Assign) -> None:
        if isinstance(stmt.target, Var):
            value = self.eval_expr(stmt.value, state)
            self.bind(state, stmt.target.name, value)
            return
        idx = self.check_index(stmt.target, state, "write to")
        value = self.eval_expr(stmt.value, state)
        name = stmt.target.name
        state.arrays[name] += 1
        epoch = state.arrays[name]
        for key in [k for k in state.content if k[0] == name]:
            del state.content[key]
        state.content[(name, epoch, idx.canonical())] = value

    def exec_if(self, state: State, stmt: If) -> list[State]:
        out: list[State] = []
        for clause in self.to_dnf(stmt.cond, state):
            branch = state.copy()
            branch.premises.extend(clause)
            out.extend(self.exec_block([branch], stmt.then_body))
        for clause in self.to_dnf(stmt.cond, state, negate=True):
            branch = state.copy()
            branch.premises.extend(clause)
            if stmt.else_body is not None:
                out.extend(self.exec_block([branch], stmt.else_body))
            else:
                out.append(branch)
        return out

    def exec_while(self, state: State, stmt: While) -> list[State]:
        if not stmt.invariants:
            raise FragmentError(
                "every loop needs an invariant to be verified", line=stmt.line
            )
        if stmt.variant is None:
            raise FragmentError(
                "every loop needs a variant to be verified", line=stmt.line
            )
        self.counter += 1
        self.vcs.append(
            VC(
                id=f"{self.fn.name}#{self.counter}",
                kind="termination",
                line=stmt.line,
                goal=None,
                detail="the loop declares an invariant and a decreasing variant",
            )
        )
        written, arrays_written = written_names(stmt.body)
        # The loop head is a fresh iteration state: variables the body can
        # change get new symbols, so nothing about their entry value leaks in.
        head = state.copy()
        for name in sorted(written):
            if name in head.env:
                head.env[name] = head.fresh(name)
        for name in sorted(arrays_written):
            if name in head.arrays:
                head.arrays[name] += 1
                for key in [k for k in head.content if k[0] == name]:
                    del head.content[key]
        # 1. the invariant must hold on entry
        for inv in stmt.invariants:
            for atom in self.conjunct_atoms(inv, state, "invariant", allow_arrays=False):
                self.add(
                    "invariant-entry",
                    inv.line,
                    Goal("ge0", atom),
                    state.premises,
                    "loop invariant holds on entry",
                )
        # 2. assume the invariant at the head
        for inv in stmt.invariants:
            head.premises.extend(
                self.conjunct_atoms(inv, head, "invariant", allow_arrays=False)
            )
        variant_head = self.to_lin(stmt.variant, head, allow_arrays=False, where="a variant")
        self.add(
            "variant-nonneg",
            stmt.line,
            Goal("ge0", variant_head),
            head.premises,
            "the variant is non-negative at the head of every iteration",
        )
        body_clauses = self.to_dnf(stmt.cond, head)
        exit_clauses = self.to_dnf(stmt.cond, head, negate=True)
        # 3. the body preserves the invariant and decreases the variant
        for clause in body_clauses:
            body_state = head.copy()
            body_state.premises.extend(clause)
            for out_state in self.exec_block([body_state], stmt.body):
                for inv in stmt.invariants:
                    for atom in self.conjunct_atoms(
                        inv, out_state, "invariant", allow_arrays=False
                    ):
                        self.add(
                            "invariant-preserved",
                            inv.line,
                            Goal("ge0", atom),
                            out_state.premises,
                            "loop invariant is preserved by the body",
                        )
                variant_out = self.to_lin(
                    stmt.variant, out_state, allow_arrays=False, where="a variant"
                )
                self.add(
                    "variant-decrease",
                    stmt.line,
                    Goal("ge0", variant_head.sub(variant_out).sub(LinExpr.constant(1))),
                    out_state.premises,
                    "the variant strictly decreases on every iteration",
                )
        # 4. after the loop: invariant plus the negated condition
        exits: list[State] = []
        for clause in exit_clauses:
            exit_state = head.copy()
            exit_state.premises.extend(clause)
            exits.append(exit_state)
        return exits

    def exec_return(self, state: State, stmt: Return) -> None:
        if not self.fn.ensures:
            if stmt.value is not None:
                self.eval_expr(stmt.value, state)
            return
        value = None
        if stmt.value is not None:
            value = self.eval_expr(stmt.value, state)
        contract = {p.name: self.param_symbols[p.name] for p in self.fn.params}
        if value is not None:
            contract["result"] = value
        for clause in self.fn.ensures:
            for atom in self.conjunct_atoms_in(clause, contract):
                self.add(
                    "ensures",
                    stmt.line,
                    Goal("ge0", atom),
                    state.premises,
                    "postcondition holds at this return",
                )

    def conjunct_atoms_in(self, expr: Expr, env: dict[str, LinExpr]) -> list[LinExpr]:
        """Translate a contract expression using an explicit environment."""
        state = State([], dict(env), {}, {}, {}, {})
        clauses = self.to_dnf(expr, state)
        if not clauses:
            raise FragmentError("this contract is always false", line=expr.line)
        if len(clauses) > 1:
            raise FragmentError(
                "contracts must be conjunctions of comparisons", line=expr.line
            )
        return clauses[0]

    def do_call(self, state: State, call: Call) -> LinExpr | None:
        callee = self.program.function(call.name)
        if callee is None:
            raise FragmentError(f"unknown function '{call.name}'", line=call.line)
        arg_lins = [self.to_lin(a, state) for a in call.args]
        param_env = {p.name: lin for p, lin in zip(callee.params, arg_lins, strict=False)}
        for clause in callee.requires:
            for atom in self.conjunct_atoms_in(clause, param_env):
                self.add(
                    "requires",
                    call.line,
                    Goal("ge0", atom),
                    state.premises,
                    f"precondition of '{call.name}' at this call",
                )
        if callee.ret is None:
            return None
        symbol = state.fresh(f"result-of-{call.name}")
        post_env = dict(param_env)
        post_env["result"] = symbol
        for clause in callee.ensures:
            for atom in self.conjunct_atoms_in(clause, post_env):
                state.premises.append(atom)
        return symbol

    # -- entry point -----------------------------------------------------
    def run(self) -> list[VC]:
        state = State([], {}, {}, {}, {}, {})
        for param in self.fn.params:
            symbol = state.fresh(param.name)
            state.env[param.name] = symbol
            self.param_symbols[param.name] = symbol
        for clause in self.fn.requires:
            for atom in self.conjunct_atoms_in(clause, state.env):
                state.premises.append(atom)
        states = self.exec_block([state], self.fn.body)
        if self.fn.ret is None and self.fn.ensures:
            for final in states:
                for clause in self.fn.ensures:
                    for atom in self.conjunct_atoms_in(clause, dict(final.env)):
                        self.add(
                            "ensures",
                            self.fn.line,
                            Goal("ge0", atom),
                            final.premises,
                            "postcondition holds at the end of the function",
                        )
        return self.vcs


def generate(program: Program) -> list[VC]:
    """All claims for a program, static checks first."""
    vcs = static_claims(program)
    for fn in program.functions:
        vcs.extend(VCGen(program, fn).run())
    return vcs


def render_premises(premises: list[LinExpr]) -> list[str]:
    return [format_lin(atom) for atom in premises]
