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
from cineai.seed import DATA, seed_catalog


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
                with gzip.open(DATA / "russian-catalog.json.gz", "rt", encoding="utf-8") as source:
                    extra = json.load(source)
                with gzip.open(DATA / "catalog.json.gz", "rt", encoding="utf-8") as source:
                    base = json.load(source)
                self.assertEqual(first_count, len(base) + len(extra))
                self.assertEqual(Movie.query.count(), first_count)
                self.assertGreaterEqual(len(extra), 500)
                self.assertEqual(db.session.get(Movie, 603).title, "Моё название фильма")
                self.assertEqual(db.session.get(Rating, (old_user_id, 603)).value, 9)
                self.assertIsNotNone(db.session.get(Mark, (old_user_id, 603, "watch")))
                service = Service(storage)
                self.assertEqual(service.search("Иван Васильевич")[0].id, 20803)
                self.assertEqual(service.search("Брат")[0].id, 20992)
                markers = db.session.execute(text("SELECT COUNT(*) FROM cineai_catalog_seed")).scalar()
                self.assertEqual(markers, 2)
                db.session.remove()
                db.engine.dispose()
