import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from cineai.models import Movie, db
from cineai import seed


def write_catalog(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as file:
        json.dump(rows, file, ensure_ascii=False)


class RussianOverviewsTests(unittest.TestCase):
    def test_tmdb_refresh_keeps_existing_synopsis_but_fills_missing_text(self):
        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(app)
        with app.app_context(), patch.dict(seed.os.environ, {"TMDB_API_KEY": "test"}), \
                patch.object(seed, "load_dotenv"), patch.object(seed.requests, "Session") as session:
            db.create_all()
            db.session.add_all([Movie(id=1, title="Film", overview="Ручное описание."),
                                Movie(id=2, title="Second", overview="")])
            db.session.commit()
            client = session.return_value.__enter__.return_value
            client.get.return_value.json.side_effect = [
                {"results": [{"id": 1}, {"id": 2}], "total_pages": 1},
                {"id": 1, "title": "Updated Film", "original_title": "Film", "overview": "Original text."},
                {"id": 2, "title": "Second", "original_title": "Second", "overview": "Новое описание."},
            ]
            seed.refresh_tmdb()
            self.assertEqual(db.session.get(Movie, 1).title, "Updated Film")
            self.assertEqual(db.session.get(Movie, 1).overview, "Ручное описание.")
            self.assertEqual(db.session.get(Movie, 2).overview, "Новое описание.")

    def test_seed_localizes_new_and_installed_movies_but_keeps_manual_edits(self):
        source = "A young librarian investigates a disappearance."
        localized = "Молодой библиотекарь расследует исчезновение."
        original_hash = hashlib.sha256(source.encode()).hexdigest()
        with tempfile.TemporaryDirectory() as root:
            data = Path(root)
            rows = [{"id": mid, "title": f"Film {mid}", "overview": source} for mid in range(1, 5)]
            write_catalog(data / "catalog.json.gz", rows)
            for mid, name in enumerate(("russian-catalog.json.gz", "popular-catalog.json.gz"), 101):
                write_catalog(data / name, [{"id": mid, "title": f"Film {mid}"}])

            app = Flask(__name__)
            app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
            db.init_app(app)
            with app.app_context(), patch.object(seed, "DATA", data):
                db.create_all()
                seed.seed_catalog()
                db.session.get(Movie, 3).overview = "Ручной русский синопсис."
                db.session.get(Movie, 4).overview = "Local editor's English wording."
                db.session.delete(db.session.get(Movie, 2))
                db.session.commit()
                updated_rows = rows + [{"id": 5, "title": "New Film", "overview": source}]
                write_catalog(data / "catalog.json.gz", updated_rows)
                write_catalog(data / "russian-overviews.json.gz", [
                    {"id": mid, "overview": localized, "source_sha256": original_hash}
                    for mid in range(1, 6)
                ])
                seed.seed_catalog()
                self.assertEqual(db.session.get(Movie, 1).overview, localized)
                self.assertEqual(db.session.get(Movie, 5).overview, localized)
                self.assertEqual(db.session.get(Movie, 3).overview, "Ручной русский синопсис.")
                self.assertEqual(db.session.get(Movie, 4).overview, "Local editor's English wording.")
                seed.seed_catalog()
                self.assertEqual(db.session.get(Movie, 2).overview, localized)


if __name__ == "__main__":
    unittest.main()
