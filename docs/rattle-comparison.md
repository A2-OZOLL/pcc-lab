# Rattle, and what this lab is not

[Rattle](https://github.com/anthropics/rattle) is Anthropic's research language,
published in December 2026 as a research preview. Its repository describes a
Rust-like, dependently typed language aimed at verifying general-purpose
programs from contracts down to the bytes a processor executes. The facts below
are taken from that repository on 19 December 2026:

- Contracts are written in **AnTT**, the dependent type theory and proof
  assistant that ships with the language.
- Formal semantics are defined on the compiler's intermediate representation,
  and each backend is proved to preserve those semantics. The frontend that
  turns source into that representation is trusted, and the repository says so
  plainly.
- It ships a **formal model of x86-64 processors and Linux processes**,
  executable in Lean; the model boots Linux and runs real applications.
- Demos include a verified compiler for a small expression language, a verified
  zlib, and a verified ray tracer.
- AnTT carries a large translated body of Lean mathematics, over 230,000
  theorems, checked by the same checker.
- The repository lists known holes in its own threat model, states that its
  proofs end at a model whose match with real hardware is tested rather than
  proved, and marks the project as a research preview that is not maintained and
  not accepting contributions.

None of that is what this repository does. Side by side:

| | Rattle | pcc-lab |
| --- | --- | --- |
| Language | Rust-like, dependently typed, generic, with a standard library | `int`, `bool`, fixed arrays, `if`, `while`, calls, contracts |
| What is proved | memory safety up to full functional correctness | memory safety, no division by zero, definite assignment, assertions, contracts, termination |
| Logic | dependent type theory (AnTT) | linear integer arithmetic |
| Where the proof ends | at the bytes, through a verified backend and a model of x86 and Linux | at the source; the compiler is trusted |
| Trusted base | the compiler frontend, the AnTT kernel, and the model's match with real hardware, as its threat model lists | parser, type checker, claim generator, about forty lines of arithmetic, the compiler |
| Proof checker | AnTT | `pcc/checker.py`, 154 lines |
| Arrays | a real theory | none: reads are opaque values, and array facts are rejected in invariants |
| Machine model | x86-64 and Linux, executable | unbounded integers, fixed arrays, no operating system |
| Speed | debug builds ten times faster than Rust is a stated goal, with under 100 ms from an edit to a binary | 1 to 16 ms to verify the examples in this repository |
| Maturity | research preview, roughly 19,000 stars and 221 open issues at the time of writing, explicitly not maintained | one author, one day old, no outside contributors |

## The other three tools in the README table

The README puts Rattle next to Dafny, Why3 and Frama-C. The facts there come
from each project's own documentation, read on 19 December 2026:

- **Dafny** describes itself as a verification-aware programming language with a
  static verifier, and it compiles to C#, Go, Python, Java and JavaScript. Its
  installation page says the Z3 executable ships with Dafny and is what
  verification needs, so a Dafny proof is a solver's answer, not a proof term a
  third party re-checks.
- **Why3** is a platform for deductive verification with its own language,
  WhyML, and it "relies on external theorem provers, both automated and
  interactive, to discharge verification conditions". It can extract OCaml, and
  it is used as an intermediate language for Rust, OCaml and Ada.
- **Frama-C**'s WP plugin proves ACSL contracts for all executions of a C
  program, by weakest-precondition calculus, and "relies on external automated
  provers and proof assistants" (it recommends Alt-Ergo, Coq, Z3 and CVC4, plus
  anything Why3 supports).

All three prove more than this lab, on real languages, with years of engineering
behind them. The axis where this lab differs is not capability but the shape of
the artifact: a certificate a reader can check by hand, and a checker with no
solver inside it.

## What this lab would need to become more like Rattle

Being specific is more useful than being modest:

1. **A logic with functional correctness.** Linear integer arithmetic cannot
   even state "this function returns the maximum of the array". Rattle's
   contracts are terms in a dependent type theory; that is a different order of
   engineering.
2. **A theory of arrays.** Without select and store, `a[i] = v; assert a[i] == v`
   is unprovable, which is why the examples here do not try.
3. **A verified or validating compiler.** Right now the certificate is about the
   source and the compiler is trusted. Translation validation, where the
   compiler emits a proof that its output refines its input, is the smallest
   honest step in that direction.
4. **A machine model with overflow, stack and heap.** The toy machine has
   unbounded integers and no memory hierarchy, so it cannot state the properties
   that matter most on real hardware.
5. **Automation for loop invariants.** Here the programmer writes them. A tool
   that infers them would make the language usable by people who are not already
   thinking in Hoare logic.

Each of those is a project in itself. Together they are Rattle.

## Why build the small one anyway

Because the certificate format is the part most people have never seen. A reader
of this repository can, in one sitting:

- read a program with a loop invariant;
- read the fourteen claims the verifier made about it;
- add up three inequalities by hand and see why an array index is in bounds;
- change one number in the certificate and watch a separate program reject it.

That is the idea of proof-carrying code, end to end, in about 3,400 lines of
Python. Rattle is the same idea at a scale where the arithmetic has been replaced
by dependent types, the toy machine by a model of x86 and Linux, and the toy
prover by a proof assistant. Both put a certificate in the artifact and a
checker outside the thing that produced it. The scale is not comparable, and
this repository never claims otherwise.
