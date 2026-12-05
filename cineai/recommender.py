"""Content, neighbourhood and Bayesian ranking on a shared movie-ID space."""
from __future__ import annotations

import os
import re
from itertools import islice
from threading import RLock

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, vstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from cineai.criterion_taste import EXPLANATION_THRESHOLD, MAX_BONUS, criterion_explanation, criterion_match, criterion_preferences
from cineai.franchises import distinct_films, recommendation_group
from cineai.film_metadata import cinematic_facets
from cineai.latent_taste import LatentTaste
from cineai.paths import DATA

RATINGS_PATH = DATA / "ratings.csv.gz"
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
        self.vectorizer = TfidfVectorizer(dtype=np.float32, strip_accents="unicode",
                                          token_pattern=r"(?u)\b\w+\b")
        self.terms = self.vectorizer.fit_transform(features(movie) for movie in self.movies)
        self.bayes = (np.asarray(prior_scores) if prior_scores is not None else
                      bayesian([movie.rating or 0 for movie in self.movies],
                               [movie.votes or 0 for movie in self.movies]))
        self.training = make_matrix(training, self.positions, 2.)
        self.approvals = self.training.copy()
        self.approvals.data = (self.approvals.data >= 8.).astype(np.float32)
        self.approvals.eliminate_zeros()
        self.approval_totals = np.asarray(self.approvals.sum(axis=0)).ravel()
        self.approval_prior = np.sqrt((self.approval_totals + .5) / (self.approvals.shape[0] + 1.))
        self._latent = None
        self._cinematic_facets = {}

    def content_scores(self, ratings, picks, less=(), interests=None, recent=()):
        profile = {key: value for key, value in (interests or {}).items() if key in self.positions}
        profile.update({key: .78 for key in picks if key in self.positions})
        profile.update({key: (value - 5.5) / 4.5 for key, value in ratings.items()
                        if key in self.positions})
        for key in less:
            if key in self.positions:
                profile[key] = min(-.8, profile.get(key, 0.))
        anchors = np.array([self.positions[key] for key in profile], dtype=int)
        if not len(anchors):
            return None, None
        recent = set(recent)
        group_sizes = {}
        for key in profile:
            group = recommendation_group(key)
            group_sizes[group] = group_sizes.get(group, 0) + 1
        taste = np.array([value * (1.4 if key in recent else 1.) / group_sizes[recommendation_group(key)]
                          for key, value in profile.items()])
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

    def short_history_scores(self, ratings, picks, excluded_row=None):
        """Condition on viewers who gave similar scores to known films."""
        known = {movie_id: 9 for movie_id in picks if movie_id in self.positions}
        known.update({movie_id: value for movie_id, value in ratings.items()
                      if movie_id in self.positions})
        if not 1 <= len(known) < 8 or not self.approvals.shape[0]:
            return None, None
        anchors = np.array([self.positions[movie_id] for movie_id in known])
        scores = np.array(list(known.values()), dtype=float)
        strength = np.abs(scores - 5.5) / 4.5
        observed = self.training[:, anchors].toarray()
        matches = np.maximum(0., 1 - np.abs(observed - scores) / 3.)
        matches *= (observed != 0) * strength
        counts = self.approval_totals
        viewers = matches.shape[0]
        if excluded_row is not None:
            matches[excluded_row, :] = 0.
            counts = counts - self.approvals.getrow(excluded_row).toarray().ravel()
            viewers -= 1
        support = matches.sum(axis=0)
        usable = (support >= 2.) & (strength >= 1 / 3)
        if not usable.any():
            return None, None
        anchors, matches = anchors[usable], matches[:, usable]
        weights, support = strength[usable], support[usable]
        prior = (counts + .5) / (viewers + 1.)
        approvals = self.approvals.T @ matches
        conditional = (approvals + 16 * prior[:, None]) / (support + 16)
        # Discount films many people already know, while shrinking small cohorts
        # back toward the approval frequency in the full training set.
        adjusted = conditional / np.sqrt(prior[:, None] + .035)
        evidence = (conditional - prior[:, None]) * weights
        trustworthy = (approvals >= 2.) & (evidence > .004)
        strongest = np.where(trustworthy, evidence, -np.inf).argmax(axis=1)
        explanations = np.where(trustworthy.any(axis=1), anchors[strongest], -1)
        fade = min(1., (8 - len(known)) / 3.)
        return fade * np.average(adjusted, axis=1, weights=weights), explanations

    def latent_taste(self):
        with INDEX_LOCK:
            if self._latent is None:
                self._latent = LatentTaste(self.approvals, self.approval_totals)
            return self._latent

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
             seen=(), less=(), review_boost=None, short_history=True, learned_taste=True, interests=None,
             detailed=None, recent=()):
        weights = DEFAULT_WEIGHTS if weights is None else weights
        content, anchors = self.content_scores(ratings, picks, less, interests, recent)
        eligible_ratings = (key for key in ratings if key in self.positions)
        unique_ratings = {key: ratings[key] for key in distinct_films(
            sorted(eligible_ratings, key=lambda key: (-abs(ratings[key] - 5.5), key)))}
        cf, supported = self.collaborative_scores(unique_ratings, live, excluded_row)
        wc = weights["CONTENT"] if content is not None else 0.
        wf = weights["CF"] * len(unique_ratings) / (len(unique_ratings) + 5.)
        cf_weight = wf * supported if supported is not None else 0.
        wb = weights["BAYES"]
        numerator = wb * self.bayes / 10
        if content is not None:
            numerator += wc * content
        if cf is not None:
            numerator += cf_weight * cf
        total = wb + wc + cf_weight
        blended = np.divide(numerator, total, out=self.bayes.copy() / 10, where=total > 0)
        short, cohort_anchors = None, None
        short_weight = .35 * min(1., weights["CF"] / DEFAULT_WEIGHTS["CF"])
        if short_history and short_weight:
            unique_picks = list(distinct_films((key for key in picks if key in self.positions), unique_ratings))
            short, cohort_anchors = self.short_history_scores(unique_ratings, unique_picks, excluded_row)
            if short is not None:
                blended += short_weight * short
        latent_bonus = None
        if learned_taste and excluded_row is None and anchors is not None and weights["CF"]:
            anchor_ids, strengths = anchors
            strong = set(ratings) | set(picks) | set(less)
            strong.update(key for key, value in (interests or {}).items() if value >= .4)
            count = len({recommendation_group(key) for key in strong if key in self.positions})
            weight_scale = min(1., weights["CF"] / DEFAULT_WEIGHTS["CF"])
            if 0 < count < 3 and self.approvals.nnz:
                blended += weight_scale * (3 - count) * .05 * self.approval_prior
            if count > 2 and self.approvals.nnz:
                taste_model = self.latent_taste()
                strength = weight_scale * min(2., (count - 2) / 9.)
                latent_bonus = strength * taste_model.score(anchor_ids, strengths)
                blended += latent_bonus
        blocked = {recommendation_group(key) for key in (*ratings, *picks, *seen, *less)}
        review_boost = review_boost or {}
        for movie_id, (amount, _) in review_boost.items():
            if movie_id in self.positions:
                blended[self.positions[movie_id]] += amount
        order = [idx for idx in np.lexsort((self.ids, -blended))
                 if recommendation_group(self.ids[idx]) not in blocked and (allowed is None or self.ids[idx] in allowed)]
        limit = max(0, limit)
        criterion_reasons = {}
        preferences = criterion_preferences(self, ratings, detailed, less)
        if preferences and limit and order:
            # A bounded bonus cannot promote any movie below this shortlist cutoff.
            top = max(40, 4 * limit) if wc or wf else limit
            distinct = list(distinct_films(self.ids[idx] for idx in order))
            cutoff = blended[self.positions[distinct[min(top, len(distinct)) - 1]]] - MAX_BONUS
            with INDEX_LOCK:
                for idx in order:
                    if blended[idx] < cutoff:
                        break
                    if idx not in self._cinematic_facets:
                        self._cinematic_facets[idx] = cinematic_facets(self.movies[idx])
                    bonus, facet = criterion_match(self._cinematic_facets[idx], preferences)
                    blended[idx] += bonus
                    if bonus >= EXPLANATION_THRESHOLD:
                        criterion_reasons[idx] = criterion_explanation(facet, preferences[facet["criterion"], facet["key"]])
            order.sort(key=lambda idx: (-blended[idx], self.ids[idx]))
        order = [self.positions[key] for key in distinct_films(self.ids[idx] for idx in order)]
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
            if cohort_anchors is not None and cohort_anchors[idx] >= 0 and short_weight * short[idx] > .045:
                reference = self.movies[cohort_anchors[idx]]
                if reference.id in ratings:
                    reason = f"Высоко оценили зрители с близкой к вашей оценкой фильма «{reference.title}»."
                else:
                    reason = f"Высоко оценили зрители, которым тоже понравился фильм «{reference.title}»."
            elif latent_bonus is not None and latent_bonus[idx] > .02:
                reference_pos = taste_model.strongest_positive(idx, anchor_ids, strengths)
                if reference_pos is not None:
                    reference = self.movies[reference_pos]
                    reason = f"По оценкам в MovieLens связан с фильмом «{reference.title}» из вашего профиля."
            if idx in criterion_reasons:
                reason = criterion_reasons[idx]
            adjustment, review_reason = review_boost.get(int(self.ids[idx]), (0., ""))
            if adjustment >= .012 and review_reason:
                reason += " " + review_reason
            results.append((int(self.ids[idx]), reason))
        return results


