"""Application configuration for MessMate."""

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get("MESSMATE_SECRET_KEY")
    if env_key:
        return env_key
    secret_file = INSTANCE_DIR / ".secret_key"
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


class Config:
    """Base configuration class."""

    APP_NAME = "MessMate"
    APP_TAGLINE = "Smart Hostel Dining Experience"
    SECRET_KEY = _load_or_create_secret_key()

    # SQLite database path inside instance/
    DATABASE_PATH = os.environ.get(
        "MESSMATE_DB_PATH", str(INSTANCE_DIR / "messmate.db")
    )
    WORKER_LOCK_PATH = str(INSTANCE_DIR / "worker.lock")

    # Session & cookie security
    SESSION_COOKIE_NAME = "messmate_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("MESSMATE_HTTPS", "0") == "1"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8  # 8 hours

    # Meal configuration (24-hour clock tuples: start_hour, start_min, end_hour, end_min)
    MEAL_TYPES = ("breakfast", "lunch", "dinner")
    MEAL_META = {
        "breakfast": {
            "label": "Breakfast",
            "short": "Breakfast",
            "window": (7, 0, 10, 30),
            "display_window": "7:00 AM – 10:30 AM",
            "icon": "sunrise",
            "image": "images/meal-breakfast.jpg",
            "accent": "#22D3EE",
        },
        "lunch": {
            "label": "Lunch",
            "short": "Lunch",
            "window": (12, 0, 15, 0),
            "display_window": "12:00 PM – 3:00 PM",
            "icon": "sun",
            "image": "images/meal-lunch.jpg",
            "accent": "#8B5CF6",
        },
        "dinner": {
            "label": "Dinner",
            "short": "Dinner",
            "window": (19, 0, 22, 0),
            "display_window": "7:00 PM – 10:00 PM",
            "icon": "moon",
            "image": "images/meal-dinner.jpg",
            "accent": "#F59E0B",
        },
    }

    # Strict time-window lock for meal submission:
    # - Date is ALWAYS strictly enforced to today's date (server-side).
    # - When False (default for smooth demos/interviews at any hour), students can rate
    #   any of today's three meals while seeing which meal window is currently active.
    # - Set MESSMATE_STRICT_MEAL_LOCK=1 to restrict ratings strictly to started windows.
    STRICT_MEAL_TIME_LOCK = os.environ.get("MESSMATE_STRICT_MEAL_LOCK", "0") == "1"

    # Feedback validation limits
    MAX_COMMENT_LENGTH = 500
    MIN_RATING = 1
    MAX_RATING = 5

    # Low-rating alert threshold (triggers admin notification via analytics worker)
    LOW_RATING_ALERT_THRESHOLD = 3.0

    # Multiprocessing analytics worker settings
    ENABLE_ANALYTICS_WORKER = os.environ.get("MESSMATE_ENABLE_WORKER", "1") == "1"
    WORKER_POLL_TIMEOUT = 1.0
    WORKER_SHUTDOWN_TIMEOUT = 5.0
    LOW_RATING_SINGLE_ALERT = 1
