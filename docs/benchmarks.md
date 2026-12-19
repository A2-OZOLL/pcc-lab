# Benchmarks

These numbers say one thing: how long this lab takes to verify and check its own
examples. They are not a comparison against any other tool, and they are not a
measure of how well the verifier scales.

Generated on 19 December 2026 with `python bench/verify_bench.py`:

```
Python 3.10.12 on Linux x86_64

| example | lines | claims | verify min (ms) | verify median (ms) | check median (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| clamp.pcc | 20 | 12 | 2.10 | 2.24 | 1.36 |
| divsafe.pcc | 22 | 9 | 1.17 | 1.19 | 0.82 |
| gcd.pcc | 26 | 24 | 15.09 | 15.34 | 3.36 |
| maxarray.pcc | 19 | 20 | 11.63 | 11.76 | 2.37 |
| sum.pcc | 17 | 13 | 6.37 | 6.52 | 1.51 |
| walkthrough.pcc | 20 | 14 | 5.10 | 5.13 | 1.55 |
| **total** | | 92 | | | |
```

Reading it honestly:

- The checker is consistently faster than the verifier, which is expected: it
  does no proof search. It re-derives the claims and checks the arithmetic.
- `gcd.pcc` is the slowest because it is the only example with a loop whose
  condition is a disequality (`x != y`), which splits every path in two and
  doubles the number of claims.
- The cost grows quickly with the number of premises, because Fourier-Motzkin
  elimination is worst-case exponential. The proof search gives up at 1,500
  atoms and reports the claim as unproven rather than running away.
- These are six programs of twenty lines. Nothing here says what happens on a
  thousand-line program, and no claim is made about that.

Reproduce with:

```console
$ python bench/verify_bench.py
```
