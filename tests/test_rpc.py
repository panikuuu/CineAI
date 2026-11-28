"""Exercise the real worker over its transport using an isolated SQLite installation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cineai_rpc import MOVIE_FIELDS


class RpcTests(unittest.TestCase):
    def test_desktop_protocol_and_session_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, CINEAI_HOME=directory)
            worker = Path(__file__).resolve().parents[1] / "cineai_rpc.py"
            command = [os.environ["CINEAI_RPC_BIN"]] if os.environ.get("CINEAI_RPC_BIN") else [
                sys.executable, str(worker)]

            def run_batch(requests):
                lines = [json.dumps(row, ensure_ascii=False) if not isinstance(row, str)
                         else row for row in requests]
                result = subprocess.run(command,
                                        input="\n".join(lines) + "\n", text=True, encoding="utf-8",
                                        capture_output=True, timeout=90, check=True, env=env)
                messages = [json.loads(line) for line in result.stdout.splitlines()]
                self.assertEqual(messages.pop(0), {"event": "ready"})
                self.assertEqual(len(messages), len(requests))
                return messages

            def req(number, method, **params):
                return dict(id=number, method=method, params=params)

            guest, malformed, unknown, catalog, bad, signup = run_batch([
                req(0, "bootstrap"), "{", req(2, "__dict__"),
                req(3, "catalog", q="Начало"), req(4, "rate", id=27205, score=9),
                req(5, "register", username="Киноман", password="кино-пароль"),
            ])
            self.assertEqual(set(guest["result"]), {"user", "home"})
            self.assertIsNone(guest["result"]["user"]["username"])
            self.assertTrue(guest["result"]["home"]["featured"])
            self.assertEqual(set(catalog["result"]["movies"][0]), set(MOVIE_FIELDS) | {"facets"})
            self.assertEqual(catalog["result"]["movies"][0]["id"], 27205)
            self.assertIn("Ограбления", catalog["result"]["movies"][0]["facets"])
            self.assertIsNone(malformed["id"])
            self.assertIn("error", malformed)
            self.assertIn("error", unknown)
            self.assertIn("error", bad)
            self.assertTrue(signup["result"]["needs_onboarding"])

            detail, recent, picked, marked, fav, rated, profile, recs, home, russian, reviews, metadata = run_batch([
                req(6, "detail", id=27205), req(7, "record_view", id=27205),
                req(8, "onboard", ids=[27205, 13, 550]),
                req(9, "toggle_watch", id=603), req(10, "toggle_favorite", id=603),
                req(11, "rate", id=603, score=9), req(12, "profile"),
                req(13, "recommendations", mood="Лёгкое"), req(14, "bootstrap"),
                req(24, "catalog", genre="Русскоязычное кино"),
                req(25, "film_reviews", id=157336),
                req(26, "film_metadata", ids=[27205, 157336]),
            ])
            self.assertEqual(detail["result"]["movie"]["id"], 27205)
            self.assertIsNone(recent["result"])
            self.assertFalse(picked["result"]["needs_onboarding"])
            self.assertEqual(marked["result"]["watch_ids"], [603])
            self.assertEqual(fav["result"]["favorite_ids"], [603])
            self.assertEqual(rated["result"]["ratings"], {"603": 9})
            self.assertEqual(profile["result"]["stats"]["count"], 1)
            self.assertTrue(recs["result"]["for_you"])
            self.assertTrue(recs["result"]["series"])
            self.assertEqual(home["result"]["home"]["recent"][0]["id"], 27205)
            self.assertGreaterEqual(russian["result"]["total"], 647)
            self.assertEqual(len(reviews["result"]["external"]), 3)
            self.assertIsNone(reviews["result"]["mine"])
            first, second = metadata["result"]
            self.assertEqual([first["id"], second["id"]], [27205, 157336])
            self.assertIn("Драма", first["facets"])
            self.assertEqual(set(second["metrics"]), {"depth", "action", "tension", "relationships"})

            restored, guest, signed_in, fit, marked_seen, suggestions, undone, duo, tonight = run_batch([
                req(15, "bootstrap"), req(16, "logout"),
                req(17, "login", username="Киноман", password="кино-пароль"),
                req(18, "compare_fit", ids=[27205, 157336]),
                req(19, "feedback", id=157336, kind="seen"),
                req(20, "recommendations", mood=""),
                req(21, "feedback", id=157336, kind="seen", active=False),
                req(22, "duo", likes_a=[27205, 157336], likes_b=[603, 155], max_runtime=120),
                req(23, "tonight", mood="Лёгкое", minutes=90),
            ])
            self.assertFalse(restored["result"]["user"]["needs_onboarding"])
            self.assertIsNone(guest["result"]["username"])
            self.assertEqual(signed_in["result"]["username"], "Киноман")

            self.assertEqual([row["id"] for row in fit["result"]], [27205, 157336])
            self.assertEqual(marked_seen["result"]["seen_ids"], [157336])
            self.assertNotIn(157336, [movie["id"] for movie, _ in suggestions["result"]["for_you"]])
            self.assertEqual(undone["result"]["seen_ids"], [])
            self.assertTrue(duo["result"])
            for row in duo["result"]:
                self.assertTrue(row["reason_a"] and row["reason_b"])
                self.assertLessEqual(row["movie"]["runtime"], 120)
            self.assertEqual(len(tonight["result"]), 3)
            for movie, reason in tonight["result"]:
                self.assertTrue({"Комедия", "Семейный", "Музыка"} & set(movie["genres"].split("|")))
                self.assertNotIn(movie["id"], {27205, 13, 550, 603})
                self.assertLessEqual(movie["runtime"], 90)
                self.assertTrue(reason)
