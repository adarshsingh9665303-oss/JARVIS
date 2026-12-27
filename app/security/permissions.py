"""Permission rules. Everything dangerous must pass through here."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

from app.utils.logger import audit


class PermissionDenied(Exception):
    pass


class PermissionManager:
    def __init__(self, allowed_dirs: Iterable[Path], approver: Callable[[str, str], bool] | None = None):
        self.allowed_dirs = tuple(Path(p).expanduser().resolve() for p in allowed_dirs)
        # Default approver says NO. The UI plugs in a real confirmation dialog later.
        self.approver = approver or (lambda action, detail: False)

    def is_path_allowed(self, path) -> bool:
        try:
            p = Path(path).expanduser().resolve()  # resolves ".." and symlinks
        except (OSError, RuntimeError):
            return False
        return any(p == d or d in p.parents for d in self.allowed_dirs)

    def require_path(self, path) -> Path:
        if not self.is_path_allowed(path):
            audit("path_denied", path=str(path))
            raise PermissionDenied(f"'{path}' is outside the folders JARVIS may access.")
        return Path(path).expanduser().resolve()

    def approve(self, action: str, detail: str) -> bool:
        """Ask the human. Used before delete / send email / payments."""
        ok = bool(self.approver(action, detail))
        audit("approval", action=action, detail=detail, approved=ok)
        return ok
