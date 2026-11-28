"""Prepare the Russian-language extension from the TMDB–IMDb dataset."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from prepare import GENRES

DATA = Path(__file__).resolve().parent
FILTER_URL = "https://datasets-server.huggingface.co/filter"
DATASET = "HenryWaltson/TMDB-IMDB-Movies-Dataset"
PAGE_SIZE = 100


def filtered_page(offset):
    response = requests.get(
        FILTER_URL,
        params={
            "dataset": DATASET,
            "config": "default",
            "split": "train",
            "where": "\"original_language\" = 'ru' AND \"vote_count\" >= 20",
            "offset": offset,
            "length": PAGE_SIZE,
        },
        timeout=(6, 35),
    )
    response.raise_for_status()
    return response.json()


def fetch_movies():
    first = filtered_page(0)
    yield from (item["row"] for item in first["rows"])
    offsets = range(PAGE_SIZE, first["num_rows_total"], PAGE_SIZE)
    with ThreadPoolExecutor(max_workers=4) as executor:
        for page in executor.map(filtered_page, offsets):
            yield from (item["row"] for item in page["rows"])


def movie_row(row):
    original = (row.get("original_title") or "").strip()
    year = (row.get("release_date") or "")[:4]
    duration = row.get("runtime")
    overview = (row.get("overview") or "").strip()
    genres = row.get("genres") or ""
    if (
        row.get("adult") is not False
        or row.get("status") != "Released"
        or not re.search("[А-Яа-яЁё]", original)
        or not year.isdigit()
        or not duration
        or duration < 35
        or not overview
        or not genres
        or not row.get("poster_path")
    ):
        return None

    def image(kind, size):
        path = row.get(f"{kind}_path") or ""
        if not path.startswith("/"):
            return ""
        imdb = row.get("tconst") or ""
        if re.fullmatch(r"tt\d+", imdb):
            media = "poster" if kind == "poster" else "background"
            return f"https://images.metahub.space/{media}/medium/{imdb}/img"
        return f"https://image.tmdb.org/t/p/{size}{path}"

    return {
        "id": row["id"],
        "title": original,
        "original_title": (row.get("title") or original).strip(),
        "year": int(year),
        "genres": "|".join(GENRES.get(item, item) for item in genres.split(", ") if item),
        "director": "|".join((row.get("directors") or "").split(", ")),
        "cast": "|".join((row.get("cast") or "").split(", ")[:7]),
        "overview": overview,
        "tags": "|".join((row.get("keywords") or "").split(", ")),
        "rating": float(row.get("vote_average") or 0),
        "votes": int(row["vote_count"]),
        "runtime": int(duration),
        "poster_url": image("poster", "w500"),
        "backdrop_url": image("backdrop", "w1280"),
    }


def build_catalog(rows, destination):
    with gzip.open(DATA / "catalog.json.gz", "rt", encoding="utf-8") as source:
        known = {movie["id"] for movie in json.load(source)}
    additions = {}
    for row in rows:
        movie = movie_row(row)
        if movie and movie["id"] not in known:
            additions[movie["id"]] = movie
    ordered = sorted(additions.values(), key=lambda movie: (-movie["votes"], movie["id"]))
    if not ordered:
        raise ValueError("The Russian-language selection is empty")
    payload = json.dumps(ordered, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    destination.write_bytes(gzip.compress(payload, mtime=0))
    print(f"Added {len(ordered)} Russian-language feature films")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA / "russian-catalog.json.gz")
    args = parser.parse_args()
    build_catalog(fetch_movies(), args.output)
