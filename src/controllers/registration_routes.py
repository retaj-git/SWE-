
import base64
from io import BytesIO

import qrcode
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    session,
    flash
)

from controllers.auth_routes import verify_role_access
from repositories.repository_factory import RepositoryFactory


registration_bp = Blueprint("registration", __name__)


@registration_bp.route(
    "/events/<int:event_id>/register",
    methods=["POST"]
)
@verify_role_access("Student")
def register_for_event(event_id):

    registration_repository = RepositoryFactory.get_repository(
        "registration"
    )

    try:
        success, message, registration, ticket = (
            registration_repository.register_student(
                session["user_id"],
                event_id
            )
        )

        if success:
            flash(
                "You have successfully registered for the event!",
                "success"
            )
            return redirect(url_for("registration.my_tickets"))

        if message == "event_not_found":
            flash("Event not found.", "danger")

        elif message == "already_registered":
            flash("You are already registered for this event.", "warning")

        elif message == "event_full":
            flash("Sorry, this event is full.", "warning")

        else:
            flash("Registration failed.", "danger")

    except Exception:
        flash(
            "An error occurred during registration. Please try again.",
            "danger"
        )

    return redirect(url_for("events.events_feed"))


@registration_bp.route("/my-tickets", methods=["GET"])
@verify_role_access("Student")
def my_tickets():

    registration_repository = RepositoryFactory.get_repository(
        "registration"
    )

    tickets = registration_repository.get_student_tickets(
        session["user_id"]
    )

    for ticket in tickets:
        qr = qrcode.make(ticket.qrCodePayload)

        buffer = BytesIO()
        qr.save(buffer, format="PNG")

        qr_image = base64.b64encode(
            buffer.getvalue()
        ).decode("utf-8")

        ticket.qr_image = qr_image

    return render_template(
        "tickets/my_tickets.html",
        tickets=tickets
    )
