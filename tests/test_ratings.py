import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch

from sqlalchemy.exc import IntegrityError

from cineai.main import application, prepare
from cineai.models import Movie, Rating, db
from cineai.ratings import CRITERIA, calculate_total, initialize_database
from cineai.reviews import film_reviews, save_review
from cineai.routes import Service
from cineai.rpc import user_state


def ratings(*values):
    return dict(zip(CRITERIA, values))


class PersonalRatingTests(unittest.TestCase):
    def test_five_criteria_have_equal_weight(self):
        for values, expected in (
            ((5, 5, 5, 5, 1), 4.2),
            ((8, 7, 9, 6, 8), 7.6),
            ((10, 10, 10, 10, 1), 8.2),
            ((10, 10, 10, 10, 10), 10),
            ((1, 1, 1, 1, 1), 1),
        ):
            self.assertEqual(calculate_total(ratings(*values)), expected)
        for key in CRITERIA:
            self.assertEqual(calculate_total({**ratings(5, 5, 5, 5, 5), key: 6}), 5.2)

    def test_upgrades_90_point_record_from_criteria_on_restart(self):
        criteria = ratings(8, 7, 9, 6, 8)
        with tempfile.TemporaryDirectory() as directory, application(Path(directory)).app_context():
            with db.engine.begin() as connection:
                connection.exec_driver_sql("""
                    CREATE TABLE rating (user_id INTEGER, movie_id INTEGER, value INTEGER,
                        criteria JSON, total90 INTEGER, updated DATETIME, PRIMARY KEY (user_id, movie_id))
                """)
                connection.exec_driver_sql("INSERT INTO rating VALUES (1, 603, 7, ?, 62, '2026-01-01')",
                                           (json.dumps(criteria),))
            initialize_database()
            initialize_database()
            row = db.session.get(Rating, (1, 603))
            self.assertEqual((row.personal_score, row.value, row.criteria), (7.6, 8, criteria))
            self.assertEqual(row.updated.isoformat(), "2026-01-01T00:00:00")
            db.session.remove()
            db.engine.dispose()

    def test_rejects_invalid_or_incomplete_criteria(self):
        valid = ratings(8, 7, 9, 6, 8)
        for invalid in (
            None, [], {}, ratings(1, 2, 3, 4), {**valid, "extra": 5},
            *({**valid, "story": value} for value in (0, 11, 1.0, 1.5, "8", True, False, None)),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                calculate_total(invalid)

    def test_old_schema_preserves_review_and_rating_until_rerated(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            with application(storage).app_context():
                db.metadata.create_all(db.engine, tables=[
                    table for table in db.metadata.sorted_tables if table is not Rating.__table__
                ])
                db.session.execute(db.text("""
                    CREATE TABLE rating (
                        user_id INTEGER NOT NULL REFERENCES user (id),
                        movie_id INTEGER NOT NULL REFERENCES movie (id),
                        value INTEGER NOT NULL CHECK (value BETWEEN 1 AND 10),
                        updated DATETIME NOT NULL,
                        PRIMARY KEY (user_id, movie_id)
                    )
                """))
                db.session.add(Movie(id=603, title="Матрица", rating=8.7))
                old = Service(storage)
                old.register("Киноман", "password-one")
                old.onboard([])
                db.session.execute(db.text("""
                    INSERT INTO rating VALUES (:user, 603, 8, '2026-01-01 09:00:00')
                """), {"user": old.user.id})
                db.session.execute(db.text("""
                    INSERT INTO review VALUES (:user, 603, 'Первый отзыв о фильме', 0, '2026-01-01 09:00:00')
                """), {"user": old.user.id})
                db.session.commit()
                db.session.remove()
                db.engine.dispose()

            app, _ = prepare(storage, lambda *_: None)
            with app.app_context():
                service = Service(storage)
                self.assertEqual(service.user_ratings, {603: 8})
                self.assertEqual(user_state(service)["rating_details"][603], {"total": 8, "criteria": None})
                self.assertEqual(film_reviews(service, 603)["mine"]["personal_score"], 8)
                old_updated = service.rating_records()[0].updated
                self.assertEqual(service.profile()["stats"]["personal_average"], 8)

                save_review(service, 603, "Изменился только текст старого отзыва")
                self.assertEqual(service.rating_records()[0].updated, old_updated)
                self.assertIsNone(service.rating_records()[0].criteria)

                criteria = ratings(8, 7, 9, 6, 8)
                service.rate(603, criteria=criteria)
                self.assertEqual(service.user_ratings, {603: 8})
                with patch("cineai.routes.recommender.recommend") as recommend:
                    service._rank_for_user(10)
                    self.assertEqual(recommend.call_args.args[0], {603: 8})
                save_review(service, 603, "Текст изменён совместимым клиентом", score=8)
                self.assertEqual(service.rating_records()[0].criteria, criteria)
                self.assertEqual(film_reviews(service, 603)["mine"]["personal_score"], 7.6)
                self.assertEqual(len(service.profile()["history"]), 1)
                self.assertEqual(db.session.get(Movie, 603).rating, 8.7)

                db.session.execute(db.text("""
                    CREATE TRIGGER reject_rating BEFORE INSERT ON rating
                    BEGIN SELECT RAISE(ABORT, 'test write failure'); END
                """))
                db.session.commit()
                with self.assertRaises(IntegrityError):
                    save_review(service, 603, "Отзыв, который не должен сохраниться", criteria=ratings(5, 5, 5, 5, 1))
                self.assertEqual(service.rating_records()[0].criteria, criteria)
                self.assertEqual(film_reviews(service, 603)["mine"]["text"], "Текст изменён совместимым клиентом")
                db.session.remove()
                db.engine.dispose()
