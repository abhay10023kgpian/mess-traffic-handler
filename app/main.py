"""
FireAI — Main LangGraph pipeline
=================================

Flow:
  user question
      │
      ▼
  [get_traffic_data]      — LLM generates SQL → fetches DB rows for relevant days
      │
      ▼
  [build_forecast_context] — Runs crowd_model for those days:
                              • If time given  → crowd at that exact minute
                              • Always         → 15-min interval curve + peak window
      │
      ▼
  [generate_response]     — LLM synthesises DB facts + forecast into supervisor advice
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional, List

from langchain_core.prompts import ChatPromptTemplate, SystemMessagePromptTemplate, HumanMessagePromptTemplate
from langchain_core.documents import Document
from langgraph.graph import StateGraph, START, END
from pydantic import BaseModel

from app.llm import get_llm
from app.text_to_sql.llm_fetches import get_query_generation_prompt, execute_sql_query
from app.forecast.crowd_model import (
    DayData,
    ForecastParams,
    compute_crowd_curve,
    crowd_at,
    DEFAULT_PARAMS,
)

llm = get_llm()

# ---------------------------------------------------------------------------
# Graph state
# ---------------------------------------------------------------------------
class State(BaseModel):
    question: str
    sql_query: Optional[str] = None         # generated SQL query
    queried_time: Optional[str] = None      # "HH:MM" if user mentions a time
    db_rows: Optional[List[dict]] = None    # raw rows from timetable
    forecast_context: Optional[str] = None  # formatted forecast summary
    response: Optional[str] = None          # final LLM answer


# ---------------------------------------------------------------------------
# Utility: extract HH:MM from user question
# ---------------------------------------------------------------------------
def _extract_time(question: str) -> Optional[str]:
    """
    Pulls the first time mention out of the user's question.
    Accepts: "1:30", "13:30", "1 pm", "1:30 pm" etc.
    Returns "HH:MM" in 24h format, or None.
    """
    # Match HH:MM or H:MM with optional am/pm
    match = re.search(
        r'\b(\d{1,2}):(\d{2})\s*(am|pm)?\b|\b(\d{1,2})\s*(am|pm)\b',
        question, re.IGNORECASE
    )
    if not match:
        return None

    raw = match.group(0).strip().lower()
    am_pm = None
    if re.search(r'am|pm', raw):
        am_pm = "pm" if "pm" in raw else "am"

    nums = re.findall(r'\d+', raw)
    h = int(nums[0])
    m = int(nums[1]) if len(nums) > 1 else 0

    if am_pm == "pm" and h < 12:
        h += 12
    elif am_pm == "am" and h == 12:
        h = 0

    return f"{h:02d}:{m:02d}"


# ---------------------------------------------------------------------------
# Node 1 — get_traffic_data
# Generates SQL from user question, fetches rows from DB
# ---------------------------------------------------------------------------
def get_traffic_data(state: State) -> dict:
    query_prompt = get_query_generation_prompt()

    sql_query = llm.invoke(
        query_prompt.format_messages(user_input=state.question)
    ).content.strip()

    rows = execute_sql_query(sql_query)

    # Also detect if user mentioned a specific time
    queried_time = _extract_time(state.question)

    return {"sql_query": sql_query, "db_rows": rows, "queried_time": queried_time}


# ---------------------------------------------------------------------------
# Node 2 — build_forecast_context
# For every day returned from DB, run forecast model and build a text summary
# ---------------------------------------------------------------------------
_INTERVAL = 15   # minutes between reported checkpoints
_CHECKPOINTS = list(range(0, 121, _INTERVAL))  # 12:00 to 14:00

def _t_to_time_str(t: int) -> str:
    h = 12 + t // 60
    m = t % 60
    return f"{h:02d}:{m:02d}"

def _build_day_summary(dd: DayData, queried_time: Optional[str]) -> str:
    curve = compute_crowd_curve(dd)

    lines = [f"Day: {dd.day}  (total students: {dd.total})"]

    # ── Specific time query ──────────────────────────────────────────────────
    if queried_time:
        try:
            h, m = map(int, queried_time.split(":"))
            t_min = (h - 12) * 60 + m
            if 0 <= t_min <= DEFAULT_PARAMS.window_minutes:
                crowd_now  = int(curve[t_min])
                crowd_next = int(curve[min(t_min + 15, DEFAULT_PARAMS.window_minutes)])
                crowd_prev = int(curve[max(t_min - 15, 0)])

                pct_now  = round(100 * crowd_now  / dd.total) if dd.total else 0
                pct_next = round(100 * crowd_next / dd.total) if dd.total else 0

                trend = "↑ rising" if crowd_next > crowd_now else ("↓ falling" if crowd_next < crowd_now else "→ stable")

                lines.append(f"  At {queried_time}: ~{crowd_now} students ({pct_now}% of total) | Trend: {trend}")
                lines.append(f"  15 min ago: ~{crowd_prev}  |  Next 15 min: ~{crowd_next} ({pct_next}%)")
        except Exception:
            pass

    # ── 15-min interval curve ────────────────────────────────────────────────
    lines.append("  Forecast curve (15-min intervals):")
    peak_crowd = 0
    peak_window = ""
    for t in _CHECKPOINTS:
        c = int(curve[t])
        pct = round(100 * c / dd.total) if dd.total else 0
        bar = "█" * (c // 50)   # rough visual bar
        lines.append(f"    {_t_to_time_str(t)}  {c:>4} students ({pct:>2}%)  {bar}")
        if c > peak_crowd:
            peak_crowd = c
            peak_window = _t_to_time_str(t)

    lines.append(f"  Peak window: ~{peak_window} with ~{peak_crowd} students")
    return "\n".join(lines)


def build_forecast_context(state: State) -> dict:
    rows = state.db_rows or []
    if not rows:
        return {"forecast_context": "No traffic data available for the queried day(s)."}

    summaries = []
    for row in rows:
        try:
            dd = DayData(
                day=row.get("day", "Unknown"),
                ends_12pm=int(row.get("ends_12pm", 0)),
                ends_1pm=int(row.get("ends_1pm", 0)),
                starts_2pm=int(row.get("starts_2pm", 0)),
                rest=int(row.get("rest", 0)),
                total=int(row.get("total", 0)),
            )
            summaries.append(_build_day_summary(dd, state.queried_time))
        except Exception as e:
            summaries.append(f"[Forecast error for row {row}: {e}]")

    context = "\n\n".join(summaries)
    return {"forecast_context": context}


# ---------------------------------------------------------------------------
# Node 3 — generate_response  (ROUGH — system message to be refined)
# ---------------------------------------------------------------------------
response_prompt = ChatPromptTemplate.from_messages([
    SystemMessagePromptTemplate.from_template(
        """You are FireAI, an intelligent mess traffic assistant for the supervisor at MMM Hall, IIT Kharagpur.
        Your job is to help the mess supervisor ('Om Da') make real-time decisions about food preparation.

        You are given:
        1. Forecast context — estimated student crowd at key time points today, and optionally at a specific queried time.
        2. The supervisor's question.

        --- FORECAST CONTEXT ---
        {forecast_context}
        ------------------------

        Guidelines for your response:
        - Be concise and direct — Om Da is busy, not reading a report.
        - If a specific time was queried, lead with the crowd at that exact time and the trend (rising/falling).
        - If material status is mentioned (e.g. '60% material left'),strictly calculate remaining students(strictly use cumulative forcast data of current time), and tell them the approx % of total students left.
        - For general queries, give the peak window and rough crowd numbers at 15-min intervals.
        - Suggest actionable next steps (prepare roti now, hold main course, etc.).
        - If crowd is under 10% of total, suggest winding down.
        - Do not repeat raw numbers mechanically — synthesise into plain language advice.

        
        """
    ),
    HumanMessagePromptTemplate.from_template("{question}"),
])


def generate_response(state: State) -> dict:
    chain = response_prompt | llm

    result = chain.invoke({
        "forecast_context": state.forecast_context or "No forecast data available.",
        "question": state.question,
    })

    return {"response": result.content}


# ---------------------------------------------------------------------------
# Build LangGraph
# ---------------------------------------------------------------------------
def build_graph() -> StateGraph:
    graph = StateGraph(State)

    graph.add_node("get_traffic_data",      get_traffic_data)
    graph.add_node("build_forecast_context", build_forecast_context)
    graph.add_node("generate_response",     generate_response)

    graph.add_edge(START,                    "get_traffic_data")
    graph.add_edge("get_traffic_data",       "build_forecast_context")
    graph.add_edge("build_forecast_context", "generate_response")
    graph.add_edge("generate_response",      END)

    return graph.compile()


app = build_graph()


# ---------------------------------------------------------------------------
# Debug
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import json

    questions = [
        # "It's 1:30 PM on Monday, my material is 60% finished but how many students are still expected?",
        # "Give me a rough idea of traffic pattern for Wednesday",
        "hey what time the peak window is going to be, compare today and yesterday(monday)"
    ]

    for q in questions:
        print(f"\n{'═' * 70}")
        print(f"QUESTION: {q}")
        print("═" * 70)
        result = app.invoke({"question": q})
        state_obj = result if isinstance(result, State) else State(**result)
        for field in State.model_fields:
            value = getattr(state_obj, field)
            if isinstance(value, (list, dict)):
                formatted = json.dumps(value, indent=2, default=str)
            else:
                formatted = value
            print(f"\n--- {field} ---\n{formatted}")
        print()



