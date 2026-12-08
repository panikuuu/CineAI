import unittest
from types import SimpleNamespace

import numpy as np
from scipy.sparse import csr_matrix, vstack

from cineai.recommender import CatalogIndex


class SparseNeighborTests(unittest.TestCase):
    def setUp(self):
        self.movies = [SimpleNamespace(id=key, title=str(key), genres="Drama", director="",
                                       cast="", tags="", overview="film", rating=7., votes=50)
                       for key in range(1, 6)]

    def test_prebuilt_and_live_viewers_compete_for_the_same_neighbors(self):
        training = csr_matrix(np.tile([8, 9, 0, 3, 10], (50, 1)), dtype=np.int8)
        live = csr_matrix(np.tile([10, 10, 10, 3, 0], (4, 1)), dtype=np.int8)
        index = CatalogIndex(self.movies, None, training_matrix=training)
        combined = CatalogIndex(self.movies, None, training_matrix=vstack([training, live]))
        profile = {2: 10, 1: 10}

        scores, usable = index.collaborative_scores(profile, live, excluded_row=50)
        expected_scores, expected_usable = combined.collaborative_scores(profile, None, excluded_row=50)

        np.testing.assert_array_equal(usable, expected_usable)
        np.testing.assert_allclose(scores, expected_scores)
        self.assertTrue(usable[2])
        self.assertEqual(index.training.shape[0], 50)

    def test_short_history_removes_excluded_viewers_from_the_cohort(self):
        training = csr_matrix([[10, 9, 0, 0, 0], [10, 10, 0, 0, 0], [2, 0, 10, 0, 0]], dtype=np.int8)
        index = CatalogIndex(self.movies, None, training_matrix=training)

        scores, explanations = index.short_history_scores({1: 10}, [])

        self.assertGreater(scores[1], scores[2])
        self.assertEqual(explanations[1], index.positions[1])
        self.assertEqual(index.short_history_scores({1: 10}, [], excluded_row=0), (None, None))
