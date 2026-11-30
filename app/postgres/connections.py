from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import os

# ---------------------------------------------------------------------------
# Admin Engine — full privileges, used only for DDL (CREATE TABLE, init, etc.)
# ---------------------------------------------------------------------------
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/postgres"
)

AdminEngine = create_engine(DATABASE_URL, echo=True)
SessionLocal = sessionmaker(bind=AdminEngine, autocommit=False, autoflush=False)


# ---------------------------------------------------------------------------
# LLM Engine — connects as a READ-ONLY Postgres user (SELECT only)
# Restriction is enforced at the DB level, not in application code.
# Even if the LLM hallucinates DELETE / UPDATE / DROP, Postgres will reject it.
# ---------------------------------------------------------------------------
LLM_DATABASE_URL = os.getenv(
    "LLM_DATABASE_URL",
    "postgresql://llm_user:llm_password@localhost:5432/postgres"
)

LLMEngine = create_engine(
    LLM_DATABASE_URL,
    echo=False,
)

LLMSession = sessionmaker(bind=LLMEngine, autocommit=False, autoflush=False)
