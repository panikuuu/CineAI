import gzip
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

from cineai.main import application
from cineai.models import Mark, Movie, Rating, User, db
from cineai.routes import Service
from cineai.seed import BUNDLED_CATALOGS, BUNDLED_RUSSIAN_OVERVIEWS, DATA, seed_catalog
from data.import_popular import verified_hits


class RussianCatalogTests(unittest.TestCase):
    def test_update_keeps_existing_records_and_installs_localized_movies(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            app = application(storage)
            with app.app_context():
                db.create_all()
                db.session.add(Movie(id=603, title="Моё название фильма"))
                user = User(username="Зритель", login_key="зритель", password_hash="unused")
                db.session.add(user)
                db.session.flush()
                db.session.add_all([
                    Rating(user_id=user.id, movie_id=603, value=9,
                           updated=datetime.utcnow()),
                    Mark(user_id=user.id, movie_id=603, kind="watch"),
                ])
                db.session.commit()
                old_user_id = user.id
                seed_catalog()
                first_count = Movie.query.count()
                seed_catalog()
                catalog_ids = set()
                for name in BUNDLED_CATALOGS:
                    with gzip.open(DATA / name, "rt", encoding="utf-8") as source:
                        movie_ids = [movie["id"] for movie in json.load(source)]
                    self.assertGreaterEqual(len(movie_ids), 500)
                    self.assertEqual(len(movie_ids), len(set(movie_ids)))
                    self.assertTrue(catalog_ids.isdisjoint(movie_ids), name)
                    catalog_ids.update(movie_ids)
                self.assertEqual(first_count, len(catalog_ids))
                self.assertEqual(Movie.query.count(), first_count)
                self.assertEqual(db.session.get(Movie, 603).title, "Моё название фильма")
                self.assertEqual(db.session.get(Rating, (old_user_id, 603)).value, 9)
                self.assertIsNotNone(db.session.get(Mark, (old_user_id, 603, "watch")))
                service = Service(storage)
                self.assertEqual(service.search("Иван Васильевич")[0].id, 20803)
                self.assertEqual(service.search("Брат")[0].id, 20992)
                self.assertEqual(service.search("Оппенгеймер")[0].id, 872585)
                self.assertEqual(service.search("Человек-паук: Нет пути домой")[0].id, 634649)
                self.assertEqual(service.search("Project Hail Mary")[0].id, 687163)
                self.assertEqual(service.search("Чебурашка 2")[0].id, 1228477)
                self.assertEqual(service.search("Wonka")[0].id, 787699)
                self.assertEqual(db.session.get(Movie, 1416281).runtime, 105)
                for id, year in ((693134, 2024), (1233413, 2025), (687163, 2026)):
                    movie = db.session.get(Movie, id)
                    self.assertEqual(movie.year, year)
                    self.assertTrue(movie.poster_url and movie.backdrop_url)
                    self.assertGreater(movie.votes, 1000)
                self.assertTrue(verified_hits().keys() <= catalog_ids)
                markers = db.session.execute(text("SELECT name FROM cineai_catalog_seed")).scalars().all()
                self.assertCountEqual(markers, (*BUNDLED_CATALOGS, BUNDLED_RUSSIAN_OVERVIEWS))
                db.session.remove()
                db.engine.dispose()
