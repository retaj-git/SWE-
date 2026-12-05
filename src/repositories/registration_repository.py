import secrets

from extensions import db
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket

class RegistrationRepository:

    @staticmethod
    def register_student(user_id, event_id):
        try:
            # Get event and lock its row during registration
            event = (
                Event.query
                .filter_by(eventID=event_id)
                .with_for_update()
                .first()
            )

            if event is None:
                return False, "event_not_found", None, None

            # Check if the student is already registered
            existing_registration = EventRegistration.query.filter_by(
                userID=user_id,
                eventID=event_id
            ).first()

            if existing_registration:
                return False, "already_registered", None, None

            # Check available seats
            if event.availableSeats <= 0:
                return False, "event_full", None, None

            # Create registration
            registration = EventRegistration(
                userID=user_id,
                eventID=event_id
            )

            db.session.add(registration)
            db.session.flush()

            # Generate a unique QR payload
            qr_payload = secrets.token_urlsafe(32)

            ticket = DigitalTicket(
                registrationID=registration.registrationID,
                qrCodePayload=qr_payload
            )

            db.session.add(ticket)

            # Reserve one seat
            event.availableSeats -= 1

            # Save registration and ticket together
            db.session.commit()

            return True, "success", registration, ticket

        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def get_student_tickets(user_id):
        return (
            db.session.query(DigitalTicket)
            .join(
                EventRegistration,
                DigitalTicket.registrationID
                == EventRegistration.registrationID
            )
            .filter(EventRegistration.userID == user_id)
            .all()
        )
