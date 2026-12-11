"""Verify Russian overviews in a clean, already installed offline worker."""
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path


def has_russian_prose(text):
    russian = len(re.findall(r"[а-яё]", text, re.IGNORECASE))
    latin = len(re.findall(r"[a-z]", text, re.IGNORECASE))
    return russian >= 8 and russian >= .45 * latin


def main():
    worker, manifest = map(Path, sys.argv[1:])
    expected = json.loads(manifest.read_text(encoding="utf-8"))
    counts = (expected["existing_russian"], expected["from_russian_sources"], expected["translated"])
    missing = {row["id"] for row in expected["without_source_text"]}
    if sum(counts) + len(missing) != expected["catalog_movies"]:
        raise SystemExit("Incomplete catalog localization manifest")
    with tempfile.TemporaryDirectory(prefix="mise-catalog-offline-") as home:
        env = {
            **os.environ, "CINEAI_HOME": home, "CINEAI_ENV": str(Path(home) / "offline.env"),
            "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9",
        }
        commands = [
            {"id": 1, "method": "evening_query", "params": {"query": "Что-нибудь смешное до 90 минут"}},
            {"id": 2, "method": "evening_query", "params": {"query": "Напряжённый триллер, только не ужасы"}},
        ]
        result = subprocess.run([str(worker.resolve())], input="".join(json.dumps(row)+"\n" for row in commands),
                                env=env, encoding="utf-8", check=True, stdout=subprocess.PIPE, timeout=120)
        messages = [json.loads(line) for line in result.stdout.splitlines()]
        if messages[0] != {"event": "ready"} or len(messages) != 3:
            raise SystemExit(f"Unexpected installed worker response: {messages}")
        for reply, required in zip(messages[1:], ("Комедия", "Триллер")):
            answer = reply["result"]
            if answer["status"] != "results" or not answer["films"]:
                raise SystemExit(f"No compatible films for {required}")
            for film, _ in answer["films"]:
                genres = film["genres"].split("|")
                if required not in genres or (required == "Триллер" and "Ужасы" in genres):
                    raise SystemExit(f"Wrong genres for {film['id']}: {genres}")
                if required == "Комедия" and not 0 < film["runtime"] <= 90:
                    raise SystemExit(f"Wrong runtime for {film['id']}: {film['runtime']}")
                if not has_russian_prose(film["overview"]):
                    raise SystemExit(f"Missing Russian RPC synopsis for film {film['id']}")
        with closing(sqlite3.connect(Path(home) / "movies.db")) as db:
            rows = db.execute("SELECT id, overview FROM movie").fetchall()
        untranslated = [key for key, text in rows if key not in missing and not has_russian_prose(text or "")]
        if len(rows) != expected["catalog_movies"] or untranslated:
            raise SystemExit(f"Unexpected installed catalog: {len(rows)} titles; untranslated={untranslated[:12]}")
        print(json.dumps({"catalog_movies": len(rows), "russian_overviews": len(rows)-len(missing),
                          "evening_queries_verified": len(commands)}))


if __name__ == "__main__":
    main()
