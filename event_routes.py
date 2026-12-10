"""Public event browsing, live search/filter, and student registration routes."""

from datetime import datetime

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from config import Config, db_cursor, get_db_connection
from routes import (
    format_date_display,
    format_time_12h,
    is_ajax_request,
    login_required,
    serialize_event,
)

event_bp = Blueprint("event", __name__)


def _query_events(filters, user_id=None):
    """Query events along with aggregate registration counts and optional user status."""
    clauses = []
    params = []

    search_q = (filters.get("q") or "").strip()
    if search_q:
        like_q = f"%{search_q}%"
        clauses.append("(e.title LIKE %s OR e.description LIKE %s OR e.venue LIKE %s OR e.organizer LIKE %s)")
        params.extend([like_q, like_q, like_q, like_q])

    category = (filters.get("category") or "").strip()
    if category and category in Config.EVENT_CATEGORIES:
        clauses.append("e.category = %s")
        params.append(category)

    date_from = (filters.get("date_from") or "").strip()
    if date_from:
        clauses.append("e.event_date >= %s")
        params.append(date_from)

    date_to = (filters.get("date_to") or "").strip()
    if date_to:
        clauses.append("e.event_date <= %s")
        params.append(date_to)

    status = (filters.get("status") or "active").strip().lower()
    if status == "active":
        clauses.append("e.status IN ('upcoming', 'ongoing')")
    elif status in Config.EVENT_STATUSES:
        clauses.append("e.status = %s")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    if user_id:
        user_select = ", MAX(CASE WHEN r.user_id = %s THEN r.status ELSE NULL END) AS user_reg_status"
        query_params = [user_id] + params
    else:
        user_select = ", NULL AS user_reg_status"
        query_params = params

    sql = f"""
        SELECT
            e.*,
            COALESCE(SUM(CASE WHEN r.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS confirmed_count,
            COALESCE(SUM(CASE WHEN r.status = 'waitlisted' THEN 1 ELSE 0 END), 0) AS waitlisted_count
            {user_select}
        FROM events e
        LEFT JOIN registrations r ON r.event_id = e.id
        {where_sql}
        GROUP BY e.id
        ORDER BY e.is_featured DESC, e.event_date ASC, e.start_time ASC
    """

    with db_cursor(dictionary=True) as cursor:
        cursor.execute(sql, tuple(query_params))
        rows = cursor.fetchall()

    return [serialize_event(row) for row in rows]


@event_bp.route("/")
def index():
    """Render the main landing page with upcoming events and filter controls."""
    filters = {
        "q": request.args.get("q", "").strip(),
        "category": request.args.get("category", "").strip(),
        "date_from": request.args.get("date_from", "").strip(),
        "date_to": request.args.get("date_to", "").strip(),
        "status": request.args.get("status", "active").strip(),
    }
    events = _query_events(filters, user_id=session.get("user_id"))
    return render_template(
        "index.html",
        events=events,
        filters=filters,
        categories=Config.EVENT_CATEGORIES,
    )


@event_bp.route("/api/events")
def api_events():
    """Return filtered events as JSON for live client-side search and filtering."""
    filters = {
        "q": request.args.get("q", "").strip(),
        "category": request.args.get("category", "").strip(),
        "date_from": request.args.get("date_from", "").strip(),
        "date_to": request.args.get("date_to", "").strip(),
        "status": request.args.get("status", "active").strip(),
    }
    events = _query_events(filters, user_id=session.get("user_id"))
    return jsonify({"ok": True, "count": len(events), "events": events})


@event_bp.route("/events/<int:event_id>")
def event_detail(event_id):
    """Display full details and registration status for a single event."""
    user_id = session.get("user_id")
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
            flash("Event not found.", "warning")
            return redirect(url_for("event.index"))

        user_registration = None
        if user_id:
            cursor.execute(
                "SELECT id, status, notes, registered_at FROM registrations WHERE user_id = %s AND event_id = %s LIMIT 1",
                (user_id, event_id),
            )
            user_registration = cursor.fetchone()
            if user_registration:
                row["user_reg_status"] = user_registration["status"]

    event = serialize_event(row)
    return render_template("event_detail.html", event=event, user_registration=user_registration)


