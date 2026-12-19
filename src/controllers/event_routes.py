import os
import uuid
from datetime import date, time, timedelta
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from extensions import db
from models.user_club import User, StudentClub
from models.event import Event
from models.feedback import EventFeedback
from models.notification import Notification
from controllers.auth_routes import verify_role_access
from services.email_service import send_event_cancelled_email

event_bp = Blueprint("events", __name__)

ALLOWED_POSTER_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
EVENT_CATEGORIES = ["Tech", "Academic", "Workshop", "Cultural", "Sports", "Social", "Other"]


def _save_poster(file_obj):
    if not file_obj or not file_obj.filename:
        return None
    if "." not in file_obj.filename:
        raise ValueError("Invalid poster file format.")
    ext = file_obj.filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_POSTER_EXTENSIONS:
        raise ValueError("Poster must be PNG, JPG, JPEG, or WEBP.")

    upload_dir = os.path.join(current_app.root_path, "static", "uploads", "events")
    os.makedirs(upload_dir, exist_ok=True)

    filename = f"event_{uuid.uuid4().hex[:10]}.{ext}"
    file_obj.save(os.path.join(upload_dir, filename))
    return f"uploads/events/{filename}"


def _get_student_registrations(user_id: int):
    try:
        from models.registration_ticket import EventRegistration
        return (
            EventRegistration.query.filter_by(userID=user_id)
            .filter(EventRegistration.attendanceStatus != "Cancelled")
            .all()
        )
    except Exception:
        return []


def _get_user_event_registration(user_id: int, event_id: int):
    try:
        from models.registration_ticket import EventRegistration
        return (
            EventRegistration.query.filter_by(userID=user_id, eventID=event_id)
            .filter(EventRegistration.attendanceStatus != "Cancelled")
            .first()
        )
    except Exception:
        return None


def _get_club_announcements(club_ids: list):
    if not club_ids:
        return []
    try:
        from models.membership import ClubAnnouncement
        return ClubAnnouncement.get_for_clubs(club_ids)[:6]
    except Exception:
        return []


@event_bp.route("/events")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def events_feed():
    """FR-05 & NFR-01: Event Browsing, Search & Filtering with eager-loaded clubs."""
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    club_id = request.args.get("club_id", "").strip()
    date_filter = request.args.get("date_filter", "upcoming").strip()

    today = date.today()
    week_end = today + timedelta(days=7)

    events = Event.get_published_events(
        search=search,
        category=category,
        club_id=club_id,
        date_filter=date_filter,
        today=today,
        week_end=week_end,
    )
    clubs = StudentClub.getApprovedClubs()

    filters = {
        "q": search,
        "category": category,
        "club_id": club_id,
        "date_filter": date_filter,
    }

    return render_template(
        "events/events_feed.html",
        events=events,
        categories=EVENT_CATEGORIES,
        clubs=clubs,
        filters=filters,
        today=today,
    )


