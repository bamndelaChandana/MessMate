"""Meal schedule, current meal detection, and daily-cycle utilities."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from config import Config

DAY_NAMES = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


def get_current_meal_info(now: datetime | None = None) -> dict[str, Any]:
    """Return active meal window metadata based on local server clock."""
    current = now or datetime.now()
    t = current.time()
    active_meal: str | None = None
    next_meal = "breakfast"

    windows = []
    for meal in Config.MEAL_TYPES:
        sh, sm, eh, em = Config.MEAL_META[meal]["window"]
        start_t = time(sh, sm)
        end_t = time(eh, em)
        if start_t <= t <= end_t:
            active_meal = meal
            state = "active"
        elif t < start_t:
            state = "upcoming"
        else:
            state = "served"
        windows.append({"meal": meal, "state": state, "start": start_t, "end": end_t})

    if active_meal is None:
        upcoming = [w for w in windows if w["state"] == "upcoming"]
        next_meal = upcoming[0]["meal"] if upcoming else "breakfast"

    return {
        "today_iso": current.date().isoformat(),
        "day_name": DAY_NAMES[current.weekday()],
        "display_date": current.strftime("%B %d, %Y"),
        "display_time": current.strftime("%I:%M %p"),
        "day_of_week": current.weekday(),
        "active_meal": active_meal,
        "active_label": Config.MEAL_META[active_meal]["label"] if active_meal else "Between Meals",
        "next_meal": next_meal,
        "next_label": Config.MEAL_META[next_meal]["label"],
        "strict_lock": Config.STRICT_MEAL_TIME_LOCK,
        "meal_states": {w["meal"]: w["state"] for w in windows},
    }


def is_meal_submittable(meal_type: str, target_date: str, now: datetime | None = None) -> tuple[bool, str]:
    """Validate whether feedback can be submitted for the requested meal and date."""
    current = now or datetime.now()
    today_iso = current.date().isoformat()

    if meal_type not in Config.MEAL_TYPES:
        return False, "Invalid meal type selected."

    if target_date != today_iso:
        return (
            False,
            f"Feedback is only accepted for today's cycle ({today_iso}). Historical records are read-only.",
        )

    if Config.STRICT_MEAL_TIME_LOCK:
        sh, sm, _eh, _em = Config.MEAL_META[meal_type]["window"]
        if current.time() < time(sh, sm):
            return (
                False,
                f"{Config.MEAL_META[meal_type]['label']} opens at {Config.MEAL_META[meal_type]['display_window'].split('–')[0].strip()}.",
            )

    return True, "Ready for submission."