@event_bp.route("/events/<int:event_id>/register", methods=["POST"])
@login_required
def register_for_event(event_id):
    """Register the authenticated user for an event inside an atomic transaction."""
    user_id = session["user_id"]
    notes = (
        (request.get_json(silent=True) or {}).get("notes")
        if request.is_json
        else request.form.get("notes")
    )
    notes = (notes or "").strip()[:255] or None

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute(
            "SELECT id, title, max_capacity, registration_deadline, status FROM events WHERE id = %s FOR UPDATE",
            (event_id,),
        )
        event = cursor.fetchone()
        if not event:
            conn.rollback()
            msg = "Event not found."
            if is_ajax_request():
                return jsonify({"ok": False, "error": msg}), 404
            flash(msg, "danger")
            return redirect(url_for("event.index"))

        if event["status"] not in ("upcoming", "ongoing"):
            conn.rollback()
            msg = f"Registration is closed because this event is {event['status']}."
            if is_ajax_request():
                return jsonify({"ok": False, "error": msg}), 400
            flash(msg, "warning")
            return redirect(url_for("event.event_detail", event_id=event_id))

        deadline = event.get("registration_deadline")
        if isinstance(deadline, datetime) and datetime.now() > deadline:
            conn.rollback()
            msg = "The registration deadline for this event has passed."
            if is_ajax_request():
                return jsonify({"ok": False, "error": msg}), 400
            flash(msg, "warning")
            return redirect(url_for("event.event_detail", event_id=event_id))

        cursor.execute(
            "SELECT id, status FROM registrations WHERE user_id = %s AND event_id = %s FOR UPDATE",
            (user_id, event_id),
        )
        existing = cursor.fetchone()
        if existing and existing["status"] in ("confirmed", "waitlisted"):
            conn.rollback()
            msg = f"You are already {existing['status']} for {event['title']}."
            if is_ajax_request():
                return jsonify({"ok": False, "error": msg, "status": existing["status"]}), 409
            flash(msg, "info")
            return redirect(url_for("event.event_detail", event_id=event_id))

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM registrations WHERE event_id = %s AND status = 'confirmed'",
            (event_id,),
        )
        confirmed_count = int(cursor.fetchone()["cnt"])
        new_status = "confirmed" if confirmed_count < int(event["max_capacity"]) else "waitlisted"

        if existing:
            cursor.execute(
                """
                UPDATE registrations
                SET status = %s, notes = %s, registered_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (new_status, notes, existing["id"]),
            )
        else:
            cursor.execute(
                """
                INSERT INTO registrations (user_id, event_id, status, notes)
                VALUES (%s, %s, %s, %s)
                """,
                (user_id, event_id, new_status, notes),
            )

        conn.commit()

        updated_confirmed = confirmed_count + (1 if new_status == "confirmed" else 0)
        seats_left = max(0, int(event["max_capacity"]) - updated_confirmed)

        if new_status == "confirmed":
            msg = f"Registration confirmed for {event['title']}!"
            category = "success"
        else:
            msg = f"Event is currently full. You have been placed on the waitlist for {event['title']}."
            category = "warning"

        if is_ajax_request():
            return jsonify(
                {
                    "ok": True,
                    "message": msg,
                    "status": new_status,
                    "confirmed_count": updated_confirmed,
                    "seats_left": seats_left,
                    "max_capacity": int(event["max_capacity"]),
                }
            )

        flash(msg, category)
        return redirect(url_for("event.event_detail", event_id=event_id))
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@event_bp.route("/events/<int:event_id>/cancel", methods=["POST"])
@login_required
def cancel_registration(event_id):
    """Cancel the user's registration and promote the earliest waitlisted student if applicable."""
    user_id = session["user_id"]
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute(
            "SELECT id, title, max_capacity FROM events WHERE id = %s FOR UPDATE",
            (event_id,),
        )
        event = cursor.fetchone()
        if not event:
            conn.rollback()
            msg = "Event not found."
            if is_ajax_request():
                return jsonify({"ok": False, "error": msg}), 404
            flash(msg, "danger")
            return redirect(url_for("event.my_events"))

        cursor.execute(
            "SELECT id, status FROM registrations WHERE user_id = %s AND event_id = %s FOR UPDATE",
            (user_id, event_id),
        )
        reg = cursor.fetchone()
        if not reg or reg["status"] == "cancelled":
            conn.rollback()
            msg = "No active registration found to cancel."
            if is_ajax_request():
                return jsonify({"ok": False, "error": msg}), 400
            flash(msg, "warning")
            return redirect(url_for("event.my_events"))

        was_confirmed = reg["status"] == "confirmed"
        cursor.execute(
            "UPDATE registrations SET status = 'cancelled' WHERE id = %s",
            (reg["id"],),
        )

        promoted_user = False
        if was_confirmed:
            cursor.execute(
                """
                SELECT id FROM registrations
                WHERE event_id = %s AND status = 'waitlisted'
                ORDER BY registered_at ASC, id ASC
                LIMIT 1
                FOR UPDATE
                """,
                (event_id,),
            )
            next_waitlisted = cursor.fetchone()
            if next_waitlisted:
                cursor.execute(
                    "UPDATE registrations SET status = 'confirmed' WHERE id = %s",
                    (next_waitlisted["id"],),
                )
                promoted_user = True

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM registrations WHERE event_id = %s AND status = 'confirmed'",
            (event_id,),
        )
        confirmed_count = int(cursor.fetchone()["cnt"])
        conn.commit()

        msg = f"Your registration for {event['title']} has been cancelled."
        if is_ajax_request():
            return jsonify(
                {
                    "ok": True,
                    "message": msg,
                    "status": "cancelled",
                    "promoted_waitlist": promoted_user,
                    "confirmed_count": confirmed_count,
                    "seats_left": max(0, int(event["max_capacity"]) - confirmed_count),
                }
            )

        flash(msg, "info")
        next_target = request.form.get("next") or url_for("event.my_events")
        return redirect(next_target)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@event_bp.route("/my-events")
