"""Match a public Kinopoisk review snapshot to CineAI for offline reading.

Run from the root with `python -m data.build_review_excerpts kinopoisk.jsonl`.
"""

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re
import unicodedata

from cineai.seed import BUNDLED_CATALOGS


DATA = Path(__file__).resolve().parent
YEAR = re.compile(r"(.+)\s+\((\d{4})\)$")
TOPIC = re.compile(
    r"\b(?:атмосфер|акт[её]р|камер|кадр|музык|саундтрек|режисс|темп|ритм|сценар|"
    r"сюжет|юмор|спецэффект|диалог|съ[её]м|визуал|монтаж|постанов|анимац|геро)\w*", re.I,
)
SPOILER = re.compile(
    r"\b(?:спойлер\w*|умира\w*|погиб\w*|убива\w*|убил\w*|убийц\w*|"
    r"оказал\w*|развязк\w*|концовк\w*|в (?:самом )?конце)\b", re.I,
)
CONTEXT_SHIFT = re.compile(r"\b(?:сиквел\w*|триквел\w*|приквел\w*|в (?:первой|второй|третьей) части)\b", re.I)
ABBREVIATION = re.compile(r"\s(?:т|др|им|напр|пр)\.$", re.I)
SENTENCES = re.compile(r'(?<=[.!?…])\s+|\n+')


def title_key(value):
    normalized = unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")
    return " ".join(re.findall(r"[^\W_]+", normalized))


def film_matches():
    matches = defaultdict(set)
    for filename in BUNDLED_CATALOGS:
        path = DATA / filename
        if not path.exists():
            continue
        with gzip.open(path, "rt", encoding="utf-8") as source:
            for movie in json.load(source):
                for title in (movie["title"], movie["original_title"]):
                    if title and movie["year"]:
                        matches[title_key(title), movie["year"]].add(movie["id"])
    return {key: next(iter(ids)) for key, ids in matches.items() if len(ids) == 1}


def excerpt(content):
    candidates = []
    for position, line in enumerate(SENTENCES.split(content)):
        text = " ".join(line.split()).strip("«»\"")
        themes = {match.group(0).casefold() for match in TOPIC.finditer(text)}
        if not 54 <= len(text) <= 165 or not themes:
            continue
        if SPOILER.search(text) or CONTEXT_SHIFT.search(text) or ABBREVIATION.search(text):
            continue
        if (not text[0].isupper() or text[-1] not in ".!?…" or text.count("(") != text.count(")")
                or re.search(r"https?://|\b\d{2,}\b", text)):
            continue
        candidates.append((len(themes), -abs(len(text) - 105), -position, text))
    return max(candidates, default=(0, 0, 0, ""))


def import_reviews(source):
    films = film_matches()
    candidates = defaultdict(lambda: defaultdict(list))
    with source.open(encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            match = YEAR.fullmatch(row.get("movie_name") or "")
            if not match:
                continue
            movie = films.get((title_key(match[1]), int(match[2])))
            if movie is None or row.get("grade3") not in {"Good", "Neutral", "Bad"}:
                continue
            rank = excerpt(row.get("content") or "")
            if not rank[-1] or not str(row.get("review_id", "")).isdigit():
                continue
            try:
                original_rating = float(row.get("grade10") or 0)
            except ValueError:
                original_rating = 0
            candidates[movie][row["grade3"]].append((rank, row["review_id"], {
                "id": row["review_id"],
                "text": rank[-1],
                "rating": original_rating if 1 <= original_rating <= 10 else None,
            }))

    result = {}
    for movie, by_sentiment in sorted(candidates.items()):
        selected = []
        seen = set()
        for sentiment in ("Good", "Neutral", "Bad"):
            for _, _, item in sorted(by_sentiment[sentiment], key=lambda candidate: candidate[:2], reverse=True):
                key = title_key(item["text"])
                if key not in seen:
                    selected.append(item)
                    seen.add(key)
                    break
        result[str(movie)] = selected
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=DATA / "review-excerpts.json.gz")
    args = parser.parse_args()
    excerpts = import_reviews(args.source)
    args.output.write_bytes(gzip.compress(
        json.dumps(excerpts, ensure_ascii=False, separators=(",", ":")).encode(),
        mtime=0,
    ))
    print(f"{len(excerpts)} films, {sum(map(len, excerpts.values()))} excerpts")


if __name__ == "__main__":
    main()
