from datetime import date
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for, flash, abort
from sqlalchemy import or_
from extensions import db
from models.user_club import User, StudentClub
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from models.feedback import EventFeedback
from models.notification import Notification
from controllers.auth_routes import verify_role_access

attendance_bp = Blueprint("attendance", __name__)


def _get_leader_events(leader_id):
    leader_clubs = StudentClub.query.filter_by(
        leaderID=leader_id,
        approvalStatus="Approved",
    ).all()
    club_ids = [c.clubID for c in leader_clubs]
    if not club_ids:
        return []
    return (
        Event.query.filter(Event.clubID.in_(club_ids))
        .order_by(Event.eventDate.desc())
        .all()
    )


@attendance_bp.route("/scanner")
@verify_role_access("ClubLeader")
def scanner():
    """FR-09 & FR-10: Club Leader On-Site QR Scanner & Manual Check-In Interface."""
    events = _get_leader_events(session["user_id"])
    selected_event_id = request.args.get("event_id", type=int)

    stats = {"registered": 0, "present": 0}
    if events:
        owned_ids = [e.eventID for e in events]
        target_ids = [selected_event_id] if selected_event_id in owned_ids else owned_ids
        stats["registered"] = EventRegistration.query.filter(
            EventRegistration.eventID.in_(target_ids),
            EventRegistration.attendanceStatus.in_(["Registered", "Present"]),
        ).count()
        stats["present"] = EventRegistration.query.filter(
            EventRegistration.eventID.in_(target_ids),
            EventRegistration.attendanceStatus == "Present",
        ).count()

    return render_template(
        "tickets/scanner.html",
        events=events,
        selected_event_id=selected_event_id,
        stats=stats,
    )


@attendance_bp.route("/api/scan-ticket", methods=["POST"])
@verify_role_access("ClubLeader")
def scan_ticket():
    """FR-09: Validate scanned QR payload, prevent duplicate check-in, and mark Present."""
    data = request.get_json(silent=True) or request.form
    qr_payload = (data.get("qr_payload") or "").strip()
    selected_event_id = data.get("event_id")

    if not qr_payload:
        return jsonify({
            "status": "invalid",
            "message": "No QR payload received. Please scan a valid ticket.",
        }), 400

    ticket = DigitalTicket.validateQRPayload(qr_payload)
    if not ticket or not ticket.registration:
        return jsonify({
            "status": "invalid",
            "message": "Invalid Ticket: QR code was not found in the system.",
        }), 404

    reg = ticket.registration
    event = reg.event
    attendee = reg.user

    if not event or not event.club or event.club.leaderID != session["user_id"]:
        return jsonify({
            "status": "invalid",
            "message": "Unauthorized: This ticket belongs to an event hosted by another club.",
        }), 403

    if selected_event_id and str(selected_event_id).isdigit():
        if event.eventID != int(selected_event_id):
            return jsonify({
                "status": "invalid",
                "message": f"Wrong Event: This ticket is for '{event.title}'.",
            }), 400

    if reg.attendanceStatus == "Cancelled" or event.status == "Cancelled":
        return jsonify({
            "status": "invalid",
            "message": "Cancelled Registration: This ticket has been voided.",
        }), 400

    attendee_info = {
        "user_id": attendee.userID if attendee else None,
        "name": attendee.fullName if attendee else "Student",
        "email": attendee.universityEmail if attendee else "",
        "event": event.title,
        "ticket_id": ticket.ticketID,
    }

    if ticket.isUsed or reg.attendanceStatus == "Present":
        return jsonify({
            "status": "duplicate",
            "message": f"Ticket Already Used! Ticket #{ticket.ticketID} was already scanned.",
            "attendee": attendee_info,
        }), 409

    ticket.markTicketUsed()

    return jsonify({
        "status": "valid",
        "message": f"Access Granted! {attendee_info['name']} marked Present.",
        "attendee": attendee_info,
    }), 200


@attendance_bp.route("/api/manual-checkin/search", methods=["GET"])
@verify_role_access("ClubLeader")
def search_manual_checkin():
    """FR-10: Search registered students by User ID, name, or email for manual check-in."""
    query_str = request.args.get("q", "").strip()
    event_id = request.args.get("event_id", type=int)

    events = _get_leader_events(session["user_id"])
    owned_event_ids = [e.eventID for e in events]
    if not owned_event_ids:
        return jsonify({"results": []}), 200

    if event_id:
        if event_id not in owned_event_ids:
            return jsonify({"error": "Unauthorized event filter."}), 403
        target_event_ids = [event_id]
    else:
        target_event_ids = owned_event_ids

    q = (
        EventRegistration.query.join(User, EventRegistration.userID == User.userID)
        .join(Event, EventRegistration.eventID == Event.eventID)
        .filter(
            EventRegistration.eventID.in_(target_event_ids),
            EventRegistration.attendanceStatus.in_(["Registered", "Present"]),
            Event.status != "Cancelled",
        )
    )

    if query_str:
        filters = [
            User.fullName.ilike(f"%{query_str}%"),
            User.universityEmail.ilike(f"%{query_str}%"),
        ]
        if query_str.isdigit():
            filters.append(User.userID == int(query_str))
        q = q.filter(or_(*filters))

    registrations = q.order_by(User.fullName.asc()).limit(50).all()

    results = [
        {
            "registration_id": reg.registrationID,
            "user_id": reg.user.userID,
            "name": reg.user.fullName,
            "email": reg.user.universityEmail,
            "event_id": reg.event.eventID,
            "event_title": reg.event.title,
            "attendance_status": reg.attendanceStatus,
            "ticket_id": reg.ticket.ticketID if reg.ticket else None,
        }
        for reg in registrations
    ]
    return jsonify({"results": results}), 200


