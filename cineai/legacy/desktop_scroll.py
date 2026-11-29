"""Pixel-based wheel motion with a single animation timer for the content viewport."""
from math import exp
from time import monotonic


class SmoothScroll:
    def __init__(self, canvas, body):
        self.canvas = canvas
        self.body = body
        self.timer = None
        self.target = None
        self.previous = 0.

    def cancel(self):
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
        self.timer = self.target = None

    def wheel(self, event):
        if not event.delta or event.widget.winfo_toplevel() != self.canvas.winfo_toplevel():
            return
        height = self.body.winfo_height()
        maximum = max(0, height - self.canvas.winfo_height())
        if maximum == 0:
            return
        position = self.canvas.yview()[0] * height
        target = position if self.target is None else self.target
        self.target = max(0., min(maximum, target - event.delta * .76))
        if self.timer is None:
            self.previous = monotonic() - .016
            self._step()
        return "break"

    def _step(self):
        self.timer = None
        height = max(1, self.body.winfo_height())
        now = monotonic()
        position = self.canvas.yview()[0] * height
        distance = self.target - position
        if abs(distance) < 2:
            self.canvas.yview_moveto(self.target / height)
            self.target = None
            return
        fraction = 1 - exp(-min(.12, now - self.previous) / .048)
        self.previous = now
        self.canvas.yview_moveto((position + fraction * distance) / height)
        self.timer = self.canvas.after(12, self._step)
