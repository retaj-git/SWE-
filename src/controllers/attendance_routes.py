from flask import Blueprint, render_template, request, jsonify, session
from models.user_club import StudentClub
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from controllers.auth_routes import verify_role_access

attendance_bp = Blueprint("attendance", __name__)


@attendance_bp.route("/scanner")
@verify_role_access("ClubLeader")
def scanner():
    """FR-09: Club Leader On-Site QR Scanner Interface."""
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

    # Ensure the scanning Club Leader owns the club hosting this event
    if not event or not event.club or event.club.leaderID != session["user_id"]:
        return jsonify({
            "status": "invalid",
            "message": "Unauthorized: This ticket belongs to an event hosted by another club.",
        }), 403

    # If the leader filtered by a specific event, enforce matching event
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

    # Prevent duplicate/replay check-in (FR-09)
    if ticket.isUsed or reg.attendanceStatus == "Present":
        return jsonify({
            "status": "duplicate",
            "message": f"Already Checked In! Ticket #{ticket.ticketID} was already scanned.",
            "attendee": attendee_info,
        }), 409

    # Valid ticket -> Mark as Used & Present
    ticket.markTicketUsed()

    return jsonify({
        "status": "valid",
        "message": f"Access Granted! {attendee_info['name']} checked in successfully.",
        "attendee": attendee_info,
    }), 200