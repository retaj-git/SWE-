from datetime import datetime
from flask import Blueprint, abort, render_template, redirect, url_for, session, flash
from extensions import db
from models.user_club import User
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket, REGISTRATION_LOCK
from models.notification import Notification
from controllers.auth_routes import verify_role_access
from services.email_service import (
    send_ticket_confirmation_email,
    send_waitlist_promotion_email,
)

registration_bp = Blueprint("registration", __name__)


@registration_bp.route("/events/<int:event_id>/register", methods=["POST"])
@verify_role_access("Student")
def register_event(event_id):
    """FR-06, FR-07, FR-08 & NFR-04: Atomic registration with concurrency lock, waitlisting, QR ticket, and notifications."""
    user_id = session["user_id"]
    confirmed_user = None
    confirmed_event = None
    confirmed_ticket = None
    waitlist_position = None

    with REGISTRATION_LOCK:
        try:
            event = db.session.query(Event).filter_by(eventID=event_id).with_for_update().first()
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

            user = User.findByID(user_id)

            # Case 1: Atomically claim 1 seat if available (NFR-04)
            if Event.claim_seat_atomic(event_id):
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

                Notification.create_notification(
                    user_id=user_id,
                    title=f"Ticket Confirmed: {event.title}",
                    message=(
                        f"You are confirmed for '{event.title}' on {event.eventDate} "
                        f"({event.timeSlot}) at {event.venueLocation}. Your QR ticket is ready."
                    ),
                    notif_type="Ticket",
                    commit=False,
                )
                db.session.commit()

                confirmed_user = user
                confirmed_event = event
                confirmed_ticket = ticket
            else:
                # Case 2: Event full -> Add to FIFO Waitlist (FR-08)
                max_pos = (
                    db.session.query(db.func.max(EventRegistration.waitlistPosition))
                    .filter_by(eventID=event_id, attendanceStatus="Waitlisted")
                    .scalar()
                ) or 0
                waitlist_position = max_pos + 1

                waitlist_reg = EventRegistration(
                    userID=user_id,
                    eventID=event_id,
                    registrationDate=datetime.now(),
                    attendanceStatus="Waitlisted",
                    waitlistPosition=waitlist_position,
                )
                db.session.add(waitlist_reg)

                Notification.create_notification(
                    user_id=user_id,
                    title=f"Capacity Full - Waitlisted: {event.title}",
                    message=(
                        f"'{event.title}' is at full capacity. You are #{waitlist_position} on the waitlist "
                        f"and will be automatically promoted if a seat opens up."
                    ),
                    notif_type="Waitlist",
                    commit=False,
                )
                db.session.commit()
        except Exception:
            db.session.rollback()
            flash("An error occurred while processing your registration. Please try again.", "danger")
            return redirect(url_for("events.event_details", event_id=event_id))

    if confirmed_ticket:
        if confirmed_user and confirmed_event:
            send_ticket_confirmation_email(confirmed_user, confirmed_event, confirmed_ticket)
        flash("Registration confirmed! Your digital QR ticket is ready.", "success")
        return redirect(url_for("registration.my_tickets"))

    flash(
        f"Capacity Full: Event has no remaining seats. You have been added to the waitlist (Position #{waitlist_position}).",
        "info",
    )
    return redirect(url_for("registration.my_tickets"))


@registration_bp.route("/registrations/<int:registration_id>/cancel", methods=["POST"])
@verify_role_access("Student")
def cancel_registration(registration_id):
    """Cancel registration, promote next waitlisted student (FIFO), and send notification/email."""
    user_id = session["user_id"]
    reg = EventRegistration.findByID(registration_id)
    if not reg:
        abort(404)

    if reg.userID != user_id:
        flash("Unauthorized action.", "danger")
        return redirect(url_for("registration.my_tickets"))

    if reg.attendanceStatus == "Cancelled":
        flash("This registration is already cancelled.", "info")
        return redirect(url_for("registration.my_tickets"))

    if reg.attendanceStatus == "Present":
        flash("Cannot cancel a registration after checking in.", "warning")
        return redirect(url_for("registration.my_tickets"))

    promoted_user = None
    promoted_ticket = None
    event_ref = None

    with REGISTRATION_LOCK:
        try:
            event = db.session.query(Event).filter_by(eventID=reg.eventID).with_for_update().first()
            event_ref = event
            was_registered = reg.attendanceStatus == "Registered"
            old_waitlist_pos = reg.waitlistPosition

            reg.attendanceStatus = "Cancelled"
            reg.waitlistPosition = 0

            if reg.ticket:
                db.session.delete(reg.ticket)

            if was_registered and event and event.status == "Published":
                next_waitlisted = (
                    EventRegistration.query.filter_by(eventID=event.eventID, attendanceStatus="Waitlisted")
                    .order_by(EventRegistration.waitlistPosition.asc(), EventRegistration.registrationID.asc())
                    .first()
                )
                if next_waitlisted:
                    next_waitlisted.attendanceStatus = "Registered"
                    next_waitlisted.waitlistPosition = 0
                    promoted_ticket = DigitalTicket(
                        registrationID=next_waitlisted.registrationID,
                        qrCodePayload=DigitalTicket.generatePayload(event.eventID, next_waitlisted.userID),
                        issuanceTimestamp=datetime.now(),
                        isUsed=False,
                    )
                    db.session.add(promoted_ticket)
                    promoted_user = next_waitlisted.user

                    Notification.create_notification(
                        user_id=next_waitlisted.userID,
                        title=f"Spot Confirmed: {event.title}",
                        message=(
                            f"A seat opened up and you were promoted from the waitlist for '{event.title}' "
                            f"on {event.eventDate} ({event.timeSlot}). Your digital QR ticket is now ready."
                        ),
                        notif_type="Waitlist",
                        commit=False,
                    )

                    remaining_waitlist = EventRegistration.query.filter_by(
                        eventID=event.eventID, attendanceStatus="Waitlisted"
                    ).all()
                    for item in remaining_waitlist:
                        if item.waitlistPosition > 1:
                            item.waitlistPosition -= 1
                else:
                    event.incrementSeats()

            elif old_waitlist_pos > 0 and event:
                remaining_waitlist = EventRegistration.query.filter_by(
                    eventID=event.eventID, attendanceStatus="Waitlisted"
                ).all()
                for item in remaining_waitlist:
                    if item.waitlistPosition > old_waitlist_pos:
                        item.waitlistPosition -= 1

            db.session.commit()
        except Exception:
            db.session.rollback()
            flash("Failed to cancel registration.", "danger")
            return redirect(url_for("registration.my_tickets"))

    if promoted_user and promoted_ticket and event_ref:
        send_waitlist_promotion_email(promoted_user, event_ref, promoted_ticket)

    flash("Your registration has been cancelled.", "info")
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