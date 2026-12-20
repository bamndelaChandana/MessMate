"""Data-access helpers for students and admins."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from database import get_connection, transaction


def get_student_by_id(student_id: int) -> dict[str, Any] | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, roll_no, name, email, hostel_block, room_no, meal_plan, created_at
            FROM students WHERE id = ?
            """,
            (student_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_student_for_auth(identifier: str) -> dict[str, Any] | None:
    """Lookup student by email or roll number (case-insensitive)."""
    ident = identifier.strip()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, roll_no, name, email, password_hash, hostel_block, room_no, meal_plan, created_at
            FROM students
            WHERE lower(email) = lower(?) OR lower(roll_no) = lower(?)
            """,
            (ident, ident),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_student(
    roll_no: str,
    name: str,
    email: str,
    password_hash: str,
    hostel_block: str = "Block A",
    room_no: str = "101",
    meal_plan: str = "Vegetarian",
) -> int:
    now = datetime.now().isoformat(timespec="seconds")
    with transaction() as conn:
        cur = conn.execute(
            """
            INSERT INTO students (roll_no, name, email, password_hash, hostel_block, room_no, meal_plan, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                roll_no.strip().upper(),
                name.strip(),
                email.strip().lower(),
                password_hash,
                hostel_block.strip(),
                room_no.strip(),
                meal_plan.strip(),
                now,
            ),
        )
        return int(cur.lastrowid)


def update_student_profile(
    student_id: int, hostel_block: str, room_no: str, meal_plan: str
) -> None:
    with transaction() as conn:
        conn.execute(
            """
            UPDATE students
            SET hostel_block = ?, room_no = ?, meal_plan = ?
            WHERE id = ?
            """,
            (hostel_block.strip(), room_no.strip(), meal_plan.strip(), student_id),
        )


def update_student_password(student_id: int, password_hash: str) -> None:
    with transaction() as conn:
        conn.execute(
            "UPDATE students SET password_hash = ? WHERE id = ?",
            (password_hash, student_id),
        )


def get_student_password_hash(student_id: int) -> str | None:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT password_hash FROM students WHERE id = ?", (student_id,)
        ).fetchone()
        return row["password_hash"] if row else None
    finally:
        conn.close()


def get_admin_for_auth(identifier: str) -> dict[str, Any] | None:
    ident = identifier.strip()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, username, name, email, password_hash, role_title, created_at
            FROM admins
            WHERE lower(username) = lower(?) OR lower(email) = lower(?)
            """,
            (ident, ident),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_admin_by_id(admin_id: int) -> dict[str, Any] | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, username, name, email, role_title, created_at
            FROM admins WHERE id = ?
            """,
            (admin_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def count_students() -> int:
    conn = get_connection()
    try:
        return int(conn.execute("SELECT COUNT(*) FROM students").fetchone()[0])
    finally:
        conn.close()
