# Walkthrough: from source to checked certificate

This is the whole pipeline on one small program, with the real output of every
command. It takes about a minute to follow.

## 1. The program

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

It fills the first `n` elements of a four-element array. The interesting
question is not what it computes; it is whether the write `a[i]` can ever be out
of bounds, and whether the loop can run forever.

## 2. Explain the claims without proving anything

```console
$ pcc explain examples/walkthrough.pcc
14 claim(s)
  program#type type                 line 1    the program parses and type checks
  fill#init    init                 line 2    every scalar in 'fill' is assigned before it is read
  main#init    init                 line 18   every scalar in 'main' is assigned before it is read
  fill#1       termination          line 8    the loop declares an invariant and a decreasing variant
  fill#2       invariant-entry      line 9    i@0 >= 0  (loop invariant holds on entry)
       assume n@0 >= 0
       assume -n@0 + 4 >= 0
       assume i@0 >= 0
       assume -i@0 >= 0
  fill#3       invariant-entry      line 9    -i@0 + n@0 >= 0  (loop invariant holds on entry)
  fill#4       variant-nonneg       line 8    -i@1 + n@0 >= 0  (the variant is non-negative at the head of every iteration)
  fill#5       bounds               line 12   i@1 >= 0  (write to a[4])
  fill#6       bounds               line 12   -i@1 + 3 >= 0  (write to a[4])
  fill#7       invariant-preserved  line 9    i@2 >= 0  (loop invariant is preserved by the body)
  fill#8       invariant-preserved  line 9    -i@2 + n@0 >= 0  (loop invariant is preserved by the body)
  fill#9       variant-decrease     line 8    -i@1 + i@2 - 1 >= 0  (the variant strictly decreases on every iteration)
  main#1       requires             line 19   4 >= 0  (precondition of 'fill' at this call)
  main#2       requires             line 19   0 >= 0  (precondition of 'fill' at this call)
```

(The output above is trimmed: each claim also lists every premise it may use.
`pcc explain --json` prints them all.)

Read the variable names as versions. `n@0` is the parameter as it arrived.
`i@0` is `i` after `var i: int = 0`. `i@1` is `i` at the head of the loop, and
`i@2` is `i` after one turn of the body. The versioning is what lets the same
program variable mean different values at different points, and it is why the
certificate for a loop is a statement about *every* iteration rather than one.

The two bounds claims are the whole safety question: `i@1 >= 0` and
`i@1 <= 3`. The second one comes from the precondition `n@0 <= 4` and the loop
condition `i@1 < n@0`, and `docs/certificates.md` adds those two up by hand to
show the contradiction that proves it.

## 3. Prove every claim and write the certificate

```console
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
```

The certificate is JSON. Its head:

```json
{
  "certificate_version": 1,
  "tool": {"name": "pcc", "version": "0.1.0"},
  "source": {
    "name": "examples/walkthrough.pcc",
    "sha256": "30f918d433d0aaf68f2ead6c4d64e5ac3ed1e195b61d16877e0d154bb5ce9f88"
  },
  "summary": {
    "claims": 14,
    "by_kind": {"bounds": 2, "init": 2, "invariant-entry": 2,
                "invariant-preserved": 2, "requires": 2, "termination": 1,
                "type": 1, "variant-decrease": 1, "variant-nonneg": 1},
    "logic": "linear integer arithmetic with Farkas certificates"
  },
  "claims": [ ... ]
}
```

## 4. Check the certificate without trusting the verifier

```console
$ pcc check examples/walkthrough.pcc examples/walkthrough.pcc.cert.json
certificate accepted: 14 claim(s) verified
```

The checker hashed the source, regenerated all fourteen claims, compared them
with the certificate, and re-checked every arithmetic proof with exact rational
arithmetic. It never ran the verifier.

Now break it on purpose. Change one byte of the program:

```console
$ printf '\n' >> examples/walkthrough.pcc
$ pcc check examples/walkthrough.pcc examples/walkthrough.pcc.cert.json
certificate rejected: 1 problem(s)
  the certificate is about a different program: certificate hash 30f918d433d0aaf6..., source hash 9dbf095d3a4b1ae7...
```

Restore the file and change one multiplier instead:

```console
$ pcc check examples/walkthrough.pcc examples/walkthrough.pcc.cert.json
certificate rejected: 1 problem(s)
  fill#6: the combination still contains variables: n@0
```

Both refusals are the point of the whole design.

## 5. Run the program

```console
$ pcc run examples/walkthrough.pcc
returned 4 after 71 steps
```

Because the certificate covers the array access, the compiled program can drop
the bounds check:

```console
$ pcc run examples/walkthrough.pcc --no-checks
returned 4 after 71 steps
```

Same answer, same number of steps, no checks. That is what the certificate buys
at the machine level, for this program. It does not buy it for a program that
was not verified: try `--no-checks` on `examples/invalid/out_of_bounds.pcc` and
the machine traps with a message saying the certificate said this could not
happen.

## What just happened

1. The parser turned the text into an AST; the type checker rejected nothing.
2. The claim generator walked the program with symbolic values and wrote down
   fourteen obligations.
3. The prover found a Farkas combination for each arithmetic obligation and
   refused to guess on the three that are structural.
4. The certificate recorded the hash, the claims and the proofs.
5. A different module, which does not import the prover, re-derived the claims
   and checked the arithmetic.

That is proof-carrying code in miniature. Rattle does this at a scale that
includes functional correctness and a model of the processor; this does it in a
size a person can read end to end.
