import unittest
from types import SimpleNamespace

import pandas as pd

from cineai.criterion_taste import criterion_match, criterion_preferences
from cineai.film_metadata import cinematic_facets
from cineai.recommender import CatalogIndex


def movie(key, *, tags="", overview="", genres="Драма", cast="", director=""):
    return SimpleNamespace(id=key, title=str(key), original_title=str(key), year=2000, genres=genres,
                           director=director, cast=cast, tags=tags, overview=overview, rating=7., votes=100)


def breakdown(mood):
    return dict(story=6, acting=6, direction=6, visual_sound=6, atmosphere=mood)


class CriterionTasteTest(unittest.TestCase):
    def setUp(self):
        movies = [movie(910001, tags="melancholy"), movie(910002, tags="melancholic"),
                  movie(910003), movie(910004, overview="A bittersweet story."),
                  movie(910005, tags="melancholy"), movie(910006, tags="feel-good")]
        self.index = CatalogIndex(movies, pd.DataFrame(columns=["userId", "tmdbId", "rating"]))

    def test_denies_unsupported_style_and_deduplicates_mpst_sources(self):
        film = movie(910020, genres="Комедия", cast="Acteur", director="Cinéaste",
                     overview="It is not a fast-paced movie.")
        facets = cinematic_facets(film, supplement={"plot_tags": ["thriller"],
                                                    "cinematic_tags": ["suspenseful", "unknown"]})
        by_key = {facet["key"]: facet for facet in facets}
        self.assertEqual(by_key["tense"]["sources"], ["plot_tag"])
        self.assertEqual(by_key["tense"]["confidence"], .74)
        self.assertEqual(by_key["cast:acteur"]["sources"], ["cast"])
        self.assertNotIn("fast_pace", by_key)
        self.assertNotIn("warm", by_key)
        self.assertNotIn("ensemble", by_key)

    def test_one_rating_or_uniform_scores_do_not_create_a_taste_profile(self):
        ratings = {910001: 7, 910002: 8}
        self.assertEqual(criterion_preferences(self.index, ratings, {910001: breakdown(10)}, ()), {})
        self.assertEqual(criterion_preferences(self.index, ratings,
                         {910001: breakdown(10), 910002: dict.fromkeys(breakdown(10), 9)}, ()), {})
        self.assertEqual(criterion_preferences(self.index, ratings,
                         {910001: breakdown(10), 910002: breakdown(10)}, (910002,)), {})

    def test_two_matching_high_marks_promote_a_supported_film_and_explain_why(self):
        ratings = {910001: 7, 910002: 7}
        detailed = {910001: breakdown(10), 910002: breakdown(10)}
        weights = dict(BAYES=1., CONTENT=0., CF=0.)
        without = self.index.rank(ratings, [], 1, weights=weights)
        with_detail = self.index.rank(ratings, [], 1, weights=weights, detailed=detailed)
        self.assertEqual(without[0][0], 910003)
        self.assertEqual(with_detail[0][0], 910005)
        self.assertIn("меланхоличное настроение", with_detail[0][1])
        self.assertIn("атмосферу", with_detail[0][1])
        self.assertIn("«910001» (10/10) и «910002» (10/10)", with_detail[0][1])

        preferences = criterion_preferences(self.index, ratings, detailed, ())
        key = ("atmosphere", "melancholy")
        self.assertAlmostEqual(preferences[key].strength, 1.7 / 3.7)
        with_negative = criterion_preferences(self.index, {**ratings, 910005: 5},
                                              {**detailed, 910005: breakdown(2)}, ())
        self.assertLess(with_negative[key].strength, preferences[key].strength)
        no_match = cinematic_facets(self.index.movies[self.index.positions[910003]])
        self.assertEqual(criterion_match(no_match, preferences), (0., None))
