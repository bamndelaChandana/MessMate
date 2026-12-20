"""Analytics aggregation service powering Admin Dashboard & Chart.js APIs."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from typing import Any

from database import get_connection
from models.feedback_model import get_filtered_feedback


def build_admin_analytics(
    selected_date: str | None = None,
    meal_filter: str | None = None,
    trend_days: int = 14,
) -> dict[str, Any]:
    """Aggregate real SQLite metrics for KPI cards, meal insights, and all 4 Chart.js charts."""
    today = date.today()
    today_iso = today.isoformat()
    yesterday_iso = (today - timedelta(days=1)).isoformat()
    trend_days = max(7, min(30, int(trend_days)))
    start_trend = (today - timedelta(days=trend_days - 1)).isoformat()

    valid_meal = meal_filter if meal_filter in ("breakfast", "lunch", "dinner") else None

    conn = get_connection()
    try:
        total_students = int(conn.execute("SELECT COUNT(*) FROM students").fetchone()[0])

        # Overall (historical) KPIs
        overall_row = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(ROUND(AVG(rating), 2), 0) AS avg_r FROM feedback"
        ).fetchone()
        total_feedback = int(overall_row["cnt"])
        overall_avg = float(overall_row["avg_r"])

        # Active scope KPIs (selected date OR all time if selected_date is None)
        scope_clauses: list[str] = []
        scope_params: list[Any] = []
        if selected_date:
            scope_clauses.append("feedback_date = ?")
            scope_params.append(selected_date)
        if valid_meal:
            scope_clauses.append("meal_type = ?")
            scope_params.append(valid_meal)
        scope_where = f"WHERE {' AND '.join(scope_clauses)}" if scope_clauses else ""

        scope_row = conn.execute(
            f"SELECT COUNT(*) AS cnt, COALESCE(ROUND(AVG(rating), 2), 0) AS avg_r FROM feedback {scope_where}",
            scope_params,
        ).fetchone()
        scope_count = int(scope_row["cnt"])
        scope_avg = float(scope_row["avg_r"])

        # Today vs yesterday comparison
        today_row = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(ROUND(AVG(rating), 2), 0) AS avg_r FROM feedback WHERE feedback_date = ?",
            (today_iso,),
        ).fetchone()
        yest_row = conn.execute(
            "SELECT COALESCE(ROUND(AVG(rating), 2), 0) AS avg_r FROM feedback WHERE feedback_date = ?",
            (yesterday_iso,),
        ).fetchone()
        today_avg = float(today_row["avg_r"])
        today_count = int(today_row["cnt"])
        yest_avg = float(yest_row["avg_r"])
        today_delta = round(today_avg - yest_avg, 2) if (today_count > 0 and yest_avg > 0) else 0.0

        # Meal-wise summary (filtered by selected_date if set, otherwise historical)
        meal_clauses = ["feedback_date = ?"] if selected_date else []
        meal_params = [selected_date] if selected_date else []
        meal_where = f"WHERE {' AND '.join(meal_clauses)}" if meal_clauses else ""

        meal_rows = conn.execute(
            f"""
            SELECT meal_type, COUNT(*) AS cnt, COALESCE(ROUND(AVG(rating), 2), 0) AS avg_r
            FROM feedback
            {meal_where}
            GROUP BY meal_type
            """,
            meal_params,
        ).fetchall()

        meal_breakdown = {
            m: {"meal_type": m, "count": 0, "avg_rating": 0.0}
            for m in ("breakfast", "lunch", "dinner")
        }
        for r in meal_rows:
            meal_breakdown[r["meal_type"]] = {
                "meal_type": r["meal_type"],
                "count": int(r["cnt"]),
                "avg_rating": float(r["avg_r"]),
            }

        # Highest & lowest rated meal among meals with feedback
        rated_meals = [v for v in meal_breakdown.values() if v["count"] > 0]
        highest_meal = max(rated_meals, key=lambda x: x["avg_rating"]) if rated_meals else None
        lowest_meal = min(rated_meals, key=lambda x: x["avg_rating"]) if rated_meals else None

        # Today's meal ratings specifically
        today_meal_rows = conn.execute(
            """
            SELECT meal_type, COUNT(*) AS cnt, COALESCE(ROUND(AVG(rating), 2), 0) AS avg_r
            FROM feedback WHERE feedback_date = ? GROUP BY meal_type
            """,
            (today_iso,),
        ).fetchall()
        today_meals = {
            m: {"meal_type": m, "count": 0, "avg_rating": 0.0}
            for m in ("breakfast", "lunch", "dinner")
        }
        for r in today_meal_rows:
            today_meals[r["meal_type"]] = {
                "meal_type": r["meal_type"],
                "count": int(r["cnt"]),
                "avg_rating": float(r["avg_r"]),
            }

        # Rating distribution (1..5) for current scope
        dist_rows = conn.execute(
            f"""
            SELECT rating, COUNT(*) AS cnt
            FROM feedback
            {scope_where}
            GROUP BY rating
            """,
            scope_params,
        ).fetchall()
        distribution = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for r in dist_rows:
            distribution[int(r["rating"])] = int(r["cnt"])

        # Daily trend & meal comparison across last `trend_days`
        trend_where = "WHERE feedback_date >= ?"
        trend_params: list[Any] = [start_trend]
        if valid_meal:
            trend_where += " AND meal_type = ?"
            trend_params.append(valid_meal)

        trend_rows = conn.execute(
            f"""
            SELECT feedback_date, COUNT(*) AS cnt, ROUND(AVG(rating), 2) AS avg_r
            FROM feedback
            {trend_where}
            GROUP BY feedback_date
            ORDER BY feedback_date ASC
            """,
            trend_params,
        ).fetchall()
        trend_map = {r["feedback_date"]: (int(r["cnt"]), float(r["avg_r"])) for r in trend_rows}

        comp_rows = conn.execute(
            """
            SELECT feedback_date, meal_type, ROUND(AVG(rating), 2) AS avg_r
            FROM feedback
            WHERE feedback_date >= ?
            GROUP BY feedback_date, meal_type
            ORDER BY feedback_date ASC
            """,
            (start_trend,),
        ).fetchall()
        comp_map: dict[str, dict[str, float | None]] = {}
        for r in comp_rows:
            comp_map.setdefault(r["feedback_date"], {})[r["meal_type"]] = float(r["avg_r"])

        labels: list[str] = []
        raw_dates: list[str] = []
        trend_avg: list[float | None] = []
        trend_vol: list[int] = []
        comp_breakfast: list[float | None] = []
        comp_lunch: list[float | None] = []
        comp_dinner: list[float | None] = []

        for offset in range(trend_days - 1, -1, -1):
            d = today - timedelta(days=offset)
            d_iso = d.isoformat()
            raw_dates.append(d_iso)
            labels.append(d.strftime("%b %d"))
            if d_iso in trend_map:
                trend_vol.append(trend_map[d_iso][0])
                trend_avg.append(trend_map[d_iso][1])
            else:
                trend_vol.append(0)
                trend_avg.append(None)
            m_map = comp_map.get(d_iso, {})
            comp_breakfast.append(m_map.get("breakfast"))
            comp_lunch.append(m_map.get("lunch"))
            comp_dinner.append(m_map.get("dinner"))

        # Sentiment average from analytics_snapshots
        sent_clauses = ["snapshot_date = ?"] if selected_date else ["snapshot_date >= ?"]
        sent_params = [selected_date] if selected_date else [start_trend]
        if valid_meal:
            sent_clauses.append("meal_type = ?")
            sent_params.append(valid_meal)
        sent_row = conn.execute(
            f"""
            SELECT COALESCE(ROUND(AVG(sentiment_score), 2), 0) AS s
            FROM analytics_snapshots
            WHERE {' AND '.join(sent_clauses)} AND total_count > 0
            """,
            sent_params,
        ).fetchone()
        sentiment_avg = float(sent_row["s"]) if sent_row else 0.0

        # Active dates with feedback for date picker hint
        available_dates = [
            r["feedback_date"]
            for r in conn.execute(
                "SELECT DISTINCT feedback_date FROM feedback ORDER BY feedback_date DESC LIMIT 30"
            ).fetchall()
        ]

        return {
            "today_iso": today_iso,
            "selected_date": selected_date,
            "meal_filter": valid_meal,
            "trend_days": trend_days,
            "kpis": {
                "total_students": total_students,
                "total_feedback": total_feedback,
                "overall_avg_rating": overall_avg,
                "today_avg_rating": today_avg,
                "today_feedback_count": today_count,
                "today_delta": today_delta,
                "scope_feedback_count": scope_count,
                "scope_avg_rating": scope_avg,
                "sentiment_score": sentiment_avg,
                "participation_rate": round(
                    min(100.0, (today_count / max(1, total_students * 3)) * 100.0), 1
                ),
            },
            "meal_breakdown": meal_breakdown,
            "today_meals": today_meals,
            "highest_meal": highest_meal,
            "lowest_meal": lowest_meal,
            "charts": {
                "rating_distribution": [distribution[i] for i in range(1, 6)],
                "meal_bar": {
                    "labels": ["Breakfast", "Lunch", "Dinner"],
                    "ratings": [
                        meal_breakdown["breakfast"]["avg_rating"],
                        meal_breakdown["lunch"]["avg_rating"],
                        meal_breakdown["dinner"]["avg_rating"],
                    ],
                    "counts": [
                        meal_breakdown["breakfast"]["count"],
                        meal_breakdown["lunch"]["count"],
                        meal_breakdown["dinner"]["count"],
                    ],
                },
                "trend_line": {
                    "labels": labels,
                    "raw_dates": raw_dates,
                    "avg_ratings": trend_avg,
                    "volumes": trend_vol,
                },
                "meal_comparison": {
                    "labels": labels,
                    "breakfast": comp_breakfast,
                    "lunch": comp_lunch,
                    "dinner": comp_dinner,
                },
            },
            "available_dates": available_dates,
        }
    finally:
        conn.close()


def generate_feedback_csv(
    feedback_date: str | None = None,
    meal_type: str | None = None,
    rating: int | None = None,
    search: str | None = None,
) -> str:
    """Export filtered feedback records as CSV string."""
    rows = get_filtered_feedback(
        feedback_date=feedback_date,
        meal_type=meal_type,
        rating=rating,
        search=search,
        limit=5000,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Date",
            "Meal Type",
            "Rating",
            "Student Name",
            "Roll No",
            "Hostel Block",
            "Meal Plan",
            "Comment",
            "Submitted At",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["feedback_date"],
                r["meal_type"].title(),
                r["rating"],
                r["student_name"],
                r["roll_no"],
                r["hostel_block"],
                r["meal_plan"],
                r["comment"],
                r["created_at"],
            ]
        )
    return buf.getvalue()
