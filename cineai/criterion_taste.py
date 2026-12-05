"""Translate repeated, distinct criterion preferences into a bounded ranking bonus."""

from collections import defaultdict
from typing import NamedTuple

from cineai.film_metadata import cinematic_facets
from cineai.franchises import recommendation_group
from cineai.ratings import CRITERIA


MAX_BONUS = .09
MIN_EXAMPLE_COUNT = 2
PROFILE_SHRINKAGE = 2.
EXPLANATION_THRESHOLD = .008

CRITERION_NAMES = {
    "story": "сюжет и сценарий",
    "acting": "актёрскую игру",
    "direction": "режиссуру и темп",
    "visual_sound": "визуал и звук",
    "atmosphere": "атмосферу",
}


class CriterionPreference(NamedTuple):
    strength: float
    examples: tuple[tuple[str, int], ...]


def distinct_criteria(breakdown):
    """Use marked differences from the other scores rather than rating generosity."""
    total = sum(breakdown[key] for key in CRITERIA)
    signals = {}
    for key in CRITERIA:
        value = breakdown[key]
        delta = value - (total - value) / (len(CRITERIA) - 1)
        if (value >= 8 and delta >= 1.) or (value <= 5 and delta <= -1.):
            signals[key] = max(-1., min(1., delta / 4.))
    return signals


def criterion_preferences(index, ratings, detailed, less):
    if not detailed:
        return {}
    candidates = [(movie_id, distinct_criteria(breakdown)) for movie_id, breakdown in detailed.items()
                  if movie_id in ratings and movie_id in index.positions and movie_id not in less]
    if sum(any(value > 0 for value in signal.values()) for _, signal in candidates) < MIN_EXAMPLE_COUNT:
        return {}
    evidence = defaultdict(dict)
    for movie_id, signals in candidates:
        if not signals:
            continue
        movie = index.movies[index.positions[movie_id]]
        for facet in cinematic_facets(movie):
            criterion = facet["criterion"]
            if criterion in signals:
                key = (criterion, facet["key"])
                group = recommendation_group(movie_id)
                item = (signals[criterion], facet["confidence"], movie, detailed[movie_id][criterion])
                current = evidence[key].get(group)
                if current is None or (abs(item[0] * item[1]), -movie_id) > (abs(current[0] * current[1]), -current[2].id):
                    evidence[key][group] = item

    preferences = {}
    for key, groups in evidence.items():
        sources = groups.values()
        positive = [item for item in sources if item[0] > 0]
        if len(positive) < MIN_EXAMPLE_COUNT:
            continue
        strength = sum(value * confidence for value, confidence, _, _ in sources)
        if strength > 0:
            confidence_mass = sum(confidence for _, confidence, _, _ in sources)
            strongest = sorted(positive, key=lambda item: (-item[0] * item[1], item[2].id))[:2]
            preferences[key] = CriterionPreference(strength / (PROFILE_SHRINKAGE + confidence_mass),
                                                   tuple((movie.title, mark) for _, _, movie, mark in strongest))
    return preferences


def criterion_match(facets, preferences):
    best = 0.
    matched = None
    for facet in facets:
        preference = preferences.get((facet["criterion"], facet["key"]))
        score = MAX_BONUS * preference.strength * facet["confidence"] if preference else 0.
        if score > best:
            best, matched = score, facet
    return best, matched


def criterion_explanation(facet, preference):
    criterion = CRITERION_NAMES[facet["criterion"]]
    label = facet["label"]
    examples = " и ".join(f"«{title}» ({mark}/10)" for title, mark in preference.examples)
    if facet["sources"] == ["cast"]:
        feature = f"В ролях — {label}."
    elif facet["sources"] == ["director"]:
        feature = f"Режиссёр — {label}."
    else:
        feature = f"Общая черта — {label.lower()}."
    return f"{feature} Вы высоко оценили {criterion} у фильмов {examples}."
