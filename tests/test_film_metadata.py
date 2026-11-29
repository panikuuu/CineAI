import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cineai.film_metadata import film_facets, film_metadata, movie_profile, profile_supplement
from cineai.film_traits import AXES, review_signals
from cineai.main import application
from cineai.models import Movie, Review, User, db
from cineai.routes import Service


def fixture(movie_id=999, *, genres="", tags="", overview=""):
    return SimpleNamespace(id=movie_id, genres=genres, tags=tags, overview=overview)


class FilmProfileTests(unittest.TestCase):
    def test_unknown_trait_is_neither_a_zero_nor_an_implied_winner(self):
        neutral = movie_profile(fixture(), supplement={})
        self.assertEqual(tuple(neutral["metrics"]), AXES)
        self.assertTrue(all(item["score"] is None and item["confidence"] == 0
                            and item["uncertainty"] == .50 and not item["evidence"]
                            for item in neutral["metrics"].values()))
        nearby = movie_profile(fixture(genres="Триллер", tags="suspense"), supplement={})
        self.assertIsNone(nearby["metrics"]["depth"]["score"])
        self.assertGreater(nearby["metrics"]["tension"]["score"], .5)

    def test_repeated_tag_spelling_does_not_count_as_independent_evidence(self):
        primary = movie_profile(fixture(tags="nonlinear timeline"), supplement={})["metrics"]["depth"]
        aliases = movie_profile(fixture(tags="nonlinear timeline|time loop|nonlinear timeline|time paradox"),
                                supplement={})["metrics"]["depth"]
        self.assertEqual(primary, aliases)

    def test_reviews_contribute_only_supported_traits_and_handle_negation(self):
        self.assertEqual(review_signals("There are no action scenes. It is a non-linear plot."),
                         {"little_action", "time"})
        supplement = {"reviews": {"count": 9, "signals": {"social": 3}}}
        depth = movie_profile(fixture(), supplement=supplement)["metrics"]["depth"]
        self.assertGreater(depth["score"], .5)
        self.assertEqual(depth["evidence"], [{"label": "Социальный подтекст", "source": "public_review"}])
        self.assertLess(depth["uncertainty"], .3)

    def test_facet_additions_preserve_base_and_require_catalogue_support(self):
        movie = fixture(genres="Драма", tags="space travel|Дружба|неизвестно")
        self.assertEqual(film_facets(movie, {"genres": ["Драма", "Психологическая драма"]}),
                         ["Дружба", "Космос", "Психологическая драма"])

    def test_bundled_supplement_contains_independent_metadata_and_aggregates(self):
        supplement = profile_supplement()
        self.assertGreater(len(supplement), 4000)
        self.assertIn("Антиутопия", supplement[157336]["genres"])
        review_movies = [entry["reviews"] for entry in supplement.values() if "reviews" in entry]
        self.assertGreater(len(review_movies), 100)
        self.assertTrue(all(set(review) == {"count", "signals"} for review in review_movies))
        self.assertGreater(sum(bool(entry.get("plot_tags")) for entry in supplement.values()), 2000)

    def test_plot_tags_add_explainable_evidence(self):
        profile = movie_profile(fixture(), supplement={"plot_tags": ["recollections", "action_genre"]})
        depth = profile["metrics"]["depth"]
        self.assertGreaterEqual(depth["confidence"], .45)
        self.assertEqual(depth["evidence"], [{"label": "Возврат к прошлым событиям", "source": "plot_tag"}])

    def test_missing_supplement_still_uses_catalogue_metadata(self):
        profile_supplement.cache_clear()
        try:
            with patch("cineai.film_metadata.gzip.open", side_effect=FileNotFoundError):
                movie = fixture(tags="time paradox|space travel")
                self.assertEqual(film_facets(movie), ["Космос"])
                self.assertGreater(movie_profile(movie)["metrics"]["depth"]["score"], .5)
        finally:
            profile_supplement.cache_clear()

    def test_catalog_facets_and_private_review_derived_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            app = application(storage)
            with app.app_context():
                db.create_all()
                db.session.add_all([
                    Movie(id=157336, title="Интерстеллар", genres="Приключения|Фантастика",
                          tags="space travel|novel", year=2014),
                    Movie(id=999998, title="Хроника", genres="Драма", year=2020),
                ])
                user = User(username="Зритель", login_key="зритель", password_hash="unused")
                db.session.add(user)
                db.session.flush()
                db.session.add_all([
                    Review(user_id=user.id, movie_id=157336, spoiler=True,
                           body="This is a very interesting deeply philosophical film with a non-linear plot.",
                           updated=datetime.utcnow()),
                    Review(user_id=user.id, movie_id=999998, spoiler=False,
                           body="Здесь убедительно показано социальное неравенство.",
                           updated=datetime.utcnow()),
                ])
                db.session.commit()
                service = Service(storage)
                catalog = service.catalog(genre=["Космос", "Научная фантастика"])
                self.assertEqual([movie.id for movie in catalog["movies"]], [157336])
                self.assertEqual(service.catalog(q="космос")["total"], 1)
                profiles = film_metadata([999998, 157336])
                first = profiles[0]["metrics"]["depth"]
                second = profiles[1]["metrics"]["depth"]
                self.assertEqual([item["id"] for item in profiles], [999998, 157336])
                self.assertTrue(any(entry["source"] == "local_review" for entry in first["evidence"]))
                self.assertTrue(all(entry["source"] != "local_review" for entry in second["evidence"]))
                with self.assertRaises(ValueError):
                    film_metadata([True])
                Service._search_rows.cache_clear()
                Service._catalogue.cache_clear()
                db.session.remove()
                db.engine.dispose()
