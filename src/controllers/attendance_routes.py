
"""QR ticket scanning and attendance verification (FR-09)."""

from flask import (
    Blueprint,
    render_template,
    request,
    jsonify,
    session
)

from extensions import db
from controllers.auth_routes import verify_role_access
from models.registration_ticket import (
    EventRegistration,
    DigitalTicket
)
from models.event import Event
from models.user_club import StudentClub


attendance_bp = Blueprint("attendance", __name__)


@attendance_bp.route("/scanner", methods=["GET"])
@verify_role_access("ClubLeader")
def scanner():
    return render_template("tickets/scanner.html")


@attendance_bp.route("/api/scan-ticket", methods=["POST"])
@verify_role_access("ClubLeader")
def scan_ticket():

    data = request.get_json(silent=True) or {}
    qr_payload = data.get("qr_payload", "").strip()

    if not qr_payload:
        return jsonify({
            "success": False,
            "message": "QR code payload is required."
        }), 400

    try:
        ticket = (
            db.session.query(DigitalTicket)
            .join(
                EventRegistration,
                DigitalTicket.registrationID
                == EventRegistration.registrationID
            )
            .join(
                Event,
                EventRegistration.eventID == Event.eventID
            )
            .join(
                StudentClub,
                Event.clubID == StudentClub.clubID
            )
            .filter(
                DigitalTicket.qrCodePayload == qr_payload
            )
            .first()
        )

        if ticket is None:
            return jsonify({
                "success": False,
                "message": "Invalid ticket."
            }), 404

        registration = EventRegistration.query.filter_by(
            registrationID=ticket.registrationID
        ).first()

        event = Event.query.filter_by(
            eventID=registration.eventID
        ).first()

        club = StudentClub.query.filter_by(
            clubID=event.clubID
        ).first()

        # Make sure the logged-in leader owns this club
        if club.leaderID != session["user_id"]:
            return jsonify({
                "success": False,
                "message": "You are not authorized to scan this ticket."
            }), 403

        # Prevent using the same ticket more than once
        if ticket.isUsed:
            return jsonify({
                "success": False,
                "message": "This ticket has already been used."
            }), 409

        # Mark ticket and registration as attended
        ticket.isUsed = True
        registration.attendanceStatus = "Attended"

        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Attendance verified successfully!",
            "event": event.title
        }), 200

    except Exception:
        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "An error occurred while verifying attendance."
        }), 500
