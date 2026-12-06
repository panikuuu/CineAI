"""Local review persistence and small, evidence-backed ranking adjustments."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import gzip
import json
from functools import lru_cache
from cineai.paths import DATA

import numpy as np
from sqlalchemy import and_
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError

from cineai.models import Movie, Rating, Review, User, db
from cineai.franchises import recommendation_group
from cineai.ratings import UNSET, rating_values, upsert_rating
from cineai.recommender import get_index


@lru_cache(maxsize=1)
def public_reviews():
    with (DATA / "review-headlines.json").open(encoding="utf-8") as source:
        return json.load(source)


@lru_cache(maxsize=1)
def russian_review_excerpts():
    with gzip.open(DATA / "review-excerpts.json.gz", "rt", encoding="utf-8") as source:
        return json.load(source)


def film_reviews(service, id):
    if type(id) is not int or not db.session.get(Movie, id):
        raise ValueError("Фильм не найден.")
    rows = (
        db.session.query(Review, User.username, Rating.value, Rating.personal_score)
        .join(User, User.id == Review.user_id)
        .outerjoin(Rating, and_(Rating.user_id == Review.user_id, Rating.movie_id == Review.movie_id))
        .filter(Review.movie_id == id)
        .order_by(Review.updated.desc())
        .all()
    )
    mine = None
    local = []
    for review, username, value, total in rows:
        item = {"author": username, "text": review.body, "rating": value, "spoiler": review.spoiler,
                "personal_score": total}
        if service.user and service.user.id == review.user_id:
            mine = item
        else:
            local.append(item)
    source = public_reviews().get(str(id))
    return {"mine": mine, "local": local[:20],
            "external": source["reviews"] if source else [],
            "source_url": f"https://www.imdb.com/title/{source['imdb']}/reviews/" if source else None,
            "russian_excerpts": russian_review_excerpts().get(str(id), []),
            "tmdb_url": f"https://www.themoviedb.org/movie/{id}/reviews"}


def save_review(service, id, body, score=UNSET, spoiler=False, *, criteria=UNSET):
    service._require()
    if type(id) is not int or not db.session.get(Movie, id):
        raise ValueError("Фильм не найден.")
    if not isinstance(body, str) or not 10 <= len(body.strip()) <= 2000:
        raise ValueError("Отзыв должен содержать от 10 до 2000 символов.")
    if type(spoiler) is not bool:
        raise ValueError("Некорректная отметка о спойлерах.")
    keys = {"user_id": service.user.id, "movie_id": id}
    rating = None
    if score is not UNSET or criteria is not UNSET:
        rating = rating_values(score, criteria)
    elif db.session.get(Rating, (service.user.id, id)) is None:
        raise ValueError("Оцените произведение по пяти критериям.")
    review = {"body": body.strip(), "spoiler": spoiler, "updated": datetime.utcnow()}
    statement = insert(Review).values(**keys, **review).on_conflict_do_update(
        index_elements=[Review.user_id, Review.movie_id], set_=review,
    )
    try:
        db.session.execute(statement)
        if rating is not None:
            upsert_rating(**keys, values=rating, preserve_matching_score=criteria is UNSET,
                          mode="breakdown" if criteria is not UNSET else "impression")
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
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
    differences = defaultdict(lambda: defaultdict(list))
    for viewer, movie, value in db.session.query(Rating.user_id, Rating.movie_id, Rating.value).filter(
        Rating.user_id != user_id, Rating.movie_id.in_(ratings),
        Rating.user_id.in_(db.session.query(Review.user_id)),
    ):
        differences[viewer][recommendation_group(movie)].append(abs(ratings[movie] - value))
    averages = {viewer: [sum(gaps) / len(gaps) for gaps in groups.values()] for viewer, groups in differences.items()}
    return {
        viewer: min(1, len(gaps) / 4) * (1 - sum(gaps) / len(gaps) / 3)
        for viewer, gaps in averages.items()
        if len(gaps) >= 2 and sum(gaps) / len(gaps) <= 2
    }


def review_adjustments(service, ratings):
    if not service.user or not ratings:
        return {}
    index = get_index()
    if index is None:
        return {}
    user_id = service.user.id
    own, used = [], set()
    for review in Review.query.filter_by(user_id=user_id).order_by(Review.updated.desc(), Review.movie_id):
        group = recommendation_group(review.movie_id)
        if group not in used:
            own.append(review)
            used.add(group)
        if len(own) == 16:
            break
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
