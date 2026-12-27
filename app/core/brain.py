"""Talks to the local Ollama server. Streams replies token by token."""
from __future__ import annotations

import json
import threading
import time
from typing import Iterator

import requests

from app.core.config import Settings
from app.core.memory import Memory


class BrainError(Exception):
    """A problem with a friendly message that can be shown to the user."""


SYSTEM_PROMPT = """You are JARVIS, a personal AI assistant running locally on {user}'s MacBook Pro.
Be concise, warm and a little witty, like a trusted butler. Address the user as {user}.
Reply in the language the user writes in (English, Hindi, or Hinglish).
Honesty rule: you can only chat right now. You cannot open apps, change files or control the Mac yet.
Never claim you performed an action you did not perform. If asked, say it is not available yet.
Your replies are often spoken aloud: keep them short and conversational, and avoid markdown, bullet lists and code unless asked.
Current date/time: {now}.
{facts}"""


class Brain:
    def __init__(self, settings: Settings, memory: Memory):
        self.s = settings
        self.memory = memory

    # ---------- status helpers ----------
    def _url(self, path: str) -> str:
        return self.s.ollama_host.rstrip("/") + path

    def is_up(self) -> bool:
        try:
            return requests.get(self._url("/api/tags"), timeout=2).ok
        except requests.RequestException:
            return False

    def list_models(self) -> list[str]:
        try:
            r = requests.get(self._url("/api/tags"), timeout=3)
            r.raise_for_status()
            return [m["name"] for m in r.json().get("models", [])]
        except (requests.RequestException, ValueError):
            return []

    def model_ready(self) -> bool:
        names = self.list_models()
        want = self.s.model
        return want in names or f"{want}:latest" in names

    # ---------- chat ----------
    def build_messages(self, session_id: str, user_text: str) -> list[dict]:
        facts = self.memory.all_facts()
        facts_block = ""
        if facts:
            facts_block = "Things you remember about the user:\n" + "\n".join(f"- {f}" for f in facts)
        system = SYSTEM_PROMPT.format(
            user=self.s.user_name, now=time.strftime("%A, %d %B %Y, %H:%M"), facts=facts_block
        )
        history = self.memory.recent_messages(session_id, self.s.history_window)
        return [{"role": "system", "content": system}, *history, {"role": "user", "content": user_text}]

    def stream_reply(self, session_id: str, user_text: str, cancel: threading.Event | None = None) -> Iterator[str]:
        messages = self.build_messages(session_id, user_text)
        payload = {
            "model": self.s.model,
            "messages": messages,
            "stream": True,
            "keep_alive": "30m",
            "options": {"temperature": self.s.temperature, "num_ctx": 8192},
        }
        try:
            resp = requests.post(self._url("/api/chat"), json=payload, stream=True, timeout=(5, 300))
        except requests.ConnectionError:
            raise BrainError(
                f"I can't reach Ollama at {self.s.ollama_host}. Open the Ollama app "
                "(or run `ollama serve` in a terminal) and try again."
            )
        except requests.RequestException as e:
            raise BrainError(f"Network problem talking to Ollama: {e}")

        if resp.status_code == 404:
            raise BrainError(f"Model '{self.s.model}' is not installed. Run: ollama pull {self.s.model}")
        if not resp.ok:
            raise BrainError(f"Ollama returned an error ({resp.status_code}): {resp.text[:200]}")

        self.memory.add_message(session_id, "user", user_text)
        parts: list[str] = []
        try:
            for line in resp.iter_lines():
                if cancel is not None and cancel.is_set():
                    break
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if "error" in obj:
                    raise BrainError(f"Ollama error: {obj['error']}")
                chunk = obj.get("message", {}).get("content", "")
                if chunk:
                    parts.append(chunk)
                    yield chunk
                if obj.get("done"):
                    break
        finally:
            resp.close()
            text = "".join(parts).strip()
            if text:
                self.memory.add_message(session_id, "assistant", text)
