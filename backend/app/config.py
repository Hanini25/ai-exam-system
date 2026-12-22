"""Application configuration loaded from the .env file.

Every secret and environment-specific value lives in backend/.env
(copy .env.example to .env and fill in your own values).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
load_dotenv(BASE_DIR / ".env", override=True)  # .env always wins (also after an in-app restart)


def _mongo_uri() -> str:
    """MongoDB link from .env: local server (mongodb://127.0.0.1:27017) or MongoDB Atlas (mongodb+srv://...)."""
    return os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017").strip()


ENV_FILE = BASE_DIR / ".env"


class Settings:
    # Database: MongoDB (local server on this Mac, or MongoDB Atlas in the cloud)
    MONGODB_URI: str = _mongo_uri()
    MONGODB_DB: str = os.getenv("MONGODB_DB", "ai_exam_system").strip()

    # Security
    JWT_SECRET: str = os.getenv("JWT_SECRET", "change-this-secret-in-env")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

    # AI settings
    # AI_MODE = "ollama" uses a free local model on this computer (no internet, no limits).
    # AI_MODE = "gemini" uses the Google Gemini API (needs internet + key); falls back to Ollama if it is busy.
    # AI_MODE = "mock" uses built-in offline logic (useful when the internet is down during a demo).
    AI_MODE: str = os.getenv("AI_MODE", "gemini").lower()
    OLLAMA_URL: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2:3b").strip()
    OLLAMA_VISION_MODEL: str = os.getenv("OLLAMA_VISION_MODEL", "").strip()
    OLLAMA_EMBED_MODEL: str = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text").strip()
    OLLAMA_TIMEOUT_SECONDS: int = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "300"))
    # use the local Ollama model automatically when Gemini is busy / out of quota
    OLLAMA_FALLBACK: bool = os.getenv("OLLAMA_FALLBACK", "true").lower() in ("1", "true", "yes")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    # The AI assistant uses the fastest model (answers start in about 1 s); other features use GEMINI_MODEL.
    GEMINI_CHAT_MODEL: str = os.getenv("GEMINI_CHAT_MODEL", "gemini-3.1-flash-lite").strip()
    # Backup models tried automatically when the main one hits its free-tier limit or is busy
    GEMINI_FALLBACK_MODELS: list = [m.strip() for m in os.getenv(
        "GEMINI_FALLBACK_MODELS", "gemini-3.5-flash,gemini-3.1-flash-lite").split(",") if m.strip()]
    GEMINI_EMBED_MODEL: str = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
    GEMINI_TIMEOUT_SECONDS: int = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "60"))

    # Frontend URL (used for CORS and the QR verification link)
    # On Render the public link is given automatically in RENDER_EXTERNAL_URL
    FRONTEND_URL: str = (os.getenv("FRONTEND_URL") or os.getenv("RENDER_EXTERNAL_URL")
                         or "http://localhost:5173").rstrip("/")

    # File storage (kept OUTSIDE any public folder; files are served only through
    # authorised API endpoints)
    STORAGE_DIR: Path = BASE_DIR / "storage"
    UPLOAD_DIR: Path = STORAGE_DIR / "uploads"
    EXPORT_DIR: Path = STORAGE_DIR / "exports"
    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "10"))

    # Cloud mode: load the demo data automatically when the database is empty
    AUTO_SEED: bool = os.getenv("AUTO_SEED", "false").lower() in ("1", "true", "yes")
    # Built React app served by FastAPI itself in cloud mode (one link for app + API)
    FRONTEND_DIST: Path = Path(os.getenv("FRONTEND_DIST", str(BASE_DIR.parent / "frontend" / "dist")))


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
