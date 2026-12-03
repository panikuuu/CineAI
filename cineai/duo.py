"""Balance the preferences of everyone attending a movie night."""
import secrets

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.dialects.sqlite import insert

from cineai.film_metadata import film_facets
from cineai.models import db, EveningVote, Mark, Movie, Rating
from cineai.recommender import get_index, movie_lookup, parts


def selected_ids(values, valid_ids, minimum=2):
    if (not isinstance(values, list) or not minimum <= len(values) <= 5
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


def favourites(user_id):
    score = Rating.personal_score
    return [movie_id for (movie_id,) in db.session.query(Rating.movie_id)
            .filter(Rating.user_id == user_id, score >= 8)
            .order_by(score.desc(), Rating.updated.desc(), Rating.movie_id).limit(5)]


def connect(service, username=None, password=None, token=None):
    if token is not None:
        from cineai.models import User
        if token not in service.evening_profiles:
            raise ValueError("Подключите профиль повторно.")
        user = db.session.get(User, service.evening_profiles[token])
    elif username is None:
        service._require()
        user = service.user
    else:
        user = service.authenticate(username, password)
    token = next((t for t, uid in service.evening_profiles.items() if uid == user.id), None)
    if token is None:
        token = secrets.token_urlsafe(24)
        service.evening_profiles[token] = user.id
    ids = favourites(user.id)
    movies = movie_lookup(ids)
    return dict(token=token, username=user.username, favourites=[movies[i] for i in ids])


def members(service, tokens):
    if not isinstance(tokens, list) or len(tokens) < 2:
        raise ValueError("Добавьте хотя бы двух зрителей.")
    ids = []
    for token in tokens:
        if token is None:
            ids.append(None)
        elif token in service.evening_profiles:
            ids.append(service.evening_profiles[token])
        else:
            raise ValueError("Подключите профиль повторно.")
    known = [i for i in ids if i is not None]
    if len(set(known)) != len(known):
        raise ValueError("Каждому зрителю нужен отдельный профиль.")
    return ids


def lineup_key(ids):
    if None not in ids:
        return ",".join(str(i) for i in sorted(ids))


def choose(service, tokens, movie_id):
    ids = members(service, tokens)
    key = lineup_key(ids)
    if not key or type(movie_id) is not int or not db.session.get(Movie, movie_id):
        raise ValueError("Для сохранения выбора подключите все профили и выберите фильм.")
    db.session.execute(insert(EveningVote).on_conflict_do_nothing(),
                       [dict(lineup=key, user_id=i, movie_id=movie_id, value=0) for i in ids])
    db.session.commit()
    votes = {row.user_id: row.value for row in EveningVote.query.filter_by(lineup=key, movie_id=movie_id)}
    return [votes[i] for i in ids]


def vote(service, tokens, voter, movie_id, value):
    ids = members(service, tokens)
    if (type(voter) is not int or not 0 <= voter < len(ids) or type(value) is not int
            or value not in (-1, 0, 1) or None in ids):
        raise ValueError("Проверьте состав и оценку.")
    row = db.session.get(EveningVote, (lineup_key(ids), movie_id, ids[voter]))
    if row is None:
        raise ValueError("Сначала подтвердите фильм.")
    row.value = value
    db.session.commit()


def suggest_group(service, viewers, max_runtime=0, watched="all", avoid_genres=None):
    index = get_index()
    if index is None:
        return []
    ids = members(service, [v.get("token") for v in viewers])
    if watched not in ("all", "any", "off"):
        raise ValueError("Выберите режим учёта просмотренного.")
    anchors, histories, manual_picks = [], [], set()
    for viewer, uid in zip(viewers, ids):
        imported = favourites(uid) if uid is not None else []
        manual = selected_ids(viewer["likes"], index.positions, 0 if imported else 2)
        manual_picks.update(manual)
        anchors.append(list(dict.fromkeys(manual + imported)))
        history = set()
        if uid is not None and watched != "off":
            history.update(i for (i,) in db.session.query(Rating.movie_id).filter_by(user_id=uid))
            history.update(i for (i,) in db.session.query(Mark.movie_id).filter_by(user_id=uid, kind="seen"))
        histories.append(history)
    adjustments = [{} for _ in ids]
    key = lineup_key(ids)
    if key:
        for row in EveningVote.query.filter(EveningVote.lineup == key, EveningVote.value != 0):
            seat = ids.index(row.user_id)
            adjustments[seat][row.movie_id] = row.value
            histories[seat].add(row.movie_id)
    blocked = (set.intersection(*histories) if watched == "all" else
               set.union(*histories) if watched == "any" else set())
    return rank(index, anchors, max_runtime, blocked | manual_picks, adjustments, avoid_genres)


def rank(index, anchors, max_runtime, blocked, adjustments, avoid_genres=None):
    if type(max_runtime) is not int or not 0 <= max_runtime <= 600:
        raise ValueError("Укажите длительность в минутах от 1 до 600 или выберите любой хронометраж.")
    if avoid_genres is not None and (not isinstance(avoid_genres, list) or len(avoid_genres) > 30
                                    or any(not isinstance(genre, str) or not genre.strip() or len(genre) > 60
                                           for genre in avoid_genres)):
        raise ValueError("Укажите список жанров, которые хотите исключить.")
    nearest, scores = [], []
    for likes, votes in zip(anchors, adjustments):
        positions = [index.positions[i] for i in likes]
        similarity = cosine_similarity(index.terms, index.terms[positions])
        nearest.append(np.array(positions)[similarity.argmax(axis=1)])
        score = similarity.mean(axis=1)
        if votes:
            # Project a single signed taste vector per viewer onto the catalogue.
            positions = [index.positions[i] for i in votes]
            taste = index.terms[positions].T @ np.array(list(votes.values()))
            score = score + .45 * (index.terms @ taste) / len(votes)
        scores.append(score)
    weakest = np.min(scores, axis=0)
    balanced = .70 * weakest + .30 * np.mean(scores, axis=0)
    eligible = {int(movie_id) for movie_id in index.ids} - blocked
    if max_runtime:
        eligible = {movie_id for (movie_id,) in Movie.query.with_entities(Movie.id)
                    .filter(Movie.runtime > 0, Movie.runtime <= max_runtime)} - blocked
    avoided = {genre.strip().casefold() for genre in avoid_genres or ()}
    if avoided:
        eligible.difference_update(movie.id for movie in index.movies if movie.id in eligible
                                   and avoided.intersection(g.casefold() for g in (*parts(movie.genres), *film_facets(movie))))

    order = np.lexsort((index.ids, -index.bayes, -balanced))
    ranked = [pos for pos in order if index.ids[pos] in eligible and weakest[pos] > 0][:12]
    movies = movie_lookup([int(index.ids[pos]) for pos in ranked])
    return [
        {
            "movie": movies[int(index.ids[pos])],
            "reasons": [explain(index.movies[pos], index.movies[closest[pos]]) for closest in nearest],
        }
        for pos in ranked
    ]


def suggest(likes_a, likes_b, max_runtime=0, avoid_genres=None):
    index = get_index()
    if index is None:
        return []
    anchors = [selected_ids(likes, index.positions) for likes in (likes_a, likes_b)]
    return [dict(movie=item["movie"], reason_a=item["reasons"][0], reason_b=item["reasons"][1])
            for item in rank(index, anchors, max_runtime, set(anchors[0] + anchors[1]), [{}, {}], avoid_genres)]
