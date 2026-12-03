import tempfile
import unittest
from pathlib import Path

from cineai.duo import suggest
from cineai.film_metadata import film_facets
from cineai.main import prepare
from cineai.models import db
from cineai.recommender import parts


class DuoTests(unittest.TestCase):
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
