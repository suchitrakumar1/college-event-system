"""Administrator routes for event CRUD, participant inspection, and CSV export."""

import csv
from datetime import datetime
import io

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, session, url_for

from config import Config, db_cursor, get_db_connection
from routes import admin_required, serialize_event

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _parse_event_payload(form):
    """Validate and normalize event form fields, returning (data, errors)."""
    title = (form.get("title") or "").strip()
    description = (form.get("description") or "").strip()
    category = (form.get("category") or "").strip()
    event_date = (form.get("event_date") or "").strip()
    start_time = (form.get("start_time") or "").strip()
    end_time = (form.get("end_time") or "").strip()
    venue = (form.get("venue") or "").strip()
    organizer = (form.get("organizer") or "").strip()
    max_capacity_raw = (form.get("max_capacity") or "").strip()
    deadline_raw = (form.get("registration_deadline") or "").strip()
    status = (form.get("status") or "upcoming").strip().lower()
    is_featured = form.get("is_featured") in ("1", "true", "on", "yes", True)

    errors = []
    if len(title) < 3:
        errors.append("Event title must be at least 3 characters.")
    if len(description) < 10:
        errors.append("Description must be at least 10 characters.")
    if category not in Config.EVENT_CATEGORIES:
        errors.append("Please select a valid event category.")
    if status not in Config.EVENT_STATUSES:
        errors.append("Please select a valid event status.")
    if not venue:
        errors.append("Venue is required.")
    if not organizer:
        errors.append("Organizer is required.")

    try:
        datetime.strptime(event_date, "%Y-%m-%d")
    except ValueError:
        errors.append("Please provide a valid event date (YYYY-MM-DD).")

    parsed_start = parsed_end = None
    try:
        parsed_start = datetime.strptime(start_time[:5], "%H:%M")
    except ValueError:
        errors.append("Please provide a valid start time.")

    try:
        parsed_end = datetime.strptime(end_time[:5], "%H:%M")
    except ValueError:
        errors.append("Please provide a valid end time.")

    if parsed_start and parsed_end and parsed_end <= parsed_start:
        errors.append("End time must be after start time.")

    try:
        max_capacity = int(max_capacity_raw)
        if max_capacity < 1 or max_capacity > 100000:
            errors.append("Maximum capacity must be between 1 and 100,000.")
    except ValueError:
        max_capacity = 0
        errors.append("Maximum capacity must be a valid integer.")

    deadline_dt = None
    if deadline_raw:
        try:
            deadline_dt = datetime.fromisoformat(deadline_raw.replace(" ", "T"))
        except ValueError:
            errors.append("Registration deadline format is invalid.")

    data = {
        "title": title,
        "description": description,
        "category": category,
        "event_date": event_date,
        "start_time": start_time[:5] + ":00" if len(start_time) == 5 else start_time,
        "end_time": end_time[:5] + ":00" if len(end_time) == 5 else end_time,
        "venue": venue,
        "organizer": organizer,
        "max_capacity": max_capacity,
        "registration_deadline": deadline_dt.strftime("%Y-%m-%d %H:%M:%S") if deadline_dt else None,
        "status": status,
        "is_featured": 1 if is_featured else 0,
    }
    return data, errors


