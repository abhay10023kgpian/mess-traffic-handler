"""
Mess Crowd Forecast — Poisson Arrival + Eating-Time Convolution Model (v2)
==========================================================================

Predicts the number of students present in the mess at any minute t
during the lunch window (12:00 PM – 15:00 PM).

Time convention: t = 0 at 12:00 PM, t = 60 at 1:00 PM, t = 180 at 3:00 PM.

v2 fixes:
  - Added release offsets (classes end ~5 min early)
  - Rest group uses uniform arrival (not Poisson — no class constraint)
  - Reduced eating time from 25 → 18 min
  - Reduced λ values so arrivals start faster after release
"""

import numpy as np
from scipy.stats import poisson
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------
@dataclass
class DayData:
    day: str
    ends_12pm: int
    ends_1pm: int
    starts_2pm: int
    rest: int
    total: int


# ---------------------------------------------------------------------------
# Tunable parameters (all in minutes)
# ---------------------------------------------------------------------------
@dataclass
class ForecastParams:
    # Arrival delay λ for Poisson groups (mean minutes after release)
    lambda_12pm: float = 5         # compact burst — 95% arrive within 10 min of release
    lambda_1pm: float = 5          # same walking dynamics
    lambda_2pm_early: float = 30   # early drifters, spread over morning
    lambda_2pm_late: float = 10    # tight rush before 2 PM lab
    alpha_2pm: float = 0.30        # 30% early, 70% rush late

    # Release offsets (minutes relative to 12:00 PM)
    # Classes wrap up ~5 min before the hour; rest students
    # start coming even before the mess officially opens.
    release_12pm: float = -5       # 11:55 AM — class wraps up early
    release_1pm: float = 55        # 12:55 PM — class wraps up early
    release_2pm_early: float = -10 # early drifters start from ~11:50
    release_2pm_late: float = 65   # late rushers start from ~1:05 PM

    # Rest group: uniform arrival over the lunch window
    # (no Poisson — these students have no class constraint)
    rest_start: float = -10        # some arrive just before noon
    rest_end: float = 105          # last rest arrivals by ~1:45 PM

    # Mess closes at 2:00 PM — hard cutoff, no entry after this
    last_entry: float = 120        # t=120 → 2:00 PM

    # Eating time (Poisson mean, minutes)
    eating_time_mean: float = 18   # realistic institutional dining

    # Time window for computation
    window_minutes: int = 150      # 12:00 to 14:30 (mess closed, just clearing)


DEFAULT_PARAMS = ForecastParams()


# ---------------------------------------------------------------------------
# Core arrival profiles
# ---------------------------------------------------------------------------
def _arrival_pmf(t: np.ndarray, release_t: float, lam: float) -> np.ndarray:
    """
    Poisson PMF for arrival at time t, given release at release_t.
    Returns the fraction of the group arriving at each minute.
    """
    tau = t - release_t
    pmf = np.where(tau >= 0, poisson.pmf(tau.astype(int), lam), 0.0)
    return pmf


def _uniform_pmf(t: np.ndarray, start: float, end: float) -> np.ndarray:
    """
    Uniform arrival rate between [start, end].
    Returns constant fraction per minute within the window, 0 outside.
    """
    duration = end - start
    if duration <= 0:
        return np.zeros_like(t)
    rate = 1.0 / duration
    return np.where((t >= start) & (t <= end), rate, 0.0)


# ---------------------------------------------------------------------------
# Per-group arrival rate arrays (fraction per minute)
# ---------------------------------------------------------------------------
def _group_arrivals(minutes: np.ndarray, p: ForecastParams) -> dict:
    """
    Returns dict of arrival-rate arrays (PMF) for each group.
    All arrivals are zeroed out after p.last_entry (mess closing).
    """
    cutoff = np.where(minutes <= p.last_entry, 1.0, 0.0)

    return {
        "ends_12pm": _arrival_pmf(minutes, release_t=p.release_12pm, lam=p.lambda_12pm) * cutoff,
        "ends_1pm":  _arrival_pmf(minutes, release_t=p.release_1pm,  lam=p.lambda_1pm)  * cutoff,
        "starts_2pm": (
            p.alpha_2pm       * _arrival_pmf(minutes, release_t=p.release_2pm_early, lam=p.lambda_2pm_early)
            + (1 - p.alpha_2pm) * _arrival_pmf(minutes, release_t=p.release_2pm_late,  lam=p.lambda_2pm_late)
        ) * cutoff,
        "rest": _uniform_pmf(minutes, start=p.rest_start, end=p.rest_end) * cutoff,
    }


