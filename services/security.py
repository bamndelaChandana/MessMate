"""Authentication, RBAC decorators, CSRF token helpers, and input validation."""

from __future__ import annotations

import hmac
import re
import secrets
from functools import wraps
from typing import Callable

from flask import flash, jsonify, redirect, request, session, url_for

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
ROLL_RE = re.compile(r"^[A-Za-z0-9\-/]{4,20}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def get_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def verify_csrf_token() -> bool:
    expected = session.get("_csrf_token")
    if not expected:
        return False
    provided = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
        or ""
    )
    return bool(provided) and hmac.compare_digest(str(expected), str(provided))


def _is_api_request() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def student_required(view: Callable) -> Callable:
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("role") != "student" or not session.get("user_id"):
            if _is_api_request():
                return jsonify({"error": "Student authentication required."}), 401
            flash("Please sign in as a student to access that page.", "warning")
            return redirect(url_for("auth.student_login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable) -> Callable:
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin" or not session.get("user_id"):
            if _is_api_request():
                return jsonify({"error": "Administrator authentication required."}), 401
            flash("Please sign in with administrator credentials.", "warning")
            return redirect(url_for("auth.admin_login"))
        return view(*args, **kwargs)

    return wrapped


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email.strip()))


def is_valid_roll_no(roll_no: str) -> bool:
    return bool(ROLL_RE.match(roll_no.strip()))


def is_valid_iso_date(value: str | None) -> bool:
    return bool(value and ISO_DATE_RE.match(value.strip()))
