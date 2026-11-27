"""Fetch original artwork off the UI thread and deliver it on Tk's event loop."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from queue import Empty, Queue
import os
import tkinter as tk
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageOps, ImageTk


def corner_images(parent):
    """Reuse four tiny Tk images for all posters on the same display."""
    root = parent.winfo_toplevel()
    color = parent.cget("background")
    caches = root.__dict__.setdefault("_cineai_corners", {})
    if color not in caches:
        radius = 7
        overlay = Image.new("RGBA", (56, 56), color)
        ImageDraw.Draw(overlay).ellipse((0, 0, 55, 55), fill=(0, 0, 0, 0))
        overlay = overlay.resize((14, 14), Image.Resampling.LANCZOS)
        caches[color] = tuple(
            ImageTk.PhotoImage(overlay.crop((x, y, x + radius, y + radius)), master=root)
            for x, y in ((0, 0), (7, 0), (0, 7), (7, 7))
        )
    return caches[color]


class PosterCanvas(tk.Canvas):
    """The poster changes inside a fixed-size tile, preserving scroll geometry."""

    def __init__(self, parent, **options):
        super().__init__(parent, **options)
        self.fade_timer = None
        width, height = int(self.cget("width")), int(self.cget("height"))
        self.image_item = self.create_image(0, 0, anchor="nw")
        positions = ((0, 0), (width-7, 0), (0, height-7), (width-7, height-7))
        for point, corner in zip(positions, corner_images(parent)):
            self.create_image(*point, image=corner, anchor="nw", tags="corners")
        self.bind("<Destroy>", self.dispose)

    def dispose(self, _):
        if self.fade_timer is not None:
            self.after_cancel(self.fade_timer)

    def set_image(self, image, intermediate=None):
        if self.fade_timer is not None:
            self.after_cancel(self.fade_timer)
            self.fade_timer = None
        self.tag_raise(self.image_item)
        self.tag_raise("corners")
        self.photo = ImageTk.PhotoImage(image, master=self)
        if intermediate is None:
            self.itemconfigure(self.image_item, image=self.photo)
            return
        self.preview = ImageTk.PhotoImage(intermediate, master=self)
        self.itemconfigure(self.image_item, image=self.preview)
        self.fade_timer = self.after(45, self.finish_reveal)

    def finish_reveal(self):
        self.fade_timer = None
        self.itemconfigure(self.image_item, image=self.photo)
        self.preview = None


class Artwork:
    def __init__(self, window):
        self.window = window
        self.pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="cine-art")
        self.local_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cine-local")
        self.scrolling = lambda: False
        self.queue = Queue()
        self.jobs = {}
        self.inflight = set()
        self.ready = OrderedDict()
        self.ready_bytes = 0
        self.seen = set()
        self.failed = {}
        self.closed = False
        default = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CineAI"
        self.cache = Path(os.environ.get("CINEAI_HOME", default)) / "artwork"
        self.tick = window.after(100, self.update)

    def request(self, url, canvas, size):
        if url:
            self.jobs[canvas] = (url, tuple(size), canvas.cget("background"))

    def load(self, key):
        url, size, background = key
        picture = None
        try:
            asset_key = str(url) if isinstance(url, str) else "bundled:" + url.parent.name + "/" + url.name
            digest = sha256(asset_key.encode()).hexdigest()
            file = self.cache / f"{digest}-{size[0]}x{size[1]}.jpg"
            if file.is_file():
                with Image.open(file) as source:
                    picture = source.convert("RGB")
            else:
                if urlsplit(str(url)).scheme in ("http", "https"):
                    request = Request(str(url), headers={"User-Agent": "CineAI/1.0"})
                    with urlopen(request, timeout=6) as response:
                        data = response.read(12_000_001)
                    if len(data) > 12_000_000:
                        return
                    stream = BytesIO(data)
                else:
                    stream = Path(url)
                with Image.open(stream) as source:
                    picture = ImageOps.fit(source.convert("RGB"), size, method=Image.Resampling.LANCZOS)
                try:
                    self.cache.mkdir(parents=True, exist_ok=True)
                    from tempfile import NamedTemporaryFile
                    with NamedTemporaryFile(dir=self.cache, delete=False) as tmp:
                        picture.save(tmp, format="JPEG", quality=88)
                    os.replace(tmp.name, file)
                except OSError:
                    pass
        except (ValueError, OSError, Image.DecompressionBombError):
            picture = None
        finally:
            if picture is not None and size[0] <= 260:
                shade = Image.new("RGB", size, background)
                self.queue.put((key, (picture, Image.blend(shade, picture, .72))))
            else:
                self.queue.put((key, None if picture is None else (picture, None)))

    def _remember(self, key, picture):
        self.ready[key] = picture
        self.ready_bytes += sum(im.width * im.height * 3 for im in picture if im is not None)
        while self.ready_bytes > 48 * 1024 * 1024 and len(self.ready) > 1:
            _, oldest = self.ready.popitem(last=False)
            self.ready_bytes -= sum(im.width * im.height * 3 for im in oldest if im is not None)

    def update(self):
        if self.closed:
            return
        while True:
            try:
                key, picture = self.queue.get_nowait()
            except Empty:
                break
            self.inflight.discard(key)
            if picture is None:
                self.failed[key] = monotonic() + 30
            else:
                self._remember(key, picture)
        now = monotonic()
        deadline = now + .003
        moving = self.scrolling()
        near = []
        for canvas, key in list(self.jobs.items()):
            if not canvas.winfo_exists():
                self.jobs.pop(canvas)
                continue
            if not canvas.winfo_ismapped():
                continue
            window = canvas.winfo_toplevel()
            top, y = window.winfo_rooty(), canvas.winfo_rooty()
            bottom = top + window.winfo_height()
            distance = max(0, top - y - key[1][1], y - bottom)
            if distance <= 480:
                near.append((distance, canvas, key))
        for distance, canvas, key in sorted(near, key=lambda job: job[0]):
            cached = self.ready.get(key)
            if cached is not None:
                if distance > 110:
                    continue
                picture, preview = cached
                self.jobs.pop(canvas)
                self.ready.move_to_end(key)
                if isinstance(canvas, PosterCanvas):
                    canvas.set_image(picture, preview if not moving and key not in self.seen else None)
                elif hasattr(canvas, "set_image"):
                    canvas.set_image(picture)
                else:
                    canvas.photo = ImageTk.PhotoImage(picture, master=canvas)
                    canvas.delete("artwork")
                    canvas.create_image(0, 0, image=canvas.photo, anchor="nw", tags="artwork")
                self.seen.add(key)
                if monotonic() >= deadline:
                    break
            elif self.failed.get(key, 0) <= now and key not in self.inflight:
                local = isinstance(key[0], Path)
                busy = sum(isinstance(item[0], Path) == local for item in self.inflight)
                if busy < (2 if local else 6):
                    self.inflight.add(key)
                    (self.local_pool if local else self.pool).submit(self.load, key)
        self.tick = self.window.after(16 if self.jobs else 65, self.update)

    def close(self):
        self.closed = True
        self.window.after_cancel(self.tick)
        self.jobs.clear()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.local_pool.shutdown(wait=False, cancel_futures=True)
