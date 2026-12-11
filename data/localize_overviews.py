"""Audit the local catalog and build Russian plot summaries keyed by TMDB ID."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import gzip
import hashlib
import json
import re
from pathlib import Path


DATA = Path(__file__).resolve().parent
CATALOGS = ("catalog.json.gz", "russian-catalog.json.gz", "popular-catalog.json.gz")
EMPTY_TEXT = {"", "-", "n/a", "no overview", "no overview found", "no overview available"}


def has_russian_prose(text):
    russian = len(re.findall(r"[а-яё]", text, re.IGNORECASE))
    latin = len(re.findall(r"[a-z]", text, re.IGNORECASE))
    return russian >= 8 and russian >= .45 * latin


def load_catalog():
    movies = {}
    for name in CATALOGS:
        with gzip.open(DATA / name, "rt", encoding="utf-8") as file:
            for movie in json.load(file):
                movies.setdefault(movie["id"], movie)
    return movies


def translate(texts, model_dir):
    import ctranslate2
    import sentencepiece

    translator = ctranslate2.Translator(str(model_dir), device="cpu", compute_type="int8",
                                        intra_threads=4, inter_threads=2)
    source = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "source.spm"))
    target = sentencepiece.SentencePieceProcessor(model_file=str(model_dir / "target.spm"))
    for offset in range(0, len(texts), 32):
        sentences = [re.split(r"(?<=[.!?…])\s+(?=[\"'“‘A-ZА-ЯЁ0-9])", text)
                     for text in texts[offset:offset+32]]
        batch = [source.encode(sentence, out_type=str) + ["</s>"]
                 for overview in sentences for sentence in overview]
        if any(len(tokens) > 500 for tokens in batch):
            raise ValueError(f"Long source in batch {offset}; split and review it before translating.")
        results = translator.translate_batch(batch, batch_type="examples", max_batch_size=24,
                                             beam_size=3, max_decoding_length=260, no_repeat_ngram_size=4)
        decoded = iter(target.decode(row.hypotheses[0]).strip() for row in results)
        for overview in sentences:
            yield " ".join(next(decoded) for _ in overview).strip()
        print(f"Translated {min(offset+32, len(texts))}/{len(texts)}", flush=True)


def build(model_dir, output, report, cache=None):
    movies = load_catalog()
    sources = json.loads((DATA / "russian-overviews-sources.json").read_text(encoding="utf-8"))
    rows = []
    pending = []
    missing = []
    existing = 0
    for movie_id, movie in sorted(movies.items()):
        raw = movie.get("overview") or ""
        if raw.strip().casefold().rstrip(".") in EMPTY_TEXT:
            missing.append({"id": movie_id, "title": movie["title"]})
        elif has_russian_prose(raw):
            existing += 1
        else:
            checksum = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            source = sources.get(str(movie_id))
            if source:
                rows.append({"id": movie_id, "source_sha256": checksum, **source, "origin": "source"})
            else:
                pending.append((movie_id, checksum, raw))

    translated = {}
    if cache and cache.is_file():
        for line in cache.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            translated[(row["id"], row["source_sha256"])] = row
    queued = [item for item in pending if item[:2] not in translated]
    with (cache.open("a", encoding="utf-8") if cache else nullcontext()) as stream:
        for (movie_id, checksum, original), ru in zip(queued, translate([item[2] for item in queued], model_dir)):
            row = {"id": movie_id, "source_sha256": checksum, "overview": ru, "origin": "translation"}
            if stream:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                stream.flush()
            translated[(movie_id, checksum)] = row
    issues = []
    for movie_id, checksum, original in pending:
        row = translated[(movie_id, checksum)]
        ru = row["overview"]
        if (not has_russian_prose(ru) or "<unk>" in ru or len(ru) > 2.8 * len(original)
                or len(ru) < .40 * len(original)):
            issues.append(movie_id)
        rows.append(row)
    if issues:
        raise ValueError(f"Review translation quality for TMDB IDs {issues}")

    record = {
        "catalog_movies": len(movies),
        "existing_russian": existing,
        "from_russian_sources": sum(row["origin"] == "source" for row in rows),
        "translated": sum(row["origin"] == "translation" for row in rows),
        "without_source_text": missing,
    }
    if existing + len(rows) + len(missing) != len(movies):
        raise ValueError("Localization audit does not account for every catalog entry.")
    payload = json.dumps(sorted(rows, key=lambda row: row["id"]), ensure_ascii=False, separators=(",", ":"))
    output.write_bytes(gzip.compress(payload.encode("utf-8"), mtime=0))
    report.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=DATA / "russian-overviews.json.gz")
    parser.add_argument("--report", type=Path, default=DATA / "russian-overviews-report.json")
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    build(args.model, args.output, args.report, args.cache)


if __name__ == "__main__":
    main()
