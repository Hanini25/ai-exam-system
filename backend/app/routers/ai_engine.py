"""Choose the AI engine: Google Gemini (online), Ollama (free local model on this computer) or offline mock."""
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth.deps import STAFF, require_role
from ..config import ENV_FILE, settings
from ..database import get_db
from ..models import User
from ..odm import Session
from ..services import gemini_service as ai
from ..services.audit import log_action

router = APIRouter(prefix="/api/ai", tags=["AI engine"])


def _hosted() -> bool:
    """True on the online server (Render): no local Ollama there, and the engine is set in Render's settings."""
    return bool(os.getenv("RENDER") or os.getenv("FRONTEND_DIST"))


def _status() -> dict:
    return {"mode": settings.AI_MODE, "hosted": _hosted(), "gemini": {"configured": bool(settings.GEMINI_API_KEY),
                                                "model": settings.GEMINI_MODEL},
            "ollama": ai.ollama_status(), "ollama_fallback": settings.OLLAMA_FALLBACK,
            "embedding_model": ai.embedding_model_name()}


@router.get("/where")
def where(_: User = Depends(require_role(*STAFF, "student"))):
    """For the assistant's Gemini / Ollama switch: is Ollama reachable from here right now?"""
    if ai.is_hosted():
        r = ai.remote_ollama()
        return {"hosted": True, "ollama_online": bool(r), "ollama_model": (r or {}).get("model"),
                "gemini": bool(settings.GEMINI_API_KEY), "default": settings.AI_MODE}
    o = ai.ollama_status()
    return {"hosted": False, "ollama_online": o["model_ready"], "ollama_model": o["model"],
            "gemini": bool(settings.GEMINI_API_KEY), "default": settings.AI_MODE}


@router.get("/status")
def status(_: User = Depends(require_role(*STAFF, "student"))):
    return _status()


class EngineIn(BaseModel):
    mode: str
    ollama_model: str | None = None
    ollama_fallback: bool | None = None


def _write_env(values: dict[str, str]) -> None:
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    keys = set(values)
    out = [ln for ln in lines if ln.split("=", 1)[0].strip() not in keys]
    out += [f"{k}={v}" for k, v in values.items()]
    ENV_FILE.write_text("\n".join(out) + "\n")


@router.put("/engine")
def set_engine(data: EngineIn, request: Request, db: Session = Depends(get_db),
               admin: User = Depends(require_role("admin"))):
    mode = data.mode.lower()
    if mode not in ("gemini", "ollama", "mock"):
        raise HTTPException(422, "mode must be gemini, ollama or mock")
    if mode == "ollama" and _hosted():
        raise HTTPException(422, "Ollama runs only when the app runs on your own computer. The online site uses Gemini.")
    if mode == "gemini" and not settings.GEMINI_API_KEY:
        raise HTTPException(422, "Add GEMINI_API_KEY to backend/.env first.")
    if data.ollama_model:
        settings.OLLAMA_MODEL = data.ollama_model.strip()
    if mode == "ollama" and not ai.ollama_status()["model_ready"]:
        raise HTTPException(422, f"The local model '{settings.OLLAMA_MODEL}' is not ready. Open the Ollama app "
                                 f"and run: ollama pull {settings.OLLAMA_MODEL}")
    settings.AI_MODE = mode
    if data.ollama_fallback is not None:
        settings.OLLAMA_FALLBACK = data.ollama_fallback
    if not _hosted():  # online, the engine comes from Render's AI_MODE setting (a .env file would be lost)
        _write_env({"AI_MODE": mode, "OLLAMA_MODEL": settings.OLLAMA_MODEL,
                    "OLLAMA_FALLBACK": "true" if settings.OLLAMA_FALLBACK else "false"})
    log_action(db, admin.id, "set_ai_engine", "system", None, {"mode": mode, "model": settings.OLLAMA_MODEL},
               request)
    return _status()
