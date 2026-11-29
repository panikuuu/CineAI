"""Responsive native navigation rail with outlined icons and accessible buttons."""
import tkinter as tk
from cineai.legacy.desktop_splash import brand_image

PANEL = "#111213"
ACTIVE = "#303234"
MUTED = "#b0b1b0"
TEXT = "#f4f4f1"


def icon(parent, name, bg, color):
    c = tk.Canvas(parent, width=23, height=23, bg=bg, highlightthickness=0)
    def line(*coords):
        c.create_line(*coords, fill=color, width=1.7, capstyle="round", joinstyle="round")
    def box(*coords):
        c.create_rectangle(*coords, outline=color, width=1.5)
    def oval(*coords):
        c.create_oval(*coords, outline=color, width=1.5)
    if name == "brand":
        box(2,4,21,19)
        line(2,9,21,9)
        for x in (5,11,17):
            line(x,8,x+2,5)
    elif name == "toggle":
        box(3,4,20,19)
        line(9,5,9,18)
    elif name == "home":
        line(2,10,11,3,21,10)
        line(5,9,5,20,17,20,17,9)
    elif name == "catalog":
        oval(3,3,15,15)
        line(15,15,21,21)
    elif name == "recommendations":
        oval(3,3,20,20)
        line(15,7,13,13,7,16,10,10,15,7)
    elif name == "watch":
        line(5,3,18,3,18,20,11.5,16,5,20,5,3)
    elif name == "favorite":
        line(11.5,19,4,12,2.5,8,4,5,7,4,11.5,7,15,4,19,5,20.5,8,19,12,11.5,19)
    elif name == "compare":
        box(2,5,9,18)
        box(13,5,20,18)
    elif name == "user":
        oval(8,2,15,9)
        c.create_arc(3,12,20,25,start=0,extent=180,style="arc",outline=color,width=1.5)
    return c


class Sidebar(tk.Frame):
    def __init__(self, parent, desktop):
        super().__init__(parent, bg=PANEL, width=184)
        self.desktop = desktop
        self.manual = None
        self.expanded = True
        self.pack_propagate(False)
        self.tooltip = None
        self.timer = None
        self.state_key = None
        self.bind("<Destroy>", lambda _: self.hide_tip())

    def hide_tip(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        if self.tooltip:
            self.tooltip.destroy()
            self.tooltip = None

    def tooltip_for(self, widget, text):
        def schedule(_):
            self.hide_tip()
            def show():
                self.timer = None
                self.tooltip = win = tk.Toplevel(self)
                win.wm_overrideredirect(True)
                win.wm_geometry(f"+{widget.winfo_rootx()+widget.winfo_width()+8}+{widget.winfo_rooty()}")
                tk.Label(win, text=text, bg=ACTIVE, fg=TEXT, padx=7,pady=4,
                         font=("Segoe UI",10)).pack()
            self.timer = self.after(350, show)
        widget.bind("<Enter>", schedule, add="+")
        widget.bind("<Leave>", lambda _: self.hide_tip(), add="+")

    def toggle(self):
        self.manual = not self.expanded
        self.render()

    def responsive(self, width):
        expanded = self.manual if self.manual is not None else width >= 960
        if expanded != self.expanded:
            self.render()

    def render(self):
        self.hide_tip()
        width = self.master.winfo_width()
        self.expanded = self.manual if self.manual is not None else (width <= 1 or width >= 960)
        view = self.desktop.view[0] if self.desktop.view else None
        key = self.expanded, view, self.desktop.service.username
        if key == self.state_key:
            return
        self.state_key = key
        self.configure(width=182 if self.expanded else 56)
        for child in self.winfo_children():
            child.destroy()
        d = self.desktop
        top = tk.Frame(self, bg=PANEL)
        top.pack(fill="x", padx=9, pady=(16, 19))
        if self.expanded:
            tk.Label(top, image=brand_image(self.master), bg=PANEL).pack(side="left")
            tk.Label(top, text="CineAI", fg=TEXT, bg=PANEL, font=("Segoe UI",15,"bold")).pack(side="left", padx=4)
        collapse = icon(top,"toggle",PANEL,MUTED)
        collapse.configure(takefocus=True, cursor="hand2", highlightcolor=TEXT, highlightthickness=1, highlightbackground=PANEL)
        collapse.pack(side="right", padx=4)
        for event in ("<Button-1>", "<Return>", "<space>"):
            collapse.bind(event, lambda _: self.toggle())
        self.tooltip_for(collapse, "Свернуть панель" if self.expanded else "Развернуть панель")
        def section(text):
            if self.expanded:
                tk.Label(self, text=text, bg=PANEL, fg="#939595", anchor="w", font=("Segoe UI",9)).pack(fill="x", padx=17,pady=(15,5))
            else:
                tk.Frame(self,bg="#303234",height=1).pack(fill="x",padx=15,pady=9)
        def item(text, symbol, target, args=(), bottom=False):
            chosen = d.view == (target,args) or (not args and d.view and d.view[0] == target)
            bg = ACTIVE if chosen else PANEL
            color = TEXT if chosen else MUTED
            row = tk.Frame(self, bg=bg)
            row.pack(fill="x", padx=7,pady=1,side="bottom" if bottom else "top")
            def act():
                if symbol == "compare":
                    d.extras.compare()
                else:
                    d.open(target,*args)
            glyph = icon(row, symbol, bg,color)
            glyph.configure(cursor="hand2")
            glyph.pack(side="left", padx=(8,5),pady=7)
            glyph.bind("<Button-1>",lambda _:act())
            if self.expanded:
                b = tk.Button(row,text=text,fg=color,bg=bg,activebackground=ACTIVE,activeforeground=TEXT,
                              command=act,anchor="w",font=("Segoe UI",10),relief="flat",bd=0,padx=2,pady=6,cursor="hand2")
                b.pack(side="left",fill="x",expand=True)
            else:
                glyph.configure(takefocus=True)
                glyph.bind("<Return>",lambda _:act())
                glyph.bind("<space>",lambda _:act())
                self.tooltip_for(glyph,text)
        item("Главная","home",d.home)
        item("Поиск","catalog",d.catalog)
        item("Рекомендации","recommendations",d.recommendations)
        section("Библиотека")
        item("Моя коллекция","watch",d.library)
        item("Сравнение","compare",d.extras.compare)
        item("Мой профиль" if d.service.username else "Войти","user",
             d.profile if d.service.username else d.auth,bottom=True)
