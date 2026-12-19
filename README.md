# pcc-lab

A tiny proof-carrying code lab: a small imperative language, a compiler to a
toy bytecode, and a verifier that emits a machine-checkable certificate for
every claim it makes. A separate, small checker verifies those certificates
without trusting the verifier.

It is not a competitor to a research language. It is the readable version of
the idea: small enough to read in an afternoon, and honest about what it trusts.

```console
$ pip install pcc-lab
$ pcc verify examples/sum.pcc
verified 13 claims in 7 ms; certificate written to examples/sum.pcc.cert.json
  bounds               4
  init                 1
  invariant-entry      2
  invariant-preserved  2
  termination          1
  type                 1
  variant-decrease     1
  variant-nonneg       1
$ pcc check examples/sum.pcc examples/sum.pcc.cert.json
certificate accepted: 13 claim(s) verified
$ pcc run examples/sum.pcc
10
returned 10 after 100 steps
```

## What it is

A program in this language looks like this (`examples/walkthrough.pcc`):

```
fn fill(n: int) -> int
  requires n >= 0
  requires n <= 4
{
  var a: int[4];
  var i: int = 0;
  while (i < n)
    invariant 0 <= i && i <= n
    variant n - i
  {
    a[i] = i * 2;
    i = i + 1;
  }
  return i;
}

fn main() -> int {
  return fill(4);
}
```

`pcc verify` proves every claim the verifier makes about that program and writes
a JSON certificate: the hash of the source, one entry per claim, and for each
arithmetic claim a Farkas combination that a checker can verify by exact
rational arithmetic. `pcc check` re-derives the claims from the source, compares
them with the certificate, and re-checks every proof itself. It does not import
the verifier or the proof search.

The pipeline is four small pieces:

| Stage | Module | What it does |
| --- | --- | --- |
| Parse and type check | `pcc/parser.py`, `pcc/types.py` | recursive descent, types, definite assignment, acyclic call graph |
| Generate claims | `pcc/vcgen.py` | symbolic execution with versioned variables, one claim per obligation |
| Prove | `pcc/prover.py` | Fourier-Motzkin elimination with provenance, yielding a Farkas certificate |
| Check | `pcc/checker.py` | regenerates the claims, verifies every proof with exact fractions |

And two more for running programs: `pcc/codegen.py` compiles to a toy stack
bytecode, `pcc/vm.py` executes it with optional bounds and division checks.

## What it proves

Every claim in a certificate is one of these:

- **bounds**: every array read and write has an index proven to be in `[0, length)`.
- **divzero**: every divisor is proven non-zero.
- **init**: every scalar is assigned before it is read (checked by replay).
- **type**: the program parses and type checks (checked by replay).
- **assert**: every `assert` the program contains.
- **invariant-entry**, **invariant-preserved**: the loop invariant holds on
  entry and is preserved by the body.
- **variant-nonneg**, **variant-decrease**: the loop variant is non-negative and
  strictly decreases, so the loop terminates.
- **requires**, **ensures**: every call satisfies the callee's precondition, and
  every return satisfies the caller's postcondition.
- **termination**: every loop declares an invariant and a variant, and the call
  graph is acyclic, so the whole program terminates.

## What it does not prove

This is the important section.

- **Not functional correctness.** Nothing here proves that `fill` returns the
  number you meant. A certificate says the program is memory safe, does not
  divide by zero, and terminates. It says nothing about whether the answer is
  right. Rattle proves functional correctness; this does not.
- **No theory of arrays.** Reading `a[i]` yields an opaque value. Facts about
  array contents cannot be proven, and array reads are rejected outright inside
  invariants and variants.
- **No integer division in the logic.** `a / b` is checked for `b != 0`, but the
  quotient is treated as an unknown value. `%` likewise.
- **Linear arithmetic only.** Multiplying two variables leaves the fragment and
  the verifier says so instead of guessing.
- **The compiler is trusted.** The certificate is about the source program. The
  compiler from source to bytecode is not verified, so a bug there would not be
  caught. `docs/trusted-base.md` states this and every other assumption.
- **No model of a real machine.** The toy machine has unbounded integers and
  fixed-size arrays. There is no overflow, no stack, no heap, no operating
  system. A real compiler on real hardware would need all of that.
- **The verifier is not complete.** Some true claims cannot be proven by
  Farkas reasoning over the rationals (for example `2x >= 1` implies `x >= 1`
  only over the integers). The verifier then reports the claim as unproven. It
  never reports a false claim as proven.

## How it compares to Rattle

Anthropic's [Rattle](https://github.com/anthropics/rattle) is the real thing: a
Rust-like dependently typed language, published in December 2026 as a research
preview, with a verified compiler from its MIR to x86-64 Linux executables, a
formal model of x86 processors and Linux processes, its own proof assistant
(AnTT), a verified zlib, a verified ray tracer and over 230,000 translated Lean
theorems.

This lab does none of that. It proves safety and termination properties of a
source program in linear integer arithmetic, its compiler is trusted rather than
verified, and it has no model of a real machine. What it does have is a
certificate a person can read, a checker a person can read, and a written
statement of exactly what is trusted at each step.

If you want the research artifact, use Rattle. If you want to see the
certificate idea work end to end in a few thousand lines of Python, use this.
`docs/rattle-comparison.md` has the side-by-side table.

## The worked example

`docs/walkthrough.md` takes `examples/walkthrough.pcc` from source to
certificate to checked result, with the real output of every command and a
hand-checked proof for one claim. It is the fastest way to see what a
certificate actually is.

## Repository layout

```
src/pcc/          the language, the verifier, the checker, the compiler, the machine
examples/         programs that verify, and programs that are rejected on purpose
tests/            229 tests: parsers, provers, checkers, the machine, the CLI
docs/             language, certificates, trusted base, walkthrough, Rattle comparison
bench/            verification and checking timings on the examples
```

## Status

This is a teaching and comparison artifact, not production software. It is
young: one author, no outside contributors yet, no users beyond the examples in
this repository. `IMPACT.md` records the numbers honestly, including the ones
that are zero.

Requires Python 3.10 or newer. No dependencies outside the standard library.

## Licence

MIT. See `LICENSE`.
