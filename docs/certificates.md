# Certificates

A certificate is a JSON document. It says: this source file, this hash, these
claims, and for each claim a proof that a checker can verify without trusting
whoever produced it.

## Shape

```json
{
  "certificate_version": 1,
  "tool": {"name": "pcc", "version": "0.1.0"},
  "source": {"name": "examples/walkthrough.pcc", "sha256": "30f918d4..."},
  "summary": {"claims": 14, "by_kind": {"bounds": 2}, "logic": "..."},
  "claims": [ ... ]
}
```

Every claim has an `id`, a `kind`, the source `line` it came from, a `detail`
sentence for humans, a `goal`, the `premises` it may use, and a `proof`.

- A **replay** claim (`type`, `init`, `termination`) records that the
  corresponding check was performed and passed. The checker replays that check
  itself and compares the verdict, so a certificate cannot simply assert that a
  program type checks.
- A **Farkas** claim carries the arithmetic proof: a list of
  `{"atom": index, "mult": "a/b"}` terms.

## The Farkas rule

A claim is a goal `G` that must hold given premises `P1 ... Pn`. Each premise
and the goal is a linear inequality over the versioned variables of the program.
A goal is either `e >= 0` or `e != 0`.

The proof works by refuting the negation:

- the negation of `e >= 0` is `e <= -1`, which is the atom `-e - 1 >= 0`;
- the negation of `e != 0` is `e == 0`, which is the two atoms `e >= 0` and
  `-e >= 0`.

So a claim with `n` premises and a `>=` goal has `n + 1` atoms; with a `!=` goal
it has `n + 2`. A proof is a list of non-negative rational multipliers, one per
atom, such that:

1. at least one multiplier is positive;
2. the coefficients of every variable cancel exactly to zero;
3. the constant term is strictly negative.

Why that is a contradiction: each atom's value is at least zero by assumption,
so a non-negative combination of them is at least zero. But conditions 2 and 3
say the same combination is a negative constant. Therefore the premises and the
negation of the goal cannot both hold, so the goal holds.

This is sound over the integers because the encoding of the negated goal is
exact over the integers. It is not complete: a goal that needs integer reasoning
beyond the rational relaxation (for example `2x >= 1` implies `x >= 1`) is
reported as unproven. An unproven claim never becomes a certificate.

### A real claim, checked by hand

From `examples/walkthrough.pcc`, claim `fill#6`, the second bounds obligation
for `a[i] = i * 2` where `a` has length 4:

```json
{
  "id": "fill#6",
  "kind": "bounds",
  "line": 12,
  "detail": "write to a[4]",
  "goal": {"kind": "ge0", "expr": "-i@1 + 3"},
  "premises": [
    "n@0", "-n@0 + 4", "i@0", "-i@0",
    "i@1", "-i@1 + n@0", "-i@1 + n@0 - 1"
  ],
  "proof": {"rule": "farkas", "terms": [
    {"atom": 1, "mult": "1"},
    {"atom": 6, "mult": "1"},
    {"atom": 7, "mult": "1"}
  ]}
}
```

The goal is `i@1 <= 3`. Atom 1 is the precondition `n@0 <= 4`. Atom 6 is the
loop condition `i@1 < n@0`, that is `i@1 <= n@0 - 1`. Atom 7 is the negation of
the goal: `i@1 >= 4`, that is `i@1 - 4 >= 0`. Adding the three with multiplier 1:

```
(-n@0 + 4) + (-i@1 + n@0 - 1) + (i@1 - 4) = -1
```

The variables cancel and the constant is `-1 < 0`. Contradiction. So the index
is at most 3 and the write is in bounds. A reader can check that with a pencil;
so can the checker, in about forty lines.

## What the checker does

`pcc check source.pcc certificate.json`:

1. Rejects a malformed certificate before reading anything else: wrong version,
   missing hash, duplicate claim ids, unknown proof rule, malformed terms.
2. Hashes the source and compares it with `source.sha256`. A certificate is
   about exactly one program text.
3. Parses and type checks the source. If that fails, the certificate cannot be
   about a valid program.
4. Regenerates every claim from the source, in the same order, with the same
   generator the verifier uses.
5. Compares the claim set exactly: a missing claim is an error, and so is a
   claim the program does not need.
6. For every claim, compares kind, goal and premises with its own regeneration,
   then verifies the proof: replay claims must record a pass, and Farkas claims
   must satisfy the three conditions above, computed with `fractions.Fraction`.

It never runs the verifier's proof search, and `pcc/checker.py` does not import
`pcc/prover.py` or `pcc/verifier.py`. There is a test that reads the module's
source and fails if that ever changes.

## What a passing certificate means

That, for this exact source text, every claim listed above holds, under the
assumptions in `docs/trusted-base.md`. It does not mean the program is correct,
and it does not mean the binary you run is the program that was verified. Those
are separate questions, and this lab answers only the first.

## Tampering

Every part of a certificate is load-bearing:

- change one multiplier and the combination no longer cancels or no longer goes
  negative;
- change a premise or a goal and the string comparison with the regenerated
  claim fails;
- drop a claim and the claim set does not match;
- add a claim and the program does not need it;
- change the source by one byte and the hash no longer matches.

`tests/test_checker.py` has a test for each of those.
