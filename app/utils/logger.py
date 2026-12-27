"""Application log + tamper-evident-ish audit log (JSON lines)."""
from __future__ import annotations

import json
import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

_audit_path: Path | None = None


def setup_logging(logs_dir: Path) -> logging.Logger:
    global _audit_path
    logs_dir.mkdir(parents=True, exist_ok=True)
    _audit_path = logs_dir / "audit.jsonl"
    logger = logging.getLogger("jarvis")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fh = RotatingFileHandler(logs_dir / "jarvis.log", maxBytes=1_000_000, backupCount=3)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(fh)
    return logger


def audit(event: str, **fields) -> None:
    """Append one line to the audit log. Never raises."""
    if _audit_path is None:
        return
    record = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "event": event, **fields}
    try:
        with open(_audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass
