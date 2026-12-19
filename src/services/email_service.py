import io
from flask import current_app
from flask_mail import Mail, Message


def _get_mail_extension():
    mail = current_app.extensions.get("mail")
    if mail is not None:
        return mail
    if current_app.config.get("MAIL_SERVER") or current_app.config.get("MAIL_SUPPRESS_SEND") or current_app.testing:
        Mail(current_app)
        return current_app.extensions.get("mail")
    return None


def _generate_qr_png_bytes(payload: str):
    """Generate PNG bytes for a QR code ticket attachment if qrcode/PIL is installed."""
    try:
        import qrcode
        img = qrcode.make(payload)
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception:
        return None


def send_email(to_email: str, subject: str, body: str, qr_payload: str = None) -> bool:
    """Send an email via Flask-Mail with safe fallback logging if SMTP is unavailable."""
    if not to_email:
        return False

    mail = _get_mail_extension()
    if mail is None:
        current_app.logger.info(
            "Email skipped (MAIL_SERVER not configured) | to=%s | subject=%s",
            to_email,
            subject,
        )
        return False

    sender = current_app.config.get("MAIL_DEFAULT_SENDER") or (
        "Campus Event & Club Hub",
        "noreply@zewailcity.edu.eg",
    )

    try:
        msg = Message(
            subject=subject,
            recipients=[to_email],
            body=body,
            sender=sender,
        )
        if qr_payload:
            png_bytes = _generate_qr_png_bytes(qr_payload)
            if png_bytes:
                msg.attach("ticket_qr.png", "image/png", png_bytes)
        mail.send(msg)
        return True
    except Exception as exc:
        current_app.logger.warning("Failed to send email to %s: %s", to_email, exc)
        return False


def send_ticket_confirmation_email(user, event, ticket) -> bool:
    """FR-07 & FR-08: Send digital QR ticket confirmation email."""
    subject = f"Ticket Confirmed: {event.title}"
    body = (
        f"Hello {user.fullName},\n\n"
        f"Your registration for '{event.title}' is confirmed!\n\n"
        f"Date: {event.eventDate}\n"
        f"Time: {event.timeSlot}\n"
        f"Venue: {event.venueLocation}\n"
        f"QR Ticket Code: {ticket.qrCodePayload}\n\n"
        f"Present this QR code (attached or in 'My Tickets') at the event entrance.\n\n"
        f"Campus Event & Club Hub"
    )
    return send_email(user.universityEmail, subject, body, qr_payload=ticket.qrCodePayload)


def send_waitlist_promotion_email(user, event, ticket) -> bool:
    """FR-06 & FR-08: Notify student promoted from waitlist (FIFO) with their new QR ticket."""
    subject = f"Waitlist Promotion: You're Confirmed for {event.title}!"
    body = (
        f"Hello {user.fullName},\n\n"
        f"Good news! A spot opened up and you have been automatically promoted from the "
        f"waitlist to a confirmed seat for '{event.title}'.\n\n"
        f"Date: {event.eventDate}\n"
        f"Time: {event.timeSlot}\n"
        f"Venue: {event.venueLocation}\n"
        f"QR Ticket Code: {ticket.qrCodePayload}\n\n"
        f"Your digital QR ticket is attached and ready under 'My Tickets'.\n\n"
        f"Campus Event & Club Hub"
    )
    return send_email(user.universityEmail, subject, body, qr_payload=ticket.qrCodePayload)


def send_event_cancelled_email(user, event, reason: str) -> bool:
    """FR-11: Notify registered/waitlisted student that an event has been cancelled."""
    subject = f"Event Cancelled: {event.title}"
    body = (
        f"Hello {user.fullName},\n\n"
        f"We regret to inform you that '{event.title}' scheduled for {event.eventDate} "
        f"({event.timeSlot}) at {event.venueLocation} has been cancelled.\n\n"
        f"Reason: {reason}\n\n"
        f"Any associated digital tickets for this event have been invalidated.\n\n"
        f"Campus Event & Club Hub"
    )
    return send_email(user.universityEmail, subject, body)


def send_membership_decision_email(user, club, decision: str) -> bool:
    """FR-12 integration helper: notify student of club membership decision."""
    subject = f"Club Membership {decision}: {club.clubName}"
    body = (
        f"Hello {user.fullName},\n\n"
        f"Your membership application for '{club.clubName}' has been {decision.lower()}.\n\n"
        f"Campus Event & Club Hub"
    )
    return send_email(user.universityEmail, subject, body)