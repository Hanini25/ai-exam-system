"""SQLAlchemy engine, session factory and the declarative Base."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings
from .db_url import engine_args

_url, _connect_args = engine_args(settings.DATABASE_URL)
engine = create_engine(
    _url,
    pool_pre_ping=True,   # reconnect automatically if the server (or cloud) dropped the connection
    pool_recycle=300,     # cloud databases close idle connections after a few minutes
    future=True,
    # SQLite must allow use from FastAPI's worker threads; cloud PostgreSQL needs SSL settings
    connect_args=_connect_args,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency that yields a database session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
