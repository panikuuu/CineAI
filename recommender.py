"""Content, neighbourhood and Bayesian ranking on a shared movie-ID space."""
from __future__ import annotations

import os
import re
from pathlib import Path
from threading import RLock

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, vstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

RATINGS_PATH = Path(__file__).parent / "data" / "ratings.csv.gz"
INDEX_LOCK = RLock()
META_FIELDS = ("id", "title", "original_title", "year", "genres", "director", "cast",
               "overview", "tags", "rating", "votes")
DEFAULT_WEIGHTS = {"BAYES": 0.25, "CONTENT": 0.40, "CF": 0.55}


def parts(text):
    return [part.strip() for part in (text or "").split("|") if part.strip()]


def features(movie):
    tokens = []
    for field, repeats in (("genres", 3), ("director", 3), ("cast", 2), ("tags", 3)):
        for phrase in parts(getattr(movie, field))[:8]:
            token = re.sub(r"[^\w]+", "_", phrase.casefold()).strip("_")
            if token:
                tokens.extend([field + "_" + token] * repeats)
    return " ".join(tokens) + " " + (movie.overview or movie.title or "film")


def bayesian(means, counts, prior=None, strength=None):
    counts = np.asarray(counts, dtype=float)
    means = np.asarray(means, dtype=float)
    positive = counts > 0
    if prior is None:
        prior = float(means[positive].mean()) if positive.any() else 5.5
    if strength is None:
        strength = max(1., np.quantile(counts[positive], .65)) if positive.any() else 1.
    return (counts * means + strength * prior) / (counts + strength)


def read_ratings():
    return pd.read_csv(RATINGS_PATH, usecols=["userId", "tmdbId", "rating", "timestamp"])


def make_matrix(frame, positions, scale):
    """One row per user, one column per catalog movie; nonzeros are actual votes."""
    frame = frame[frame.tmdbId.isin(positions)]
    # A few MovieLens IDs can map to the same TMDB film. Keep the latest vote.
    if frame.duplicated(["userId", "tmdbId"]).any():
        if "timestamp" in frame:
            frame = frame.sort_values("timestamp", kind="stable")
        frame = frame.drop_duplicates(["userId", "tmdbId"], keep="last")
    users, names = pd.factorize(frame.userId)
    values = frame.rating.to_numpy(dtype=float) * scale
    return csr_matrix((values, (users, frame.tmdbId.map(positions))),
                      shape=(len(names), len(positions)))


