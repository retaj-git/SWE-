
import os
import uuid
from datetime import date, time, timedelta

from flask import (
    Blueprint,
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
from models.registration_ticket import EventRegistration
from models.feedback import EventFeedback
from controllers.auth_routes import verify_role_access


event_bp = Blueprint("events", __name__)

ALLOWED_POSTER_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

EVENT_CATEGORIES = [
    "Tech",
    "Academic",
    "Workshop",
    "Cultural",
    "Sports",
    "Social",
    "Other",
]


def _save_poster(file_obj):
    if not file_obj or not file_obj.filename:
        return None

    if "." not in file_obj.filename:
        raise ValueError("Invalid poster file format.")

    ext = file_obj.filename.rsplit(".", 1)[1].lower()

    if ext not in ALLOWED_POSTER_EXTENSIONS:
        raise ValueError("Poster must be PNG, JPG, JPEG, or WEBP.")

    upload_dir = os.path.join(
        current_app.root_path,
        "static",
        "uploads",
        "events",
    )

    os.makedirs(upload_dir, exist_ok=True)

    filename = f"event_{uuid.uuid4().hex[:10]}.{ext}"

    file_obj.save(os.path.join(upload_dir, filename))

    return f"uploads/events/{filename}"


def _get_student_registrations(user_id: int):
    """Fetch active registrations for a student."""

    try:
        return (
            EventRegistration.query
            .filter_by(userID=user_id)
            .filter(
                EventRegistration.attendanceStatus != "Cancelled"
            )
            .all()
        )
    except Exception:
        return []


def _get_user_event_registration(user_id: int, event_id: int):
    """Check whether the current user is registered for an event."""

    try:
        return (
            EventRegistration.query
            .filter_by(
                userID=user_id,
                eventID=event_id,
            )
            .filter(
                EventRegistration.attendanceStatus != "Cancelled"
            )
            .first()
        )
    except Exception:
        return None


@event_bp.route("/events")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def events_feed():
    """FR-05: Event Browsing, Search and Filtering."""

    query = Event.query.filter_by(status="Published")

    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    club_id = request.args.get("club_id", "").strip()
    date_filter = request.args.get(
        "date_filter",
        "upcoming",
    ).strip()

    if search:
        pattern = f"%{search}%"

        query = query.filter(
            db.or_(
                Event.title.ilike(pattern),
                Event.description.ilike(pattern),
                Event.venueLocation.ilike(pattern),
            )
        )

    if category:
        query = query.filter(Event.category == category)

    if club_id.isdigit():
        query = query.filter(
            Event.clubID == int(club_id)
        )

    today = date.today()

    if date_filter == "upcoming":
        query = query.filter(Event.eventDate >= today)

    elif date_filter == "this_week":
        week_end = today + timedelta(days=7)

        query = query.filter(
            Event.eventDate.between(today, week_end)
        )

    elif date_filter == "past":
        query = query.filter(Event.eventDate < today)

    events = (
        query
        .order_by(
            Event.eventDate.asc(),
            Event.timeSlot.asc(),
        )
        .all()
    )

    clubs = (
        StudentClub.query
        .filter_by(approvalStatus="Approved")
        .order_by(StudentClub.clubName.asc())
        .all()
    )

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
    """FR-04: Event Creation and Venue Conflict Validation."""

    approved_clubs = StudentClub.query.filter_by(
        leaderID=session["user_id"],
        approvalStatus="Approved",
    ).all()

    if not approved_clubs:
        flash(
            "You need an approved student club before creating an event.",
            "warning",
        )

        return redirect(url_for("clubs.club_portal"))

    if request.method == "POST":

        club_id = request.form.get("club_id", type=int)
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        venue = request.form.get("venue_location", "").strip()

        event_date_str = request.form.get(
            "event_date",
            "",
        ).strip()

        start_time_str = request.form.get(
            "start_time",
            "",
        ).strip()

        end_time_str = request.form.get(
            "end_time",
            "",
        ).strip()

        max_capacity_str = request.form.get(
            "max_capacity",
            "",
        ).strip()

        valid_club_ids = {
            club.clubID for club in approved_clubs
        }

        if club_id not in valid_club_ids:
            flash(
                "Please select one of your approved clubs.",
                "danger",
            )

            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if not all([
            title,
            description,
            category,
            venue,
            event_date_str,
            start_time_str,
            end_time_str,
            max_capacity_str,
        ]):
            flash(
                "All required fields must be filled.",
                "danger",
            )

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
            flash(
                "Please provide valid date, time, and numeric capacity values.",
                "danger",
            )

            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if event_date < date.today():
            flash(
                "Event date cannot be in the past.",
                "danger",
            )

            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if end_t <= start_t:
            flash(
                "End time must be later than start time.",
                "danger",
            )

            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        if max_capacity <= 0:
            flash(
                "Maximum capacity must be greater than zero.",
                "danger",
            )

            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        time_slot = (
            f"{start_t.strftime('%H:%M')} - "
            f"{end_t.strftime('%H:%M')}"
        )

        # FR-04: Check venue booking conflicts.

        if Event.isVenueBooked(
            venue,
            event_date,
            time_slot,
        ):
            flash(
                f"Venue Conflict: '{venue}' is already booked "
                f"on {event_date} during {time_slot}.",
                "danger",
            )

            return render_template(
                "events/create_event.html",
                clubs=approved_clubs,
                categories=EVENT_CATEGORIES,
                today=date.today().isoformat(),
            )

        try:
            poster_path = _save_poster(
                request.files.get("poster")
            )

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

        flash(
            f"Event '{new_event.title}' published successfully!",
            "success",
        )

        return redirect(
            url_for(
                "events.event_details",
                event_id=new_event.eventID,
            )
        )

    return render_template(
        "events/create_event.html",
        clubs=approved_clubs,
        categories=EVENT_CATEGORIES,
        today=date.today().isoformat(),
    )


@event_bp.route("/events/<int:event_id>")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def event_details(event_id):
    """Display event details and feedback."""

    event = Event.query.get_or_404(event_id)

    user_registration = _get_user_event_registration(
        session["user_id"],
        event.eventID,
    )

    registration_endpoint_ready = (
        "registration.register_event"
        in current_app.view_functions
    )

    # FR-20: Get all feedback for this event.

    feedback_list = EventFeedback.query.filter_by(
        eventID=event_id
    ).all()

    # Get the current user's feedback.

    user_feedback = EventFeedback.query.filter_by(
        eventID=event_id,
        userID=session["user_id"],
    ).first()

    # Calculate average rating.

    avg_rating = (
        sum(item.rating for item in feedback_list)
        / len(feedback_list)
        if feedback_list
        else None
    )

    return render_template(
        "events/event_details.html",
        event=event,
        user_registration=user_registration,
        registration_endpoint_ready=registration_endpoint_ready,
        feedback_list=feedback_list,
        user_feedback=user_feedback,
        avg_rating=avg_rating,
    )


@event_bp.route(
    "/events/<int:event_id>/feedback",
    methods=["POST"],
)
@verify_role_access("Student")
def submit_feedback(event_id):
    """FR-20: Submit or update feedback from verified attendees."""

    user_id = session["user_id"]

    Event.query.get_or_404(event_id)

    # Only students marked as Present can submit feedback.

    registration = EventRegistration.query.filter_by(
        userID=user_id,
        eventID=event_id,
        attendanceStatus="Present",
    ).first()

    if not registration:
        flash(
            "Only verified attendees can submit feedback.",
            "warning",
        )

        return redirect(
            url_for(
                "events.event_details",
                event_id=event_id,
            )
        )

    rating = request.form.get("rating", type=int)

    comment = request.form.get(
        "comment",
        "",
    ).strip()

    # Validate rating.

    if rating is None or rating < 1 or rating > 5:
        flash(
            "Rating must be between 1 and 5.",
            "danger",
        )

        return redirect(
            url_for(
                "events.event_details",
                event_id=event_id,
            )
        )

    try:
        # Check if the user has already submitted feedback.

        feedback = EventFeedback.query.filter_by(
            eventID=event_id,
            userID=user_id,
        ).first()

        if feedback:
            # Update existing feedback.

            feedback.rating = rating
            feedback.comment = comment

            flash(
                "Your feedback has been updated successfully.",
                "success",
            )

        else:
            # Create new feedback.

            feedback = EventFeedback(
                eventID=event_id,
                userID=user_id,
                rating=rating,
                comment=comment,
            )

            db.session.add(feedback)

            flash(
                "Thank you for your feedback!",
                "success",
            )

        db.session.commit()

    except Exception:
        db.session.rollback()

        flash(
            "An error occurred while saving your feedback.",
            "danger",
        )

    return redirect(
        url_for(
            "events.event_details",
            event_id=event_id,
        )
    )


@event_bp.route("/dashboard")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def student_dashboard():
    """FR-17: Personalized Student Dashboard."""

    user = User.query.get_or_404(
        session["user_id"]
    )

    today = date.today()

    all_regs = _get_student_registrations(
        user.userID
    )

    upcoming_registrations = [
        reg
        for reg in all_regs
        if getattr(reg, "event", None)
        and reg.event.eventDate >= today
        and reg.event.status == "Published"
    ]

    upcoming_registrations.sort(
        key=lambda r: (
            r.event.eventDate,
            r.event.timeSlot,
        )
    )

    # Upcoming events hosted by affiliated clubs.

    affiliated_club_ids = [
        club.clubID
        for club in user.affiliated_clubs
    ]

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

    tickets_endpoint_ready = (
        "registration.my_tickets"
        in current_app.view_functions
    )

    return render_template(
        "events/dashboard.html",
        user=user,
        upcoming_registrations=upcoming_registrations,
        affiliated_clubs=user.affiliated_clubs,
        club_upcoming_events=club_upcoming_events,
        tickets_endpoint_ready=tickets_endpoint_ready,
    )
