import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv()

_DB_HOST = os.getenv("DB_HOST", "").strip()


def _resolve_db_url(url: str) -> str:
    """Replace @localhost: with @<DB_HOST>: when DB_HOST is set (e.g. inside Docker Compose)."""
    if _DB_HOST and "@localhost:" in url:
        return url.replace("@localhost:", f"@{_DB_HOST}:")
    return url


# ---------------------------------------------------------------------------
# Admin Engine — full privileges, used only for DDL (CREATE TABLE, init, etc.)
# ---------------------------------------------------------------------------
_DEFAULT_HOST = _DB_HOST or "localhost"

DATABASE_URL = _resolve_db_url(
    os.getenv(
        "DATABASE_URL",
        f"postgresql://postgres:postgres@{_DEFAULT_HOST}:5432/postgres",
    )
)

AdminEngine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=AdminEngine, autocommit=False, autoflush=False)


# ---------------------------------------------------------------------------
# LLM Engine — connects as a READ-ONLY Postgres user (SELECT only)
# Restriction is enforced at the DB level, not in application code.
# Even if the LLM hallucinates DELETE / UPDATE / DROP, Postgres will reject it.
# ---------------------------------------------------------------------------
LLM_DATABASE_URL = _resolve_db_url(
    os.getenv(
        "LLM_DATABASE_URL",
        f"postgresql://llm_user:llm_password@{_DEFAULT_HOST}:5432/postgres",
    )
)

LLMEngine = create_engine(
    LLM_DATABASE_URL,
    echo=False,
)

LLMSession = sessionmaker(bind=LLMEngine, autocommit=False, autoflush=False)