def clear_cache():
    from flask import current_app
    with INDEX_LOCK:
        current_app.extensions.pop("cineai_index", None)


def get_index():
    from flask import current_app
    from cineai.models import Movie, db
    with INDEX_LOCK:
        if "cineai_index" not in current_app.extensions:
            columns = [getattr(Movie, field) for field in META_FIELDS]
            movies = db.session.query(*columns).order_by(Movie.id).all()
            current_app.extensions["cineai_index"] = CatalogIndex(movies, read_ratings()) if movies else None
        return current_app.extensions["cineai_index"]


def movie_lookup(ids):
    from cineai.models import Movie
    return {movie.id: movie for movie in Movie.query.filter(Movie.id.in_(ids)).all()}


def top(limit=12, allowed=None):
    index = get_index()
    if index is None:
        return []
    order = index.ids[np.lexsort((index.ids, -index.bayes))]
    ranked = list(islice(distinct_films(int(key) for key in order if allowed is None or key in allowed), max(0, limit)))
    movies = movie_lookup(ranked)
    return [movies[key] for key in ranked]


def similar(movie_id, limit=8, less=(), excluded=(), allowed=None):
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
    candidates = (int(index.ids[i]) for i in order if scores[i] > 0 and (allowed is None or index.ids[i] in allowed))
    ids = list(islice(distinct_films(candidates, (movie_id, *less, *excluded)), max(0, limit)))
    movies = movie_lookup(ids)
    return [movies[key] for key in ids]


def recommend(ratings, picks, limit=12, user_id=None, allowed=None, seen=(), less=(), review_boost=None, interests=None,
              detailed=None, recent=()):
    from cineai.models import Rating, db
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
    ranked = index.rank(ratings, picks, limit, weights, live, allowed=allowed, seen=seen, less=less,
                        review_boost=review_boost, interests=interests, detailed=detailed, recent=recent)
    movies = movie_lookup([key for key, _ in ranked])
    return [(movies[key], explanation) for key, explanation in ranked]
