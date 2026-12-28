
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Load environment variables
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _normalize_database_url(raw_url: str | None) -> str | None:
    if not raw_url:
        return None
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _normalize_database_url(os.getenv("DATABASE_URL"))


# Base class for all database models
class Base(DeclarativeBase):
    pass


# Neon PostgreSQL connection (compact pool + connect timeout for Render Free)
engine = (
    create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=3,
        pool_recycle=300,
        pool_timeout=15,
        connect_args={"connect_timeout": 10},
    )
    if DATABASE_URL
    else None
)


# Database session
SessionLocal = (
    sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )
    if engine is not None
    else None
)


def _require_engine():
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    return engine


# Test connection
def test_database_connection():
    with _require_engine().connect() as connection:
        result = connection.execute(text("SELECT 1"))
        return result.scalar()


def get_db():
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
