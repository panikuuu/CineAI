"""Merge supported MPST tags into the bundled catalogue supplement."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from io import TextIOWrapper
import json
from pathlib import Path
import re
from zipfile import ZipFile

from cineai.film_traits import CINEMATIC_MPST_TAGS
from cineai.seed import BUNDLED_CATALOGS


DATA = Path(__file__).resolve().parent
IMDB_URL = re.compile(r"\btt(\d{7,})\b")


def imdb_index(links_path):
    candidates = defaultdict(set)
    for name in BUNDLED_CATALOGS:
        path = DATA / name
        with gzip.open(path, "rt", encoding="utf-8") as source:
            for movie in json.load(source):
                terms = f"{movie['poster_url']} {movie['backdrop_url']}"
                candidates[movie["id"]].update(int(match) for match in IMDB_URL.findall(terms))
    with ZipFile(links_path) as archive, archive.open("ml-latest-small/links.csv") as entry:
        for row in csv.DictReader(TextIOWrapper(entry, encoding="utf-8")):
            if row["tmdbId"] and row["imdbId"]:
                movie_id = int(row["tmdbId"])
                if movie_id in candidates:
                    candidates[movie_id].add(int(row["imdbId"]))
    counts = Counter(imdb_id for matches in candidates.values() for imdb_id in matches)
    return {f"tt{imdb_id:07d}": movie_id for movie_id, matches in candidates.items()
            if len(matches) == 1 for imdb_id in matches if counts[imdb_id] == 1}


def enrich(csv_path, links_path, output):
    index = imdb_index(links_path)
    tags_by_film = defaultdict(set)
    csv.field_size_limit(2_000_000)
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if not {"imdb_id", "tags"}.issubset(rows.fieldnames or ()):
            raise ValueError("MPST CSV must contain imdb_id and tags")
        for row in rows:
            movie_id = index.get(row["imdb_id"])
            if movie_id is not None:
                tags_by_film[movie_id].update(tag for raw in (row["tags"] or "").split(",")
                                               if (tag := raw.strip().casefold()) in CINEMATIC_MPST_TAGS)
    tags_by_film = {movie_id: sorted(tags) for movie_id, tags in tags_by_film.items() if tags}
    if not tags_by_film:
        raise ValueError("No unambiguous cinematic tags match the catalogue")

    with gzip.open(output, "rt", encoding="utf-8") as source:
        supplement = json.load(source)
    for item in supplement.values():
        item.pop("cinematic_tags", None)
    for movie_id, tags in tags_by_film.items():
        supplement.setdefault(str(movie_id), {})["cinematic_tags"] = tags
    updated = output.with_suffix(".tmp")
    with updated.open("wb") as stream, gzip.GzipFile(fileobj=stream, filename="", mode="wb", mtime=0) as packed:
        populated = {key: value for key, value in supplement.items() if value}
        packed.write(json.dumps(populated, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    updated.replace(output)
    print(f"{len(index)} unambiguous film IDs, {len(tags_by_film)} films and "
          f"{sum(map(len, tags_by_film.values()))} imported film-tag pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mpst_csv", type=Path)
    parser.add_argument("movielens_zip", type=Path)
    parser.add_argument("--output", type=Path, default=DATA / "film-metadata.json.gz")
    args = parser.parse_args()
    enrich(args.mpst_csv, args.movielens_zip, args.output)
