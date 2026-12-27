"""Main JARVIS window (Tkinter). All slow work happens in background threads;
threads talk to the UI only through a queue (Tk is not thread-safe)."""
from __future__ import annotations

import queue
import threading
import time
import tkinter as tk

from app.automation.system import get_system_stats
from app.core.brain import BrainError
from app.core.orchestrator import Orchestrator
from app.ui import theme
from app.ui.components.widgets import Bar, FlatButton, Visualizer
from app.voice.textutils import SentenceSplitter

MIC_LABELS = {
    "off": ("OFF", theme.MUTED),
    "idle": ("ready", theme.MUTED),
    "wake": ('LISTENING for "Hey JARVIS"', theme.GREEN),
    "recording": ("RECORDING you...", theme.CYAN),
    "transcribing": ("transcribing...", theme.AMBER),
    "muted": ("MUTED", theme.RED),
}


class Dashboard:
    def __init__(self, root: tk.Tk, orch: Orchestrator, voice=None, speaker=None, speak_replies=True):
        self.root, self.orch, self.voice, self.speaker = root, orch, voice, speaker
        self.speak_replies = speak_replies
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.cancel = threading.Event()
        self.splitter = SentenceSplitter()
        self._speak_this_turn = False
        self._voice_state = "off"
        self._err_until = 0.0
        self._first_chunk = True
        self._started = time.time()
        root.title("J.A.R.V.I.S.")
        root.geometry("1280x800")
        root.minsize(1000, 650)
        root.configure(bg=theme.BG)
        self._build()
        if self.voice is not None:
            self.voice.on_event = lambda kind, payload=None: self.q.put(("voice", (kind, payload)))
            if self.speaker is not None and not self.speaker.available():
                self._say_system("Note: the macOS 'say' command was not found, so I can't speak aloud.")
        self._say_system(f"Good day, {orch.brain.s.user_name}. Type /help for commands.")
        self._poll_queue()
        self._poll_stats()
        self._poll_ollama()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- layout ----------
    def _panel(self, parent, title):
        f = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.PANEL_EDGE, highlightthickness=1)
        tk.Label(f, text=title.upper(), bg=theme.PANEL, fg=theme.CYAN, font=theme.FONT_TITLE).pack(anchor="w", padx=12, pady=(10, 4))
        return f

    def _build(self):
        main = tk.Frame(self.root, bg=theme.BG)
        main.pack(fill="both", expand=True, padx=14, pady=14)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        left = self._panel(main, "Core")
        left.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        self.viz = Visualizer(left)
        self.viz.pack(padx=12, pady=6)
        self.lbl_model = self._status_row(left, "MODEL", self.orch.brain.s.model, theme.TEXT)
        self.lbl_ollama = self._status_row(left, "OLLAMA", "checking...", theme.AMBER)
        self.lbl_mic = self._status_row(left, "MICROPHONE", "OFF", theme.MUTED)
        self.lbl_state = self._status_row(left, "STATE", "idle", theme.GREEN)

        tk.Label(left, text="VOICE", bg=theme.PANEL, fg=theme.CYAN, font=theme.FONT_TITLE).pack(anchor="w", padx=12, pady=(12, 2))
        self.btn_talk = FlatButton(left, "TALK (click, then speak)", self.talk)
        self.btn_talk.pack(fill="x", padx=12, pady=3)
        self.btn_wake = FlatButton(left, "WAKE WORD: OFF", self.toggle_wake, fg=theme.TEXT, bg=theme.PANEL_EDGE)
        self.btn_wake.pack(fill="x", padx=12, pady=3)
        self.btn_mute = FlatButton(left, "MUTE MIC", self.toggle_mute, fg=theme.TEXT, bg=theme.PANEL_EDGE)
        self.btn_mute.pack(fill="x", padx=12, pady=3)
        self.btn_reply = FlatButton(left, "", self.toggle_replies, fg=theme.TEXT, bg=theme.PANEL_EDGE)
        self.btn_reply.pack(fill="x", padx=12, pady=(3, 12))
        self._refresh_reply_btn()
        if self.voice is None:
            for b in (self.btn_talk, self.btn_wake, self.btn_mute):
                b.set_style(bg=theme.PANEL_EDGE, fg=theme.MUTED)
            self.lbl_mic.configure(text="not installed", fg=theme.RED)

        center = self._panel(main, "Conversation")
        center.grid(row=0, column=1, sticky="nsew")
        self.chat = tk.Text(center, bg=theme.BG, fg=theme.TEXT, font=theme.FONT, wrap="word", bd=0,
                            highlightthickness=0, padx=12, pady=8, insertbackground=theme.CYAN, state="disabled")
        self.chat.pack(fill="both", expand=True, padx=8)
        for tag, color in (("user", theme.CYAN), ("jarvis", theme.TEXT), ("system", theme.MUTED), ("error", theme.RED), ("warn", theme.AMBER)):
            self.chat.tag_configure(tag, foreground=color)
        row = tk.Frame(center, bg=theme.PANEL)
        row.pack(fill="x", padx=8, pady=8)
        self.entry = tk.Entry(row, bg="#0f1c36", fg=theme.TEXT, insertbackground=theme.CYAN, font=theme.FONT,
                              bd=0, highlightthickness=1, highlightbackground=theme.PANEL_EDGE, highlightcolor=theme.CYAN)
        self.entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.bind("<Escape>", lambda e: self.stop())
        FlatButton(row, "SEND", self.send).pack(side="left", padx=(0, 6))
        FlatButton(row, "STOP", self.stop, fg=theme.TEXT, bg=theme.PANEL_EDGE).pack(side="left")
        self.entry.focus_set()

        right = tk.Frame(main, bg=theme.BG)
        right.grid(row=0, column=2, sticky="ns", padx=(12, 0))
        sysp = self._panel(right, "System")
        sysp.pack(fill="x")
        self.bar_cpu, self.bar_ram = Bar(sysp, "CPU"), Bar(sysp, "RAM")
        self.bar_disk, self.bar_bat = Bar(sysp, "DISK"), Bar(sysp, "BATTERY")
        for b in (self.bar_cpu, self.bar_ram, self.bar_disk, self.bar_bat):
            b.pack(padx=12, pady=3)
        tk.Frame(sysp, height=8, bg=theme.PANEL).pack()
        taskp = self._panel(right, "Task log")
        taskp.pack(fill="both", expand=True, pady=(12, 0))
        self.tasks = tk.Text(taskp, width=30, height=12, bg=theme.BG, fg=theme.MUTED, font=("Menlo", 10), bd=0,
                             highlightthickness=0, wrap="word", state="disabled")
        self.tasks.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _status_row(self, parent, label, value, color):
        f = tk.Frame(parent, bg=theme.PANEL)
        f.pack(fill="x", padx=12, pady=2)
        tk.Label(f, text=label, bg=theme.PANEL, fg=theme.MUTED, font=theme.FONT_SMALL, width=11, anchor="w").pack(side="left")
        lbl = tk.Label(f, text=value, bg=theme.PANEL, fg=color, font=theme.FONT_SMALL, anchor="w")
        lbl.pack(side="left")
        return lbl

    # ---------- helpers ----------
    def _append(self, widget, text, tag=None):
        widget.configure(state="normal")
        widget.insert("end", text, tag)
        widget.see("end")
        widget.configure(state="disabled")

    def _say_system(self, text, tag="system"):
        self._append(self.chat, text + "\n\n", tag)

    def _log_task(self, text):
        self._append(self.tasks, f"{time.strftime('%H:%M:%S')}  {text}\n")

    def _refresh_viz(self):
        """Pick the orb/state label from what is actually happening right now."""
        if time.time() < self._err_until:
            state, label, color = "error", "error", theme.RED
        elif self._voice_state == "recording":
            state, label, color = "listening", "listening", theme.GREEN
        elif self.busy:
            state, label, color = "thinking", "thinking", theme.AMBER
        elif self.speaker is not None and self.speaker.is_speaking():
            state, label, color = "speaking", "speaking", theme.BLUE
        else:
            state, label, color = "idle", "idle", theme.GREEN
        self.viz.set_state(state)
        self.lbl_state.configure(text=label, fg=color)

    def _refresh_reply_btn(self):
        self.btn_reply.set_style(text=f"VOICE REPLIES: {'ON' if self.speak_replies else 'OFF'}")

    # ---------- voice controls ----------
    def _need_voice(self) -> bool:
        if self.voice is None:
            self._say_system("Voice is not installed. Run: bash scripts/setup.sh (needs Python 3.12).", "error")
            return False
        return True

    def talk(self):
        if self._need_voice():
            if self.speaker:
                self.speaker.stop()
            self.voice.push_to_talk()

    def toggle_wake(self):
        if not self._need_voice():
            return
        if self.voice.wake_enabled:
            self.voice.stop_wake()
        else:
            self.voice.start_wake()
        self._refresh_voice_buttons()

    def toggle_mute(self):
        if self._need_voice():
            self.voice.set_muted(not self.voice.muted)
            self._refresh_voice_buttons()

    def toggle_replies(self):
        self.speak_replies = not self.speak_replies
        if not self.speak_replies and self.speaker:
            self.speaker.stop()
        self._refresh_reply_btn()

    def _refresh_voice_buttons(self):
        if self.voice is None:
            return
        on = self.voice.wake_enabled
        self.btn_wake.set_style(text=f"WAKE WORD: {'ON' if on else 'OFF'}", bg=theme.GREEN if on else theme.PANEL_EDGE,
                                fg=theme.BG if on else theme.TEXT)
        muted = self.voice.muted
        self.btn_mute.set_style(text="UNMUTE MIC" if muted else "MUTE MIC", bg=theme.RED if muted else theme.PANEL_EDGE)

    def _on_voice_event(self, kind, payload):
        if kind == "state":
            self._voice_state = payload
            text, color = MIC_LABELS.get(payload, (payload, theme.TEXT))
            self.lbl_mic.configure(text=text, fg=color)
            self._refresh_voice_buttons()
            self._log_task(f"Mic: {text}")
        elif kind == "level":
            self.viz.level = min(payload / 4000.0, 1.0)
        elif kind == "wake":
            self._log_task("Wake word heard")
        elif kind == "transcript":
            text, lang = payload
            self._log_task(f"Heard ({lang}): {text[:30]}")
            self.send(text, spoken=True)
        elif kind == "info":
            self._log_task(payload)
        elif kind == "warning":
            self._say_system(payload, "warn")
        elif kind == "error":
            self._say_system(payload, "error")
            self._log_task("Voice error")

    # ---------- chat flow ----------
    def send(self, text=None, spoken=False):
        from_entry = text is None
        text = (self.entry.get() if from_entry else text).strip()
        if not text:
            return
        if self.busy:
            if spoken:
                self._log_task("Ignored voice input: still answering")
            return
        if from_entry:
            self.entry.delete(0, "end")
        self._append(self.chat, f"You{' (voice)' if spoken else ''} › {text}\n", "user")
        self.busy = True
        self.cancel.clear()
        self.splitter = SentenceSplitter()
        self._speak_this_turn = self.speak_replies and not text.startswith("/") and self.speaker is not None
        if self.speaker:
            self.speaker.stop()
        self._log_task(f"Sent: {text[:40]}")
        self._started = time.time()
        self._first_chunk = True
        threading.Thread(target=self._worker, args=(text,), daemon=True).start()

    def stop(self):
        if self.speaker:
            self.speaker.stop()
        if self.busy:
            self.cancel.set()
            self._log_task("Stop requested")

    def _worker(self, text):
        try:
            for chunk in self.orch.respond(text, self.cancel):
                self.q.put(("chunk", chunk))
            self.q.put(("done", None))
        except BrainError as e:
            self.q.put(("error", str(e)))
        except Exception as e:
            self.q.put(("error", f"Unexpected error: {e}"))

    def _speak_sentences(self, sentences):
        if self._speak_this_turn and not self.cancel.is_set():
            for s in sentences:
                self.speaker.speak(s)

    def _poll_queue(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "chunk":
                    if self._first_chunk:
                        self._append(self.chat, "JARVIS › ", "jarvis")
                        self._first_chunk = False
                    self._append(self.chat, data, "jarvis")
                    self._speak_sentences(self.splitter.feed(data))
                elif kind == "done":
                    if not self._first_chunk:
                        self._append(self.chat, "\n\n")
                    self._speak_sentences(self.splitter.flush())
                    self._finish(f"Reply finished in {time.time() - self._started:.1f}s")
                elif kind == "error":
                    self._append(self.chat, f"JARVIS › {data}\n\n", "error")
                    self._finish("Failed - see chat", error=True)
                elif kind == "voice":
                    self._on_voice_event(*data)
                elif kind == "ollama":
                    up, ready = data
                    if not up:
                        self.lbl_ollama.configure(text="not running", fg=theme.RED)
                    elif not ready:
                        self.lbl_ollama.configure(text="model missing", fg=theme.AMBER)
                    else:
                        self.lbl_ollama.configure(text="online", fg=theme.GREEN)
        except queue.Empty:
            pass
        self._refresh_viz()
        self.root.after(40, self._poll_queue)

    def _finish(self, note, error=False):
        self.busy = False
        self._log_task(note)
        if error:
            self._err_until = time.time() + 2.5

    # ---------- background polling ----------
    def _poll_stats(self):
        s = get_system_stats()
        self.bar_cpu.set(s["cpu_percent"])
        self.bar_ram.set(s["ram_percent"], f"({s['ram_used_gb']}/{s['ram_total_gb']} GB)")
        self.bar_disk.set(s["disk_percent"])
        if s["battery"]:
            self.bar_bat.set(s["battery"]["percent"], "charging" if s["battery"]["plugged"] else "")
        else:
            self.bar_bat.set(0, "n/a")
        self.root.after(2000, self._poll_stats)

    def _poll_ollama(self):
        def check():
            up = self.orch.brain.is_up()
            self.q.put(("ollama", (up, up and self.orch.brain.model_ready())))
        threading.Thread(target=check, daemon=True).start()
        self.root.after(8000, self._poll_ollama)

    def _on_close(self):
        if self.speaker:
            self.speaker.stop()
        if self.voice:
            self.voice.shutdown()
        self.root.destroy()
