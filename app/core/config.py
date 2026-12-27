"""Settings loaded from environment variables / .env file."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def load_env_file(path: Path) -> None:
    """Tiny .env reader (no extra dependency). Real env vars win over the file."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    ollama_host: str
    model: str
    temperature: float
    user_name: str
    data_dir: Path
    logs_dir: Path
    db_path: Path
    allowed_dirs: tuple
    history_window: int = 20  # how many past messages are sent to the model
    # --- voice (Phase 2) ---
    stt_model: str = "small"        # tiny / base / small / medium (bigger = more accurate, slower)
    stt_language: str = "auto"      # auto / en / hi
    wake_threshold: float = 0.5     # lower = easier to trigger, higher = fewer false triggers
    voice_en: str = "Daniel"
    voice_hi: str = "Lekha"
    speech_rate: int = 180
    speak_replies: bool = True
    mic_device: int | None = None   # None = system default microphone


def get_settings(env_path: Path | None = None) -> Settings:
    load_env_file(env_path or BASE_DIR / ".env")
    allowed_raw = os.environ.get(
        "JARVIS_ALLOWED_DIRS", "~/Documents,~/Desktop,~/Downloads,~/JARVIS_Workspace"
    )
    allowed = tuple(
        Path(p.strip()).expanduser().resolve() for p in allowed_raw.split(",") if p.strip()
    )
    data_dir = BASE_DIR / "data"
    return Settings(
        ollama_host=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"),
        model=os.environ.get("JARVIS_MODEL", "llama3.1:8b"),
        temperature=float(os.environ.get("JARVIS_TEMPERATURE", "0.6")),
        user_name=os.environ.get("JARVIS_USER_NAME", "Boss"),
        data_dir=data_dir,
        logs_dir=BASE_DIR / "logs",
        db_path=data_dir / "jarvis.db",
        allowed_dirs=allowed,
        stt_model=os.environ.get("JARVIS_STT_MODEL", "small"),
        stt_language=os.environ.get("JARVIS_STT_LANG", "auto"),
        wake_threshold=float(os.environ.get("JARVIS_WAKE_THRESHOLD", "0.5")),
        voice_en=os.environ.get("JARVIS_VOICE_EN", "Daniel"),
        voice_hi=os.environ.get("JARVIS_VOICE_HI", "Lekha"),
        speech_rate=int(os.environ.get("JARVIS_SPEECH_RATE", "180")),
        speak_replies=os.environ.get("JARVIS_SPEAK_REPLIES", "1") not in ("0", "false", "no"),
        mic_device=int(os.environ["JARVIS_MIC_DEVICE"]) if os.environ.get("JARVIS_MIC_DEVICE", "").strip() else None,
    )
