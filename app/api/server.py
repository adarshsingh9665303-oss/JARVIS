"""Local-only HTTP API (127.0.0.1). Useful for future integrations."""
from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from app.automation.system import get_system_stats
from app.core.orchestrator import Orchestrator


class ChatIn(BaseModel):
    message: str


def create_app(orch: Orchestrator) -> FastAPI:
    app = FastAPI(title="JARVIS local API")

    @app.get("/health")
    def health():
        return {"ollama_up": orch.brain.is_up(), "model": orch.brain.s.model,
                "model_ready": orch.brain.model_ready()}

    @app.get("/system")
    def system():
        return get_system_stats()

    @app.post("/chat")
    def chat(body: ChatIn):
        from app.core.brain import BrainError
        try:
            return {"reply": "".join(orch.respond(body.message))}
        except BrainError as e:
            return {"error": str(e)}

    return app
