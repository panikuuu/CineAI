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
            self.assertEqual(set(catalog["result"]["movies"][0]), set(MOVIE_FIELDS))
            self.assertEqual(catalog["result"]["movies"][0]["id"], 27205)
            self.assertIsNone(malformed["id"])
            self.assertIn("error", malformed)
            self.assertIn("error", unknown)
            self.assertIn("error", bad)
            self.assertTrue(signup["result"]["needs_onboarding"])

            detail, recent, picked, marked, fav, rated, profile, recs, home = run_batch([
                req(6, "detail", id=27205), req(7, "record_view", id=27205),
                req(8, "onboard", ids=[27205, 13, 550]),
                req(9, "toggle_watch", id=603), req(10, "toggle_favorite", id=603),
                req(11, "rate", id=603, score=9), req(12, "profile"),
                req(13, "recommendations", mood="Лёгкое"), req(14, "bootstrap"),
            ])
            self.assertEqual(detail["result"]["movie"]["id"], 27205)
            self.assertIsNone(recent["result"])
            self.assertFalse(picked["result"]["needs_onboarding"])
            self.assertEqual(marked["result"]["watch_ids"], [603])
            self.assertEqual(fav["result"]["favorite_ids"], [603])
            self.assertEqual(rated["result"]["ratings"], {"603": 9})
            self.assertEqual(profile["result"]["stats"]["count"], 1)
            self.assertTrue(recs["result"]["for_you"])
            self.assertEqual(home["result"]["home"]["recent"][0]["id"], 27205)

            restored, guest, signed_in = run_batch([
                req(15, "bootstrap"), req(16, "logout"),
                req(17, "login", username="Киноман", password="кино-пароль")])
            self.assertFalse(restored["result"]["user"]["needs_onboarding"])
            self.assertIsNone(guest["result"]["username"])
            self.assertEqual(signed_in["result"]["username"], "Киноман")
