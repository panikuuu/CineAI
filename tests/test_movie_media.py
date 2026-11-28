import gzip
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit

from data.build_movie_media import YOUTUBE_ID, enhanced_backdrop, known_titles, trailer_matches, valid_image_url


DATA = Path(__file__).resolve().parents[1] / "data"


class MovieMediaTests(unittest.TestCase):
    def test_catalog_contains_a_thousand_movies_with_verified_media_pairs(self):
        media = json.loads((DATA / "movie-media.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(media), 1000)
        self.assertEqual(len({item["trailer"] for item in media.values()}), len(media))
        self.assertEqual(media["27205"]["trailer"], "JE9z-gy4De4")
        self.assertEqual(media["20992"]["trailer"], "Zq55yxODJiA")
        film_ids = set()
        for filename in ("catalog.json.gz", "russian-catalog.json.gz"):
            with gzip.open(DATA / filename, "rt", encoding="utf-8") as catalog:
                film_ids.update(str(movie["id"]) for movie in json.load(catalog))
        self.assertLessEqual(media.keys(), film_ids)
        config = json.loads((DATA.parent / "desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
        policy = config["app"]["security"]["csp"]
        images = next(directive.split()[1:] for directive in policy.split("; ") if directive.startswith("img-src "))
        galleries = json.loads((DATA / "film-gallery.json").read_text(encoding="utf-8"))
        self.assertIn("https://i.ytimg.com", images)
        self.assertGreaterEqual(sum(key in galleries or "still" in record for key, record in media.items()), 1000)
        for record in media.values():
            self.assertRegex(record["trailer"], rf"^{YOUTUBE_ID.pattern}$")
            self.assertTrue(valid_image_url(record["backdrop"]))
            image_host = f"https://{urlsplit(record['backdrop']).netloc}"
            self.assertIn(image_host, images)
            self.assertIn(record["source"], {"movielens", "curated"})
            if "still" in record:
                self.assertIn(record["still"]["slot"], (1, 2, 3))
                self.assertGreaterEqual(record["still"]["width"], 960)
                self.assertGreaterEqual(record["still"]["height"], 480)

    def test_trailer_identification_rejects_remakes_and_unrelated_clips(self):
        titles = known_titles({"title": "Матрица", "original_title": "The Matrix"}, "Matrix, The (1999)")
        self.assertTrue(trailer_matches("The Matrix - Official Trailer (1999)", titles, 1999))
        self.assertTrue(trailer_matches("Матрица — Трейлер", titles, 1999))
        self.assertFalse(trailer_matches("Other Film - Official Trailer (1999)", titles, 1999))
        self.assertFalse(trailer_matches("The Matrix (2021) Official Trailer", titles, 1999))
        self.assertFalse(trailer_matches("The Matrix - Honest Trailer", titles, 1999))
        self.assertFalse(trailer_matches("The Matrix - Fight Scene (1999)", titles, 1999))

    def test_backdrop_rewrite_keeps_the_original_image_id(self):
        before = "https://avatars.mds.yandex.net/get-ott/2439731/example/678x380"
        self.assertEqual(enhanced_backdrop(before), before.replace("678x380", "1080x608"))
        self.assertFalse(valid_image_url("https://film-grab.com@elsewhere.example/backdrop.jpg"))
        self.assertFalse(valid_image_url("http://film-grab.com/backdrop.jpg"))
