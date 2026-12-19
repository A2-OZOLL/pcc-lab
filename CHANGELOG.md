# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-19

First release.

- Language: `fn` with `requires`/`ensures` contracts, `int`, `bool`,
  `int[N]` arrays, `if`/`else`, `while` with `invariant` and `variant`,
  `assert`, `print`, `return`, calls between functions (recursion rejected).
- Verifier: symbolic execution with versioned variables, one claim per
  obligation, Farkas certificates found by Fourier-Motzkin elimination.
- Checker: independent module that regenerates claims from the source and
  verifies every proof with exact rational arithmetic. It does not import the
  verifier or the proof search.
- Compiler and toy stack machine with optional bounds and division checks.
- CLI: `verify`, `check`, `run`, `compile`, `explain`.
- Six examples that verify, seven that are rejected on purpose, 229 tests.