def _safe_csv_cell(value):
    """Neutralize spreadsheet formula injection when exporting CSV cells."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@admin_bp.route("/")
@admin_required
def dashboard():
    """Render the administrator dashboard with KPIs and event management table."""
    with db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                e.*,
                COALESCE(SUM(CASE WHEN r.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS confirmed_count,
                COALESCE(SUM(CASE WHEN r.status = 'waitlisted' THEN 1 ELSE 0 END), 0) AS waitlisted_count
            FROM events e
            LEFT JOIN registrations r ON r.event_id = e.id
            GROUP BY e.id
            ORDER BY e.event_date DESC, e.start_time ASC
            """
        )
        event_rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM events) AS total_events,
                (SELECT COUNT(*) FROM events WHERE status IN ('upcoming', 'ongoing')) AS active_events,
                (SELECT COUNT(*) FROM registrations WHERE status = 'confirmed') AS total_confirmed,
                (SELECT COUNT(*) FROM users WHERE role = 'student') AS total_students
            """
        )
        stats = cursor.fetchone() or {}

    events = [serialize_event(row) for row in event_rows]
    return render_template(
        "admin_dashboard.html",
        events=events,
        stats=stats,
        categories=Config.EVENT_CATEGORIES,
        statuses=Config.EVENT_STATUSES,
    )


@admin_bp.route("/events/create", methods=["POST"])
@admin_required
def create_event():
    """Create a new college event."""
    data, errors = _parse_event_payload(request.form)
    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("admin.dashboard"))

    with db_cursor(dictionary=True, commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO events (
                title, description, category, event_date, start_time, end_time,
                venue, organizer, max_capacity, registration_deadline,
                status, is_featured, created_by
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                data["title"],
                data["description"],
                data["category"],
                data["event_date"],
                data["start_time"],
                data["end_time"],
                data["venue"],
                data["organizer"],
                data["max_capacity"],
                data["registration_deadline"],
                data["status"],
                data["is_featured"],
                session["user_id"],
            ),
        )

    flash(f"Event '{data['title']}' created successfully.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/events/<int:event_id>/json")
@admin_required
def get_event_json(event_id):
    """Return single event metadata as JSON to populate the Edit modal."""
    with db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                e.*,
                COALESCE(SUM(CASE WHEN r.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS confirmed_count,
                COALESCE(SUM(CASE WHEN r.status = 'waitlisted' THEN 1 ELSE 0 END), 0) AS waitlisted_count
            FROM events e
            LEFT JOIN registrations r ON r.event_id = e.id
            WHERE e.id = %s
            GROUP BY e.id
            """,
            (event_id,),
        )
        row = cursor.fetchone()

    if not row:
        return jsonify({"ok": False, "error": "Event not found."}), 404

    return jsonify({"ok": True, "event": serialize_event(row)})


@admin_bp.route("/events/<int:event_id>/edit", methods=["POST"])
@admin_required
def edit_event(event_id):
    """Update an existing event's details."""
    data, errors = _parse_event_payload(request.form)
    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("admin.dashboard"))

    with db_cursor(dictionary=True, commit=True) as cursor:
        cursor.execute("SELECT id FROM events WHERE id = %s", (event_id,))
        if not cursor.fetchone():
            flash("Event not found.", "danger")
            return redirect(url_for("admin.dashboard"))

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM registrations WHERE event_id = %s AND status = 'confirmed'",
            (event_id,),
        )
        confirmed_count = int(cursor.fetchone()["cnt"])
        if data["max_capacity"] < confirmed_count:
            flash(
                f"Cannot reduce capacity to {data['max_capacity']}: {confirmed_count} students are already confirmed.",
                "danger",
            )
            return redirect(url_for("admin.dashboard"))

        cursor.execute(
            """
            UPDATE events
            SET
                title = %s,
                description = %s,
                category = %s,
                event_date = %s,
                start_time = %s,
                end_time = %s,
                venue = %s,
                organizer = %s,
                max_capacity = %s,
                registration_deadline = %s,
                status = %s,
                is_featured = %s
            WHERE id = %s
            """,
            (
                data["title"],
                data["description"],
                data["category"],
                data["event_date"],
                data["start_time"],
                data["end_time"],
                data["venue"],
                data["organizer"],
                data["max_capacity"],
                data["registration_deadline"],
                data["status"],
                data["is_featured"],
                event_id,
            ),
        )

    flash(f"Event '{data['title']}' updated successfully.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/events/<int:event_id>/delete", methods=["POST"])
@admin_required
def delete_event(event_id):
    """Delete an event and its associated registrations."""
    with db_cursor(dictionary=True, commit=True) as cursor:
        cursor.execute("SELECT title FROM events WHERE id = %s", (event_id,))
        event = cursor.fetchone()
        if not event:
            flash("Event not found.", "warning")
            return redirect(url_for("admin.dashboard"))

        cursor.execute("DELETE FROM events WHERE id = %s", (event_id,))

    flash(f"Event '{event['title']}' has been deleted.", "info")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/events/<int:event_id>/participants")
