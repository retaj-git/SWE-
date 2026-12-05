import uuid
from datetime import datetime
from extensions import db


class EventRegistration(db.Model):
    __tablename__ = "registrations"

    registrationID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    userID = db.Column(db.Integer, db.ForeignKey("users.userID", ondelete="CASCADE"), nullable=False)
    eventID = db.Column(db.Integer, db.ForeignKey("events.eventID", ondelete="CASCADE"), nullable=False)
    registrationDate = db.Column(db.DateTime, nullable=False, default=datetime.now)
    attendanceStatus = db.Column(db.String(20), nullable=False, default="Registered")  # Registered, Waitlisted, Present, Cancelled
    waitlistPosition = db.Column(db.Integer, nullable=False, default=0)

    user = db.relationship("User", backref=db.backref("registrations", lazy=True))
    event = db.relationship("Event", backref=db.backref("registrations", lazy=True))
    ticket = db.relationship(
        "DigitalTicket",
        backref="registration",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return f"<EventRegistration {self.registrationID}: User={self.userID} Event={self.eventID} ({self.attendanceStatus})>"


class DigitalTicket(db.Model):
    __tablename__ = "tickets"

    ticketID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    registrationID = db.Column(
        db.Integer,
        db.ForeignKey("registrations.registrationID", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    qrCodePayload = db.Column(db.String(255), nullable=False, unique=True)
    issuanceTimestamp = db.Column(db.DateTime, nullable=False, default=datetime.now)
    isUsed = db.Column(db.Boolean, nullable=False, default=False)

    @staticmethod
    def generatePayload(event_id: int, user_id: int) -> str:
        """Generate a unique, tamper-resistant QR payload string (FR-07)."""
        token = uuid.uuid4().hex[:16].upper()
        return f"ZCHUB-EVT{event_id}-USR{user_id}-{token}"

    @classmethod
    def validateQRPayload(cls, payload: str):
        """Find a DigitalTicket matching the scanned QR payload (FR-09)."""
        if not payload or not payload.strip():
            return None
        return cls.query.filter_by(qrCodePayload=payload.strip()).first()

    def markTicketUsed(self) -> None:
        """Mark the ticket as used and update attendee status to Present (FR-09)."""
        self.isUsed = True
        if self.registration:
            self.registration.attendanceStatus = "Present"
        db.session.commit()

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return f"<DigitalTicket {self.ticketID}: Used={self.isUsed}>"