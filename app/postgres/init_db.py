import csv
import os
from pathlib import Path
from sqlalchemy import text, inspect
from app.postgres.connections import AdminEngine

# Path to the data folder (project root / data)
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CSV_FILE = DATA_DIR / "Mess-traffic-forecast.csv"

CREATE_TABLE_SQL = """
CREATE TABLE "timetable" (
    id          SERIAL PRIMARY KEY,
    day         VARCHAR(20)  NOT NULL,
    ends_12pm   INTEGER      NOT NULL DEFAULT 0,
    ends_1pm    INTEGER      NOT NULL DEFAULT 0,
    starts_2pm  INTEGER      NOT NULL DEFAULT 0,
    rest        INTEGER      NOT NULL DEFAULT 0,
    total       INTEGER      NOT NULL DEFAULT 0
);
"""


def _table_exists(conn, table_name: str) -> bool:
    """Return True if the given table already exists in the public schema."""
    inspector = inspect(conn)
    return table_name in inspector.get_table_names(schema="public")


def _parse_int(value: str) -> int:
    """Strip commas from formatted numbers like '1,179' and cast to int."""
    return int(value.replace(",", "").strip())


def _ensure_readonly_user(conn) -> None:
    """Create the read-only llm_user role (if missing) and grant SELECT on timetable."""
    llm_pass = os.getenv("LLM_DB_PASS", "llm_password").replace("'", "''")
    conn.execute(
        text(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'llm_user') THEN
                    CREATE USER llm_user WITH PASSWORD '{llm_pass}';
                END IF;
            END
            $$;
            """
        )
    )
    conn.execute(text("GRANT USAGE ON SCHEMA public TO llm_user;"))
    conn.execute(text('GRANT SELECT ON TABLE "timetable" TO llm_user;'))
    conn.execute(
        text(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            "GRANT SELECT ON TABLES TO llm_user;"
        )
    )
    conn.commit()


def init_db() -> None:
    """
    - Check if 'timetable' exists.
    - If not, create it, seed it with data from the CSV file,
      and configure the read-only 'llm_user' role.
    """
    with AdminEngine.connect() as conn:
        if _table_exists(conn, "timetable"):
            print("[init_db] Table 'timetable' already exists — skipping.")
            _ensure_readonly_user(conn)
            return

        print("[init_db] Table 'timetable' not found — creating...")
        conn.execute(text(CREATE_TABLE_SQL))
        conn.commit()
        print("[init_db] Table created.")

        if not CSV_FILE.exists():
            raise FileNotFoundError(f"CSV file not found: {CSV_FILE}")

        rows = []
        with open(CSV_FILE, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows.append({
                    "day":        row["Day"].strip(),
                    "ends_12pm":  _parse_int(row["Ends_12PM"]),
                    "ends_1pm":   _parse_int(row["Ends_1PM"]),
                    "starts_2pm": _parse_int(row["Starts_2PM"]),
                    "rest":       _parse_int(row["Rest"]),
                    "total":      _parse_int(row["Total"]),
                })

        insert_sql = text("""
            INSERT INTO "timetable" (day, ends_12pm, ends_1pm, starts_2pm, rest, total)
            VALUES (:day, :ends_12pm, :ends_1pm, :starts_2pm, :rest, :total)
        """)

        conn.execute(insert_sql, rows)
        conn.commit()
        _ensure_readonly_user(conn)

    print(f"[init_db] Inserted {len(rows)} rows into 'timetable'.")


if __name__ == "__main__":
    init_db()
