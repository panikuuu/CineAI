"""Join GroupLens trailer IDs to CineAI and verify public metadata and image URLs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import io
import json
from pathlib import Path
import re
from threading import Event, Lock, local
import time
import unicodedata
from urllib.parse import urlsplit, urlunsplit
from zipfile import ZipFile

import requests

from cineai.seed import BUNDLED_CATALOGS


DATA = Path(__file__).resolve().parent
YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
YEAR = re.compile(r"\(((?:19|20)\d{2})\)")
TRAILER_MARKERS = {"trailer", "trailerhd", "трейлер", "трейлера", "bande annonce", "tráiler", "trejler"}
UNRELATED = {"honest trailer", "fan made", "fanmade", "fan trailer", "reaction", "game trailer", "full movie"}
IMAGE_HOSTS = {
    "avatars.mds.yandex.net", "image.tmdb.org", "images.metahub.space",
    "film-grab.com", "lumiere-a.akamaihd.net",
}

# Official trailers selected from the studios and distributors.
CURATED = {
    120: "_nZdmwHrcnw", 155: "_PZpmTj1Q8Q", 238: "UaVTIH8mujA", 278: "PLl99DlL6b4",
    424: "mxphAlJID9U", 603: "D4eJx-0g3Do", 680: "tGpTpVyI_OQ", 19995: "5PSNL1qE6VY",
    20992: "Zq55yxODJiA", 20993: "PeWGNfQhfPY", 27205: "JE9z-gy4De4", 157336: "zSWdZVtXT7E",
    293660: "FyKWUTwSYAs", 299536: "6ZfuNTqbHE8", 401513: "DGolTxySf54", 438740: "9bm75E1d1to",
    440630: "ef5PMVdKcjY", 505954: "a5A7QboG8Nk", 514207: "lb3TvO2UQeg", 529106: "URGXvAlMJao",
    576917: "MtDhOxIe8gU",
    589761: "VH2a1-Vg5QY", 594718: "Qh-oOnZ2Di0",
}


def read_zip_rows(path, *members):
    with ZipFile(path) as archive:
        filenames = set(archive.namelist())
        name = next((member for member in members if member in filenames), None)
        if name is None:
            raise ValueError(f"No recognized CSV file in {path}")
        with archive.open(name) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig") as text:
            return list(csv.DictReader(text))


def normalize_title(title):
    title = unicodedata.normalize("NFKD", title.casefold())
    title = "".join(char for char in title if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", title))


def known_titles(movie, lens_title):
    # MovieLens writes the English article at the end, e.g. "Matrix, The".
    converted = re.sub(r"^(.+),\s*(The|An|A)$", r"\2 \1", lens_title.split("(", 1)[0].strip())
    aliases = re.findall(r"\((?!\d{4}\))([^()]*)\)", lens_title)
    cleaned = (re.sub(r"^a\.k\.a\.\s+", "", alias, flags=re.I) for alias in aliases)
    return {name for title in (movie["original_title"], movie["title"], converted, *cleaned)
            if (name := normalize_title(title))}


def trailer_matches(video_title, titles, year):
    normalized = f" {normalize_title(video_title)} "
    if not any(f" {normalize_title(marker)} " in normalized for marker in TRAILER_MARKERS):
        return False
    if any(f" {term} " in normalized for term in UNRELATED):
        return False
    explicit_years = [int(value) for value in YEAR.findall(video_title)]
    if explicit_years and year and not any(abs(year - value) <= 1 for value in explicit_years):
        return False
    return any(f" {title} " in normalized and (len(title) > 3 or explicit_years or normalized.startswith(f" {title} "))
               for title in titles)


def enhanced_backdrop(url):
    parts = urlsplit(url)
    if parts.hostname == "avatars.mds.yandex.net" and parts.path.startswith("/get-ott/"):
        path = re.sub(r"/(?:\d+x\d+)$", "/1080x608", parts.path)
        return urlunsplit(parts._replace(path=path))
    return url


def valid_image_url(url):
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc in IMAGE_HOSTS and bool(parts.path)


def join_candidates(trailer_zip, links_zip):
    movies = {}
    russian = set()
    for filename in BUNDLED_CATALOGS:
        with gzip.open(DATA / filename, "rt", encoding="utf-8") as file:
            for movie in json.load(file):
                key = movie["id"]
                movies[key] = movie
                if filename == "russian-catalog.json.gz":
                    russian.add(key)

    galleries = json.loads((DATA / "film-gallery.json").read_text(encoding="utf-8"))
    links = {row["movieId"]: int(row["tmdbId"]) for row in read_zip_rows(links_zip, "ml-latest-small/links.csv", "links.csv")
             if row["tmdbId"].isdigit()}
    lens = read_zip_rows(trailer_zip, "ml-youtube.csv", "ml-20m-youtube.csv")
    candidates = {links[row["movieId"]]: row for row in lens
                  if row["movieId"] in links and YOUTUBE_ID.fullmatch(row["youtubeId"])}
    for key in sorted(movies, key=lambda key: (key in CURATED, key in russian, movies[key]["votes"] or 0), reverse=True):
        movie, row = movies[key], candidates.get(key)
        if row is not None:
            years = [int(value) for value in YEAR.findall(row["title"])]
            if years and movie["year"] and abs(years[-1] - movie["year"]) > 1:
                row = None
        trailers = [("curated", CURATED[key])] if key in CURATED else []
        if row is not None and (not trailers or trailers[0][1] != row["youtubeId"]):
            trailers.append(("movielens", row["youtubeId"]))
        cover = movie["backdrop_url"] or ""
        manual = galleries.get(str(key))
        still = manual["frames"][0]["image"] if manual else ""
        backdrops = tuple(dict.fromkeys(url for url in (still, enhanced_backdrop(cover), cover) if valid_image_url(url)))
        if trailers and backdrops:
            yield key, movie, known_titles(movie, row["title"] if row is not None else ""), trailers, backdrops


class Probes:
    def __init__(self, requests_per_second):
        self.interval = 1 / requests_per_second
        self.next_request = {}
        self.lock = Lock()
        self.threads = local()
        self.rate_limited = Event()

    def fetch(self, method, url, **kwargs):
        host = urlsplit(url).hostname
        with self.lock:
            now = time.monotonic()
            planned = max(self.next_request.get(host, now), now)
            self.next_request[host] = planned + self.interval
        time.sleep(max(0, planned - now))
        if self.rate_limited.is_set():
            return None
        if not hasattr(self.threads, "session"):
            self.threads.session = requests.Session()
        try:
            response = self.threads.session.request(method, url, timeout=10, **kwargs)
        except requests.RequestException:
            return None
        if response.status_code == 429:
            self.rate_limited.set()
            response.close()
            return None
        return response

    def verify(self, entry):
        key, movie, titles, trailers, backdrops = entry
        selected_trailer = None
        for source, trailer in trailers:
            response = self.fetch("GET", "https://www.youtube.com/oembed", params={
                "url": f"https://www.youtube.com/watch?v={trailer}", "format": "json",
            })
            if response is None:
                continue
            with response:
                if response.status_code != 200:
                    continue
                try:
                    payload = response.json()
                except ValueError:
                    continue
            if f"https://www.youtube.com/embed/{trailer}" not in payload.get("html", ""):
                continue
            if source != "curated" and not trailer_matches(payload.get("title", ""), titles, movie["year"]):
                continue
            selected_trailer = trailer, source
            break
        if selected_trailer is None:
            return key, None

        trailer, source = selected_trailer
        for image in backdrops:
            response = self.fetch("HEAD", image, allow_redirects=True)
            if response is None:
                continue
            with response:
                if (response.ok and valid_image_url(response.url)
                        and response.headers.get("content-type", "").lower().startswith("image/")):
                    length = response.headers.get("content-length")
                    if not length or length.isdigit() and int(length) > 4000:
                        return key, {"trailer": trailer, "backdrop": image, "source": source}
        return key, None


def write_manifest(path, entries):
    lines = []
    for key in sorted(entries, key=int):
        fields = json.dumps(entries[key], ensure_ascii=False, separators=(",", ":"))
        lines.append(f'  "{key}": {fields}')
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    temporary.replace(path)


def build_movie_media(args):
    entries = list(join_candidates(args.trailers, args.links))
    existing = json.loads(args.output.read_text(encoding="utf-8")) if args.resume and args.output.exists() else {}
    available = dict(existing)
    trailer_ids = {record["trailer"] for record in available.values()}
    attempted = 0
    probes = Probes(args.rate)
    chosen = [item for item in entries if str(item[0]) not in existing][args.skip:args.skip + args.limit]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for position in range(0, len(chosen), 40):
            chunk = chosen[position:position + 40]
            for key, result in pool.map(probes.verify, chunk):
                if result and len(available) < args.target and result["trailer"] not in trailer_ids:
                    available[str(key)] = result
                    trailer_ids.add(result["trailer"])
                attempted += 1
            write_manifest(args.output, available)
            print(f"{len(available)} verified, {attempted} examined", flush=True)
            if probes.rate_limited.is_set() or len(available) >= args.target:
                break
    if probes.rate_limited.is_set():
        print("Provider requested a pause. Existing results are retained.", flush=True)
    return len(available)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trailers", type=Path, help="GroupLens ml-20m-youtube.zip")
    parser.add_argument("links", type=Path, help="GroupLens ml-latest-small.zip")
    parser.add_argument("--output", type=Path, default=DATA / "movie-media.json")
    parser.add_argument("--target", type=int, default=1250)
    parser.add_argument("--rate", type=float, default=3.0, help="Maximum HTTP probes per second and per host")
    parser.add_argument("--limit", type=int, default=2400, help="Maximum films to examine in one run")
    parser.add_argument("--skip", type=int, default=0, help="Candidate offset for a partial run")
    parser.add_argument("--resume", action="store_true", help="Keep the verified entries already in the output")
    arguments = parser.parse_args()
    if arguments.rate <= 0 or arguments.target < 1 or arguments.limit < 1 or arguments.skip < 0:
        parser.error("rate, target and limit must be positive; skip cannot be negative")
    raise SystemExit(0 if build_movie_media(arguments) >= arguments.target else 1)
