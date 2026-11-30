from sqlalchemy import text
from app.postgres.connections import SessionLocal


def health_check() -> None:
    """Fetch and print the first 2 rows of 'timetable' to verify DB connectivity."""
    query = text('SELECT * FROM "timetable" LIMIT 2')

    with SessionLocal() as session:
        result = session.execute(query)
        rows = result.fetchall()

    if not rows:
        print("[health_check] Table 'timetable' is empty or does not exist.")
        return

    print(f"\n{'─' * 55}")
    print(f"[health_check] Connected — first {len(rows)} row(s) of 'timetable':")
    print(f"{'─' * 55}")
    for row in rows:
        print(dict(row._mapping))
    print(f"{'─' * 55}\n")


if __name__ == "__main__":
    health_check()
