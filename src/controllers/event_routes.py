from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from extensions import db
from controllers.auth_routes import verify_role_access

event_bp = Blueprint("events", __name__)

import os
import uuid

from datetime import date, time, timedelta
from functools import wraps

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
    abort
)

from werkzeug.utils import secure_filename

from src.models.models import db, User
from src.models.user_club import StudentClub, ClubMembership, ClubAnnouncement
from src.models.registration_ticket import EventRegistration
from src.models.event import Event


event_bp = Blueprint("events", __name__)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def current_user():
    user_id = session.get("user_id")

    if not user_id:
        return None

    return db.session.get(User, user_id)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            abort(401)

        return view(*args, **kwargs)

    return wrapped


def club_leader_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        user = current_user()

        if user.role.upper() not in ["CLUB_LEADER", "CLUB_ADMIN"]:
            abort(403)

        return view(*args, **kwargs)

    return wrapped


def get_leader_club(user):
    return StudentClub.query.filter_by(
        leader_id=user.id,
        approval_status="APPROVED"
    ).first()


def save_poster(file):
    if not file or not file.filename:
        return None

    filename = secure_filename(file.filename)

    extension = filename.rsplit(".", 1)[-1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Invalid poster format.")

    unique_filename = f"{uuid.uuid4().hex}_{filename}"

    upload_folder = current_app.config["EVENT_UPLOAD_FOLDER"]

    os.makedirs(upload_folder, exist_ok=True)

    file.save(os.path.join(upload_folder, unique_filename))

    return unique_filename


def parse_event_form():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "").strip()
    venue = request.form.get("venue_location", "").strip()

    if not all([title, description, category, venue]):
        raise ValueError("Complete all required fields.")

    try:
        event_date = date.fromisoformat(request.form.get("event_date", ""))
        start_time = time.fromisoformat(request.form.get("start_time", ""))
        end_time = time.fromisoformat(request.form.get("end_time", ""))
        capacity = int(request.form.get("max_capacity", ""))

    except (ValueError, TypeError):
        raise ValueError("Enter valid event information.")

    if capacity <= 0:
        raise ValueError("Capacity must be greater than zero.")

    if event_date < date.today():
        raise ValueError("Event date cannot be in the past.")

    if end_time <= start_time:
        raise ValueError("End time must be later than start time.")

    return {
        "title": title,
        "description": description,
        "category": category,
        "event_date": event_date,
        "start_time": start_time,
        "end_time": end_time,
        "venue_location": venue,
        "max_capacity": capacity
    }


@event_bp.route("/events")
@login_required
def events_list():
    query = Event.query.filter_by(status="PUBLISHED")

    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    club_id = request.args.get("club_id", "").strip()
    date_filter = request.args.get("date_filter", "upcoming")

    if search:
        pattern = f"%{search}%"

        query = query.filter(
            db.or_(
                Event.title.ilike(pattern),
                Event.description.ilike(pattern)
            )
        )

    if category:
        query = query.filter(Event.category == category)

    if club_id.isdigit():
        query = query.filter(Event.club_id == int(club_id))

    today = date.today()

    if date_filter == "upcoming":
        query = query.filter(Event.event_date >= today)

    elif date_filter == "past":
        query = query.filter(Event.event_date < today)

    elif date_filter == "this_week":
        week_end = today + timedelta(days=6 - today.weekday())

        query = query.filter(
            Event.event_date.between(today, week_end)
        )

    events = query.order_by(
        Event.event_date.asc(),
        Event.start_time.asc()
    ).all()

    categories = [
        item[0]
        for item in db.session.query(Event.category)
        .filter(Event.status == "PUBLISHED")
        .distinct()
        .all()
    ]

    clubs = StudentClub.query.filter_by(
        approval_status="APPROVED"
    ).all()

    filters = {
        "q": search,
        "category": category,
        "club_id": club_id,
        "date_filter": date_filter
    }

    return render_template(
        "events/events_list.html",
        events=events,
        categories=categories,
        clubs=clubs,
        filters=filters
    )


@event_bp.route("/events/create", methods=["GET", "POST"])
@club_leader_required
def create_event():
    user = current_user()
    club = get_leader_club(user)

    if not club:
        flash("You need an approved club to create events.", "danger")
        return redirect(url_for("events.events_list"))

    if request.method == "POST":
        try:
            data = parse_event_form()

            if Event.isVenueBooked(
                data["venue_location"],
                data["event_date"],
                data["start_time"],
                data["end_time"]
            ):
                raise ValueError("The venue is already booked.")

            poster = save_poster(request.files.get("poster"))

            event = Event(
                **data,
                club_id=club.id,
                status="PUBLISHED",
                poster_filename=poster
            )

            db.session.add(event)
            db.session.commit()

            flash("Event created successfully.", "success")

            return redirect(
                url_for("events.event_details", event_id=event.id)
            )

        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")

        except Exception:
            db.session.rollback()
            current_app.logger.exception("Event creation failed")
            flash("An error occurred while creating the event.", "danger")

    return render_template(
        "events/create_event.html",
        club=club,
        today=date.today().isoformat()
    )


@event_bp.route("/events/<int:event_id>")
@login_required
def event_details(event_id):
    event = Event.query.filter_by(
        id=event_id,
        status="PUBLISHED"
    ).first_or_404()

    return render_template(
        "events/event_details.html",
        event=event
    )


@event_bp.route("/dashboard")
@login_required
def student_dashboard():
    user = current_user()

    registrations = EventRegistration.query.filter_by(
        student_id=user.id,
        status="REGISTERED"
    ).all()

    upcoming_registrations = [
        registration
        for registration in registrations
        if registration.event
        and registration.event.event_date >= date.today()
        and registration.event.status == "PUBLISHED"
    ]

    upcoming_registrations.sort(
        key=lambda registration: (
            registration.event.event_date,
            registration.event.start_time
        )
    )

    memberships = ClubMembership.query.filter_by(
        student_id=user.id,
        status="ACTIVE"
    ).all()

    club_ids = [membership.club_id for membership in memberships]

    announcements = []

    if club_ids:
        announcements = ClubAnnouncement.query.filter(
            ClubAnnouncement.club_id.in_(club_ids)
        ).order_by(
            ClubAnnouncement.created_at.desc()
        ).limit(10).all()

    return render_template(
        "events/dashboard.html",
        user=user,
        registrations=upcoming_registrations,
        memberships=memberships,
        announcements=announcements
    )

