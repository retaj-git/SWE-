from flask import Blueprint, render_template, request, jsonify, session
from extensions import db
from models.user_club import User, StudentClub
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from controllers.auth_routes import verify_role_access

attendance_bp = Blueprint("attendance", __name__)


@attendance_bp.route("/scanner")
@verify_role_access("ClubLeader")
def scanner():
    """FR-09 & FR-10: Club Leader On-Site QR Scanner & Manual Check-In Interface."""
    leader_clubs = StudentClub.query.filter_by(
        leaderID=session["user_id"],
        approvalStatus="Approved",
    ).all()
    club_ids = [c.clubID for c in leader_clubs]

    events = []
    if club_ids:
        events = (
            Event.query.filter(Event.clubID.in_(club_ids))
            .order_by(Event.eventDate.desc())
            .all()
        )

    selected_event_id = request.args.get("event_id", type=int)
    stats = {"registered": 0, "present": 0}
    if events:
        target_ids = [selected_event_id] if selected_event_id else [e.eventID for e in events]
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

    if reg.attendanceStatus == "Cancelled":
        return jsonify({
            "status": "invalid",
            "message": "Cancelled Registration: This ticket has been voided.",
        }), 400

    attendee_info = {
        "name": attendee.fullName if attendee else "Student",
        "email": attendee.universityEmail if attendee else "",
        "event": event.title,
        "ticket_id": ticket.ticketID,
    }

    if ticket.isUsed or reg.attendanceStatus == "Present":
        return jsonify({
            "status": "duplicate",
            "message": f"Already Checked In! Ticket #{ticket.ticketID} was already scanned.",
            "attendee": attendee_info,
        }), 409

    ticket.markTicketUsed(staff_user_id=session["user_id"])

    return jsonify({
        "status": "valid",
        "message": f"Access Granted! {attendee_info['name']} checked in successfully.",
        "attendee": attendee_info,
    }), 200


@attendance_bp.route("/api/event-attendees", methods=["GET"])
@verify_role_access("ClubLeader")
def event_attendees():
    """FR-10: Search registered attendees for the club leader's event(s) by ID, name, or email."""
    event_id = request.args.get("event_id", type=int)
    q = (request.args.get("q") or "").strip()

    leader_clubs = StudentClub.query.filter_by(
        leaderID=session["user_id"],
        approvalStatus="Approved",
    ).all()
    club_ids = [c.clubID for c in leader_clubs]
    if not club_ids:
        return jsonify({"attendees": []}), 200

    query = (
        EventRegistration.query
        .join(Event, EventRegistration.eventID == Event.eventID)
        .join(User, EventRegistration.userID == User.userID)
        .filter(
            Event.clubID.in_(club_ids),
            EventRegistration.attendanceStatus.in_(["Registered", "Present"]),
        )
    )

    if event_id:
        query = query.filter(Event.eventID == event_id)

    if q:
        pattern = f"%{q}%"
        conditions = [
            User.fullName.ilike(pattern),
            User.universityEmail.ilike(pattern),
        ]
        if q.isdigit():
            conditions.append(User.userID == int(q))
        query = query.filter(db.or_(*conditions))

    regs = query.order_by(EventRegistration.registrationDate.desc()).limit(50).all()

    results = []
    for r in regs:
        results.append({
            "registration_id": r.registrationID,
            "user_id": r.userID,
            "name": r.user.fullName if r.user else "Student",
            "email": r.user.universityEmail if r.user else "",
            "event_id": r.eventID,
            "event_title": r.event.title if r.event else "",
            "status": r.attendanceStatus,
            "ticket_id": r.ticket.ticketID if r.ticket else None,
            "checked_in_at": r.checkedInAt.strftime("%Y-%m-%d %H:%M") if r.checkedInAt else None,
        })

    return jsonify({"attendees": results}), 200


@attendance_bp.route("/api/manual-checkin", methods=["POST"])
@verify_role_access("ClubLeader")
def manual_checkin():
    """FR-10: Manually mark a registered student as Present with staff audit trail."""
    data = request.get_json(silent=True) or request.form
    registration_id = data.get("registration_id")
    event_id = data.get("event_id")
    user_id = data.get("user_id")

    reg = None
    if registration_id and str(registration_id).isdigit():
        reg = EventRegistration.query.get(int(registration_id))
    elif event_id and user_id and str(event_id).isdigit() and str(user_id).isdigit():
        reg = (
            EventRegistration.query.filter_by(
                eventID=int(event_id),
                userID=int(user_id),
            )
            .filter(EventRegistration.attendanceStatus != "Cancelled")
            .first()
        )

    if not reg:
        return jsonify({
            "status": "invalid",
            "message": "Registration record not found for this student.",
        }), 404

    event = reg.event
    attendee = reg.user

    if not event or not event.club or event.club.leaderID != session["user_id"]:
        return jsonify({
            "status": "invalid",
            "message": "Unauthorized: You do not lead the club hosting this event.",
        }), 403

    if reg.attendanceStatus not in ("Registered", "Present"):
        return jsonify({
            "status": "invalid",
            "message": f"Cannot manually check in a student with status '{reg.attendanceStatus}'.",
        }), 400

    attendee_info = {
        "name": attendee.fullName if attendee else "Student",
        "email": attendee.universityEmail if attendee else "",
        "event": event.title,
        "ticket_id": reg.ticket.ticketID if reg.ticket else "-",
    }

    if reg.attendanceStatus == "Present":
        return jsonify({
            "status": "duplicate",
            "message": f"{attendee_info['name']} is already marked Present.",
            "attendee": attendee_info,
        }), 409

    reg.markManualPresent(staff_user_id=session["user_id"])

    return jsonify({
        "status": "valid",
        "message": f"Manual Check-In Successful! {attendee_info['name']} marked Present.",
        "attendee": attendee_info,
    }), 200