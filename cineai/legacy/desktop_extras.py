"""Native dialogs for comparing films and choosing from a user's watchlist."""
import random
import tkinter as tk


BG = "#171819"
CARD = "#242526"
TEXT = "#f4f4f1"
MUTED = "#b0b1b0"
ACCENT = "#e2c5a6"
FONT = "Segoe UI"


def evening_options(watchlist, recommendations, genres, short=False):
    """Return candidates once each, putting explained personal matches first."""
    movies = {movie.id: movie for movie in watchlist
              if not short or (movie.runtime is not None and 0 < movie.runtime <= 120)}
    options = []
    for movie, reason in recommendations:
        if movie.id in movies:
            options.append((movies.pop(movie.id), reason))
    preferred, remainder = [], []
    for movie in movies.values():
        common = next((genre for genre in genres if genre in (movie.genres or "").split("|")), None)
        if common:
            preferred.append((movie, f"В вашем списке любимых жанров есть «{common}»."))
        elif short:
            remainder.append((movie, f"Есть в вашем списке и укладывается в два часа: {movie.runtime} мин."))
        else:
            remainder.append((movie, "Вы сохранили этот фильм в «Посмотреть позже»."))
    random.shuffle(preferred)
    random.shuffle(remainder)
    return options + preferred + remainder


def text(parent, value, size=11, *, color=TEXT, bold=False, wrap=400):
    return tk.Label(parent, text=value, bg=parent.cget("bg"), fg=color,
                    font=(FONT, size, "bold" if bold else "normal"), wraplength=wrap,
                    justify="left", anchor="w")


def action(parent, title, callback, primary=False):
    return tk.Button(parent, text=title, command=callback, bg=ACCENT if primary else CARD,
                     fg=BG if primary else TEXT, font=(FONT, 10), bd=0, padx=12, pady=6,
                     activebackground=TEXT, activeforeground=BG, cursor="hand2", takefocus=True)


