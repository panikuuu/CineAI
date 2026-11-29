"""Native Windows movie browser. Tk widgets own navigation and input."""
from cineai.paths import DATA as ASSETS
import tkinter as tk
from tkinter import messagebox

from cineai.legacy.desktop_art import Artwork, PosterCanvas
from cineai.legacy.desktop_shell_hero import Hero
from cineai.legacy.desktop_shell_nav import Sidebar
from cineai.legacy.desktop_shell_details import show_details
from cineai.legacy.desktop_shell_scrollbar import Scrollbar
from cineai.legacy.desktop_scroll import SmoothScroll

BG = "#171819"
SURFACE = "#242526"
LINE = "#393a3c"
TEXT = "#f4f4f1"
MUTED = "#b0b1b0"
ACCENT = "#e2c5a6"
INK = "#1d1813"
FONT = "Segoe UI"


def frame(parent, **options):
    return tk.Frame(parent, bg=parent.cget("bg"), **options)


def label(parent, text, size=10, color=TEXT, bold=False, **options):
    return tk.Label(parent, text=text, fg=color, bg=parent.cget("bg"),
                    font=(FONT, size, "bold" if bold else "normal"),
                    justify="left", anchor="w", **options)


def button(parent, text, action, primary=False):
    return tk.Button(parent, text=text, command=action, font=(FONT, 10),
                     cursor="hand2", fg=INK if primary else TEXT,
                     bg=ACCENT if primary else SURFACE, activebackground="#cac3b9",
                     activeforeground=INK, relief="flat", bd=0, padx=12, pady=6,
                     highlightcolor=ACCENT, takefocus=True)


def entry(parent, variable=None, password=False, width=30):
    return tk.Entry(parent, textvariable=variable, show="●" if password else "",
                    width=width, bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                    font=(FONT, 11), relief="flat", highlightthickness=1,
                    highlightbackground=LINE, highlightcolor=ACCENT)


