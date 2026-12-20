"""Data-access helpers for feedback, menus, notifications, and analytics snapshots."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from database import get_connection, transaction


def submit_feedback(
    student_id: int,
    meal_type: str,
    rating: int,
    comment: str,
    feedback_date: str,
) -> dict[str, Any]:
    """Insert a feedback record atomically. Raises sqlite3.IntegrityError on duplicate."""
    now = datetime.now().isoformat(timespec="seconds")
    with transaction() as conn:
        cur = conn.execute(
            """
            INSERT INTO feedback (student_id, meal_type, rating, comment, feedback_date, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (student_id, meal_type, int(rating), comment.strip(), feedback_date, now),
        )
        feedback_id = int(cur.lastrowid)
    return {
        "id": feedback_id,
        "student_id": student_id,
        "meal_type": meal_type,
        "rating": int(rating),
        "comment": comment.strip(),
        "feedback_date": feedback_date,
        "created_at": now,
    }


def get_student_today_feedback(student_id: int, feedback_date: str) -> dict[str, dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, meal_type, rating, comment, feedback_date, created_at
            FROM feedback
            WHERE student_id = ? AND feedback_date = ?
            """,
            (student_id, feedback_date),
        ).fetchall()
        return {row["meal_type"]: dict(row) for row in rows}
    finally:
        conn.close()


def get_student_history(
    student_id: int,
    meal_type: str | None = None,
    search: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    clauses = ["student_id = ?"]
    params: list[Any] = [student_id]
    if meal_type in ("breakfast", "lunch", "dinner"):
        clauses.append("meal_type = ?")
        params.append(meal_type)
    if search:
        clauses.append("(lower(comment) LIKE ? OR feedback_date LIKE ?)")
        like = f"%{search.strip().lower()}%"
        params.extend([like, like])
    params.append(limit)
    sql = f"""
        SELECT id, meal_type, rating, comment, feedback_date, created_at
        FROM feedback
        WHERE {' AND '.join(clauses)}
        ORDER BY feedback_date DESC, created_at DESC
        LIMIT ?
    """
    conn = get_connection()
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def get_student_stats(student_id: int) -> dict[str, Any]:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT COUNT(*) AS total, COALESCE(AVG(rating), 0) AS avg_given
            FROM feedback WHERE student_id = ?
            """,
            (student_id,),
        ).fetchone()
        fav = conn.execute(
            """
            SELECT meal_type, AVG(rating) AS avg_r, COUNT(*) AS cnt
            FROM feedback
            WHERE student_id = ?
            GROUP BY meal_type
            ORDER BY avg_r DESC, cnt DESC
            LIMIT 1
            """,
            (student_id,),
        ).fetchone()

        # Calculate consecutive-day feedback streak
        dates = [
            r["feedback_date"]
            for r in conn.execute(
                """
                SELECT DISTINCT feedback_date FROM feedback
                WHERE student_id = ?
                ORDER BY feedback_date DESC
                LIMIT 30
                """,
                (student_id,),
            ).fetchall()
        ]
        streak = 0
        if dates:
            cursor = date.today()
            if dates[0] != cursor.isoformat():
                cursor = cursor - timedelta(days=1)
            date_set = set(dates)
            while cursor.isoformat() in date_set:
                streak += 1
                cursor -= timedelta(days=1)

        return {
            "total_submitted": int(row["total"]),
            "avg_rating_given": round(float(row["avg_given"]), 2),
            "favorite_meal": fav["meal_type"] if fav else None,
            "streak_days": streak,
        }
    finally:
        conn.close()


