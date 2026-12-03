import base64
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from cineai.letterboxd import import_letterboxd
from cineai.main import application
from cineai.models import Movie, Rating, db
from cineai.ratings import CRITERIA, initialize_database
from cineai.routes import Service
from cineai.rpc import dispatch


HEADER = "Date,Name,Year,Letterboxd URI,Rating\n"


def encoded(payload):
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    return base64.b64encode(raw).decode("ascii")


def zipped(entries):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return encoded(stream.getvalue())


class LetterboxdTests(unittest.TestCase):
    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        path = Path(storage.name)
        context = application(path).app_context()
        context.push()
        self.addCleanup(context.pop)
        self.addCleanup(db.engine.dispose)
        self.addCleanup(db.session.remove)
        initialize_database()
        db.session.add_all([
            Movie(id=1, title="Матрица", original_title="The Matrix", year=1999),
            Movie(id=2, title="До рассвета", original_title="Before Sunrise", year=1995),
            Movie(id=3, title="Дюна", original_title="Dune", year=2021),
            Movie(id=4, title="Double", year=2020),
            Movie(id=5, title="Двойник", original_title="Double", year=2020),
            Movie(id=6, title="Other", year=2022),
            Movie(id=7, title="Amélie", year=2001),
        ])
        db.session.commit()
        self.service = Service(path)

    def sign_in(self):
        self.service.register("Киноман", "password123")

    def test_preview_apply_and_reimport(self):
        self.sign_in()
        criteria = dict.fromkeys(CRITERIA, 9)
        self.service.rate(1, criteria=criteria, mode="breakdown")
        data = encoded("\ufeff" + HEADER + (
            "2024-01-01,the matrix,1999,,2.5\n"
            "2024-01-02,Before Sunrise,1995,,4.5\n"
            "2024-02-02, До рассвета ,1995,,4.5\n"
            "2024-01-03,Double,2020,,3\n"
            "2024-01-04,Other,2021,,4\n"
            "2024-01-05,Dune,2021,,4\n"
            "2024-01-06,Дюна,2021,,3.5\n"
            "2024-01-07,Other,2022,,4.2\n"
            "2024-01-08,Ame\u0301lie,2001,,0.5\n"
        ))
        preview = import_letterboxd(self.service, data)
        self.assertEqual(preview, {
            "rows": 9, "ready": 2, "imported": 0, "existing": 1, "missing": 1, "ambiguous": 1,
            "duplicates": 1, "conflicts": 2, "invalid": 1,
            "examples": [
                {"name": "Double", "year": 2020, "reason": "ambiguous"},
                {"name": "Other", "year": 2021, "reason": "missing"},
                {"name": "Dune", "year": 2021, "reason": "conflict"},
            ],
        })
        self.assertEqual(self.service.user_ratings, {1: 9})
        applied = import_letterboxd(self.service, data, apply=True)
        self.assertEqual(applied, {**preview, "ready": 0, "imported": 2})
        self.assertEqual(self.service.user_ratings, {1: 9, 2: 9, 7: 1})
        user = self.service.user.id
        self.assertEqual(db.session.get(Rating, (user, 1)).criteria, criteria)
        imported = db.session.get(Rating, (user, 2))
        self.assertTrue(imported.explicit_score)
        self.assertIsNone(imported.criteria)
        self.assertEqual(imported.updated, datetime(2024, 2, 2))
        again = import_letterboxd(self.service, data, apply=True)
        self.assertEqual(again, {**applied, "imported": 0, "existing": 3})

    def test_only_one_root_file_in_export_is_used(self):
        self.sign_in()
        data = zipped([
            ("deleted/ratings.csv", HEADER + "2024-01-01,Dune,2021,,1\n"),
            ("ratings.csv", 'Title,Year,Rating\nDune,2021,"5,0"\n'),
            ("lists/ratings.csv", HEADER + "2024-01-01,Other,2022,,5\n"),
        ])
        self.assertEqual(import_letterboxd(self.service, data, apply=True)["imported"], 1)
        self.assertEqual(self.service.user_ratings, {3: 10})
        for entries in [(('deleted/ratings.csv', HEADER),), (('ratings.csv', HEADER), ('RATINGS.CSV', HEADER))]:
            with self.subTest(entries=entries), self.assertRaisesRegex(ValueError, "корне ZIP"):
                import_letterboxd(self.service, zipped(entries), apply=True)

    def test_invalid_export_size_and_rows_do_not_write(self):
        self.sign_in()
        for data in ("invalid!", encoded(b"PK\x03\x04bad"), encoded("Title,Year\nOther,2022\n"),
                     encoded(HEADER + '2024-01-01,"Dune,2021,,3.5\n')):
            with self.subTest(data=data), self.assertRaises(ValueError):
                import_letterboxd(self.service, data, apply=True)
        with patch("cineai.letterboxd.MAX_CSV_BYTES", 4), self.assertRaisesRegex(ValueError, "8 МБ"):
            import_letterboxd(self.service, zipped([("ratings.csv", HEADER)]), apply=True)
        two_rows = HEADER + "2024-01-01,Dune,2021,,5\n2024-01-01,Other,2022,,5\n"
        with patch("cineai.letterboxd.MAX_ROWS", 1), self.assertRaisesRegex(ValueError, "50 000"):
            import_letterboxd(self.service, encoded(two_rows), apply=True)
        self.assertEqual(self.service.user_ratings, {})

    def test_requires_profile_and_strict_confirmation(self):
        data = encoded(HEADER)
        with self.assertRaisesRegex(ValueError, "Войдите"):
            import_letterboxd(self.service, data)
        self.sign_in()
        with self.assertRaisesRegex(ValueError, "подтверждение"):
            import_letterboxd(self.service, data, apply="false")

    def test_rpc_apply_rechecks_state_and_returns_current_profile(self):
        self.sign_in()
        data = encoded(HEADER + "2024-01-01,Dune,2021,,2\n2024-01-01,Other,2022,,3\n")
        preview = dispatch(self.service, "letterboxd_import", {"data": data})
        self.assertNotIn("user", preview)
        self.assertEqual(preview["report"]["ready"], 2)
        self.service.rate(3, score=9, mode="impression")
        applied = dispatch(self.service, "letterboxd_import", {"data": data, "apply": True})
        self.assertEqual(applied["report"]["existing"], 1)
        self.assertEqual(applied["report"]["imported"], 1)
        self.assertEqual(applied["user"]["ratings"], {3: 9, 6: 6})
