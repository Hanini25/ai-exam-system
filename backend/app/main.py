"""FastAPI application entry point.

Run (from the backend folder):  uvicorn app.main:app --reload
API documentation:               http://localhost:8000/docs
"""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import models  # noqa: F401  (registers all tables)
from .config import settings
from .routers import (academic, analytics, auth, chat, documents, papers, questions, scripts, student, syllabus,
                      system_db, tests, verify)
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
          system_db):
    app.include_router(r.router)


@app.on_event("startup")
def create_missing_tables():
    """Creates any NEW tables (e.g. practice_papers) on an existing database. Existing data is untouched.
    In cloud mode (AUTO_SEED=true) an empty database is filled with the demo data once."""
    from .database import Base, SessionLocal, engine
    from .models import User
    Base.metadata.create_all(engine)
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
            logging.getLogger("startup").info("Empty database: loading demo data ...")
            seed.main(force=True)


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
    if log_file.exists():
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
    from .db_url import describe
    return {"status": "ok", "ai_mode": settings.AI_MODE, "model": settings.GEMINI_MODEL,
            "database": describe(settings.DATABASE_URL)["label"]}


# ---------------------------------------------------------------- cloud mode: serve the React app
# When frontend/dist exists (built with `npm run build`), the same server shows the app, so the
# phone needs only ONE link. On the Mac (development) Vite serves the app instead.
if settings.FRONTEND_DIST.joinpath("index.html").exists():
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    _dist = settings.FRONTEND_DIST
    if (_dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        f = (_dist / full_path).resolve()
        if full_path and f.is_file() and _dist.resolve() in f.parents:
            return FileResponse(f)  # manifest, icons, demo sample sheet ...
        return FileResponse(_dist / "index.html")  # React Router handles the page
