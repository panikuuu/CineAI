import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.sparse import csr_matrix

from cineai.duo import connect, suggest, suggest_group, varied_order
from cineai.film_metadata import film_facets
from cineai.franchises import recommendation_group
from cineai.main import prepare
from cineai.models import db
from cineai.recommender import parts


class DuoTests(unittest.TestCase):
    def test_varied_order_spreads_near_duplicate_matches(self):
        index = SimpleNamespace(terms=csr_matrix([[1., 0.], [1., 0.], [0., 1.]]), movies=[
            SimpleNamespace(genres="Боевик|Криминал"), SimpleNamespace(genres="Боевик|Криминал"),
            SimpleNamespace(genres="Комедия|Драма"),
        ])
        self.assertEqual(varied_order(index, [0, 1, 2], np.array([.22, .21, .19])), [0, 2, 1])
        self.assertEqual(varied_order(index, [0, 1, 2], np.array([.22, .21, .03])), [0, 1, 2])

    def test_batman_anchors_stay_out_of_duo_and_blind_candidate_pool(self):
        with tempfile.TemporaryDirectory() as directory:
            app, service = prepare(Path(directory), lambda *_: None)
            with app.app_context():
                service.register("Зритель Бэтмена", "batman-teammate")
                for movie_id, score in [(155, 10), (272, 9), (49026, 9), (157336, 8)]:
                    service.rate(movie_id, score)
                profile = connect(service)
                self.assertEqual([film.id for film in profile["favourites"]], [155, 157336])
                # The same result supplies the normal group view and the private voting deck.
                direct = suggest([155, 272], [49026, 157336], 170)
                group = suggest_group(service, [dict(token=profile["token"], likes=[]),
                                                 dict(token=None, likes=[49026, 157336])], 170)
                for results in (direct, group):
                    self.assertGreaterEqual(len(results), 6)
                    movies = [item["movie"] for item in results]
                    groups = [recommendation_group(movie.id) for movie in movies]
                    self.assertEqual(len(set(groups)), len(groups))
                    self.assertNotIn(recommendation_group(155), groups)
                    self.assertNotIn(157336, [movie.id for movie in movies])
                    self.assertGreaterEqual(len({parts(movie.genres)[0] for movie in movies[:6]}), 3)
                    self.assertTrue(all(0 < movie.runtime <= 170 for movie in movies))
                db.session.remove()
                db.engine.dispose()

    def test_balanced_suggestions_respect_both_choices_and_duration(self):
        with tempfile.TemporaryDirectory() as directory:
            app, _ = prepare(Path(directory), lambda *_: None)
            with app.app_context():
                first, second = [27205, 157336], [129, 10191]
                results = suggest(first, second, 120)
                mirrored = suggest(second, first, 120)
                self.assertTrue(results)
                self.assertEqual(
                    [item["movie"].id for item in results],
                    [item["movie"].id for item in mirrored],
                )
                for item, mirror in zip(results, mirrored):
                    movie = item["movie"]
                    self.assertNotIn(movie.id, first + second)
                    self.assertGreater(movie.runtime, 0)
                    self.assertLessEqual(movie.runtime, 120)
                    self.assertEqual(item["reason_a"], mirror["reason_b"])
                    self.assertIn("«", item["reason_a"])
                self.assertEqual(suggest(first, second, 1), [])
                excluded = parts(results[0]["movie"].genres)[0]
                filtered = suggest(first, second, 120, [f" {excluded.upper()} "])
                self.assertNotIn(results[0]["movie"].id, [item["movie"].id for item in filtered])
                for item in filtered:
                    movie = item["movie"]
                    self.assertNotIn(excluded, [*parts(movie.genres), *film_facets(movie)])
                with self.assertRaises(ValueError):
                    suggest([27205, 27205], second)
                with self.assertRaises(ValueError):
                    suggest(first, second, -5)
                with self.assertRaises(ValueError):
                    suggest(first, second, avoid_genres=excluded)
                db.session.remove()
                db.engine.dispose()


if __name__ == "__main__":
    unittest.main()
