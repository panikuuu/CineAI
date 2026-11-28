"""Evaluate short rating histories on disjoint MovieLens viewers."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from recommender import CatalogIndex, bayesian, read_ratings


def movie_catalog():
    path = Path(__file__).with_name("data") / "catalog.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [SimpleNamespace(**record) for record in json.load(stream)]


def split_data(movies, votes, partition):
    """Every evaluation viewer is excluded from neighbourhoods and priors."""
    votes = votes[votes.tmdbId.isin([movie.id for movie in movies])]
    training = votes[~votes.userId.mod(5).isin([0, 1])]
    testing = votes[votes.userId.mod(5).eq(partition)]
    stats = training.groupby("tmdbId").rating.agg(["mean", "count"])
    candidates = [movie for movie in movies if movie.id in stats.index]
    stats = stats.reindex([movie.id for movie in candidates])
    prior = bayesian(stats["mean"] * 2, stats["count"])
    index = CatalogIndex(candidates, training, prior_scores=prior)
    histories = (testing[testing.tmdbId.isin(index.positions)]
                 .sort_values(["timestamp", "tmdbId"], kind="stable")
                 .drop_duplicates(["userId", "tmdbId"], keep="first"))
    profiles = {}
    for length in (1, 3, 5):
        records = []
        for _, history in histories.groupby("userId"):
            initial, later = history.iloc[:length], history.iloc[length:]
            relevant = set(later[later.rating >= 4].tmdbId)
            if relevant:
                records.append((dict(zip(initial.tmdbId, initial.rating * 2)), relevant))
        profiles[length] = records
    return index, profiles


def measure(rank, profiles):
    metrics = {}
    for length, records in profiles.items():
        values = []
        for profile, relevant in records:
            ranking = rank(profile)
            discounted = [1 / np.log2(i + 2) for i, key in enumerate(ranking) if key in relevant]
            ideal = sum(1 / np.log2(i + 2) for i in range(min(10, len(relevant))))
            values.append([len(discounted) / len(relevant), sum(discounted) / ideal])
        metrics[length] = len(records), np.mean(values, axis=0)
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", type=int, choices=(0, 1), default=1,
                        help="0 for development, 1 for held-out evaluation")
    options = parser.parse_args()
    index, profiles = split_data(movie_catalog(), read_ratings(), options.partition)
    for method, enabled in (("baseline", False), ("short-history", True)):
        results = measure(lambda profile: [
            key for key, _ in index.rank(profile, [], 10, short_history=enabled, learned_taste=False)
        ], profiles)
        for length, (count, (recall, ndcg)) in results.items():
            print(f"{method:13} | {length} ratings | {count:3} viewers | "
                  f"Recall@10 {recall:.4f} | NDCG@10 {ndcg:.4f}")
