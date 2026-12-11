"""Read movie reviews from the authenticated TMDB API on demand."""
import os
import re

import requests

from cineai.models import Movie, db


def _review(row):
    if not isinstance(row, dict):
        return None
    key, text = row.get("id"), row.get("content")
    if not isinstance(key, str) or not key or not isinstance(text, str) or not text.strip():
        return None
    details = row.get("author_details")
    details = details if isinstance(details, dict) else {}
    author = next((name.strip() for name in (row.get("author"), details.get("username"))
                   if isinstance(name, str) and name.strip()), "Пользователь TMDB")
    rating = details.get("rating")
    url = row.get("url")
    return {
        "id": key,
        "author": author,
        "text": text.strip(),
        "rating": rating if type(rating) in (float, int) and 0 <= rating <= 10 else None,
        "url": url if isinstance(url, str) and re.fullmatch(
            r"https://(?:www\.)?themoviedb\.org/review/[a-zA-Z0-9]+", url
        ) else None,
    }


def tmdb_reviews(id):
    if type(id) is not int or not 0 < id <= 2_147_483_647 or not db.session.get(Movie, id):
        raise ValueError("Фильм не найден.")
    token = os.getenv("TMDB_READ_ACCESS_TOKEN", "").strip()
    key = os.getenv("TMDB_API_KEY", "").strip()
    if not token and not key:
        return {"status": "missing_key"}

    headers = {"Accept": "application/json"}
    params = {"page": 1}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    else:
        params["api_key"] = key

    for language in ("ru-RU", "en-US"):
        try:
            response = requests.get(
                f"https://api.themoviedb.org/3/movie/{id}/reviews",
                headers=headers, params={**params, "language": language},
                timeout=(2, 4), allow_redirects=False,
            )
        except requests.exceptions.InvalidHeader:
            return {"status": "auth_error"}
        except requests.RequestException:
            return {"status": "network_error"}
        if response.status_code in (401, 403):
            return {"status": "auth_error"}
        if response.status_code == 404:
            return {"status": "not_found"}
        if response.status_code != 200:
            return {"status": "unavailable"}

        try:
            data = response.json()
        except ValueError:
            return {"status": "unavailable"}
        if not isinstance(data, dict) or data.get("id") != id or not isinstance(data.get("results"), list):
            return {"status": "unavailable"}
        if not data["results"]:
            continue
        reviews = {}
        for row in data["results"]:
            item = _review(row)
            if item:
                reviews[item["id"]] = item
        if not reviews:
            return {"status": "unavailable"}
        total = data.get("total_results")
        return {"status": "ready", "language": language, "reviews": list(reviews.values()),
                "total": max(total, len(reviews)) if type(total) is int else len(reviews)}
    return {"status": "empty"}
