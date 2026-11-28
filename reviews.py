"""Local review persistence and small, evidence-backed ranking adjustments."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from sqlalchemy import and_
from sqlalchemy.dialects.sqlite import insert

from models import Movie, Rating, Review, User, db
from recommender import get_index


@lru_cache(maxsize=1)
def public_reviews():
    with (Path(__file__).parent / "data" / "review-headlines.json").open(encoding="utf-8") as source:
        return json.load(source)


def film_reviews(service, id):
    if type(id) is not int or not db.session.get(Movie, id):
        raise ValueError("Фильм не найден.")
    rows = (
        db.session.query(Review, User.username, Rating.value)
        .join(User, User.id == Review.user_id)
        .outerjoin(Rating, and_(Rating.user_id == Review.user_id, Rating.movie_id == Review.movie_id))
        .filter(Review.movie_id == id)
        .order_by(Review.updated.desc())
        .all()
    )
    mine = None
    local = []
    for review, username, value in rows:
        item = {"author": username, "text": review.body, "rating": value, "spoiler": review.spoiler}
        if service.user and service.user.id == review.user_id:
            mine = item
        else:
            local.append(item)
    source = public_reviews().get(str(id))
    return {"mine": mine, "local": local[:20],
            "external": source["reviews"] if source else [],
            "source_url": f"https://www.imdb.com/title/{source['imdb']}/reviews/" if source else None}


def save_review(service, id, body, score, spoiler=False):
    service._require()
    if type(id) is not int or not db.session.get(Movie, id):
        raise ValueError("Фильм не найден.")
    if not isinstance(body, str) or not 10 <= len(body.strip()) <= 2000:
        raise ValueError("Отзыв должен содержать от 10 до 2000 символов.")
    if type(score) is not int or not 1 <= score <= 10 or type(spoiler) is not bool:
        raise ValueError("Выберите оценку от 1 до 10.")
    keys = {"user_id": service.user.id, "movie_id": id}
    updated = datetime.utcnow()
    rating = {"value": score, "updated": updated}
    review = {"body": body.strip(), "spoiler": spoiler, "updated": updated}
    for model, values in ((Review, review), (Rating, rating)):
        statement = insert(model).values(**keys, **values).on_conflict_do_update(
            index_elements=["user_id", "movie_id"], set_=values,
        )
        db.session.execute(statement)
    db.session.commit()
    return film_reviews(service, id)


def delete_review(service, id):
    service._require()
    if type(id) is not int or not db.session.get(Movie, id):
        raise ValueError("Фильм не найден.")
    record = db.session.get(Review, (service.user.id, id))
    if record:
        db.session.delete(record)
        db.session.commit()
    return film_reviews(service, id)


def related_reviewers(user_id, ratings):
    if len(ratings) < 2:
        return {}
    differences = defaultdict(list)
    for viewer, movie, value in db.session.query(Rating.user_id, Rating.movie_id, Rating.value).filter(
        Rating.user_id != user_id, Rating.movie_id.in_(ratings),
        Rating.user_id.in_(db.session.query(Review.user_id)),
    ):
        differences[viewer].append(abs(ratings[movie] - value))
    return {
        viewer: min(1, len(gaps) / 4) * (1 - sum(gaps) / len(gaps) / 3)
        for viewer, gaps in differences.items()
        if len(gaps) >= 2 and sum(gaps) / len(gaps) <= 2
    }


def review_adjustments(service, ratings):
    if not service.user or not ratings:
        return {}
    index = get_index()
    if index is None:
        return {}
    user_id = service.user.id
    own = Review.query.filter_by(user_id=user_id).order_by(Review.updated.desc()).limit(16).all()
    boost = {}
    if own:
        scores = np.array([(ratings.get(r.movie_id, 5.5) - 5.5) / 4.5 for r in own])
        vectors = index.vectorizer.transform([r.body for r in own])
        profile = (vectors.T @ scores) / max(1, np.linalg.norm(scores))
        affinities = np.clip(index.terms @ profile, -1, 1)
        for position in np.flatnonzero(np.abs(affinities) >= .08):
            strength = .035 * float(affinities[position])
            boost[int(index.ids[position])] = (strength, "Совпадает с темами из ваших отзывов.")

    viewers = related_reviewers(user_id, ratings)
    if not viewers:
        return boost
    neighbors = defaultdict(list)
    for movie, viewer, value in db.session.query(Review.movie_id, Review.user_id, Rating.value).join(
        Rating, and_(Rating.user_id == Review.user_id, Rating.movie_id == Review.movie_id),
    ).filter(Review.user_id.in_(viewers)):
        neighbors[movie].append((viewers[viewer], (value - 5.5) / 4.5))
    for movie, votes in neighbors.items():
        weighted = sum(weight * value for weight, value in votes)
        strength = .045 * weighted / (.5 + sum(weight for weight, _ in votes))
        amount, explanation = boost.get(movie, (0., ""))
        if strength > max(.012, amount):
            explanation = "Понравился автору отзыва с близкими к вашим оценками."
        boost[movie] = (max(-.055, min(.055, amount + strength)), explanation)
    return boost
