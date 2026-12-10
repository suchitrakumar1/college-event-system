"""Authentication routes for Student and Admin login, signup, and logout."""

import re
from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from mysql.connector import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from config import db_cursor

auth_bp = Blueprint("auth", __name__)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_safe_redirect(target):
    """Allow only relative, same-origin redirect targets."""
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/") and not target.startswith("//")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate a student or administrator."""
    if session.get("user_id"):
        if session.get("user_role") == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("event.index"))

    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not email or not password:
            flash("Please enter both your email address and password.", "danger")
            return render_template("login.html", email=email, next_url=next_url), 400

        with db_cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT id, full_name, email, student_id, department, password_hash, role
                FROM users
                WHERE email = %s
                LIMIT 1
                """,
                (email,),
            )
            user = cursor.fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "danger")
            return render_template("login.html", email=email, next_url=next_url), 401

        csrf_token = session.get("csrf_token")
        session.clear()
        if csrf_token:
            session["csrf_token"] = csrf_token
        session.permanent = True
        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        session["user_email"] = user["email"]
        session["user_role"] = user["role"]
        session["student_id"] = user.get("student_id")
        session["department"] = user.get("department")

        flash(f"Welcome back, {user['full_name']}!", "success")

        if _is_safe_redirect(next_url):
            return redirect(next_url)
        if user["role"] == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("event.index"))

    return render_template("login.html", email="", next_url=next_url)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Register a new student account."""
    if session.get("user_id"):
        return redirect(url_for("event.index"))

    form_data = {
        "full_name": "",
        "email": "",
        "student_id": "",
        "department": "",
        "year_of_study": "",
        "phone": "",
    }

    if request.method == "POST":
        form_data = {
            "full_name": (request.form.get("full_name") or "").strip(),
            "email": (request.form.get("email") or "").strip().lower(),
            "student_id": (request.form.get("student_id") or "").strip().upper(),
            "department": (request.form.get("department") or "").strip(),
            "year_of_study": (request.form.get("year_of_study") or "").strip(),
            "phone": (request.form.get("phone") or "").strip(),
        }
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        errors = []
        if len(form_data["full_name"]) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not EMAIL_REGEX.match(form_data["email"]):
            errors.append("Please enter a valid college email address.")
        if len(form_data["student_id"]) < 3:
            errors.append("Please enter a valid Student ID (at least 3 characters).")
        if not form_data["department"]:
            errors.append("Please select or enter your department.")
        if not form_data["year_of_study"]:
            errors.append("Please select your year of study.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("register.html", form_data=form_data), 400

        password_hash = generate_password_hash(password)

        try:
            with db_cursor(dictionary=True, commit=True) as cursor:
                cursor.execute(
                    "SELECT id, email, student_id FROM users WHERE email = %s OR student_id = %s LIMIT 1",
                    (form_data["email"], form_data["student_id"]),
                )
                existing = cursor.fetchone()
                if existing:
                    if existing["email"] == form_data["email"]:
                        flash("An account with this email already exists.", "danger")
                    else:
                        flash("This Student ID is already registered.", "danger")
                    return render_template("register.html", form_data=form_data), 409

                cursor.execute(
                    """
                    INSERT INTO users (
                        full_name, email, student_id, department,
                        year_of_study, phone, password_hash, role
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'student')
                    """,
                    (
                        form_data["full_name"],
                        form_data["email"],
                        form_data["student_id"],
                        form_data["department"],
                        form_data["year_of_study"],
                        form_data["phone"] or None,
                        password_hash,
                    ),
                )
        except IntegrityError:
            flash("An account with this email or Student ID already exists.", "danger")
            return render_template("register.html", form_data=form_data), 409

        flash("Account created successfully! Please sign in with your credentials.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html", form_data=form_data)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Sign out the current user and clear session data."""
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("event.index"))
