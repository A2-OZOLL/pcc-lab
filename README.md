# pcc-lab

**Proof-carrying code in miniature: a tiny language, a verifier that writes every claim down as a JSON certificate, and a checker small enough to read in one sitting that verifies the certificate without trusting the verifier.**

[![tests](https://github.com/simomistralii/pcc-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/simomistralii/pcc-lab/actions/workflows/ci.yml)
[![pypi](https://img.shields.io/pypi/v/pcc-lab)](https://pypi.org/project/pcc-lab/)
[![python](https://img.shields.io/pypi/pyversions/pcc-lab)](https://pypi.org/project/pcc-lab/)
[![licence](https://img.shields.io/pypi/l/pcc-lab)](LICENSE)
[![coverage](https://img.shields.io/badge/coverage-92%25-brightgreen)](IMPACT.md#numbers)

![pcc verify, then a tampered certificate rejected by the checker](docs/demo.gif)

## Try it

```console
$ pip install pcc-lab
$ pcc verify examples/walkthrough.pcc
verified 14 claims in 6 ms; certificate written to examples/walkthrough.pcc.cert.json
  bounds               2
  init                 2
  invariant-entry      2
  invariant-preserved  2
  requires             2
  termination          1
  type                 1
  variant-decrease     1
  variant-nonneg       1
$ pcc check examples/walkthrough.pcc examples/walkthrough.pcc.cert.json
certificate accepted: 14 claim(s) verified
```

Change one number in the certificate and the checker refuses it, because it re-derives every claim from the source and re-checks every proof itself:

```console
$ bash examples/tamper.sh examples/walkthrough.pcc
verified walkthrough.pcc, certificate written
tampered with fill#2: one multiplier 1 -> 2
certificate rejected: 1 problem(s)
  fill#2: the combination still contains variables: i@0
```

## The program behind that output

`examples/walkthrough.pcc`:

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

Fourteen claims come out of twenty lines. The two that matter for safety are `i@1 >= 0` and `i@1 <= 3`, the bounds of `a[i]`. The second one is proved by adding up three inequalities; `docs/certificates.md` does that sum by hand, and the checker does it with exact fractions. Read the versioned names as: `n@0` is the parameter as it arrived, `i@1` is `i` at the head of the loop, `i@2` is `i` after one turn of the body.

## What it proves

Every claim in a certificate is one of these:

- **bounds**: every array read and write has an index proven to be in `[0, length)`.
- **divzero**: every divisor is proven non-zero.
- **init**: every scalar is assigned before it is read (checked by replay).
- **type**: the program parses and type checks (checked by replay).
- **assert**: every `assert` the program contains.
- **invariant-entry**, **invariant-preserved**: the loop invariant holds on entry and is preserved by the body.
- **variant-nonneg**, **variant-decrease**: the loop variant is non-negative and strictly decreases, so the loop terminates.
- **requires**, **ensures**: every call satisfies the callee's precondition, and every return satisfies the caller's postcondition.
- **termination**: every loop declares an invariant and a variant, and the call graph is acyclic, so the whole program terminates.

## What it does not prove

This is the important section.

- **Not functional correctness.** Nothing here proves that `fill` returns the number you meant. A certificate says the program is memory safe, does not divide by zero, and terminates. It says nothing about whether the answer is right.
- **No theory of arrays.** Reading `a[i]` yields an opaque value. Facts about array contents cannot be proven, and array reads are rejected outright inside invariants and variants.
- **No integer division in the logic.** `a / b` is checked for `b != 0`, but the quotient is treated as an unknown value. `%` likewise.
- **Linear arithmetic only.** Multiplying two variables leaves the fragment and the verifier says so instead of guessing.
- **The compiler is trusted.** The certificate is about the source program. The compiler from source to bytecode is not verified, so a bug there would not be caught.
- **No model of a real machine.** The toy machine has unbounded integers and fixed-size arrays. There is no overflow, no stack, no heap, no operating system.
- **The verifier is not complete.** Some true claims cannot be proven by Farkas reasoning over the rationals. The verifier then reports the claim as unproven. It never reports a false claim as proven.

`docs/trusted-base.md` lists every step, whether it is trusted, and what it would take to stop trusting it.

## How it compares

Four tools that do this for real, and this one. Every claim in the table is taken from the tool's own documentation, linked underneath; where a comparison would be unfair, it is not scored.

| | What it is | What it proves | How a proof is checked | Trusted base includes |
| --- | --- | --- | --- | --- |
| [Rattle](https://github.com/anthropics/rattle) | Rust-like dependently typed language, published December 2026 as a research preview | memory safety up to functional correctness, down to x86-64 Linux executables | AnTT, its own dependent type theory and proof assistant | the compiler frontend, the AnTT kernel, and the match between its x86/Linux model and real hardware |
| [Dafny](https://dafny.org/) | verification-aware programming language, compiles to C#, Go, Python, Java and JavaScript | functional correctness against specifications | an SMT solver; the Z3 executable ships with Dafny | the verifier, the SMT solver, and the translation into it |
| [Why3](https://www.why3.org/) | platform for deductive verification, with its own language WhyML | functional correctness; extracts correct-by-construction OCaml | external automated and interactive theorem provers | those external provers |
| [Frama-C](https://frama-c.com/fc-plugins/wp.html) (WP plugin) | analysis platform for C | that ACSL contracts hold for all executions of the C code | weakest-precondition conditions discharged by external provers and proof assistants (Alt-Ergo, Coq, Z3, CVC4, anything Why3 supports) | the provers, and the model of C |
| **pcc-lab** | a teaching language in about 3,400 lines of Python | safety and termination, not functional correctness | Farkas certificates re-checked by a 154-line checker with exact fractions | the parser, the type checker, the claim generator, the compiler, and the toy machine |

Every tool in that table proves more than this one, and each has been used on real programs. The one axis where this lab is different is that the artifact carries a proof a third party can re-check with no solver in the loop, and the checker fits on a screen. That is a teaching property, not a research result. None of those tools is trying to be small, and this one is not trying to be useful on real code.

Sources, read on 19 December 2026: the [Rattle repository](https://github.com/anthropics/rattle) (its README and threat model), [dafny.org](https://dafny.org/) and the [Dafny installation page](https://dafny.org/dafny/Installation) (the bundled Z3), [why3.org](https://www.why3.org/) (external provers, OCaml extraction), and the [Frama-C WP plugin page](https://frama-c.com/fc-plugins/wp.html). `docs/rattle-comparison.md` has the longer Rattle comparison, including what this lab would need to become more like it.

## The worked example

`docs/walkthrough.md` takes `examples/walkthrough.pcc` from source to certificate to checked result, with the real output of every command and a hand-checked proof for one claim. It is the fastest way to see what a certificate actually is. `docs/language.md` is the grammar and the restrictions; `docs/certificates.md` is the format and the Farkas rule.

## Repository layout

```
src/pcc/          the language, the verifier, the checker, the compiler, the machine
examples/         programs that verify, and programs rejected on purpose
tests/            229 tests: parsers, provers, checkers, the machine, the CLI
docs/             language, certificates, trusted base, walkthrough, comparison, demo.gif
bench/            verification timings, and the script that renders the demo
```

## Status

This is a teaching and comparison artifact, not production software. It is young: one author, no outside contributors yet, no users beyond the examples in this repository. `IMPACT.md` records the numbers honestly, including the ones that are zero. The coverage badge is the number measured by `pytest --cov` at the last release; `IMPACT.md` says how to reproduce it.

Requires Python 3.10 or newer. No dependencies outside the standard library.

## Licence

MIT. See `LICENSE`.
