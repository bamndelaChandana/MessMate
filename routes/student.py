"""Student dashboard pages and JSON APIs."""

from __future__ import annotations

import sqlite3

from flask import Blueprint, current_app, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from models.feedback_model import (
    get_meal_averages,
    get_menu_for_day,
    get_notifications,
    get_student_history,
    get_student_stats,
    get_student_today_feedback,
    get_weekly_menu,
    mark_notifications_read,
    submit_feedback,
)
from models.user_model import (
    get_student_by_id,
    get_student_password_hash,
    update_student_password,
    update_student_profile,
)
from services.meal_service import DAY_NAMES, get_current_meal_info, is_meal_submittable
from services.security import student_required, verify_csrf_token

student_bp = Blueprint("student", __name__)


@student_bp.route("/student/dashboard")
@student_required
def dashboard():
    student_id = int(session["user_id"])
    student = get_student_by_id(student_id)
    if not student:
        session.clear()
        return render_template("student_login.html"), 401

    meal_info = get_current_meal_info()
    today_menu = get_menu_for_day(meal_info["day_of_week"])
    weekly_menu = get_weekly_menu()
    today_submissions = get_student_today_feedback(student_id, meal_info["today_iso"])
    meal_averages_today = get_meal_averages(meal_info["today_iso"])
    meal_averages_overall = get_meal_averages()
    student_stats = get_student_stats(student_id)
    history = get_student_history(student_id, limit=30)
    notifications = get_notifications("student", student_id, limit=10)

    # Overall mess satisfaction score across all meals
    rated_all = [v["avg_rating"] for v in meal_averages_overall.values() if v["count"] > 0]
    mess_score = round(sum(rated_all) / len(rated_all), 2) if rated_all else 0.0

    meals_payload = []
    for m in Config.MEAL_TYPES:
        meta = Config.MEAL_META[m]
        allowed, reason = is_meal_submittable(m, meal_info["today_iso"])
        meals_payload.append(
            {
                "key": m,
                "label": meta["label"],
                "icon": meta["icon"],
                "image": meta["image"],
                "accent": meta["accent"],
                "display_window": meta["display_window"],
                "state": meal_info["meal_states"][m],
                "is_active": meal_info["active_meal"] == m,
                "menu": today_menu.get(m, {}),
                "submitted": today_submissions.get(m),
                "today_avg": meal_averages_today[m]["avg_rating"],
                "today_count": meal_averages_today[m]["count"],
                "overall_avg": meal_averages_overall[m]["avg_rating"],
                "can_submit": allowed and (m not in today_submissions),
                "lock_reason": reason if not allowed else "",
            }
        )

    return render_template(
        "student_dashboard.html",
        student=student,
        meal_info=meal_info,
        meals=meals_payload,
        weekly_menu=weekly_menu,
        day_names=DAY_NAMES,
        student_stats=student_stats,
        mess_score=mess_score,
        today_submitted_count=len(today_submissions),
        history=history,
        notifications=notifications,
        unread_count=sum(1 for n in notifications if not n["is_read"]),
        meal_averages_overall=meal_averages_overall,
    )