class CatalogIndex:
    def __init__(self, movies, training, prior_scores=None):
        self.movies = list(movies)
        self.positions = {movie.id: idx for idx, movie in enumerate(self.movies)}
        self.ids = np.array(list(self.positions), dtype=int)
        self.terms = TfidfVectorizer(dtype=np.float32, strip_accents="unicode",
                                     token_pattern=r"(?u)\b\w+\b").fit_transform(
                                         features(movie) for movie in self.movies)
        self.bayes = (np.asarray(prior_scores) if prior_scores is not None else
                      bayesian([movie.rating or 0 for movie in self.movies],
                               [movie.votes or 0 for movie in self.movies]))
        self.training = make_matrix(training, self.positions, 2.)

    def content_scores(self, ratings, picks, less=()):
        profile = {key: .78 for key in picks if key in self.positions}
        profile.update({key: (value - 5.5) / 4.5 for key, value in ratings.items()
                        if key in self.positions})
        for key in less:
            if key in self.positions:
                profile[key] = min(-.8, profile.get(key, 0.))
        anchors = np.array([self.positions[key] for key in profile], dtype=int)
        if not len(anchors):
            return None, None
        taste = np.array(list(profile.values()))
        # TF-IDF rows have unit norm, so their dot products equal cosine similarity.
        # Sum the signed anchor vectors first, avoiding a movies-by-history dense matrix.
        profile_vector = self.terms[anchors].T @ taste
        # A related favourite raises the score; multiple similar dislikes reinforce each other.
        raw = (self.terms @ profile_vector) / max(1., np.linalg.norm(taste))
        return .5 + .5 * np.tanh(3 * raw), (anchors, taste)

    def collaborative_scores(self, ratings, live, excluded_row=None):
        columns = [self.positions[key] for key in ratings if key in self.positions]
        if not columns:
            return None, None
        taste = np.array([ratings[self.ids[col]] - 5.5 for col in columns])
        matrix = self.training if live is None else vstack([self.training, live], format="csr")
        overlap = matrix[:, columns].copy()
        overlap.data -= 5.5
        observed = overlap.copy()
        observed.data.fill(1.)
        n = np.asarray(observed.sum(axis=1)).ravel()
        denom = np.sqrt(np.asarray(overlap.power(2).sum(axis=1)).ravel() * (observed @ (taste ** 2)))
        cosine = np.divide(overlap @ taste, denom, out=np.zeros_like(denom), where=denom > 0)
        weights = np.where(n >= 2, cosine * n / (n + 6.), 0.)
        if excluded_row is not None:
            weights[excluded_row] = 0.
        neighbours = np.flatnonzero(weights > 0)
        neighbours = neighbours[np.argsort(weights[neighbours])[-40:]]
        if not len(neighbours):
            return None, None
        votes = matrix[neighbours].copy()
        indicators = votes.copy()
        indicators.data.fill(1.)
        mass = indicators.T @ weights[neighbours]
        count = np.asarray(indicators.sum(axis=0)).ravel()
        usable = count >= 2
        local_weights = weights[neighbours]
        prediction = (votes.T @ local_weights + 2 * 5.5) / (mass + 2)
        # Distinguish films many neighbours actually liked from an equally
        # high average backed by two viewers. Unknown ratings are never dislikes.
        likes = votes.copy()
        likes.data = (likes.data >= 8.).astype(float)
        reach = likes.T @ local_weights / local_weights.sum()
        score = prediction / 10 + .20 * reach * (1 - prediction / 10)
        return score, usable

    def diversify(self, candidates, scores, limit):
        """Prefer distinct films when personalized scores are nearly tied."""
        shortlist = np.asarray(candidates[:max(40, 4 * limit)], dtype=int)
        if len(shortlist) < 2:
            return shortlist[:limit]
        similarity = cosine_similarity(self.terms[shortlist])
        remaining = scores[shortlist].copy()
        maximum_overlap = np.zeros(len(shortlist))
        selected = []
        for _ in range(min(limit, len(shortlist))):
            pos = int(np.argmax(remaining - .035 * maximum_overlap))
            selected.append(shortlist[pos])
            remaining[pos] = -np.inf
            maximum_overlap = np.maximum(maximum_overlap, similarity[pos])
        return selected

    def rank(self, ratings, picks, limit, weights=None, live=None, excluded_row=None, allowed=None,
             seen=(), less=()):
        weights = DEFAULT_WEIGHTS if weights is None else weights
        content, anchors = self.content_scores(ratings, picks, less)
        cf, supported = self.collaborative_scores(ratings, live, excluded_row)
        wc = weights["CONTENT"] if content is not None else 0.
        wf = weights["CF"] * len(ratings) / (len(ratings) + 5.)
        cf_weight = wf * supported if supported is not None else 0.
        wb = weights["BAYES"]
        numerator = wb * self.bayes / 10
        if content is not None:
            numerator += wc * content
        if cf is not None:
            numerator += cf_weight * cf
        total = wb + wc + cf_weight
        blended = np.divide(numerator, total, out=self.bayes.copy() / 10, where=total > 0)
        blocked = set(ratings) | set(picks) | set(seen) | set(less)
        order = [idx for idx in np.lexsort((self.ids, -blended)) if self.ids[idx] not in blocked and (allowed is None or self.ids[idx] in allowed)]
        limit = max(0, limit)
        ranked = self.diversify(order, blended, limit) if wc or wf else order[:limit]
        results = []
        for idx in ranked:
            movie = self.movies[idx]
            # Compare positive contributions above each component's neutral level.
            reason = f"Оценка зрителей с учётом числа голосов — {self.bayes[idx]:.1f} из 10."
            best = wb * (self.bayes[idx] / 10 - .55)
            if content is not None and content[idx] > .5 and wc * (content[idx] - .5) > best:
                anchor_ids, strengths = anchors
                links = cosine_similarity(self.terms[idx], self.terms[anchor_ids]).ravel() * strengths
                anchor = self.movies[anchor_ids[np.argmax(links)]]
                reason = f"По содержанию похож на «{anchor.title}»."
                for field, label in (("director", "Тот же режиссёр"), ("cast", "В обоих фильмах играет"),
                                     ("tags", "Общая тема"), ("genres", "Общий жанр")):
                    shared = set(parts(getattr(anchor, field))) & set(parts(getattr(movie, field)))
                    if field == "tags":
                        shared = {tag for tag in shared if re.search("[А-Яа-яЁё]", tag)}
                    if shared:
                        match = sorted(shared)[0]
                        if field == "cast":
                            reason = f"{match} играет и в «{anchor.title}»."
                        else:
                            reason = f"Как в «{anchor.title}». {label} — {match}."
                        break
                best = wc * (content[idx] - .5)
            if cf is not None and supported[idx] and cf[idx] >= .70 and wf * (cf[idx] - .55) > best:
                reason = "Высоко оценили зрители с похожими вкусами."
            results.append((int(self.ids[idx]), reason))
        return results


