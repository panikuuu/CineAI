import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

from cineai.recommender import CatalogIndex, bayesian


def movie(key, genre, tag):
    return SimpleNamespace(id=key, title=str(key), original_title=str(key), year=2000,
                           genres=genre, director="", cast="", tags=tag,
                           overview=tag, rating=7., votes=150)


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.movies = [movie(1, "Фантастика", "космос"), movie(2, "Фантастика", "космос"),
                       movie(3, "Драма", "семья"), movie(4, "Драма", "семья")]
        self.votes = pd.DataFrame([(u, k, r) for u in (11, 12, 13)
                                   for k, r in [(1, 5), (2, 5), (3, 1)]],
                                  columns=["userId", "tmdbId", "rating"])
        self.index = CatalogIndex(self.movies, self.votes)

    def test_prior_shrinkage(self):
        scores = bayesian([10, 10, 5], [0, 20, 20], prior=7, strength=20)
        np.testing.assert_allclose(scores, [7., 8.5, 6.])

    def test_signed_content_and_exclusions(self):
        ranked = self.index.rank({1: 2}, [3], 10)
        self.assertEqual([k for k, reason in ranked], [4, 2])
        self.assertIn("3", ranked[0][1])

    def test_neighbours_require_observed_overlap(self):
        predictions, support = self.index.collaborative_scores({1: 10, 3: 2}, None)
        self.assertTrue(support[1])
        self.assertFalse(support[3])
        shrunk_rating = (3 * .25 * 10 + 2 * 5.5) / (3 * .25 + 2) / 10
        self.assertAlmostEqual(predictions[1], shrunk_rating + .20 * (1 - shrunk_rating))
        self.assertEqual(self.index.collaborative_scores({1: 10}, None), (None, None))

    def test_one_rating_changes_the_neighbour_cohort(self):
        sample = [(user, film, value) for user in range(1, 9)
                  for film, value in ([(1, 5), (2, 5), (3, 1)] if user <= 4
                                     else [(1, 1), (2, 1), (3, 5)])]
        training = pd.DataFrame(sample, columns=["userId", "tmdbId", "rating"])
        index = CatalogIndex(self.movies, training)
        positive, explanation = index.short_history_scores({1: 10}, [])
        negative, _ = index.short_history_scores({1: 2}, [])
        self.assertGreater(positive[1], positive[2])
        self.assertGreater(negative[2], negative[1])
        self.assertEqual(explanation[1], index.positions[1])
        self.assertEqual(index.short_history_scores({1: 6}, []), (None, None))
        self.assertEqual(index.rank({1: 10}, [], 10, allowed={1}), [])

    def test_cold_start(self):
        self.assertEqual([k for k, _ in self.index.rank({}, [], 2)], [1, 2])
        self.assertIsNone(self.index._latent)

    def test_latent_taste_keeps_signed_evidence_and_leaves_unobserved_films_neutral(self):
        votes = pd.DataFrame([(user, film, 5) for user in range(8)
                              for film in ((1, 2) if user < 4 else (3,))],
                             columns=["userId", "tmdbId", "rating"])
        index = CatalogIndex(self.movies, votes)
        index.rank({1: 10, 2: 8, 3: 2}, [], 2, excluded_row=0)
        self.assertIsNone(index._latent)
        index.rank({1: 10}, [], 2)
        self.assertIsNone(index._latent)
        index.rank({1: 10, 2: 8, 3: 2}, [], 2)
        model = index.latent_taste()
        self.assertIs(model, index._latent)
        anchors = np.array([index.positions[1]])
        positive = model.score(anchors, np.array([1.]))
        negative = model.score(anchors, np.array([-1.]))
        self.assertGreater(positive[index.positions[2]], .1)
        np.testing.assert_allclose(positive, -negative)
        self.assertEqual(positive[index.positions[4]], 0.)
        self.assertEqual(model.strongest_positive(index.positions[2], anchors, np.array([1.])),
                         index.positions[1])
        self.assertIsNone(model.strongest_positive(index.positions[2], anchors, np.array([-1.])))

    def test_diversity_breaks_near_ties_but_preserves_large_advantages(self):
        self.assertEqual(list(self.index.diversify([0, 1, 2], np.array([.8, .79, .78]), 2)),
                         [0, 2])
        self.assertEqual(list(self.index.diversify([0, 1, 2], np.array([.9, .85, .6]), 2)),
                         [0, 1])

    def test_mood_pool_and_rated_films_are_hard_constraints(self):
        self.assertEqual([k for k, _ in self.index.rank({1: 9}, [3], 10, allowed={1, 2, 3})],
                         [2])

    def test_a_rated_series_counts_once_and_its_other_parts_are_excluded(self):
        films = [movie(key, "Фэнтези", "магия") for key in (671, 672, 673)] + self.movies
        index = CatalogIndex(films, self.votes)
        scores, (_, strengths) = index.content_scores({671: 10, 672: 10}, [])
        self.assertAlmostEqual(strengths.sum(), 1.)
        self.assertGreater(scores[index.positions[673]], scores[index.positions[3]])
        self.assertTrue({671, 672, 673}.isdisjoint(key for key, _ in index.rank({671: 10}, [], 6)))
        _, (_, recent_strengths) = index.content_scores({671: 10, 1: 10}, [], recent=[671])
        np.testing.assert_allclose(recent_strengths, [1.4, 1.])


if __name__ == "__main__":
    unittest.main()
