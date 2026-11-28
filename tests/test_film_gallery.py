import gzip
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


class FilmGalleryTests(unittest.TestCase):
    def test_gallery_points_to_distinct_high_resolution_film_stills(self):
        galleries = json.loads((ROOT / "data/film-gallery.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(galleries), 30)
        self.assertTrue({"27205", "157336", "19995", "1398"} <= galleries.keys())

        movie_ids = set()
        for name in ("catalog.json.gz", "russian-catalog.json.gz"):
            with gzip.open(ROOT / "data" / name, "rt", encoding="utf-8") as catalog:
                movie_ids.update(str(movie["id"]) for movie in json.load(catalog))
        self.assertLessEqual(galleries.keys(), movie_ids)

        config = json.loads((ROOT / "desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
        policy = config["app"]["security"]["csp"]
        image_hosts = next(directive.split()[1:] for directive in policy.split("; ") if directive.startswith("img-src "))
        originals = set()
        for movie_id, gallery in galleries.items():
            with self.subTest(movie_id=movie_id):
                source = urlsplit(gallery["source"])
                self.assertEqual(source.scheme, "https")
                self.assertTrue(gallery["credit"].strip())
                self.assertGreaterEqual(len(gallery["frames"]), 2)
                captions = set()
                for frame in gallery["frames"]:
                    self.assertGreaterEqual(max(frame["width"], frame["height"] * 16 / 9), 960)
                    self.assertGreaterEqual(frame["height"], 400)
                    self.assertNotIn(frame["image"], originals)
                    self.assertNotIn(frame["caption"], captions)
                    self.assertTrue(frame["caption"].strip())
                    for key in ("image", "thumb"):
                        url = urlsplit(frame[key])
                        self.assertIn(f"{url.scheme}://{url.netloc}", image_hosts)
                    originals.add(frame["image"])
                    captions.add(frame["caption"])
