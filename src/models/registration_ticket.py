from extensions import db

# TODO (Shrouk):
# class EventRegistration(db.Model) -> __tablename__ = "registrations" (FK: users.userID, events.eventID)
# class DigitalTicket(db.Model) -> __tablename__ = "tickets" (FK: registrations.registrationID)
# Methods: validateQRPayload(), markTicketUsed()