@event_bp.route("/events/create", methods=["GET", "POST"])
@verify_role_access("ClubLeader")
def create_event():
    """FR-04: Event Creation & Venue Conflict Validation."""
    approved_clubs = StudentClub.query.filter_by(
        leaderID=session["user_id"],
        approvalStatus="Approved",
    ).all()

    if not approved_clubs:
        flash("You need an approved student club before creating an event.", "warning")
        return redirect(url_for("clubs.club_portal"))

    if request.method == "POST":
        club_id = request.form.get("club_id", type=int)
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        venue = request.form.get("venue_location", "").strip()
        event_date_str = request.form.get("event_date", "").strip()
        start_time_str = request.form.get("start_time", "").strip()
        end_time_str = request.form.get("end_time", "").strip()
        max_capacity_str = request.form.get("max_capacity", "").strip()

        valid_club_ids = {c.clubID for c in approved_clubs}
        if club_id not in valid_club_ids:
            flash("Please select one of your approved clubs.", "danger")
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if not all([title, description, category, venue, event_date_str, start_time_str, end_time_str, max_capacity_str]):
            flash("All required fields must be filled.", "danger")
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        try:
            event_date = date.fromisoformat(event_date_str)
            start_t = time.fromisoformat(start_time_str)
            end_t = time.fromisoformat(end_time_str)
            max_capacity = int(max_capacity_str)
        except (ValueError, TypeError):
            flash("Please provide valid date, time, and numeric capacity values.", "danger")
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if event_date < date.today():
            flash("Event date cannot be in the past.", "danger")
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if end_t <= start_t:
            flash("End time must be later than start time.", "danger")
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if max_capacity <= 0:
            flash("Maximum capacity must be greater than zero.", "danger")
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        time_slot = f"{start_t.strftime('%H:%M')} - {end_t.strftime('%H:%M')}"

        if Event.isVenueBooked(venue, event_date, time_slot):
            flash(
                f"Venue Conflict: '{venue}' is already booked on {event_date} during {time_slot}.",
                "danger",
            )
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        try:
            poster_path = _save_poster(request.files.get("poster"))
        except ValueError as err:
            flash(str(err), "danger")
            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        new_event = Event(
            clubID=club_id,
            title=title,
            description=description,
            category=category,
            eventDate=event_date,
            timeSlot=time_slot,
            venueLocation=venue,
            maxCapacity=max_capacity,
            availableSeats=max_capacity,
            status="Published",
            posterImagePath=poster_path,
        )
        new_event.save()

        flash(f"Event '{new_event.title}' published successfully!", "success")
        return redirect(url_for("events.event_details", event_id=new_event.eventID))

    return render_template(
        "events/create_event.html",
        clubs=approved_clubs,
        categories=EVENT_CATEGORIES,
        today=date.today().isoformat(),
    )


@event_bp.route("/events/<int:event_id>")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def event_details(event_id):
    """Display full details of a single campus event with registration, cancellation & FR-20 feedback hooks."""
    event = Event.findByID(event_id)
    if not event:
        abort(404)

    user_id = session["user_id"]
    role = session.get("role")
    user_registration = _get_user_event_registration(user_id, event.eventID)
    registration_endpoint_ready = "registration.register_event" in current_app.view_functions

    is_organizer = role == "SystemAdmin" or (role == "ClubLeader" and event.club.leaderID == user_id)
    can_cancel_event = event.status == "Published" and is_organizer
    can_mark_complete = event.status == "Published" and is_organizer

    feedback_summary = EventFeedback.get_event_summary(event.eventID)
    feedbacks = EventFeedback.get_for_event(event.eventID)
    user_feedback = EventFeedback.find_by_event_and_user(event.eventID, user_id)
    event_concluded = event.status == "Completed" or event.eventDate <= date.today()
    can_submit_feedback = bool(
        user_registration
        and user_registration.attendanceStatus == "Present"
        and user_feedback is None
        and event.status != "Cancelled"
        and event_concluded
    )

    return render_template(
        "events/event_details.html",
        event=event,
        user_registration=user_registration,
        registration_endpoint_ready=registration_endpoint_ready,
        can_cancel_event=can_cancel_event,
        can_mark_complete=can_mark_complete,
        is_organizer=is_organizer,
        feedback_summary=feedback_summary,
        feedbacks=feedbacks,
        user_feedback=user_feedback,
        can_submit_feedback=can_submit_feedback,
    )