def clear_cache():
    from flask import current_app
    with INDEX_LOCK:
        current_app.extensions.pop("cineai_index", None)


def get_index():
    from flask import current_app
    from models import Movie, db
    with INDEX_LOCK:
        if "cineai_index" not in current_app.extensions:
            columns = [getattr(Movie, field) for field in META_FIELDS]
            movies = db.session.query(*columns).order_by(Movie.id).all()
            current_app.extensions["cineai_index"] = CatalogIndex(movies, read_ratings()) if movies else None
        return current_app.extensions["cineai_index"]


def movie_lookup(ids):
    from models import Movie
    return {movie.id: movie for movie in Movie.query.filter(Movie.id.in_(ids)).all()}


def top(limit=12, allowed=None):
    index = get_index()
    if index is None:
        return []
    order = index.ids[np.lexsort((index.ids, -index.bayes))]
    ranked = [int(key) for key in order if allowed is None or key in allowed][:max(0, limit)]
    movies = movie_lookup(ranked)
    return [movies[key] for key in ranked]


def similar(movie_id, limit=8, less=()):
    index = get_index()
    if index is None or movie_id not in index.positions:
        return []
    pos = index.positions[movie_id]
    scores = cosine_similarity(index.terms[pos], index.terms).ravel()
    negative_positions = [index.positions[key] for key in less if key in index.positions]
    if negative_positions:
        negative_profile = np.asarray(index.terms[negative_positions].mean(axis=0)).ravel()
        scores -= .45 * (index.terms @ negative_profile)
    order = np.lexsort((index.ids, -index.bayes, -scores))
    ids = [int(index.ids[i]) for i in order if i != pos and scores[i] > 0][:max(0, limit)]
    movies = movie_lookup(ids)
    return [movies[key] for key in ids]


def recommend(ratings, picks, limit=12, user_id=None, allowed=None, seen=(), less=()):
    from models import Rating, db
    index = get_index()
    if index is None:
        return []
    live = None
    if ratings:
        query = db.session.query(Rating.user_id, Rating.movie_id, Rating.value)
        if user_id is not None:
            query = query.filter(Rating.user_id != user_id)
        frame = pd.DataFrame(query.all(), columns=["userId", "tmdbId", "rating"])
        if not frame.empty:
            live = make_matrix(frame, index.positions, 1.)
    weights = {name: float(os.getenv("CINEAI_WEIGHT_" + name, default))
               for name, default in DEFAULT_WEIGHTS.items()}
    if any(not np.isfinite(value) or value < 0 for value in weights.values()):
        raise ValueError("Recommendation weights must be finite and nonnegative")
    ranked = index.rank(ratings, picks, limit, weights, live, allowed=allowed, seen=seen, less=less)
    movies = movie_lookup([key for key, _ in ranked])
    return [(movies[key], explanation) for key, explanation in ranked]
