"""Native catalog search, keyboard suggestions and editable faceted filters."""
from __future__ import annotations

import tkinter as tk
import sys
from time import monotonic

BG = "#171819"
SURFACE = "#242526"
LINE = "#393a3c"
TEXT = "#f4f4f1"
MUTED = "#b0b1b0"
ACCENT = "#e2c5a6"
FONT = "Segoe UI"


def caption(parent, text, *, muted=False, bold=False, size=10):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=MUTED if muted else TEXT,
                    anchor="w", font=(FONT, size, "bold" if bold else "normal"))


def action(parent, text, callback, accent=False):
    return tk.Button(parent, text=text, command=callback, bg=ACCENT if accent else SURFACE,
                     fg=BG if accent else TEXT, activebackground=LINE, activeforeground=TEXT,
                     takefocus=True, cursor="hand2", relief="flat", bd=0, highlightthickness=1,
                     highlightbackground=LINE, highlightcolor=ACCENT, padx=12, pady=5, font=(FONT, 10))


def text_entry(parent, var, width):
    return tk.Entry(parent, textvariable=var, bg=SURFACE, fg=TEXT, width=width,
                    insertbackground=TEXT, relief="flat", highlightthickness=1,
                    highlightcolor=ACCENT, highlightbackground=LINE, font=(FONT, 12))


def rounded_shape(canvas, width, height, radius, outline):
    points = (radius, 1, width-radius, 1, width-1, 1, width-1, radius,
              width-1, height-radius, width-1, height-1, width-radius, height-1,
              radius, height-1, 1, height-1, 1, height-radius, 1, radius, 1, 1)
    return canvas.create_polygon(points, fill=SURFACE, outline=outline, smooth=True, splinesteps=14)


