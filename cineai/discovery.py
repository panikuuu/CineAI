"""Time-bounded taste signals from browsing and deliberate actions."""
from collections import Counter
from datetime import datetime, timedelta

from cineai.film_metadata import film_facets
from cineai.franchises import recommendation_group
from cineai.models import DiscoverySignal, RecentView, db
from cineai.recommender import movie_lookup, parts


def remember(user_id, kind, key):
    now = datetime.utcnow()
    db.session.merge(DiscoverySignal(user_id=user_id, kind=kind, key=str(key), updated=now))
    DiscoverySignal.query.filter(DiscoverySignal.user_id == user_id,
                                 DiscoverySignal.updated < now - timedelta(days=7)).delete()
    db.session.commit()


def movie_topics(movie):
    return frozenset(label.casefold() for label in (*parts(movie.genres), *film_facets(movie)))


def browse_weights(user_id):
    now = datetime.utcnow()
    cutoff = now - timedelta(days=7)
    recent = RecentView.query.filter(RecentView.user_id == user_id, RecentView.opened >= cutoff)\
        .order_by(RecentView.opened.desc()).limit(12).all()
    activity = DiscoverySignal.query.filter(DiscoverySignal.user_id == user_id,
                                            DiscoverySignal.updated >= cutoff).all()
    movies = movie_lookup([row.movie_id for row in recent])
    subjects = {key: movie_topics(movie) for key, movie in movies.items()}
    count = Counter(topic for topic, _ in {(topic, recommendation_group(key))
                                          for key, topics in subjects.items() for topic in topics})
    searches = {row.key for row in activity if row.kind == "search"}
    trailers = {int(row.key) for row in activity if row.kind == "trailer"}
    weights = {}
    for row in recent:
        topics = subjects.get(row.movie_id, ())
        repeated = max((count[topic] for topic in topics), default=0)
        if repeated < 2 and not (searches.intersection(topics) or row.movie_id in trailers):
            continue
        age = (now - row.opened).total_seconds() / 86400
        weight = (.10 + .04 * min(3, repeated) + .09 * (row.movie_id in trailers)) * 2 ** (-age / 1.5)
        if weight >= .035:
            weights[row.movie_id] = weight
        if len(weights) == 5:
            break
    return weights
