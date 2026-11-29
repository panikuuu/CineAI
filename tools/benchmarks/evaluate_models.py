"""Benchmark v1.7 and the current ranker with disjoint MovieLens viewers.

Use --partition 0 for development and --partition 1 for held-out evaluation.
Add --temporal to train only on earlier votes from training viewers and test
only on later votes from assessment viewers. Candidates must exist at training
time, and no assessment votes contribute to the Bayesian prior or factors.
"""
from __future__ import annotations

import argparse
import time

import numpy as np

from tools.benchmarks.evaluate_sparse import measure, movie_catalog
from cineai.recommender import CatalogIndex, bayesian, read_ratings


def split_profiles(movies, votes, partition, temporal):
    votes = votes[votes.tmdbId.isin({movie.id for movie in movies})]
    training = votes[~votes.userId.mod(5).isin([0, 1])]
    testing = votes[votes.userId.mod(5).eq(partition)]
    if temporal:
        boundary = training.timestamp.quantile(.65)
        training = training[training.timestamp <= boundary]
    stats = training.groupby("tmdbId").rating.agg(["mean", "count"])
    candidates = [movie for movie in movies if movie.id in stats.index]
    stats = stats.reindex([movie.id for movie in candidates])
    prior = bayesian(stats["mean"] * 2, stats["count"])
    index = CatalogIndex(candidates, training, prior_scores=prior)
    histories = (testing[testing.tmdbId.isin(index.positions)]
                 .sort_values(["timestamp", "tmdbId"], kind="stable")
                 .drop_duplicates(["userId", "tmdbId"], keep="first"))
    profiles = {length: [] for length in (1, 3, 5, 20)}
    for _, history in histories.groupby("userId"):
        for length, records in profiles.items():
            if len(history) <= length:
                continue
            initial, later = history.iloc[:length], history.iloc[length:]
            if temporal:
                later = later[later.timestamp > boundary]
            relevant = set(later[later.rating >= 4].tmdbId)
            if relevant:
                records.append((dict(zip(initial.tmdbId, initial.rating * 2)), relevant))
    return index, profiles


def benchmark(name, index, profiles, learned_taste):
    durations = []

    def rank(profile):
        start = time.perf_counter()
        results = index.rank(profile, [], 10, learned_taste=learned_taste)
        durations.append(1000 * (time.perf_counter() - start))
        return [key for key, _ in results]

    for length, (count, (recall, ndcg)) in measure(rank, profiles).items():
        print(f"{name:14} | {length:2} ratings | {count:3} viewers | "
              f"Recall@10 {recall:.4f} | NDCG@10 {ndcg:.4f}", flush=True)
    print(f"{name:14} | {np.median(durations):.1f} ms median, "
          f"{np.percentile(durations, 95):.1f} ms p95", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", type=int, choices=(0, 1), required=True,
                        help="0 for development, 1 for final evaluation")
    parser.add_argument("--temporal", action="store_true")
    options = parser.parse_args()
    index, profiles = split_profiles(movie_catalog(), read_ratings(), options.partition, options.temporal)
    benchmark("v1.7", index, profiles, learned_taste=False)
    start = time.perf_counter()
    model = index.latent_taste()
    print(f"Taste factors prepared in {time.perf_counter() - start:.2f} s, "
          f"{model.vectors.nbytes / 1024:.0f} KiB", flush=True)
    benchmark("learned taste", index, profiles, learned_taste=True)
