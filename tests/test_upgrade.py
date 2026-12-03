import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from cineai.film_metadata import film_facets
from cineai.main import application
from cineai.models import DiscoverySignal, Movie, RecentView, db
from cineai.franchises import SERIES_BY_FILM
from cineai.routes import DAILY_MIN_RATING, DAILY_MIN_VOTES, DAILY_ROTATION_SIZE, Service, daily_hit_rotation, widescreen_movies
from cineai.seed import seed_catalog


class DesktopUpgradeTests(unittest.TestCase):
    def test_old_profile_and_new_views(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            with application(storage).app_context():
                # Create exactly the tables an installation from the previous version had.
                db.metadata.create_all(db.engine, tables=[table for table in db.metadata.sorted_tables
                                                         if table not in (RecentView.__table__, DiscoverySignal.__table__)])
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
                with patch("cineai.routes.datetime") as clock:
                    clock.utcnow.return_value = datetime(2026, 1, 1)
                    service.record_view(603)
                    service.record_view(155)
                    service.record_view(603)
                home = service.home()
                self.assertEqual([m.id for m in home["recent"]], [603, 155])
                self.assertEqual(len(home["featured"]), 6)
                self.assertTrue(all(movie.id in widescreen_movies() for movie in home["featured"]))
                with patch("cineai.routes.date") as calendar:
                    calendar.today.return_value = date(2026, 11, 28)
                    first = service.home()["featured"][0].id
                    day_pick = db.session.get(Movie, first)
                    self.assertGreaterEqual(day_pick.rating, DAILY_MIN_RATING)
                    self.assertGreaterEqual(day_pick.votes, DAILY_MIN_VOTES)
                    self.assertEqual(Service(storage / "guest").home()["featured"][0].id, first)
                    self.assertEqual(service.home()["featured"][0].id, first)
                    calendar.today.return_value = date(2026, 11, 29)
                    self.assertNotEqual(service.home()["featured"][0].id, first)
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

    def test_daily_rotation_uses_distinct_series_with_available_media(self):
        rotation = daily_hit_rotation()
        self.assertEqual(len(rotation), DAILY_ROTATION_SIZE)
        self.assertEqual(len({SERIES_BY_FILM.get(film_id, film_id) for film_id in rotation}), len(rotation))
        self.assertTrue(set(rotation).issubset(widescreen_movies()))
