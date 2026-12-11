"""Turns any database link into a SQLAlchemy URL + connection options.

* sqlite:///./exam_system.db                 -> local file on this computer
* mysql+pymysql://user:pass@host/db          -> college MySQL server
* postgresql://user:pass@host/db?sslmode=... -> cloud PostgreSQL (Neon, Supabase, Render ...)

For PostgreSQL the fast psycopg driver is used when installed, otherwise pg8000 (pure Python,
installs on every computer). Cloud databases always use an encrypted (SSL) connection.
"""
import ssl
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def _ssl_context() -> ssl.SSLContext:
    """Encrypted connection that also works with the python.org Python on Mac, which has no root
    certificates of its own: use the certifi bundle when it is installed."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _has(module: str) -> bool:
    try:
        __import__(module)
        return True
    except ImportError:
        return False


def is_postgres(url: str) -> bool:
    return url.strip().lower().startswith(("postgres://", "postgresql://", "postgresql+"))


def engine_args(url: str) -> tuple[str, dict]:
    url = url.strip()
    if url.startswith("sqlite"):
        return url, {"check_same_thread": False}
    if not is_postgres(url):
        return url, {}
    parts = urlsplit(url)
    scheme = parts.scheme.split("+")[0]
    driver = parts.scheme.split("+")[1] if "+" in parts.scheme else ("psycopg" if _has("psycopg") else "pg8000")
    query = dict(parse_qsl(parts.query))
    if driver == "pg8000":
        # pg8000 does not understand libpq options such as sslmode/channel_binding: use an SSL context
        needs_ssl = query.pop("sslmode", "require") not in ("disable", "allow")
        query.pop("channel_binding", None)
        args = {"ssl_context": _ssl_context()} if needs_ssl else {}
    else:
        query.setdefault("sslmode", "require")
        args = {}
    scheme = "postgresql" if scheme in ("postgres", "postgresql") else scheme
    return urlunsplit((f"{scheme}+{driver}", parts.netloc, parts.path, urlencode(query), "")), args


def describe(url: str) -> dict:
    """Safe description for the screen (never shows the password)."""
    url = url.strip()
    if url.startswith("sqlite"):
        return {"kind": "sqlite", "label": "Local file on this computer", "host": None, "cloud": False}
    parts = urlsplit(url)
    host = parts.hostname or ""
    kind = "postgresql" if is_postgres(url) else ("mysql" if url.startswith("mysql") else parts.scheme)
    cloud = kind == "postgresql" and host not in ("localhost", "127.0.0.1")
    provider = ("Neon" if "neon.tech" in host else "Supabase" if "supabase" in host else
                "Render" if "render.com" in host else None)
    label = f"Cloud – {provider or 'PostgreSQL'}" if cloud else ("MySQL server" if kind == "mysql" else kind)
    return {"kind": kind, "label": label, "host": host, "cloud": cloud,
            "database": parts.path.lstrip("/") or None}
