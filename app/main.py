"""Entry point.
  python -m app.main              -> desktop app
  python -m app.main --check      -> diagnostics (Python, Tk, Ollama, voice parts)
  python -m app.main --mic-test   -> shows live microphone level for 5 seconds
  python -m app.main --stt-test   -> speak a sentence; JARVIS transcribes it and says it back
  python -m app.main --api        -> local HTTP API only
"""
from __future__ import annotations

import argparse
import platform
import queue
import shutil
import subprocess
import sys
import time

from app.core.brain import Brain
from app.core.config import get_settings
from app.core.memory import Memory
from app.core.orchestrator import Orchestrator
from app.utils.logger import audit, setup_logging


def build():
    settings = get_settings()
    setup_logging(settings.logs_dir)
    memory = Memory(settings.db_path)
    brain = Brain(settings, memory)
    return settings, memory, brain, Orchestrator(brain, memory)


def build_voice(settings):
    """Voice objects are cheap to create; heavy libraries load only when used."""
    from app.voice.audio import MicStream
    from app.voice.listener import WhisperTranscriber
    from app.voice.service import VoiceService
    from app.voice.speech import Speaker
    from app.voice.wakeword import WakeWordDetector
    speaker = Speaker(settings.voice_en, settings.voice_hi, settings.speech_rate)
    service = VoiceService(MicStream(settings.mic_device), WakeWordDetector(settings.wake_threshold),
                           WhisperTranscriber(settings.stt_model, settings.stt_language), speaker=speaker)
    return service, speaker


def _ok(flag):
    return "OK " if flag else "MISSING"


def run_check() -> int:
    settings, _, brain, _ = build()
    print(f"Python        : {platform.python_version()}  (voice needs 3.12 or 3.13)")
    print(f"Architecture  : {platform.machine()}  (want 'arm64' on Apple Silicon)")
    try:
        import tkinter
        print(f"Tkinter       : OK (Tk {tkinter.TkVersion})")
    except ImportError:
        print("Tkinter       : MISSING -> run: brew install python-tk@3.12")
    up = brain.is_up()
    print(f"Ollama        : {'running' if up else 'NOT running (open the Ollama app)'}")
    if up:
        print(f"Model {settings.model:<12}: {'installed' if brain.model_ready() else 'MISSING -> ollama pull ' + settings.model}")
    print("--- voice ---")
    for mod, label in (("sounddevice", "sounddevice (mic)"), ("faster_whisper", "faster-whisper (STT)"),
                       ("openwakeword", "openwakeword (wake)"), ("numpy", "numpy")):
        try:
            __import__(mod)
            print(f"{label:<22}: OK")
        except Exception as e:
            print(f"{label:<22}: MISSING ({type(e).__name__}) -> bash scripts/setup.sh")
    print(f"say command    : {_ok(shutil.which('say'))}")
    if shutil.which("say"):
        voices = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
        for v in (settings.voice_en, settings.voice_hi):
            print(f"  voice {v:<8}: {'installed' if v in voices else 'not installed (will use system default)'}")
    try:
        from app.voice.audio import MicStream
        print(f"Default mic    : {MicStream.default_input_name()}")
    except Exception:
        pass
    return 0


def run_mic_test() -> int:
    settings = get_settings()
    from app.voice.audio import MicStream
    import numpy as np
    print("Input devices:")
    for i, name in MicStream.list_inputs():
        print(f"  [{i}] {name}")
    print(f"Using: {settings.mic_device if settings.mic_device is not None else MicStream.default_input_name()}")
    mic = MicStream(settings.mic_device)
    mic.start()
    print("\nSpeak now for 5 seconds. The bar should move when you talk:\n")
    peak, end = 0.0, time.time() + 5
    while time.time() < end:
        f = mic.read(0.3)
        if f is None:
            continue
        rms = float(np.sqrt(np.mean(f.astype(np.float32) ** 2)))
        peak = max(peak, rms)
        print(f"\r{'#' * int(min(rms / 100, 50)):<50} {rms:6.0f}", end="", flush=True)
    mic.stop()
    print(f"\n\nPeak level: {peak:.0f}")
    if peak == 0:
        print("PROBLEM: pure silence. macOS is blocking the microphone.\n"
              "  1. System Settings -> Privacy & Security -> Microphone\n"
              "  2. Turn ON the app you run this from (Terminal, iTerm or Visual Studio Code)\n"
              "  3. Fully quit that app (Cmd+Q), reopen it, and run this test again.\n"
              "  No entry in the list? Run: tccutil reset Microphone   then run this test again.")
        return 1
    if peak < 300:
        print("Very quiet. Check the input volume (System Settings -> Sound -> Input) or pick another device with JARVIS_MIC_DEVICE.")
    else:
        print("Microphone works.")
    return 0


def run_stt_test() -> int:
    settings = get_settings()
    service, speaker = build_voice(settings)
    events: queue.Queue = queue.Queue()
    service.on_event = lambda k, p=None: events.put((k, p))
    print(f"Loading speech model '{settings.stt_model}' (first run downloads it)...")
    service.transcriber.preload()
    print("Speak after you see RECORDING. Pause when you are done.")
    service.push_to_talk()
    end = time.time() + 40
    while time.time() < end:
        try:
            kind, payload = events.get(timeout=0.5)
        except queue.Empty:
            continue
        if kind == "state":
            print(f"[{payload.upper()}]")
        elif kind in ("warning", "error", "info"):
            print(f"{kind.upper()}: {payload}")
            if kind == "error":
                return 1
        elif kind == "transcript":
            text, lang = payload
            print(f"\nI heard ({lang}): {text}")
            speaker.speak(f"You said: {text}")
            while speaker.is_speaking():
                time.sleep(0.2)
            return 0
    print("Timed out.")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mic-test", action="store_true")
    ap.add_argument("--stt-test", action="store_true")
    ap.add_argument("--api", action="store_true")
    args = ap.parse_args()
    if args.check:
        return run_check()
    if args.mic_test:
        return run_mic_test()
    if args.stt_test:
        return run_stt_test()
    settings, memory, brain, orch = build()
    audit("startup", model=settings.model)
    if args.api:
        import uvicorn
        from app.api.server import create_app
        uvicorn.run(create_app(orch), host="127.0.0.1", port=8765)
        return 0
    import tkinter as tk
    from app.ui.dashboard import Dashboard
    try:
        voice, speaker = build_voice(settings)
    except Exception:
        voice, speaker = None, None
    root = tk.Tk()
    Dashboard(root, orch, voice, speaker, settings.speak_replies)
    root.mainloop()
    audit("shutdown")
    memory.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