def get_meal_averages(target_date: str | None = None) -> dict[str, dict[str, Any]]:
    """Return avg rating and count per meal, either for a specific date or all time."""
    conn = get_connection()
    try:
        if target_date:
            rows = conn.execute(
                """
                SELECT meal_type, COUNT(*) AS cnt, ROUND(AVG(rating), 2) AS avg_rating
                FROM feedback WHERE feedback_date = ?
                GROUP BY meal_type
                """,
                (target_date,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT meal_type, COUNT(*) AS cnt, ROUND(AVG(rating), 2) AS avg_rating
                FROM feedback
                GROUP BY meal_type
                """
            ).fetchall()
        result = {
            m: {"meal_type": m, "count": 0, "avg_rating": 0.0}
            for m in ("breakfast", "lunch", "dinner")
        }
        for r in rows:
            result[r["meal_type"]] = {
                "meal_type": r["meal_type"],
                "count": int(r["cnt"]),
                "avg_rating": float(r["avg_rating"] or 0.0),
            }
        return result
    finally:
        conn.close()


def get_menu_for_day(day_of_week: int) -> dict[str, dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT day_of_week, meal_type, items, calories_kcal, serve_window
            FROM meal_menus WHERE day_of_week = ?
            """,
            (day_of_week,),
        ).fetchall()
        return {r["meal_type"]: dict(r) for r in rows}
    finally:
        conn.close()


def get_weekly_menu() -> dict[int, dict[str, dict[str, Any]]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT day_of_week, meal_type, items, calories_kcal, serve_window
            FROM meal_menus ORDER BY day_of_week, meal_type
            """
        ).fetchall()
        grouped: dict[int, dict[str, dict[str, Any]]] = {d: {} for d in range(7)}
        for r in rows:
            grouped[r["day_of_week"]][r["meal_type"]] = dict(r)
        return grouped
    finally:
        conn.close()


def get_filtered_feedback(
    feedback_date: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    meal_type: str | None = None,
    rating: int | None = None,
    search: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if feedback_date:
        clauses.append("f.feedback_date = ?")
        params.append(feedback_date)
    else:
        if start_date:
            clauses.append("f.feedback_date >= ?")
            params.append(start_date)
        if end_date:
            clauses.append("f.feedback_date <= ?")
            params.append(end_date)
    if meal_type in ("breakfast", "lunch", "dinner"):
        clauses.append("f.meal_type = ?")
        params.append(meal_type)
    if rating in (1, 2, 3, 4, 5):
        clauses.append("f.rating = ?")
        params.append(rating)
    if search:
        like = f"%{search.strip().lower()}%"
        clauses.append(
            "(lower(f.comment) LIKE ? OR lower(s.name) LIKE ? OR lower(s.roll_no) LIKE ? OR lower(s.hostel_block) LIKE ?)"
        )
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    sql = f"""
        SELECT
            f.id, f.student_id, s.name AS student_name, s.roll_no,
            s.hostel_block, s.meal_plan, f.meal_type, f.rating,
            f.comment, f.feedback_date, f.created_at
        FROM feedback f
        JOIN students s ON s.id = f.student_id
        {where_sql}
        ORDER BY f.feedback_date DESC, f.created_at DESC
        LIMIT ?
    """
    conn = get_connection()
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def get_notifications(
    audience: str, recipient_id: int | None = None, limit: int = 15
) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        if audience == "student" and recipient_id is not None:
            rows = conn.execute(
                """
                SELECT id, title, message, category, is_read, created_at
                FROM notifications
                WHERE audience = 'student' AND (recipient_id = ? OR recipient_id IS NULL)
                ORDER BY created_at DESC LIMIT ?
                """,
                (recipient_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, title, message, category, is_read, created_at
                FROM notifications
                WHERE audience = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (audience, limit),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def mark_notifications_read(audience: str, recipient_id: int | None = None) -> None:
    with transaction() as conn:
        if audience == "student" and recipient_id is not None:
            conn.execute(
                """
                UPDATE notifications SET is_read = 1
                WHERE audience = 'student' AND (recipient_id = ? OR recipient_id IS NULL)
                """,
                (recipient_id,),
            )
        else:
            conn.execute(
                "UPDATE notifications SET is_read = 1 WHERE audience = ?",
                (audience,),
            )


def get_recent_processed_tasks(limit: int = 15) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT task_id, feedback_id, task_type, meal_type, feedback_date,
                   worker_pid, status, processing_ms, summary_json, processed_at
            FROM processed_tasks
            ORDER BY processed_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["summary"] = json.loads(d["summary_json"] or "{}")
            except (ValueError, TypeError):
                d["summary"] = {}
            result.append(d)
        return result
    finally:
        conn.close()


def get_public_platform_stats() -> dict[str, Any]:
    """Summary stats shown on the public landing page."""
    conn = get_connection()
    try:
        students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        total_fb = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        avg_r = conn.execute("SELECT COALESCE(ROUND(AVG(rating), 2), 0) FROM feedback").fetchone()[0]
        tasks = conn.execute("SELECT COUNT(*) FROM processed_tasks").fetchone()[0]
        return {
            "total_students": int(students),
            "total_feedback": int(total_fb),
            "avg_rating": float(avg_r),
            "processed_tasks": int(tasks),
        }
    finally:
        conn.close()
