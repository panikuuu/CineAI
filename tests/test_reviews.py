import tempfile
import unittest
from pathlib import Path

from cineai.main import prepare
from cineai.models import db
from cineai.reviews import (
    delete_review, film_reviews, public_reviews, related_reviewers, review_adjustments,
    russian_review_excerpts, save_review,
)


class ReviewTests(unittest.TestCase):
    def test_bundled_review_sources_have_russian_text_and_valid_scores(self):
        headlines = public_reviews()
        self.assertEqual(sum(len(movie["reviews"]) for movie in headlines.values()), 108)
        for movie in headlines.values():
            for entry in movie["reviews"]:
                self.assertRegex(entry["title_ru"], "[А-Яа-яЁё]")
                self.assertNotEqual(entry["title"], entry["title_ru"])
        excerpts = russian_review_excerpts()
        self.assertGreaterEqual(len(excerpts), 200)
        for entries in excerpts.values():
            self.assertLessEqual(len(entries), 3)
            self.assertEqual(len(entries), len({entry["id"] for entry in entries}))
            for entry in entries:
                self.assertRegex(entry["text"], "[А-Яа-яЁё]")
                self.assertLessEqual(len(entry["text"]), 165)
                self.assertTrue(entry["rating"] is None or 1 <= entry["rating"] <= 10)

    def test_reviews_are_local_and_author_match_requires_two_shared_ratings(self):
        with tempfile.TemporaryDirectory() as folder:
            app, service = prepare(Path(folder), lambda *_: None)
            with app.app_context():
                service.register("Первый", "password-one")
                service.onboard([])
                service.rate(13, 9)
                service.rate(550, 7)
                save_review(service, 157336, "Космос, семья и наука", 10)
                self.assertEqual(film_reviews(service, 157336)["mine"]["rating"], 10)
                service.logout()

                service.register("Второй", "password-two")
                service.onboard([])
                service.rate(13, 10)
                self.assertEqual(related_reviewers(service.user.id, service.user_ratings), {})
                service.rate(550, 7)
                expected = film_reviews(service, 157336)
                self.assertEqual(expected["local"][0]["author"], "Первый")
                self.assertEqual(len(expected["external"]), 3)
                self.assertIn("tt0816692", expected["source_url"])
                self.assertTrue(expected["tmdb_url"].endswith("/157336/reviews"))
                self.assertEqual(expected["russian_excerpts"], [])
                self.assertTrue(film_reviews(service, 603)["russian_excerpts"])
                boosts = review_adjustments(service, service.user_ratings)
                self.assertGreater(boosts[157336][0], 0.012)
                self.assertIn("автору отзыва", boosts[157336][1])

                save_review(service, 603, "Фантастика, искусственный интеллект и матрица", 8, True)
                self.assertEqual(service.user_ratings[603], 8)
                self.assertTrue(film_reviews(service, 603)["mine"]["spoiler"])
                delete_review(service, 603)
                self.assertEqual(service.user_ratings[603], 8)
                self.assertIsNone(film_reviews(service, 603)["mine"])
                db.session.remove()
                db.engine.dispose()
