import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from cineai.main import application
from cineai.evening_query import choose
from cineai.models import Movie, db
from cineai.recommender import CatalogIndex
from cineai.routes import Service
from cineai.taste import SWIPE_LIMIT, next_movie, swipe_ids


def film(key, genre, story):
    return SimpleNamespace(id=key, title=str(key), genres=genre, director="", cast="",
                           tags=story, overview=story, rating=8., votes=10_000)


class AdaptiveTasteTests(unittest.TestCase):
    def setUp(self):
        self.movies = [film(1, "Фантастика", "космос"), film(2, "Фантастика", "космос"),
                       film(3, "Комедия", "отпуск"), film(4, "Комедия", "отпуск")]
        training = pd.DataFrame([(u, m, 5) for u in (1, 2, 3) for m in (1, 2)],
                                columns=["userId", "tmdbId", "rating"])
        self.index = CatalogIndex(self.movies, training)

    def test_opposite_swipes_change_the_next_card(self):
        self.assertEqual(next_movie(self.index, self.movies, {1}, set(), {1}).id, 2)
        self.assertIn(next_movie(self.index, self.movies, set(), {1}, {1}).id, (3, 4))
        self.assertNotEqual(next_movie(self.index, self.movies, set(), set(), {1}).id, 1)
        self.assertIsNone(next_movie(self.index, self.movies, set(), set(), set(range(SWIPE_LIMIT))))

    def test_once_a_franchise_is_seen_other_parts_leave_the_onboarding_pool(self):
        movies = [film(671, "Фэнтези", "магия и школа"), film(672, "Фэнтези", "магия и школа"),
                  film(259316, "Фэнтези", "магия и школа"), film(3, "Комедия", "отпуск")]
        index = CatalogIndex(movies, pd.DataFrame(columns=["userId", "tmdbId", "rating"]))
        for likes, dislikes in (({671}, set()), (set(), {671}), (set(), set())):
            self.assertEqual(next_movie(index, movies, likes, dislikes, {671}).id, 3)

    def test_feedback_suppresses_similar_titles_without_new_ratings(self):
        ranked = self.index.rank({}, [], 8, seen={3}, less={1})
        self.assertEqual([item[0] for item in ranked], [4, 2])
        scores, _ = self.index.content_scores({}, [], [1])
        self.assertLess(scores[1], scores[2])
        self.assertEqual(self.index.collaborative_scores({}, None), (None, None))

    def test_reject_repeated_and_out_of_range_feedback(self):
        for args in ([[], [], [False]], [[1, 1], [], []], [[1], [1], []],
                     [list(range(1, 13)), [13], []]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                swipe_ids(*args)


class TastePersistenceTests(unittest.TestCase):
    def test_evening_prefers_recent_hits_and_respects_the_request(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            with application(storage).app_context():
                db.create_all()
                year = date.today().year
                recent = {910001, 910002, 910003}
                films = [(key, "Комедия", year-1, 95, 8.) for key in recent]
                films += [
                    (910004, "Комедия", year-10, 95, 9.),
                    (910005, "Ужасы", year-1, 95, 9.5),
                    (910006, "Комедия", year-1, 130, 9.5),
                ]
                for key, genre, released, runtime, rating in films:
                    movie = Movie(**vars(film(key, genre, "вечер")))
                    movie.year, movie.runtime, movie.rating = released, runtime, rating
                    db.session.add(movie)
                db.session.commit()
                service = Service(storage)
                suggestions = service.tonight(minutes=100)
                self.assertEqual({movie.id for movie, _ in suggestions}, recent)
                common = suggestions[0][0].id
                self.assertIn("Популярный", suggestions[0][1])
                service.register("Зритель", "пароль-для-теста")
                service.rate(910004, 10)
                self.assertEqual(service.tonight(minutes=100)[0][0].id, common)
                requested, _ = choose(service, "Комедия на 100 минут", set())
                self.assertEqual({movie.id for movie, _ in requested}, recent)
                service.feedback(common, "seen")
                self.assertNotIn(common, {movie.id for movie, _ in service.tonight(minutes=100)})
                db.session.remove()
                db.engine.dispose()

    def test_feed_rotates_visible_candidates_without_repeating_known_franchises(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            with application(storage).app_context():
                db.create_all()
                ids = [671, 672, 673, 259316, *range(700001, 700040)]
                db.session.add_all([Movie(**vars(film(key, "Фэнтези", "магия и приключения"))) for key in ids])
                db.session.commit()
                service = Service(storage)
                service.register("Зритель", "пароль-для-теста")
                service.onboard_swipes([671], [])
                initial = service.recommendations(rotation=0)
                changed = service.recommendations(rotation=1)
                first = lambda feed: [card["movie"].id for card in feed["series"][:6]]
                self.assertEqual(first(initial)[:2], first(changed)[:2])
                self.assertGreaterEqual(len(set(first(changed)) - set(first(initial))), 3)
                self.assertEqual(first(changed), first(service.recommendations(rotation=1)))
                for feed in (initial, changed):
                    all_cards = feed["series"] + feed["discovery"] + [card for _, shelf in feed["anchor_series"] for card in shelf]
                    shown = [card["movie"].id for card in all_cards]
                    self.assertTrue(set(ids[:4]).isdisjoint(shown))
                    self.assertEqual(len(shown), len(set(shown)))
                self.assertTrue(set(ids[1:4]).isdisjoint(m.id for m in service.detail(671)["similar_movies"]))
                self.assertTrue(set(ids[:4]).isdisjoint(m.id for m, _ in service.tonight()))
                db.session.remove()
                db.engine.dispose()

    def test_swipe_and_feed_feedback_survive_session_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            app = application(storage)
            with app.app_context():
                db.create_all()
                db.session.add_all([Movie(**vars(film(key, genre, story))) for key, genre, story in (
                    (27205, "Фантастика", "космос"), (603, "Фантастика", "космос"),
                    (13, "Комедия", "отпуск"), (550, "Драма", "выбор"),
                )])
                db.session.commit()
                service = Service(storage)
                with self.assertRaisesRegex(ValueError, "Войдите"):
                    service.feedback(603, "seen")
                service.register("Зритель", "пароль-для-теста")
                with self.assertRaisesRegex(ValueError, "Фильм не найден"):
                    service.onboarding_next(likes=[999])
                self.assertIsNotNone(service.onboarding_next())
                service.onboard_swipes([13], [27205])
                self.assertIsNone(service.onboarding_next())
                service.feedback(603, "seen")
                service.feedback(603, "seen")
                db.session.remove()

                restored = Service(storage)
                self.assertFalse(restored.needs_onboarding)
                self.assertEqual(restored.less_ids, {27205})
                self.assertEqual(restored.seen_ids, {603})
                self.assertEqual(restored.user_ratings, {})
                self.assertEqual(restored.profile()["history"], [])
                feed = restored.recommendations()
                ids = ({m.id for m, _ in feed["for_you"]} | {m.id for m in feed["best"]}
                       | {m.id for _, films in feed["anchors"] for m in films})
                self.assertTrue(ids)
                self.assertTrue({603, 27205}.isdisjoint(ids))
                restored.feedback(603, "seen", False)
                self.assertEqual(restored.seen_ids, set())
                self.assertIn(603, {m.id for m in restored.recommendations()["best"]})
                restored.logout()
                self.assertEqual(restored.less_ids, set())
                db.session.remove()
                db.engine.dispose()
