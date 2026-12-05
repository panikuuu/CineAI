"""Explain how two films relate to a viewer's local taste profile."""
from sklearn.metrics.pairwise import cosine_similarity

from cineai.franchises import recommendation_group
from cineai.recommender import get_index


def compare_fit(service, ids):
    if not isinstance(ids, list) or len(ids) != 2 or any(type(i) is not int for i in ids):
        raise ValueError("Выберите два разных фильма.")
    index = get_index()
    if index is None or len(set(ids)) != 2 or any(i not in index.positions for i in ids):
        raise ValueError("Выберите два разных фильма из каталога.")
    # Remove both candidates from the profile so that their own ratings cannot
    # make them appear similar to themselves.
    groups = {recommendation_group(i) for i in ids}
    ratings = {i: score for i, score in service.user_ratings.items() if recommendation_group(i) not in groups}
    picks = sorted(i for i in service._marks("pick") if recommendation_group(i) not in groups)
    less = sorted(i for i in service.less_ids if recommendation_group(i) not in groups)
    scores, profile = index.content_scores(ratings, picks, less)
    if scores is None:
        return []

    anchors, weights = profile
    positive = weights > 0
    result = []
    for movie_id in ids:
        position = index.positions[movie_id]
        anchor = None
        if positive.any():
            affinities = cosine_similarity(index.terms[position], index.terms[anchors[positive]])[0]
            strengths = affinities * weights[positive]
            closest = strengths.argmax()
            if affinities[closest] >= .12:
                anchor = index.movies[anchors[positive][closest]].title
        result.append({"id": movie_id, "fit": float(scores[position]), "anchor": anchor})
    return result
