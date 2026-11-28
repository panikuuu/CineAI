import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from film_metadata import film_facets
from main import application
from models import RecentView, db
from routes import Service
from seed import seed_catalog


class DesktopUpgradeTests(unittest.TestCase):
    def test_old_profile_and_new_views(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            with application(storage).app_context():
                # Create exactly the tables an installation from the previous version had.
                db.metadata.create_all(db.engine, tables=[table for table in db.metadata.sorted_tables
                                                         if table is not RecentView.__table__])
                seed_catalog()
                old = Service(storage)
                old.register("Старый профиль", "люблю-кино")
                old.onboard([27205, 550, 13])
                old.toggle_watch(603)
                old.rate(862, 8)
                db.session.remove()
                db.create_all()
                service = Service(storage)
                self.assertEqual(service.username, "Старый профиль")
                self.assertEqual(service.watch_ids, {603})
                self.assertEqual(service.user_ratings, {862: 8})
                with patch("routes.datetime") as clock:
                    clock.utcnow.return_value = datetime(2026, 1, 1)
                    service.record_view(603)
                    service.record_view(155)
                    service.record_view(603)
                home = service.home()
                self.assertEqual([m.id for m in home["recent"]], [603, 155])
                for movie in home["featured"]:
                    self.assertTrue((Path(__file__).resolve().parents[1]/"data"/"backdrops"/f"{movie.id}.jpg").is_file())
                films = service.recommendations("Лёгкое")["for_you"]
                self.assertTrue(films)
                for movie, reason in films:
                    self.assertTrue({"Комедия","Семейный","Музыка"} & set(movie.genres.split("|")))
                    self.assertTrue(reason)
                filtered = service.catalog(genre=["Комедия","Драма"], year_from=1990, year_to=2005, min_rating=7)
                self.assertTrue(filtered["total"])
                for movie in filtered["movies"]:
                    genres = set(movie.genres.split("|")) | set(film_facets(movie))
                    self.assertTrue({"Комедия", "Драма"}.issubset(genres))
                    self.assertLessEqual(1990,movie.year)
                    self.assertLessEqual(movie.year,2005)
                    self.assertGreaterEqual(movie.rating,7)
                service.logout()
                self.assertFalse(service.home()["recent"])
                db.session.remove()
                db.engine.dispose()