class Desktop:
    def __init__(self, root, service):
        self.root, self.service = root, service
        root.title("CineAI")
        icon = ASSETS.parent / "assets" / "cineai.ico"
        if icon.is_file() and root.tk.call("tk", "windowingsystem") == "win32":
            root.iconbitmap(default=str(icon))
        root.geometry(f"{min(1180,root.winfo_screenwidth()-32)}x{min(800,root.winfo_screenheight()-76)}")
        root.minsize(690, 480)
        root.configure(bg=BG)
        self.artwork = Artwork(root)
        self.pending = None
        self.restore = None
        self.trail = []
        self.view = None
        self.positions = {}
        self.shelf_positions = {}
        self.collection_tab = "watchlist"
        self.featured_index = 0
        self.mood = ""
        self.view_user = service.username
        from cineai.legacy.desktop_extras import Extras
        from cineai.legacy.desktop_search import SearchView
        self.extras = Extras(self)
        self.nav = Sidebar(root, self)
        self.nav.pack(side="left", fill="y")
        tk.Frame(root, width=1, bg=LINE).pack(side="left", fill="y")
        area = frame(root)
        area.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(area, bg=BG, bd=0, highlightthickness=0)
        scroll = Scrollbar(area, command=self.scroll_command)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=BG, padx=28, pady=16)
        self.scroller = SmoothScroll(self.canvas, self.body)
        self.artwork.scrolling = lambda: self.scroller.timer is not None
        self.window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body_size = None
        self.content_width = None
        self.body.bind("<Configure>", self.body_configured)
        self.canvas.bind("<Configure>", self.canvas_configured)
        self.search_view = SearchView(self)
        root.bind("<Configure>", lambda e: self.nav.responsive(e.width) if e.widget is root else None, add="+")
        root.bind_all("<MouseWheel>", self.wheel)
        root.bind("<Alt-Left>", lambda _: self.back())
        root.bind("<Control-f>", lambda _: self.open(self.catalog))
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.update_idletasks()
        self.open(self.onboarding if service.needs_onboarding else self.home)

    def wheel(self, event):
        return self.scroller.wheel(event)

    def body_configured(self, event):
        size = event.width, event.height
        if self.body_size != size:
            self.body_size = size
            self.canvas.configure(scrollregion=(0,0,*size))

    def canvas_configured(self, event):
        if self.content_width != event.width:
            self.content_width = event.width
            self.canvas.itemconfigure(self.window, width=event.width)

    def scroll_command(self, *args):
        self.scroller.cancel()
        self.canvas.yview(*args)

    def close(self):
        self.scroller.cancel()
        self.artwork.close()
        self.root.destroy()

    def later(self, action):
        if self.pending:
            self.root.after_cancel(self.pending)
        def run():
            self.pending = None
            action()
        self.pending = self.root.after(200, run)

    def open(self, action, *args, track=True):
        self.scroller.cancel()
        if self.pending:
            self.root.after_cancel(self.pending)
            self.pending = None
        self.search_view.leave()
        if self.view:
            self.positions[(self.view_user, self.view)] = self.canvas.yview()[0]
        if track and self.view and self.view != (action, args):
            self.trail.append(self.view)
        self.view = (action, args)
        self.view_user = self.service.username
        self.watch_ids = self.service.watch_ids
        for child in self.body.winfo_children():
            child.destroy()
        self.canvas.yview_moveto(0)
        self.nav.render()
        if self.trail and action in (self.movie, self.auth):
            back = button(self.body, "‹  Назад", self.back)
            back.configure(bg=BG, fg=MUTED, padx=0)
            back.pack(anchor="w")
        try:
            action(*args)
            if self.view and self.view[0] == action:
                self.root.update_idletasks()
                offset = self.positions.get((self.view_user,self.view), 0)
                self.canvas.yview_moveto(offset)
        except ValueError as exc:
            messagebox.showerror("CineAI", str(exc), parent=self.root)

    def back(self):
        action, args = self.trail.pop() if self.trail else (self.home, ())
        self.open(action, *args, track=False)

    def heading(self, title, subtitle=""):
        label(self.body, title, 28, bold=True).pack(anchor="w", pady=(8, 0))
        if subtitle:
            label(self.body, subtitle, 11, MUTED, wraplength=610).pack(anchor="w", pady=(3, 13))

    def poster(self, parent, movie, width, height=None):
        height = height or width * 3 // 2
        c = PosterCanvas(parent, width=width, height=height, bg=SURFACE, bd=0,
                      highlightthickness=0)
        c.create_text(12, height - 41, width=width-24, anchor="sw", text=movie.title,
                      fill=TEXT, font=(FONT, 13, "bold"))
        c.create_text(12, height - 17, anchor="sw", text=str(movie.year or ""),
                      fill=ACCENT, font=(FONT, 10))
        local = ASSETS / "posters" / f"{movie.id}.jpg"
        self.artwork.request(local if local.exists() else movie.poster_url, c, (width, height))
        return c

    def card(self, parent, movie, width, reason="", select=None, selected=False):
        box = frame(parent)
        callback = select or (lambda: self.open(self.movie, movie.id))
        art = self.poster(box, movie, width)
        art.pack(anchor="w")
        title = label(box, movie.title, 11, bold=True, wraplength=width)
        title.pack(anchor="w", pady=(7, 0))
        if movie.original_title and movie.original_title.casefold() != movie.title.casefold():
            label(box, movie.original_title, 9, MUTED, wraplength=width).pack(anchor="w")
        meta = "   ".join(str(x) for x in (movie.year, f"★ {movie.rating:.1f}" if movie.rating else "") if x)
        label(box, meta, 9, ACCENT).pack(anchor="w", pady=(2, 0))
        if movie.id in self.watch_ids:
            label(box, "В списке", 9, MUTED).pack(anchor="w")
        if reason:
            label(box, reason, 9, MUTED, wraplength=width).pack(anchor="w", pady=(4, 0))
        if selected:
            label(box, "✓ Выбран", 10, ACCENT, True).pack(anchor="w")
        for widget in (box, *box.winfo_children()):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda _, f=callback: f())
        art.configure(takefocus=True, highlightthickness=1, highlightcolor=ACCENT, highlightbackground=BG)
        art.bind("<Return>", lambda _: callback())
        art.bind("<space>", lambda _: callback())
        art.bind("<Enter>", lambda _: title.configure(fg=ACCENT), add="+")
        art.bind("<Leave>", lambda _: title.configure(fg=TEXT), add="+")
        return box

    def cards(self, parent, records, *, shelf=False, selector=None, selected=(), shelf_key=None):
        holder = frame(parent)
        holder.pack(fill="x")
        state = {"cols": 0, "width": 0, "page": 0}
        pager = frame(parent)
        if shelf:
            pager.pack(anchor="e", pady=(2, 0))
        def render(width):
            cols = max(2, min(8, width // 167))
            card_width = max(100, min(228, (width // cols - 13) // 8 * 8))
            if cols == state["cols"] and card_width == state["width"]:
                return
            state["width"] = card_width
            state["cols"] = cols
            offset = self.shelf_positions.get(shelf_key, 0) if shelf_key else 0
            state["page"] = min(offset // cols, max(0, (len(records)-1)//cols))
            draw()
        def draw():
            cols = state["cols"]
            for child in (*holder.winfo_children(), *pager.winfo_children()):
                child.destroy()
            start = state["page"] * cols if shelf else 0
            visible = records[start:start+cols] if shelf else records
            width = state["width"]
            for i, (movie, reason) in enumerate(visible):
                pick = (lambda m=movie: selector(m)) if selector else None
                box = self.card(holder, movie, width, reason, pick, movie.id in selected)
                box.grid(row=i//cols, column=i%cols, sticky="nw", padx=(0, 10), pady=(0, 14))
            if shelf and len(records) > cols:
                def move(delta):
                    state["page"] += delta
                    if shelf_key:
                        self.shelf_positions[shelf_key] = state["page"] * cols
                    draw()
                prev = button(pager, "‹", lambda: move(-1))
                prev.configure(state="normal" if start else "disabled")
                prev.pack(side="left")
                label(pager, f"{state['page'] + 1} / {(len(records)+cols-1)//cols}", 9, MUTED).pack(side="left", padx=9)
                nxt = button(pager, "›", lambda: move(1))
                nxt.configure(state="normal" if start+cols < len(records) else "disabled")
                nxt.pack(side="left")
        holder.bind("<Configure>", lambda e: render(e.width))
        render(max(300, self.canvas.winfo_width() - 60))

    def shelf(self, title, records, lead="", first=False):
        if not records:
            return
        if first:
            self.heading(title, lead)
        else:
            label(self.body, title, 20, bold=True).pack(anchor="w", pady=(18, 12))
        self.cards(self.body, records, shelf=True, shelf_key=(self.view_user, self.view, title, self.mood))

    def home(self):
        data = self.service.home()
        self.heading("Главная")
        if data["featured"]:
            hero = Hero(self.body, data["featured"], self.artwork, ASSETS,
                        lambda mid: self.open(self.movie, mid),
                        lambda index: setattr(self, "featured_index", index), self.featured_index)
            hero.pack(fill="x", pady=(13, 4))
        self.shelf("Топ по оценкам зрителей", [(m, "") for m in data["best"]])
        self.shelf("Недавно открытые", [(m, "") for m in data["recent"]])
        for genre, films in data["collections"].items():
            self.shelf(genre, [(m, "") for m in films])

    def catalog(self, *args):
        self.search_view.show(*args)

    def recommendations(self):
        data = self.service.recommendations(self.mood)
        self.heading("Рекомендации")
        controls = frame(self.body)
        controls.pack(anchor="w", fill="x", pady=(12, 6))
        def choose(mood):
            self.mood = mood
            self.open(self.recommendations, track=False)
            self.canvas.yview_moveto(0)
        choices = [("", "Все настроения"), *((m, m) for m in data["moods"] if m)]
        for i, (key, text) in enumerate(choices):
            b = button(controls, text, lambda value=key: choose(value), self.mood == key)
            b.grid(row=i//4, column=i%4, sticky="ew", padx=(0,5), pady=(0,5))
        if data["for_you"]:
            self.shelf("Для вас", data["for_you"])
        else:
            label(self.body, "Персональная подборка появится после выбора любимых фильмов или первой оценки.",
                  11, MUTED, wraplength=535).pack(anchor="w", pady=(10,5))
            self.shelf("Топ по Байесу", [(m, "") for m in data["best"]])
        for anchor, films in data["anchors"]:
            self.shelf(f"Потому что вам понравился «{anchor.title}»", [(m, "") for m in films])

    def library(self):
        self.heading("Моя коллекция")
        if not self.service.username:
            label(self.body, "Войдите, чтобы сохранять фильмы и вести свою коллекцию.",
                  11, MUTED).pack(anchor="w", pady=(10,14))
            def login():
                self.restore = (self.library, ())
                self.open(self.auth)
            button(self.body, "Войти в профиль", login, True).pack(anchor="w")
            return
        profile = self.service.profile()
        bar = frame(self.body)
        bar.pack(fill="x", pady=(12,16))
        def tab(key):
            self.collection_tab = key
            self.open(self.library, track=False)
            self.canvas.yview_moveto(0)
        for key, caption in (("watchlist","Посмотреть позже"),("favorites","Избранное")):
            button(bar, caption, lambda k=key:tab(k), self.collection_tab == key).pack(side="left", padx=(0,6))
        if self.collection_tab == "watchlist":
            button(self.body, "Что посмотреть?", self.extras.pick).pack(anchor="w", pady=(0,12))
        items = profile[self.collection_tab]
        if items:
            self.cards(self.body,[(m,"") for m in items])
        else:
            label(self.body, "Здесь появятся фильмы, сохранённые из каталога.", color=MUTED).pack(anchor="w")

    def mutate(self, callback, movie_id, *args):
        if not self.service.username:
            self.restore = (self.movie, (movie_id,))
            self.open(self.auth)
            return
        try:
            callback(movie_id, *args)
        except ValueError as exc:
            messagebox.showerror("CineAI", str(exc), parent=self.root)
            return
        self.update_movie_controls()

    def movie(self, movie_id):
        data = self.service.detail(movie_id)
        movie = data["movie"]
        self.service.record_view(movie_id)
        hero = frame(self.body)
        hero.pack(fill="x", pady=(10, 15))
        width = 182 if self.canvas.winfo_width() < 860 else 222
        self.poster(hero, movie, width).pack(side="left", anchor="n", padx=(0, 24))
        info = frame(hero)
        info.pack(side="left", fill="x", expand=True, anchor="n")
        wrap = max(270, self.canvas.winfo_width() - width - 115)
        label(info, movie.title, 24, bold=True, wraplength=wrap).pack(anchor="w")
        if movie.original_title and movie.original_title != movie.title:
            label(info, movie.original_title, 13, MUTED, wraplength=wrap).pack(anchor="w")
        meta = [movie.year, f"{movie.runtime} мин" if movie.runtime else "",
                (movie.genres or "").replace("|", ", ")]
        label(info, "   ·   ".join(str(v) for v in meta if v), 10, MUTED, wraplength=wrap).pack(anchor="w", pady=(8, 0))
        if movie.rating:
            label(info, f"★ {movie.rating:.1f}     {movie.votes:,} голосов".replace(",", " "), 11, ACCENT).pack(anchor="w", pady=(7, 12))
        actions = frame(info)
        actions.pack(anchor="w", pady=(2, 18))
        watch = button(actions, "", lambda: self.mutate(self.service.toggle_watch, movie_id), True)
        favorite = button(actions, "", lambda: self.mutate(self.service.toggle_favorite, movie_id))
        watch.pack(side="left",padx=(0,6))
        favorite.pack(side="left")
        button(info, "Сравнить", lambda: self.extras.mark(movie)).pack(anchor="w", pady=(0, 12))
        label(info, "Ваша оценка", 12, bold=True).pack(anchor="w")
        scores = frame(info)
        scores.pack(anchor="w", pady=(5, 10))
        buttons = {}
        for score in range(1, 11):
            b = button(scores, str(score), lambda n=score: self.mutate(self.service.rate, movie_id, n))
            b.configure(padx=5)
            b.pack(side="left", padx=(0, 2))
            buttons[score] = b
        def update_controls():
            self.watch_ids = self.service.watch_ids
            watch.configure(text="Убрать из списка" if movie_id in self.watch_ids else "Посмотреть позже")
            favorite.configure(text="Убрать из избранного" if movie_id in self.service.favorite_ids else "В избранное")
            value = self.service.user_ratings.get(movie_id)
            for score,b in buttons.items():
                b.configure(bg=ACCENT if score==value else SURFACE, fg=INK if score==value else TEXT)
        self.update_movie_controls = update_controls
        update_controls()
        show_details(self.body, movie, lambda person:self.open(self.catalog, person))
        if movie.backdrop_url:
            scenery_width = min(720, max(500, self.canvas.winfo_width()-90))
            scenery = tk.Canvas(self.body, width=scenery_width, height=scenery_width*9//16,
                                bg=SURFACE, bd=0, highlightthickness=0)
            scenery.create_text(16, 16, anchor="nw", text=movie.title, fill=MUTED, font=(FONT, 13))
            scenery.pack(anchor="w", pady=(18, 0))
            local = ASSETS / "backdrops" / f"{movie.id}.jpg"
            self.artwork.request(local if local.is_file() else movie.backdrop_url, scenery,
                                 (scenery_width, scenery_width*9//16))
        self.shelf("Похожие фильмы", [(m, "") for m in data["similar_movies"]])

    def auth(self, register=False):
        self.heading("Создать аккаунт" if register else "Вход в CineAI",
                     "Сохраняйте фильмы и получайте рекомендации по своим оценкам.")
        form = frame(self.body)
        form.pack(anchor="w", pady=10)
        label(form, "Имя пользователя").pack(anchor="w")
        name = entry(form)
        name.pack(ipady=6, pady=(4, 12))
        label(form, "Пароль").pack(anchor="w")
        password = entry(form, password=True)
        password.pack(ipady=6, pady=(4, 12))
        error = label(form, "", 10, ACCENT, wraplength=360)
        error.pack(anchor="w")
        def submit():
            try:
                callback = self.service.register if register else self.service.login
                callback(name.get().strip(), password.get())
            except ValueError as exc:
                error.configure(text=str(exc))
                return
            self.trail.clear()
            if self.service.needs_onboarding:
                self.open(self.onboarding, track=False)
            else:
                self.finish_auth()
        password.bind("<Return>", lambda _: submit())
        button(form, "Зарегистрироваться" if register else "Войти", submit, True).pack(fill="x", pady=6)
        button(form, "У меня есть аккаунт" if register else "Создать аккаунт",
               lambda: self.open(self.auth, not register, track=False)).pack(fill="x")
        name.focus_set()

    def finish_auth(self):
        action, args = self.restore or (self.home, ())
        self.restore = None
        self.trail.clear()
        self.open(action, *args, track=False)

    def onboarding(self):
        self.heading("Какие фильмы вам нравятся?", "Выберите от трёх до пяти фильмов для первой подборки.")
        picks = {}
        initial = self.service.onboarding_movies()
        query = tk.StringVar()
        controls = frame(self.body)
        controls.pack(fill="x", pady=8)
        label(controls, "Найти фильм").pack(side="left", padx=(0, 8))
        entry(controls, query, width=24).pack(side="left", ipady=4)
        def complete(skip=False):
            try:
                self.service.onboard([] if skip else list(picks))
            except ValueError as exc:
                messagebox.showerror("CineAI", str(exc), parent=self.root)
                return
            self.finish_auth()
        button(controls, "Пропустить", lambda: complete(True)).pack(side="right")
        done = button(controls, "Открыть подборку", complete, True)
        done.pack(side="right", padx=6)
        status = label(self.body, "", 10, ACCENT, wraplength=620)
        status.pack(anchor="w", pady=7)
        results = frame(self.body)
        results.pack(fill="x")
        def choose(movie):
            if movie.id in picks:
                del picks[movie.id]
            elif len(picks) < 5:
                picks[movie.id] = movie.title
            else:
                messagebox.showinfo("Любимые фильмы", "Выбрано пять фильмов. Снимите один выбор, чтобы добавить другой.")
                return
            refresh()
        def refresh():
            done.configure(state="normal" if len(picks) >= 3 else "disabled")
            status.configure(text=f"Выбрано {len(picks)} из 5" + ("   ·   " + ", ".join(picks.values()) if picks else ""))
            for child in results.winfo_children():
                child.destroy()
            films = self.service.search(query.get().strip()) if query.get().strip() else initial
            if films:
                self.cards(results, [(m, "") for m in films], selector=choose, selected=picks)
            else:
                label(results, "Фильм не найден. Попробуйте оригинальное название.", color=MUTED).pack(anchor="w")
        query.trace_add("write", lambda *_: self.later(refresh))
        refresh()

    def profile(self):
        if not self.service.username:
            self.open(self.auth, track=False)
            return
        data = self.service.profile()
        self.heading("Мой профиль", self.service.username)
        stats = data["stats"]
        genres = stats.get("genres") or []
        if not isinstance(genres, str):
            genres = ", ".join(map(str, genres))
        row = frame(self.body)
        row.pack(fill="x", pady=10)
        for caption, value in (("Просмотрено", stats["count"]), ("Средняя оценка", stats["average"] or "—"),
                               ("Любимые жанры", genres or "—")):
            cell = frame(row)
            cell.pack(side="left", padx=(0, 32), anchor="n")
            label(cell, caption, 10, MUTED).pack(anchor="w")
            label(cell, str(value), 14, bold=True, wraplength=240).pack(anchor="w")
        button(self.body, "Что посмотреть?", self.extras.pick).pack(anchor="w", pady=(6, 10))
        for title, key in (("Посмотреть позже", "watchlist"), ("Избранное", "favorites")):
            if data[key]:
                self.shelf(title, [(m, "") for m in data[key]])
            else:
                label(self.body, title, 18, bold=True).pack(anchor="w", pady=(18, 4))
                label(self.body, "Сохраняйте фильмы из каталога.", color=MUTED).pack(anchor="w")
        label(self.body, "История оценок", 18, bold=True).pack(anchor="w", pady=(18, 4))
        for movie, score in data["history"]:
            b = button(self.body, f"{score} / 10     {movie.title} ({movie.year})",
                       lambda m=movie: self.open(self.movie, m.id))
            b.configure(bg=BG, anchor="w", padx=0)
            b.pack(anchor="w")
        if not data["history"]:
            label(self.body, "Оцените просмотренный фильм в его карточке.", color=MUTED).pack(anchor="w")
        def sign_out():
            self.service.logout()
            self.restore = None
            self.trail.clear()
            self.open(self.home, track=False)
        button(self.body, "Выйти из аккаунта", sign_out).pack(anchor="w", pady=18)


def run_ui(service):
    root = tk.Tk()
    Desktop(root, service)
    root.mainloop()
