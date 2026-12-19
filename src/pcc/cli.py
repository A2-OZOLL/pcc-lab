"""Command line interface: verify, check, run, compile, explain."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import __version__
from .certificate import program_hash
from .checker import check_certificate
from .codegen import compile_program
from .errors import PCCError, Trap
from .parser import parse_file
from .types import typecheck
from .vcgen import generate
from .verifier import verify_file
from .vm import DEFAULT_MAX_STEPS, run_code

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_INPUT = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pcc",
        description="A tiny proof-carrying code lab: language, compiler, verifier, checker.",
    )
    parser.add_argument("--version", action="version", version=f"pcc {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", help="prove every claim and write a certificate")
    p_verify.add_argument("file")
    p_verify.add_argument("-o", "--output", help="where to write the certificate")
    p_verify.add_argument("--json", action="store_true", help="machine-readable result")
    p_verify.set_defaults(func=cmd_verify)

    p_check = sub.add_parser("check", help="check a certificate without trusting the verifier")
    p_check.add_argument("file")
    p_check.add_argument("certificate")
    p_check.add_argument("--json", action="store_true")
    p_check.set_defaults(func=cmd_check)

    p_run = sub.add_parser("run", help="compile and run a program")
    p_run.add_argument("file")
    p_run.add_argument("--entry", help="function to run (default: main)")
    p_run.add_argument("--args", help="comma-separated integer arguments")
    p_run.add_argument("--no-checks", action="store_true", help="omit bounds and division checks")
    p_run.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    p_run.set_defaults(func=cmd_run)

    p_compile = sub.add_parser("compile", help="compile to toy bytecode (JSON)")
    p_compile.add_argument("file")
    p_compile.add_argument("-o", "--output")
    p_compile.add_argument("--no-checks", action="store_true")
    p_compile.set_defaults(func=cmd_compile)

    p_explain = sub.add_parser("explain", help="list every claim the verifier would make")
    p_explain.add_argument("file")
    p_explain.add_argument("--json", action="store_true")
    p_explain.set_defaults(func=cmd_explain)

    return parser


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return EXIT_INPUT


def cmd_verify(args: argparse.Namespace) -> int:
    start = time.perf_counter()
    try:
        result = verify_file(args.file, __version__)
    except OSError as exc:
        return _fail(f"cannot read {args.file}: {exc.strerror or exc}")
    except PCCError as exc:
        return _fail(exc.render())
    elapsed = (time.perf_counter() - start) * 1000
    if not result.ok:
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "claims": len(result.claims),
                        "failures": [
                            {"id": f.id, "kind": f.vc.kind, "line": f.vc.line,
                             "detail": f.vc.detail, "reason": f.reason}
                            for f in result.failures
                        ],
                    },
                    indent=2,
                )
            )
        else:
            print(
                f"verification failed: {len(result.failures)} of {len(result.claims)} "
                "claim(s) could not be proven"
            )
            for failure in result.failures:
                print(f"  {failure.render()}")
        return EXIT_FAILED
    assert result.certificate is not None
    output = Path(args.output) if args.output else Path(str(args.file) + ".cert.json")
    output.write_text(json.dumps(result.certificate, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "claims": len(result.claims),
                    "by_kind": result.by_kind(),
                    "certificate": str(output),
                    "sha256": program_hash(Path(args.file).read_text(encoding="utf-8")),
                    "milliseconds": round(elapsed, 2),
                },
                indent=2,
            )
        )
        return EXIT_OK
    print(
        f"verified {len(result.claims)} claims in {elapsed:.0f} ms; "
        f"certificate written to {output}"
    )
    for kind, count in result.by_kind().items():
        print(f"  {kind:<20} {count}")
    return EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    try:
        source = Path(args.file).read_text(encoding="utf-8")
        certificate = json.loads(Path(args.certificate).read_text(encoding="utf-8"))
    except OSError as exc:
        return _fail(f"cannot read input: {exc}")
    except json.JSONDecodeError as exc:
        return _fail(f"the certificate is not valid JSON: {exc}")
    report = check_certificate(source, certificate, args.file)
    if args.json:
        print(
            json.dumps(
                {"ok": report.ok, "checked": report.checked, "errors": report.errors},
                indent=2,
            )
        )
    else:
        print(report.render())
    return EXIT_OK if report.ok else EXIT_FAILED


def cmd_run(args: argparse.Namespace) -> int:
    try:
        program = parse_file(args.file)
        typecheck(program)
    except OSError as exc:
        return _fail(f"cannot read {args.file}: {exc.strerror or exc}")
    except PCCError as exc:
        return _fail(exc.render())
    code = compile_program(program, checks=not args.no_checks)
    argv = None
    if args.args:
        try:
            argv = [int(part) for part in args.args.split(",") if part.strip()]
        except ValueError:
            return _fail("--args takes a comma-separated list of integers")
    try:
        result = run_code(
            code,
            args=argv,
            entry=args.entry,
            checks=not args.no_checks,
            max_steps=args.max_steps,
        )
    except Trap as exc:
        print(f"trap: {exc.render()}", file=sys.stderr)
        return EXIT_FAILED
    print(f"returned {result.value} after {result.steps} steps")
    return EXIT_OK


def cmd_compile(args: argparse.Namespace) -> int:
    try:
        program = parse_file(args.file)
        typecheck(program)
    except OSError as exc:
        return _fail(f"cannot read {args.file}: {exc.strerror or exc}")
    except PCCError as exc:
        return _fail(exc.render())
    code = compile_program(program, checks=not args.no_checks)
    payload = json.dumps(code.to_json(), indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
        print(f"wrote {len(code.instructions)} instructions to {args.output}")
    else:
        print(payload, end="")
    return EXIT_OK


def cmd_explain(args: argparse.Namespace) -> int:
    try:
        program = parse_file(args.file)
        typecheck(program)
        claims = generate(program)
    except OSError as exc:
        return _fail(f"cannot read {args.file}: {exc.strerror or exc}")
    except PCCError as exc:
        return _fail(exc.render())
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "id": claim.id,
                        "kind": claim.kind,
                        "line": claim.line,
                        "goal": claim.goal.render() if claim.goal else None,
                        "premises": [atom.canonical() for atom in claim.premises],
                        "detail": claim.detail,
                    }
                    for claim in claims
                ],
                indent=2,
            )
        )
        return EXIT_OK
    print(f"{len(claims)} claim(s)")
    for claim in claims:
        if claim.goal is None:
            print(f"  {claim.id:<12} {claim.kind:<20} line {claim.line:<4} {claim.detail}")
            continue
        print(
            f"  {claim.id:<12} {claim.kind:<20} line {claim.line:<4} "
            f"{claim.goal.render()}  ({claim.detail})"
        )
        for atom in claim.premises:
            print(f"       assume {atom.canonical()} >= 0")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
