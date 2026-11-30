# FireAI — Project Architecture

## Folder Structure

```
FireAI/
├── app/
│   ├── __init__.py              # App module init
│   ├── llm.py                   # LLM integration & prompt handling
│   ├── main.py                  # FastAPI app entry point & routes
│   ├── text_to_sql/
│   │   ├── __init__.py          # text_to_sql module init
│   │   └── ...                  # SQL generation logic
│   └── postgres/
│       ├── __init__.py          # DB module init
│       ├── init_db.py           # Schema creation & DB initialization
│       └── connections.py       # DB connection pool & session management
├── __init__.py                  # Root module init
├── docker-compose.yaml          # PostgreSQL service (traffic-postgres)
├── architecture.md              # This file
└── .gitignore
```

## Module Responsibilities

### `app/main.py`
- FastAPI application entry point
- Defines API routes and request/response models
- Wires together LLM and DB layers

### `app/llm.py`
- Handles communication with the LLM provider
- Builds and manages prompts
- Returns structured output for downstream SQL generation

### `app/text_to_sql/`
- Core NL → SQL translation logic
- Accepts natural language query, returns executable SQL
- Uses schema context from the DB layer

### `app/postgres/init_db.py`
- Creates tables and seeds initial schema on startup
- Run once or idempotently on every boot

### `app/postgres/connections.py`
- Manages async PostgreSQL connection pool (e.g. asyncpg / SQLAlchemy)
- Exposes a `get_db()` dependency for FastAPI routes

### `__init__.py` files
| File | Purpose |
|------|---------|
| `FireAI/__init__.py` | Marks root as a Python package |
| `app/__init__.py` | Exposes app-level imports |
| `app/text_to_sql/__init__.py` | Exposes SQL generation interface |
| `app/postgres/__init__.py` | Exposes DB utilities |

## Service Overview

```mermaid
flowchart TD
    Client["Client / User"]
    API["app/main.py\nFastAPI"]
    LLM["app/llm.py\nLLM Layer"]
    T2S["app/text_to_sql/\nNL → SQL"]
    DB["app/postgres/connections.py\nConnection Pool"]
    PG[("traffic-postgres\nPostgreSQL :5432")]

    Client -->|HTTP Request| API
    API --> LLM
    LLM --> T2S
    T2S --> DB
    DB --> PG
    PG -->|Query Result| DB
    DB -->|Data| API
    API -->|HTTP Response| Client
```

