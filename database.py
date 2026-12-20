"""SQLite database initialization, connection pooling helpers, and demo seeding."""

from __future__ import annotations

import json
import os
import random
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Iterator

from werkzeug.security import generate_password_hash

from config import Config

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    hostel_block TEXT NOT NULL DEFAULT 'Block A',
    room_no TEXT NOT NULL DEFAULT '101',
    meal_plan TEXT NOT NULL DEFAULT 'Vegetarian',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role_title TEXT NOT NULL DEFAULT 'Mess Administrator',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    meal_type TEXT NOT NULL CHECK (meal_type IN ('breakfast', 'lunch', 'dinner')),
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    feedback_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE,
    UNIQUE (student_id, meal_type, feedback_date)
);

CREATE INDEX IF NOT EXISTS idx_feedback_date_meal
    ON feedback (feedback_date, meal_type);

CREATE INDEX IF NOT EXISTS idx_feedback_student_date
    ON feedback (student_id, feedback_date DESC);

CREATE TABLE IF NOT EXISTS processed_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL UNIQUE,
    feedback_id INTEGER,
    task_type TEXT NOT NULL,
    meal_type TEXT,
    feedback_date TEXT,
    worker_pid INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    processing_ms REAL NOT NULL DEFAULT 0.0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    processed_at TEXT NOT NULL,
    FOREIGN KEY (feedback_id) REFERENCES feedback (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_processed_tasks_date
    ON processed_tasks (processed_at DESC);

CREATE TABLE IF NOT EXISTS analytics_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_date TEXT NOT NULL,
    meal_type TEXT NOT NULL CHECK (meal_type IN ('breakfast', 'lunch', 'dinner')),
    total_count INTEGER NOT NULL DEFAULT 0,
    avg_rating REAL NOT NULL DEFAULT 0.0,
    rating_1 INTEGER NOT NULL DEFAULT 0,
    rating_2 INTEGER NOT NULL DEFAULT 0,
    rating_3 INTEGER NOT NULL DEFAULT 0,
    rating_4 INTEGER NOT NULL DEFAULT 0,
    rating_5 INTEGER NOT NULL DEFAULT 0,
    sentiment_score REAL NOT NULL DEFAULT 0.0,
    updated_at TEXT NOT NULL,
    UNIQUE (snapshot_date, meal_type)
);