@login_required
def my_events():
    """Student dashboard listing all events the user has registered for and their statuses."""
    user_id = session["user_id"]
    status_filter = (request.args.get("status") or "all").strip().lower()

    with db_cursor(dictionary=True) as cursor:
        sql = """
            SELECT
                r.id AS registration_id,
                r.status AS registration_status,
                r.notes,
                r.registered_at,
                e.id AS event_id,
                e.title,
                e.category,
                e.event_date,
                e.start_time,
                e.end_time,
                e.venue,
                e.organizer,
                e.status AS event_status,
                e.max_capacity
            FROM registrations r
            INNER JOIN events e ON e.id = r.event_id
            WHERE r.user_id = %s
        """
        params = [user_id]
        if status_filter in Config.REGISTRATION_STATUSES:
            sql += " AND r.status = %s"
            params.append(status_filter)

        sql += " ORDER BY FIELD(r.status, 'confirmed', 'waitlisted', 'cancelled'), e.event_date ASC, e.start_time ASC"
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_count,
                COALESCE(SUM(CASE WHEN status = 'confirmed' THEN 1 ELSE 0 END), 0) AS confirmed_count,
                COALESCE(SUM(CASE WHEN status = 'waitlisted' THEN 1 ELSE 0 END), 0) AS waitlisted_count,
                COALESCE(SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END), 0) AS cancelled_count
            FROM registrations
            WHERE user_id = %s
            """,
            (user_id,),
        )
        counts = cursor.fetchone() or {}

    registrations = []
    for r in rows:
        reg_at = r["registered_at"]
        reg_at_display = (
            reg_at.strftime("%b %d, %Y %I:%M %p").lstrip("0")
            if isinstance(reg_at, datetime)
            else str(reg_at)
        )
        registrations.append(
            {
                "registration_id": r["registration_id"],
                "registration_status": r["registration_status"],
                "notes": r["notes"] or "",
                "registered_at_display": reg_at_display,
                "event_id": r["event_id"],
                "title": r["title"],
                "category": r["category"],
                "event_date_display": format_date_display(r["event_date"]),
                "start_time_display": format_time_12h(r["start_time"]),
                "end_time_display": format_time_12h(r["end_time"]),
                "venue": r["venue"],
                "organizer": r["organizer"],
                "event_status": r["event_status"],
            }
        )

    return render_template(
        "my_events.html",
        registrations=registrations,
        counts=counts,
        status_filter=status_filter,
    )
