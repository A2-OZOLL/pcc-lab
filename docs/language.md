# The language

A program is a list of functions. There are no globals, no pointers, no
recursion and no user-defined types.

```
program     := function+
function    := 'fn' NAME '(' params? ')' ('->' type)? clause* block
params      := param (',' param)*
param       := NAME ':' type
type        := 'int' | 'bool' | 'int' '[' INT ']'
clause      := 'requires' expr | 'ensures' expr
block       := '{' statement* '}'
statement   := 'var' NAME ':' type ('=' expr)? ';'
             | lvalue '=' expr ';'
             | 'if' '(' expr ')' block ('else' block)?
             | 'while' '(' expr ')' loopclause* block
             | 'assert' expr ';'
             | 'print' expr ';'
             | 'return' expr? ';'
             | NAME '(' args? ')' ';'
loopclause  := 'invariant' expr | 'variant' expr
lvalue      := NAME | NAME '[' expr ']'
```

Expressions, from loosest to tightest: `||`, `&&`, `!`, comparisons
(`< <= > >= == !=`, not chainable), `+ -`, `* / %`, unary `-`, then literals,
variables, `a[i]` and `f(x)`. Parentheses group. `//` starts a comment.

## Values and semantics

- `int` is an arbitrary-precision integer. There is no overflow, because the
  machine model has none. A real machine would need an overflow claim at every
  arithmetic operation; this lab deliberately does not model that.
- `bool` is `true` or `false`. There is no implicit conversion between `bool`
  and `int`, and no truthiness.
- `int[N]` is a fixed-size array of integers, allocated when the declaration is
  executed and **initialised to zero**. Array lengths are literal constants, so
  every array's length is known at compile time.
- Division and remainder truncate towards zero, as in C: `-7 / 2` is `-3` and
  `-7 % 2` is `-1`. Division by zero is a runtime trap unless the program's
  certificate covers it, in which case the check can be elided.
- Arguments are passed by value. A function cannot see or change its caller's
  variables; there are no globals, so a call has no effects other than its
  return value and its `print` output.
- `&&` and `||` short-circuit.

## Functions and contracts

```
fn clamp(x: int, lo: int, hi: int) -> int
  requires lo <= hi
  ensures result >= lo
  ensures result <= hi
{
  if (x < lo) { return lo; }
  if (x > hi) { return hi; }
  return x;
}
```

- `requires` is assumed inside the function and must be proven at every call
  site.
- `ensures` must be proven at every `return`, and is assumed after a call.
- Inside `ensures`, `result` is the returned value and a parameter name means
  the value the parameter had **on entry**. Reassigning a parameter inside the
  body does not change what the contract talks about.
- A `requires` or `ensures` may only mention parameters (and `result`), never
  locals.
- Contracts must be conjunctions of comparisons. `requires a > 0 && b > 0` is
  fine; `requires a > 0 || b > 0` is rejected by the verifier, because the
  logic has no disjunction in assumptions.

Recursion is rejected by the type checker with the cycle printed. That is what
makes the termination argument compositional: an acyclic call graph plus a
decreasing variant for every loop means every call returns.

## Loops

```
while (i < n)
  invariant 0 <= i && i <= n
  variant n - i
{
  ...
}
```

- Every loop needs at least one `invariant` and exactly one `variant` to be
  verified. A loop without them still compiles and runs; it just cannot be
  certified.
- The invariant is a conjunction of comparisons. It is assumed at the head of
  the loop and after the loop (together with the negated condition), and it must
  be re-established by every path through the body.
- The variant is an integer expression. It must be non-negative at the head of
  every iteration, and it must strictly decrease on every path through the body.
  Together with well-foundedness of the non-negative integers, that proves the
  loop terminates.
- Variables the body can write get a fresh symbolic value at the loop head, so
  nothing about their entry value leaks into the iteration state. That is what
  makes `i` in the example above range over all values the loop can reach,
  instead of being pinned to its initial value.
- Invariants and variants may not read array elements. The logic has no theory
  of arrays, so a fact like `a[i] == 0` cannot be carried around the loop.

## What the type checker rejects

- unknown variables, functions and duplicate declarations;
- any type mismatch, including `bool` where `int` is expected and vice versa;
- `if`/`while` conditions that are not `bool`;
- a value-returning function with a path that does not return;
- a scalar read before it is assigned on every path that reaches the read;
- a call with the wrong number or types of arguments;
- recursion, direct or mutual;
- `main` missing, or `main` with parameters.

## What the verifier rejects

Beyond type errors, the verifier refuses a program it cannot reason about,
rather than guessing. These are errors, not failed claims:

- a loop without an invariant or without a variant;
- a disjunctive invariant, contract or assert;
- an array read in an invariant or variant;
- a function call in a condition, invariant or variant;
- multiplication of two variables, or a non-constant divisor inside a formula;
- a condition that splits into more than 64 paths.

Each of these comes with a line number and a sentence saying which restriction
was hit.
