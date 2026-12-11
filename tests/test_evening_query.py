import tempfile
import unittest
from pathlib import Path

from cineai.main import application
from cineai.models import Movie, db
from cineai.routes import Service
from cineai.rpc import dispatch


class EveningQueryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        storage = Path(directory.name)
        context = application(storage).app_context()
        context.push()
        self.addCleanup(context.pop)
        self.addCleanup(self.close_database)
        db.create_all()
        db.session.add_all([
            Movie(id=810001, title="Соседи", genres="Комедия", runtime=90,
                  overview="У соседей случается нелепый спор.", year=2023, rating=8, votes=150),
            Movie(id=810002, title="Длинные каникулы", genres="Комедия", runtime=110,
                  overview="Друзья уезжают на каникулы.", year=2019, rating=9, votes=800),
            Movie(id=810003, title="После заката", genres="Триллер|Ужасы", runtime=85,
                  overview="Герои ищут выход из проклятого дома.", year=2022, rating=9, votes=900),
            Movie(id=810004, title="Пропажа", genres="Триллер|Детектив", runtime=87,
                  overview="Инспектор расследует ограбление банка.", year=2021, rating=8, votes=220),
            Movie(id=810005, title="Новый рейс", genres="Драма", runtime=83,
                  overview="Двое друзей восстанавливают самолет.", year=2023, rating=9, votes=750),
            Movie(id=810006, title="Двойная смена", genres="Триллер|Боевик", runtime=82,
                  overview="Двое агентов предупреждают опасный заговор.", year=2023, rating=8, votes=200),
        ])
        db.session.commit()
        self.service = Service(storage)

    @staticmethod
    def close_database():
        db.session.remove()
        db.engine.dispose()

    def search(self, query, **params):
        return dispatch(self.service, "evening_query", {"query": query, **params})

    def assert_films(self, response, *ids):
        self.assertEqual({movie.id for movie, _ in response["films"]}, set(ids))
        self.assertEqual(response.get("status"), "results")
        self.assertNotIn("clarification", response)

    def test_comedy_with_an_inclusive_time_limit(self):
        data = self.search("Лёгкая комедия до 90 минут")
        self.assert_films(data, 810001)
        self.assertIn("90", data["interpreted"])

    def test_paraphrases_match_the_same_genre_and_runtime(self):
        for phrase in ("Что-нибудь смешное на полтора часа", "Хочу посмеяться, максимум полтора часа"):
            with self.subTest(phrase=phrase):
                self.assert_films(self.search(phrase), 810001)

    def test_thriller_without_horror_or_action(self):
        self.assert_films(self.search("Напряжённый триллер, только не ужасы и не боевик"), 810004)
        self.assert_films(self.search("Триллер до 90 минут без хоррора и боевиков"), 810004)

    def test_comma_separated_exclusions_are_preserved(self):
        response = self.search("Триллер без драм, ужасов и боевиков до 90 минут")
        self.assert_films(response, 810004)

    def test_explicit_alternatives_and_compact_duration(self):
        response = self.search("Комедия или детектив, до 1ч 30м")
        self.assert_films(response, 810001, 810004)
        self.assertIn("90", response["interpreted"])

    def test_comedy_or_drama_accepts_either_genre(self):
        self.assert_films(self.search("Комедия или драма до 120 минут"), 810001, 810002, 810005)

    def test_explicit_plot_theme_combines_with_genre_and_time(self):
        response = self.search("Триллер про ограбление банка, до 90 минут")
        self.assert_films(response, 810004)
        self.assertIn("ограблен", response["interpreted"])

    def test_ambiguous_request_asks_once_and_keeps_previous_constraints(self):
        query = "Что-нибудь хорошее на вечер после 2020"
        initial = self.search(query)
        self.assertEqual(initial["films"], [])
        self.assertEqual(initial.get("status"), "clarification")
        question = initial["clarification"]
        self.assertIn("жанр", question["question"].lower())
        option = next(option for option in question["options"] if option["label"] == "Комедия")
        self.assert_films(self.search(query, answer=option["value"]), 810001)

    def test_temporal_and_content_constraints_are_not_silently_removed(self):
        self.assert_films(self.search("Комедия после 2020, максимум 90 минут"), 810001)
        data = self.search("Триллер без ужаса и боевика до 85 минут")
        self.assertEqual(data["films"], [])
        self.assertEqual(data.get("status"), "no_matches")
        self.assertIn("87", data.get("suggestion", ""))
        self.assertIn("85", data["interpreted"])
        self.assert_films(self.search("Триллер без ужаса и боевика до 87 минут"), 810004)
