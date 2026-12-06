"""Build the popular-film supplement from pinned, locally downloaded data snapshots."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from data.prepare import GENRES

DATA = Path(__file__).resolve().parent
TMDB_CSV = "TMDB_movie_dataset_v11.csv"
FRESH_TMDB_CSV = "TMDB_all_movies.csv"
IMAGE_PATH = re.compile(r"/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)")
IMDB_ID = re.compile(r"tt\d+")
EXTERNAL_IDS = re.compile(rb'"externalId"\s*:\s*\{([^{}]*)\}')
EXTERNAL_IMDB_ID = re.compile(rb'"imdb"\s*:\s*"(tt\d+)"')
EXTERNAL_TMDB_ID = re.compile(rb'"tmdb"\s*:\s*"?(\d+)')
CYRILLIC = re.compile(r"[А-Яа-яЁё]")
MIN_RATING = 6.3
POPULAR_VOTES = 1_000
RECENT_VOTES = 150
RECENT_PER_YEAR = 100
RECENT_START_YEAR = 2019
FRESH_START_YEAR = 2024
US_FILM_CERTIFICATIONS = {"G", "PG", "PG-13", "R", "NC-17"}
# Family releases confirmed by the Russian Cinema Fund's January 2026 box-office report.
RUSSIAN_FAMILY_RELEASES = {1228477, 1248723}
# The theater listing for Prostokvashino supplies the duration missing from the snapshot.
MISSING_VERIFIED_RUNTIMES = {1416281: 105}


def known_movies():
    known = set()
    for name in ("catalog.json.gz", "russian-catalog.json.gz"):
        with gzip.open(DATA / name, "rt", encoding="utf-8") as source:
            known.update(movie["id"] for movie in json.load(source))
    return known


def imdb_id(value):
    return value if value and IMDB_ID.fullmatch(value) else ""


def movie_row(row, as_of, backdrop_url="", *, verified=False):
    if row["status"] != "Released":
        return None
    try:
        votes = int(float(row["vote_count"]))
        rating = float(row["vote_average"])
        runtime = int(float(row["runtime"]))
        released = date.fromisoformat(row["release_date"])
    except (ValueError, OverflowError):
        return None
    mid = int(row["id"])
    if verified and not runtime:
        runtime = MISSING_VERIFIED_RUNTIMES.get(mid, 0)
    domestic = row["original_language"] == "ru" and released.year >= FRESH_START_YEAR
    minimum_rating = 6.0 if domestic else MIN_RATING
    minimum_votes = RECENT_VOTES if released.year >= RECENT_START_YEAR else POPULAR_VOTES
    if domestic:
        minimum_votes = 5 if mid in RUSSIAN_FAMILY_RELEASES else 15
    if verified:
        minimum_rating, minimum_votes = 0.1, 1
    if not minimum_rating <= rating <= 10 or votes < minimum_votes or runtime < 60 or released > as_of:
        return None
    poster = row["poster_path"]
    backdrop = row.get("backdrop_path") or ""
    if IMAGE_PATH.fullmatch(backdrop):
        backdrop_url = f"https://image.tmdb.org/t/p/w1280{backdrop}"
    original = row["original_title"].strip()
    title = row["title"].strip() or original
    overview = row["overview"].strip()
    genres = [GENRES.get(genre, genre) for genre in split_values(row["genres"])]
    if not (title and overview and genres and IMAGE_PATH.fullmatch(poster) and backdrop_url):
        return None
    return dict(
        id=mid, title=original if row["original_language"] == "ru" and original else title,
        original_title=original or title, year=released.year,
        genres="|".join(genres), director="", cast="", overview=overview,
        tags="|".join(split_values(row["keywords"])), rating=rating, votes=votes, runtime=runtime,
        poster_url=f"https://image.tmdb.org/t/p/w500{poster}",
        backdrop_url=backdrop_url,
    )


def split_values(values):
    return [value.strip() for value in values.split(", ") if value.strip()]


def film_order(movie):
    return -movie["votes"], -movie["rating"], movie["id"]


def snapshot_rows(snapshot, filename):
    with zipfile.ZipFile(snapshot) as archive, archive.open(filename) as raw:
        with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as source:
            yield from csv.DictReader(source)


def verified_hits():
    rankings = json.loads((DATA / "popular-top-hits.json").read_text(encoding="utf-8"))
    return {mid: int(year) for ranking in rankings.values() for year, ids in ranking.items() for mid in ids}


def select_movies(snapshot, fresh_snapshot, as_of):
    known = known_movies()
    verified = verified_hits()
    seen_imdb = set()
    candidates = {}
    fresh_adult = {}
    for row in snapshot_rows(snapshot, TMDB_CSV):
        mid = int(row["id"])
        imdb = imdb_id(row["imdb_id"])
        if mid in known:
            if imdb:
                seen_imdb.add(imdb)
            continue
        adult = row["adult"].casefold()
        release_year = row["release_date"][:4]
        verified_release = mid in verified and release_year == str(verified[mid])
        if mid in verified or row["original_language"] == "ru" or release_year >= str(FRESH_START_YEAR):
            fresh_adult[mid] = adult
        if adult != "false":
            continue
        movie = movie_row(row, as_of, verified=verified_release)
        if movie and (mid not in candidates or film_order(movie) < film_order(candidates[mid][0])):
            candidates[mid] = movie, imdb

    if fresh_snapshot:
        for row in snapshot_rows(fresh_snapshot, FRESH_TMDB_CSV):
            mid = int(row["id"])
            release_year = row["release_date"][:4]
            verified_release = mid in verified and release_year == str(verified[mid])
            if not verified_release and release_year < str(FRESH_START_YEAR):
                continue
            imdb = imdb_id(row["imdb_id"])
            if mid in known or not imdb:
                continue
            adult = fresh_adult.get(mid)
            certified = (
                row["certification_us"] in US_FILM_CERTIFICATIONS or mid in RUSSIAN_FAMILY_RELEASES or verified_release
            )
            if adult == "true" or (adult != "false" and not certified):
                continue
            movie = movie_row(row, as_of, f"https://images.metahub.space/background/medium/{imdb}/img",
                              verified=verified_release)
            if movie:
                movie["director"] = "|".join(split_values(row["director"]))
                movie["cast"] = "|".join(split_values(row["cast"])[:7])
                candidates[mid] = movie, imdb

    selected = {}
    imdb_by_movie = {}
    recent_per_year = defaultdict(int)
    for movie, imdb in sorted(candidates.values(), key=lambda entry: film_order(entry[0])):
        if imdb and imdb in seen_imdb:
            continue
        year = movie["year"]
        fills_recent_quota = verified.get(movie["id"]) != year and RECENT_VOTES <= movie["votes"] < POPULAR_VOTES
        if fills_recent_quota and recent_per_year[year] >= RECENT_PER_YEAR:
            continue
        if fills_recent_quota:
            recent_per_year[year] += 1
        mid = movie["id"]
        selected[mid] = movie
        if imdb:
            seen_imdb.add(imdb)
            imdb_by_movie[mid] = imdb
    return selected, imdb_by_movie


def enrich_credits(path, movies, imdb_by_movie):
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            mid = int(row["id"])
            if mid not in movies:
                continue
            old_imdb = imdb_id(row["tconst"])
            if old_imdb and imdb_by_movie.get(mid, old_imdb) != old_imdb:
                continue
            movie = movies[mid]
            if not movie["director"]:
                movie["director"] = "|".join(split_values(row["directors"]))
            if not movie["cast"]:
                movie["cast"] = "|".join(split_values(row["cast"])[:7])
            if not movie["tags"]:
                movie["tags"] = "|".join(split_values(row["keywords"]))


def localize_movie(movie, localized):
    title = localized.get("name") or ""
    description = localized.get("description") or ""
    if CYRILLIC.search(title):
        movie["title"] = title.strip()
    if CYRILLIC.search(description):
        movie["overview"] = description.strip()
    people = localized.get("persons") or []
    russian_names = {
        person["enName"].casefold(): person["name"] for person in people
        if person.get("enName") and person.get("name") and person["enName"] != person["name"]
    }
    for field, role, limit in (("director", "director", 7), ("cast", "actor", 7)):
        names = movie[field].split("|") if movie[field] else [
            person.get("enName") or person.get("name") for person in people
            if person.get("enProfession") == role and (person.get("enName") or person.get("name"))
        ][:limit]
        movie[field] = "|".join(
            f"{russian_names[name.casefold()]} ({name})" if name.casefold() in russian_names else name
            for name in names
        )


def enrich_russian(path, movies, imdb_by_movie):
    movie_by_imdb = {imdb.encode(): mid for mid, imdb in imdb_by_movie.items()}
    matched = set()
    with gzip.open(path, "rb") as source:
        for line in source:
            ids = EXTERNAL_IDS.search(line)
            if not ids:
                continue
            imdb_match = EXTERNAL_IMDB_ID.search(ids[1])
            tmdb_match = EXTERNAL_TMDB_ID.search(ids[1])
            tmdb = int(tmdb_match[1]) if tmdb_match else None
            by_imdb = movie_by_imdb.get(imdb_match[1]) if imdb_match else None
            mid = by_imdb or tmdb
            if mid not in movies or mid in matched or (tmdb is not None and mid != tmdb):
                continue
            if imdb_match and mid in imdb_by_movie and imdb_match[1].decode() != imdb_by_movie[mid]:
                continue
            localized = json.loads(line)
            if localized.get("isSeries") or localized.get("type") not in {"movie", "cartoon"}:
                continue
            localize_movie(movies[mid], localized)
            matched.add(mid)


def enrich_russian_titles(movies, labels):
    for movie in movies:
        localized = labels.get(str(movie["id"]))
        if localized and not CYRILLIC.search(movie["title"]):
            movie["title"] = localized


def use_cinemeta_artwork(movies, imdb_by_movie):
    for movie in movies:
        imdb = imdb_by_movie.get(movie["id"])
        if imdb:
            movie["poster_url"] = f"https://images.metahub.space/poster/medium/{imdb}/img"
            movie["backdrop_url"] = f"https://images.metahub.space/background/medium/{imdb}/img"


def write_catalog(movies, output):
    payload = json.dumps(movies, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    output.write_bytes(gzip.compress(payload, mtime=0))


def build_catalog(snapshot, credits, fresh_snapshot, translations, as_of, output):
    csv.field_size_limit(1_000_000)
    movies, imdb_by_movie = select_movies(snapshot, fresh_snapshot, as_of)
    if not movies:
        raise ValueError("The popular-film selection is empty")
    enrich_credits(credits, movies, imdb_by_movie)
    if translations:
        enrich_russian(translations, movies, imdb_by_movie)

    ordered = list(movies.values())
    labels = json.loads((DATA / "popular-ru-titles.json").read_text(encoding="utf-8"))
    enrich_russian_titles(ordered, labels)
    use_cinemeta_artwork(ordered, imdb_by_movie)
    write_catalog(ordered, output)
    years = Counter(movie["year"] for movie in ordered)
    print(f"Added {len(ordered)} films ({min(years)}–{max(years)})")
    print(f"Counts by release year: {dict(sorted(years.items()))}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Asaniczka TMDB dataset zip")
    parser.add_argument("credits", type=Path, help="HenryWaltson TMDB–IMDb CSV")
    parser.add_argument("--fresh-snapshot", type=Path, help="Alan Vourc’h TMDB Movies Daily Updates zip")
    parser.add_argument("--translations", type=Path, help="The optional Kinopoisk JSONL.GZ archive")
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--output", type=Path, default=DATA / "popular-catalog.json.gz")
    build_catalog(**vars(parser.parse_args()))
