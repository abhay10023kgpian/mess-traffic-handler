from langchain_core.prompts import (
    ChatPromptTemplate,
    SystemMessagePromptTemplate,
    HumanMessagePromptTemplate,
)

from sqlalchemy import text

from app.llm import get_llm
from app.postgres.connections import LLMEngine

# ---------------------------------------------------------------------------
# System prompt — SELECT only, scoped to timetable schema
# ---------------------------------------------------------------------------
query_generation_prompt = ChatPromptTemplate.from_messages(
    [
        SystemMessagePromptTemplate.from_template(
            """You are a helpful assistant that generates ONLY SELECT SQL queries for a mess traffic database.
            NEVER generate DELETE, UPDATE, INSERT, DROP, ALTER or any write operation.
            If a unallowed operation is requested, return exactly: SELECT 1;

            The only table available is "timetable" with these columns:
                id          SERIAL PRIMARY KEY,
                day         VARCHAR(20)   -- e.g. 'Monday', 'Tuesday' ... 'Friday'
                ends_12pm   INT      -- finish by 12 PM
                ends_1pm    INT       -- finsih by 1 PM
                starts_2pm  INT      -- start at 2 PM
                rest        INT    -- remaining 
                total       INT    -- total that day

            Rules:
            - never fetch individual columns
            - Always wrap table name in double quotes: "timetable"
            - Fetch top 2 rows unless the user specifies otherwise
            - Return ONLY the raw SQL query — no markdown, no explanation, no comments
            - Ensure the query is syntactically valid PostgreSQL
            """
        ),
        HumanMessagePromptTemplate.from_template("{user_input}"),
    ]
)


def get_query_generation_prompt() -> ChatPromptTemplate:
    return query_generation_prompt


# ---------------------------------------------------------------------------
# Execute query through the read-only LLMEngine
# ---------------------------------------------------------------------------
def execute_sql_query(query: str) -> list[dict]:
    try:
        with LLMEngine.connect() as connection:
            result = connection.execute(text(query))
            rows = [dict(row._mapping) for row in result]
            return rows
    except Exception as e:
        print(f"[execute_sql_query] Error: {e}")
        return []


# ---------------------------------------------------------------------------
# Debug runner — test end-to-end without an API layer
# ---------------------------------------------------------------------------
def debug_sql_query():
    question = "which day has the most traffic?"
    # question = "I want to delete all rows from timetable"  # should return SELECT 1;

    query_prompt = get_query_generation_prompt()
    llm = get_llm()

    query = llm.invoke(
        query_prompt.format_messages(user_input=question)
    ).content.strip()

    print(f"\n[debug] Generated SQL:\n{query}\n")

    rows = execute_sql_query(query)
    print(f"[debug] Result rows:")
    for row in rows:
        print(row)

if __name__ == "__main__":
    # debug_sql_query()
    # print(get_llm().invoke("hi"))
    print(execute_sql_query("select * from timetable;"))
