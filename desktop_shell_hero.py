"""A keyboard-accessible native film carousel that blends original film stills."""
from pathlib import Path
from time import monotonic
import tkinter as tk

from PIL import Image, ImageOps, ImageTk


class Hero(tk.Canvas):
    def __init__(self, parent, films, artwork, assets: Path, open_movie, remember, index=0):
        super().__init__(parent, height=320, bg="#202224", bd=0, takefocus=True,
                         highlightthickness=1, highlightbackground="#393a3c",
                         highlightcolor="#e2c5a6")
        self.films, self.artwork, self.assets = films, artwork, assets
        self.open_movie, self.remember = open_movie, remember
        self.index = index % len(films)
        self.displayed_index = self.index
        self.visible = self.source = self.previous = None
        self.size = self.layout = self.image_item = None
        self.animation = self.resize_job = None
        self.bind("<Configure>", self.configure_image)
        self.bind("<Destroy>", self.cleanup)
        self.bind("<Left>", lambda _: self.move(-1))
        self.bind("<Right>", lambda _: self.move(1))
        self.bind("<Return>", lambda _: self.open_movie(self.films[self.displayed_index].id))
        self.bind("<Button-1>", self.choose)
        self.bind("<Enter>", lambda _: self.configure(cursor="hand2"))
        self.load()

    def cancel(self, name):
        timer = getattr(self, name)
        if timer is not None:
            self.after_cancel(timer)
            setattr(self, name, None)

    def cleanup(self, _):
        for name in ("animation", "resize_job"):
            self.cancel(name)

    def configure_image(self, event):
        size = event.width, event.height
        if self.size == size:
            return
        self.size = size
        self.cancel("resize_job")
        self.resize_job = self.after(55, self.redraw)

    def choose(self, event):
        self.focus_set()
        actions = self.gettags("current")
        if "prev" in actions:
            self.move(-1)
        elif "next" in actions:
            self.move(1)
        else:
            self.open_movie(self.films[self.displayed_index].id)

    def move(self, step):
        self.index = (self.index + step) % len(self.films)
        self.remember(self.index)
        self.load()
        return "break"

    def load(self):
        self.cancel("animation")
        movie = self.films[self.index]
        local = self.assets / "backdrops" / f"{movie.id}.jpg"
        self.artwork.request(local if local.exists() else movie.backdrop_url, self, (1100, 460))
        if self.visible is None:
            self.displayed_index = self.index
            self.redraw()

    def set_image(self, picture):
        self.displayed_index = self.index
        self.cancel("animation")
        self.source = picture
        target = self.prepare(picture)
        if self.visible is None or self.visible.size != target.size:
            self.visible = target
            self.paint()
            return
        self.previous = self.visible
        started = monotonic()
        def step():
            self.animation = None
            t = min(1., (monotonic() - started) / .18)
            blend = t * t * (3. - 2. * t)
            self.visible = Image.blend(self.previous, target, blend)
            self.paint()
            if t < 1.:
                self.animation = self.after(16, step)
            else:
                self.previous = None
        step()

    def prepare(self, source):
        width = max(2, self.winfo_width())
        height = max(2, self.winfo_height())
        image = ImageOps.fit(source, (width, height), method=Image.Resampling.BILINEAR)
        mask = Image.new("L", (width, 1))
        mask.putdata([int(210 * (1-x/width)**1.45 + 10) for x in range(width)])
        fade = Image.new("L", (1, height))
        fade.putdata([int(110 * (y/height)**2.4) for y in range(height)])
        image.paste((12, 13, 15), mask=mask.resize(image.size))
        image.paste((12, 13, 15), mask=fade.resize(image.size))
        return image

    def redraw(self):
        self.resize_job = None
        self.cancel("animation")
        if self.source is not None:
            self.visible = self.prepare(self.source)
        self.paint()

    def paint(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 20:
            return
        if self.visible is not None:
            self.photo = ImageTk.PhotoImage(self.visible, master=self)
            if self.image_item is None:
                self.image_item = self.create_image(0, 0, image=self.photo, anchor="nw")
                self.tag_lower(self.image_item)
            else:
                self.itemconfigure(self.image_item, image=self.photo)
        key = self.displayed_index, w, h
        if key == self.layout:
            return
        self.layout = key
        for item in self.find_all():
            if item != self.image_item:
                self.delete(item)
        movie = self.films[self.displayed_index]
        left = 22 if w < 650 else 34
        title_width = max(180, w - 2*left - 100)
        self.create_text(left, 24, text="Фильм дня", fill="#efe8df", anchor="nw",
                         font=("Segoe UI", 11, "bold"))
        metadata = [str(movie.year or ""), (movie.genres or "").split("|")[0],
                    f"{movie.runtime} мин" if movie.runtime else ""]
        self.create_text(left, h-69, text="   ·   ".join(x for x in metadata if x),
                         fill="#e4e3df", anchor="sw", font=("Segoe UI", 10))
        title = self.create_text(left, h-92, text=movie.title, fill="#faf9f7", anchor="sw",
                                 width=title_width, font=("Segoe UI", 23 if w < 650 else 31, "bold"))
        # Match the text size to the room on small windows and long localized titles.
        if self.bbox(title)[1] < 50:
            self.itemconfigure(title, font=("Segoe UI", 18, "bold"))
        self.create_polygon(left+9,h-52, left+131,h-52, left+140,h-52, left+140,h-43,
                            left+140,h-26, left+140,h-17, left+131,h-17, left+9,h-17,
                            left,h-17, left,h-26, left,h-43, left,h-52,
                            smooth=True, splinesteps=16, outline="", fill="#eeeae4")
        self.create_text(left+70, h-35, text="Открыть фильм", fill="#212223",
                         font=("Segoe UI", 10, "bold"))
        for i, (tag, char) in enumerate((("prev","‹"), ("next","›"))):
            cx = w-79+i*38
            self.create_oval(cx-16, h-50, cx+16, h-18, fill="#242526", outline="#77797a", tags=tag)
            self.create_text(cx, h-36, text=char, fill="white", font=("Segoe UI", 18), tags=tag)