# ---------------------------------------------------------------------------
# Crowd computation (arrival – departure convolution)
# ---------------------------------------------------------------------------
def compute_crowd_curve(
    day_data: DayData,
    params: ForecastParams = DEFAULT_PARAMS,
) -> np.ndarray:
    """
    Compute the estimated crowd at each minute t ∈ [0, window_minutes].

    Returns:
        np.ndarray of shape (window_minutes + 1,) — crowd count at each minute.
    """
    W = params.window_minutes
    minutes = np.arange(W + 1, dtype=float)

    # Group sizes
    N = {
        "ends_12pm":  day_data.ends_12pm,
        "ends_1pm":   day_data.ends_1pm,
        "starts_2pm": day_data.starts_2pm,
        "rest":       day_data.rest,
    }

    # Arrival rate (fraction per minute) for each group
    arrivals = _group_arrivals(minutes, params)

    # Eating-time survival function: P(still eating after k minutes)
    # survival[k] = 1 - CDF_Poisson(k; μ_eat)
    eat_survival = 1.0 - poisson.cdf(np.arange(W + 1), params.eating_time_mean)

    # For each group, compute crowd[t] via convolution:
    #   crowd_g[t] = N_g * Σ_{s=0}^{t} arrival_g[s] * survival[t - s]
    # This is a causal convolution.
    crowd = np.zeros(W + 1)

    for group_name in N:
        n = N[group_name]
        if n == 0:
            continue

        a = arrivals[group_name]  # shape (W+1,)

        # Causal convolution: at each t, sum a[s]*survival[t-s] for s in [0,t]
        # Equivalent to np.convolve truncated to same length.
        group_crowd = np.convolve(a, eat_survival)[: W + 1]

        crowd += n * group_crowd

    return np.round(crowd).astype(int)


# ---------------------------------------------------------------------------
# High-level API
# ---------------------------------------------------------------------------
def crowd_at(day_data: DayData, t_minutes: int, params: ForecastParams = DEFAULT_PARAMS) -> int:
    """
    Estimate crowd at a specific time.

    Args:
        day_data: Student counts for the day.
        t_minutes: Minutes from 12:00 PM (0 = noon, 60 = 1 PM, 120 = 2 PM).
        params: Tunable model parameters.

    Returns:
        Estimated number of students in the mess.
    """
    if t_minutes < 0 or t_minutes > params.window_minutes:
        return 0

    curve = compute_crowd_curve(day_data, params)
    return int(curve[t_minutes])


def crowd_at_time_str(
    day_data: DayData,
    time_str: str,
    params: ForecastParams = DEFAULT_PARAMS,
) -> int:
    """
    Convenience wrapper — accepts time as "HH:MM" (24h format).

    Example: crowd_at_time_str(monday_data, "13:30") → crowd at 1:30 PM
    """
    h, m = map(int, time_str.split(":"))
    t_minutes = (h - 12) * 60 + m
    return crowd_at(day_data, t_minutes, params)


# ---------------------------------------------------------------------------
# DB-backed lookup
# ---------------------------------------------------------------------------
def get_day_data_from_db(day: str) -> DayData:
    """Fetch a day's row from the timetable table using LLMEngine (read-only)."""
    from sqlalchemy import text
    from app.postgres.connections import LLMEngine

    query = text('SELECT * FROM timetable WHERE day = :day LIMIT 1')
    with LLMEngine.connect() as conn:
        row = conn.execute(query, {"day": day}).mappings().fetchone()

    if not row:
        raise ValueError(f"No data found for day: {day}")

    return DayData(
        day=row["day"],
        ends_12pm=row["ends_12pm"],
        ends_1pm=row["ends_1pm"],
        starts_2pm=row["starts_2pm"],
        rest=row["rest"],
        total=row["total"],
    )


# ---------------------------------------------------------------------------
# Debug / demo
# ---------------------------------------------------------------------------
def debug_forecast():
    """Print crowd estimates at key time points for all days."""
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    check_times = ["12:00", "12:15", "12:30", "13:00", "13:15",
                   "13:30", "13:45", "14:00", "14:15", "14:30"]

    print(f"\n{'':─<80}")
    print(f"  MESS CROWD FORECAST v2 — Poisson + Uniform (μ_eat={DEFAULT_PARAMS.eating_time_mean} min)")
    print(f"{'':─<80}")

    # Header
    header = f"{'Time':<8}" + "".join(f"{d:<12}" for d in days)
    print(header)
    print("─" * len(header))

    # Build all day data (hardcoded for offline use)
    all_days = [
        DayData("Monday",    41, 280, 129, 729, 1179),
        DayData("Tuesday",    0, 397, 129, 653, 1179),
        DayData("Wednesday",  0, 221,  54, 905, 1180),
        DayData("Thursday",  82,  89, 151, 858, 1180),
        DayData("Friday",   203,  74,  72, 831, 1180),
    ]

    # Pre-compute full curves
    curves = {dd.day: compute_crowd_curve(dd) for dd in all_days}

    for ts in check_times:
        h, m = map(int, ts.split(":"))
        t = (h - 12) * 60 + m
        row = f"{ts:<8}"
        for dd in all_days:
            val = curves[dd.day][t] if t <= DEFAULT_PARAMS.window_minutes else 0
            row += f"{val:<12}"
        print(row)

    print(f"{'':─<80}\n")


if __name__ == "__main__":
    debug_forecast()
