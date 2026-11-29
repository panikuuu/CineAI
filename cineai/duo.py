"""Find movies supported by both viewers' explicitly selected favourites."""
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from cineai.models import Movie
from cineai.recommender import get_index, movie_lookup, parts


def selected_ids(values, valid_ids):
    if (not isinstance(values, list) or not 2 <= len(values) <= 5
            or any(type(value) is not int or value not in valid_ids for value in values)
            or len(values) != len(set(values))):
        raise ValueError("Каждый зритель должен выбрать от двух до пяти разных фильмов.")
    return sorted(values)


def explain(candidate, favourite):
    """Name an actual overlapping attribute when the catalogue provides one."""
    shared_directors = set(parts(candidate.director)) & set(parts(favourite.director))
    if shared_directors:
        return f"Как у фильма «{favourite.title}», режиссёр — {min(shared_directors)}."
    shared_cast = set(parts(candidate.cast)) & set(parts(favourite.cast))
    if shared_cast:
        return f"{min(shared_cast)} играет и в фильме «{favourite.title}»."
    shared_genre = [genre for genre in parts(candidate.genres) if genre in parts(favourite.genres)]
    if shared_genre:
        return f"Общий жанр с «{favourite.title}» — {shared_genre[0].lower()}."
    return f"Похож на «{favourite.title}» по содержанию."


def suggest(likes_a, likes_b, max_runtime=0):
    """Rank by the weaker viewer match first, with room for strong shared taste."""
    if type(max_runtime) is not int or not 0 <= max_runtime <= 600:
        raise ValueError("Укажите длительность в минутах от 1 до 600 или выберите любой хронометраж.")
    index = get_index()
    if index is None:
        return []
    first = selected_ids(likes_a, index.positions)
    second = selected_ids(likes_b, index.positions)
    blocked = set(first) | set(second)

    first_similarity = cosine_similarity(index.terms, index.terms[[index.positions[key] for key in first]])
    second_similarity = cosine_similarity(index.terms, index.terms[[index.positions[key] for key in second]])
    first_score = first_similarity.mean(axis=1)
    second_score = second_similarity.mean(axis=1)
    balanced = .70 * np.minimum(first_score, second_score) + .30 * (first_score + second_score) / 2
    eligible = {int(movie_id) for movie_id in index.ids} - blocked
    if max_runtime:
        eligible = {movie_id for (movie_id,) in Movie.query.with_entities(Movie.id)
                    .filter(Movie.runtime > 0, Movie.runtime <= max_runtime)} - blocked

    order = np.lexsort((index.ids, -index.bayes, -balanced))
    ranked = [pos for pos in order if index.ids[pos] in eligible and first_score[pos] > 0 and second_score[pos] > 0][:12]
    movies = movie_lookup([int(index.ids[pos]) for pos in ranked])
    return [
        {
            "movie": movies[int(index.ids[pos])],
            "reason_a": explain(index.movies[pos], index.movies[index.positions[first[first_similarity[pos].argmax()]]]),
            "reason_b": explain(index.movies[pos], index.movies[index.positions[second[second_similarity[pos].argmax()]]]),
        }
        for pos in ranked
    ]
