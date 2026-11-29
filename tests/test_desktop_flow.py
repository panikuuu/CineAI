"""Exercise the bundled catalogue, recommender, SQLite and local sessions together."""
import tempfile
import unittest
from pathlib import Path

from cineai.main import application
from cineai.models import Movie, User, db
from cineai.routes import Service
from cineai.seed import seed_catalog


class DesktopFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.storage = Path(self.temp.name)
        self.app = application(self.storage)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        seed_catalog()
        self.service = Service(self.storage)

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()
        self.temp.cleanup()

    def test_discover_onboard_rate_and_return(self):
        service = self.service
        self.assertGreaterEqual(Movie.query.count(), 1000)
        self.assertEqual(service.recommendations()["for_you"], [])
        self.assertGreaterEqual(len(service.home()["best"]), 10)
        en = service.search("Inception")
        ru = service.search("Начало")
        self.assertIn(27205, {m.id for m in en} & {m.id for m in ru})
        movie = service.detail(27205)["movie"]
        self.assertGreater(len(service.detail(movie.id)["similar_movies"]), 0)
        filtered = service.catalog(q=movie.director.split("|")[0], genre=movie.genres.split("|")[0],
                                   year=str(movie.year), min_rating=movie.rating)
        self.assertIn(movie.id, {m.id for m in filtered["movies"]})
        with self.assertRaises(ValueError):
            service.toggle_watch(movie.id)
        service.register("Киноман", "мой-пароль")
        self.assertNotEqual(User.query.one().password_hash, "мой-пароль")
        self.assertTrue(service.needs_onboarding)
        choices = service.onboarding_movies()
        self.assertEqual(len(choices), 24)
        picks = [m.id for m in choices[:3]]
        service.onboard(picks)
        before = service.recommendations()["for_you"]
        target, reason = before[0]
        self.assertTrue(reason.strip())
        self.assertNotIn(target.id, picks)
        service.toggle_watch(target.id)
        service.toggle_favorite(target.id)
        self.assertIn(target.id, {m.id for m, _ in service.recommendations()["for_you"]})
        service.rate(target.id, 2)
        self.assertNotIn(target.id, {m.id for m, _ in service.recommendations()["for_you"]})
        service.rate(target.id, 8)
        persisted = Service(self.storage)
        self.assertEqual(persisted.username, "Киноман")
        profile = persisted.profile()
        self.assertEqual(profile["stats"]["count"], 1)
        self.assertEqual(profile["stats"]["average"], 8)
        self.assertEqual(profile["history"][0][1], 8)
        self.assertIn(target.id, persisted.watch_ids)
        self.assertIn(target.id, persisted.favorite_ids)
        persisted.logout()
        self.assertIsNone(Service(self.storage).username)
        with self.assertRaises(ValueError):
            persisted.login("Киноман", "неверно")
        persisted.register("Второй", "другой-пароль")
        persisted.onboard([])
        self.assertFalse(persisted.needs_onboarding)
        self.assertFalse(persisted.recommendations()["for_you"])
        self.assertFalse(persisted.watch_ids)
        persisted.logout()
        persisted.login("киноман", "мой-пароль")
        self.assertIn(target.id, persisted.watch_ids)

    def test_native_widgets_guest_registration_and_movie_return(self):
        import tkinter as tk
        from unittest.mock import patch
        from cineai.legacy.desktop_ui import Desktop

        root = tk.Tk()
        root.withdraw()
        failures = []
        root.report_callback_exception = lambda *error: failures.append(error)

        def descendants(parent):
            for widget in parent.winfo_children():
                yield widget
                yield from descendants(widget)

        def click(text):
            found = next(w for w in descendants(root) if isinstance(w, tk.Button) and w.cget("text") == text)
            found.invoke()
            root.update_idletasks()

        with patch("cineai.legacy.desktop_art.Artwork.request"):
            ui = Desktop(root, self.service)
            ui.nav.manual = True
            ui.nav.render()
            try:
                ui.open(ui.movie, 27205)
                click("Посмотреть позже")
                click("Создать аккаунт")
                name, password = [w for w in descendants(root) if isinstance(w, tk.Entry)]
                name.insert(0, "Зритель")
                password.insert(0, "пароль-теста")
                click("Зарегистрироваться")
                self.assertTrue(self.service.needs_onboarding)
                selected_ids = [m.id for m in self.service.onboarding_movies()[:3]]
                for m in self.service.onboarding_movies()[:3]:
                    card_title = next(w for w in descendants(ui.body)
                                      if isinstance(w, tk.Label) and w.cget("text") == m.title)
                    callback = card_title.bind("<Button-1>").split("[", 1)[1].split(" ", 1)[0]
                    card_title.tk.call(callback, *(["0"] * len(card_title._subst_format)))
                click("Открыть подборку")
                self.assertEqual(self.service._marks("pick"), set(selected_ids))
                self.assertEqual(ui.view, (ui.movie, (27205,)))
                click("Посмотреть позже")
                click("2")
                click("В избранное")
                click("Сравнить")
                self.assertEqual(ui.extras.selected[0].id, 27205)
                click("Открыть каталог")
                ui.open(ui.movie, 603)
                click("Сравнить")
                self.assertEqual([m.id for m in ui.extras.selected], [27205, 603])
                ui.extras._close()
                click("Моя коллекция")
                click("Что посмотреть?")
                click("Открыть карточку")
                self.assertEqual(ui.view, (ui.movie, (27205,)))
                click("Мой профиль")
                self.assertEqual(self.service.profile()["history"][0][1], 2)
                click("Рекомендации")
                self.assertTrue(any(isinstance(w, tk.Label) and w.cget("text") == "Для вас" for w in descendants(root)))
                self.assertFalse(failures, failures)
            finally:
                ui.close()
