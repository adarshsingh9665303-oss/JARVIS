"""Decides what to do with a user message: slash command or normal chat."""
from __future__ import annotations

import threading
from typing import Iterator

from app.core.brain import Brain
from app.core.memory import Memory

HELP = (
    "Commands:\n"
    "  /remember <text>  - save something for me to remember long-term\n"
    "  /facts            - show what I remember\n"
    "  /forget           - erase all remembered facts\n"
    "  /clear            - clear this conversation\n"
    "  /help             - show this help"
)


class Orchestrator:
    def __init__(self, brain: Brain, memory: Memory):
        self.brain = brain
        self.memory = memory
        self.session_id = memory.new_session()

    def respond(self, text: str, cancel: threading.Event | None = None) -> Iterator[str]:
        text = text.strip()
        if text.startswith("/"):
            yield self._command(text)
            return
        yield from self.brain.stream_reply(self.session_id, text, cancel)

    def _command(self, text: str) -> str:
        cmd, _, arg = text.partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if cmd == "/help":
            return HELP
        if cmd == "/remember":
            if not arg:
                return "Usage: /remember <something to remember>"
            return "Noted, I'll remember that." if self.memory.add_fact(arg) else "I already know that."
        if cmd == "/facts":
            facts = self.memory.all_facts()
            return "\n".join(f"- {f}" for f in facts) if facts else "I don't have any saved facts yet."
        if cmd == "/forget":
            self.memory.forget_all_facts()
            return "All remembered facts erased."
        if cmd == "/clear":
            self.memory.clear_session(self.session_id)
            return "Conversation cleared."
        return f"Unknown command {cmd}. Type /help."
