"""Exercise the real worker over its transport using an isolated SQLite installation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cineai.rpc import MOVIE_FIELDS


class RpcTests(unittest.TestCase):
    def test_desktop_protocol_and_session_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, CINEAI_HOME=directory)
            root = Path(__file__).resolve().parents[1]
            command = [os.environ["CINEAI_RPC_BIN"]] if os.environ.get("CINEAI_RPC_BIN") else [
                sys.executable, "-m", "cineai.rpc"]

            def run_batch(requests):
                lines = [json.dumps(row, ensure_ascii=False) if not isinstance(row, str)
                         else row for row in requests]
                result = subprocess.run(command,
                                        input="\n".join(lines) + "\n", text=True, encoding="utf-8",
                                        capture_output=True, timeout=90, check=True, env=env, cwd=root)
                messages = [json.loads(line) for line in result.stdout.splitlines()]
                self.assertEqual(messages.pop(0), {"event": "ready"})
                self.assertEqual(len(messages), len(requests))
                return messages

            def req(number, method, **params):
                return dict(id=number, method=method, params=params)

            guest, malformed, unknown, catalog, bad, signup, typo, group = run_batch([
                req(0, "bootstrap"), "{", req(2, "__dict__"),
                req(3, "catalog", q="Начало"), req(4, "rate", id=27205, score=9),
                req(5, "register", username="Киноман", password="кино-пароль"),
                req(36, "catalog", q="Интерстелар"),
                req(37, "duo_group", viewers=[{"likes": [27205, 157336]}, {"likes": [603, 155]},
                                               {"likes": [13, 550]}]),
            ])
            self.assertEqual(typo["result"]["total"], 1)
            self.assertEqual(typo["result"]["movies"][0]["id"], 157336)
            self.assertTrue(group["result"])
            self.assertEqual(len(group["result"][0]["reasons"]), 3)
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
            self.assertEqual(profile["result"]["seen"], [])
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

            restored, guest, signed_in, fit, marked_seen, suggestions, seen_profile, undone, cleared, duo, tonight = run_batch([
                req(15, "bootstrap"), req(16, "logout"),
                req(17, "login", username="Киноман", password="кино-пароль"),
                req(18, "compare_fit", ids=[27205, 157336]),
                req(19, "feedback", id=157336, kind="seen"),
                req(20, "recommendations", mood=""),
                req(27, "profile"),
                req(21, "feedback", id=157336, kind="seen", active=False),
                req(28, "profile"),
                req(22, "duo", likes_a=[27205, 157336], likes_b=[603, 155], max_runtime=120),
                req(23, "tonight", mood="Лёгкое", minutes=90),
            ])
            self.assertFalse(restored["result"]["user"]["needs_onboarding"])
            self.assertIsNone(guest["result"]["username"])
            self.assertEqual(signed_in["result"]["username"], "Киноман")

            self.assertEqual([row["id"] for row in fit["result"]], [27205, 157336])
            self.assertEqual(marked_seen["result"]["seen_ids"], [157336])
            self.assertEqual([movie["id"] for movie in seen_profile["result"]["seen"]], [157336])
            self.assertNotIn(157336, [movie["id"] for movie, _ in suggestions["result"]["for_you"]])
            self.assertEqual(undone["result"]["seen_ids"], [])
            self.assertEqual(cleared["result"]["seen"], [])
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

            criteria = dict(story=8, acting=7, direction=9, visual_sound=6, atmosphere=8)
            final = dict(story=10, acting=10, direction=10, visual_sound=10, atmosphere=10)
            review = "Рецензия на научную фантастику"
            invalid, quick_rating, new_rating, existing, edited, new_review, profile = run_batch([
                req(29, "save_review", id=157336, body=review, criteria={**criteria, "acting": True}),
                req(30, "rate", id=157336, score=1),
                req(31, "rate", id=157336, criteria=criteria),
                req(32, "save_review", id=157336, body=review),
                req(33, "save_review", id=157336, body=review + " и её персонажей", spoiler=True),
                req(34, "save_review", id=155, body=review, criteria=final),
                req(35, "profile"),
            ])
            self.assertIn("error", invalid)
            self.assertEqual(quick_rating["result"]["ratings"]["157336"], 1)
            self.assertEqual(quick_rating["result"]["rating_details"]["157336"], {"total": 1, "criteria": None})
            self.assertEqual(new_rating["result"]["ratings"]["157336"], 8)
            self.assertEqual(new_rating["result"]["rating_details"]["157336"], {"total": 7.6, "criteria": criteria})
            self.assertEqual(existing["result"]["reviews"]["mine"]["personal_score"], 7.6)
            self.assertTrue(edited["result"]["reviews"]["mine"]["spoiler"])
            self.assertEqual(edited["result"]["user"]["rating_details"], new_rating["result"]["rating_details"])
            self.assertEqual(new_review["result"]["reviews"]["mine"]["personal_score"], 10)
            self.assertEqual(profile["result"]["stats"]["personal_average"], 8.9)

            revised = {**criteria, "story": 9}
            restored, rerated, replacement, reviews, deleted, profile = run_batch([
                req(36, "bootstrap"), req(37, "rate", id=157336, criteria=revised),
                req(38, "rate", id=157336, score=8),
                req(39, "film_reviews", id=157336), req(40, "delete_review", id=157336),
                req(41, "profile"),
            ])
            self.assertEqual(restored["result"]["user"]["rating_details"]["157336"]["criteria"], criteria)
            self.assertEqual(rerated["result"]["rating_details"]["157336"], {"total": 7.8, "criteria": revised})
            self.assertEqual(replacement["result"]["rating_details"]["157336"], {"total": 8, "criteria": None})
            self.assertEqual(reviews["result"]["mine"]["personal_score"], 8)
            self.assertEqual(reviews["result"]["mine"]["text"], review + " и её персонажей")
            self.assertTrue(reviews["result"]["mine"]["spoiler"])
            self.assertIsNone(deleted["result"]["reviews"]["mine"])
            self.assertEqual(deleted["result"]["user"]["ratings"]["157336"], 8)
            self.assertEqual([movie["id"] for movie, _ in profile["result"]["history"]].count(157336), 1)

            detailed, both, revised_impression, invalid_mode, saved_review = run_batch([
                req(42, "rate", id=157336, criteria=criteria, mode="breakdown"),
                req(43, "rate", id=157336, criteria=revised, mode="breakdown"),
                req(44, "rate", id=157336, score=9, mode="impression"),
                req(45, "rate", id=157336, score=3, mode="breakdown"),
                req(46, "save_review", id=157336, body=review, criteria=criteria),
            ])
            self.assertEqual(detailed["result"]["rating_details"]["157336"],
                             {"total": 8, "score": 8, "criteria": criteria})
            self.assertEqual(both["result"]["rating_details"]["157336"],
                             {"total": 8, "score": 8, "criteria": revised})
            self.assertEqual(revised_impression["result"]["ratings"]["157336"], 9)
            self.assertEqual(revised_impression["result"]["rating_details"]["157336"],
                             {"total": 9, "score": 9, "criteria": revised})
            self.assertIn("error", invalid_mode)
            self.assertEqual(saved_review["result"]["reviews"]["mine"]["personal_score"], 9)
            self.assertEqual(saved_review["result"]["user"]["rating_details"]["157336"],
                             {"total": 9, "score": 9, "criteria": criteria})
