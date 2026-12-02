import tempfile
import unittest
from pathlib import Path

from cineai.duo import choose, connect, suggest_group, vote
from cineai.main import prepare
from cineai.models import db
from cineai.routes import Service


class GroupEveningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.storage = Path(cls.directory.name)
        app, cls.service = prepare(cls.storage, lambda *_: None)
        cls.context = app.app_context()
        cls.context.push()

    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        db.engine.dispose()
        cls.context.pop()
        cls.directory.cleanup()

    def test_search_variants_and_filters(self):
        for text in ("Интерстеллар", "Интерстелар", "Интерстеллра", "Интесстеллар",
                     "Интерстелллар", "Bynthcntkkfh", "Interstellar", "штеукыеуддфк"):
            with self.subTest(text=text):
                result = self.service.catalog(q=text)
                self.assertEqual([m.id for m in result["movies"]], [157336])
                self.assertEqual(result["total"], 1)
        for text in ("Зелёная миля", "Зеленая миля", "Zelenaya milya"):
            with self.subTest(text=text):
                self.assertEqual(self.service.search(text)[0].id, 497)
        self.assertEqual(self.service.catalog(q="Интерстелар", year=1990)["total"], 0)
        self.assertEqual(self.service.catalog(q="несуществующийфильм!@")["total"], 0)

    def test_votes_require_same_members_and_follow_the_viewer(self):
        s = self.service
        for name in ("Анна", "Иван", "Вера"):
            s.register(name, "пароль-кино")
            s.rate(157336, 9)
            s.rate(27205, 8)
            s.rate(550, 3)
        third = connect(s)
        first, second = [connect(s, name, "пароль-кино") for name in ("Анна", "Иван")]
        self.assertEqual(s.username, "Вера")
        self.assertEqual([m.id for m in first["favourites"]], [157336, 27205])
        with self.assertRaises(ValueError):
            connect(s, "Анна", "неверный")
        a, b, c = [p["token"] for p in (first, second, third)]

        def ids(tokens, watched="off"):
            return [r["movie"].id for r in suggest_group(s, [dict(token=t, likes=[]) for t in tokens],
                                                         watched=watched)]

        baseline = ids([a, b])
        film = next(i for i in baseline if i not in (157336, 27205))
        s.feedback(film, "seen")
        self.assertIn(film, ids([a, c], "all"))
        self.assertNotIn(film, ids([a, c], "any"))
        with self.assertRaises(ValueError):
            vote(s, [a, b], 0, film, -1)
        self.assertEqual(choose(s, [a, b], film), [0, 0])
        vote(s, [a, b], 0, film, -1)
        self.assertNotEqual(ids([a, b]), baseline)
        vote(s, [a, b], 1, film, 1)
        self.assertEqual(choose(s, [b, a], film), [1, -1])
        self.assertEqual(ids([a, b]), ids([b, a]))
        self.assertNotIn(film, ids([b, a], "all"))
        self.assertEqual(ids([a, c]), baseline)
        self.assertEqual(ids([a, b, c]), baseline)
        manual = dict(token=None, likes=[157336, 27205])
        guest = suggest_group(s, [dict(token=a, likes=[]), manual, manual], watched="off")
        guest_baseline = suggest_group(s, [manual, manual, manual], watched="off")
        self.assertEqual([r["movie"].id for r in guest], [r["movie"].id for r in guest_baseline])
        self.assertEqual(len(guest[0]["reasons"]), 3)
        with self.assertRaises(ValueError):
            ids([a, a])
        with self.assertRaises(ValueError):
            choose(s, [a, None], film)
        reopened = Service(self.storage)
        new_tokens = [connect(reopened, name, "пароль-кино")["token"] for name in ("Анна", "Иван")]
        self.assertEqual(choose(reopened, new_tokens, film), [-1, 1])
        s.logout()
        with self.assertRaises(ValueError):
            ids([a, b])