class Extras:
    def __init__(self, desktop):
        self.desktop = desktop
        self.selected = [None, None]
        self.window = None

    def _window(self, title, width, height):
        self._close()
        root = self.desktop.root
        win = self.window = tk.Toplevel(root, bg=BG)
        win.title(title + " · CineAI")
        win.transient(root)
        width = min(width, win.winfo_screenwidth() - 38)
        height = min(height, win.winfo_screenheight() - 88)
        x = max(0, min(root.winfo_rootx() + (root.winfo_width() - width) // 2,
                       win.winfo_screenwidth() - width - 12))
        y = max(0, min(root.winfo_rooty() + (root.winfo_height() - height) // 2,
                       win.winfo_screenheight() - height - 70))
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.minsize(min(width, 530), min(height, 380))
        win.protocol("WM_DELETE_WINDOW", self._close)
        win.bind("<Escape>", lambda _: self._close())
        win.grab_set()
        shell = tk.Frame(win, bg=BG, padx=24, pady=18)
        shell.pack(fill="both", expand=True)
        text(shell, title, 22, bold=True).pack(anchor="w", pady=(0, 14))
        return shell

    def _close(self):
        if self.window and self.window.winfo_exists():
            self.window.destroy()
        self.window = None

    def _navigate(self, target, *args):
        self._close()
        self.desktop.open(target, *args)

    def pick(self):
        service = self.desktop.service
        if not service.username:
            self.desktop.open(self.desktop.auth)
            return
        profile = service.profile()
        recs = service.recommendations()["for_you"] if profile["watchlist"] else []
        shell = self._window("Что посмотреть?", 660, 430)
        short = tk.BooleanVar(shell)
        body = tk.Frame(shell, bg=BG)
        footer = tk.Frame(shell, bg=BG)
        queue = []

        def display():
            for child in (*body.winfo_children(), *footer.winfo_children()):
                child.destroy()
            if not queue:
                message = ("В вашем списке нет фильмов с длительностью до 120 минут."
                           if short.get() and profile["watchlist"] else "Список «Посмотреть позже» пока пуст.")
                text(body, message, 14, wrap=440).pack(anchor="w", pady=20)
                action(footer, "Открыть каталог", lambda: self._navigate(self.desktop.catalog)).pack(side="left")
                return
            movie, reason = queue.pop(0)
            self.desktop.poster(body, movie, 124).pack(side="left", anchor="n", padx=(0, 20))
            info = tk.Frame(body, bg=BG)
            info.pack(fill="both", expand=True)
            text(info, movie.title, 17, bold=True, wrap=310).pack(anchor="w")
            meta = [str(movie.year or ""), f"{movie.runtime} мин" if movie.runtime else "",
                    (movie.genres or "").replace("|", ", ")]
            text(info, " · ".join(filter(None, meta)), color=MUTED, wrap=310).pack(anchor="w", pady=8)
            text(info, reason, color=ACCENT, wrap=320).pack(anchor="w")
            action(footer, "Открыть карточку", lambda: self._navigate(self.desktop.movie, movie.id), True).pack(side="left")
            next_button = action(footer, "Другой вариант", display)
            next_button.pack(side="left", padx=8)
            if not queue:
                next_button.configure(state="disabled")

        def refill():
            queue[:] = evening_options(profile["watchlist"], recs, profile["stats"]["genres"], short.get())
            display()

        tk.Checkbutton(shell, text="До 120 минут", variable=short, command=refill,
                       bg=BG, fg=TEXT, activebackground=BG, activeforeground=TEXT,
                       selectcolor=CARD, font=(FONT, 11), cursor="hand2").pack(anchor="w", pady=(0, 12))
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        body.pack(fill="both", expand=True)
        refill()

    def mark(self, movie):
        if any(m and m.id == movie.id for m in self.selected):
            self.compare()
        elif None in self.selected:
            self.selected[self.selected.index(None)] = movie
            self.compare()
        else:
            self.compare(replacement=movie)

    def compare(self, replacement=None):
        shell = self._window("Сравнение фильмов", 820, 720)
        if replacement is not None:
            text(shell, f"Какой фильм заменить на «{replacement.title}»?", color=ACCENT, wrap=680).pack(anchor="w", pady=(0, 8))
        canvas = tk.Canvas(shell, bg=BG, bd=0, highlightthickness=0)
        scroll = tk.Scrollbar(shell, command=canvas.yview, orient="vertical", width=12)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        table = tk.Frame(canvas, bg=BG)
        window_id = canvas.create_window(0, 0, anchor="nw", window=table)
        table.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window_id, width=e.width))
        def wheel(event):
            canvas.yview_scroll(-int(event.delta / 120), "units")
            return "break"

        self.window.bind("<MouseWheel>", wheel)
        self.window.bind("<Next>", lambda _: canvas.yview_scroll(1, "pages"))
        self.window.bind("<Prior>", lambda _: canvas.yview_scroll(-1, "pages"))
        values = []
        for idx, movie in enumerate(self.selected):
            table.columnconfigure(idx, weight=1, uniform="film")
            pane = self._cell(table, 0, idx)
            if movie is None:
                text(pane, "Выберите фильм", 15, bold=True).pack(anchor="w", pady=(10, 8))
                action(pane, "Открыть каталог", lambda: self._navigate(self.desktop.catalog), True).pack(anchor="w")
                values.append({})
                continue
            if replacement is not None:
                action(pane, "Заменить этим фильмом", lambda i=idx: self._set(i, replacement), True).pack(anchor="w", pady=(0, 8))
            self.desktop.poster(pane, movie, 104).pack(anchor="w")
            text(pane, movie.title, 15, bold=True, wrap=268).pack(anchor="w", pady=(7, 0))
            if movie.original_title and movie.original_title != movie.title:
                text(pane, movie.original_title, 10, color=MUTED, wrap=268).pack(anchor="w")
            values.append({
                "Год": movie.year, "Длительность": f"{movie.runtime} мин" if movie.runtime else None,
                "Оценка зрителей": f"{movie.rating:.1f} / 10" if movie.rating else None,
                "Жанры": (movie.genres or "").replace("|", ", "),
                "Режиссёр": (movie.director or "").replace("|", ", "),
                "В ролях": ", ".join((movie.cast or "").split("|")[:3]),
            })
        for row, caption in enumerate(("Год", "Длительность", "Оценка зрителей", "Жанры", "Режиссёр", "В ролях"), 1):
            for idx, fields in enumerate(values):
                if fields:
                    cell = self._cell(table, row, idx)
                    text(cell, caption, 9, color=MUTED).pack(anchor="w")
                    text(cell, str(fields[caption] or "—"), wrap=268).pack(anchor="w")
        for idx, movie in enumerate(self.selected):
            if movie:
                row = self._cell(table, 7, idx)
                action(row, "Карточка", lambda m=movie: self._navigate(self.desktop.movie, m.id)).pack(side="left")
                action(row, "Убрать", lambda i=idx: self._set(i, None)).pack(side="right")

    def _cell(self, table, row, column):
        pane = tk.Frame(table, bg=CARD, padx=12, pady=6)
        pane.grid(row=row, column=column, sticky="nsew", padx=(0, 5) if column == 0 else (5, 0))
        return pane

    def _set(self, slot, movie):
        self.selected[slot] = movie
        self.compare()
