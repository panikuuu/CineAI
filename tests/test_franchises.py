from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cineai.franchises import SERIES, SERIES_BY_FILM, distinct_films, recommendation_group, series_cards, series_timeline


class SeriesCardsTests(unittest.TestCase):
    def setUp(self):
        self.catalog = {i: SimpleNamespace(id=i) for i in (671, 672, 673, 674, 603, 604, 155)}

    def lookup(self, ids):
        return {i: self.catalog[i] for i in ids if i in self.catalog}

    def ranked(self, *ids):
        return [(self.catalog[i], f"Причина {i}") for i in ids]

    def test_groups_at_the_highest_rank_and_backfills_the_limit(self):
        with patch("cineai.franchises.movie_lookup", side_effect=self.lookup) as lookup:
            cards = series_cards(self.ranked(673, 671, 672, 603, 604, 155), limit=3)
        self.assertEqual([card["movie"].id for card in cards], [673, 603, 155])
        self.assertEqual(cards[0]["reason"], "Причина 673")
        self.assertEqual([film.id for film in cards[0]["series"]["films"]], [671, 672, 673, 674])
        self.assertIsNone(cards[-1]["series"])
        lookup.assert_called_once()

    def test_allowed_and_excluded_parts_are_never_suggested(self):
        with patch("cineai.franchises.movie_lookup", side_effect=self.lookup):
            cards = series_cards(self.ranked(673, 671, 603, 604), allowed={671, 672, 673, 603, 604},
                                 excluded={673, 604})
        self.assertEqual([card["movie"].id for card in cards], [671, 603])
        self.assertEqual([film.id for film in cards[0]["series"]["films"]], [671, 672])
        self.assertIsNone(cards[1]["series"])

    def test_every_film_is_in_at_most_one_curated_series(self):
        self.assertEqual(sum(len(ids) for _, ids in SERIES.values()), len(SERIES_BY_FILM))

    def test_batman_adaptations_share_a_recommendation_slot_but_keep_their_timelines(self):
        self.assertEqual(recommendation_group(272), recommendation_group(324849))
        self.assertNotEqual(SERIES_BY_FILM.get(272), SERIES_BY_FILM.get(324849))
        self.assertEqual(list(distinct_films([324849, 155, 59859, 23483, 603])), [324849, 59859, 603])
        self.assertEqual(list(distinct_films([324849, 268, 603], excluded=[155])), [603])

    def test_new_releases_share_recommendation_groups_and_keep_story_order(self):
        self.assertEqual(
            list(distinct_films([414906, 155, 634649, 569094, 438631, 693134, 37724, 370172,
                                 954, 575264, 575265, 329, 507086, 1234821, 150540, 1022789])),
            [414906, 634649, 438631, 37724, 954, 329, 150540],
        )
        films = {
            id: SimpleNamespace(id=id, year=year)
            for id, year in ((245891, 2014), (324552, 2017), (458156, 2019), (603692, 2023), (541671, 2025))
        }
        with patch("cineai.franchises.movie_lookup", return_value=films):
            timeline = series_timeline(541671)
        self.assertEqual(timeline["story_order"], [245891, 324552, 458156, 541671, 603692])
