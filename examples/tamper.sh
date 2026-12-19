#!/usr/bin/env bash
# Verify a program, flip one multiplier in its certificate, and watch the
# checker reject it. This is the shortest demonstration of why the certificate
# is worth anything: the checker does not take the verifier's word for it.
#
#   bash examples/tamper.sh examples/walkthrough.pcc
set -eu

src=${1:-examples/walkthrough.pcc}
cert="${src}.cert.json"

pcc verify "$src" -o "$cert" > /dev/null
echo "verified $(basename "$src"), certificate written"

python3 - "$cert" <<'PY'
import json
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as handle:
    cert = json.load(handle)
claim = next(c for c in cert["claims"] if c["proof"]["rule"] == "farkas")
before = claim["proof"]["terms"][0]["mult"]
claim["proof"]["terms"][0]["mult"] = "2"
with open(path, "w", encoding="utf-8") as handle:
    json.dump(cert, handle, indent=2)
print(f"tampered with {claim['id']}: one multiplier {before} -> 2")
PY

pcc check "$src" "$cert" || true
