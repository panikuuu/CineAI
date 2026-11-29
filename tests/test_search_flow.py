"""Search workflow on a real SQLite catalog and a Tk event loop."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from cineai.legacy.desktop_ui import Desktop
from cineai.main import application
from cineai.models import db
from cineai.routes import Service
from cineai.seed import seed_catalog


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


class SearchFlowTest(unittest.TestCase):
    def test_catalog_shortcut_suggestions_filters_and_navigation(self):
        with tempfile.TemporaryDirectory() as folder:
            storage = Path(folder)
            with application(storage).app_context():
                db.create_all()
                seed_catalog()
                service = Service(storage)
                root = tk.Tk()
                root.withdraw()
                errors = []
                root.report_callback_exception = lambda *exc: errors.append(exc)
                try:
                    with patch("cineai.legacy.desktop_art.Artwork.request"):
                        desktop = Desktop(root, service)
                        search = desktop.search_view
                        search._shortcut(None)
                        root.update_idletasks()
                        search.query_var.set("Inception")
                        search._step(1)
                        self.assertEqual(search.suggestions[search.selected].id, 27205)
                        search._enter(None)
                        self.assertEqual(desktop.view, (desktop.movie, (27205,)))
                        desktop.back()
                        self.assertEqual(search.query_var.get(), "Inception")
                        search._step(-1)
                        self.assertEqual(search.selected, len(search.suggestions))
                        search._enter(None)
                        self.assertEqual(search.query, "Inception")
                        search._filters("genres")
                        checks = {w.cget("text"): w for w in descendants(search.panel)
                                  if isinstance(w, tk.Checkbutton)}
                        checks["Фантастика"].invoke()
                        checks["Боевик"].invoke()
                        def choose_label(text):
                            button = next(w for w in descendants(search.panel)
                                          if isinstance(w, tk.Button) and w["text"] == text)
                            button.invoke()
                        choose_label("Применить")
                        search._filters("years")
                        fields = [w for w in descendants(search.panel) if isinstance(w, tk.Entry)]
                        for field, value in zip(fields, ("2010", "2009")):
                            field.insert(0, value)
                        apply = next(w for w in descendants(search.panel)
                                     if isinstance(w, tk.Button) and w["text"] == "Применить")
                        apply.invoke()
                        self.assertEqual(search.panel_type, "years")
                        fields[1].delete(0, "end")
                        fields[1].insert(0, "2010")
                        apply.invoke()
                        self.assertIsNone(search.panel)
                        search._filters("rating")
                        choose_label("От 8 из 10")
                        self.assertEqual(search.rating, "8")
                        filtered = search._render()
                        self.assertEqual([m.id for m in filtered["movies"]], [27205])
                        self.assertEqual(set(search.genres), {"Фантастика", "Боевик"})
                        clear = next(w for w in search.input.master.winfo_children()
                                     if isinstance(w, tk.Button) and w["text"] == "Очистить")
                        clear.invoke()
                        self.assertEqual((search.draft, search.query, search.rating), ("", "", "8"))
                        search._filters("genres")
                        self.assertIsInstance(search.panel_shell, tk.Canvas)
                        self.assertIs(search.panel.master, search.panel_shell)
                        choose_label("Любой жанр")
                        self.assertEqual(search.genres, ())
                        self.assertEqual((search.year_from, search.year_to, search.rating), ("2010", "2010", "8"))
                        search._reset()
                        search._stop_timer()
                        search._page(2)
                        first_on_page = search._render()["movies"][0].id
                        desktop.open(desktop.movie, first_on_page)
                        desktop.back()
                        self.assertEqual(search.page, 2)
                        search.query_var.set("несуществующийфильм!@")
                        search._enter(None)
                        self.assertEqual(search._render()["total"], 0)
                        self.assertFalse(errors, errors)
                finally:
                    if "desktop" in locals():
                        desktop.close()
                    else:
                        root.destroy()
                    db.session.remove()
                    db.engine.dispose()
