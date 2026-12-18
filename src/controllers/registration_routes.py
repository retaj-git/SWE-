import threading
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, session, flash
from extensions import db
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from controllers.auth_routes import verify_role_access

registration_bp = Blueprint("registration", __name__)

# Process-level mutex complements atomic conditional UPDATE for SQLite concurrency (NFR-04)
_registration_lock = threading.Lock()


@registration_bp.route("/events/<int:event_id>/register", methods=["POST"])
@verify_role_access("Student")
def register_event(event_id):
    """FR-06, FR-07 & NFR-04: Register student with atomic seat lock, waitlisting, and QR ticket issuance."""
    user_id = session["user_id"]

    with _registration_lock:
        try:
            event = Event.query.get(event_id)
            if not event or event.status != "Published":
                db.session.rollback()
                flash("This event is not available for registration.", "danger")
                return redirect(url_for("events.events_feed"))

            existing = (
                EventRegistration.query.filter_by(userID=user_id, eventID=event_id)
                .filter(EventRegistration.attendanceStatus != "Cancelled")
                .first()
            )
            if existing:
                db.session.rollback()
                flash("You are already registered or waitlisted for this event.", "warning")
                return redirect(url_for("events.event_details", event_id=event_id))

            # Atomic conditional decrement prevents race-condition overbooking (NFR-04)
            updated_rows = (
                db.session.query(Event)
                .filter(Event.eventID == event_id, Event.availableSeats > 0)
                .update(
                    {Event.availableSeats: Event.availableSeats - 1},
                    synchronize_session=False,
                )
            )

            if updated_rows == 1:
                registration = EventRegistration(
                    userID=user_id,
                    eventID=event_id,
                    registrationDate=datetime.now(),
                    attendanceStatus="Registered",
                    waitlistPosition=0,
                )
                db.session.add(registration)
                db.session.flush()

                ticket = DigitalTicket(
                    registrationID=registration.registrationID,
                    qrCodePayload=DigitalTicket.generatePayload(event_id, user_id),
                    issuanceTimestamp=datetime.now(),
                    isUsed=False,
                )
                db.session.add(ticket)
                db.session.commit()

                flash("Registration confirmed! Your digital QR ticket is ready.", "success")
                return redirect(url_for("registration.my_tickets"))

            # Event full -> Add to Waitlist (FR-06)
            max_pos = (
                db.session.query(db.func.max(EventRegistration.waitlistPosition))
                .filter_by(eventID=event_id, attendanceStatus="Waitlisted")
                .scalar()
            ) or 0
            next_position = max_pos + 1

            waitlist_reg = EventRegistration(
                userID=user_id,
                eventID=event_id,
                registrationDate=datetime.now(),
                attendanceStatus="Waitlisted",
                waitlistPosition=next_position,
            )
            db.session.add(waitlist_reg)
            db.session.commit()

            flash(
                f"Event is at full capacity. You have been added to the waitlist (Position #{next_position}).",
                "info",
            )
            return redirect(url_for("registration.my_tickets"))

        except Exception:
            db.session.rollback()
            flash("An error occurred while processing your registration. Please try again.", "danger")
            return redirect(url_for("events.event_details", event_id=event_id))


@registration_bp.route("/registrations/<int:registration_id>/cancel", methods=["POST"])
@verify_role_access("Student")
def cancel_registration(registration_id):
    """Cancel registration and automatically promote the next waitlisted student."""
    user_id = session["user_id"]

    with _registration_lock:
        reg = EventRegistration.query.get_or_404(registration_id)

        if reg.userID != user_id:
            flash("Unauthorized action.", "danger")
            return redirect(url_for("registration.my_tickets"))

        if reg.attendanceStatus == "Present":
            flash("Cannot cancel a registration after checking in.", "warning")
            return redirect(url_for("registration.my_tickets"))

        try:
            event = Event.query.get(reg.eventID)
            was_registered = reg.attendanceStatus == "Registered"
            old_waitlist_pos = reg.waitlistPosition

            reg.attendanceStatus = "Cancelled"
            reg.waitlistPosition = 0

            if reg.ticket:
                db.session.delete(reg.ticket)

            if was_registered and event:
                next_waitlisted = (
                    EventRegistration.query.filter_by(
                        eventID=event.eventID,
                        attendanceStatus="Waitlisted",
                    )
                    .order_by(EventRegistration.waitlistPosition.asc())
                    .first()
                )
                if next_waitlisted:
                    next_waitlisted.attendanceStatus = "Registered"
                    next_waitlisted.waitlistPosition = 0
                    promoted_ticket = DigitalTicket(
                        registrationID=next_waitlisted.registrationID,
                        qrCodePayload=DigitalTicket.generatePayload(
                            event.eventID,
                            next_waitlisted.userID,
                        ),
                        issuanceTimestamp=datetime.now(),
                        isUsed=False,
                    )
                    db.session.add(promoted_ticket)

                    remaining_waitlist = EventRegistration.query.filter_by(
                        eventID=event.eventID,
                        attendanceStatus="Waitlisted",
                    ).all()
                    for item in remaining_waitlist:
                        if item.waitlistPosition > 1:
                            item.waitlistPosition -= 1
                else:
                    event.incrementSeats()

            elif old_waitlist_pos > 0 and event:
                remaining_waitlist = EventRegistration.query.filter_by(
                    eventID=event.eventID,
                    attendanceStatus="Waitlisted",
                ).all()
                for item in remaining_waitlist:
                    if item.waitlistPosition > old_waitlist_pos:
                        item.waitlistPosition -= 1

            db.session.commit()
            flash("Your registration has been cancelled.", "info")
        except Exception:
            db.session.rollback()
            flash("Failed to cancel registration.", "danger")

        return redirect(url_for("registration.my_tickets"))


@registration_bp.route("/my-tickets")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def my_tickets():
    """FR-07: Student Digital Ticket Wallet & Registration Status."""
    registrations = (
        EventRegistration.query.filter_by(userID=session["user_id"])
        .filter(EventRegistration.attendanceStatus != "Cancelled")
        .order_by(EventRegistration.registrationDate.desc())
        .all()
    )
    return render_template("tickets/my_tickets.html", registrations=registrations)