"""Goal tracking and yield: how many qualified leads, from where, per search spent.

"Qualified" means an active lead whose ICP score reached QUALIFIED_SCORE.
Days run midnight to midnight South African time."""
from datetime import datetime, timedelta

from . import config, db

ACTIVE = "status NOT IN ('excluded','do_not_contact')"
DIMENSIONS = ("source", "category", "town")
PRIOR_CALLS = 5  # how many calls' worth of the overall average a new town/category starts with


def qualified_today(conn) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM leads WHERE {ACTIVE} AND qualified_at >= ?",
                        (db.sa_day_start_utc(),)).fetchone()[0]


def qualified_series(conn, days: int = 7) -> list[dict]:
    """Qualified leads per South African day, oldest first, today last."""
    out = []
    for ago in range(days - 1, -1, -1):
        start, end = db.sa_day_start_utc(ago), db.sa_day_start_utc(ago - 1)
        n = conn.execute(f"SELECT COUNT(*) FROM leads WHERE {ACTIVE} AND qualified_at >= ? AND qualified_at < ?",
                         (start, end)).fetchone()[0]
        day = (datetime.now(db.SAST).date() - timedelta(days=ago)).isoformat()
        out.append({"day": day, "qualified": n})
    return out


def goal(conn) -> dict:
    today = qualified_today(conn)
    lo, hi = config.DAILY_GOAL_MIN, config.DAILY_GOAL_MAX
    requalified = conn.execute(
        "SELECT COUNT(*) FROM lead_events WHERE kind='requalified' AND at >= ?", (db.sa_day_start_utc(),)).fetchone()[0]
    return {"today": today, "min": lo, "max": hi, "requalified_today": requalified,
            "status": "above" if today >= hi else "on_target" if today >= lo else "below",
            "last_7_days": qualified_series(conn, 7)}


def yield_by(conn, dim: str, source: str | None = None) -> list[dict]:
    """Searches run, calls spent, new leads and qualified leads, grouped by source, category or town."""
    if dim not in DIMENSIONS:
        raise ValueError(dim)
    where, args = ("WHERE source = ?", (source,)) if source else ("", ())
    runs = {r[0]: r for r in conn.execute(
        f"SELECT {dim}, COUNT(*), SUM(calls), SUM(new_leads) FROM job_runs {where} GROUP BY {dim}", args)}
    jwhere = "AND j.source = ?" if source else ""
    qualified = dict(conn.execute(
        f"SELECT j.{dim}, COUNT(*) FROM leads l JOIN search_jobs j ON l.found_by_job = j.id "
        f"WHERE l.qualified_at IS NOT NULL AND l.{ACTIVE} {jwhere} GROUP BY j.{dim}",
        args).fetchall())
    out = []
    for key in set(runs) | set(qualified):
        _, n_runs, calls, new = runs.get(key, (key, 0, 0, 0))
        q = qualified.get(key, 0)
        out.append({"key": key, "runs": n_runs, "calls": calls or 0, "new_leads": new or 0, "qualified": q,
                    "qualified_per_call": round(q / calls, 2) if calls else None})
    return sorted(out, key=lambda r: (-(r["qualified_per_call"] or 0), -r["qualified"]))


def rates(conn, source: str) -> tuple[dict, dict, float]:
    """Smoothed qualified-per-call by category and by town for one source, plus the overall rate.

    Smoothing pulls places with little history towards the overall average, so one lucky or
    unlucky search doesn't decide a town's fate."""
    cats, towns = yield_by(conn, "category", source), yield_by(conn, "town", source)
    total_q = sum(r["qualified"] for r in cats)
    total_calls = sum(r["calls"] for r in cats)
    overall = total_q / total_calls if total_calls else 1.0
    overall = overall or 0.05  # never zero, or nothing could ever look better than anything else

    def smooth(rows):
        return {r["key"]: (r["qualified"] + PRIOR_CALLS * overall) / (r["calls"] + PRIOR_CALLS) for r in rows}

    return smooth(cats), smooth(towns), overall


def phrase_yield(conn, category: str | None = None) -> list[dict]:
    """Google calls, new leads and qualified leads per search keyword."""
    where, args = ("WHERE category = ?", (category,)) if category else ("", ())
    runs = {(r[0], r[1]): r for r in conn.execute(
        f"SELECT category, phrase, COUNT(*), SUM(calls), SUM(new_leads) FROM phrase_runs {where} "
        "GROUP BY category, phrase", args)}
    jwhere = "AND j.category = ?" if category else ""
    qualified = {(r[0], r[1]): r[2] for r in conn.execute(
        f"SELECT j.category, l.found_by_phrase, COUNT(*) FROM leads l JOIN search_jobs j ON l.found_by_job = j.id "
        f"WHERE l.found_by_phrase IS NOT NULL AND l.qualified_at IS NOT NULL AND l.{ACTIVE} {jwhere} "
        "GROUP BY j.category, l.found_by_phrase", args)}
    out = []
    for key in set(runs) | set(qualified):
        _, _, n_runs, calls, new = runs.get(key, (*key, 0, 0, 0))
        q = qualified.get(key, 0)
        out.append({"category": key[0], "phrase": key[1], "runs": n_runs, "calls": calls or 0,
                    "new_leads": new or 0, "qualified": q,
                    "qualified_per_call": round(q / calls, 2) if calls else None})
    return sorted(out, key=lambda r: (-(r["qualified_per_call"] or 0), -r["qualified"]))


def rank_phrases(conn, category: str, phrases: list[str], town: str) -> list[str]:
    """Best keywords first: smoothed qualified-per-call across all towns, with keywords
    already used in this town pushed down so each visit tries something new there."""
    stats = {r["phrase"]: r for r in phrase_yield(conn, category)}
    total_q = sum(r["qualified"] for r in stats.values())
    total_calls = sum(r["calls"] for r in stats.values())
    overall = (total_q / total_calls if total_calls else 1.0) or 0.05
    used_here = {r[0] for r in conn.execute(
        "SELECT DISTINCT phrase FROM phrase_runs WHERE category = ? AND town = ?", (category, town))}

    def score(phrase):
        r = stats.get(phrase)
        rate = (r["qualified"] + PRIOR_CALLS * overall) / (r["calls"] + PRIOR_CALLS) if r else overall
        return rate * (0.25 if phrase in used_here else 1.0)

    order = {p: i for i, p in enumerate(phrases)}
    return sorted(phrases, key=lambda p: (-score(p), order[p]))


def untried_phrases(conn, category: str, phrases: list[str], town: str) -> int:
    used = {r[0] for r in conn.execute(
        "SELECT DISTINCT phrase FROM phrase_runs WHERE category = ? AND town = ?", (category, town))}
    return len(set(phrases) - used)