@student_bp.route("/api/student/feedback", methods=["POST"])
@student_required
def api_submit_feedback():
    if not verify_csrf_token():
        return jsonify({"error": "Invalid CSRF token. Please refresh the page."}), 403

    data = request.get_json(silent=True) or {}
    meal_type = str(data.get("meal_type") or "").strip().lower()
    comment = str(data.get("comment") or "").strip()
    meal_info = get_current_meal_info()
    target_date = str(data.get("feedback_date") or meal_info["today_iso"]).strip()

    try:
        rating = int(data.get("rating", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Rating must be a number between 1 and 5."}), 400

    if not (Config.MIN_RATING <= rating <= Config.MAX_RATING):
        return jsonify({"error": "Please select a star rating between 1 and 5."}), 400

    if len(comment) > Config.MAX_COMMENT_LENGTH:
        return jsonify({"error": f"Comment must be {Config.MAX_COMMENT_LENGTH} characters or fewer."}), 400

    allowed, reason = is_meal_submittable(meal_type, target_date)
    if not allowed:
        return jsonify({"error": reason}), 400

    student_id = int(session["user_id"])
    try:
        record = submit_feedback(
            student_id=student_id,
            meal_type=meal_type,
            rating=rating,
            comment=comment,
            feedback_date=target_date,
        )
    except sqlite3.IntegrityError:
        return (
            jsonify(
                {
                    "error": f"You have already submitted feedback for {meal_type.title()} today ({target_date})."
                }
            ),
            409,
        )

    # Enqueue background analytics task onto multiprocessing.Queue
    worker_manager = current_app.extensions.get("worker_manager")
    task_id = None
    if worker_manager is not None:
        task_id = worker_manager.enqueue(
            {
                "task_type": "PROCESS_FEEDBACK",
                "feedback_id": record["id"],
                "meal_type": meal_type,
                "rating": rating,
                "feedback_date": target_date,
            }
        )

    today_avg = get_meal_averages(target_date)
    overall_avg = get_meal_averages()
    rated_all = [v["avg_rating"] for v in overall_avg.values() if v["count"] > 0]
    mess_score = round(sum(rated_all) / len(rated_all), 2) if rated_all else 0.0
    stats = get_student_stats(student_id)
    today_done = len(get_student_today_feedback(student_id, target_date))

    return (
        jsonify(
            {
                "message": f"Thank you! Your {meal_type.title()} feedback has been recorded.",
                "feedback": record,
                "worker_task_id": task_id,
                "meal_today_avg": today_avg[meal_type]["avg_rating"],
                "meal_today_count": today_avg[meal_type]["count"],
                "overall_meals": overall_avg,
                "mess_score": mess_score,
                "student_stats": stats,
                "today_submitted_count": today_done,
            }
        ),
        201,
    )


@student_bp.route("/api/student/history")
@student_required
def api_history():
    student_id = int(session["user_id"])
    meal = (request.args.get("meal") or "").strip().lower() or None
    search = (request.args.get("search") or "").strip() or None
    items = get_student_history(student_id, meal_type=meal, search=search, limit=100)
    return jsonify({"items": items, "count": len(items)})


@student_bp.route("/api/student/profile", methods=["POST"])
@student_required
def api_update_profile():
    if not verify_csrf_token():
        return jsonify({"error": "Invalid CSRF token."}), 403

    student_id = int(session["user_id"])
    data = request.get_json(silent=True) or {}
    hostel_block = str(data.get("hostel_block") or "Block A").strip()
    room_no = str(data.get("room_no") or "").strip()
    meal_plan = str(data.get("meal_plan") or "Vegetarian").strip()

    if hostel_block not in ("Block A", "Block B", "Block C", "Block D"):
        return jsonify({"error": "Please choose a valid hostel block."}), 400
    if not room_no or len(room_no) > 12:
        return jsonify({"error": "Please enter a valid room number."}), 400
    if meal_plan not in ("Vegetarian", "Non-Vegetarian", "Jain", "High-Protein"):
        return jsonify({"error": "Please choose a valid meal plan."}), 400

    update_student_profile(student_id, hostel_block, room_no, meal_plan)
    return jsonify(
        {
            "message": "Profile updated successfully.",
            "student": get_student_by_id(student_id),
        }
    )


@student_bp.route("/api/student/password", methods=["POST"])
@student_required
def api_change_password():
    if not verify_csrf_token():
        return jsonify({"error": "Invalid CSRF token."}), 403

    student_id = int(session["user_id"])
    data = request.get_json(silent=True) or {}
    current_pw = str(data.get("current_password") or "")
    new_pw = str(data.get("new_password") or "")

    stored_hash = get_student_password_hash(student_id)
    if not stored_hash or not check_password_hash(stored_hash, current_pw):
        return jsonify({"error": "Current password is incorrect."}), 400
    if len(new_pw) < 6:
        return jsonify({"error": "New password must be at least 6 characters."}), 400

    update_student_password(student_id, generate_password_hash(new_pw))
    return jsonify({"message": "Password changed successfully."})


@student_bp.route("/api/student/notifications/read", methods=["POST"])
@student_required
def api_mark_notifications_read():
    if not verify_csrf_token():
        return jsonify({"error": "Invalid CSRF token."}), 403
    mark_notifications_read("student", int(session["user_id"]))
    return jsonify({"message": "All notifications marked as read."})
