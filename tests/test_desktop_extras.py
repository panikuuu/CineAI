import tkinter as tk
import unittest
from types import SimpleNamespace

from cineai.legacy.desktop_extras import Extras, evening_options


def film(key, runtime, genres="Драма"):
    return SimpleNamespace(id=key, title=f"Фильм {key}", original_title=f"Film {key}",
                           runtime=runtime, genres=genres, cast="A|B", director="C", rating=8, year=2020)


class ExtrasTests(unittest.TestCase):
    def test_evening_candidates_and_explanations(self):
        movies = [film(1, 120), film(2, None), film(3, 121), film(4, 0), film(5, 95)]
        options = evening_options(movies, [(movies[4], "Ваше совпадение"), (film(8, 110), "x")],
                                  ["Драма"], short=True)
        self.assertEqual([m.id for m, _ in options], [5, 1])
        self.assertEqual(options[0][1], "Ваше совпадение")
        self.assertIn("Драма", options[1][1])
        self.assertEqual(len(evening_options(movies, [], [])), 5)

    def test_native_compare_replace_and_filtered_pick(self):
        root = tk.Tk()
        root.withdraw()
        films = [film(1, 120), film(2, None), film(3, 121)]
        service = SimpleNamespace(username="user", profile=lambda: {"watchlist": films, "stats": {"genres": []}},
                                  recommendations=lambda: {"for_you": [(films[0], "Любимый жанр")]})
        opened = []
        desktop = SimpleNamespace(root=root, service=service, catalog="catalog", movie="movie",
                                  poster=lambda parent, movie, width: tk.Canvas(parent, width=width, height=width*3//2),
                                  open=lambda *args: opened.append(args))
        extras = Extras(desktop)

        def widgets(parent):
            for w in parent.winfo_children():
                yield w
                yield from widgets(w)
        def widget(value, klass):
            return next(w for w in widgets(extras.window) if isinstance(w, klass) and w.cget("text") == value)
        try:
            for movie in films:
                extras.mark(movie)
            widget("Заменить этим фильмом", tk.Button).invoke()
            self.assertEqual([m.id for m in extras.selected], [3, 2])
            widget("Убрать", tk.Button).invoke()
            self.assertEqual(extras.selected, [None, films[1]])
            widget("Открыть каталог", tk.Button).invoke()
            self.assertEqual(opened[-1], ("catalog",))
            extras.pick()
            widget("Любимый жанр", tk.Label)
            widget("Другой вариант", tk.Button).invoke()
            self.assertFalse(any(isinstance(w, tk.Label) and w.cget("text") == films[0].title for w in widgets(extras.window)))
            widget("До 120 минут", tk.Checkbutton).invoke()
            widget("Фильм 1", tk.Label)
            self.assertEqual(str(widget("Другой вариант", tk.Button).cget("state")), "disabled")
            widget("Открыть карточку", tk.Button).invoke()
            self.assertEqual(opened[-1], ("movie", 1))
        finally:
            root.destroy()
