"""Authentication routes for students and administrators."""

from __future__ import annotations

import sqlite3

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from models.user_model import (
    create_student,
    get_admin_for_auth,
    get_student_for_auth,
)
from services.security import is_valid_email, is_valid_roll_no, verify_csrf_token

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/student/login", methods=["GET", "POST"])
def student_login():
    if session.get("role") == "student" and session.get("user_id"):
        return redirect(url_for("student.dashboard"))

    if request.method == "POST":
        if not verify_csrf_token():
            flash("Session expired or invalid security token. Please try again.", "danger")
            return render_template("student_login.html"), 400

        identifier = (request.form.get("identifier") or "").strip()
        password = request.form.get("password") or ""

        if not identifier or not password:
            flash("Please enter your email/roll number and password.", "danger")
            return render_template("student_login.html", identifier=identifier), 400

        student = get_student_for_auth(identifier)
        if not student or not check_password_hash(student["password_hash"], password):
            flash("Invalid credentials. Please check your email/roll number and password.", "danger")
            return render_template("student_login.html", identifier=identifier), 401

        session.clear()
        session.permanent = True
        session["role"] = "student"
        session["user_id"] = student["id"]
        session["user_name"] = student["name"]
        session["roll_no"] = student["roll_no"]
        flash(f"Welcome back, {student['name'].split()[0]}!", "success")
        return redirect(url_for("student.dashboard"))

    return render_template("student_login.html")


@auth_bp.route("/student/register", methods=["GET", "POST"])
def student_register():
    if session.get("role") == "student" and session.get("user_id"):
        return redirect(url_for("student.dashboard"))

    form_data: dict[str, str] = {}
    if request.method == "POST":
        if not verify_csrf_token():
            flash("Invalid security token. Please retry.", "danger")
            return render_template("student_register.html", form_data=form_data), 400

        roll_no = (request.form.get("roll_no") or "").strip().upper()
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        hostel_block = (request.form.get("hostel_block") or "Block A").strip()
        room_no = (request.form.get("room_no") or "").strip()
        meal_plan = (request.form.get("meal_plan") or "Vegetarian").strip()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        form_data = {
            "roll_no": roll_no,
            "name": name,
            "email": email,
            "hostel_block": hostel_block,
            "room_no": room_no,
            "meal_plan": meal_plan,
        }

        errors = []
        if len(name) < 2 or len(name) > 80:
            errors.append("Please enter your full name (2–80 characters).")
        if not is_valid_roll_no(roll_no):
            errors.append("Roll number must be 4–20 alphanumeric characters.")
        if not is_valid_email(email):
            errors.append("Please provide a valid email address.")
        if not room_no or len(room_no) > 12:
            errors.append("Please enter a valid room number.")
        if hostel_block not in ("Block A", "Block B", "Block C", "Block D"):
            hostel_block = "Block A"
        if meal_plan not in ("Vegetarian", "Non-Vegetarian", "Jain", "High-Protein"):
            meal_plan = "Vegetarian"
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm:
            errors.append("Passwords do not match.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("student_register.html", form_data=form_data), 400

        try:
            student_id = create_student(
                roll_no=roll_no,
                name=name,
                email=email,
                password_hash=generate_password_hash(password),
                hostel_block=hostel_block,
                room_no=room_no,
                meal_plan=meal_plan,
            )
        except sqlite3.IntegrityError:
            flash("An account with that roll number or email already exists.", "danger")
            return render_template("student_register.html", form_data=form_data), 409

        session.clear()
        session.permanent = True
        session["role"] = "student"
        session["user_id"] = student_id
        session["user_name"] = name
        session["roll_no"] = roll_no
        flash("Account created successfully! Welcome to MessMate.", "success")
        return redirect(url_for("student.dashboard"))

    return render_template("student_register.html", form_data=form_data)


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("role") == "admin" and session.get("user_id"):
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        if not verify_csrf_token():
            flash("Session expired or invalid security token. Please try again.", "danger")
            return render_template("admin_login.html"), 400

        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not username or not password:
            flash("Please enter your administrator username and password.", "danger")
            return render_template("admin_login.html", username=username), 400

        admin = get_admin_for_auth(username)
        if not admin or not check_password_hash(admin["password_hash"], password):
            flash("Invalid administrator credentials.", "danger")
            return render_template("admin_login.html", username=username), 401

        session.clear()
        session.permanent = True
        session["role"] = "admin"
        session["user_id"] = admin["id"]
        session["user_name"] = admin["name"]
        session["role_title"] = admin["role_title"]
        flash(f"Signed in as {admin['role_title']}.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin_login.html")


@auth_bp.route("/logout", methods=["POST", "GET"])
def logout():
    role = session.get("role")
    session.clear()
    flash("You have been signed out safely.", "info")
    if role == "admin":
        return redirect(url_for("auth.admin_login"))
    return redirect(url_for("public.index"))