CREATE TABLE IF NOT EXISTS meal_menus (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
    meal_type TEXT NOT NULL CHECK (meal_type IN ('breakfast', 'lunch', 'dinner')),
    items TEXT NOT NULL,
    calories_kcal INTEGER NOT NULL DEFAULT 550,
    serve_window TEXT NOT NULL,
    UNIQUE (day_of_week, meal_type)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audience TEXT NOT NULL CHECK (audience IN ('admin', 'student')),
    recipient_id INTEGER,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'info',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_notifications_audience
    ON notifications (audience, is_read, created_at DESC);
"""


def _resolve_db_path(db_path: str | None = None) -> str:
    if db_path:
        return db_path
    try:
        from flask import current_app, has_app_context

        if has_app_context() and current_app.config.get("DATABASE_PATH"):
            return str(current_app.config["DATABASE_PATH"])
    except ImportError:
        pass
    return Config.DATABASE_PATH


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Create a configured SQLite connection safe for concurrent reads/writes."""
    path = _resolve_db_path(db_path)
    conn = sqlite3.connect(path, timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 15000;")
    return conn


@contextmanager
def transaction(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager executing an explicit IMMEDIATE SQLite transaction."""
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None, seed: bool = True) -> None:
    """Initialize database schema and optionally populate realistic demo records."""
    target = db_path or Config.DATABASE_PATH
    os.makedirs(os.path.dirname(target), exist_ok=True)
    conn = get_connection(target)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.execute("BEGIN IMMEDIATE;")
        student_count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        admin_count = conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
        menu_count = conn.execute("SELECT COUNT(*) FROM meal_menus").fetchone()[0]

        if menu_count == 0:
            _seed_menus(conn)
        if admin_count == 0:
            _seed_admins(conn)
        if seed and student_count == 0:
            _seed_students_and_feedback(conn)

        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()


def _seed_menus(conn: sqlite3.Connection) -> None:
    weekly_menu = [
        # Monday (0)
        (0, "breakfast", "Masala Dosa, Coconut Chutney, Sambar, Filter Coffee", 480, "7:00 AM – 10:30 AM"),
        (0, "lunch", "Rajma Masala, Steamed Rice, Phulka, Aloo Jeera, Cucumber Raita", 690, "12:00 PM – 3:00 PM"),
        (0, "dinner", "Paneer Butter Masala, Butter Naan, Dal Tadka, Jeera Rice, Gulab Jamun", 760, "7:00 PM – 10:00 PM"),
        # Tuesday (1)
        (1, "breakfast", "Poha with Peanuts, Boiled Sprouts, Banana, Masala Chai", 420, "7:00 AM – 10:30 AM"),
        (1, "lunch", "Chole Masala, Bhature, Jeera Rice, Pickled Onions, Mint Lassi", 740, "12:00 PM – 3:00 PM"),
        (1, "dinner", "Veg Kadhai, Dal Fry, Tandoori Roti, Pulao, Fruit Custard", 680, "7:00 PM – 10:00 PM"),
        # Wednesday (2)
        (2, "breakfast", "Idli Vada, Tomato Chutney, Hot Sambar, Cold Coffee", 460, "7:00 AM – 10:30 AM"),
        (2, "lunch", "Dal Makhani, Paneer Bhurji, Tawa Roti, Lemon Rice, Boondi Raita", 720, "12:00 PM – 3:00 PM"),
        (2, "dinner", "Hyderabadi Veg Dum Biryani, Mirchi Ka Salan, Onion Raita, Roasted Papad", 780, "7:00 PM – 10:00 PM"),
        # Thursday (3)
        (3, "breakfast", "Aloo Paratha, Fresh Curd, Mango Pickle, Ginger Tea", 520, "7:00 AM – 10:30 AM"),
        (3, "lunch", "Sambar Rice, Curd Rice, Mix Veg Poriyal, Appalam, Payasam", 640, "12:00 PM – 3:00 PM"),
        (3, "dinner", "Palak Paneer, Dal Panchmel, Ghee Phulka, Steamed Rice, Kheer", 710, "7:00 PM – 10:00 PM"),
        # Friday (4)
        (4, "breakfast", "Bread Omelette / Veg Sandwich, Cornflakes, Milk, Seasonal Fruit", 450, "7:00 AM – 10:30 AM"),
        (4, "lunch", "Kadhai Paneer, Yellow Dal Tadka, Jeera Rice, Butter Roti, Green Salad", 700, "12:00 PM – 3:00 PM"),
        (4, "dinner", "Chana Masala, Garlic Naan, Veg Fried Rice, Manchurian Gravy, Ice Cream", 790, "7:00 PM – 10:00 PM"),
        # Saturday (5)
        (5, "breakfast", "Rava Upma, Medu Vada, Mint Chutney, Filter Coffee", 470, "7:00 AM – 10:30 AM"),
        (5, "lunch", "Matar Paneer, Mix Dal, Pulao, Chapati, Kachumber Salad, Buttermilk", 680, "12:00 PM – 3:00 PM"),
        (5, "dinner", "Special South Indian Thali, Masala Rice, Rasam, Crispy Vada, Halwa", 750, "7:00 PM – 10:00 PM"),
        # Sunday (6)
        (6, "breakfast", "Chole Puri, Suji Halwa, Sweet Lassi, Masala Chai", 590, "7:00 AM – 10:30 AM"),
        (6, "lunch", "Shahi Paneer, Dal Bukhara, Veg Dum Biryani, Garlic Roti, Raita, Rasmalai", 820, "12:00 PM – 3:00 PM"),
        (6, "dinner", "Light Khichdi, Aloo Gobi, Curd, Papad, Tomato Soup, Brownie", 620, "7:00 PM – 10:00 PM"),
    ]
    conn.executemany(
        """
        INSERT INTO meal_menus (day_of_week, meal_type, items, calories_kcal, serve_window)
        VALUES (?, ?, ?, ?, ?)
        """,
        weekly_menu,
    )


def _seed_admins(conn: sqlite3.Connection) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    admins = [
        (
            "admin",
            "Dr. Rajesh Kulkarni",
            "admin@messmate.edu",
            generate_password_hash("Admin@123"),
            "Chief Mess Administrator",
            now,
        ),
        (
            "warden",
            "Priya Deshmukh",
            "warden@messmate.edu",
            generate_password_hash("Warden@123"),
            "Hostel Warden",
            now,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO admins (username, name, email, password_hash, role_title, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        admins,
    )


def _seed_students_and_feedback(conn: sqlite3.Connection) -> None:
    now = datetime.now()
    today = date.today()
    student_hash = generate_password_hash("Student@123")

    students = [
        ("CS2024001", "Aarav Sharma", "aarav@messmate.edu", student_hash, "Block A", "204", "Vegetarian", (now - timedelta(days=45)).isoformat(timespec="seconds")),
        ("CS2024002", "Diya Nair", "diya@messmate.edu", student_hash, "Block B", "312", "Vegetarian", (now - timedelta(days=44)).isoformat(timespec="seconds")),
        ("CS2024003", "Rohan Verma", "rohan@messmate.edu", student_hash, "Block A", "108", "Non-Vegetarian", (now - timedelta(days=42)).isoformat(timespec="seconds")),
        ("CS2024004", "Ananya Iyer", "ananya@messmate.edu", student_hash, "Block C", "405", "Vegetarian", (now - timedelta(days=40)).isoformat(timespec="seconds")),
        ("CS2024005", "Kabir Malhotra", "kabir@messmate.edu", student_hash, "Block A", "302", "High-Protein", (now - timedelta(days=39)).isoformat(timespec="seconds")),
        ("CS2024006", "Sneha Reddy", "sneha@messmate.edu", student_hash, "Block B", "214", "Vegetarian", (now - timedelta(days=37)).isoformat(timespec="seconds")),
        ("CS2024007", "Vikram Joshi", "vikram@messmate.edu", student_hash, "Block D", "119", "Non-Vegetarian", (now - timedelta(days=35)).isoformat(timespec="seconds")),
        ("CS2024008", "Meera Patel", "meera@messmate.edu", student_hash, "Block C", "209", "Jain", (now - timedelta(days=32)).isoformat(timespec="seconds")),
        ("CS2024009", "Arjun Menon", "arjun@messmate.edu", student_hash, "Block D", "307", "Vegetarian", (now - timedelta(days=30)).isoformat(timespec="seconds")),
        ("CS2024010", "Ishita Gupta", "ishita@messmate.edu", student_hash, "Block B", "115", "Vegetarian", (now - timedelta(days=28)).isoformat(timespec="seconds")),
        ("CS2024011", "Siddharth Rao", "siddharth@messmate.edu", student_hash, "Block A", "411", "High-Protein", (now - timedelta(days=26)).isoformat(timespec="seconds")),
        ("CS2024012", "Kavya Krishnan", "kavya@messmate.edu", student_hash, "Block C", "103", "Vegetarian", (now - timedelta(days=22)).isoformat(timespec="seconds")),
    ]

    conn.executemany(
        """
        INSERT INTO students (roll_no, name, email, password_hash, hostel_block, room_no, meal_plan, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        students,
    )

    student_ids = [r[0] for r in conn.execute("SELECT id FROM students ORDER BY id").fetchall()]

    comments_by_meal = {
        "breakfast": {
            5: [
                "Crispy dosa and hot filter coffee made my morning! Absolute favorite.",
                "Fresh, steaming hot, and served super quickly before 8 AM lecture.",
                "Loved the chutney texture today, felt like home-cooked breakfast.",
                "Generous portion size and spotless serving counter today.",
            ],
            4: [
                "Really good breakfast overall, sambar could use a touch more spice.",
                "Hot and fresh. Arrived around 9 AM and still well-stocked.",
                "Tasty and filling before morning labs. Good job mess team!",
            ],
            3: [
                "Decent meal, though coffee was slightly lukewarm by 9:30 AM.",
                "Average taste today. Portion was fine but chutney felt thin.",
            ],
            2: [
                "Dosa was soggy and cold when I reached at 9:45 AM.",
                "Too oily today and queue moved slowly during rush hour.",
            ],
            1: [
                "Ran out of chutney early and food had gone completely cold.",
            ],
        },
        "lunch": {
            5: [
                "Best lunch this week! Paneer gravy was rich and rotis were soft.",
                "Dal tadka and jeera rice combo tasted amazing. Very hygienic too.",
                "Fresh salad, chilled raita, and piping hot rice. 10/10.",
            ],
            4: [
                "Wholesome and balanced lunch. Loved the fresh cucumber raita.",
                "Good flavor and quick refill of rice trays during peak time.",
                "Rotis stayed soft and dal was well-seasoned today.",
            ],
            3: [
                "Okayish lunch today, curry felt slightly watery and mildly spiced.",
                "Acceptable quality, though seating was crowded around 1 PM.",
            ],
            2: [
                "Salt was noticeably high in the sabzi and rice was overcooked.",
                "Chole was undercooked and bhature absorbed too much oil.",
            ],
            1: [
                "Disappointed today — food was cold and serving line took 20 mins.",
            ],
        },
        "dinner": {
            5: [
                "Incredible biryani tonight! Aromatic saffron rice and awesome raita.",
                "Highlight of the day! Dessert was fresh and portion was generous.",
                "Paneer butter masala and naan tasted straight out of a restaurant.",
            ],
            4: [
                "Warm, comforting dinner after late coding lab. Really appreciated.",
                "Good variety and fresh rotis served straight off the tawa.",
                "Flavors were great; loved having soup/dessert as a bonus.",
            ],
            3: [
                "Good enough for a weekday dinner, nothing extraordinary though.",
                "Gravy was decent but naan got chewy after cooling down.",
            ],
            2: [
                "Too spicy for me today and the rice trays needed earlier refilling.",
                "Menu was repetitive and food lacked freshness past 8:45 PM.",
            ],
            1: [
                "Cold dinner and soggy rotis. Please monitor evening batch heat.",
            ],
        },
    }

    rng = random.Random(42)
    rating_weights = {
        "breakfast": [0.03, 0.08, 0.19, 0.36, 0.34],
        "lunch": [0.05, 0.12, 0.25, 0.33, 0.25],
        "dinner": [0.03, 0.07, 0.16, 0.34, 0.40],
    }
    meal_times = {"breakfast": (8, 15), "lunch": (13, 10), "dinner": (20, 25)}

    positive_words = {"amazing", "best", "crispy", "fresh", "great", "awesome", "loved", "hot", "soft", "tasty", "incredible", "favorite", "comforting", "wholesome", "rich", "highlight", "hygienic"}
    negative_words = {"cold", "soggy", "oily", "watery", "slow", "undercooked", "overcooked", "salt", "disappointed", "spicy", "chewy", "repetitive", "out", "crowded"}

    def calc_sentiment(text: str, rating: int) -> float:
        tokens = set(text.lower().replace(",", "").replace(".", "").replace("!", "").split())
        pos = len(tokens & positive_words)
        neg = len(tokens & negative_words)
        base = (rating - 3) / 2.0  # -1.0 to +1.0
        lex = (pos - neg) * 0.15
        return round(max(-1.0, min(1.0, base * 0.75 + lex)), 2)

    feedback_rows: list[tuple] = []
    snapshot_acc: dict[tuple[str, str], dict] = {}

    # Seed past 13 days + partial today (so Aarav has only breakfast rated today, Diya has 0)
    for days_ago in range(13, -1, -1):
        target_day = today - timedelta(days=days_ago)
        day_str = target_day.isoformat()
        is_today = days_ago == 0

        for meal in ("breakfast", "lunch", "dinner"):
            if is_today:
                if meal == "breakfast":
                    chosen_students = [s for s in student_ids if s != student_ids[1]][:7]
                elif meal == "lunch":
                    # Leave Aarav (0) & Diya (1) open for live demo submission
                    chosen_students = [s for s in student_ids[2:7]]
                else:
                    # Leave dinner mostly open with 3 early demo entries (excluding Aarav & Diya)
                    chosen_students = [s for s in student_ids[3:6]]
            else:
                k = rng.randint(4, 7)
                chosen_students = rng.sample(student_ids, k)

            h_base, m_base = meal_times[meal]
            for sid in chosen_students:
                # Subtle upward trend over the 14 days so line chart tells a realistic story
                weights = list(rating_weights[meal])
                if days_ago < 5:
                    weights[4] += 0.08
                    weights[1] = max(0.02, weights[1] - 0.03)
                elif days_ago > 9:
                    weights[2] += 0.06
                    weights[4] = max(0.15, weights[4] - 0.05)

                rating = rng.choices([1, 2, 3, 4, 5], weights=weights, k=1)[0]
                comment = rng.choice(comments_by_meal[meal][rating])
                ts = datetime.combine(target_day, datetime.min.time()) + timedelta(
                    hours=h_base,
                    minutes=max(0, min(59, m_base + rng.randint(-25, 45))),
                    seconds=rng.randint(0, 59),
                )
                # Ensure timestamps for today never appear in the future
                if is_today and ts > now:
                    ts = now - timedelta(minutes=rng.randint(5, 55))
                created_iso = ts.isoformat(timespec="seconds")
                feedback_rows.append((sid, meal, rating, comment, day_str, created_iso))

                key = (day_str, meal)
                acc = snapshot_acc.setdefault(
                    key,
                    {
                        "count": 0,
                        "sum": 0,
                        "dist": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0},
                        "sent_sum": 0.0,
                        "updated_at": created_iso,
                    },
                )
                acc["count"] += 1
                acc["sum"] += rating
                acc["dist"][rating] += 1
                acc["sent_sum"] += calc_sentiment(comment, rating)
                if created_iso > acc["updated_at"]:
                    acc["updated_at"] = created_iso

    conn.executemany(
        """
        INSERT OR IGNORE INTO feedback (student_id, meal_type, rating, comment, feedback_date, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        feedback_rows,
    )

    # Seed analytics_snapshots matching seeded feedback
    snapshot_rows = []
    for (day_str, meal), acc in sorted(snapshot_acc.items()):
        cnt = acc["count"]
        snapshot_rows.append(
            (
                day_str,
                meal,
                cnt,
                round(acc["sum"] / cnt, 2) if cnt else 0.0,
                acc["dist"][1],
                acc["dist"][2],
                acc["dist"][3],
                acc["dist"][4],
                acc["dist"][5],
                round(acc["sent_sum"] / cnt, 2) if cnt else 0.0,
                acc["updated_at"],
            )
        )
    conn.executemany(
        """
        INSERT OR REPLACE INTO analytics_snapshots
        (snapshot_date, meal_type, total_count, avg_rating, rating_1, rating_2, rating_3, rating_4, rating_5, sentiment_score, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        snapshot_rows,
    )

    # Seed a few historical processed_tasks records for worker console visibility
    sample_fb = conn.execute(
        "SELECT id, meal_type, feedback_date, created_at FROM feedback ORDER BY created_at DESC LIMIT 8"
    ).fetchall()
    seed_pid = os.getpid()
    for idx, row in enumerate(sample_fb):
        summary = json.dumps({"mode": "seed_backfill", "meal_type": row["meal_type"], "synced": True})
        conn.execute(
            """
            INSERT OR IGNORE INTO processed_tasks
            (task_id, feedback_id, task_type, meal_type, feedback_date, worker_pid, status, processing_ms, summary_json, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"seed-{row['id']}-{idx}",
                row["id"],
                "PROCESS_FEEDBACK",
                row["meal_type"],
                row["feedback_date"],
                seed_pid,
                "completed",
                round(rng.uniform(2.4, 9.8), 2),
                summary,
                row["created_at"],
            ),
        )

    # Seed realistic notifications for admin & demo student
    notifs = [
        ("admin", None, "Daily Feedback Cycle Started", f"Fresh cycle opened for {today.isoformat()}. Historical records remain archived for trends.", "info", 0, (now - timedelta(hours=2)).isoformat(timespec="seconds")),
        ("admin", None, "High Breakfast Satisfaction", "Today's breakfast rating is trending strong. Masala Dosa received glowing student reviews.", "success", 0, (now - timedelta(minutes=48)).isoformat(timespec="seconds")),
        ("admin", None, "Watch: Peak-Hour Lunch Queue", "Recent comments mentioned slow tray refills during 1:00 PM lunch rush.", "warning", 0, (now - timedelta(days=1, hours=3)).isoformat(timespec="seconds")),
        ("student", student_ids[0], "Welcome to MessMate!", "Rate today's meals to help improve campus dining quality. Your feedback shapes next week's menu.", "info", 0, (now - timedelta(hours=3)).isoformat(timespec="seconds")),
        ("student", student_ids[0], "Weekend Special Menu Live", "Sunday lunch features Shahi Paneer, Veg Dum Biryani, and Rasmalai!", "success", 0, (now - timedelta(days=1)).isoformat(timespec="seconds")),
    ]
    conn.executemany(
        """
        INSERT INTO notifications (audience, recipient_id, title, message, category, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        notifs,
    )
