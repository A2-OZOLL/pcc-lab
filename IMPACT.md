# Impact, stated honestly

This file exists because a project page that is wrong about itself is worse than
no page. Everything below was measured on 19 December 2026, the day of the first
release.

## What this is

A teaching and comparison artifact: a tiny language, a compiler to a toy
bytecode, a verifier that emits machine-checkable certificates, and a checker
that verifies them without trusting the verifier. It is the readable version of
an idea that Rattle implements at research scale.

## Numbers

| Measure | Value |
| --- | --- |
| Version | 0.1.0, first release |
| Tests | 229, all passing |
| Coverage of `src/pcc` | 92%, measured with `python -m pytest --cov=pcc --cov-report=term-missing` |
| Source lines (package) | about 3,400 |
| Test lines | about 1,300 |
| Examples that verify | 6, producing 92 claims in total |
| Examples rejected on purpose | 7, one per restriction the verifier enforces |
| Dependencies | none outside the Python standard library |
| Supported Python | 3.10 to 3.14 |
| Verification time on the examples | 1 to 16 ms per program |

## Zeros

- **0 stars, 0 forks, 0 watchers** at the time of writing.
- **0 outside contributors.** Every line was written by the maintainer.
- **0 dependents.** Nothing imports this package.
- **0 citations**, no published paper, no course using it.

Those zeros are the true state and they are not going to be edited out later.

## What has not been reviewed

No outside person has reviewed the verifier, the checker, the prover or the
language semantics. The trusted base is small and documented, which makes review
possible, not done. Until someone other than the author has read
`pcc/checker.py` line by line, treat the checker's correctness as a claim and not
as a fact.

## What would make this useful

1. An outside reader finding a claim that the checker accepts but that is false.
   That is the only failure mode that matters, and it is worth an issue with the
   program and the certificate attached.
2. A course or a workshop using the walkthrough as a two-hour exercise.
3. A second, independent claim generator, which would shrink the largest trusted
   component to the checker alone.

## What this is not

It is not a competitor to Rattle, not a verification tool for real programs, and
not a claim that formal methods are easy. `docs/trusted-base.md` lists exactly
what a passing certificate does and does not guarantee, and the README's "What
it does not prove" section is a contract with the reader.