@event_bp.route("/events/<int:event_id>/cancel", methods=["POST"])
@verify_role_access("ClubLeader", "SystemAdmin")
def cancel_event(event_id):
    """FR-11: Cancel event, invalidate all tickets, and notify registered/waitlisted attendees."""
    event = Event.findByID(event_id)
    if not event:
        abort(404)

    role = session.get("role")
    if role == "ClubLeader" and event.club.leaderID != session["user_id"]:
        abort(403)

    if event.status == "Cancelled":
        flash("This event has already been cancelled.", "info")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    reason = request.form.get("cancellation_reason", "").strip()
    if not reason:
        flash("Please provide a cancellation reason before cancelling the event.", "danger")
        return redirect(url_for("events.event_details", event_id=event.eventID))
    if len(reason) > 500:
        flash("Cancellation reason cannot exceed 500 characters.", "danger")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    affected_users = []
    try:
        from models.registration_ticket import EventRegistration

        locked_event = db.session.query(Event).filter_by(eventID=event.eventID).with_for_update().first()
        locked_event.markCancelled(reason, commit=False)

        active_regs = (
            EventRegistration.query.filter_by(eventID=locked_event.eventID)
            .filter(EventRegistration.attendanceStatus.in_(["Registered", "Waitlisted"]))
            .all()
        )

        for reg in active_regs:
            if reg.user:
                affected_users.append(reg.user)
            reg.attendanceStatus = "Cancelled"
            reg.waitlistPosition = 0
            if reg.ticket:
                db.session.delete(reg.ticket)
            Notification.create_notification(
                user_id=reg.userID,
                title=f"Event Cancelled: {locked_event.title}",
                message=(
                    f"'{locked_event.title}' scheduled on {locked_event.eventDate} "
                    f"({locked_event.timeSlot}) was cancelled. Reason: {reason}"
                ),
                notif_type="Cancellation",
                commit=False,
            )

        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Failed to cancel the event. Please try again.", "danger")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    for attendee in affected_users:
        send_event_cancelled_email(attendee, event, reason)

    flash(
        f"Event '{event.title}' has been cancelled. {len(affected_users)} attendee(s) were notified.",
        "warning",
    )
    return redirect(url_for("events.event_details", event_id=event.eventID))


@event_bp.route("/dashboard")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def student_dashboard():
    """FR-17 & FR-20: Personalized Student Dashboard with notifications, club announcements & feedback prompts."""
    user = User.findByID(session["user_id"])
    if not user:
        abort(404)
    today = date.today()

    all_regs = _get_student_registrations(user.userID)
    upcoming_registrations = [
        reg
        for reg in all_regs
        if getattr(reg, "event", None)
        and reg.event.eventDate >= today
        and reg.event.status == "Published"
    ]
    upcoming_registrations.sort(key=lambda r: (r.event.eventDate, r.event.timeSlot))

    # FR-20: Attended & concluded events not yet rated by this student
    attended_events_to_rate = [
        reg.event
        for reg in all_regs
        if getattr(reg, "event", None)
        and reg.attendanceStatus == "Present"
        and reg.event.status != "Cancelled"
        and (reg.event.status == "Completed" or reg.event.eventDate <= today)
        and EventFeedback.find_by_event_and_user(reg.event.eventID, user.userID) is None
    ]

    affiliated_club_ids = [club.clubID for club in user.affiliated_clubs]
    club_upcoming_events = []
    if affiliated_club_ids:
        club_upcoming_events = (
            Event.query.filter(
                Event.clubID.in_(affiliated_club_ids),
                Event.status == "Published",
                Event.eventDate >= today,
            )
            .order_by(Event.eventDate.asc())
            .limit(6)
            .all()
        )

    club_announcements = _get_club_announcements(affiliated_club_ids)
    notifications = Notification.get_for_user(user.userID, limit=10)
    unread_count = Notification.count_unread(user.userID)
    tickets_endpoint_ready = "registration.my_tickets" in current_app.view_functions

    return render_template(
        "events/dashboard.html",
        user=user,
        upcoming_registrations=upcoming_registrations,
        attended_events_to_rate=attended_events_to_rate,
        affiliated_clubs=user.affiliated_clubs,
        club_upcoming_events=club_upcoming_events,
        club_announcements=club_announcements,
        notifications=notifications,
        unread_count=unread_count,
        tickets_endpoint_ready=tickets_endpoint_ready,
    )


@event_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def mark_notification_read(notification_id):
    notif = Notification.findByID(notification_id)
    if not notif:
        abort(404)
    if notif.userID != session["user_id"]:
        abort(403)
    notif.mark_as_read()
    return redirect(url_for("events.student_dashboard"))


@event_bp.route("/notifications/read-all", methods=["POST"])
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def mark_all_notifications_read():
    Notification.mark_all_read(session["user_id"])
    flash("All notifications marked as read.", "info")
    return redirect(url_for("events.student_dashboard"))