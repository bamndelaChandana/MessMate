"""Admin dashboard pages, analytics APIs, CSV export, and worker telemetry routes."""

from __future__ import annotations

from datetime import date

from flask import (
    Blueprint,
    Response,
    current_app,
    jsonify,
    render_template,
    request,
    session,
)

from models.feedback_model import (
    get_filtered_feedback,
    get_notifications,
    get_recent_processed_tasks,
    mark_notifications_read,
)
from models.user_model import get_admin_by_id
from services.analytics_service import build_admin_analytics, generate_feedback_csv
from services.meal_service import get_current_meal_info
from services.security import admin_required, is_valid_iso_date, verify_csrf_token

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin/dashboard")
@admin_required
def dashboard():
    admin = get_admin_by_id(int(session["user_id"]))
    if not admin:
        session.clear()
        return render_template("admin_login.html"), 401

    meal_info = get_current_meal_info()
    analytics = build_admin_analytics(selected_date=None, meal_filter=None, trend_days=14)
    recent_feedback = get_filtered_feedback(limit=25)
    notifications = get_notifications("admin", limit=15)
    worker_manager = current_app.extensions.get("worker_manager")
    worker_status = worker_manager.get_status() if worker_manager else {"alive": False, "state": "disabled"}
    tasks = get_recent_processed_tasks(limit=12)

    return render_template(
        "admin_dashboard.html",
        admin=admin,
        meal_info=meal_info,
        analytics=analytics,
        recent_feedback=recent_feedback,
        notifications=notifications,
        unread_count=sum(1 for n in notifications if not n["is_read"]),
        worker_status=worker_status,
        recent_tasks=tasks,
    )


@admin_bp.route("/api/admin/overview")
@admin_required
def api_overview():
    date_param = (request.args.get("date") or "").strip()
    if date_param == "today":
        selected_date = date.today().isoformat()
    elif is_valid_iso_date(date_param):
        selected_date = date_param
    else:
        selected_date = None

    meal = (request.args.get("meal") or "").strip().lower() or None
    if meal not in ("breakfast", "lunch", "dinner"):
        meal = None

    try:
        trend_days = int(request.args.get("days", 14))
    except (TypeError, ValueError):
        trend_days = 14

    rating_param = request.args.get("rating")
    rating_filter = None
    if rating_param and rating_param.isdigit():
        rv = int(rating_param)
        if 1 <= rv <= 5:
            rating_filter = rv

    search = (request.args.get("search") or "").strip() or None

    analytics = build_admin_analytics(
        selected_date=selected_date,
        meal_filter=meal,
        trend_days=trend_days,
    )
    feedback_rows = get_filtered_feedback(
        feedback_date=selected_date,
        meal_type=meal,
        rating=rating_filter,
        search=search,
        limit=100,
    )
    notifications = get_notifications("admin", limit=15)
    worker_manager = current_app.extensions.get("worker_manager")
    worker_status = worker_manager.get_status() if worker_manager else {"alive": False, "state": "disabled"}

    return jsonify(
        {
            "analytics": analytics,
            "feedback": feedback_rows,
            "notifications": notifications,
            "unread_count": sum(1 for n in notifications if not n["is_read"]),
            "worker": worker_status,
        }
    )


@admin_bp.route("/api/admin/worker-status")
@admin_required
def api_worker_status():
    worker_manager = current_app.extensions.get("worker_manager")
    status = worker_manager.get_status() if worker_manager else {"alive": False, "state": "disabled"}
    tasks = get_recent_processed_tasks(limit=20)
    return jsonify({"worker": status, "tasks": tasks})


@admin_bp.route("/api/admin/worker/recompute", methods=["POST"])
@admin_required
def api_worker_recompute():
    if not verify_csrf_token():
        return jsonify({"error": "Invalid CSRF token."}), 403

    data = request.get_json(silent=True) or {}
    target_date = str(data.get("date") or "").strip()
    if target_date and not is_valid_iso_date(target_date):
        target_date = ""

    worker_manager = current_app.extensions.get("worker_manager")
    if worker_manager is None:
        return jsonify({"error": "Analytics worker is unavailable."}), 503

    task_id = worker_manager.enqueue(
        {
            "task_type": "RECOMPUTE_DAILY",
            "feedback_date": target_date or None,
        }
    )
    return jsonify(
        {
            "message": f"Analytics recompute task ({task_id}) queued for background worker.",
            "task_id": task_id,
            "worker": worker_manager.get_status(),
        }
    )


@admin_bp.route("/api/admin/export-csv")
@admin_required
def api_export_csv():
    date_param = (request.args.get("date") or "").strip()
    if date_param == "today":
        selected_date = date.today().isoformat()
    elif is_valid_iso_date(date_param):
        selected_date = date_param
    else:
        selected_date = None

    meal = (request.args.get("meal") or "").strip().lower() or None
    if meal not in ("breakfast", "lunch", "dinner"):
        meal = None

    rating_param = request.args.get("rating")
    rating_filter = int(rating_param) if (rating_param and rating_param.isdigit() and 1 <= int(rating_param) <= 5) else None
    search = (request.args.get("search") or "").strip() or None

    csv_data = generate_feedback_csv(
        feedback_date=selected_date,
        meal_type=meal,
        rating=rating_filter,
        search=search,
    )
    filename_parts = ["messmate_feedback"]
    if selected_date:
        filename_parts.append(selected_date)
    if meal:
        filename_parts.append(meal)
    filename = "_".join(filename_parts) + ".csv"

    return Response(
        csv_data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@admin_bp.route("/api/admin/notifications/read", methods=["POST"])
@admin_required
def api_mark_notifications_read():
    if not verify_csrf_token():
        return jsonify({"error": "Invalid CSRF token."}), 403
    mark_notifications_read("admin")
    return jsonify({"message": "All admin notifications marked as read."})
