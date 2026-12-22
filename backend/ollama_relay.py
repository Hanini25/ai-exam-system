"""Lets the ONLINE site use Ollama on this Mac, from anywhere (phone on mobile data included).

    venv/bin/python ollama_relay.py          (Start Exam App runs this for you)

What it does:
1. A small relay on port 11500 forwards ONLY Ollama's AI calls (chat, embeddings, model list) to the
   Ollama app on this Mac - and only when the request carries the secret key. Nothing else on the Mac
   is reachable.
2. A Cloudflare quick tunnel gives the relay a temporary https address (it changes on every start).
3. The address + key are saved in the app's MongoDB (collection `remote_ollama`), so the online site
   always knows how to reach this Mac. A heartbeat every 60 s tells it the Mac is still on; when this
   script stops (window closed, Mac asleep) the online site uses Gemini again.

The key is created once and kept in backend/.env (OLLAMA_RELAY_KEY). Never share it.
"""
import hmac
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from app.config import ENV_FILE, settings  # noqa: E402

PORT = int(os.getenv("OLLAMA_RELAY_PORT", "11500"))
CLOUDFLARED = BASE.parent / "tools" / "cloudflared"
ALLOWED = {("GET", "api/tags"), ("GET", "api/version"), ("POST", "api/chat"), ("POST", "api/embed"),
           ("POST", "api/embeddings")}
DOC_ID = "mac"


def relay_key() -> str:
    """The secret key, created once and stored in backend/.env."""
    key = os.getenv("OLLAMA_RELAY_KEY", "").strip()
    if key:
        return key
    key = secrets.token_urlsafe(32)
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    lines = [ln for ln in lines if not ln.startswith("OLLAMA_RELAY_KEY=")] + [f"OLLAMA_RELAY_KEY={key}"]
    ENV_FILE.write_text("\n".join(lines) + "\n")
    os.environ["OLLAMA_RELAY_KEY"] = key
    return key


KEY = relay_key()
app = FastAPI(title="Ollama relay", docs_url=None, redoc_url=None, openapi_url=None)


@app.api_route("/{path:path}", methods=["GET", "POST"])
async def relay(path: str, request: Request):
    if not hmac.compare_digest(request.headers.get("x-relay-key", ""), KEY):
        raise HTTPException(401, "Not allowed")
    if (request.method, path) not in ALLOWED:
        raise HTTPException(404, "Not available")
    client = httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT_SECONDS)
    req = client.build_request(request.method, f"{settings.OLLAMA_URL}/{path}", content=await request.body(),
                               headers={"content-type": request.headers.get("content-type", "application/json")})
    r = await client.send(req, stream=True)  # pass the answer on piece by piece (streamed chat)

    async def body():
        try:
            async for chunk in r.aiter_raw():
                yield chunk
        finally:
            await r.aclose()
            await client.aclose()

    return StreamingResponse(body(), status_code=r.status_code, media_type=r.headers.get("content-type"))


# --------------------------------------------------------------------------- tunnel + registration
def _collection():
    from app.odm import database
    return database()["remote_ollama"]


def register(url: str | None) -> None:
    doc = {"url": url, "key": KEY if url else None, "model": settings.OLLAMA_MODEL,
           "updated_at": datetime.now(timezone.utc).replace(tzinfo=None)}
    _collection().update_one({"_id": DOC_ID}, {"$set": doc}, upsert=True)


def start_tunnel() -> tuple[subprocess.Popen, str]:
    if not CLOUDFLARED.exists():
        sys.exit(f"cloudflared not found at {CLOUDFLARED}")
    proc = subprocess.Popen([str(CLOUDFLARED), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    deadline = time.time() + 60
    for line in proc.stdout:  # the address is printed in the log
        if m := re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line):
            threading.Thread(target=lambda: [None for _ in proc.stdout], daemon=True).start()  # keep draining
            return proc, m.group(0)
        if time.time() > deadline:
            break
    proc.kill()
    sys.exit("The Cloudflare tunnel did not start (no internet?).")


def heartbeat(url: str, stop: threading.Event) -> None:
    while not stop.wait(60):
        try:
            register(url)
        except Exception as exc:  # noqa: BLE001 (keep trying; the network may come back)
            print("heartbeat failed:", str(exc)[:120], flush=True)


def main() -> None:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    tunnel, url = start_tunnel()
    register(url)
    print(f"Ollama relay online: {url} (locked with the key in backend/.env)", flush=True)
    stop = threading.Event()
    threading.Thread(target=heartbeat, args=(url, stop), daemon=True).start()

    def shutdown(*_):
        stop.set()
        try:
            register(None)  # tell the online site the Mac is gone -> Gemini
        except Exception:  # noqa: BLE001
            pass
        tunnel.terminate()
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGHUP, shutdown)
    while tunnel.poll() is None:
        time.sleep(2)
    shutdown()


if __name__ == "__main__":
    main()
