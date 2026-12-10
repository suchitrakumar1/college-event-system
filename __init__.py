"""Shared route decorators, request helpers, and formatting utilities."""

from datetime import date, datetime, time, timedelta
from functools import wraps

from flask import flash, jsonify, redirect, request, session, url_for


def is_ajax_request():
    """Return True if the current request expects a JSON response."""
    return (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or request.is_json
        or request.accept_mimetypes.best == "application/json"
    )


def login_required(view):
    """Ensure the user is authenticated before accessing a route."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            if is_ajax_request():
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": "Please sign in to continue.",
                            "redirect": url_for("auth.login", next=request.path),
                        }
                    ),
                    401,
                )
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def admin_required(view):
    """Ensure the authenticated user has the 'admin' role."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            if is_ajax_request():
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": "Administrator sign-in required.",
                            "redirect": url_for("auth.login", next=request.path),
                        }
                    ),
                    401,
                )
            flash("Please sign in as an administrator.", "warning")
            return redirect(url_for("auth.login", next=request.path))

        if session.get("user_role") != "admin":
            if is_ajax_request():
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": "You do not have permission to perform this action.",
                        }
                    ),
                    403,
                )
            flash("Administrator access is required for that page.", "danger")
            return redirect(url_for("event.index"))
        return view(*args, **kwargs)

    return wrapped_view


def normalize_time_str(value):
    """Convert MySQL TIME (timedelta/time/str) into 'HH:MM' 24-hour string."""
    if value is None:
        return ""
    if isinstance(value, timedelta):
        total_seconds = int(value.total_seconds())
        hours = (total_seconds // 3600) % 24
        minutes = (total_seconds % 3600) // 60
        return f"{hours:02d}:{minutes:02d}"
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, str):
        parts = value.split(":")
        if len(parts) >= 2:
            return f"{int(parts[0]):02d}:{int(parts[1]):02d}"
    return str(value)


def format_time_12h(value):
    """Format MySQL TIME (timedelta/time/str) as '09:00 AM'."""
    hhmm = normalize_time_str(value)
    if not hhmm:
        return ""
    parsed = datetime.strptime(hhmm, "%H:%M")
    return parsed.strftime("%I:%M %p").lstrip("0")


def format_date_str(value):
    """Format DATE/datetime/str into ISO 'YYYY-MM-DD'."""
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    return str(value)


def format_date_display(value):
    """Format DATE/datetime/str into readable 'Jan 22, 2027'."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%b %d, %Y")
    if isinstance(value, date):
        return value.strftime("%b %d, %Y")
    try:
        parsed = datetime.strptime(str(value)[:10], "%Y-%m-%d")
        return parsed.strftime("%b %d, %Y")
    except ValueError:
        return str(value)


def serialize_event(row):
    """Normalize an event database row for templates and JSON responses."""
    confirmed = int(row.get("confirmed_count") or 0)
    waitlisted = int(row.get("waitlisted_count") or 0)
    max_capacity = int(row.get("max_capacity") or 0)
    seats_left = max(0, max_capacity - confirmed)
    occupancy_pct = min(100, round((confirmed / max_capacity) * 100)) if max_capacity > 0 else 0

    deadline = row.get("registration_deadline")
    deadline_passed = False
    deadline_iso = ""
    deadline_display = ""
    if isinstance(deadline, datetime):
        deadline_passed = datetime.now() > deadline
        deadline_iso = deadline.strftime("%Y-%m-%dT%H:%M")
        deadline_display = deadline.strftime("%b %d, %Y at %I:%M %p").lstrip("0")
    elif isinstance(deadline, str) and deadline.strip():
        try:
            parsed_dl = datetime.fromisoformat(deadline.replace(" ", "T"))
            deadline_passed = datetime.now() > parsed_dl
            deadline_iso = parsed_dl.strftime("%Y-%m-%dT%H:%M")
            deadline_display = parsed_dl.strftime("%b %d, %Y at %I:%M %p").lstrip("0")
        except ValueError:
            deadline_iso = deadline
            deadline_display = deadline

    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "category": row["category"],
        "event_date": format_date_str(row["event_date"]),
        "event_date_display": format_date_display(row["event_date"]),
        "start_time": normalize_time_str(row["start_time"]),
        "end_time": normalize_time_str(row["end_time"]),
        "start_time_display": format_time_12h(row["start_time"]),
        "end_time_display": format_time_12h(row["end_time"]),
        "venue": row["venue"],
        "organizer": row["organizer"],
        "max_capacity": max_capacity,
        "confirmed_count": confirmed,
        "waitlisted_count": waitlisted,
        "seats_left": seats_left,
        "occupancy_pct": occupancy_pct,
        "is_full": seats_left == 0,
        "registration_deadline": deadline_iso,
        "registration_deadline_display": deadline_display,
        "deadline_passed": deadline_passed,
        "status": row["status"],
        "is_featured": bool(row.get("is_featured", False)),
        "user_reg_status": row.get("user_reg_status"),
    }


from .auth_routes import auth_bp  # noqa: E402
from .event_routes import event_bp  # noqa: E402
from .admin_routes import admin_bp  # noqa: E402

__all__ = [
    "auth_bp",
    "event_bp",
    "admin_bp",
    "login_required",
    "admin_required",
    "is_ajax_request",
    "serialize_event",
    "format_date_display",
    "format_time_12h",
]
