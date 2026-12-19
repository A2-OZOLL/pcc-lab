"""Time verification and checking on the bundled examples.

Run from the repository root::

    python bench/verify_bench.py

It prints a markdown table. Nothing here is a comparison against other tools:
the numbers say how long this lab takes on its own examples, and nothing more.
"""

from __future__ import annotations

import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pcc.checker import check_certificate  # noqa: E402
from pcc.verifier import verify_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPEATS = 7


def timeit(call, repeats: int = REPEATS) -> tuple[float, float]:
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        call()
        samples.append((time.perf_counter() - start) * 1000.0)
    return min(samples), statistics.median(samples)


def main() -> int:
    rows = []
    for path in sorted((ROOT / "examples").glob("*.pcc")):
        source = path.read_text(encoding="utf-8")
        result = verify_source(source, path.name)
        if not result.ok:
            print(f"{path.name}: does not verify", file=sys.stderr)
            return 1
        certificate = result.certificate
        name = path.name
        verify_min, verify_med = timeit(
            lambda source=source, name=name: verify_source(source, name)
        )
        check_med, _ = timeit(
            lambda source=source, name=name, cert=certificate: check_certificate(
                source, cert, name
            )
        )
        rows.append(
            (
                path.name,
                len(source.splitlines()),
                len(result.claims),
                verify_min,
                verify_med,
                check_med,
            )
        )
    print(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
    print()
    print("| example | lines | claims | verify min (ms) | verify median (ms) | check median (ms) |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for name, lines, claims, vmin, vmed, cmed in rows:
        print(f"| {name} | {lines} | {claims} | {vmin:.2f} | {vmed:.2f} | {cmed:.2f} |")
    total = sum(r[2] for r in rows)
    print(f"| **total** | | {total} | | | |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
