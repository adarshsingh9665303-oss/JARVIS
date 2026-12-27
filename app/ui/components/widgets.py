"""Small reusable widgets. Built from Canvas/Label because native buttons
ignore custom colours on macOS Tk."""
from __future__ import annotations

import tkinter as tk

from app.ui import theme


class Bar(tk.Canvas):
    """Horizontal usage bar with a label, e.g. CPU 34%."""

    def __init__(self, master, title: str, width=230):
        super().__init__(master, width=width, height=34, bg=theme.PANEL, highlightthickness=0)
        self.title, self.w = title, width
        self.set(0, "")

    def set(self, percent: float, extra: str = ""):
        self.delete("all")
        color = theme.CYAN if percent < 70 else theme.AMBER if percent < 90 else theme.RED
        self.create_text(0, 8, anchor="w", text=self.title, fill=theme.MUTED, font=theme.FONT_SMALL)
        self.create_text(self.w, 8, anchor="e", text=f"{percent:.0f}% {extra}", fill=theme.TEXT, font=theme.FONT_SMALL)
        self.create_rectangle(0, 22, self.w, 28, fill="#0f1c36", outline="")
        self.create_rectangle(0, 22, self.w * min(percent, 100) / 100, 28, fill=color, outline="")


class FlatButton(tk.Label):
    def __init__(self, master, text, command, fg=theme.BG, bg=theme.CYAN):
        super().__init__(master, text=text, bg=bg, fg=fg, font=theme.FONT_TITLE, padx=16, pady=8, cursor="hand2")
        self._cmd, self._bg = command, bg
        self.bind("<Button-1>", lambda e: self._cmd())

    def set_style(self, text=None, fg=None, bg=None):
        if text is not None:
            self.configure(text=text)
        if fg is not None:
            self.configure(fg=fg)
        if bg is not None:
            self.configure(bg=bg)


class Visualizer(tk.Canvas):
    """Animated circular AI orb. State: idle / thinking / error."""

    def __init__(self, master, size=240):
        super().__init__(master, width=size, height=size, bg=theme.PANEL, highlightthickness=0)
        self.size, self.angle, self.tick, self.state = size, 0.0, 0, "idle"
        self.level = 0.0       # microphone loudness 0..1 (voice activity)
        self._smooth = 0.0
        self._animate()

    def set_state(self, state: str):
        self.state = state

    def _animate(self):
        import math
        c = self.size / 2
        speed = {"idle": 1.2, "thinking": 6.0, "error": 0.4, "listening": 3.0, "speaking": 2.5}.get(self.state, 1.2)
        color = {"idle": theme.CYAN, "thinking": theme.BLUE, "error": theme.RED,
                 "listening": theme.GREEN, "speaking": theme.BLUE}.get(self.state, theme.CYAN)
        self._smooth += (self.level - self._smooth) * 0.35
        self.level *= 0.85
        self.angle = (self.angle + speed) % 360
        self.tick += 1
        pulse = 1 + 0.06 * math.sin(self.tick / (4 if self.state == "thinking" else 12)) + 0.45 * self._smooth
        self.delete("all")
        for r, w, a_off, ext in ((100, 2, 1.0, 70), (82, 3, -1.6, 110), (64, 2, 2.2, 60)):
            box = (c - r, c - r, c + r, c + r)
            self.create_oval(*box, outline="#10294d", width=1)
            for k in range(3):
                self.create_arc(*box, start=self.angle * a_off + k * 120, extent=ext, style="arc", outline=color, width=w)
        core = 34 * pulse
        self.create_oval(c - core, c - core, c + core, c + core, fill="#0b2a52", outline=color, width=2)
        self.create_text(c, c, text="J", fill=color, font=("Helvetica Neue", 30, "bold"))
        self.after(33, self._animate)
