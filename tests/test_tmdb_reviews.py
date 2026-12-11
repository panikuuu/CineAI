import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests

from cineai.main import prepare
from cineai.models import db
from cineai.rpc import dispatch


def review_page(results):
    return {"id": 157336, "page": 1, "results": results,
            "total_pages": int(bool(results)), "total_results": len(results)}


def response(payload=None, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(payload).encode("utf-8")
    return result


class TMDBReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        app, cls.service = prepare(Path(directory.name), lambda *_: None, warm_index=False)
        context = app.app_context()
        context.push()
        cls.addClassCleanup(context.pop)
        cls.addClassCleanup(db.engine.dispose)
        cls.addClassCleanup(db.session.remove)

    def setUp(self):
        keys = patch.dict(os.environ, {"TMDB_API_KEY": "", "TMDB_READ_ACCESS_TOKEN": ""})
        keys.start()
        self.addCleanup(keys.stop)

    def fetch(self, movie_id=157336):
        return dispatch(self.service, "tmdb_reviews", {"id": movie_id})

    def test_prefers_russian_then_reads_real_review_fields_from_english_response(self):
        review = {
            "id": "5f0000000000000000000000", "author": "Alex",
            "author_details": {"name": "", "username": "alex", "avatar_path": None, "rating": 9.0},
            "content": "A film about family.\n\nAnd about time.",
            "created_at": "2020-07-04T00:00:00.000Z", "updated_at": "2020-07-04T00:00:00.000Z",
            "url": "https://www.themoviedb.org/review/5f0000000000000000000000",
        }
        languages = []

        def send(request, **kwargs):
            url = urlsplit(request.url)
            self.assertEqual((url.scheme, url.netloc, url.path), (
                "https", "api.themoviedb.org", "/3/movie/157336/reviews",
            ))
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["Authorization"], "Bearer test-token")
            query = parse_qs(url.query)
            self.assertEqual(query["page"], ["1"])
            self.assertNotIn("api_key", query)
            languages.extend(query["language"])
            return response(review_page([review] if languages[-1] == "en-US" else []))

        with patch.dict(os.environ, {"TMDB_READ_ACCESS_TOKEN": "test-token"}), \
                patch.object(requests.Session, "send", side_effect=send):
            result = self.fetch()

        self.assertEqual(languages, ["ru-RU", "en-US"])
        self.assertEqual(result, {"status": "ready", "language": "en-US", "total": 1, "reviews": [{
            "id": "5f0000000000000000000000", "author": "Alex", "rating": 9.0,
            "text": "A film about family.\n\nAnd about time.",
            "url": "https://www.themoviedb.org/review/5f0000000000000000000000",
        }]})

    def test_v3_key_is_read_by_worker_and_missing_credentials_do_not_send_request(self):
        def send(request, **kwargs):
            self.assertEqual(parse_qs(urlsplit(request.url).query)["api_key"], ["test-key"])
            return response(review_page([]))

        with patch.object(requests.Session, "send", side_effect=AssertionError("Unexpected network request")):
            self.assertEqual(self.fetch(), {"status": "missing_key"})
            for value in (True, "157336", -157336, 2147483648):
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Фильм не найден"):
                    self.fetch(value)
        with patch.dict(os.environ, {"TMDB_API_KEY": "test-key"}), \
                patch.object(requests.Session, "send", side_effect=send):
            self.assertEqual(self.fetch(), {"status": "empty"})

    def test_auth_network_and_upstream_failures_are_distinct_from_empty(self):
        for error, expected in (
            (response(status=401), "auth_error"),
            (response(status=403), "auth_error"),
            (response(status=404), "not_found"),
            (requests.Timeout("test-key"), "network_error"),
            (response(status=429), "unavailable"),
            (response(status=500), "unavailable"),
            (response({"other": []}), "unavailable"),
            (response({**review_page([]), "id": 603}), "unavailable"),
        ):
            with self.subTest(expected=expected), patch.dict(os.environ, {"TMDB_API_KEY": "test-key"}), \
                    patch.object(requests.Session, "send", side_effect=[error]):
                self.assertEqual(self.fetch(), {"status": expected})

    def test_returns_first_russian_page_with_unrated_reviews_and_no_untrusted_links(self):
        review = {
            "id": "abc123", "author": "Автор",
            "author_details": {"name": "", "username": "author", "avatar_path": None, "rating": None},
            "content": "Понравилась история.", "created_at": "2025-01-01T00:00:00.000Z",
            "updated_at": "2025-01-01T00:00:00.000Z", "url": "https://unrelated.example/review/abc123",
        }
        with patch.dict(os.environ, {"TMDB_API_KEY": "test-key"}), patch.object(
            requests.Session, "send", side_effect=[response(review_page([review]))],
        ):
            self.assertEqual(self.fetch(), {"status": "ready", "language": "ru-RU", "total": 1, "reviews": [{
                "id": "abc123", "author": "Автор", "rating": None, "text": "Понравилась история.",
                "url": None,
            }]})