def clip_popup(canvas, width, height, radius):
    """Give the Windows child HWND a rounded region, including native hit testing."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    gdi, user = ctypes.windll.gdi32, ctypes.windll.user32
    gdi.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
    gdi.CreateRoundRectRgn.restype = wintypes.HANDLE
    user.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.BOOL]
    gdi.DeleteObject.argtypes = [wintypes.HANDLE]
    region = gdi.CreateRoundRectRgn(0, 0, width+1, height+1, radius*2, radius*2)
    if region and not user.SetWindowRgn(canvas.winfo_id(), region, True):
        gdi.DeleteObject(region)  # Windows owns the region only on success.


def search_field(parent, variable, clear):
    shell = tk.Canvas(parent, bg=BG, bd=0, highlightthickness=0, height=48, width=150)
    field = text_entry(shell, variable, 26)
    field.configure(highlightthickness=0)
    window = shell.create_window(44, 24, anchor="w", window=field)
    shell.create_oval(15, 16, 26, 27, outline=MUTED, width=2)
    shell.create_line(25, 26, 30, 31, fill=MUTED, width=2)
    key = shell.create_text(0, 24, text="Ctrl + K", fill=MUTED, anchor="e", font=(FONT, 9))
    clear_button = tk.Button(shell, text="Очистить", command=clear, bg=SURFACE, fg=MUTED,
                             relief="flat", bd=0, cursor="hand2", activebackground=LINE,
                             activeforeground=TEXT, font=(FONT, 9), takefocus=True)
    clear_item = shell.create_window(0, 24, window=clear_button, anchor="e")

    def adornment(*_):
        has_text = bool(variable.get())
        shell.itemconfigure(clear_item, state="normal" if has_text else "hidden")
        shell.itemconfigure(key, state="hidden" if has_text else "normal")

    def paint(*_):
        width, height, radius = shell.winfo_width(), shell.winfo_height(), 12
        shell.delete("outline")
        shape = rounded_shape(shell, width, height, radius, ACCENT if shell.focus_get() == field else LINE)
        shell.addtag_withtag("outline", shape)
        shell.tag_lower(shape)
        shell.itemconfigure(window, width=max(10, width - 130))
        shell.coords(key, width-15, height//2)
        shell.coords(clear_item, width-12, height//2)

    shell.bind("<Configure>", paint)
    shell.bind("<Button-1>", lambda _: field.focus_set())
    field.bind("<FocusIn>", paint)
    field.bind("<FocusOut>", paint)
    variable.trace_add("write", adornment)
    adornment()
    return shell, field


class SearchView:
    def __init__(self, desktop):
        self.app = desktop
        self.root = desktop.root
        self.query = self.draft = ""
        self.genres = ()
        self.year_from = self.year_to = self.rating = ""
        self.page = 1
        self.scroll = 0.0
        self.active = False
        self.panel = None
        self.panel_shell = None
        self.panel_type = None
        self.motion = None
        self.timer = None
        self.suggestions = []
        self.rows = []
        self.selected = -1
        self.root.bind("<Control-k>", self._shortcut, add="+")
        self.root.bind("<Button-1>", self._outside, add="+")
        self.root.bind("<Escape>", self._escape, add="+")
        self.root.bind("<Configure>", self._resized, add="+")
        self.root.bind("<MouseWheel>", lambda _: self._close(), add="+")

    def _shortcut(self, _event):
        if not self.active:
            self.app.open(self.app.catalog)
        self.focus()
        return "break"

    def focus(self):
        if self.active:
            self._close()
            self._stop_timer()
            self.app.canvas.yview_moveto(0)
            self.input.focus_set()
            self.input.selection_range(0, "end")

    def _close(self):
        if self.motion is not None:
            self.root.after_cancel(self.motion)
            self.motion = None
        if self.panel_shell is not None:
            self.panel_shell.destroy()
            self.panel_shell = None
        self.panel = self.panel_type = None
        self.rows = []
        self.suggestions = []
        self.selected = -1

    def _stop_timer(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def _escape(self, _event):
        if self.panel is not None:
            target = self.anchor
            self._close()
            if self.active:
                target.focus_set()
            return "break"

    def _outside(self, event):
        if self.panel is None:
            return
        widget = event.widget
        while widget is not None:
            if widget in (self.panel_shell, self.anchor):
                return
            widget = getattr(widget, "master", None)
        self._close()

    def _resized(self, event):
        if self.panel is not None and event.widget is self.root:
            self._close()

    def _popover(self, kind, anchor):
        self._close()
        self.anchor = anchor
        self.panel_type = kind
        self.panel_shell = tk.Canvas(self.root, bg=BG, bd=0, highlightthickness=0)
        self.panel = tk.Frame(self.panel_shell, bg=SURFACE)
        return self.panel

    def _position(self, width=None):
        panel, shell, anchor = self.panel, self.panel_shell, self.anchor
        panel.update_idletasks()
        width = max(32, min(width or panel.winfo_reqwidth()+28, self.root.winfo_width() - 16))
        height = panel.winfo_reqheight()+24
        shell.configure(width=width, height=height)
        rounded_shape(shell, width, height, 15, LINE)
        shell.create_window(14, 12, anchor="nw", window=panel, width=width-28)
        clip_popup(shell, width, height, 15)
        x = max(8, min(anchor.winfo_rootx() - self.root.winfo_rootx(),
                       self.root.winfo_width() - width - 8))
        y = anchor.winfo_rooty() - self.root.winfo_rooty() + anchor.winfo_height() + 3
        if y + height > self.root.winfo_height() - 4:
            y = max(4, min(y, self.root.winfo_height() - height - 4))
        began = monotonic()
        def settle():
            self.motion = None
            if self.panel is not panel:
                return
            progress = min(1.0, (monotonic() - began) / .12)
            shell.place(x=x, y=y-round(6 * (1-progress)**3), width=width, height=height)
            if progress < 1:
                self.motion = self.root.after(15, settle)
        settle()
        shell.tk.call("raise", shell._w)
        if self.panel_type != "suggest":
            first = panel.tk_focusNext()
            if first is not None and str(first).startswith(str(panel) + "."):
                first.focus_set()

    def _save(self):
        self.app.view = (self.app.catalog, (self.query, self.genres, self.year_from,
                                            self.rating, self.page, self.year_to, self.scroll, self.draft))

    def leave(self):
        if not self.active:
            return
        self.draft = self.query_var.get()
        self.scroll = self.app.canvas.yview()[0]
        self._save()
        self.active = False
        self._close()
        self._stop_timer()

    def show(self, *args):
        if args:
            query, genres, start, rating, page, end, scroll, draft = (
                list(args) + ["", (), "", "", 1, "", 0.0, None][len(args):])
            self.draft = query if draft is None else draft
            self.query = query
            self.genres = tuple([genres] if isinstance(genres, str) and genres else genres)
            self.year_from, self.year_to = str(start or ""), str(end or "")
            self.rating, self.page, self.scroll = str(rating or ""), page, float(scroll)
        self.active = True
        self.app.heading("Каталог фильмов")
        controls = tk.Frame(self.app.body, bg=BG)
        controls.pack(fill="x", pady=(10, 12))
        caption(controls, "Название, актёр или режиссёр", muted=True).pack(anchor="w")
        row = tk.Frame(controls, bg=BG)
        row.pack(fill="x", pady=(5, 0))
        self.query_var = tk.StringVar(self.root, self.draft)
        shell, self.input = search_field(row, self.query_var, self._clear_query)
        shell.pack(side="left", fill="x", expand=True)
        filters = tk.Frame(controls, bg=BG)
        filters.pack(fill="x", pady=(9, 0))
        self.filter_buttons = {}
        for kind, title in (("genres", "Жанр"), ("years", "Год"), ("rating", "Рейтинг")):
            control = action(filters, title, lambda k=kind: self._filters(k))
            control.pack(side="left", padx=(0, 6))
            self.filter_buttons[kind] = control
        self.summary = tk.Frame(controls, bg=BG)
        self.summary.pack(fill="x", pady=(8, 0))
        self.results = tk.Frame(self.app.body, bg=BG)
        self.results.pack(fill="x")
        self.input.bind("<Down>", lambda _: self._step(1))
        self.input.bind("<Up>", lambda _: self._step(-1))
        self.input.bind("<Return>", self._enter)
        self.input.bind("<Escape>", self._escape)
        self.input.bind("<Tab>", lambda _: self._close(), add="+")
        self.query_var.trace_add("write", self._typed)
        self._render()
        saved = self.scroll
        if saved:
            self.results.after_idle(lambda: self.app.canvas.yview_moveto(saved) if self.active else None)

    def _typed(self, *_):
        self.draft = self.query_var.get()
        self._save()
        self._close()
        self._stop_timer()
        def refresh():
            self.timer = None
            if self.active and self.draft.strip() and self.root.focus_get() == self.input:
                self._suggest()
        self.timer = self.root.after(150, refresh)

    def _find(self, query, page=1):
        return self.app.service.catalog(q=query.strip(), genre=self.genres, min_rating=self.rating,
                                        page=page, year_from=self.year_from, year_to=self.year_to)

    def _render(self):
        data = self._find(self.query, self.page)
        self.all_genres = data["genres"]
        self.page = data["page"]
        self._save()
        for widget in (*self.results.winfo_children(), *self.summary.winfo_children()):
            widget.destroy()
        count = len(self.genres) + bool(self.year_from or self.year_to) + bool(self.rating)
        genre_text = self.genres[0] if self.genres else ""
        if len(self.genres) > 1:
            genre_text += f" +{len(self.genres)-1}"
        years = f"{self.year_from or '…'}–{self.year_to or '…'}" if self.year_from or self.year_to else ""
        for key, title, value in (("genres", "Жанр", genre_text), ("years", "Год", years),
                                  ("rating", "Рейтинг", "от " + self.rating if self.rating else "")):
            self.filter_buttons[key].configure(text=f"{title} · {value}  ▾" if value else f"{title}  ▾")
        if count or self.query:
            action(self.summary, "Сбросить всё", self._reset).pack(side="right")
        phrase = f"Результаты для «{self.query}»   ·   " if self.query else ""
        caption(self.summary, phrase + f"Найдено: {data['total']:,}".replace(",", " "),
                muted=True).pack(side="left", fill="x", expand=True)
        if not data["movies"]:
            caption(self.results, "Фильмы не найдены", bold=True, size=16).pack(anchor="w", pady=(18, 3))
            caption(self.results, "Измените запрос или снимите часть фильтров.", muted=True).pack(anchor="w")
        else:
            self.app.cards(self.results, [(m, "") for m in data["movies"]])
        if data["pages"] > 1:
            pager = tk.Frame(self.results, bg=BG)
            pager.pack(pady=(10, 25))
            prev = action(pager, "‹  Назад", lambda: self._page(self.page - 1))
            prev.configure(state="normal" if self.page > 1 else "disabled")
            prev.pack(side="left")
            caption(pager, f"{self.page} из {data['pages']}", muted=True).pack(side="left", padx=12)
            nxt = action(pager, "Далее  ›", lambda: self._page(self.page + 1))
            nxt.configure(state="normal" if self.page < data["pages"] else "disabled")
            nxt.pack(side="left")
        return data

    def _page(self, page):
        anchor = self.anchor if self.panel_type and self.panel_type != "suggest" else None
        self._close()
        self.page, self.scroll = page, 0.0
        self._render()
        self.app.canvas.yview_moveto(0)
        if anchor is not None:
            anchor.focus_set()

    def _clear_query(self):
        self.query_var.set("")
        self._submit()

    def _reset(self):
        self.genres = ()
        self.year_from = self.year_to = self.rating = ""
        self.query = ""
        self.query_var.set("")
        self._stop_timer()
        self._page(1)
        self.input.focus_set()

    def _suggest(self):
        data = self._find(self.draft)
        panel = self._popover("suggest", self.input)
        self.suggestions = list(data["movies"][:4])
        for idx, movie in enumerate(self.suggestions):
            row = tk.Frame(panel, bg=SURFACE, cursor="hand2")
            row.pack(fill="x", pady=1)
            art = self.app.poster(row, movie, 30, 45)
            art.pack(side="left", padx=(3, 10), pady=2)
            info = tk.Frame(row, bg=SURFACE)
            info.pack(side="left", fill="x", expand=True)
            title = caption(info, movie.title, bold=True)
            title.pack(anchor="w")
            detail = caption(info, "  ·  ".join(filter(None, [str(movie.year or ""), movie.genres.split("|")[0]])),
                             muted=True, size=9)
            detail.pack(anchor="w")
            self.rows.append((row, info, title, detail))
            for widget in (row, art, info, title, detail):
                widget.bind("<Button-1>", lambda _, item=movie: self._choose(item))
                widget.bind("<Enter>", lambda _, index=idx: self._highlight(index), add="+")
        footer = caption(panel, f"Все результаты ({data['total']})   →", bold=True)
        footer.configure(cursor="hand2", padx=6, pady=7)
        footer.pack(fill="x")
        index = len(self.suggestions)
        footer.bind("<Enter>", lambda _: self._highlight(index))
        footer.bind("<Button-1>", lambda _: self._submit())
        self.rows.append((footer,))
        self._position(min(580, max(320, self.input.winfo_width())))

    def _highlight(self, index):
        self.selected = index
        for idx, widgets in enumerate(self.rows):
            for widget in widgets:
                widget.configure(bg=LINE if idx == index else SURFACE)

    def _step(self, direction):
        self._stop_timer()
        if self.panel_type != "suggest" and self.draft.strip():
            self._suggest()
        if self.rows:
            if self.selected >= 0:
                index = (self.selected + direction) % len(self.rows)
            else:
                index = 0 if direction > 0 else len(self.rows) - 1
            self._highlight(index)
        return "break"

    def _submit(self):
        self._stop_timer()
        self.query = self.draft.strip()
        self._page(1)
        self.input.focus_set()

    def _enter(self, _):
        self._stop_timer()
        if self.panel_type == "suggest" and 0 <= self.selected < len(self.suggestions):
            self._choose(self.suggestions[self.selected])
        else:
            self._submit()
        return "break"

    def _choose(self, movie):
        self._close()
        self.app.open(self.app.movie, movie.id)

    def _filters(self, kind):
        self._stop_timer()
        if self.panel_type == kind:
            self._close()
            return
        panel = self._popover(kind, self.filter_buttons[kind])
        if kind == "genres":
            self._genre_menu(panel)
        elif kind == "years":
            self._year_menu(panel)
        else:
            self._rating_menu(panel)
        self._position()

    def _genre_menu(self, panel):
        caption(panel, "Все выбранные жанры", bold=True).pack(anchor="w")
        grid = tk.Frame(panel, bg=SURFACE)
        grid.pack(fill="x", pady=5)
        choices = {}
        for i, genre in enumerate(self.all_genres):
            checked = tk.BooleanVar(panel, genre in self.genres)
            choices[genre] = checked
            tk.Checkbutton(grid, text=genre, variable=checked, bg=SURFACE, fg=TEXT, activeforeground=TEXT,
                           activebackground=LINE, selectcolor=LINE, anchor="w", cursor="hand2", bd=0,
                           font=(FONT, 9)).grid(row=i//3, column=i%3, sticky="w", padx=(0, 8))
        def set_genres(selection):
            self.genres = tuple(selection)
            self._page(1)
        bar = tk.Frame(panel, bg=SURFACE)
        bar.pack(fill="x")
        action(bar, "Любой жанр", lambda: set_genres(())).pack(side="left")
        action(bar, "Применить", lambda: set_genres(name for name, var in choices.items() if var.get()),
               accent=True).pack(side="right")

    def _year_menu(self, panel):
        caption(panel, "Год выхода", bold=True).pack(anchor="w")
        fields = tk.Frame(panel, bg=SURFACE)
        fields.pack(pady=6, anchor="w")
        start = tk.StringVar(panel, self.year_from)
        end = tk.StringVar(panel, self.year_to)
        for name, var in (("От", start), ("До", end)):
            cell = tk.Frame(fields, bg=SURFACE)
            cell.pack(side="left", padx=(0, 10))
            caption(cell, name, muted=True, size=9).pack(anchor="w")
            field = text_entry(cell, var, 8)
            field.pack(ipady=3)
            field.bind("<Return>", lambda _: apply())
        error = caption(panel, "", muted=True, size=9)
        error.pack(anchor="w")
        def set_years(low, high):
            self.year_from, self.year_to = low, high
            self._page(1)
        def apply():
            low, high = start.get().strip(), end.get().strip()
            if any(v and (len(v) != 4 or not v.isascii() or not v.isdigit()) for v in (low, high)):
                error.configure(text="Введите год четырьмя цифрами.")
            elif low and high and low > high:
                error.configure(text="Проверьте порядок годов.")
            else:
                set_years(low, high)
        bar = tk.Frame(panel, bg=SURFACE)
        bar.pack(fill="x")
        action(bar, "Любой год", lambda: set_years("", "")).pack(side="left", padx=(0, 6))
        action(bar, "Применить", apply, accent=True).pack(side="right")

    def _rating_menu(self, panel):
        caption(panel, "Оценка зрителей", bold=True).pack(anchor="w", pady=(0, 5))
        score = tk.StringVar(panel, self.rating)
        def set_rating(value):
            self.rating = value
            self._page(1)
        for value in ("", "6", "7", "8"):
            text = "Любой рейтинг" if not value else f"От {value} из 10"
            control = action(panel, text, lambda v=value: set_rating(v), accent=(self.rating == value))
            control.configure(anchor="w")
            control.pack(fill="x", pady=1)
        row = tk.Frame(panel, bg=SURFACE)
        row.pack(pady=(8, 0))
        caption(row, "От", muted=True).pack(side="left", padx=(0, 5))
        field = text_entry(row, score, 5)
        field.pack(side="left", ipady=3)
        error = caption(panel, "", muted=True, size=9)
        error.pack(anchor="w")
        def apply():
            value = score.get().strip().replace(",", ".")
            try:
                valid = not value or 0 <= float(value) <= 10
            except ValueError:
                valid = False
            if valid:
                set_rating(value)
            else:
                error.configure(text="Введите число от 0 до 10.")
        action(row, "Применить", apply).pack(side="left", padx=(7, 0))
        field.bind("<Return>", lambda _: apply())
