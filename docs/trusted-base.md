# The trusted base

A certificate is only as good as what you trust to check it. This page lists
every step, says whether it is trusted, and says what it would take to stop
trusting it. Nothing here is hidden in a footnote.

## At a glance

| Step | Module | Trusted? | What you are trusting |
| --- | --- | --- | --- |
| Python interpreter and `fractions` | the runtime | yes | that integer and rational arithmetic is exact |
| Lexer, parser | `lexer.py`, `parser.py` | yes | that the source text becomes the AST it says it does |
| Type checker and definite assignment | `types.py` | yes | that the program is well typed and every scalar is assigned before use |
| Claim generation | `vcgen.py` | yes | that the claims listed are the right obligations for the program |
| Proof search | `prover.py` | **no** | nothing: its output is checked |
| Claim checking | `checker.py`, `linear.py` | yes | this is the root of trust, and it is small |
| Compiler | `codegen.py` | yes, for the binary | that the bytecode you run is the program that was verified |
| Toy machine | `vm.py` | yes, for the run | the machine model below |

The proof search is the only stage whose output is checked rather than trusted.
That is the whole idea of proof-carrying code, and this lab implements it for
exactly one theory: linear integer arithmetic with Farkas certificates.

## The root of trust

`pcc check` trusts:

- **The hash.** A SHA-256 of the source text, compared byte for byte.
- **The parser and type checker.** If they accept a program that is not well
  typed, the claims are about the wrong program.
- **The claim generator.** The checker regenerates claims with the same code the
  verifier uses. If that generator misses an obligation, both sides miss it
  together. This is the largest trusted component and the most honest thing to
  say about the design: the checker does not re-derive *which* obligations a
  program has, only *that* each listed obligation is discharged.
- **The arithmetic in `check_combination`.** About thirty lines: non-negative
  multipliers, exact cancellation of every variable, a strictly negative
  constant. This is where a reader should look first.

What it does **not** trust:

- the proof search, the multipliers it produced, or the verifier's opinion that
  a program is safe;
- the summary block of the certificate, or its claim order;
- anything in the certificate that it can recompute from the source.

## The machine model

The toy machine in `vm.py` has:

- arbitrary-precision integers, so there is no overflow and no wrap-around;
- fixed-size arrays of integers, zero-initialised, with a bounds check that can
  be elided once the certificate covers it;
- division and remainder that truncate towards zero, trapping on a zero divisor
  unless the check is elided;
- no heap, no pointers, no stack overflow, no operating system, no concurrency,
  no input and no clock.

Every one of those is a modelling decision, not a theorem. A real machine has
all of them, and a certificate about this machine says nothing about that one.

## What a passing certificate guarantees

Given the assumptions above, for the exact source text that was hashed:

1. every array read and write has an index in `[0, length)`;
2. no division or remainder has a zero divisor;
3. every scalar is assigned before it is read;
4. every `assert` in the program holds;
5. every loop invariant holds on entry and is preserved by the body;
6. every loop variant is non-negative and strictly decreases, so every loop
   terminates;
7. every call satisfies the callee's precondition, and every return satisfies
   the caller's postcondition;
8. the call graph is acyclic, so the whole program terminates.

## What it does not guarantee

1. **Functional correctness.** The program computes the right answer? Not
   claimed, not checked.
2. **That the compiled program matches the source.** The compiler is trusted.
   Differential tests compare compiled runs against expected values, which is
   testing, not proof.
3. **Anything about a real processor or operating system.**
4. **Anything about array contents.** The logic has no theory of arrays.
5. **That every true claim is provable.** Farkas reasoning over the rationals is
   incomplete for the integers. The verifier says "unproven" rather than
   guessing, and an unproven claim never becomes a certificate.
6. **That the checker is bug-free.** It is small enough to read, which is the
   only honest defence available here.

## Why this is written down

Because a verification tool that is vague about its trusted base is worse than
no tool: it invites people to believe more than it proves. Rattle publishes a
threat model that lists its own known holes and states that the match between
its machine model and real hardware is tested rather than proved. That is the
standard this page is trying to meet at a much smaller scale.
