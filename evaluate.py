"""Global temporal holdout. Run with the same catalogue bundled with CineAI."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

import numpy as np

from recommender import CatalogIndex, bayesian, read_ratings


def evaluate(movies, ratings, fraction=.8):
    """Compare methods on identical candidate sets, histories and holdout labels."""
    ratings = ratings[ratings.tmdbId.isin([movie.id for movie in movies])].copy()
    cutoff = int(np.quantile(ratings.timestamp, fraction))
    training = (ratings[ratings.timestamp < cutoff].sort_values("timestamp", kind="stable")
                .drop_duplicates(["userId", "tmdbId"], keep="last"))
    testing = ratings[ratings.timestamp >= cutoff]
    stats = training.groupby("tmdbId").rating.agg(["mean", "count"])
    movies = [movie for movie in movies if movie.id in stats.index]
    stats = stats.reindex([movie.id for movie in movies])
    prior = bayesian(stats["mean"] * 2, stats["count"])
    index = CatalogIndex(movies, training, prior_scores=prior)
    # make_matrix factorizes users in first-occurrence order.
    user_rows = {user: idx for idx, user in enumerate(training.userId.unique())}
    future = testing[testing.rating >= 4].groupby("userId").tmdbId.agg(set).to_dict()
    bayes_order = index.ids[np.lexsort((index.ids, -prior))]
    results = {"hybrid": [], "bayes": []}
    for user, history in training.groupby("userId"):
        profile = dict(zip(history.tmdbId, history.rating * 2))
        relevant = (future.get(user, set()) & index.positions.keys()) - profile.keys()
        if not relevant:
            continue
        hybrid = [key for key, _ in index.rank(profile, [], 10, excluded_row=user_rows[user])]
        baseline = [key for key in bayes_order if key not in profile][:10]
        for name, ranking in (("hybrid", hybrid), ("bayes", baseline)):
            gains = [1 / np.log2(i + 2) for i, key in enumerate(ranking) if key in relevant]
            ideal = sum(1 / np.log2(i + 2) for i in range(min(len(relevant), 10)))
            results[name].append([len(gains) / len(relevant), sum(gains) / ideal])
    if not results["hybrid"]:
        raise ValueError("No users have both history and relevant future movies")
    print(f"UTC cutoff {datetime.fromtimestamp(cutoff, timezone.utc).isoformat()}")
    print(f"Training ratings {len(training)}, candidate movies {len(movies)}, "
          f"evaluated users {len(results['hybrid'])}")
    for name, metrics in results.items():
        recall, ndcg = np.mean(metrics, axis=0)
        print(f"{name:8s} Recall@10 {recall:.4f}   NDCG@10 {ndcg:.4f}")
    return results

if __name__ == "__main__":
    import gzip
    import json
    from pathlib import Path
    from types import SimpleNamespace

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-fraction", default=.8, type=float)
    options = parser.parse_args()
    if not 0 < options.train_fraction < 1:
        parser.error("--train-fraction must be strictly between zero and one")
    with gzip.open(Path(__file__).parent / "data" / "catalog.json.gz", "rt", encoding="utf8") as stream:
        catalog = [SimpleNamespace(**row) for row in json.load(stream)]
    evaluate(catalog, read_ratings(), options.train_fraction)
