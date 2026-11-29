"""Choose the next recognizable film for an adaptive taste survey."""

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity


SWIPE_LIMIT = 12


def swipe_ids(likes, dislikes, passed=None):
    groups = []
    for values in (likes, dislikes, passed):
        if values is None:
            values = []
        if (not isinstance(values, list) or len(values) > SWIPE_LIMIT
                or any(type(value) is not int or value < 1 for value in values)):
            raise ValueError("Некорректный список фильмов.")
        group = set(values)
        if len(group) != len(values):
            raise ValueError("Каждый фильм можно оценить один раз.")
        groups.append(group)

    answered = set.union(*groups)
    total = sum(len(group) for group in groups)
    if len(answered) != total or total > SWIPE_LIMIT:
        raise ValueError("Каждый фильм можно оценить один раз. В подборке до 12 карточек.")
    return groups, answered


def next_movie(index, movies, likes, dislikes, answered):
    if index is None or len(answered) >= SWIPE_LIMIT:
        return None
    candidates = [movie for movie in movies
                  if movie.id not in answered and movie.id in index.positions]
    if not candidates:
        return None

    positions = [index.positions[movie.id] for movie in candidates]
    recognition = np.log1p([movie.votes or 0 for movie in candidates])
    recognition /= max(1., recognition.max())
    base = .62 * recognition + .38 * index.bayes[positions] / 10
    score = base
    content, _ = index.content_scores({}, sorted(likes), sorted(dislikes))
    if content is not None:
        score = .48 * base + .52 * content[positions]

    # Regularly try a different part of the catalogue so a single answer
    # cannot fill the whole deck with close variants of the same film.
    if answered and (content is None or len(answered) % 3 == 2):
        shown = [index.positions[key] for key in sorted(answered) if key in index.positions]
        if shown:
            overlap = cosine_similarity(index.terms[positions], index.terms[shown]).max(axis=1)
            score = score - .17 * overlap
    return candidates[int(np.argmax(score))]
