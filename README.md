# FireAI — Mess Traffic Handler

> **Demo / Tool Running:** [Watch Demo (Google Drive)](https://drive.google.com/drive/folders/1u4Z1CdWwVaHV8DzQTjhfWWXgeRPLWMe-?usp=sharing)

A natural-language mess traffic assistant built for **Om Da**, the mess supervisor at **MMM Hall, IIT Kharagpur**, to forecast student crowd levels during the lunch window (`12:00` – `14:00`) using class schedule data stored in PostgreSQL and a Poisson + Uniform arrival/departure model.

### The Problem
During fieldwork with **Om Da** (mess supervisor, MMM Hall), the core challenge identified was managing sudden traffic spikes and long waiting lines during peak lunch hours. Cooking everything beforehand causes food to turn cold or go to waste, while cooking too late delays roti and water supply when unexpected student rushes arrive—especially since class timetables vary significantly across weekdays. FireAI translates daily class-schedule counts into actionable crowd forecasts at any queried time.

---

## Architecture Overview

1. **Text-to-SQL (`app/text_to_sql/llm_fetches.py`)**: Translates natural-language questions into `SELECT`-only SQL queries executed via a read-only PostgreSQL role (`llm_user`).
2. **Crowd Forecasting (`app/forecast/crowd_model.py`)**: Combines class-release Poisson arrival profiles (`ends_12pm`, `ends_1pm`, `starts_2pm`), uniform `rest` arrivals, and an eating-time survival convolution (`μ_eat = 18 min`) to estimate crowd counts at 15-minute intervals and specific queried times.
3. **LangGraph Pipeline (`app/main.py`)**: Orchestrates `get_traffic_data` → `build_forecast_context` → `generate_response`.
4. **Interactive CLI (`app/chatApp.py`)**: Clean chat loop displaying only the final supervisor recommendation.

---

## 1. Environment Setup

Create your `.env` file from the template and add your API key:

```bash
cp .env.example .env
```

Key variables in `.env`:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Admin PostgreSQL connection string (`init_db.py`, `health_check.py`) |
| `LLM_DATABASE_URL` | Read-only PostgreSQL connection string (`llm_user`) |
| `LLM_DB_PASS` | Password used when `init_db.py` creates `llm_user` |
| `OPENROUTER_API_KEY` | API key for the default `ChatOpenAI` client in `app/llm.py` |
| `OPENROUTER_API_BASE` | Base URL (`https://openrouter.ai/api/v1`) |
| `GROQ_API_KEY` / `GROQ_MODEL` | Optional Groq credentials if switching `app/llm.py` to `ChatGroq` |

> **Note:** Inside Docker Compose, `DB_HOST=postgres` is injected automatically so `@localhost:` in `.env` resolves to the `postgres` container without changing `.env`.

---

## 2. Option A — One-Time Docker Compose Setup (Recommended)

This builds the app image, starts PostgreSQL (`traffic-postgres`), seeds the `timetable` table from `data/Mess-traffic-forecast.csv`, configures the read-only `llm_user`, and keeps the `app` container ready:

```bash
docker compose up -d --build
```

Verify containers and seed status:

```bash
docker compose ps
docker compose logs db-init
```

### Running Commands in Docker

- **Chat Interface (`chatApp.py` — clean final responses only):**
  ```bash
  docker compose exec app python -m app.chatApp
  ```

- **Debug Mode (`main.py` — prints every `State` attribute):**
  ```bash
  docker compose exec app python -m app.main
  ```
  Prints `question`, `sql_query`, `queried_time`, `db_rows`, `forecast_context`, and `response` for each test question.

- **Other Useful Utilities:**
  ```bash
  # Check DB connectivity and view first 2 rows
  docker compose exec app python -m app.postgres.health_check

  # Print the 5-day crowd forecast table (offline calculation)
  docker compose exec app python -m app.forecast.crowd_model
  ```

- **Stop services:**
  ```bash
  docker compose down
  ```

---

## 3. Option B — Local Python Setup

1. **Start PostgreSQL via Docker (DB only):**
   ```bash
   docker compose up -d postgres
   ```

2. **Create & activate a virtual environment:**
   ```powershell
   python -m venv myvenv
   # Windows PowerShell:
   .\myvenv\Scripts\Activate.ps1
   # Linux/macOS:
   source myvenv/bin/activate
   ```

3. **Install dependencies and editable package:**
   ```bash
   pip install -r requirements.txt
   pip install -e . --no-deps
   ```

4. **Initialize database & check connectivity:**
   ```bash
   python -m app.postgres.init_db
   python -m app.postgres.health_check
   ```
   *(With `pip install -e .`, you can also use the CLI shortcuts `fireai-init-db`, `fireai-healthcheck`, and `fireai-chat`.)*

5. **Run the app:**
   - **Clean chat interface (final responses only):**
     ```bash
     python -m app.chatApp
     ```
   - **Debug pipeline (full `State` attributes: SQL, DB rows, forecast context, response):**
     ```bash
     python -m app.main
     ```

---

## Project Structure

```
FireAI/
├── app/
│   ├── __init__.py
│   ├── chatApp.py                   # Interactive chat CLI (final responses only)
│   ├── main.py                      # LangGraph workflow & debug runner
│   ├── llm.py                       # LLM client configuration (OpenRouter / Groq)
│   ├── test_questions.txt           # Sample supervisor queries
│   ├── forecast/
│   │   ├── __init__.py
│   │   └── crowd_model.py           # Poisson + Uniform crowd forecast engine
│   ├── postgres/
│   │   ├── __init__.py
│   │   ├── connections.py           # AdminEngine & read-only LLMEngine
│   │   ├── init_db.py               # Schema creation, CSV seeding, llm_user setup
│   │   └── health_check.py          # DB smoke test
│   └── text_to_sql/
│       ├── __init__.py
│       └── llm_fetches.py           # SQL prompt & read-only query executor
├── data/
│   └── Mess-traffic-forecast.csv    # 5-day student schedule counts
├── Dockerfile                       # App container image
├── docker-compose.yaml              # postgres + db-init + app services
├── pyproject.toml                   # Package metadata & CLI entrypoints
├── requirements.txt                 # Python dependencies
├── .env.example                     # Environment variable template
└── .gitignore
```

---

## Security Note

SQL generated by the LLM runs through `LLMEngine` as `llm_user`, which only holds `SELECT` privileges on `timetable`. Even if an unexpected write/DDL statement is generated, PostgreSQL rejects it at the database permission layer.
