"""Build the bundled model and manifest from the pinned official MovieLens archive."""
import argparse
import hashlib
import json
import shutil
import ssl
import sys
import tempfile
import time
from urllib.request import urlopen

import certifi
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cineai.movielens_pack import _catalog_ids, build_pack

ARCHIVE_SHA256 = "e4a68655d7386b8f95f2f2424b2ff975dfdd15ffd59e0d864a14dca43e99d6ee"

def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

ARCHIVE_URL = "https://files.grouplens.org/datasets/movielens/ml-32m.zip"


def fetch_archive(destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    context = ssl.create_default_context(cafile=certifi.where())
    for attempt in range(3):
        temporary = None
        try:
            print(f"Downloading official MovieLens 32M archive (attempt {attempt + 1})", flush=True)
            with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".partial", delete=False) as out:
                temporary = Path(out.name)
                with urlopen(ARCHIVE_URL, context=context, timeout=90) as response:
                    shutil.copyfileobj(response, out, length=1024 * 1024)
            if sha256(temporary) != ARCHIVE_SHA256:
                raise ValueError("Downloaded MovieLens archive checksum mismatch")
            temporary.replace(destination)
            return
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--download", action="store_true", help="Download the pinned archive if it is missing")
    args = parser.parse_args()
    if args.download and not args.archive.is_file():
        fetch_archive(args.archive)
    if sha256(args.archive) != ARCHIVE_SHA256:
        raise SystemExit("MovieLens archive checksum mismatch")
    args.output.mkdir(parents=True, exist_ok=True)
    pack = args.output / "movielens-32m.npz"
    counts = build_pack(args.archive, pack, _catalog_ids())
    with ZipFile(args.archive) as source:
        license_name, = [name for name in source.namelist() if name.lower().endswith("/readme.txt")]
        (args.output / "MovieLens-32M-README.txt").write_bytes(source.read(license_name))
    manifest = {"source": "MovieLens 32M", "viewers": counts["profiles"],
                "ratings": counts["ratings"], "pack_sha256": sha256(pack)}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest))

if __name__ == "__main__":
    main()