@attendance_bp.route("/api/manual-checkin", methods=["POST"])
@verify_role_access("ClubLeader")
def manual_checkin():
    """FR-10: Manually mark a registered student as Present."""
    data = request.get_json(silent=True) or request.form
    reg_id = data.get("registration_id")
    user_id = data.get("user_id")
    event_id = data.get("event_id")

    reg = None
    if reg_id and str(reg_id).isdigit():
        reg = db.session.get(EventRegistration, int(reg_id))
    elif user_id and event_id and str(user_id).isdigit() and str(event_id).isdigit():
        reg = EventRegistration.query.filter_by(
            userID=int(user_id),
            eventID=int(event_id),
        ).first()

    if not reg or not reg.event:
        return jsonify({
            "status": "invalid",
            "message": "Registration record not found.",
        }), 404

    event = reg.event
    if not event.club or event.club.leaderID != session["user_id"]:
        return jsonify({
            "status": "invalid",
            "message": "Unauthorized: You do not lead the club hosting this event.",
        }), 403

    if event.status == "Cancelled" or reg.attendanceStatus == "Cancelled":
        return jsonify({
            "status": "invalid",
            "message": "Cannot check in a cancelled registration or event.",
        }), 400

    if reg.attendanceStatus == "Waitlisted":
        return jsonify({
            "status": "invalid",
            "message": "Student is still on the waitlist and does not have a confirmed seat.",
        }), 400

    attendee_info = {
        "user_id": reg.user.userID if reg.user else reg.userID,
        "name": reg.user.fullName if reg.user else "Student",
        "email": reg.user.universityEmail if reg.user else "",
        "event": event.title,
        "registration_id": reg.registrationID,
    }

    if reg.attendanceStatus == "Present":
        return jsonify({
            "status": "duplicate",
            "message": f"{attendee_info['name']} is already marked Present.",
            "attendee": attendee_info,
        }), 409

    if reg.ticket:
        reg.ticket.markTicketUsed()
    else:
        reg.attendanceStatus = "Present"
        db.session.commit()

    return jsonify({
        "status": "valid",
        "message": f"Manual Check-In Successful: {attendee_info['name']} marked Present.",
        "attendee": attendee_info,
    }), 200


@attendance_bp.route("/events/<int:event_id>/complete", methods=["POST"])
@verify_role_access("ClubLeader", "SystemAdmin")
def complete_event(event_id):
    """FR-20 helper: Mark an event Completed and prompt Present attendees for feedback."""
    event = db.session.get(Event, event_id)
    if not event:
        abort(404)

    role = session.get("role")
    if role == "ClubLeader" and (not event.club or event.club.leaderID != session["user_id"]):
        abort(403)

    if event.status == "Cancelled":
        flash("Cancelled events cannot be marked as completed.", "warning")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    event.status = "Completed"
    db.session.commit()

    present_regs = EventRegistration.query.filter_by(
        eventID=event.eventID,
        attendanceStatus="Present",
    ).all()
    for reg in present_regs:
        Notification.create_notification(
            user_id=reg.userID,
            title=f"Rate '{event.title}'",
            message=f"Thanks for attending '{event.title}'! Share your 1-5 star rating and feedback on the event page.",
            notif_type="Feedback",
        )

    flash(
        f"Event '{event.title}' marked as Completed. {len(present_regs)} attendee(s) prompted for feedback.",
        "success",
    )
    return redirect(url_for("events.event_details", event_id=event.eventID))


@attendance_bp.route("/events/<int:event_id>/feedback", methods=["POST"])
@verify_role_access("Student", "ClubLeader")
def submit_feedback(event_id):
    """FR-20: Allow verified attendees (Present) to submit 1-5 star ratings & comments."""
    event = db.session.get(Event, event_id)
    if not event:
        abort(404)

    if event.status == "Cancelled":
        flash("Feedback cannot be submitted for a cancelled event.", "warning")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    user_id = session["user_id"]
    reg = EventRegistration.query.filter_by(
        eventID=event.eventID,
        userID=user_id,
    ).first()

    if not reg or reg.attendanceStatus != "Present":
        abort(403)

    if event.status != "Completed" and event.eventDate > date.today():
        flash("Feedback opens after the event concludes.", "warning")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    raw_rating = request.form.get("rating", "").strip()
    comment = request.form.get("comment", "").strip()

    try:
        rating_val = int(raw_rating)
        if rating_val < 1 or rating_val > 5:
            raise ValueError("Out of range")
    except ValueError:
        flash("Please select a valid star rating between 1 and 5.", "danger")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    if len(comment) > 1000:
        flash("Feedback comment cannot exceed 1000 characters.", "danger")
        return redirect(url_for("events.event_details", event_id=event.eventID))

    _, outcome = EventFeedback.submit_feedback(
        event_id=event.eventID,
        user_id=user_id,
        rating=rating_val,
        comment=comment,
    )
    if outcome == "already_submitted":
        flash("You have already submitted feedback for this event.", "info")
    else:
        flash("Thank you! Your event rating and feedback have been recorded.", "success")

    return redirect(url_for("events.event_details", event_id=event.eventID))