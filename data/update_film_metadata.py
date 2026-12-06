"""Build the compact film metadata supplement from Wikidata and a local review corpus.

Run from the project root with `python -m data.update_film_metadata`.
Review and MPST Parquet splits are optional inputs. Only aggregates and mapped plot tags are exported.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from time import sleep

import requests

from cineai.film_traits import review_signals, WIKIDATA_GENRES
from cineai.seed import BUNDLED_CATALOGS


DATA = Path(__file__).resolve().parent
ENDPOINT = "https://query.wikidata.org/sparql"
HEADERS = {"User-Agent": "CineAI film catalogue (https://github.com/panikuuu/CineAI)",
           "Accept": "application/sparql-results+json"}
MPST_TRAITS = {
    "flashback": "recollections", "plot twist": "turns", "philosophical": "philosophy",
    "thought-provoking": "philosophy", "allegory": "philosophy", "satire": "social",
    "alternate reality": "reality", "magical realism": "reality", "psychological": "psychology",
    "action": "action_genre", "suspenseful": "thriller", "claustrophobic": "thriller",
    "mystery": "mystery", "intrigue": "mystery", "horror": "horror",
    "feel-good": "light", "whimsical": "light", "romantic": "love", "melodrama": "love",
}


def catalog_ids():
    ids = set()
    for filename in BUNDLED_CATALOGS:
        with gzip.open(DATA / filename, "rt", encoding="utf-8") as stream:
            ids.update(movie["id"] for movie in json.load(stream))
    return sorted(ids)


def wikidata_rows(ids, cache):
    for offset in range(0, len(ids), 100):
        path = cache / f"wiki-{offset:04}.json"
        if not path.exists():
            values = " ".join(f'"{movie_id}"' for movie_id in ids[offset:offset + 100])
            query = f"""
                SELECT ?mid ?film ?imdb ?gLabel WHERE {{
                  VALUES ?mid {{ {values} }}
                  ?film wdt:P4947 ?mid .
                  OPTIONAL {{ ?film wdt:P345 ?imdb }}
                  OPTIONAL {{ ?film wdt:P136 ?g }}
                  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
                }}
            """
            for attempt in range(3):
                try:
                    response = requests.get(ENDPOINT, params={"query": query, "format": "json"},
                                            headers=HEADERS, timeout=40)
                    response.raise_for_status()
                    rows = response.json()["results"]["bindings"]
                    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
                    break
                except (requests.RequestException, ValueError):
                    if attempt == 2:
                        raise
                    retry = response.headers.get("Retry-After", "") if "response" in locals() else ""
                    sleep(min(float(retry), 45) if retry.isdigit() else 2 ** attempt)
            sleep(.12)
        yield from json.loads(path.read_text(encoding="utf-8"))


def wikidata_index(rows):
    candidates = defaultdict(set)
    for row in rows:
        mid = int(row["mid"]["value"])
        films = candidates[mid]
        films.add((row["film"]["value"], row.get("imdb", {}).get("value", ""),
                   row.get("gLabel", {}).get("value", "").casefold()))
    info = {}
    for mid, fields in candidates.items():
        items = {entity for entity, _, _ in fields}
        imdb = {title for _, title, _ in fields if title.startswith("tt") and title[2:].isdigit()}
        if len(items) != 1 or len(imdb) > 1:
            continue
        genres = {WIKIDATA_GENRES[genre] for _, _, genre in fields if genre in WIKIDATA_GENRES}
        info[mid] = (next(iter(imdb), ""), sorted(genres))
    return info


def review_counts(paths, imdb_index):
    if not paths:
        return {}
    import duckdb

    counts = defaultdict(Counter)
    totals = Counter()
    with duckdb.connect() as database:
        cursor = database.execute(
            "SELECT DISTINCT movie_id, text FROM read_parquet(?) WHERE length(text) BETWEEN 50 AND 20000",
            [[str(path) for path in paths]],
        )
        while True:
            rows = cursor.fetchmany(1000)
            if not rows:
                break
            for imdb, review in rows:
                mid = imdb_index.get(imdb)
                if mid is None:
                    continue
                totals[mid] += 1
                counts[mid].update(review_signals(review))
    aggregates = {}
    for mid, signals in counts.items():
        count = totals[mid]
        # Repeated concepts get a vote per review. Keep only aggregate consensus
        # supported by at least three independent corpus rows.
        retained = {signal: n for signal, n in sorted(signals.items()) if n >= 3 and n / count >= .075}
        if retained:
            aggregates[mid] = {"count": count, "signals": retained}
    return aggregates


def plot_traits(paths, imdb_index):
    if not paths:
        return {}
    import duckdb

    out = defaultdict(set)
    with duckdb.connect() as database:
        rows = database.execute("SELECT imdb_id, tags FROM read_parquet(?)", [[str(path) for path in paths]])
        while batch := rows.fetchmany(1000):
            for imdb, tags in batch:
                mid = imdb_index.get(imdb)
                if mid is not None:
                    out[mid].update(MPST_TRAITS[tag] for label in (tags or "").split(",")
                                    if (tag := label.strip().casefold()) in MPST_TRAITS)
    return {mid: sorted(traits) for mid, traits in out.items() if traits}


def build(cache, review_paths, output, plot_paths=()):
    cache.mkdir(parents=True, exist_ok=True)
    ids = catalog_ids()
    wiki = wikidata_index(wikidata_rows(ids, cache))
    counts = Counter(imdb for imdb, _ in wiki.values() if imdb)
    imdb_index = {imdb: mid for mid, (imdb, _) in wiki.items() if counts[imdb] == 1}
    reviews = review_counts(review_paths, imdb_index)
    plots = plot_traits(plot_paths, imdb_index)
    result = {}
    for mid in ids:
        _, genres = wiki.get(mid, ("", []))
        review = reviews.get(mid)
        tags = plots.get(mid)
        if genres or review or tags:
            result[str(mid)] = {"genres": genres, **({"reviews": review} if review else {}),
                                **({"plot_tags": tags} if tags else {})}
    with output.open("wb") as stream, gzip.GzipFile(fileobj=stream, filename="", mode="wb", mtime=0) as packed:
        packed.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{len(ids)} catalog films, {len(wiki)} matched Wikidata items, "
          f"{sum(bool(item['genres']) for item in result.values())} with Wikidata genres, "
          f"{len(reviews)} with aggregated review traits, {len(plots)} with matching MPST plot tags")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=DATA.parent / "build" / "film-metadata")
    parser.add_argument("--reviews", type=Path, nargs="*", default=[])
    parser.add_argument("--plots", type=Path, nargs="*", default=[], help="MPST Parquet splits")
    parser.add_argument("--output", type=Path, default=DATA / "film-metadata.json.gz")
    args = parser.parse_args()
    build(args.cache, args.reviews, args.output, args.plots)