@admin_required
def event_participants(event_id):
    """Return the participant roster for an event as JSON."""
    with db_cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT id, title, max_capacity, event_date, venue FROM events WHERE id = %s",
            (event_id,),
        )
        event = cursor.fetchone()
        if not event:
            return jsonify({"ok": False, "error": "Event not found."}), 404

        cursor.execute(
            """
            SELECT
                r.id AS reg_id,
                r.status,
                r.notes,
                r.registered_at,
                u.full_name,
                u.email,
                u.student_id,
                u.department,
                u.year_of_study,
                u.phone
            FROM registrations r
            INNER JOIN users u ON u.id = r.user_id
            WHERE r.event_id = %s
            ORDER BY FIELD(r.status, 'confirmed', 'waitlisted', 'cancelled'), r.registered_at ASC
            """,
            (event_id,),
        )
        rows = cursor.fetchall()

    participants = []
    for p in rows:
        reg_at = p["registered_at"]
        participants.append(
            {
                "reg_id": p["reg_id"],
                "full_name": p["full_name"],
                "email": p["email"],
                "student_id": p["student_id"] or "N/A",
                "department": p["department"] or "—",
                "year_of_study": p["year_of_study"] or "—",
                "phone": p["phone"] or "—",
                "status": p["status"],
                "notes": p["notes"] or "",
                "registered_at": (
                    reg_at.strftime("%Y-%m-%d %H:%M") if isinstance(reg_at, datetime) else str(reg_at)
                ),
            }
        )

    return jsonify(
        {
            "ok": True,
            "event": {
                "id": event["id"],
                "title": event["title"],
                "max_capacity": int(event["max_capacity"]),
                "venue": event["venue"],
            },
            "participants": participants,
        }
    )


@admin_bp.route("/registrations/<int:reg_id>/status", methods=["POST"])
@admin_required
def update_registration_status(reg_id):
    """Allow an administrator to update a participant's registration status."""
    payload = request.get_json(silent=True) or request.form
    new_status = (payload.get("status") or "").strip().lower()
    if new_status not in Config.REGISTRATION_STATUSES:
        return jsonify({"ok": False, "error": "Invalid registration status."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute(
            "SELECT id, event_id, status FROM registrations WHERE id = %s FOR UPDATE",
            (reg_id,),
        )
        reg = cursor.fetchone()
        if not reg:
            conn.rollback()
            return jsonify({"ok": False, "error": "Registration record not found."}), 404

        cursor.execute(
            "SELECT max_capacity FROM events WHERE id = %s FOR UPDATE",
            (reg["event_id"],),
        )
        event = cursor.fetchone()

        if new_status == "confirmed" and reg["status"] != "confirmed":
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM registrations WHERE event_id = %s AND status = 'confirmed'",
                (reg["event_id"],),
            )
            confirmed_cnt = int(cursor.fetchone()["cnt"])
            if confirmed_cnt >= int(event["max_capacity"]):
                conn.rollback()
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": "Event is already at maximum capacity.",
                        }
                    ),
                    400,
                )

        cursor.execute(
            "UPDATE registrations SET status = %s WHERE id = %s",
            (new_status, reg_id),
        )
        conn.commit()
        return jsonify({"ok": True, "status": new_status, "message": "Participant status updated."})
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@admin_bp.route("/events/<int:event_id>/export")
@admin_required
def export_participants_csv(event_id):
    """Download the participant roster for an event as a CSV file."""
    with db_cursor(dictionary=True) as cursor:
        cursor.execute("SELECT id, title FROM events WHERE id = %s", (event_id,))
        event = cursor.fetchone()
        if not event:
            flash("Event not found.", "warning")
            return redirect(url_for("admin.dashboard"))

        cursor.execute(
            """
            SELECT
                u.student_id,
                u.full_name,
                u.email,
                u.department,
                u.year_of_study,
                u.phone,
                r.status,
                r.notes,
                r.registered_at
            FROM registrations r
            INNER JOIN users u ON u.id = r.user_id
            WHERE r.event_id = %s
            ORDER BY FIELD(r.status, 'confirmed', 'waitlisted', 'cancelled'), r.registered_at ASC
            """,
            (event_id,),
        )
        rows = cursor.fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Student ID",
            "Full Name",
            "Email",
            "Department",
            "Year of Study",
            "Phone",
            "Status",
            "Notes",
            "Registered At",
        ]
    )
    for row in rows:
        reg_at = row["registered_at"]
        reg_str = reg_at.strftime("%Y-%m-%d %H:%M:%S") if isinstance(reg_at, datetime) else str(reg_at)
        writer.writerow(
            [
                _safe_csv_cell(row["student_id"] or "N/A"),
                _safe_csv_cell(row["full_name"]),
                _safe_csv_cell(row["email"]),
                _safe_csv_cell(row["department"] or ""),
                _safe_csv_cell(row["year_of_study"] or ""),
                _safe_csv_cell(row["phone"] or ""),
                _safe_csv_cell(row["status"]),
                _safe_csv_cell(row["notes"] or ""),
                _safe_csv_cell(reg_str),
            ]
        )

    safe_slug = "".join(c if c.isalnum() else "_" for c in event["title"].lower()).strip("_")[:40]
    filename = f"participants_{event_id}_{safe_slug or 'event'}.csv"

    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
