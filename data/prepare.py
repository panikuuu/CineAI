"""Rebuild bundled artifacts from the three source files listed in SOURCES.md."""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import re
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent
GENRES = dict(zip(
    "Action|Adventure|Animation|Comedy|Crime|Documentary|Drama|Family|Fantasy|History|Horror|Music|Mystery|Romance|Science Fiction|TV Movie|Thriller|War|Western".split("|"),
    "Боевик|Приключения|Мультфильм|Комедия|Криминал|Документальный|Драма|Семейный|Фэнтези|История|Ужасы|Музыка|Детектив|Мелодрама|Фантастика|Телефильм|Триллер|Военный|Вестерн".split("|"),
))


def archive_rows(archive, name):
    with archive.open("ml-latest-small/" + name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8"))


def prepare(metadata, translations, movielens):
    with zipfile.ZipFile(movielens) as archive:
        links = {r["movieId"]: int(r["tmdbId"]) for r in archive_rows(archive, "links.csv") if r["tmdbId"]}
        ids = set(links.values())
        catalog = {}
        imdb_ids = {}
        with open(metadata, encoding="utf-8", errors="replace", newline="") as source:
            for row in csv.DictReader(source):
                mid = int(row["id"])
                if mid not in ids or row["adult"] != "False" or not all(row.get(k) for k in ("original_title", "poster_path", "backdrop_path", "directors", "cast", "overview", "genres", "keywords", "release_date", "runtime")):
                    continue
                if not int(row["runtime"]) or not int(row["vote_count"]):
                    continue
                imdb_ids[row["tconst"]] = mid
                catalog[mid] = dict(id=mid, title=row["title"], original_title=row["original_title"], year=int(row["release_date"][:4]),
                    genres="|".join(GENRES.get(g,g) for g in row["genres"].split(", ")),
                    director=row["directors"].replace(", ","|"), cast="|".join(row["cast"].split(", ")[:7]),
                    overview=row["overview"], tags=row["keywords"].replace(", ","|"), rating=float(row["vote_average"]),
                    votes=int(row["vote_count"]), runtime=int(row["runtime"]),
                    poster_url="https://image.tmdb.org/t/p/w500"+row["poster_path"],
                    backdrop_url="https://image.tmdb.org/t/p/w1280"+row["backdrop_path"])
                if len(catalog) == 5000:
                    break
        localized = set()
        imdb_pattern = re.compile(rb'"imdb"\s*:\s*"(tt\d+)"')
        with gzip.open(translations, "rb") as source:
            for line in source:
                match = imdb_pattern.search(line, 0, 1500)
                if match and imdb_ids.get(match[1].decode()) not in catalog:
                    continue
                r = json.loads(line)
                external = r.get("externalId") or {}
                mid = imdb_ids.get(external.get("imdb"))
                if mid is None or mid in localized or (external.get("tmdb") and int(external["tmdb"]) != mid):
                    continue
                movie = catalog[mid]
                movie["title"] = r.get("name") or movie["title"]
                movie["overview"] = r.get("description") or movie["overview"]
                people = {p["enName"].casefold(): p["name"] for p in (r.get("persons") or [])
                          if p.get("enName") and p.get("name") and p["enName"] != p["name"]}
                for field in ("cast", "director"):
                    names = movie[field].split("|")
                    movie[field] = "|".join(f"{people[n.casefold()]} ({n})" if n.casefold() in people else n for n in names)
                for field, size in (("poster", "600x900"), ("backdrop", "orig")):
                    url = (r.get(field) or {}).get("url") or ""
                    prefix = "https://image.openmoviedb.com/kinopoisk-images/"
                    if url.startswith(prefix):
                        path = url[len(prefix):].rsplit("/", 1)[0]
                        movie[field + "_url"] = f"https://avatars.mds.yandex.net/get-kinopoisk-image/{path}/{size}"
                    elif url.startswith("https://image.openmoviedb.com/kinopoisk-ott-images/"):
                        movie[field + "_url"] = url.replace("https://image.openmoviedb.com/kinopoisk-ott-images/",
                                                           "https://avatars.mds.yandex.net/get-ott/", 1)
                if r.get("name") and r.get("description"):
                    localized.add(mid)
        for imdb, mid in imdb_ids.items():
            movie = catalog[mid]
            if movie["poster_url"].startswith("https://image.tmdb.org"):
                movie["poster_url"] = f"https://images.metahub.space/poster/medium/{imdb}/img"
            if movie["backdrop_url"].startswith("https://image.tmdb.org"):
                movie["backdrop_url"] = f"https://images.metahub.space/background/medium/{imdb}/img"
        with gzip.open(OUT / "catalog.json.gz", "wt", encoding="utf-8") as dest:
            json.dump(list(catalog.values()),dest,ensure_ascii=False,separators=(",",":"))
        n = 0
        with gzip.open(OUT / "ratings.csv.gz", "wt", encoding="utf-8", newline="") as dest:
            writer = csv.writer(dest)
            writer.writerow(["userId", "tmdbId", "rating", "timestamp"])
            for row in archive_rows(archive, "ratings.csv"):
                mid = links.get(row["movieId"])
                if mid in catalog:
                    writer.writerow([row["userId"], mid, row["rating"], row["timestamp"]])
                    n += 1
        (OUT / "MovieLens-README.txt").write_bytes(archive.read("ml-latest-small/README.txt"))
        print(f"{len(catalog)} movies, {len(localized)} Russian translations, {n} ratings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("metadata","translations","movielens"):
        parser.add_argument(arg)
    prepare(**vars(parser.parse_args()))
