"""Show the native launch window before importing the database or ML stack."""
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import monotonic
import tkinter as tk


ASSETS = Path(__file__).resolve().parent / "assets"


def brand_image(root, factor=16):
    """Cache logo sizes per Tcl interpreter, including the launch-to-desktop handoff."""
    if not hasattr(root, "_cineai_logos"):
        root._cineai_logos = {1: tk.PhotoImage(master=root, file=ASSETS / "cineai-logo.png")}
    cache = root._cineai_logos
    if factor not in cache:
        cache[factor] = cache[1].subsample(factor)
    return cache[factor]


def launch(prepare, desktop_factory):
    """Run prepare(progress) on a worker and construct desktop_factory(root, result) on Tk."""
    root = tk.Tk()
    root.withdraw()
    root.title("CineAI")
    root.configure(bg="#171819")
    cover = tk.Toplevel(root)
    cover.withdraw()
    cover.overrideredirect(True)
    width, height = 420, 270
    screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
    cover.geometry(f"{width}x{height}+{max(0,(screen_w-width)//2)}+{max(0,(screen_h-height)//2)}")
    if root.tk.call("tk", "windowingsystem") == "win32":
        root.iconbitmap(default=str(ASSETS / "cineai.ico"))
    splash = tk.Frame(cover, bg="#171819", highlightthickness=1, highlightbackground="#444545")
    splash.pack(fill="both", expand=True)
    tk.Label(splash, image=brand_image(root, 6), bg="#171819").pack(pady=(32, 6))
    tk.Label(splash, text="CineAI", bg="#171819", fg="#f4f4f1",
             font=("Segoe UI", 24, "bold")).pack()
    status = tk.Label(splash, text="Открываем каталог", bg="#171819", fg="#b0b1b0",
                      font=("Segoe UI", 10))
    status.pack(pady=(9, 12))
    track = tk.Canvas(splash, width=240, height=4, bg="#343537", bd=0, highlightthickness=0)
    track.pack()
    thumb = track.create_rectangle(0,0,50,4,fill="#e2c5a6",outline="")
    events = Queue()
    failure = []
    started = monotonic()
    fraction = None

    def progress(message, fraction=None):
        events.put(("status", (message, fraction)))

    def worker():
        try:
            events.put(("ready", prepare(progress)))
        except Exception as error:
            events.put(("error", error))

    def update():
        nonlocal fraction
        while True:
            try:
                kind, payload = events.get_nowait()
            except Empty:
                break
            if kind == "status":
                message, fraction = payload
                status.configure(text=message)
            elif kind == "error":
                failure.append(payload)
                root.destroy()
                return
            else:
                status.configure(text="Открываем главную")
                track.coords(thumb, 0,0,240,4)
                cover.update_idletasks()
                w, h = min(1180, screen_w-32), min(800, screen_h-76)
                root.geometry(f"{w}x{h}+{max(0,(screen_w-w)//2)}+{max(0,(screen_h-h)//2-15)}")
                try:
                    desktop_factory(root, payload)
                except Exception as error:
                    failure.append(error)
                    root.destroy()
                    return
                # A host can close itself during setup (for example after a batch action).
                if root.tk.call("info", "commands", "."):
                    root.deiconify()
                    root.update_idletasks()
                    cover.destroy()
                return
        if fraction is None:
            phase = ((monotonic() - started) * .8) % 2
            x = round(190 * (1 - abs(phase - 1)))
            track.coords(thumb, x,0,x+50,4)
        else:
            track.coords(thumb, 0,0,240*min(1,max(0,float(fraction))),4)
        root.after(32, update)

    cover.bind("<Escape>", lambda _: root.destroy())
    cover.protocol("WM_DELETE_WINDOW", root.destroy)
    cover.deiconify()
    root.update_idletasks()
    try:
        import pyi_splash
    except ImportError:
        pass
    else:
        pyi_splash.close()
    root.after(0, lambda: Thread(target=worker, name="cineai-startup", daemon=True).start())
    root.after(15, update)
    root.mainloop()
    if failure:
        raise failure[0]
