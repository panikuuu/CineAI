"""Install the embedded catalog and optionally refresh it from TMDB."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from sqlalchemy import case, func, text
from sqlalchemy.dialects.sqlite import insert

from cineai.models import Movie, db

from cineai.paths import DATA
IMAGE_BASE = "https://image.tmdb.org/t/p/"


BUNDLED_CATALOGS = ("catalog.json.gz", "russian-catalog.json.gz", "popular-catalog.json.gz")
BUNDLED_RUSSIAN_OVERVIEWS = "russian-overviews.json.gz"


def install_russian_overviews():
    path = DATA / BUNDLED_RUSSIAN_OVERVIEWS
    if not path.is_file():
        return
    compressed = path.read_bytes()
    key = {"name": BUNDLED_RUSSIAN_OVERVIEWS, "digest": hashlib.sha256(compressed).hexdigest()}
    if db.session.execute(
        text("SELECT 1 FROM cineai_catalog_seed WHERE name=:name AND digest=:digest"), key
    ).scalar():
        return

    translations = {row["id"]: row for row in json.loads(gzip.decompress(compressed))}
    updates = []
    for movie_id, original in db.session.query(Movie.id, Movie.overview):
        entry = translations.get(movie_id)
        if original and entry and hashlib.sha256(original.encode("utf-8")).hexdigest() == entry["source_sha256"]:
            updates.append({"movie_id": movie_id, "original": original, "translated": entry["overview"]})
    if updates:
        db.session.execute(text(
            "UPDATE movie SET overview=:translated WHERE id=:movie_id AND overview=:original"
        ), updates)
    db.session.execute(text(
        "INSERT INTO cineai_catalog_seed (name, digest) VALUES (:name, :digest) "
        "ON CONFLICT(name) DO UPDATE SET digest=excluded.digest"
    ), key)
    db.session.expire_all()


def seed_catalog():
    """Install each packaged catalog once while retaining existing movie records."""
    db.session.execute(text(
        "CREATE TABLE IF NOT EXISTS cineai_catalog_seed (name TEXT PRIMARY KEY, digest TEXT NOT NULL)"
    ))
    insert_movies = insert(Movie.__table__).on_conflict_do_nothing(index_elements=["id"])
    for name in BUNDLED_CATALOGS:
        path = DATA / name
        compressed = path.read_bytes()
        digest = hashlib.sha256(compressed).hexdigest()
        key = {"name": name, "digest": digest}
        installed = db.session.execute(
            text("SELECT 1 FROM cineai_catalog_seed WHERE name=:name AND digest=:digest"), key
        ).scalar()
        if installed:
            continue

        db.session.execute(insert_movies, json.loads(gzip.decompress(compressed)))
        db.session.execute(text(
            "INSERT INTO cineai_catalog_seed (name, digest) VALUES (:name, :digest) "
            "ON CONFLICT(name) DO UPDATE SET digest=excluded.digest"
        ), key)
    install_russian_overviews()
    db.session.commit()


def tmdb_row(movie):
    credits = movie.get("credits") or {}
    translations = movie.get("translations", {}).get("translations", [])
    original = next((t["data"] for t in translations if t["iso_639_1"] == movie.get("original_language") and t["data"].get("overview")), {})
    english = next((t["data"] for t in translations if t["iso_639_1"] == "en" and t["data"].get("overview")), {})
    def image(field, size):
        path = movie.get(field)
        return IMAGE_BASE + size + path if path else ""
    return dict(
        id=movie["id"], title=movie.get("title") or movie["original_title"],
        original_title=movie["original_title"], year=int(movie["release_date"][:4]) if movie.get("release_date") else None,
        genres="|".join(g["name"].capitalize() for g in movie.get("genres", [])),
        director="|".join(p["name"] for p in credits.get("crew", []) if p["job"] == "Director"),
        cast="|".join(p["name"] for p in credits.get("cast", [])[:7]),
        overview=movie.get("overview") or original.get("overview") or english.get("overview", ""),
        tags="|".join(k["name"] for k in movie.get("keywords", {}).get("keywords", [])),
        rating=movie.get("vote_average", 0), votes=movie.get("vote_count", 0), runtime=movie.get("runtime"),
        poster_url=image("poster_path", "w500"), backdrop_url=image("backdrop_path", "w1280"),
    )


def refresh_tmdb(pages=1):
    """Import popular titles. Each completed page is committed independently."""
    load_dotenv(Path.cwd() / ".env")
    key = os.getenv("TMDB_API_KEY")
    if not key:
        raise ValueError("Для обновления укажите TMDB_API_KEY в .env.")
    if not 1 <= pages <= 500:
        raise ValueError("Число страниц должно быть от 1 до 500.")
    with requests.Session() as client:
        client.params.update(api_key=key, language="ru-RU")
        def get(path, **params):
            try:
                response = client.get("https://api.themoviedb.org/3/" + path, params=params, timeout=(5, 25))
            except requests.RequestException:
                raise RuntimeError("Не удалось связаться с TMDB.") from None
            if not response.ok:
                raise RuntimeError(f"TMDB вернул HTTP {response.status_code}.")
            return response.json()
        for page in range(1, pages + 1):
            listing = get("discover/movie", page=page, sort_by="popularity.desc", include_adult="false")
            rows = [tmdb_row(get(f"movie/{entry['id']}", append_to_response="credits,keywords,translations"))
                    for entry in listing["results"]]
            if rows:
                stmt = insert(Movie.__table__)
                update = {key: stmt.excluded[key] for key in rows[0] if key != "id"}
                update["overview"] = case((func.trim(Movie.overview) != "", Movie.overview),
                                          else_=stmt.excluded.overview)
                db.session.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=update), rows)
                db.session.commit()
            if page >= listing["total_pages"]:
                break


if __name__ == "__main__":
    from cineai.main import application, storage_path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tmdb-pages", type=int, help="Обновить указанное число страниц из TMDB")
    args = parser.parse_args()
    with application(storage_path()).app_context():
        db.create_all()
        seed_catalog()
        if args.tmdb_pages is not None:
            refresh_tmdb(args.tmdb_pages)
        print(f"Фильмов в каталоге: {Movie.query.count()}")
