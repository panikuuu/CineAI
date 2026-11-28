"""Evidence-backed catalogue facets and movie characteristics."""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
from pathlib import Path

from film_traits import (
    AXES, NEGATION, NORMALIZED_TAG_FACETS, NORMALIZED_TRAIT_TAGS, PHRASES, TRAITS, normalize, review_signals, terms,
)
from models import Movie, Review


@lru_cache(maxsize=1)
def profile_supplement():
    path = Path(__file__).parent / "data" / "film-metadata.json.gz"
    try:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            return {int(key): value for key, value in json.load(stream).items()}
    except FileNotFoundError:
        return {}


def _tag_terms(movie):
    return frozenset(map(normalize, terms(movie.tags)))


def film_facets(movie, supplement=None):
    if supplement is None:
        supplement = profile_supplement().get(movie.id, {})
    tags = _tag_terms(movie)
    known = set(map(normalize, terms(movie.genres)))
    labels = set(supplement.get("genres", ()))
    labels.update(facet for facet, supported in NORMALIZED_TAG_FACETS.items()
                  if supported & tags)
    return sorted(label for label in labels if normalize(label) not in known)


def _contains_phrase(overview, trait_id):
    return any(not NEGATION.search(overview[max(0, match.start() - 25):match.start()])
               for match in PHRASES[trait_id].finditer(overview))


def estimate_metric(signals):
    if not signals:
        return {"score": None, "confidence": 0., "uncertainty": .50, "evidence": []}
    positive = sum(weight for trait, weight, _, _ in signals if trait.direction > 0)
    negative = sum(weight for trait, weight, _, _ in signals if trait.direction < 0)
    strongest = max(weight for _, weight, _, _ in signals)
    sources = {name for _, _, _, matches in signals for name in matches}
    # A type of evidence counts once. Repeated tags do not make a film "deeper".
    confidence = min(.94, .24 + .22 * strongest + .09 * min(len(signals), 4)
                     + .045 * min(len(sources) - 1, 3))
    score = .5 + .5 * (positive - negative) / (1.3 + positive + negative)
    # This is a conservative comparison tolerance, not a statistical interval.
    uncertainty = .21 - .15 * confidence
    evidence = [
        {"label": trait.label, "source": source}
        for trait, _, source, _ in sorted(signals, key=lambda row: -row[1])[:4]
    ]
    return {"score": round(score, 3), "confidence": round(confidence, 3),
            "uncertainty": round(uncertainty, 3), "evidence": evidence}


def movie_profile(movie, *, supplement=None, local_reviews=()):
    if supplement is None:
        supplement = profile_supplement().get(movie.id, {})
    facets = film_facets(movie, supplement)
    genres = set(terms(movie.genres)) | set(supplement.get("genres", ()))
    tags = _tag_terms(movie)
    synopsis = (movie.overview or "")[:5000]
    public = supplement.get("reviews", {})
    public_hits = public.get("signals", {})
    plot_tags = set(supplement.get("plot_tags", ()))
    local_hits = Counter(signal for review in set(local_reviews) for signal in review_signals(review))
    matches = defaultdict(list)

    for trait in TRAITS:
        sources = {}
        if genres.intersection(terms(trait.genres)):
            sources["genre"] = .92
        if tags.intersection(NORMALIZED_TRAIT_TAGS[trait.id]):
            sources["tag"] = .82
        if trait.id in PHRASES and _contains_phrase(synopsis, trait.id):
            sources["overview"] = .72
        if trait.id in plot_tags:
            sources["plot_tag"] = .74
        if trait.id in public_hits:
            count = public_hits[trait.id]
            # Repeated reviewer mentions support a trait but are never a vote
            # on the overall quality of the movie.
            sources["public_review"] = .51 + .21 * count / (count + 4) + .10 * count / public["count"]
        if trait.id in local_hits:
            sources["local_review"] = min(.61, .34 + .06 * local_hits[trait.id])
        if sources:
            source = max(sources, key=sources.get)
            weight = trait.strength * min(1., sources[source] + .06 * (len(sources) - 1))
            matches[trait.axis].append((trait, weight, source, sources))

    return {"id": movie.id, "facets": facets,
            "metrics": {axis: estimate_metric(matches[axis]) for axis in AXES}}


def film_metadata(ids):
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 2
            or any(type(value) is not int or value <= 0 for value in ids) or len(set(ids)) != len(ids)):
        raise ValueError("Выберите один фильм или два разных фильма из каталога.")
    movies = {movie.id: movie for movie in Movie.query.filter(Movie.id.in_(ids))}
    if len(movies) != len(ids):
        raise ValueError("Фильм не найден.")
    profiles = []
    for movie_id in ids:
        reviews = (Review.query.with_entities(Review.body)
                   .filter(Review.movie_id == movie_id, Review.spoiler.is_(False))
                   .order_by(Review.updated.desc()).limit(40))
        profiles.append(movie_profile(movies[movie_id], local_reviews=[body for (body,) in reviews]))
    return profiles
