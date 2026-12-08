"""Reject a candidate if the installed worker does not use the bundled 32M model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

def main():
    worker, manifest = map(Path, sys.argv[1:])
    expected = json.loads(manifest.read_text(encoding="utf-8"))
    if expected["source"] != "MovieLens 32M" or expected["viewers"] != 200948 or expected["ratings"] < 25000000:
        raise SystemExit(f"Unexpected MovieLens release manifest: {expected}")
    if not (worker.resolve().parent.parent / "MovieLens-32M-README.txt").is_file():
        raise SystemExit("MovieLens release license is missing")
    with tempfile.TemporaryDirectory(prefix="mise-release-smoke-") as home:
        result = subprocess.run([str(worker.resolve()), "--movielens-status"],
                                env={**os.environ, "CINEAI_HOME": home},
                                check=True, stdout=subprocess.PIPE, timeout=90)
        actual = json.loads(result.stdout)
    if any(actual.get(key) != value for key, value in expected.items()):
        raise SystemExit(f"Installed model mismatch: expected {expected}; loaded {actual}")
    if actual.get("precomputed_svd_dimensions", 0) <= 0:
        raise SystemExit("Installed worker did not load precomputed SVD factors")
    print(json.dumps(actual))

if __name__ == "__main__":
    main()
