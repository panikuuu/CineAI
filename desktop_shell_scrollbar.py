"""Slim native canvas scrollbar. Mouse, touchpad and keyboard remain independent."""
import tkinter as tk


class Scrollbar(tk.Canvas):
    def __init__(self, parent, command):
        super().__init__(parent, width=13, bg=parent["bg"], highlightthickness=0,
                         bd=0, takefocus=True)
        self.command = command
        self.first, self.last = 0., 1.
        self.drag = None
        self.hover = False
        self.thumb = self.create_line(7,3,7,6,fill="#57595b",width=5,capstyle="round")
        self.bind("<Configure>", lambda _:self.draw())
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.move)
        self.bind("<ButtonRelease-1>", self.release)
        for event, active in (("<Enter>",True),("<Leave>",False),("<FocusIn>",True),("<FocusOut>",False)):
            self.bind(event, lambda _, a=active:self.highlight(a))
        for key, direction, unit in (("Up",-1,"units"),("Down",1,"units"),("Prior",-1,"pages"),("Next",1,"pages")):
            self.bind("<"+key+">",lambda _, d=direction,u=unit:self.command("scroll",d,u))
        self.bind("<Home>", lambda _:self.command("moveto",0))
        self.bind("<End>", lambda _:self.command("moveto",1))

    def set(self, first, last):
        fractions = float(first), float(last)
        if fractions != (self.first,self.last):
            self.first,self.last = fractions
            self.draw()

    def bounds(self):
        track = max(1,self.winfo_height()-8)
        fraction = min(1.,max(0.,self.last-self.first))
        size = min(track,max(30,round(track*fraction)))
        travel = track-size
        y = 4+(self.first*travel/(1-fraction) if fraction < 1 else 0)
        return y, size, travel, fraction

    def draw(self):
        y,size,_,fraction = self.bounds()
        self.itemconfigure(self.thumb,state="hidden" if fraction>=.9999 else "normal")
        self.coords(self.thumb,6,y+3,6,max(y+3,y+size-3))

    def highlight(self, value):
        self.hover = value
        on = value or self.drag is not None
        self.itemconfigure(self.thumb,fill="#a1a3a3" if on else "#57595b", width=7 if on else 5)

    def press(self, event):
        self.focus_set()
        y,size,travel,_ = self.bounds()
        if not travel:
            return
        if y <= event.y <= y+size:
            self.drag = event.y-y
        else:
            self.command("scroll", -1 if event.y<y else 1, "pages")

    def move(self, event):
        _,_,travel,fraction = self.bounds()
        if self.drag is not None and travel:
            proportion = min(1.,max(0.,(event.y-self.drag-4)/travel))
            self.command("moveto",proportion*(1-fraction))

    def release(self, _):
        self.drag = None
        self.highlight(self.hover)
