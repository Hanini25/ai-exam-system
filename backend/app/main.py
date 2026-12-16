"""FastAPI application entry point.

Run (from the backend folder):  uvicorn app.main:app --reload
API documentation:               http://localhost:8000/docs
"""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import models  # noqa: F401  (registers all MongoDB collections)
from .config import settings
from .routers import (academic, ai_engine, analytics, auth, chat, documents, notifications, paper_import, papers,
                      progress, questions, scripts, student, syllabus, system_db, tests, timetable, verify)
from .services.gemini_service import AIServiceError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="AI-Based Question Paper Generation and CO-PO Mapping System",
    description="P.T. Lee Chengalvaraya Naicker Polytechnic College - Department of Computer Engineering. "
                "AI only suggests; faculty review and approve every question, tag and mark.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AIServiceError)
async def ai_error_handler(_: Request, exc: AIServiceError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


for r in (auth, academic, syllabus, questions, papers, documents, tests, scripts, student, analytics, chat, verify,
          system_db, ai_engine, notifications, paper_import, timetable, progress):
    app.include_router(r.router)


@app.on_event("startup")
def prepare_database():
    """Creates the MongoDB indexes (unique rules) and id counters. Existing data is untouched.
    When AUTO_SEED=true and the database is empty, the demo data is loaded once."""
    from .database import SessionLocal, ensure_indexes, sync_counters
    from .models import User
    log = logging.getLogger("startup")
    try:
        ensure_indexes()
        sync_counters()
    except Exception as exc:  # noqa: BLE001  (show a clear hint instead of a crash loop)
        log.error("Cannot reach MongoDB at %s: %s. Start MongoDB (see README).", settings.MONGODB_URI, exc)
        return
    if settings.AUTO_SEED:
        db = SessionLocal()
        try:
            empty = db.query(User).count() == 0
        finally:
            db.close()
        if empty:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            import seed
            log.info("Empty database: loading demo data ...")
            seed.main(force=True)


def _tunnel_running() -> bool:
    """The link in tunnel.log only works while the cloudflared tunnel is still running."""
    import subprocess
    try:
        return subprocess.run(["pgrep", "-f", "cloudflared tunnel"], capture_output=True, timeout=3).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@app.get("/api/system/phone-link", tags=["System"])
def phone_link(request: Request, port: str = ""):
    """Wi-Fi address of this computer + QR code, so a phone on the same network can open the app."""
    import base64
    import io
    import socket
    from pathlib import Path

    import qrcode
    ip = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the Wi-Fi interface
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        pass
    def qr(text: str) -> str:
        buf = io.BytesIO()
        qrcode.make(text, box_size=8, border=2).save(buf)
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    # Internet link made by the Mac app (Cloudflare quick tunnel), if it is running
    public = None
    log_file = Path(__file__).resolve().parent.parent.parent / "tunnel.log"
    if log_file.exists() and _tunnel_running():
        import re
        found = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", log_file.read_text(errors="ignore"))
        public = found[-1] if found else None
    out = {"url": None, "qr": None, "public_url": public, "public_qr": qr(public) if public else None}
    if ip and not ip.startswith("127."):
        p = port if port.isdigit() else str(request.url.port or 80)
        out["url"] = f"http://{ip}:{p}"
        out["qr"] = qr(out["url"])
    return out


@app.get("/api/health", tags=["System"])
def health():
    from .odm import client
    from .services.cloud_db import describe
    try:
        client().admin.command("ping")
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    model = {"ollama": settings.OLLAMA_MODEL, "gemini": settings.GEMINI_MODEL}.get(settings.AI_MODE, "offline demo")
    out = {"status": "ok" if db_ok else "database_unreachable", "ai_mode": settings.AI_MODE, "model": model,
           "database": describe(settings.MONGODB_URI)["label"], "database_ok": db_ok}
    from .services import gemini_service as ai
    if ai.is_hosted():  # online server: can it reach Ollama on the user's Mac right now?
        out["mac_ollama_online"] = bool(ai.remote_ollama())
    return out


# ---------------------------------------------------------------- cloud mode: serve the React app
# When frontend/dist exists (built with `npm run build`), the same server shows the app, so the
# phone needs only ONE link. On the Mac (development) Vite serves the app instead.
if settings.FRONTEND_DIST.joinpath("index.html").exists():
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    _dist = settings.FRONTEND_DIST
    if (_dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest():
        """On a computer (not the online server) the phone icon gets its own name, so the two icons differ."""
        import json
        import os
        data = json.loads((_dist / "manifest.webmanifest").read_text())
        if not (os.getenv("RENDER") or os.getenv("FRONTEND_DIST")):
            data.update(name="AI Exam – My Mac (Ollama)", short_name="AI Exam Mac", id="/?app=mac")
        return JSONResponse(data, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        f = (_dist / full_path).resolve()
        if full_path and f.is_file() and _dist.resolve() in f.parents:
            return FileResponse(f)  # manifest, icons, demo sample sheet ...
        # no-cache: browsers / installed phone apps always check for a new version of the page
        return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})  # React Router handles the page
