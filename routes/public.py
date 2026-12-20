"""Public landing and utility routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, session

from models.feedback_model import get_meal_averages, get_public_platform_stats
from services.meal_service import get_current_meal_info

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def index():
    stats = get_public_platform_stats()
    meal_info = get_current_meal_info()
    today_meals = get_meal_averages(meal_info["today_iso"])
    overall_meals = get_meal_averages()
    return render_template(
        "index.html",
        stats=stats,
        meal_info=meal_info,
        today_meals=today_meals,
        overall_meals=overall_meals,
        current_role=session.get("role"),
    )


@public_bp.route("/api/health")
def health():
    return jsonify({"status": "ok", "app": "MessMate"})
