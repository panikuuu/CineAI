"""Lay out the actual synopsis, credits and catalog keywords without inferred plot."""
import tkinter as tk


def parts(raw):
    return list(dict.fromkeys(value.strip() for value in (raw or "").split("|") if value.strip()))


def local_name(credit):
    return credit.split(" (", 1)[0]


def metadata_summary(movie):
    facts = []
    if movie.year:
        facts.append(f"Год выхода — {movie.year}.")
    genres = parts(movie.genres)
    if genres:
        facts.append(f"Жанры — {', '.join(genres).lower()}.")
    directors = [local_name(name) for name in parts(movie.director)]
    if directors:
        facts.append(f"Режиссура — {', '.join(directors)}.")
    cast = [local_name(name) for name in parts(movie.cast)[:3]]
    if cast:
        facts.append(f"В главных ролях — {', '.join(cast)}.")
    return " ".join(facts) or "Сведения о фильме пока недоступны."


def show_details(parent, movie, find_person):
    bg = parent["bg"]
    fg, muted = "#f4f4f1", "#b0b1b0"
    tk.Frame(parent, height=1, bg="#393a3c").pack(fill="x",pady=(12,18))
    layout = tk.Frame(parent,bg=bg)
    layout.pack(fill="x")
    story = tk.Frame(layout,bg=bg)
    credits = tk.Frame(layout,bg=bg)
    has_plot = bool((movie.overview or "").strip())
    tk.Label(story,text="Сюжет" if has_plot else "О фильме",font=("Segoe UI",18,"bold"),
             fg=fg,bg=bg,anchor="w").pack(anchor="w")
    summary = movie.overview.strip() if has_plot else metadata_summary(movie)
    synopsis = tk.Label(story,text=summary,fg=fg,bg=bg,justify="left",anchor="w",
                        font=("Segoe UI",11), wraplength=460)
    synopsis.pack(anchor="w",pady=(5,6))
    terms = parts(movie.tags)
    if terms:
        tk.Label(story,text="Темы фильма",font=("Segoe UI",10,"bold"),fg=muted,bg=bg).pack(anchor="w",pady=(9,3))
        keywords = tk.Label(story,text="  ·  ".join(terms[:8]),font=("Segoe UI",10),fg=muted,
                            bg=bg,anchor="w",justify="left",wraplength=460)
        keywords.pack(anchor="w")
    for heading,names in (("Режиссура",parts(movie.director)),("В ролях",parts(movie.cast))):
        if names:
            tk.Label(credits,text=heading,font=("Segoe UI",10,"bold"),fg=muted,bg=bg).pack(anchor="w",pady=(0,4))
            for name in names:
                display = local_name(name)
                link = tk.Button(credits,text=display,command=lambda q=display:find_person(q),
                                 anchor="w",relief="flat",bd=0,fg=fg,activeforeground="#e2c5a6",
                                 bg=bg,activebackground=bg,font=("Segoe UI",10),padx=0,pady=0,cursor="hand2")
                link.pack(anchor="w")
            tk.Frame(credits,height=9,bg=bg).pack()
    size = [None]
    def place(event):
        w = event.width
        if w == size[0] or w < 60:
            return
        size[0] = w
        wide = w >= 750
        layout.columnconfigure(0,weight=1)
        story.grid(row=0,column=0,sticky="nw",padx=(0,20) if wide else 0)
        credits.grid(row=0 if wide else 1,column=1 if wide else 0,sticky="nw",pady=0 if wide else (17,0))
        line = min(760,max(180,w-(max(190,credits.winfo_reqwidth())+28 if wide else 8)))
        synopsis.configure(wraplength=line)
        if terms:
            keywords.configure(wraplength=line)
    layout.bind("<Configure>",place)
